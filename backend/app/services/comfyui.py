"""Client for the official ComfyUI server API (HTTP + WebSocket).

Endpoints used: GET /system_stats, GET /object_info, GET /models/{folder},
POST /prompt, GET /ws, GET /history/{id}, GET /view, POST /interrupt,
POST /queue, POST /free, POST /upload/image.

The backend is the only thing that talks to a worker. Workers must sit behind
authentication (a reverse proxy or tunnel that checks a bearer token); a bare
ComfyUI port must never be exposed to the internet.
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Awaitable, Callable

import httpx


class ComfyError(RuntimeError):
    """Raised for any worker-side failure; message is safe to show to the user."""


class ComfyUnavailable(ComfyError):
    """Worker unreachable or not authorized."""


@dataclass
class ProgressEvent:
    kind: str  # queued | started | node | progress | success | error | interrupted
    prompt_id: str
    percent: float | None = None
    node: str | None = None
    message: str | None = None


@dataclass
class OutputFile:
    filename: str
    subfolder: str
    type: str


@dataclass
class WorkerStats:
    online: bool
    gpu_name: str = ""
    vram_total_gb: float = 0.0
    vram_free_gb: float = 0.0
    queue_running: int = 0
    queue_pending: int = 0
    comfy_version: str = ""
    error: str = ""


@dataclass
class ComfyClient:
    base_url: str
    token: str = ""
    timeout: float = 30.0
    client_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")

    # ---- plumbing -------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    def _http(self, timeout: float | None = None) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url, headers=self._headers(), timeout=timeout or self.timeout
        )

    async def _request(self, method: str, path: str, **kw: Any) -> httpx.Response:
        try:
            async with self._http() as c:
                r = await c.request(method, path, **kw)
        except httpx.HTTPError as e:
            raise ComfyUnavailable(f"Worker unreachable: {type(e).__name__}") from e
        if r.status_code in (401, 403):
            raise ComfyUnavailable("Worker rejected our credentials")
        return r

    # ---- health / capability -------------------------------------------
    async def stats(self) -> WorkerStats:
        try:
            r = await self._request("GET", "/system_stats")
            r.raise_for_status()
            data = r.json()
            dev = (data.get("devices") or [{}])[0]
            gb = 1024**3
            q = await self._request("GET", "/queue")
            qd = q.json() if q.status_code == 200 else {}
            return WorkerStats(
                online=True,
                gpu_name=dev.get("name", ""),
                vram_total_gb=round(dev.get("vram_total", 0) / gb, 1),
                vram_free_gb=round(dev.get("vram_free", 0) / gb, 1),
                queue_running=len(qd.get("queue_running", [])),
                queue_pending=len(qd.get("queue_pending", [])),
                comfy_version=data.get("system", {}).get("comfyui_version", ""),
            )
        except (ComfyError, httpx.HTTPError, ValueError) as e:
            return WorkerStats(online=False, error=str(e))

    async def installed_nodes(self) -> set[str]:
        r = await self._request("GET", "/object_info", timeout=60)
        r.raise_for_status()
        return set(r.json().keys())

    async def installed_model_files(self) -> set[str]:
        """File names found in the model folders ComfyUI exposes."""
        found: set[str] = set()
        for folder in ("checkpoints", "text_encoders", "clip", "diffusion_models", "vae", "loras"):
            r = await self._request("GET", f"/models/{folder}")
            if r.status_code == 200:
                for name in r.json():
                    found.add(str(name).split("/")[-1])
        return found

    # ---- submit / track -------------------------------------------------
    async def submit(self, graph: dict[str, Any]) -> str:
        r = await self._request("POST", "/prompt", json={"prompt": graph, "client_id": self.client_id})
        if r.status_code != 200:
            try:
                body = r.json()
            except ValueError:
                body = {}
            err = body.get("error", {}) if isinstance(body, dict) else {}
            node_errors = body.get("node_errors", {}) if isinstance(body, dict) else {}
            detail = err.get("message") or f"HTTP {r.status_code}"
            if node_errors:
                first = next(iter(node_errors.values()))
                errs = first.get("errors") or [{}]
                detail += f": {errs[0].get('message', 'invalid node')} ({first.get('class_type', '?')})"
            raise ComfyError(f"Worker rejected the workflow: {detail}")
        return r.json()["prompt_id"]

    async def watch(self, prompt_id: str, timeout: float = 1800) -> AsyncIterator[ProgressEvent]:
        """Yield progress events until the prompt finishes. Uses WebSocket, falls back to polling."""
        try:
            async for ev in self._watch_ws(prompt_id, timeout):
                yield ev
            return
        except (ComfyUnavailable, OSError, ImportError):
            pass
        async for ev in self._watch_poll(prompt_id, timeout):
            yield ev

    async def _watch_ws(self, prompt_id: str, timeout: float) -> AsyncIterator[ProgressEvent]:
        import websockets  # imported lazily so polling works without it

        ws_url = self.base_url.replace("http", "ws", 1) + f"/ws?clientId={self.client_id}"
        deadline = time.monotonic() + timeout
        try:
            async with websockets.connect(ws_url, additional_headers=self._headers(), open_timeout=10) as ws:
                yield ProgressEvent("queued", prompt_id)
                while time.monotonic() < deadline:
                    try:
                        raw = await asyncio.wait_for(ws.recv(), timeout=15)
                    except asyncio.TimeoutError:
                        # Missed a message? check history so we never hang on a finished job.
                        if await self.history(prompt_id):
                            yield ProgressEvent("success", prompt_id, percent=100.0)
                            return
                        continue
                    if isinstance(raw, (bytes, bytearray)):
                        continue  # binary preview frames
                    msg = json.loads(raw)
                    data = msg.get("data", {})
                    if data.get("prompt_id") not in (None, prompt_id):
                        continue
                    t = msg.get("type")
                    if t == "execution_start":
                        yield ProgressEvent("started", prompt_id, percent=0.0)
                    elif t == "executing":
                        if data.get("node") is None:
                            yield ProgressEvent("success", prompt_id, percent=100.0)
                            return
                        yield ProgressEvent("node", prompt_id, node=str(data["node"]))
                    elif t == "progress":
                        mx = data.get("max") or 1
                        yield ProgressEvent("progress", prompt_id, percent=100.0 * data.get("value", 0) / mx,
                                            node=str(data.get("node", "")))
                    elif t == "execution_success":
                        yield ProgressEvent("success", prompt_id, percent=100.0)
                        return
                    elif t == "execution_error":
                        yield ProgressEvent("error", prompt_id,
                                            message=data.get("exception_message", "Execution error"))
                        return
                    elif t == "execution_interrupted":
                        yield ProgressEvent("interrupted", prompt_id)
                        return
                yield ProgressEvent("error", prompt_id, message="Timed out waiting for the worker")
        except websockets.exceptions.InvalidStatus as e:
            raise ComfyUnavailable("WebSocket rejected") from e
        except websockets.exceptions.WebSocketException as e:
            raise ComfyUnavailable("WebSocket failed") from e

    async def _watch_poll(self, prompt_id: str, timeout: float) -> AsyncIterator[ProgressEvent]:
        deadline = time.monotonic() + timeout
        yield ProgressEvent("queued", prompt_id)
        while time.monotonic() < deadline:
            h = await self.history(prompt_id)
            if h:
                status = h.get("status", {})
                if status.get("status_str") == "error":
                    msgs = [m for m in status.get("messages", []) if m and m[0] == "execution_error"]
                    text = msgs[0][1].get("exception_message", "Execution error") if msgs else "Execution error"
                    yield ProgressEvent("error", prompt_id, message=text)
                else:
                    yield ProgressEvent("success", prompt_id, percent=100.0)
                return
            await asyncio.sleep(2.0)
        yield ProgressEvent("error", prompt_id, message="Timed out waiting for the worker")

    async def history(self, prompt_id: str) -> dict[str, Any] | None:
        r = await self._request("GET", f"/history/{prompt_id}")
        if r.status_code != 200:
            return None
        return r.json().get(prompt_id)

    async def output_files(self, prompt_id: str) -> list[OutputFile]:
        h = await self.history(prompt_id)
        if not h:
            raise ComfyError("No history for this job")
        files: list[OutputFile] = []
        for node_out in h.get("outputs", {}).values():
            for key, val in node_out.items():
                if key == "text" or not isinstance(val, list):
                    continue
                for item in val:
                    if isinstance(item, dict) and "filename" in item and item.get("type", "output") == "output":
                        files.append(OutputFile(item["filename"], item.get("subfolder", ""), "output"))
        return files

    async def download(self, f: OutputFile) -> bytes:
        r = await self._request("GET", "/view",
                                params={"filename": f.filename, "subfolder": f.subfolder, "type": f.type},
                                timeout=300)
        if r.status_code != 200:
            raise ComfyError(f"Could not download output (HTTP {r.status_code})")
        return r.content

    # ---- control --------------------------------------------------------
    async def cancel(self, prompt_id: str) -> None:
        """Remove from queue if pending, interrupt if running."""
        await self._request("POST", "/queue", json={"delete": [prompt_id]})
        r = await self._request("GET", "/queue")
        if r.status_code == 200:
            for item in r.json().get("queue_running", []):
                if len(item) > 1 and item[1] == prompt_id:
                    await self._request("POST", "/interrupt")
                    return

    async def free_memory(self) -> None:
        """Ask the worker to unload models and free VRAM (supported on current ComfyUI)."""
        try:
            await self._request("POST", "/free", json={"unload_models": True, "free_memory": True})
        except ComfyError:
            pass  # best effort

    async def upload_image(self, filename: str, data: bytes, content_type: str) -> str:
        r = await self._request("POST", "/upload/image",
                                files={"image": (filename, data, content_type)},
                                data={"type": "input", "overwrite": "true"}, timeout=60)
        if r.status_code != 200:
            raise ComfyError(f"Image upload failed (HTTP {r.status_code})")
        return r.json()["name"]


ProgressCallback = Callable[[ProgressEvent], Awaitable[None]]

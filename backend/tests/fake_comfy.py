"""A small fake ComfyUI server that speaks the real HTTP/WebSocket API shape.

It lets the end-to-end tests exercise the real client, runner, FFmpeg merge and API
without a GPU. It returns a genuine MP4 produced by FFmpeg, never a placeholder.
"""
from __future__ import annotations

import asyncio
import socket
import threading
import time
import uuid

import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse, Response

TOKEN = "fake-worker-token"


class FakeComfy:
    def __init__(self, video: bytes, nodes: list[str], files: dict[str, list[str]]):
        self.video, self.nodes, self.files = video, set(nodes), files
        self.prompts: dict[str, dict] = {}
        self.uploads: list[str] = []
        self.interrupts = 0
        self.frees = 0
        self.down = False
        self.last_prompt: str | None = None
        self.app = self._build()
        self.port = 0
        self._server: uvicorn.Server | None = None

    def _build(self) -> FastAPI:
        app = FastAPI()
        me = self

        @app.middleware("http")
        async def guard(request: Request, call_next):
            if me.down:
                return Response(status_code=503)
            if request.headers.get("authorization") != f"Bearer {TOKEN}":
                return Response(status_code=401)
            return await call_next(request)

        @app.get("/system_stats")
        async def stats():
            gb = 1024**3
            return {"system": {"comfyui_version": "fake-1"},
                    "devices": [{"name": "FakeGPU", "vram_total": 24 * gb, "vram_free": 20 * gb}]}

        @app.get("/queue")
        async def queue():
            return {"queue_running": [], "queue_pending": []}

        @app.post("/queue")
        async def queue_post():
            return {}

        @app.get("/object_info")
        async def object_info():
            return {n: {} for n in me.nodes}

        @app.get("/models/{folder}")
        async def models(folder: str):
            return me.files.get(folder, [])

        @app.post("/prompt")
        async def prompt(request: Request):
            body = await request.json()
            graph = body["prompt"]
            missing = sorted({n["class_type"] for n in graph.values()} - me.nodes)
            if missing:
                return JSONResponse({"error": {"message": f"Cannot execute because node {missing[0]} does not exist"},
                                     "node_errors": {}}, status_code=400)
            pid = uuid.uuid4().hex
            me.prompts[pid] = graph
            me.last_prompt = pid
            return {"prompt_id": pid, "number": len(me.prompts), "node_errors": {}}

        @app.get("/history/{pid}")
        async def history(pid: str):
            if pid not in me.prompts:
                return {}
            return {pid: {"status": {"status_str": "success", "messages": []},
                          "outputs": {"12": {"images": [{"filename": "out.mp4", "subfolder": "freeai", "type": "output"}],
                                             "animated": [True]}}}}

        @app.get("/view")
        async def view(filename: str, subfolder: str = "", type: str = "output"):
            return Response(me.video, media_type="video/mp4")

        @app.post("/free")
        async def free():
            me.frees += 1
            return {}

        @app.post("/interrupt")
        async def interrupt():
            me.interrupts += 1
            return {}

        @app.post("/upload/image")
        async def upload(request: Request):
            form = await request.form()
            f = form["image"]
            me.uploads.append(f.filename)
            return {"name": f.filename, "subfolder": "", "type": "input"}

        @app.websocket("/ws")
        async def ws(sock: WebSocket):
            if sock.headers.get("authorization") != f"Bearer {TOKEN}":
                await sock.close(code=4401)
                return
            await sock.accept()
            await asyncio.sleep(0.2)
            pid = me.last_prompt
            await sock.send_json({"type": "execution_start", "data": {"prompt_id": pid}})
            await sock.send_json({"type": "progress", "data": {"value": 5, "max": 10, "node": "9", "prompt_id": pid}})
            await sock.send_json({"type": "executing", "data": {"node": None, "prompt_id": pid}})
            await asyncio.sleep(0.2)
            await sock.close()

        return app

    def start(self) -> str:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        cfg = uvicorn.Config(self.app, host="127.0.0.1", port=self.port, log_level="warning")
        self._server = uvicorn.Server(cfg)
        threading.Thread(target=self._server.run, daemon=True).start()
        deadline = time.time() + 10
        while not self._server.started and time.time() < deadline:
            time.sleep(0.05)
        assert self._server.started, "fake ComfyUI failed to start"
        return f"http://127.0.0.1:{self.port}"

    def stop(self) -> None:
        if self._server:
            self._server.should_exit = True

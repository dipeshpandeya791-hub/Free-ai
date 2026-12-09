"""GPU provider abstraction and worker manager.

A *provider* discovers workers. A *worker* is one authenticated ComfyUI server.
The manager health-checks them, decides which can run a given model/task and picks one.

Rules baked in here:
  * No scraping and no bypassing of provider restrictions: only workers that an
    administrator configured (workers.json) or a user connected are ever used.
  * No silent fallback to paid services: a provider marked paid is skipped unless the
    caller explicitly allows it (`allow_paid=True`), and nothing in this codebase sets that.
  * If nothing suitable is online, `select()` returns None and the caller reports
    NO_WORKER_MESSAGE; the job is preserved.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from ..services.comfyui import ComfyClient, WorkerStats
from ..services.registry import ModelSpec

log = logging.getLogger("freeai.providers")

NO_WORKER_MESSAGE = "Currently no free GPU workers are available. Please try again later."

CATEGORIES = ("community", "free_tier", "user_connected", "other")


@dataclass
class WorkerConfig:
    id: str
    provider: str
    endpoint: str
    category: str = "user_connected"
    token_env: str = ""
    paid: bool = False
    enabled: bool = True

    @property
    def token(self) -> str:
        # Secrets come from the server environment, never from the config file or the DB.
        return os.getenv(self.token_env, "") if self.token_env else ""


@dataclass
class WorkerState:
    config: WorkerConfig
    stats: WorkerStats = field(default_factory=lambda: WorkerStats(online=False, error="not checked"))
    nodes: set[str] = field(default_factory=set)
    model_files: set[str] = field(default_factory=set)
    checked_at: float = 0.0
    active_jobs: int = 0

    @property
    def id(self) -> str:
        return self.config.id

    def client(self) -> ComfyClient:
        return ComfyClient(self.config.endpoint, token=self.config.token)

    def public(self) -> dict:
        s = self.stats
        return {
            "id": self.config.id,
            "provider": self.config.provider,
            "category": self.config.category,
            "status": "online" if s.online else "offline",
            "gpu_name": s.gpu_name,
            "vram_total_gb": s.vram_total_gb,
            "vram_free_gb": s.vram_free_gb,
            "queue_length": s.queue_running + s.queue_pending + self.active_jobs,
            "last_health_check": self.checked_at or None,
            "error": s.error or None,
        }


class GpuProvider(ABC):
    """Implement this to add a new source of workers."""

    name: str

    @abstractmethod
    def discover(self) -> list[WorkerConfig]: ...


class ComfyUIProvider(GpuProvider):
    """Workers listed in a JSON config file (community, free-tier or user-connected ComfyUI servers)."""

    name = "comfyui"

    def __init__(self, config_path: Path):
        self.config_path = Path(config_path)

    def discover(self) -> list[WorkerConfig]:
        if not self.config_path.is_file():
            return []
        raw = json.loads(self.config_path.read_text(encoding="utf-8"))
        out = []
        for w in raw.get("workers", []):
            cat = w.get("category", "user_connected")
            out.append(
                WorkerConfig(
                    id=w["id"],
                    provider=w.get("provider", "comfyui"),
                    endpoint=w["endpoint"],
                    category=cat if cat in CATEGORIES else "other",
                    token_env=w.get("token_env", ""),
                    paid=bool(w.get("paid", False)),
                    enabled=bool(w.get("enabled", True)),
                )
            )
        return out


def check_compatibility(state: WorkerState, model: ModelSpec, task: str) -> list[str]:
    """Return a list of reasons the worker cannot run this model/task (empty = compatible)."""
    reasons: list[str] = []
    s = state.stats
    if not s.online:
        return ["worker offline"]
    if s.vram_total_gb and s.vram_total_gb < model.min_gpu_memory_gb:
        reasons.append(f"needs {model.min_gpu_memory_gb} GB VRAM, worker has {s.vram_total_gb} GB")
    missing_nodes = [n for n in model.nodes_for(task) if n not in state.nodes]
    if missing_nodes:
        reasons.append("missing custom nodes: " + ", ".join(missing_nodes))
    missing_files = [f for f in model.required_models if f not in state.model_files]
    if missing_files:
        reasons.append("missing model files: " + ", ".join(missing_files))
    return reasons


class WorkerManager:
    def __init__(self, providers: list[GpuProvider], health_ttl: float = 20.0):
        self.providers = providers
        self.health_ttl = health_ttl
        self.states: dict[str, WorkerState] = {}
        self._lock = asyncio.Lock()
        self.reload()

    def reload(self) -> None:
        seen = set()
        for p in self.providers:
            for cfg in p.discover():
                seen.add(cfg.id)
                if cfg.id in self.states:
                    self.states[cfg.id].config = cfg
                else:
                    self.states[cfg.id] = WorkerState(cfg)
        for gone in set(self.states) - seen:
            del self.states[gone]

    async def check(self, state: WorkerState, force: bool = False) -> WorkerState:
        if not force and time.time() - state.checked_at < self.health_ttl:
            return state
        client = state.client()
        stats = await client.stats()
        state.stats = stats
        if stats.online:
            try:
                state.nodes = await client.installed_nodes()
                state.model_files = await client.installed_model_files()
            except Exception as e:  # keep the worker online but flag the capability probe
                log.warning("capability probe failed for %s: %s", state.id, e)
                state.stats.error = f"capability probe failed: {e}"
        else:
            state.nodes, state.model_files = set(), set()
        state.checked_at = time.time()
        return state

    async def refresh_all(self, force: bool = False) -> list[WorkerState]:
        enabled = [s for s in self.states.values() if s.config.enabled]
        await asyncio.gather(*(self.check(s, force) for s in enabled))
        return enabled

    async def select(
        self, model: ModelSpec, task: str, exclude: set[str] | None = None, allow_paid: bool = False
    ) -> WorkerState | None:
        exclude = exclude or set()
        candidates = await self.refresh_all()
        ok = [
            s for s in candidates
            if s.id not in exclude
            and (allow_paid or not s.config.paid)
            and not check_compatibility(s, model, task)
        ]
        if not ok:
            return None
        return min(ok, key=lambda s: (s.stats.queue_running + s.stats.queue_pending + s.active_jobs))

    def mark_offline(self, worker_id: str, reason: str) -> None:
        st = self.states.get(worker_id)
        if st:
            st.stats = WorkerStats(online=False, error=reason)
            st.checked_at = time.time()

    def status_summary(self) -> dict:
        online = [s for s in self.states.values() if s.config.enabled and s.stats.online]
        return {
            "workers_total": len(self.states),
            "workers_online": len(online),
            "available": bool(online),
            "message": None if online else NO_WORKER_MESSAGE,
        }

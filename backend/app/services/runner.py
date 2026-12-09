"""Job runner: executes jobs scene by scene on ComfyUI workers, then merges with FFmpeg.

Design points
  * Completed scenes are kept on disk and in the DB. Re-running a job (retry, or after
    regenerating one scene) only generates scenes that are not 'done'.
  * A worker that disappears mid-scene is marked offline and the scene is retried on
    another worker (up to MAX_WORKER_RETRIES). Workflow errors are not retried.
  * If no compatible free worker exists the job is kept with status 'no_worker'.
  * Nothing is reported as completed without a real, validated output file.
"""
from __future__ import annotations

import asyncio
import logging
import random
import shutil
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from ..core.config import Settings
from ..db.models import Job, Scene, Video
from ..db.session import session_scope
from ..providers.manager import NO_WORKER_MESSAGE, WorkerManager
from . import ffmpeg, planner
from .comfyui import ComfyError, ComfyUnavailable
from .registry import ModelRegistry
from .workflow_builder import build_prompt_graph

log = logging.getLogger("freeai.runner")

MAX_WORKER_RETRIES = 2
TERMINAL = {"completed", "failed", "cancelled", "no_worker"}


class JobCancelled(Exception):
    pass


class JobRunner:
    def __init__(self, settings: Settings, registry: ModelRegistry, manager: WorkerManager, concurrency: int = 2):
        self.s = settings
        self.registry = registry
        self.manager = manager
        self.concurrency = concurrency
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._tasks: list[asyncio.Task] = []
        self._cancel: set[str] = set()
        self._active: dict[str, tuple] = {}  # job_id -> (ComfyClient, prompt_id)
        self._queued: set[str] = set()

    # ---- lifecycle ------------------------------------------------------
    async def start(self) -> None:
        # Jobs left 'running' by a crash are put back in the queue; their finished scenes are kept.
        with session_scope() as db:
            for job in db.scalars(select(Job).where(Job.status.in_(["queued", "running"]))):
                job.status = "queued"
                self.enqueue(job.id)
        self._tasks = [asyncio.create_task(self._loop()) for _ in range(self.concurrency)]

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    def enqueue(self, job_id: str) -> None:
        if job_id in self._queued:
            return
        self._queued.add(job_id)
        self._queue.put_nowait(job_id)

    def queue_position(self, job_id: str) -> int:
        """1-based position among waiting jobs, 0 if it is running or not queued."""
        waiting = list(self._queue._queue)  # noqa: SLF001 - asyncio.Queue has no public peek
        try:
            return waiting.index(job_id) + 1
        except ValueError:
            return 0

    async def cancel(self, job_id: str) -> None:
        self._cancel.add(job_id)
        active = self._active.get(job_id)
        if active:
            client, prompt_id = active
            try:
                await client.cancel(prompt_id)
            except ComfyError as e:
                log.warning("cancel on worker failed: %s", e)

    # ---- main loop ------------------------------------------------------
    async def _loop(self) -> None:
        while True:
            job_id = await self._queue.get()
            self._queued.discard(job_id)
            try:
                await self._run_job(job_id)
            except asyncio.CancelledError:
                raise
            except JobCancelled:
                self._finish(job_id, "cancelled", stage="cancelled")
            except Exception as e:  # last-resort guard so one bad job never kills the loop
                log.exception("job %s crashed", job_id)
                self._finish(job_id, "failed", error=f"Unexpected error: {type(e).__name__}")
            finally:
                self._cancel.discard(job_id)
                self._active.pop(job_id, None)

    def _finish(self, job_id: str, status: str, error: str | None = None, stage: str | None = None) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job is None:
                return
            job.status = status
            job.error = error
            job.stage = stage or status
            if status in ("completed", "failed", "cancelled"):
                job.completed_at = datetime.now(timezone.utc)

    def _check_cancel(self, job_id: str) -> None:
        if job_id in self._cancel:
            raise JobCancelled

    # ---- job execution --------------------------------------------------
    async def _run_job(self, job_id: str) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job is None or job.status in TERMINAL and job.status != "no_worker":
                return
            job.status, job.stage, job.error = "running", "preparing", None
            task, model_id, settings = job.task, job.model_id, dict(job.settings)
            image_path = job.input_image_path
            negative = job.negative_prompt
            scene_ids = [s.id for s in job.scenes]

        model = self.registry.usable(model_id, task)
        w, h = planner.resolution_for(settings["aspect_ratio"], settings["quality"])
        steps = planner.steps_for(settings["quality"])
        job_dir = self.s.data_dir / "jobs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        n = len(scene_ids)

        for idx, scene_id in enumerate(scene_ids):
            self._check_cancel(job_id)
            with session_scope() as db:
                sc = db.get(Scene, scene_id)
                if sc.status == "done" and sc.output_path and Path(sc.output_path).is_file():
                    continue  # preserved from an earlier run
                sc.status, sc.error = "running", None
                prompt, seconds, number = sc.prompt, sc.seconds, sc.scene_number

            def on_pct(p: float, idx: int = idx) -> None:
                self._set_progress(job_id, (idx + p / 100.0) / n * 92.0, f"scene {idx + 1}/{n}")

            out = job_dir / f"scene_{number:02d}.mp4"
            ok = await self._generate_scene(
                job_id, model, task, prompt, negative, seconds, w, h, steps, image_path, out, on_pct
            )
            if not ok:  # no_worker or failed; _generate_scene already recorded why
                with session_scope() as db:
                    sc = db.get(Scene, scene_id)
                    sc.status = "failed" if sc.status == "running" else sc.status
                return
            with session_scope() as db:
                sc = db.get(Scene, scene_id)
                sc.status, sc.output_path = "done", str(out)

        self._check_cancel(job_id)
        self._set_progress(job_id, 94.0, "merging")
        with session_scope() as db:
            paths = [Path(s.output_path) for s in db.get(Job, job_id).scenes]
        final = job_dir / "final.mp4"
        try:
            if len(paths) == 1:
                info = await asyncio.to_thread(ffmpeg.validate_clip, paths[0])
                shutil.copyfile(paths[0], final)
            else:
                info = await asyncio.to_thread(ffmpeg.merge_clips, paths, final, w, h, model.fps)
        except ffmpeg.FFmpegError as e:
            self._finish(job_id, "failed", error=f"Video processing failed: {e}")
            return

        await self._register_video(job_id, final, info)
        self._set_progress(job_id, 100.0, "completed")
        self._finish(job_id, "completed", stage="completed")

    async def _register_video(self, job_id: str, final: Path, info: ffmpeg.VideoInfo) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            existing = db.scalar(select(Video).where(Video.job_id == job_id, Video.origin == "generated"))
            video = existing or Video(user_id=job.user_id, job_id=job_id, origin="generated")
            video.title = job.prompt[:60]
            video.file_path = str(final)
            video.duration = round(info.duration, 2)
            video.resolution = f"{info.width}x{info.height}"
            thumb = final.with_suffix(".jpg")
            try:
                await asyncio.to_thread(ffmpeg.make_thumbnail, final, thumb, min(0.5, info.duration / 2))
                video.thumbnail_path = str(thumb)
            except ffmpeg.FFmpegError:
                video.thumbnail_path = None
            db.add(video)

    def _set_progress(self, job_id: str, pct: float, stage: str) -> None:
        with session_scope() as db:
            job = db.get(Job, job_id)
            if job:
                job.progress = round(min(pct, 100.0), 1)
                job.stage = stage

    async def _generate_scene(
        self, job_id, model, task, prompt, negative, seconds, w, h, steps, image_path, out: Path, on_pct
    ) -> bool:
        tried: set[str] = set()
        last_error = ""
        for _attempt in range(MAX_WORKER_RETRIES + 1):
            self._check_cancel(job_id)
            worker = await self.manager.select(model, task, exclude=tried)
            if worker is None:
                msg = NO_WORKER_MESSAGE if not tried else f"{NO_WORKER_MESSAGE} (last error: {last_error})"
                self._finish(job_id, "no_worker", error=msg, stage="no_worker")
                return False
            tried.add(worker.id)
            with session_scope() as db:
                db.get(Job, job_id).worker_id = worker.id
            worker.active_jobs += 1
            client = worker.client()
            try:
                params = {
                    "prompt": prompt,
                    "negative": negative,
                    "width": w,
                    "height": h,
                    "length": planner.frame_count(seconds, model.fps),
                    "steps": steps,
                    "seed": random.randint(0, 2**31 - 1),
                    "fps": model.fps,
                    "prefix": f"freeai/{job_id[:8]}",
                }
                if task == "image_to_video":
                    img = Path(image_path or "")
                    if not img.is_file():
                        raise ComfyError("Input image is missing")
                    params["image"] = await client.upload_image(img.name, img.read_bytes(), "image/png")
                graph = build_prompt_graph(self.s.workflows_dir, model.workflows[task], params)
                prompt_id = await client.submit(graph)
                self._active[job_id] = (client, prompt_id)
                async for ev in client.watch(prompt_id, timeout=self.s.max_comfy_wait_seconds):
                    self._check_cancel(job_id)
                    if ev.kind == "progress" and ev.percent is not None:
                        on_pct(ev.percent)
                    elif ev.kind == "error":
                        raise ComfyError(ev.message or "Generation failed")
                    elif ev.kind == "interrupted":
                        raise JobCancelled
                files = await client.output_files(prompt_id)
                if not files:
                    raise ComfyError("Worker finished but produced no output file")
                data = await client.download(files[0])
                await self._save_output(files[0].filename, data, out)
                await client.free_memory()
                return True
            except ComfyUnavailable as e:
                last_error = str(e)
                self.manager.mark_offline(worker.id, last_error)  # retry on another worker
            except (ComfyError, ffmpeg.FFmpegError, KeyError, ValueError) as e:
                self._finish(job_id, "failed", error=str(e), stage="failed")
                return False
            finally:
                worker.active_jobs = max(0, worker.active_jobs - 1)
                self._active.pop(job_id, None)
        self._finish(job_id, "no_worker", error=f"{NO_WORKER_MESSAGE} (last error: {last_error})", stage="no_worker")
        return False

    async def _save_output(self, filename: str, data: bytes, out: Path) -> None:
        """Write the worker's file and make sure the scene ends up as a valid H.264 MP4."""
        raw = out.with_suffix(Path(filename).suffix or ".bin")
        raw.write_bytes(data)
        try:
            if raw.suffix.lower() == ".mp4":
                if raw != out:
                    raw.replace(out)
                await asyncio.to_thread(ffmpeg.validate_clip, out)
            else:
                await asyncio.to_thread(ffmpeg.to_h264_mp4, raw, out)
                await asyncio.to_thread(ffmpeg.validate_clip, out)
        finally:
            if raw != out:
                raw.unlink(missing_ok=True)

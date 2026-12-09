from __future__ import annotations

import asyncio
import json
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Job, Scene, User, Video
from ..db.session import get_db
from ..services import planner
from .deps import AppContext, current_user, current_user_header_or_query, get_ctx, owned_job
from .schemas import ImageUploadOut, JobCreate, JobOut, ProgressOut

router = APIRouter(tags=["jobs"])

ACTIVE = ("queued", "running")

_MAGIC = [(b"\xff\xd8\xff", "jpg"), (b"\x89PNG\r\n\x1a\n", "png")]


def _sniff_image(head: bytes) -> str | None:
    for magic, ext in _MAGIC:
        if head.startswith(magic):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def _video_id(db: Session, job_id: str) -> str | None:
    return db.scalar(select(Video.id).where(Video.job_id == job_id, Video.origin == "generated"))


def _job_out(db: Session, job: Job) -> JobOut:
    out = JobOut.model_validate(job)
    out.video_id = _video_id(db, job.id)
    return out


# ---- image upload (for image-to-video) ---------------------------------
@router.post("/uploads/image", response_model=ImageUploadOut, status_code=201)
async def upload_image(
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    ctx: AppContext = Depends(get_ctx),
):
    limit = ctx.settings.max_upload_mb * 1024 * 1024
    if file.content_type not in ctx.settings.allowed_image_types:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG or WebP images are allowed")
    chunks, size = [], 0
    while chunk := await file.read(256 * 1024):
        size += len(chunk)
        if size > limit:
            raise HTTPException(status_code=413, detail=f"Image larger than {ctx.settings.max_upload_mb} MB")
        chunks.append(chunk)
    data = b"".join(chunks)
    ext = _sniff_image(data[:16])
    if ext is None:  # do not trust the client's content-type header
        raise HTTPException(status_code=415, detail="File is not a valid JPEG, PNG or WebP image")
    image_id = secrets.token_hex(16)
    folder = ctx.settings.data_dir / "uploads" / user.id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{image_id}.{ext}").write_bytes(data)
    return ImageUploadOut(image_id=image_id, size_bytes=size)


def _find_upload(ctx: AppContext, user: User, image_id: str) -> Path | None:
    if not image_id.isalnum():
        return None
    folder = ctx.settings.data_dir / "uploads" / user.id
    for ext in ("jpg", "png", "webp"):
        p = folder / f"{image_id}.{ext}"
        if p.is_file():
            return p
    return None


# ---- jobs ---------------------------------------------------------------
@router.post("/jobs", response_model=JobOut, status_code=201)
async def create_job(
    body: JobCreate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    ctx: AppContext = Depends(get_ctx),
):
    try:
        model = ctx.registry.usable(body.model_id, body.task)
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown model")
    except (PermissionError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))

    active = db.scalar(select(func.count()).select_from(Job).where(Job.user_id == user.id, Job.status.in_(ACTIVE)))
    if active >= ctx.settings.max_active_jobs_per_user:
        raise HTTPException(status_code=429,
                            detail=f"You can have {ctx.settings.max_active_jobs_per_user} active jobs at a time")

    image_path = None
    if body.task == "image_to_video":
        if not body.image_id:
            raise HTTPException(status_code=422, detail="image_id is required for image_to_video")
        p = _find_upload(ctx, user, body.image_id)
        if p is None:
            raise HTTPException(status_code=422, detail="Uploaded image not found")
        image_path = str(p)

    prompt = planner.compose_prompt(body.prompt, body.style, body.camera, body.lighting, body.character)
    lengths = planner.split_duration(body.duration, model.max_clip_seconds)
    job = Job(
        user_id=user.id, task=body.task, prompt=prompt, negative_prompt=body.negative_prompt,
        model_id=model.id, duration=body.duration, input_image_path=image_path,
        settings={"aspect_ratio": body.aspect_ratio, "quality": body.quality, "style": body.style},
    )
    # Durations longer than the model's clip limit become several scenes that share the prompt.
    # For image-to-video every scene starts from the same uploaded image.
    job.scenes = [Scene(scene_number=i + 1, prompt=prompt, seconds=s) for i, s in enumerate(lengths)]
    db.add(job)
    db.commit()
    ctx.runner.enqueue(job.id)
    return _job_out(db, job)


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(user: User = Depends(current_user), db: Session = Depends(get_db), limit: int = 50):
    rows = db.scalars(select(Job).where(Job.user_id == user.id).order_by(Job.created_at.desc()).limit(min(limit, 100)))
    return [_job_out(db, j) for j in rows]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _job_out(db, owned_job(job_id, user, db))


def _progress(db: Session, ctx: AppContext, job: Job) -> ProgressOut:
    done = sum(1 for s in job.scenes if s.status == "done")
    eta = None
    if job.status == "running" and job.progress >= 5:
        created = job.created_at if job.created_at.tzinfo else job.created_at.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(timezone.utc) - created).total_seconds()
        eta = int(elapsed * (100 - job.progress) / job.progress)
    return ProgressOut(
        job_id=job.id, status=job.status, stage=job.stage, progress=job.progress,
        queue_position=ctx.runner.queue_position(job.id), estimated_seconds=eta,
        model_id=job.model_id, worker_id=job.worker_id, scenes_done=done, scenes_total=len(job.scenes),
        error=job.error, video_id=_video_id(db, job.id),
    )


@router.get("/jobs/{job_id}/progress", response_model=ProgressOut)
def job_progress(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db),
                 ctx: AppContext = Depends(get_ctx)):
    return _progress(db, ctx, owned_job(job_id, user, db))


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, user: User = Depends(current_user_header_or_query),
                     db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    """Server-Sent Events stream of ProgressOut until the job reaches a final state."""
    owned_job(job_id, user, db)

    async def gen():
        last = None
        deadline = time.monotonic() + 3600
        while time.monotonic() < deadline:
            db.expire_all()
            job = db.get(Job, job_id)
            if job is None:
                return
            data = _progress(db, ctx, job).model_dump_json()
            if data != last:
                yield f"data: {data}\n\n"
                last = data
            if job.status in ("completed", "failed", "cancelled", "no_worker"):
                return
            await asyncio.sleep(1.0)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/jobs/{job_id}/cancel", response_model=JobOut)
async def cancel_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db),
                     ctx: AppContext = Depends(get_ctx)):
    job = owned_job(job_id, user, db)
    if job.status not in (*ACTIVE, "no_worker"):
        raise HTTPException(status_code=409, detail=f"Job is already {job.status}")
    was_running = job.status == "running"
    job.status, job.stage, job.completed_at = "cancelled", "cancelled", datetime.now(timezone.utc)
    db.commit()
    if was_running:
        await ctx.runner.cancel(job_id)
    return _job_out(db, job)


@router.post("/jobs/{job_id}/retry", response_model=JobOut)
def retry_job(job_id: str, user: User = Depends(current_user), db: Session = Depends(get_db),
              ctx: AppContext = Depends(get_ctx)):
    """Manual retry, e.g. once a free GPU worker is available. Finished scenes are kept."""
    job = owned_job(job_id, user, db)
    if job.status not in ("no_worker", "failed", "cancelled"):
        raise HTTPException(status_code=409, detail=f"Job is {job.status}; nothing to retry")
    for s in job.scenes:
        if s.status != "done":
            s.status, s.error = "pending", None
    job.status, job.stage, job.error, job.completed_at = "queued", "queued", None, None
    db.commit()
    ctx.runner.enqueue(job.id)
    return _job_out(db, job)


@router.post("/jobs/{job_id}/scenes/{scene_number}/regenerate", response_model=JobOut)
def regenerate_scene(job_id: str, scene_number: int, user: User = Depends(current_user),
                     db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    """Redo one scene without touching the other completed scenes."""
    job = owned_job(job_id, user, db)
    if job.status in ACTIVE:
        raise HTTPException(status_code=409, detail="Job is still running")
    scene = next((s for s in job.scenes if s.scene_number == scene_number), None)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    if scene.output_path:
        Path(scene.output_path).unlink(missing_ok=True)
    scene.status, scene.output_path, scene.error = "pending", None, None
    job.status, job.stage, job.error, job.completed_at = "queued", "queued", None, None
    db.commit()
    ctx.runner.enqueue(job.id)
    return _job_out(db, job)


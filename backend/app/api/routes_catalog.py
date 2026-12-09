"""Models, workers, health and storyboards."""
from __future__ import annotations

import shutil

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db.models import Job, Scene, Storyboard, User
from ..db.session import get_db
from ..providers.manager import check_compatibility
from ..services import planner
from ..services.llm import write_storyboard
from .deps import AppContext, current_user, get_ctx
from .schemas import SceneEdit, StoryboardCreate, StoryboardGenerate, StoryboardOut

router = APIRouter(tags=["catalog"])

VERSION = "0.1.0"


@router.get("/health")
async def health(db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "version": VERSION,
        "database": db_ok,
        "ffmpeg": shutil.which(ctx.settings.ffmpeg_bin) is not None,
        "models_enabled": [m.id for m in ctx.registry.all() if m.enabled],
    }


@router.get("/models")
async def list_models(user: User = Depends(current_user), ctx: AppContext = Depends(get_ctx)):
    """Registry entries with, for each, whether any online worker can run it right now."""
    states = await ctx.manager.refresh_all()
    out = []
    for m in ctx.registry.all():
        item = m.to_public()
        runnable_now = {}
        for task in item["runnable_tasks"]:
            runnable_now[task] = any(not check_compatibility(s, m, task) for s in states)
        item["available_now"] = runnable_now
        out.append(item)
    return out


@router.get("/workers")
async def list_workers(user: User = Depends(current_user), ctx: AppContext = Depends(get_ctx)):
    states = await ctx.manager.refresh_all()
    return [s.public() for s in states]


@router.get("/workers/status")
async def workers_status(ctx: AppContext = Depends(get_ctx)):
    """Public, secret-free summary for the home screen: is any free GPU available right now?"""
    await ctx.manager.refresh_all()
    summary = ctx.manager.status_summary()
    summary["queue_length"] = len(ctx.runner._queue._queue)  # noqa: SLF001
    return summary


# ---- storyboards --------------------------------------------------------
def _sb_out(sb: Storyboard) -> StoryboardOut:
    return StoryboardOut(id=sb.id, story=sb.story, character=sb.character, model_id=sb.model_id,
                         scenes=[SceneEdit(**s) for s in sb.scenes], job_id=sb.job_id)


@router.post("/storyboards", response_model=StoryboardOut, status_code=201)
async def create_storyboard(body: StoryboardCreate, user: User = Depends(current_user),
                            db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    try:
        model = ctx.registry.usable(body.model_id, "text_to_video")
    except KeyError:
        raise HTTPException(status_code=404, detail="Unknown model")
    except (PermissionError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))
    board = await write_storyboard(body.story, body.duration, model.max_clip_seconds, body.character, body.style)
    sb = Storyboard(
        user_id=user.id, story=body.story, character=board.character, model_id=model.id,
        settings={"duration": body.duration, "aspect_ratio": body.aspect_ratio,
                  "quality": body.quality, "style": body.style},
        scenes=[{"scene_number": s.scene_number, "prompt": s.prompt, "seconds": s.seconds} for s in board.scenes],
    )
    db.add(sb)
    db.commit()
    return _sb_out(sb)


@router.post("/storyboards/{storyboard_id}/generate", response_model=dict, status_code=201)
async def generate_storyboard(storyboard_id: str, body: StoryboardGenerate,
                              user: User = Depends(current_user), db: Session = Depends(get_db),
                              ctx: AppContext = Depends(get_ctx)):
    from sqlalchemy import func, select

    sb = db.get(Storyboard, storyboard_id)
    if sb is None or sb.user_id != user.id:
        raise HTTPException(status_code=404, detail="Storyboard not found")
    if sb.job_id:
        raise HTTPException(status_code=409, detail="Storyboard already generated", headers={"X-Job-Id": sb.job_id})
    active = db.scalar(select(func.count()).select_from(Job).where(
        Job.user_id == user.id, Job.status.in_(("queued", "running"))))
    if active >= ctx.settings.max_active_jobs_per_user:
        raise HTTPException(status_code=429, detail="Too many active jobs")
    try:
        model = ctx.registry.usable(sb.model_id, "text_to_video")
    except (KeyError, PermissionError, ValueError) as e:
        raise HTTPException(status_code=422, detail=str(e))

    scenes = [s.model_dump() for s in body.scenes] if body.scenes else sb.scenes
    scenes = sorted(scenes, key=lambda s: s["scene_number"])
    total = sum(s["seconds"] for s in scenes)
    if total > planner.MAX_TOTAL_SECONDS:
        raise HTTPException(status_code=422, detail=f"Total length {total}s exceeds {planner.MAX_TOTAL_SECONDS}s")
    if any(s["seconds"] > model.max_clip_seconds for s in scenes):
        raise HTTPException(status_code=422,
                            detail=f"A scene is longer than this model's {model.max_clip_seconds}s clip limit")

    job = Job(
        user_id=user.id, task="text_to_video", prompt=sb.story[:1000], negative_prompt=body.negative_prompt,
        model_id=model.id, duration=total,
        settings={"aspect_ratio": sb.settings["aspect_ratio"], "quality": sb.settings["quality"],
                  "style": sb.settings.get("style"), "storyboard_id": sb.id},
    )
    job.scenes = [Scene(scene_number=i + 1, prompt=s["prompt"], seconds=s["seconds"]) for i, s in enumerate(scenes)]
    db.add(job)
    db.flush()
    sb.job_id = job.id
    db.commit()
    ctx.runner.enqueue(job.id)
    return {"job_id": job.id, "scenes": len(scenes), "duration": total}

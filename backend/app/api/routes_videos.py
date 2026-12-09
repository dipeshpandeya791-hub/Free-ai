from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import User, Video
from ..db.session import get_db
from ..services import ffmpeg
from .deps import AppContext, current_user, current_user_header_or_query, get_ctx
from .schemas import MergeIn, TrimIn, VideoOut

router = APIRouter(prefix="/videos", tags=["videos"])


def _owned(db: Session, user: User, video_id: str) -> Video:
    v = db.get(Video, video_id)
    if v is None or v.user_id != user.id:
        raise HTTPException(status_code=404, detail="Video not found")
    return v


def _new_path(ctx: AppContext, video_id: str) -> Path:
    d = ctx.settings.data_dir / "videos"
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{video_id}.mp4"


def _store(db: Session, ctx: AppContext, user: User, dst: Path, info: ffmpeg.VideoInfo, title: str) -> Video:
    thumb = dst.with_suffix(".jpg")
    try:
        ffmpeg.make_thumbnail(dst, thumb, min(0.5, info.duration / 2))
        thumb_path = str(thumb)
    except ffmpeg.FFmpegError:
        thumb_path = None
    v = Video(user_id=user.id, title=title, file_path=str(dst), thumbnail_path=thumb_path,
              duration=round(info.duration, 2), resolution=f"{info.width}x{info.height}", origin="edited")
    db.add(v)
    db.commit()
    return v


@router.get("", response_model=list[VideoOut])
def list_videos(user: User = Depends(current_user), db: Session = Depends(get_db),
                origin: str | None = None, limit: int = 100):
    q = select(Video).where(Video.user_id == user.id)
    if origin in ("generated", "edited"):
        q = q.where(Video.origin == origin)
    return list(db.scalars(q.order_by(Video.created_at.desc()).limit(min(limit, 200))))


@router.get("/{video_id}", response_model=VideoOut)
def get_video(video_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _owned(db, user, video_id)


@router.get("/{video_id}/file")
def video_file(video_id: str, user: User = Depends(current_user_header_or_query), db: Session = Depends(get_db)):
    v = _owned(db, user, video_id)
    p = Path(v.file_path)
    if not p.is_file():
        raise HTTPException(status_code=410, detail="Video file is no longer available")
    return FileResponse(p, media_type="video/mp4", filename=f"free-ai-{v.id[:8]}.mp4")


@router.get("/{video_id}/thumbnail")
def video_thumbnail(video_id: str, user: User = Depends(current_user_header_or_query),
                    db: Session = Depends(get_db)):
    v = _owned(db, user, video_id)
    if not v.thumbnail_path or not Path(v.thumbnail_path).is_file():
        raise HTTPException(status_code=404, detail="No thumbnail")
    return FileResponse(v.thumbnail_path, media_type="image/jpeg")


@router.delete("/{video_id}", status_code=204)
def delete_video(video_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _owned(db, user, video_id)
    for p in (v.file_path, v.thumbnail_path):
        if p:
            Path(p).unlink(missing_ok=True)
    db.delete(v)
    db.commit()


@router.post("/merge", response_model=VideoOut, status_code=201)
async def merge(body: MergeIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                ctx: AppContext = Depends(get_ctx)):
    videos = [_owned(db, user, vid) for vid in body.video_ids]
    paths = [Path(v.file_path) for v in videos]
    try:
        first = await asyncio.to_thread(ffmpeg.probe, paths[0])
        out = _new_path(ctx, "merge_" + videos[0].id[:8] + "_" + videos[-1].id[:8])
        info = await asyncio.to_thread(ffmpeg.merge_clips, paths, out, first.width, first.height,
                                       round(first.fps) or 24)
    except ffmpeg.FFmpegError as e:
        raise HTTPException(status_code=422, detail=f"Could not merge: {e}")
    return _store(db, ctx, user, out, info, body.title)


@router.post("/{video_id}/trim", response_model=VideoOut, status_code=201)
async def trim(video_id: str, body: TrimIn, user: User = Depends(current_user),
               db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    v = _owned(db, user, video_id)
    if body.end <= body.start or body.end > v.duration + 0.05:
        raise HTTPException(status_code=422, detail="Invalid trim range")
    out = _new_path(ctx, f"trim_{v.id[:8]}_{int(body.start * 1000)}_{int(body.end * 1000)}")
    try:
        await asyncio.to_thread(ffmpeg.trim, Path(v.file_path), out, body.start, body.end)
        info = await asyncio.to_thread(ffmpeg.validate_clip, out)
    except ffmpeg.FFmpegError as e:
        raise HTTPException(status_code=422, detail=f"Could not trim: {e}")
    return _store(db, ctx, user, out, info, body.title or v.title)

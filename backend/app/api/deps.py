from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Query, Request
from sqlalchemy.orm import Session

from ..core.config import Settings
from ..core.security import RateLimiter, decode_access_token
from ..db.models import Job, User
from ..db.session import get_db
from ..providers.manager import WorkerManager
from ..services.registry import ModelRegistry
from ..services.runner import JobRunner


@dataclass
class AppContext:
    settings: Settings
    registry: ModelRegistry
    manager: WorkerManager
    runner: JobRunner
    limiter: RateLimiter
    auth_limiter: RateLimiter


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx


def _user_from_token(db: Session, token: str | None) -> User:
    uid = decode_access_token(token) if token else None
    user = db.get(User, uid) if uid else None
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or missing token",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


def current_user(
    authorization: str | None = Header(default=None), db: Session = Depends(get_db)
) -> User:
    token = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else None
    return _user_from_token(db, token)


def current_user_header_or_query(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> User:
    """For SSE and media endpoints where players cannot always set headers."""
    t = authorization[7:] if authorization and authorization.lower().startswith("bearer ") else token
    return _user_from_token(db, t)


def owned_job(job_id: str, user: User, db: Session) -> Job:
    job = db.get(Job, job_id)
    # Same 404 for "missing" and "someone else's" so job ids cannot be probed.
    if job is None or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    return job

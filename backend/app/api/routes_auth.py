from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.security import create_access_token, hash_password, verify_password
from ..db.models import User
from ..db.session import get_db
from .deps import AppContext, current_user, get_ctx
from .schemas import LoginIn, RegisterIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])

# Verifying against this when the user does not exist keeps login timing uniform.
_DUMMY_HASH = hash_password("not-a-real-password")


def _limit(request: Request, ctx: AppContext) -> None:
    ip = request.client.host if request.client else "unknown"
    if not ctx.auth_limiter.allow(f"auth:{ip}"):
        raise HTTPException(status_code=429, detail="Too many attempts, slow down")


def _token(user: User) -> TokenOut:
    return TokenOut(access_token=create_access_token(user.id), user_id=user.id,
                    username=user.username, is_guest=user.is_guest)


@router.post("/guest", response_model=TokenOut)
def guest(request: Request, db: Session = Depends(get_db), ctx: AppContext = Depends(get_ctx)):
    """Anonymous account so the app is usable with no sign-up. Can be upgraded later."""
    _limit(request, ctx)
    user = User(username="guest_" + secrets.token_hex(5), is_guest=True)
    db.add(user)
    db.commit()
    return _token(user)


@router.post("/register", response_model=TokenOut, status_code=201)
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db),
             ctx: AppContext = Depends(get_ctx)):
    _limit(request, ctx)
    clash = db.scalar(select(User).where(
        (User.username == body.username) | ((User.email == body.email) if body.email else False)))
    if clash:
        raise HTTPException(status_code=409, detail="Username or email already in use")
    user = User(username=body.username, email=body.email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return _token(user)


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, db: Session = Depends(get_db),
          ctx: AppContext = Depends(get_ctx)):
    _limit(request, ctx)
    user = db.scalar(select(User).where(User.username == body.username))
    ok = verify_password(body.password, user.password_hash if user and user.password_hash else _DUMMY_HASH)
    if not user or not ok:
        raise HTTPException(status_code=401, detail="Wrong username or password")
    return _token(user)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user

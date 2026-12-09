from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Task = Literal["text_to_video", "image_to_video"]
AspectRatio = Literal["9:16", "16:9", "1:1"]
Quality = Literal["fast", "balanced", "high"]
Style = Literal["cinematic", "realistic", "3d_cartoon", "anime", "fantasy", "documentary", "sci_fi"]
Duration = Literal[5, 10, 15, 30, 60]


# ---- auth ---------------------------------------------------------------
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_.-]+$")
    email: str | None = Field(default=None, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: str
    username: str
    is_guest: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    username: str
    email: str | None
    is_guest: bool
    created_at: datetime


# ---- jobs ---------------------------------------------------------------
class JobCreate(BaseModel):
    task: Task = "text_to_video"
    prompt: str = Field(min_length=3, max_length=1000)
    negative_prompt: str = Field(default="", max_length=1000)
    model_id: str = Field(max_length=64)
    duration: Duration = 10
    aspect_ratio: AspectRatio = "16:9"
    quality: Quality = "balanced"
    style: Style | None = None
    camera: str | None = Field(default=None, max_length=120)
    lighting: str | None = Field(default=None, max_length=120)
    character: str | None = Field(default=None, max_length=400)
    image_id: str | None = Field(default=None, max_length=64)

    @field_validator("prompt")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("prompt too short")
        return v


class SceneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    scene_number: int
    prompt: str
    seconds: int
    status: str
    error: str | None = None


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    task: str
    prompt: str
    model_id: str
    status: str
    duration: int
    progress: float
    stage: str
    error: str | None
    worker_id: str | None
    created_at: datetime
    completed_at: datetime | None
    scenes: list[SceneOut] = []
    video_id: str | None = None


class ProgressOut(BaseModel):
    job_id: str
    status: str
    stage: str
    progress: float
    queue_position: int
    estimated_seconds: int | None
    model_id: str
    worker_id: str | None
    scenes_done: int
    scenes_total: int
    error: str | None
    video_id: str | None = None


# ---- storyboards --------------------------------------------------------
class StoryboardCreate(BaseModel):
    story: str = Field(min_length=10, max_length=4000)
    model_id: str = Field(max_length=64)
    duration: Duration = 30
    aspect_ratio: AspectRatio = "16:9"
    quality: Quality = "balanced"
    style: Style | None = None
    character: str = Field(default="", max_length=400)


class SceneEdit(BaseModel):
    scene_number: int = Field(ge=1, le=60)
    prompt: str = Field(min_length=3, max_length=1000)
    seconds: int = Field(ge=1, le=30)


class StoryboardOut(BaseModel):
    id: str
    story: str
    character: str
    model_id: str
    scenes: list[SceneEdit]
    job_id: str | None


class StoryboardGenerate(BaseModel):
    scenes: list[SceneEdit] | None = None  # optionally the user's edited scenes
    negative_prompt: str = Field(default="", max_length=1000)


# ---- videos -------------------------------------------------------------
class VideoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    job_id: str | None
    title: str
    duration: float
    resolution: str
    origin: str
    created_at: datetime


class MergeIn(BaseModel):
    video_ids: list[str] = Field(min_length=2, max_length=20)
    title: str = Field(default="Merged video", max_length=200)


class TrimIn(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    title: str | None = Field(default=None, max_length=200)


class ImageUploadOut(BaseModel):
    image_id: str
    size_bytes: int

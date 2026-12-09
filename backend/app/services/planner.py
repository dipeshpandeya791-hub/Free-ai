"""Pure planning helpers: resolution, frame counts, clip splitting, storyboards.

No third-party dependencies so this module is trivially unit-testable.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

ASPECT_RATIOS = ("9:16", "16:9", "1:1")
QUALITIES = ("fast", "balanced", "high")
DURATIONS = (5, 10, 15, 30, 60)
MAX_TOTAL_SECONDS = 60

# Base long-edge sizes (multiples of 32, which LTX / Wan / Hunyuan all accept).
_BASE_SIZES: dict[str, tuple[int, int]] = {
    "16:9": (768, 448),
    "9:16": (448, 768),
    "1:1": (512, 512),
}
_QUALITY_SCALE = {"fast": 0.75, "balanced": 1.0, "high": 1.25}
_QUALITY_STEPS = {"fast": 20, "balanced": 30, "high": 40}

STYLE_PROMPTS = {
    "cinematic": "cinematic film still, dramatic lighting, shallow depth of field, 35mm",
    "realistic": "photorealistic, natural lighting, highly detailed",
    "3d_cartoon": "3D animated cartoon style, vibrant colors, smooth shading",
    "anime": "anime style, detailed line art, expressive, studio quality",
    "fantasy": "epic fantasy scene, magical atmosphere, painterly detail",
    "documentary": "documentary footage, handheld camera, natural light",
    "sci_fi": "science fiction, futuristic, neon lighting, high-tech",
}


def _round32(v: float) -> int:
    return max(256, int(round(v / 32.0)) * 32)


def resolution_for(aspect_ratio: str, quality: str) -> tuple[int, int]:
    if aspect_ratio not in _BASE_SIZES:
        raise ValueError(f"Unsupported aspect ratio: {aspect_ratio}")
    if quality not in _QUALITY_SCALE:
        raise ValueError(f"Unsupported quality: {quality}")
    w, h = _BASE_SIZES[aspect_ratio]
    s = _QUALITY_SCALE[quality]
    return _round32(w * s), _round32(h * s)


def steps_for(quality: str) -> int:
    return _QUALITY_STEPS[quality]


def frame_count(seconds: float, fps: int, step: int = 8) -> int:
    """Frame count in the 8n+1 form that LTX-style latent video models expect."""
    if seconds <= 0 or fps <= 0:
        raise ValueError("seconds and fps must be positive")
    n = max(1, round(seconds * fps / step))
    return n * step + 1


def split_duration(total_seconds: int, max_clip_seconds: int) -> list[int]:
    """Split a target duration into clip lengths no longer than the model limit."""
    if total_seconds <= 0:
        raise ValueError("duration must be positive")
    if total_seconds > MAX_TOTAL_SECONDS:
        raise ValueError(f"duration exceeds {MAX_TOTAL_SECONDS}s limit")
    if max_clip_seconds <= 0:
        raise ValueError("max_clip_seconds must be positive")
    clips = math.ceil(total_seconds / max_clip_seconds)
    base, extra = divmod(total_seconds, clips)
    return [base + (1 if i < extra else 0) for i in range(clips)]


def compose_prompt(
    prompt: str,
    style: str | None = None,
    camera: str | None = None,
    lighting: str | None = None,
    character: str | None = None,
) -> str:
    parts = [prompt.strip()]
    if character:
        parts.append(character.strip())
    if camera:
        parts.append(f"camera: {camera.strip()}")
    if lighting:
        parts.append(f"lighting: {lighting.strip()}")
    if style and style in STYLE_PROMPTS:
        parts.append(STYLE_PROMPTS[style])
    return ", ".join(p for p in parts if p)


@dataclass
class SceneDraft:
    scene_number: int
    prompt: str
    seconds: int


@dataclass
class Storyboard:
    story: str
    character: str
    scenes: list[SceneDraft] = field(default_factory=list)


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def build_storyboard(
    story: str,
    total_seconds: int,
    max_clip_seconds: int,
    character: str = "",
    style: str | None = None,
) -> Storyboard:
    """Rule-based storyboard: map story sentences onto clip-length scenes.

    This is the offline default. An optional LLM adapter (see services/llm.py)
    can produce richer scene text; this function is also its fallback.
    Character text is repeated verbatim in every scene prompt. That helps
    consistency but does not guarantee it.
    """
    story = story.strip()
    if not story:
        raise ValueError("story is empty")
    lengths = split_duration(total_seconds, max_clip_seconds)
    sentences = [s.strip() for s in _SENT_SPLIT.split(story) if s.strip()] or [story]

    n = len(lengths)
    groups: list[list[str]] = [[] for _ in range(n)]
    for i, sentence in enumerate(sentences):
        groups[min(n - 1, i * n // len(sentences))].append(sentence)
    # More scenes than sentences: reuse the story for empty groups so no scene is blank.
    for i, g in enumerate(groups):
        if not g:
            g.append(sentences[min(i, len(sentences) - 1)])

    scenes = []
    for i, (g, secs) in enumerate(zip(groups, lengths), start=1):
        text = " ".join(g)
        text = compose_prompt(text, style=style, character=character)
        scenes.append(SceneDraft(scene_number=i, prompt=text, seconds=secs))
    return Storyboard(story=story, character=character, scenes=scenes)

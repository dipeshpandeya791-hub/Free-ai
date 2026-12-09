"""Optional storyboard writer using any OpenAI-compatible chat endpoint.

Fully optional: point FREEAI_LLM_BASE_URL at a free or self-hosted server (e.g. Ollama's
/v1 endpoint). With nothing configured, or on any failure, callers use the rule-based
planner in services/planner.py. No paid key is ever required.
"""
from __future__ import annotations

import json
import logging

import httpx

from ..core.config import get_settings
from .planner import SceneDraft, Storyboard, build_storyboard, compose_prompt

log = logging.getLogger("freeai.llm")

_SYSTEM = (
    "You are a film storyboard writer. Reply with JSON only: "
    '{"character": "<one fixed visual description of the main character>", '
    '"scenes": ["<visual description of scene 1>", ...]}. '
    "Each scene must be a single concrete visual shot description, no dialogue."
)


async def write_storyboard(
    story: str, total_seconds: int, max_clip_seconds: int, character: str = "", style: str | None = None
) -> Storyboard:
    s = get_settings()
    fallback = build_storyboard(story, total_seconds, max_clip_seconds, character, style)
    if not (s.llm_base_url and s.llm_model):
        return fallback
    n = len(fallback.scenes)
    headers = {"Authorization": f"Bearer {s.llm_api_key}"} if s.llm_api_key else {}
    body = {
        "model": s.llm_model,
        "messages": [
            {"role": "system", "content": _SYSTEM},
            {"role": "user", "content": f"Story: {story}\nCharacter hint: {character or 'none'}\nWrite exactly {n} scenes."},
        ],
        "temperature": 0.7,
    }
    try:
        async with httpx.AsyncClient(timeout=60, headers=headers) as c:
            r = await c.post(s.llm_base_url.rstrip("/") + "/chat/completions", json=body)
            r.raise_for_status()
            text = r.json()["choices"][0]["message"]["content"]
        start, end = text.find("{"), text.rfind("}")
        data = json.loads(text[start : end + 1])
        scenes_text = [str(x) for x in data["scenes"]]
        if len(scenes_text) != n:
            raise ValueError("wrong scene count")
        char = str(data.get("character") or character)
        scenes = [
            SceneDraft(i + 1, compose_prompt(t, style=style, character=char), fallback.scenes[i].seconds)
            for i, t in enumerate(scenes_text)
        ]
        return Storyboard(story=story, character=char, scenes=scenes)
    except Exception as e:  # any LLM failure degrades to the offline planner
        log.warning("LLM storyboard failed, using rule-based planner: %s", e)
        return fallback

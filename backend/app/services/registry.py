"""Model registry: loads models.json and checks compatibility against workers.

Models are never downloaded here. Enabling a model is an explicit admin action
(FREEAI_ENABLED_MODELS), made after the code and weight licenses were reviewed.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class ModelSpec:
    id: str
    name: str
    repository_url: str
    version: str
    license: dict[str, Any]
    tasks: list[str]
    min_gpu_memory_gb: int
    resolutions: list[str]
    max_clip_seconds: int
    fps: int
    workflows: dict[str, str]
    required_models: list[str] = field(default_factory=list)
    required_nodes: list[str] = field(default_factory=list)
    required_nodes_by_task: dict[str, list[str]] = field(default_factory=dict)
    weights_url: str = ""
    enabled: bool = False

    def nodes_for(self, task: str) -> list[str]:
        return list(dict.fromkeys(self.required_nodes + self.required_nodes_by_task.get(task, [])))

    def status(self) -> str:
        """Compatibility status that does not depend on any worker."""
        if not self.enabled:
            return "disabled"
        if not self.workflows:
            return "workflow_missing"
        return "ready"

    def to_public(self) -> dict[str, Any]:
        tasks = [t for t in self.tasks if t in self.workflows]
        return {
            "id": self.id,
            "name": self.name,
            "repository_url": self.repository_url,
            "version": self.version,
            "license": self.license,
            "tasks": self.tasks,
            "runnable_tasks": tasks,
            "min_gpu_memory_gb": self.min_gpu_memory_gb,
            "resolutions": self.resolutions,
            "max_clip_seconds": self.max_clip_seconds,
            "workflow_ids": self.workflows,
            "required_nodes": self.required_nodes,
            "enabled": self.enabled,
            "status": self.status(),
        }


class ModelRegistry:
    def __init__(self, models: list[ModelSpec]):
        self._models = {m.id: m for m in models}

    @classmethod
    def load(cls, path: Path, enabled_ids: list[str]) -> "ModelRegistry":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        models = []
        for m in raw["models"]:
            models.append(
                ModelSpec(
                    id=m["id"],
                    name=m["name"],
                    repository_url=m["repository_url"],
                    weights_url=m.get("weights_url", ""),
                    version=m["version"],
                    license=m["license"],
                    tasks=m["tasks"],
                    min_gpu_memory_gb=m["min_gpu_memory_gb"],
                    resolutions=m["resolutions"],
                    max_clip_seconds=m["max_clip_seconds"],
                    fps=m["fps"],
                    workflows=m.get("workflows", {}),
                    required_models=m.get("required_models", []),
                    required_nodes=m.get("required_nodes", []),
                    required_nodes_by_task=m.get("required_nodes_by_task", {}),
                    enabled=m["id"] in enabled_ids,
                )
            )
        return cls(models)

    def all(self) -> list[ModelSpec]:
        return list(self._models.values())

    def get(self, model_id: str) -> ModelSpec | None:
        return self._models.get(model_id)

    def usable(self, model_id: str, task: str) -> ModelSpec:
        m = self.get(model_id)
        if m is None:
            raise KeyError(f"Unknown model: {model_id}")
        if not m.enabled:
            raise PermissionError(f"Model {model_id} is not enabled by the administrator")
        if task not in m.tasks or task not in m.workflows:
            raise ValueError(f"Model {model_id} has no workflow for task {task}")
        return m

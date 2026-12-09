"""Turns a stored ComfyUI API-format workflow into a ready-to-submit prompt graph."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

# workflow id -> parameter -> list of (node_id, input_name)
BINDINGS: dict[str, dict[str, list[tuple[str, str]]]] = {
    "ltx_t2v": {
        "prompt": [("3", "text")],
        "negative": [("4", "text")],
        "width": [("6", "width")],
        "height": [("6", "height")],
        "length": [("6", "length")],
        "steps": [("7", "steps")],
        "seed": [("9", "noise_seed")],
        "fps": [("5", "frame_rate"), ("11", "fps")],
        "checkpoint": [("1", "ckpt_name")],
        "prefix": [("12", "filename_prefix")],
    },
    "ltx_i2v": {
        "prompt": [("3", "text")],
        "negative": [("4", "text")],
        "width": [("14", "width")],
        "height": [("14", "height")],
        "length": [("14", "length")],
        "steps": [("7", "steps")],
        "seed": [("9", "noise_seed")],
        "fps": [("5", "frame_rate"), ("11", "fps")],
        "checkpoint": [("1", "ckpt_name")],
        "prefix": [("12", "filename_prefix")],
        "image": [("13", "image")],
    },
}


def load_workflow(workflows_dir: Path, workflow_id: str) -> dict[str, Any]:
    path = Path(workflows_dir) / f"{workflow_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Workflow not found: {workflow_id}")
    return json.loads(path.read_text(encoding="utf-8"))


def build_prompt_graph(
    workflows_dir: Path, workflow_id: str, params: dict[str, Any]
) -> dict[str, Any]:
    """Return a deep copy of the workflow with `params` injected. Unknown params raise."""
    bindings = BINDINGS.get(workflow_id)
    if bindings is None:
        raise KeyError(f"No parameter bindings for workflow {workflow_id}")
    graph = copy.deepcopy(load_workflow(workflows_dir, workflow_id))
    for name, value in params.items():
        if name not in bindings:
            raise KeyError(f"Workflow {workflow_id} has no parameter '{name}'")
        for node_id, input_name in bindings[name]:
            if node_id not in graph:
                raise KeyError(f"Workflow {workflow_id}: node {node_id} missing")
            graph[node_id]["inputs"][input_name] = value
    return graph


def required_node_classes(graph: dict[str, Any]) -> set[str]:
    return {n["class_type"] for n in graph.values() if isinstance(n, dict) and "class_type" in n}

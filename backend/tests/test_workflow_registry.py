import json
from pathlib import Path

import pytest
from app.services.registry import ModelRegistry
from app.services.workflow_builder import BINDINGS, build_prompt_graph, load_workflow, required_node_classes

WF = Path(__file__).resolve().parents[1] / "app" / "workflows"


def _refs_valid(graph):
    ids = set(graph)
    for nid, node in graph.items():
        for v in node["inputs"].values():
            if isinstance(v, list):
                assert v[0] in ids, f"node {nid} references missing node {v[0]}"


@pytest.mark.parametrize("wf", ["ltx_t2v", "ltx_i2v"])
def test_workflow_graphs_are_consistent(wf):
    g = load_workflow(WF, wf)
    _refs_valid(g)
    assert all("class_type" in n and "inputs" in n for n in g.values())
    for param, targets in BINDINGS[wf].items():
        for node_id, inp in targets:
            assert node_id in g and inp in g[node_id]["inputs"], f"{wf}: bad binding {param}"


def test_build_injects_and_does_not_mutate_template():
    before = load_workflow(WF, "ltx_t2v")
    g = build_prompt_graph(WF, "ltx_t2v", {"prompt": "a dog", "negative": "blurry", "width": 512,
                                           "height": 512, "length": 41, "steps": 20, "seed": 7, "fps": 24})
    assert g["3"]["inputs"]["text"] == "a dog" and g["4"]["inputs"]["text"] == "blurry"
    assert g["6"]["inputs"]["length"] == 41 and g["9"]["inputs"]["noise_seed"] == 7
    assert g["5"]["inputs"]["frame_rate"] == 24 and g["11"]["inputs"]["fps"] == 24
    assert load_workflow(WF, "ltx_t2v") == before
    json.dumps(g)  # must be serialisable for POST /prompt


def test_build_rejects_unknown_param():
    with pytest.raises(KeyError):
        build_prompt_graph(WF, "ltx_t2v", {"image": "x.png"})


def test_registry_nodes_match_workflow_nodes():
    reg = ModelRegistry.load(WF / "models.json", ["ltx-video-2b"])
    m = reg.get("ltx-video-2b")
    for task, wf in m.workflows.items():
        used = required_node_classes(load_workflow(WF, wf))
        assert used <= set(m.nodes_for(task)), f"{task}: workflow uses nodes not declared: {used - set(m.nodes_for(task))}"


def test_models_ship_disabled_by_default():
    reg = ModelRegistry.load(WF / "models.json", [])
    assert all(not m.enabled for m in reg.all())
    with pytest.raises(PermissionError):
        reg.usable("ltx-video-2b", "text_to_video")


def test_enabled_model_without_workflow_is_not_usable():
    reg = ModelRegistry.load(WF / "models.json", ["wan-2.2"])
    assert reg.get("wan-2.2").status() == "workflow_missing"
    with pytest.raises(ValueError):
        reg.usable("wan-2.2", "text_to_video")


def test_all_models_record_required_fields():
    reg = ModelRegistry.load(WF / "models.json", [])
    ids = {m.id for m in reg.all()}
    assert {"ltx-video-2b", "wan-2.2", "hunyuan-video"} <= ids
    for m in reg.all():
        assert m.repository_url.startswith("https://") and m.license.get("code") and m.license.get("weights")
        assert m.license["reviewed"] is False

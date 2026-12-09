import asyncio
import time
from pathlib import Path

from app.providers.manager import (NO_WORKER_MESSAGE, ComfyUIProvider, WorkerConfig, WorkerManager,
                                   WorkerState, check_compatibility)
from app.services.comfyui import WorkerStats
from app.services.registry import ModelRegistry

WF = Path(__file__).resolve().parents[1] / "app" / "workflows"
MODEL = ModelRegistry.load(WF / "models.json", ["ltx-video-2b"]).get("ltx-video-2b")


def state(wid="w1", online=True, vram=24.0, queue=0, nodes=None, files=None, paid=False):
    st = WorkerState(WorkerConfig(id=wid, provider="comfyui", endpoint="https://x.invalid", paid=paid))
    st.stats = WorkerStats(online=online, vram_total_gb=vram, queue_pending=queue)
    st.nodes = set(MODEL.nodes_for("text_to_video")) if nodes is None else nodes
    st.model_files = set(MODEL.required_models) if files is None else files
    st.checked_at = time.time()  # fresh: no network probe in tests
    return st


def manager(*states):
    m = WorkerManager([])
    m.states = {s.id: s for s in states}
    return m


def test_compatible_worker():
    assert check_compatibility(state(), MODEL, "text_to_video") == []


def test_incompatibility_reasons():
    assert check_compatibility(state(online=False), MODEL, "text_to_video") == ["worker offline"]
    r = check_compatibility(state(vram=6), MODEL, "text_to_video")
    assert any("VRAM" in x for x in r)
    r = check_compatibility(state(nodes={"CLIPLoader"}), MODEL, "text_to_video")
    assert any("custom nodes" in x for x in r)
    r = check_compatibility(state(files=set()), MODEL, "text_to_video")
    assert any("model files" in x for x in r)
    # image-to-video needs extra nodes
    st = state(nodes=set(MODEL.nodes_for("text_to_video")))
    assert any("LTXVImgToVideo" in x for x in check_compatibility(st, MODEL, "image_to_video"))


def test_select_prefers_shortest_queue_and_skips_incompatible():
    m = manager(state("busy", queue=5), state("idle", queue=0), state("small", vram=4, queue=0))
    assert asyncio.run(m.select(MODEL, "text_to_video")).id == "idle"
    assert asyncio.run(m.select(MODEL, "text_to_video", exclude={"idle"})).id == "busy"


def test_select_none_when_nothing_available():
    m = manager(state(online=False))
    assert asyncio.run(m.select(MODEL, "text_to_video")) is None
    assert "no free GPU workers" in NO_WORKER_MESSAGE
    assert m.status_summary()["available"] is False


def test_paid_worker_never_selected_by_default():
    m = manager(state("paid", paid=True))
    assert asyncio.run(m.select(MODEL, "text_to_video")) is None
    assert asyncio.run(m.select(MODEL, "text_to_video", allow_paid=True)).id == "paid"


def test_provider_reads_config_and_token_comes_from_env(tmp_path, monkeypatch):
    cfg = tmp_path / "workers.json"
    cfg.write_text('{"workers":[{"id":"a","endpoint":"https://gpu.example","token_env":"A_TOKEN","category":"community"}]}')
    monkeypatch.setenv("A_TOKEN", "s3cret")
    [w] = ComfyUIProvider(cfg).discover()
    assert w.token == "s3cret" and w.category == "community" and not w.paid
    assert "s3cret" not in str(WorkerState(w).public())
    assert ComfyUIProvider(tmp_path / "missing.json").discover() == []

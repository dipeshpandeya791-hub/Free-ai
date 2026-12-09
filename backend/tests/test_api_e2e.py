"""End-to-end API tests against a fake ComfyUI worker. Needs fastapi/httpx/sqlalchemy (CI installs them)."""
import json
import shutil
import subprocess
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")
pytest.importorskip("httpx")
pytest.importorskip("websockets")
pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")

from fastapi.testclient import TestClient  # noqa: E402

from .fake_comfy import TOKEN, FakeComfy  # noqa: E402

ALL_NODES = ["CheckpointLoaderSimple", "CLIPLoader", "CLIPTextEncode", "LTXVConditioning", "EmptyLTXVLatentVideo",
             "LTXVScheduler", "KSamplerSelect", "SamplerCustom", "VAEDecode", "CreateVideo", "SaveVideo",
             "LoadImage", "LTXVImgToVideo"]
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    import os

    root = tmp_path_factory.mktemp("e2e")
    clip = root / "fake.mp4"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc=size=256x144:rate=24:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True, capture_output=True)
    fake = FakeComfy(clip.read_bytes(), ALL_NODES,
                     {"checkpoints": ["ltx-video-2b-v0.9.5.safetensors"], "text_encoders": ["t5xxl_fp16.safetensors"]})
    url = fake.start()
    (root / "workers.json").write_text(json.dumps({"workers": [
        {"id": "fake-1", "endpoint": url, "token_env": "FAKE_WORKER_TOKEN", "category": "user_connected"}]}))
    env = {"FREEAI_ENV": "development", "FREEAI_SECRET_KEY": "e2e-secret-e2e-secret-e2e-secret-1",
           "FREEAI_DATA_DIR": str(root / "data"), "FREEAI_WORKERS_CONFIG": str(root / "workers.json"),
           "FREEAI_ENABLED_MODELS": "ltx-video-2b,wan-2.2", "FREEAI_MAX_UPLOAD_MB": "1",
           "FAKE_WORKER_TOKEN": TOKEN, "FREEAI_RATE_LIMIT_PER_MINUTE": "5000"}
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    from app.core.config import get_settings
    get_settings.cache_clear()
    from app.main import app
    with TestClient(app) as client:
        app.state.ctx.manager.health_ttl = 0  # always re-probe the worker in tests
        yield client, fake
    fake.stop()
    for k, v in old.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    get_settings.cache_clear()


def guest(client):
    r = client.post("/api/v1/auth/guest")
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def wait_final(client, h, job_id, timeout=90):
    end = time.time() + timeout
    while time.time() < end:
        p = client.get(f"/api/v1/jobs/{job_id}/progress", headers=h).json()
        if p["status"] in ("completed", "failed", "cancelled", "no_worker"):
            return p
        time.sleep(0.3)
    raise AssertionError("job did not finish in time")


def job_body(**kw):
    body = {"prompt": "a fox running through snow", "model_id": "ltx-video-2b", "duration": 10,
            "aspect_ratio": "16:9", "quality": "fast", "style": "cinematic"}
    body.update(kw)
    return body


def test_health_and_public_worker_status(stack):
    client, _ = stack
    h = client.get("/api/v1/health").json()
    assert h["status"] == "ok" and h["ffmpeg"] and "ltx-video-2b" in h["models_enabled"]
    s = client.get("/api/v1/workers/status").json()
    assert s["available"] is True and s["workers_online"] == 1


def test_auth_required_and_validation(stack):
    client, _ = stack
    assert client.get("/api/v1/jobs").status_code == 401
    assert client.get("/api/v1/jobs", headers={"Authorization": "Bearer nope"}).status_code == 401
    h = guest(client)
    assert client.post("/api/v1/jobs", json=job_body(prompt="x"), headers=h).status_code == 422
    assert client.post("/api/v1/jobs", json=job_body(duration=7), headers=h).status_code == 422
    assert client.post("/api/v1/jobs", json=job_body(aspect_ratio="4:3"), headers=h).status_code == 422
    assert client.post("/api/v1/jobs", json=job_body(model_id="nope"), headers=h).status_code == 404
    # enabled but no workflow: refused, not silently accepted
    assert client.post("/api/v1/jobs", json=job_body(model_id="wan-2.2"), headers=h).status_code == 422


def test_models_and_workers_listing(stack):
    client, _ = stack
    h = guest(client)
    models = {m["id"]: m for m in client.get("/api/v1/models", headers=h).json()}
    assert models["ltx-video-2b"]["available_now"]["text_to_video"] is True
    assert models["hunyuan-video"]["enabled"] is False
    w = client.get("/api/v1/workers", headers=h).json()
    assert w[0]["status"] == "online" and w[0]["gpu_name"] == "FakeGPU"
    assert "token" not in json.dumps(w).lower()


def test_text_to_video_multi_scene_end_to_end(stack):
    client, fake = stack
    h = guest(client)
    r = client.post("/api/v1/jobs", json=job_body(duration=10, character="a small red fox"), headers=h)
    assert r.status_code == 201, r.text
    job = r.json()
    assert len(job["scenes"]) == 2 and all(s["seconds"] == 5 for s in job["scenes"])
    final = wait_final(client, h, job["id"])
    assert final["status"] == "completed", final
    assert final["progress"] == 100 and final["scenes_done"] == 2 and final["video_id"]

    sent = [g for g in fake.prompts.values()][-2:]
    assert all(g["6"]["inputs"]["length"] == 121 for g in sent)  # 5s at 24fps
    assert all("small red fox" in g["3"]["inputs"]["text"] for g in sent)
    assert fake.frees >= 2  # VRAM released after each scene

    vid = client.get(f"/api/v1/videos/{final['video_id']}", headers=h).json()
    assert vid["origin"] == "generated" and 3.5 < vid["duration"] < 5.0
    f = client.get(f"/api/v1/videos/{final['video_id']}/file", headers=h)
    assert f.status_code == 200 and f.content[4:8] == b"ftyp"
    assert client.get(f"/api/v1/videos/{final['video_id']}/thumbnail", headers=h).status_code == 200
    assert any(v["id"] == vid["id"] for v in client.get("/api/v1/videos", headers=h).json())


def test_ownership_isolated_between_users(stack):
    client, _ = stack
    a, b = guest(client), guest(client)
    job = client.post("/api/v1/jobs", json=job_body(duration=5), headers=a).json()
    wait_final(client, a, job["id"])
    for path in (f"/jobs/{job['id']}", f"/jobs/{job['id']}/progress"):
        assert client.get("/api/v1" + path, headers=b).status_code == 404
    assert client.post(f"/api/v1/jobs/{job['id']}/cancel", headers=b).status_code == 404
    vid = client.get(f"/api/v1/jobs/{job['id']}", headers=a).json()["video_id"]
    assert client.get(f"/api/v1/videos/{vid}/file", headers=b).status_code == 404
    assert client.get("/api/v1/videos", headers=b).json() == []


def test_image_upload_validation_and_image_to_video(stack):
    client, fake = stack
    h = guest(client)
    up = lambda data, ct: client.post("/api/v1/uploads/image", files={"file": ("a.png", data, ct)}, headers=h)
    assert up(b"not an image at all", "image/png").status_code == 415      # content sniffing, not trusting the header
    assert up(PNG, "text/plain").status_code == 415
    assert up(PNG + b"\x00" * (1024 * 1024 + 10), "image/png").status_code == 413
    ok = up(PNG, "image/png")
    assert ok.status_code == 201
    r = client.post("/api/v1/jobs", json=job_body(task="image_to_video", duration=5, image_id=ok.json()["image_id"]), headers=h)
    assert r.status_code == 201, r.text
    final = wait_final(client, h, r.json()["id"])
    assert final["status"] == "completed", final
    assert fake.uploads, "image was uploaded to the worker"
    assert client.post("/api/v1/jobs", json=job_body(task="image_to_video", image_id="missing"), headers=h).status_code == 422
    assert client.post("/api/v1/jobs", json=job_body(task="image_to_video"), headers=h).status_code == 422


def test_no_worker_preserves_job_then_manual_retry_works(stack):
    client, fake = stack
    h = guest(client)
    fake.down = True
    try:
        r = client.post("/api/v1/jobs", json=job_body(duration=5), headers=h)
        assert r.status_code == 201
        jid = r.json()["id"]
        final = wait_final(client, h, jid)
        assert final["status"] == "no_worker"
        assert "no free GPU workers are available" in final["error"]
        assert client.get(f"/api/v1/jobs/{jid}", headers=h).json()["prompt"]  # job info preserved
        assert client.get("/api/v1/workers/status").json()["message"].startswith("Currently no free GPU")
    finally:
        fake.down = False
    assert client.post(f"/api/v1/jobs/{jid}/retry", headers=h).status_code == 200
    assert wait_final(client, h, jid)["status"] == "completed"


def test_storyboard_then_generate_then_regenerate_one_scene(stack):
    client, fake = stack
    h = guest(client)
    sb = client.post("/api/v1/storyboards", headers=h, json={
        "story": "A fox wakes up. It crosses the river. It finds its den.", "model_id": "ltx-video-2b",
        "duration": 15, "character": "a small red fox", "style": "anime", "quality": "fast"}).json()
    assert len(sb["scenes"]) == 3 and sum(s["seconds"] for s in sb["scenes"]) == 15
    g = client.post(f"/api/v1/storyboards/{sb['id']}/generate", headers=h, json={})
    assert g.status_code == 201, g.text
    jid = g.json()["job_id"]
    assert wait_final(client, h, jid)["status"] == "completed"
    assert client.post(f"/api/v1/storyboards/{sb['id']}/generate", headers=h, json={}).status_code == 409

    before = len(fake.prompts)
    assert client.post(f"/api/v1/jobs/{jid}/scenes/2/regenerate", headers=h).status_code == 200
    assert wait_final(client, h, jid)["status"] == "completed"
    assert len(fake.prompts) - before == 1, "only the regenerated scene was sent to the worker"


def test_merge_and_trim_videos(stack):
    client, _ = stack
    h = guest(client)
    ids = []
    for _ in range(2):
        j = client.post("/api/v1/jobs", json=job_body(duration=5), headers=h).json()
        ids.append(wait_final(client, h, j["id"])["video_id"])
    m = client.post("/api/v1/videos/merge", json={"video_ids": ids, "title": "both"}, headers=h)
    assert m.status_code == 201, m.text
    assert m.json()["origin"] == "edited" and m.json()["duration"] > 3.5
    t = client.post(f"/api/v1/videos/{ids[0]}/trim", json={"start": 0.5, "end": 1.5}, headers=h)
    assert t.status_code == 201 and 0.7 < t.json()["duration"] < 1.4
    assert client.post(f"/api/v1/videos/{ids[0]}/trim", json={"start": 1.5, "end": 0.5}, headers=h).status_code == 422
    assert client.post("/api/v1/videos/merge", json={"video_ids": [ids[0], "nope"]}, headers=h).status_code == 404


def test_sse_stream_ends_with_final_state(stack):
    client, _ = stack
    h = guest(client)
    j = client.post("/api/v1/jobs", json=job_body(duration=5), headers=h).json()
    with client.stream("GET", f"/api/v1/jobs/{j['id']}/events", headers=h) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        events = [json.loads(line[6:]) for line in r.iter_lines() if line.startswith("data: ")]
    assert events and events[-1]["status"] == "completed"

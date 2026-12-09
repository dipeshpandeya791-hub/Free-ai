# Free AI Video Studio

Open-source Android app that turns text prompts and images into videos, using **ComfyUI** workers for the AI part.
No subscription, no paid API key. The app never switches to a paid service and never charges anyone.

```
Android app (Expo / React Native)  ──HTTPS + token──▶  FastAPI backend  ──HTTPS + bearer──▶  ComfyUI worker(s)
                                                       │  PostgreSQL / SQLite                  (your GPU, a community
                                                       │  FFmpeg (merge, trim, mix)             worker, a free-tier GPU)
```

## What works today (v0.1)

| Area | Status |
|------|--------|
| App screens: splash, home, text-to-video, image-to-video, generating, result, editor (trim + merge), projects, profile | Written. Run on a device to confirm; see "Verification" |
| Backend API (jobs, models, workers, storyboards, videos, auth, SSE) | Written, covered by end-to-end tests against a fake ComfyUI worker |
| ComfyUI client (`/prompt`, `/ws`, `/history`, `/view`, cancel, free VRAM) | Written, tested against the fake worker only |
| Workflows | LTX-Video 2B text-to-video and image-to-video. **Not yet run on a real GPU worker** |
| Wan 2.2, HunyuanVideo | Registered with license notes, **no workflow yet**, cannot be enabled |
| Multi-scene (up to 60 s), per-scene regenerate, FFmpeg merge | Written and tested with real FFmpeg |
| Editor: music, subtitles, transitions, reordering, cropping | Not in the UI yet. FFmpeg helpers for music mix and subtitles exist in the backend |
| Redis queue | Not used yet: an in-process queue runs jobs (single server) |
| Signed release APK | APK is signed with the debug key so it installs. Play Store signing is not set up |

Free GPU is **not guaranteed**. You must supply at least one worker (see below). With none online, the app shows
*"Currently no free GPU workers are available. Please try again later."* and keeps the job so you can retry.

## 1. Get an APK from your phone

1. Open this repo on github.com in your phone browser.
2. **Actions** → **Build Android APK** → **Run workflow**. Optionally enter your backend URL.
3. When it finishes (about 10 to 20 minutes), open the run and download the artifact **free-ai-video-studio-apk**.
   Unzip it and install `free-ai-video-studio.apk` (allow "install unknown apps" for your browser/file manager).
4. Pushing a tag like `v0.1.0` also attaches the APK to a GitHub Release.

## 2. Run the backend

You need somewhere to host it (a VPS, a home server, or any free tier that runs Docker) with **HTTPS** in front.

```bash
cd backend
cp .env.example .env              # set FREEAI_SECRET_KEY
cp workers.example.json workers.json
# edit workers.json, set the worker token in .env
docker compose up --build         # from the repo root: backend + PostgreSQL
```

Without Docker: `pip install -r requirements.txt && uvicorn app.main:app --host 0.0.0.0 --port 8000` (needs FFmpeg).
It uses SQLite unless `FREEAI_DATABASE_URL` points at PostgreSQL.

In the app open **Profile**, enter the server URL, tap **Save and Test Connection**.

## 3. Connect a ComfyUI worker

1. Run ComfyUI on a GPU machine you control (or a worker someone gave you access to).
2. Install the LTX-Video files into ComfyUI: checkpoint `ltx-video-2b-v0.9.5.safetensors` and text encoder
   `t5xxl_fp16.safetensors`. Use a recent ComfyUI (the workflows use the core `CreateVideo`/`SaveVideo` and LTXV nodes).
3. **Put it behind HTTPS and bearer-token authentication** (reverse proxy, or a tunnel with access control).
   Never expose a bare ComfyUI port to the internet: it can run arbitrary workflows on your machine.
4. Add it to `backend/workers.json` and set the token env var named in `token_env`.
5. Enable the model after reading its licenses: `FREEAI_ENABLED_MODELS=ltx-video-2b`.

The backend checks each worker's VRAM, installed custom nodes and model files before sending it work, and the app shows
which models are runnable right now. Models are never downloaded automatically.

## Free access policy

- No compulsory subscription or paid API.
- Workers flagged `"paid": true` are never selected (nothing in the code enables that).
- Per-user limit on concurrent jobs, upload size limit and rate limiting are on by default and visible in config.
- Character consistency is assisted (the character text is repeated in each clip), not guaranteed.

## Repository layout

```
mobile/    Expo + React Native + TypeScript app
backend/   FastAPI service, ComfyUI client, provider manager, FFmpeg, tests
  app/workflows/   ComfyUI API-format workflows and models.json (the model registry)
.github/workflows/ APK build, backend tests, mobile checks
```

## API

`POST /api/v1/jobs` · `GET /jobs/{id}` · `GET /jobs/{id}/progress` · `GET /jobs/{id}/events` (SSE) · `POST /jobs/{id}/cancel`
· `POST /jobs/{id}/retry` · `POST /jobs/{id}/scenes/{n}/regenerate` · `GET /models` · `GET /workers` · `GET /workers/status`
· `POST /storyboards` · `POST /storyboards/{id}/generate` · `POST /videos/merge` · `POST /videos/{id}/trim`
· `GET /videos` · `GET /videos/{id}` · `GET /videos/{id}/file` · `POST /uploads/image` · `POST /auth/{guest,register,login}` · `GET /health`

Interactive docs at `/docs` when the backend runs.

## Verification

- `backend`: `python -m pytest` (unit tests, real FFmpeg merges, and API end-to-end tests with a fake ComfyUI server).
  Runs in CI on every push (`Backend tests`).
- `mobile`: `npm test` (pure helpers) and `npm run typecheck`, in CI (`Mobile checks`).
- Not yet verified: a real GPU worker producing video, and the app on a physical phone.

## Licenses

The code in this repo is yours to license (add a `LICENSE` file). Model code and weights have **separate** licenses.
`backend/app/workflows/models.json` lists them with `"reviewed": false`: read each one before enabling a model.

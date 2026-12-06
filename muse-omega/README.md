# MUSE Ω — UNX2 Personal Digital Companion

Sprint 003 adds provider-neutral model deliberation, supervised mission orchestration and a browser-rendered 3D humanoid avatar. This is an advanced prototype, not a production autonomous agent.

## Architecture

- Hybrid inference: local Ollama and cloud OpenAI-compatible endpoints.
- META-ARBITER: parallel consultation of up to five configured model endpoints, followed by synthesis through the primary UNX2 model.
- Mission engine: Redis-backed mission records, bounded step lists, autonomous execution for intellectual-only tasks, and human approval gates for external side effects.
- 3D body: procedural Three.js humanoid with head, torso, limbs, facial details, lighting, orbit/zoom controls and profile customization. The avatar page can also import local `.glb` and `.vrm` files up to 50 MB; imported assets are rendered in-browser and are not uploaded or persisted.
- Browser voice: speech synthesis with selectable French system voices, optional microphone dictation where supported, and a simple animated mouth while speaking. Audio stays in the browser; this is not neural voice generation or phoneme-accurate lip sync.
- Provider credentials remain server-side. Model responses are untrusted input and cannot authorize tools.
- No external side-effect executor is enabled. An approved external step is marked `approved_not_executed`; it does not send, publish, purchase, delete, deploy or modify anything.

## Start locally

1. Copy `.env.example` to `.env`.
2. Set a strong `POSTGRES_PASSWORD`.
3. Configure Ollama (`OLLAMA_BASE_URL`, `OLLAMA_MODEL`) and/or the primary cloud provider (`AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY`).
4. Optionally configure `MUSE_ARBITER_MODELS` as a JSON array of up to five model endpoints. Example:
   ```json
   [
     {"id":"local-llama","provider":"ollama","base_url":"http://host.docker.internal:11434","model":"llama3.2"},
     {"id":"cloud-main","provider":"openai-compatible","base_url":"https://api.example.com","model":"model-name","api_key_env":"ARBITER_CLOUD_KEY"}
   ]
   ```
   Put credentials in the named environment variables, never in the JSON or browser.
5. Run `docker compose up --build`.
6. Check `http://localhost:8000/health/ready` and `http://localhost:8000/docs`.
7. From the repository root run `python -m http.server 4173`; open `http://localhost:4173/muse-omega/`.

## MUSE Ω interfaces

- `/muse-omega/index.html` — companion and chat prototype.
- `/muse-omega/avatar.html` — interactive procedural 3D avatar and appearance controls.
- `/muse-omega/missions.html` — mission creation, execution, progress and approval review.
- `/muse-omega/extension/` — Chrome side panel.

The 3D renderer and GLB/VRM loaders are loaded from jsDelivr; an internet connection is required for those modules. Imported avatar files are processed locally in the browser, are not sent to the API, and must be selected again after a page reload. Only self-contained `.glb` and `.vrm` files are accepted (not `.gltf` files with external texture dependencies), with a 50 MB size limit. The humanoid fallback is generated from 3D geometry at runtime. It is not yet a scanned/photorealistic character, imported GLB/VRM asset, full skeletal animation rig, facial blendshape system or lip-synced speaking avatar.

## API contract

- `GET /api/muse/status`, `GET /api/muse/providers`
- `POST /api/muse/chat`
- `POST /api/muse/arbiter/deliberate` — body: `{"prompt":"..."}`
- `POST /api/muse/missions` — body: `{"goal":"...","steps":[{"kind":"analyze","description":"..."}]}`
- `GET /api/muse/missions`
- `POST /api/muse/missions/{id}/run`
- `POST /api/muse/missions/{id}/steps/{step_id}/decision` — body: `{"decision":"approved","note":"..."}`
- `GET /api/muse/avatar` / `PUT /api/muse/avatar`
- `POST /api/muse/approvals`, `GET /api/muse/approvals`, `POST /api/muse/approvals/{id}/decision`

## Mission policy

Automatically processable step kinds: `analyze`, `draft`, `summarize`, `classify`, `research_plan`. These perform model reasoning only. External-effect kinds such as `send_message`, `publish`, `purchase`, `delete`, `modify_account`, `deploy`, `transfer_funds`, `submit_form` and `control_device` remain blocked pending a human decision. Even after approval, the current build records the approval but does not execute the external action.

Treat model output and mission descriptions as untrusted content. Production deployment still requires proper authentication, per-user and per-tenant authorization, TLS, rate limiting, durable audit, secret management, idempotency, retries, tests and a reviewed tool allowlist.

## Current limitations

No browser DOM extraction, general-purpose browser automation, email sender, payment executor or deployment executor is enabled. Voice uses browser-native speech APIs where available; it is not a neural voice service, and the mouth animation is a visual speaking cue rather than phoneme-accurate lip sync. A production skeletal avatar rig is still pending. Providers appear in the arbiter only after they are configured; this repository does not claim that any provider has been tested or is online.

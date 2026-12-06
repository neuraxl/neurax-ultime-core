# MUSE Ω — UNX2 Personal Digital Companion

Sprint 002 connects the MUSE Ω companion to the existing UNX2 FastAPI service.

## Architecture

- Hybrid inference: local Ollama or a cloud OpenAI-compatible endpoint.
- Redis-backed conversation history with configurable TTL (7 days by default).
- Provider credentials remain on the server, never in the web app or Chrome extension.
- Advanced supervised autonomy: approval requests are recorded and decided through API endpoints.
- No external action executor is enabled in this sprint.

## Start UNX2 locally

1. Copy `.env.example` to `.env`.
2. To preview the MUSE web interface, from the repository root run `python -m http.server 4173` and open `http://localhost:4173/muse-omega/`.
3. Set the MUSE API base URL to `http://localhost:8000` in the interface.
4. Continue with the database and model setup below.
5. Set a strong `POSTGRES_PASSWORD`.
6. For local inference, install Ollama on the host, pull a model, and set `OLLAMA_MODEL` in `.env`. The Docker API reaches the host through `host.docker.internal:11434`.
7. Optionally configure `AI_BASE_URL`, `AI_MODEL` and `AI_API_KEY` for a cloud OpenAI-compatible provider. Keep these secrets only in `.env`.
8. Run `docker compose up --build`.
9. Check `http://localhost:8000/health/ready` and `http://localhost:8000/docs`.

If neither model provider is configured, the chat route returns HTTP 503 rather than inventing an answer.

## API contract

- `GET /api/muse/status` — runtime, provider readiness, memory and approval-gate status.
- `GET /api/muse/avatar` / `PUT /api/muse/avatar` — read and save the customizable avatar profile in Redis.
- `GET /api/muse/providers` — provider configuration state (never returns secrets).
- `POST /api/muse/chat` — body: `{"message":"Bonjour","conversation_id":null,"source":"muse-omega","provider":"auto"}`.
- `DELETE /api/muse/conversations/{conversation_id}` — erase one Redis conversation.
- `POST /api/muse/approvals` — create a pending action approval request.
- `GET /api/muse/approvals` — list recent approval requests.
- `POST /api/muse/approvals/{id}/decision` — approve or reject a request. **This records a decision only; it does not execute the action.**

When `MUSE_API_TOKEN` is set, send `Authorization: Bearer <token>`. Outside development, the API refuses MUSE requests until a token is configured. For production, use a proper identity/session system, TLS, per-user authorization, tenant isolation, rate limits and secret management.

## Chrome extension

Load `muse-omega/extension` from `chrome://extensions` with Developer mode enabled. Configure the API base URL. For now the extension is intended for local UNX2 endpoints; configure a matching token-aware session client before enabling token-protected API use.

## Sprint 002 scope and limitations

Implemented: real API endpoints, Ollama and OpenAI-compatible server-side adapters, Redis conversation memory, TTL, status/provider discovery, Redis-backed avatar profile, approval records and audit events.

Not implemented yet: Meta-Arbiter multi-model deliberation, tool execution, page DOM extraction, speech recognition/synthesis, 3D rigged avatar, identity provider, user/tenant isolation, persistent SQL audit, and production hardening. Mistral, DeepSeek, Gemini and other vendors can be connected through a compatible endpoint, but they are not claimed as connected until configured and tested.

The approval gate is intentionally not an execution engine. A decision of `approved` is a recorded human decision, not permission for this prototype to perform a browser action.

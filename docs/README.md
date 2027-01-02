# Nano — Technical Reference

Product overview and capabilities: [README.md](../README.md).

This document covers the stack, HTTP API, request pipeline, project layout,
background jobs, and architecture.

## Stack

| Layer | Technology |
|-------|------------|
| API | FastAPI, Uvicorn |
| Persistence | SQLite via SQLModel |
| Scheduling | APScheduler (background jobs) |
| Local LLM | `llama-cpp-python` (optional `local-llm` extra) |
| Voice | GLaDOS-TTS, Vosk STT (optional `voice` extra) |
| Calendar | Google Calendar API (read-only OAuth) |
| Weather | Open-Meteo forecast API (read-only, no API key) |
| Web UI | Separate **nano-ui** repo — thin client over REST + SSE |

Entry points: `app.main` (API server), `app.cli` (`dev`, `serve`, `start-nano`).

## Local model

Nano uses a single GGUF chat model for conversation, agent coordination, and response polish.
The model loads on first use.

| Role | Default file | Used for |
|------|--------------|----------|
| Chat | `qwen2.5-1.5b-instruct-q5_k_m.gguf` | Conversation, agent planning, response polish |

For config paths, context sizing, and remote providers, see [LLM routing](#llm-routing) below.

## Remote deployment

1. Set `API_KEY` and `CORS_ALLOWED_ORIGINS` on the Pi.
2. Expose the API via Tailscale Funnel, Cloudflare Tunnel, or port forwarding.
3. Deploy **nano-ui** and enter the Pi URL + API key in connection settings.
4. After `git pull` in nano-core on the Pi, **restart** the `nano-core` service (full process restart, not a hot reload). Confirm `GET /api/health` `version` matches `pyproject.toml` before testing Drive ask.

All processing happens on the Pi. The UI displays state from `GET /api/events` (SSE) and sends commands via REST.

## Request pipeline

Agent mode (`AgentOrchestrator`) is the main path for tool-capable chat:

1. Persist user message → `repository.add_chat_message`
2. Route via `AgentRouter` (rule-based intents before LLM planner)
3. Execute: direct answer, tool call, pending interaction, or `AgentPlanner` JSON loop
4. Compose via `ResponseComposer` → polish/guard pipeline → persist assistant reply

`AssistantService` delegates to `AgentOrchestrator` for both agent and chat modes.
Chat mode (`mode=chat`) skips routing/tools and uses `AnswerExecutor` directly inside the orchestrator.

```mermaid
flowchart TD
    UserMsg[User message] --> Orchestrator
    Orchestrator --> Router[AgentRouter]
    Router -->|tool| ToolRunner
    Router -->|planner| Planner[AgentPlanner]
    Router -->|answer| AnswerExecutor
    Planner --> ToolRunner
    ToolRunner --> Composer[ResponseComposer]
    AnswerExecutor --> Composer
    Composer --> ChatModel[Chat LLM]
    Composer --> Persist[(SQLite)]
```

## LLM routing

`get_llm_client()` in `app/llm/factory.py` implements `LLMClient.complete()`.
Local models are loaded lazily via `load_local_model` in `app/llm/context_sizing.py`
(RAM-aware ladder: 32k → 512). If configured context is too large, Nano probes free
memory, tries smaller sizes, and prefixes the next reply with a downgrade notice.
Use the **System analysis** command (or `analyze_system` tool) to inspect specs and
estimated context limits.

| Role | Config path | Context setting | Call sites |
|------|-------------|-----------------|------------|
| Chat | `llm_model_path` | `llm_context_size` (32k) | Orchestrator, service, planner, answer/response pipeline |

Remote providers (`ollama`, `llama_cpp_server`) use `llm_model` for the model name.
Defaults live in `app/config.py`.

## Project layout

| Path | Responsibility |
|------|----------------|
| `app/api/` | REST routers under `/api/*`, API key auth, tool command metadata |
| `app/common/` | Shared JSON parsing, duration parsing, and domain types (`ProactiveOffer`) |
| `app/integrations/google/` | Shared Google OAuth (Calendar + Drive read-only scopes) |
| `app/integrations/google_calendar/` | Google Calendar client and formatting |
| `app/integrations/google_drive/` | Google Drive read-only client, ID parsing, and formatting |
| `app/integrations/weather/` | Open-Meteo client, WMO formatting, and weather errors |
| `app/runtime/location.py` | In-memory client-reported geographic location |
| `app/assistant/` | Orchestrator, dispatch, router, planner, flows, response pipeline |
| `app/assistant/guard/` | Response quality detectors and LLM rewrite pass |
| `app/tools/` | Registered tool handlers (`*_tools.py` register via `registry.py`) |
| `app/tools/files.py` | Core file I/O used by tools; `file_tools.py` registers the tool wrappers |
| `app/timers/` | Timer parsing, operations, formatting, and API serialization |
| `app/memory/` | SQLModel tables, repositories, and schema migrations |
| `app/proactive/` | In-memory proactive session state for the web UI (snapshot/dismiss) |
| `app/llm/` | Client, factory, protocol, and provider backends |
| `app/scheduler/` | Timer and health jobs |
| `app/voice/` | `VoiceOutput` protocol, GLaDOS synthesis, Vosk STT, wake listener |
| `app/system/specs/` | Host memory/CPU probes and system analysis report |

## Database

SQLite file from `database_url` (default `./data/nano_core.sqlite3`). Tables in `app/memory/models.py`:

| Table | Purpose |
|-------|---------|
| `ChatMessage` | Per-conversation history |
| `Timer` | Countdown timers |
| `InternalNote` | Persisted notes (list via agent tool or `GET /api/storage`) |

## HTTP API

| Route | Notes |
|-------|-------|
| `POST /api/chat` | Agent or chat mode; optional `source: "command"`, `tool_id`, and `arguments` for Home light fast path (no LLM) |
| `GET /api/chat/wake` | Wake acknowledgement |
| `GET /api/health` | Aggregated health checks (public) |
| `GET /api/status` | Activity state + UI copy constants (includes last reported `location`) |
| `GET /api/system/metrics` | CPU temperature and throttle state |
| `POST /api/location` | Store browser-reported latitude/longitude |
| `GET /api/location` | Last reported location (404 if unset) |
| `GET /api/weather/current` | Current weather for last reported location |
| `GET /api/events` | SSE activity stream |
| `GET /api/tool-commands` | Web UI quick commands |
| `GET /api/storage` | Storage snapshot |
| `GET /api/proactive` | Proactive session snapshot for the web UI |
| `GET /api/calendar/calendars` | Available Google calendars |
| `GET /api/calendar/default` | Default configured calendar ID |
| `GET /api/calendar/events` | Events in a date range for one calendar |
| `GET /api/drive/files/{file_id}` | Google Drive file metadata (read-only) |
| `GET /api/drive/files/{file_id}/content` | Google Drive file content as text (read-only) |
| `GET /api/drive/library` | List Drive files selectable for caching |
| `GET/PUT/DELETE /api/drive/cache` | Singleton on-disk text cache for one Drive file |
| `GET/POST /api/drive/ask` | Cached Q&A: `POST` starts job (**202** + `status: pending`), `GET` polls; live `file_url` still sync **200** |
| `POST /api/voice` | TTS request |
| `GET /api/voice/mode` | Current Pi wake-word listening mode |
| `PUT /api/voice/mode` | Enable/disable Pi wake-word listening |
| `POST /api/voice/transcribe` | STT for uploaded audio |
| `POST /api/voice/command` | STT + agent command in one call |
| `POST /api/timers` | Create countdown timer (`duration_seconds`, optional `label`, optional `start_at`) |
| `PATCH /api/timers/{id}` | Rename active countdown timer |
| `DELETE /api/timers/{id}` | Cancel active countdown timer |
| `PATCH /api/stopwatches/{id}` | Rename active stopwatch |
| `DELETE /api/stopwatches/{id}` | Stop active stopwatch |

`GET /api/status` includes `active_timers[]` entries with `id`, `kind` (`countdown`), `label`, `duration_seconds`, `started_at`, `due_at`, and `remaining_seconds` (UTC instants in ISO-8601).

Protected routes require `Authorization: Bearer <API_KEY>`. SSE also accepts `?api_key=`.

### API consumers (cross-client)

| Route | nano-ui (browser) | nano-sailfishOS (Callback) | nano-watch-companion |
|-------|-------------------|-----------------------------|----------------------|
| `GET /api/health` | Yes | Yes (settings probe) | Yes |
| `GET /api/chat/wake` | Yes (wake-ack TTS prefetch) | Yes (settings probe with health) | No |
| `POST /api/chat` | Yes | Yes | No |
| `GET /api/tool-commands` | Yes | Yes | No |
| `POST /api/voice` | Yes | No | No |
| `POST /api/voice/transcribe` | Yes (Android Pi STT) | No | No |
| `POST /api/voice/command` | No (disabled in UI) | No | No |
| `GET/PUT /api/voice/mode` | No | No | No |
| `GET /api/storage` | No (Vault uses local snapshot) | No | No |
| `GET /api/status`, `GET /api/events` | Yes | No | No |
| `POST /api/watch/events`, `POST /api/watch/heartbeat` | No | No | Yes |

Do not remove or change behavior of **`GET /api/chat/wake`** without updating Sailfish `NanoClient.probeConnection`.

### nano-ui Google Drive contract

Read-only Drive integration for the nano-ui Drive view. Bookmarks stay in browser `localStorage` (`nano.driveLinks`); nano-core has no link registry.

**Preview (optional, non-blocking for chat)**

| Route | Response |
|-------|----------|
| `GET /api/drive/files/{file_id}` | JSON: `id`, `name`, `mime_type`, `size` |
| `GET /api/drive/files/{file_id}/content` | `text/plain`; headers `X-File-Name`, `X-Content-Truncated=true` when clipped |
| `GET /api/drive/library` | JSON `{ files: [{ id, name, mime_type, modified_time }], next_page_token? }` (Google Docs/Sheets/Slides, PDF, Office uploads `.docx`/`.xlsx`/`.pptx`, text-like uploads in the **Nano** folder; omits blank/untitled placeholders such as “nimetön asiakirja”) |
| `GET /api/drive/cache` | JSON `{ file_id, name, mime_type, cached_at, truncated, size?, normalization_applied, normalization_pending, normalization_method?, normalization_error? }` or **404** if empty |
| `GET /api/drive/cache/content` | `text/plain` extracted cached body for Q&A; headers `X-File-Name`, `X-Char-Count`, `X-Content-Truncated` when clipped; **404** if empty |
| `GET /api/drive/cache/raw-content` | `text/plain` same extract layer (`content.raw.txt` on Pi); header `X-Cache-Layer: raw`; **404** if empty |
| `PUT /api/drive/cache` | JSON body `{ file_id }` (URL ok); downloads and extracts text to `data/drive_context/` (replaces prior cache). Ready for Q&A when the response returns. |
| `DELETE /api/drive/cache` | Clear cached file (**204**) |
| `POST /api/drive/ask` | JSON `{ question }` uses cache (async when `GOOGLE_DRIVE_ASK_BACKGROUND`, default `true`: **202** pending + `job_id`, poll `GET /api/drive/ask?job_id=`); `{ file_url?, question }` for live read (**200** sync). Ask state is persisted under `data/drive_context/ask_job.json`. |
| `GET /api/drive/ask` | `{ status: idle \| pending \| ready \| error, job_id?, question?, content?, detail? }` (optional `?job_id=` from **202** body; state in `ask_job.json`) |

`file_id` / URLs use the same rules as `parse_drive_file_id` on the server. Clients can use **library → PUT cache → POST ask** without sending URLs on every question.

**HTTP errors (UI mapping)**

| Status | Meaning |
|--------|---------|
| 503 | Google token missing or invalid — run `nano-core auth-google` on the Pi; or LLM could not complete Drive ask (busy/context) |
| 404 | File not found |
| 403 | Access denied (sharing) |
| 415 | Binary/non-text file not supported for text preview (images, legacy `.doc`, scanned PDFs without extractable text, etc.) |
| 502 | Google API failure |

Preview failure does not block chat; the UI may still `POST /api/chat`.

**Ask flow**

- **Preferred:** `GET /api/drive/library` → user picks `id` → `PUT /api/drive/cache` → `POST /api/drive/ask` with `{"question": "..."}` only (singleton cache under `GOOGLE_DRIVE_CACHE_DIR`, default `data/drive_context/`).
- **Also:** `POST /api/drive/ask` with `{"file_url": "...", "question": "..."}` — one-shot live read (no cache).
- **Legacy:** `POST /api/chat` with `mode: "agent"` and message `{drive_url_or_file_id}\n\n{user_question}` is short-circuited to the same pipeline (no agent planner).
- Non-file URLs (e.g. Drive search links): `POST /api/drive/ask` → **400**; legacy chat → **200** with a helpful `content` message (no long agent loop).
- **Answers** from `POST /api/drive/ask` follow the **language of the user's question** (LLM prompt policy).
- **Localization:** API `detail` strings and non-LLM fallbacks follow `GOOGLE_DRIVE_LOCALE` (`fi` default, `en` for English). Legacy chat Drive short-circuit uses the same copy for error paths. No request `locale` field; set env on the Pi.
- Cached **text** for Q&A is capped after extract (see `app/drive_limits.py`). **PDF binaries** are downloaded up to the PDF limit in that module before `pypdf` extraction; extracted text is then clipped to the export cap. Change limits in code on the Pi, redeploy, and re-cache files — no `.env` required for these defaults.
- Large cached text is answered with **map-reduce chunking** (one LLM call per excerpt, then a merge call). Single-shot and chunk sizes are **`min(settings ceiling, budget from resolved LLM context)`** on the Pi. Core limits (code defaults in `app/drive_limits.py`):

| Constant | Default | Purpose |
|---------|---------|---------|
| `MAX_EXPORT_BYTES` | `8388608` | Max UTF-8 text kept in the Drive cache for Q&A |
| `MAX_PDF_DOWNLOAD_BYTES` | `25000000` | Max PDF file size downloaded from Drive for parsing |
| `LLM_PROMPT_CHARS_PER_TOKEN` | `3` | Conservative chars/token for Drive prompt budgeting |
| `GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS` | `6000` | Max length for one ask LLM call (ceiling) |
| `GOOGLE_DRIVE_ASK_CHUNK_CHARS` | `3500` | Max characters per ask map step (ceiling) |
| `GOOGLE_DRIVE_ASK_REDUCE_MAX_CHARS` | `14000` | Max collected notes per ask reduce step (ceiling) |
| `GOOGLE_DRIVE_ASK_CHUNK_OVERLAP` | `200` | Overlap between chunks |
| `ASK_MAX_CHUNKS` | `24` | Cap map steps |
| `GOOGLE_DRIVE_LOCALE` | `fi` | Language for Drive API `detail` and fallbacks (`en` for English) |
| `GOOGLE_DRIVE_ASK_SUMMARY_MAX_TOKENS` | `768` | Min token budget for overview/summary Drive questions |
| `GOOGLE_DRIVE_ASK_FACTUAL_TEMPERATURE` | `0.25` | LLM temperature for narrow/count Drive questions (single-shot narrow); map-reduce chunk/reduce uses `0.0` for non-summary asks |
| `GOOGLE_DRIVE_ASK_GROUNDING` | `true` | Source grounding: filter irrelevant chunk notes, URL/salience guards, alignment judge checks claims against file text |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_ENABLED` | `false` | Legacy: LLM tidy on cache (not scheduled by `PUT` in current builds) |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_BACKGROUND` | `false` | Legacy: background tidy thread after `PUT` |
| `GOOGLE_DRIVE_ASK_BACKGROUND` | `true` | Run cached Drive Q&A on a background thread after `POST` (avoids **524** on chunked asks via Pages) |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_SINGLE_SHOT_CHARS` | `6000` | Max length for one tidy LLM call (ceiling) |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_CHUNK_CHARS` | `3000` | Max characters per tidy map step (ceiling) |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_MAX_CHUNKS` | `32` | Max tidy map steps |
| `GOOGLE_DRIVE_CACHE_NORMALIZE_MAX_TOKENS` | `2048` | Output token budget per tidy LLM call |

On cache, extracted text is saved as `content.raw.txt` and `content.txt` for Q&A (same extract). Optional legacy tidy settings remain in config but are off by default and not started from `PUT /api/drive/cache`.

**Supported file types (text for Q&A):** Google Docs/Sheets/Slides (export), uploaded PDF (`pypdf`), Office Open XML (`.docx` / `.xlsx` / `.pptx`), and text-like files (including XML/JSON when Drive labels them or the extension is known). Mislabeled `application/octet-stream` uploads are routed by file extension. Reading any shared file does not require the **Nano** folder. PDF text is cached on the Pi only (`PUT /api/drive/cache`); legacy Drive `.txt` sidecars are not created. The library list hides `.txt` files that match a PDF sidecar name when the PDF is in the same page. `POST /api/drive/files/{id}/export-txt` returns **410 Gone**.

Drive ask classifies questions (summary vs narrow vs default) and adjusts prompts, temperature, and an optional length retry for overview questions. **Summary** questions (e.g. *mitä tämä sisältää*, *yhteenveto*) get multi-sentence prompts and a length retry. **Narrow/count** questions (e.g. *kuinka monta*) use lower temperature on single-shot calls. Cached answers also run **source grounding** when `GOOGLE_DRIVE_ASK_GROUNDING` is true: low-relevance map notes are dropped before reduce, answers with URLs or other markers not in the excerpt are regenerated or rewritten once, and the alignment judge must confirm claims against the provided file text (otherwise Nano returns an uncertain reply instead of a confident wrong answer). Verify cache on the Pi: `GET /api/drive/cache` should show a real `name`, `truncated: false` when possible, and non-empty text under `GOOGLE_DRIVE_CACHE_DIR`.

**Smoke (cached ask):** after `PUT /api/drive/cache`, `POST /api/drive/ask` with `{"question":"…"}` should return **202** within a few seconds (not hang until Cloudflare **524**). Poll `GET /api/drive/ask?job_id=<from body>` until `status` is `ready` or `error` with a `detail` string. `GET /api/health` `version` should match the deployed `pyproject.toml` patch version.

Legacy `POST /api/chat` Drive short-circuit returns **200** with the same LLM failure text in `content` instead of HTTP 503.

**nano-ui handoff (not implemented in nano-core)**

| Topic | Backend | UI work in nano-ui |
|-------|---------|-------------------|
| Library list | `GET /api/drive/library` omits files with no real name (empty or Google placeholders like `nimetön asiakirja`, `Untitled document`, …). See `is_listable_drive_file_name` in `app/integrations/google_drive/listing.py`. | No client filter needed after refresh; optional defensive filter only. |
| Unselect / clear file | `DELETE /api/drive/cache` → **204**; then `GET /api/drive/cache` → **404**. Already wrapped as `deleteDriveCache()` in `home-drive-core.js`. | Add control (e.g. header “Clear”) visible when a file is selected: call `deleteDriveCache()`, reset title/thread/`driveCachedFileId`, disable ask, clear active library row. |

## Background jobs

Registered in `app/scheduler/jobs.py`:

| Job | Interval setting | Action |
|-----|------------------|--------|
| `check_due_timers` | `timer_poll_interval_seconds` | Fire due timers, announce via voice |
| `check_system_health` | `health_check_interval_seconds` | DB, LLM, voice checks; log/announce failures |

## Architecture

```mermaid
flowchart TB
    subgraph client [nano-ui]
        WebUI[Thin display client]
    end

    subgraph api [nano-core API]
        FastAPI
    end

    subgraph assistant [Assistant]
        Orchestrator
        Tools
    end

    subgraph models [Local models]
        direction LR
        ChatModel[Chat model]
    end

    subgraph services [Services]
        direction LR
        Voice
        Scheduler
    end

    SQLite[(SQLite)]

    WebUI -->|REST + SSE| FastAPI --> Orchestrator
    Orchestrator --> ChatModel
    Orchestrator --> Tools
    Orchestrator --> Voice
    Orchestrator --> SQLite
    Tools --> SQLite
    Scheduler --> Tools
```

Data stays on disk (SQLite, workspace files). LLM inference is local unless
`llm_provider` targets Ollama or an external llama.cpp server.

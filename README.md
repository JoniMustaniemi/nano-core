# Nano

**Nano** is a local-first personal assistant that runs on your Raspberry Pi. Your
conversations, timers, and files stay on the device. A self-hosted AI model handles
reasoning — no cloud dependency required.

## How it works

You talk to Nano by chat or voice. Nano orchestrates tools, memory, and scheduling on
the Pi. A local GGUF model powers conversation and planning. SQLite and a workspace
folder keep your data on disk. Voice hardware lets Nano listen and speak. A background
scheduler runs timers and health checks.

```mermaid
flowchart TB
    You[You] -->|chat and voice| Nano[Nano on Raspberry Pi]
    Nano --> Model[Local GGUF model]
    Nano --> Data[(SQLite and workspace)]
    Nano --> Voice[Voice I/O]
    Nano --> Scheduler[Scheduler]
    Scheduler --> Nano
```

## What Nano can do

### Chat and voice

Nano answers questions in plain conversation or coordinates tools when a task needs
action. On Pi hardware, Nano listens for the wake phrase `"hey nano"` and speaks
replies through the speaker. Push-to-talk and remote voice input are supported when
a client is connected. Due timers can be announced out loud.

### Timers

Nano runs countdown timers and stopwatches. Ask to start one, check what is running,
rename an active timer, cancel it, or clear them all.

### Calendar and weather

Nano reads your Google Calendar — list calendars and events for a date range. With
Google authorization, Nano can read Google Drive files by link or file ID (read-only;
OAuth grants account-wide read access, but Nano only fetches files you ask for). When
Nano knows your location, it reports current weather conditions from Open-Meteo.

### Room light (optional)

When `AWOX_BRIDGE_ENABLED` is set, Nano can turn your EGLO/AwoX room light on or off
and adjust brightness or warm/cool white via the local **awox-mesh** bridge on the Pi
(port **8087**; see `.env.example`). Successful room-light tool runs may include optional
`room_light` on `POST /api/chat` responses so nano-ui can sync Home brightness/warmth sliders.

### Memory and files

Nano remembers your chat history and can list persisted internal notes through the agent
or the storage API. In the workspace, Nano can read, write, and list files and run
small local Python scripts.

### Stay informed

Boot and idle status keep you oriented. A background scheduler runs health checks and
can announce problems out loud. When a newer version is available, Nano can prompt you
to update.

### Startup

Nano boots ready on the Pi and greets you when idle. Optional auto-update pulls the
latest code on service start. Background health checks watch the database, model, and
voice stack.

### System actions

Nano runs health diagnostics in plain language. After confirmation, Nano can wipe
stored conversation and note data. When enabled, Nano can reboot the Raspberry Pi or
restart its own service.

## Technical

**Stack:** FastAPI, SQLite, local GGUF (`llama-cpp-python`), voice (GLaDOS-TTS + Vosk),
APScheduler.

**HTTP API:**

- **Chat** — `POST /api/chat`, `GET /api/chat/wake`
- **Status & stream** — `GET /api/status`, `GET /api/greeting`, `GET /api/events` (SSE)
- **Timers** — `PATCH`/`DELETE` on `/api/timers/{id}` and `/api/stopwatches/{id}`
- **Voice** — `/api/voice/*` (TTS, STT, mode, command)
- **Calendar** — `/api/calendar/*`
- **Drive** — `GET /api/drive/library`, `GET/PUT/DELETE /api/drive/cache`, `GET /api/drive/cache/content`, `GET /api/drive/files/{file_id}`, `GET .../content`, `POST /api/drive/ask`
- **Weather** — `GET /api/weather/current` (uses last reported location)
- **Proactive** — `GET /api/proactive`, `POST /api/proactive/dismiss`
- **Health** — `GET /api/health` (public)

**Auth:** `Authorization: Bearer <API_KEY>`; SSE also accepts `?api_key=`.

```mermaid
flowchart LR
    Client[Client] -->|REST and SSE| NanoAPI[Nano API on Pi]
```

**Nano project** (clients and related repos)

| Project | What it is |
|---------|------------|
| [**Nano Core**](https://github.com/JoniMustaniemi/nano-core) | **This repo.** Assistant on the Raspberry Pi. |
| [**Nano UI**](https://github.com/JoniMustaniemi/nano-ui) | Browser front end (REST + SSE). |
| [**Nano Watch**](https://github.com/JoniMustaniemi/nano-watch-companion) | Windows tray display rules; optional forward to Core. |
| [**Nano SailfishOS**](https://github.com/JoniMustaniemi/nano-sailfishOS) | Thin Android text client for Commodore Callback 8020 (no browser). |

For the full HTTP API, architecture, and project layout, see
[docs/README.md](docs/README.md).

# EGLO / AwoX room light (BLE) on the Pi

Nano controls the lamp through a local **awox-mesh** HTTP bridge on port **8087**.
Nano’s API stays on **8080**. Mesh credentials live only in `/home/nano/awox/config.env`
(not in the nano-core git repo).

## Nano configuration

In `/home/nano/nano-core/.env`:

```env
AWOX_BRIDGE_ENABLED=true
AWOX_BRIDGE_BASE_URL=http://127.0.0.1:8087
```

Restart Nano after changing `.env`:

```bash
sudo systemctl restart nano-core
```

Agent tools: `turn_room_light_on`, `turn_room_light_off`, `set_room_light`.

Say e.g. “turn off the light” with voice or chat. Close the Eglo phone app while
Nano controls the lamp (single BLE connection).

## Bridge setup (summary)

1. Install [awox-mesh](https://github.com/paul-schoettl/awox-mesh) in `~/awox-venv`.
2. Configure `~/awox/config.env` (mesh credentials from the AwoX credentials tool;
   **zigbee** password worked for EGLO-ZM-TW @ 3.0.2).
3. `awox discover` → `AWOX_MESH_ID=0x64B4` (example).
4. User systemd unit `awox-mesh.service` with:
   - `ExecStart=/home/nano/awox-venv/bin/awox-mesh-bridge --env-file /home/nano/awox/config.env`
   - `WorkingDirectory=/home/nano/awox`
5. `loginctl enable-linger nano`

Verify: `curl -s http://127.0.0.1:8087/health`

## nano-ui handoff (quick command buttons)

No nano-ui code changes are required if the UI already loads **`GET /api/tool-commands`**
and sends each command’s **`message`** to **`POST /api/chat`** (same as Weather / Timers).

After pulling nano-core with light tools, the API includes a **Home** category:

| `id` | `label` | `message` (send to chat) |
|------|---------|---------------------------|
| `turn_room_light_on` | Light on | Turn on the room light |
| `turn_room_light_off` | Light off | Turn off the room light |
| `set_room_light` | Dim light | Set the room light to 50% brightness |

Example:

```bash
curl -s -H "Authorization: Bearer $API_KEY" http://localhost:8080/api/tool-commands | jq '.[] | select(.category=="Home")'
```

**Not exposed via API:** `AWOX_BRIDGE_ENABLED` and bridge URL stay in the Pi `.env` only.
There is no settings UI in nano-core for mesh credentials (those live in `~/awox/config.env`).

Optional UI polish: show **Home** only when `AWOX_BRIDGE_ENABLED=true` by probing chat once
or adding a future `GET /api/capabilities` flag; today commands always appear if the server
registers the tools (disabled bridge returns a spoken error from the tool handler).
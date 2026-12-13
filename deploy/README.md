# Deploy on Raspberry Pi

## AI HAT+ 2 + Nano

Nano uses `hailo-ollama` on port **8000** for LLM inference on the Hailo-10H NPU.
Nano's HTTP API uses port **8080** by default so it does not conflict with hailo on reboot.

### Prerequisites on the Pi

1. Raspberry Pi 5 with AI HAT+ 2, `hailo-h10-all` installed, `hailortcli fw-control identify` shows `HAILO10H`.
2. GenAI package installed: `hailo_gen_ai_model_zoo_5.1.1_arm64.deb`.
3. `.env` in the repo root with at least:

```env
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:8000
LLM_MODEL=qwen2.5-instruct:1.5b
```

`API_BIND_PORT` defaults to **8080**; only set it if you need a different port.

Pull the model once:

```bash
curl http://localhost:8000/api/pull \
  -H 'Content-Type: application/json' \
  -d '{"model": "qwen2.5-instruct:1.5b", "stream": true}'
```

### Install systemd services

On the Pi, from the nano-core repo:

```bash
sudo ./deploy/install-services.sh
sudo reboot
```

After reboot, both services start automatically:

- `hailo-ollama.service` — Hailo LLM backend (port 8000)
- `nano-core.service` — Nano API (port from `API_BIND_PORT`)

Verify:

```bash
sudo systemctl status hailo-ollama nano-core
curl --silent http://localhost:8000/hailo/v1/list
curl --silent http://localhost:8080/api/health
```

### Correlating mobile UI with API traffic

Uvicorn access lines and application logs from `nano-core` go to journald:

```bash
sudo journalctl -u nano-core -f
```

Successful chat submits also emit `Chat accepted` with `message_len` and a short preview. With the Cloudflare `/api` proxy, the logged client IP is Cloudflare egress, not the phone—match on timestamp during repro.

### Kernel updates

If Hailo stops working after `apt full-upgrade`, rebuild the driver:

```bash
sudo apt install --reinstall h10-hailort-pcie-driver
sudo reboot
```

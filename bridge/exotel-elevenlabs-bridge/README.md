# Exotel ElevenLabs Bridge

This bridge accepts Exotel Voicebot WebSocket audio and connects it to an ElevenLabs Conversational AI agent.

It is included here as sanitized source for the white-label AI voice automation product. Keep all runtime values in environment variables so the setup can move between AWS accounts, Exotel numbers, ElevenLabs agents, WABB senders, and GHL locations without code changes.

## What It Does

- Receives Exotel WebSocket events.
- Streams caller audio to ElevenLabs.
- Streams ElevenLabs audio back to Exotel.
- Supports `/v1/convai/conversation/exotel`.
- Supports `/media` as a simple query-free route.
- Keeps background sound disabled by configuration.

## Required Environment Variables

Create a local `.env` from `.env.example`.

```env
ELEVENLABS_AGENT_ID={{elevenlabs_agent_id}}
ELEVENLABS_API_KEY=replace_with_secure_secret
ELEVENLABS_REGION=india
BRIDGE_PORT=10002
EXOTEL_SAMPLE_RATE=8000
BG_SOUND_FILE=
BG_SOUND_VOLUME=0
LOG_LEVEL=INFO
```

Never commit a real `.env`, API key, PEM file, password, token, or credential.

## Run Locally

```bash
cp .env.example .env
docker compose up --build
curl http://127.0.0.1:10002/health
```

For a local WebSocket smoke test, use:

```bash
python ws_smoke.py
```

## AWS Deployment Notes

Production-style deployment should use:

- Ubuntu EC2
- Docker and Docker Compose plugin
- Nginx reverse proxy
- TLS with Certbot
- Public `wss://` endpoint for Exotel

The AWS account may change later. Do not hardcode:

- AWS account ID
- EC2 IP
- Domain
- Exotel number
- ElevenLabs agent ID
- ElevenLabs API key
- GHL location ID
- WABB sender/token

Use `.env`, DNS, and deployment config for environment-specific values.

## Imported Files

- `bridge.py`: bridge application
- `docker-compose.yml`: local/container runtime
- `.env.example`: placeholder environment template
- `nginx-exotel-bridge-http.conf`: Nginx HTTP/WebSocket proxy example
- `ws_smoke.py`: WebSocket smoke test helper
- `tools/`: sanitized read-only check scripts

## Current Testing Note

Live Exotel testing is paused until Exotel KYC is approved and credits are available.


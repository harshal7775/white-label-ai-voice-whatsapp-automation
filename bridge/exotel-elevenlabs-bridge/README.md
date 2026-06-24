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
ELEVENLABS_API_KEY=
ELEVENLABS_REGION=india
BRIDGE_PORT=10002
EXOTEL_SAMPLE_RATE=16000
BG_SOUND_FILE=
BG_SOUND_VOLUME=0
LOG_LEVEL=INFO
BOT1_STATE_CONTROLLER_ENABLED=false
BOT1_STATE_CONTROLLER_TOOL_NAME=bot1_next_question
BOT1_DIRECT_VOICE_ENABLED=true
BOT1_DIRECT_STT_SILENCE_SECONDS=0.55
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

## Bot 1 State Controller

The bridge includes an optional Bot 1 SDR state controller. The repository
example keeps it disabled by default; the reviewed production deployment
template enables the direct controller path explicitly:

```env
BOT1_STATE_CONTROLLER_ENABLED=false
BOT1_STATE_CONTROLLER_TOOL_NAME=bot1_next_question
```

When enabled, the controller handles an ElevenLabs client tool call and returns the exact next SDR question. It does not change the Exotel audio path.

Required ElevenLabs client tool configuration:

- Tool type: client tool
- Tool name: `bot1_next_question`
- Parameters:
  - `user_transcript` string, optional but recommended
- Tool response usage:
  - The agent must speak only `exact_next_question`.
  - The agent must not schedule callback/demo when `scheduling_allowed=false`.
  - The agent must not ask extra questions beyond `exact_next_question`.

Expected tool result fields:

```json
{
  "current_state": "service_interest",
  "captured_fields": {},
  "missing_required_field": "service_interest",
  "exact_next_question": "Aapko mainly ads, website, follow-up, ya full marketing mein help chahiye?",
  "scheduling_allowed": false
}
```

Rollback:

1. Set `BOT1_STATE_CONTROLLER_ENABLED=false`.
2. Restart only the bridge container.
3. The live call path returns to the existing prompt-only ElevenLabs behavior.

Local tests:

```bash
python -m unittest discover -s tests -p "test_bot1_state_controller.py"
```

## ElevenLabs Knowledge Base And Voice QA

Use `Bot1_Production_Knowledge_Base_V1.docx` as the Bot 1 ElevenLabs knowledge base. Do not paste the document into the system prompt and do not use it to replace the controller-driven flow. Required FAQ interruptions are resolved by the controller and returned inside `spoken_reply`; the agent must speak that result once and resume the same state.

For the next manual QA round, prefer a professional Indian female voice with clear Hindi, English, and Hinglish pronunciation. Changing the live `voice_id` remains an explicit manual configuration step and is not performed by code or deployment.

See `docs/bot1-elevenlabs-knowledge-base-setup.md` for the manual setup checklist.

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

## Production Note

Keep direct voice, controller, and session settings aligned with the tested production environment. Validate `/health` and run the bridge test suite before deployment. Credentials remain runtime-only.

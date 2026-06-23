# White-Label AI Voice + WhatsApp Automation

White-label foundation for agencies that want to call ad leads quickly, qualify them with an AI voice agent, follow up on WhatsApp, and push structured outcomes into GoHighLevel.

This repo is intentionally config-first. One agency can onboard multiple clients by changing configuration and prompt placeholders, not by rewriting product logic.

Start here for handoff/context: `docs/setup-handoff-index.md`

## Architecture

Ads lead -> Voice Bot 1 call -> qualification -> WABB WhatsApp follow-up -> GHL pipeline -> human callback/demo booking.

Primary placeholders:

`{{agency_name}}`, `{{client_name}}`, `{{service_name}}`, `{{city}}`, `{{phone}}`, `{{website}}`, `{{whatsapp_link}}`, `{{ghl_location_id}}`, `{{wabb_sender}}`, `{{exotel_number}}`, `{{elevenlabs_agent_id}}`

## Production Status

The Bot 1 bridge, controller, session continuity, lead intake, Exotel status handling, GHL payloads, WABB payloads, health checks, and dry-run safety gates are implemented. See:

- `docs/production-readiness-status.md`
- `docs/production-go-live-checklist.md`

Live onboarding still requires client-owned Exotel, ElevenLabs, GHL, and WABB credentials and IDs. No live integration is enabled by default.

## Safety Rules

- Do not commit `.env`, API keys, PEM files, credentials, passwords, or private production values.
- Keep all account-specific values configurable.
- Do not hardcode AWS account, Exotel trial number, GHL IDs, WABB tokens, ElevenLabs keys, voice IDs, or agent IDs.

## Developer KT Docs

For senior-developer orientation, start with:

- [Developer KT overview](docs/DEVELOPER_KT_OVERVIEW.md)
- [Codebase structure](docs/CODEBASE_STRUCTURE.md)
- [Voice-call architecture](docs/VOICE_CALL_ARCHITECTURE.md)
- [Bot 1 controller brain](docs/BOT1_CONTROLLER_BRAIN.md)
- [LLM/OpenAI route](docs/LLM_OPENAI_ROUTE.md)
- [Integrations developer map](docs/INTEGRATIONS_DEVELOPER_MAP.md)
- [Current brain limitations](docs/CURRENT_BRAIN_LIMITATIONS.md)

## Local Mock Test Commands

- `npm run validate:mock`: validates stable mock payload examples.
- `npm run test:lead-to-call`: tests the 10-second mock lead-to-call SLA.
- `npm run start:mock-webhook`: starts the local lead-created webhook receiver.
- `npm run mock:exotel-call`: runs the mock Exotel call-trigger adapter.
- `npm run start:mock-call-status`: starts the local mock Exotel call-status webhook.
- `npm run run:summary-handoff`: generates GHL-ready and WABB-ready payloads from a Bot 1 call summary.
- `npm run test:e2e-mock`: runs the full local mock flow from lead received to GHL/WABB handoff.
- `npm run test:scenarios`: tests DNC and hot-lead scenario fixtures.
- `npm run test:retry`: tests no-answer, busy, failed, and disconnected retry handling.
- `npm run test:mock-all`: runs all local mock validation and test flows.
- `npm run test:production-readiness`: validates lead intake, dedupe, call status, GHL/WABB payloads, and health handlers.
- `npm run validate:production-env`: validates required runtime configuration without printing secrets.

Windows PowerShell/Codex note: if `npm` does not work, use `npm.cmd`, for example:

```powershell
npm.cmd run validate:mock
```

Generated local test outputs are written to ignored folder `outputs/mock-test-runs/`. Keep `examples/` for stable sample payloads only.

## Local Mock Tools

Build a Bot 1 call trigger payload from a mock lead and matching client config:

```bash
node scripts/build-call-trigger-payload.js
```

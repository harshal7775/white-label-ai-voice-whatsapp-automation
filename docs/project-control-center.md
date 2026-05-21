# Project Control Center

## 1. Current Project Status

This repo is the single source of truth for the white-label AI auto-caller + WhatsApp + GHL product foundation.

Current live-call debugging is paused because Exotel KYC is pending and Exotel credits are `0`.

Current known platform status:

- AWS EC2 bridge exists in a temporary/testing AWS account.
- Exotel + ElevenLabs bridge has worked in testing.
- Exotel KYC is submitted but not approved.
- Exotel credits are `0`, so paid/live testing should not continue.
- GHL is the final CRM, but subscription/access is not active.
- WABB will be used for WhatsApp automation and Meta/WhatsApp verification.
- Bot 1 flow, questions, and script should remain unchanged unless explicitly approved.

## 2. Repo Structure Summary

```text
README.md
docs/
configs/
deployment/
prompts/
workflows/
```

Purpose by folder:

- `docs/`: handover, architecture, integration, migration, production, and pricing notes.
- `configs/`: white-label example configuration for agency, client, GHL, WABB, and ElevenLabs.
- `deployment/`: portable deployment examples and AWS EC2 notes.
- `prompts/`: Bot 1 prompt templates, Hinglish language behavior, and call summary format.
- `workflows/`: lead-to-call-to-WhatsApp-to-GHL workflow documents.

The sanitized Exotel-ElevenLabs bridge source is inside `bridge/exotel-elevenlabs-bridge/`. This repo also contains docs, templates, example configs, workflow plans, and local mock runners.

## 3. What Is Ready

- White-label product foundation.
- Bot 1 SDR prompt templates.
- Hinglish adaptive language behavior.
- Call summary JSON structure.
- GHL-ready field and pipeline planning.
- WABB WhatsApp automation planning.
- AWS migration checklist.
- Production go-live checklist.
- Client onboarding checklist.
- Placeholder-based config approach.
- Local mock lead-to-call, Exotel adapter, call-status, GHL/WABB handoff, scenario, retry, and end-to-end runners.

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

Windows PowerShell/Codex note: if `npm` does not work, use `npm.cmd`, for example:

```powershell
npm.cmd run validate:mock
```

## Retry Configuration

Default retry settings live in environment/config examples and can be changed per client later:

```text
MAX_RETRY_ATTEMPTS=2
RETRY_DELAY_ATTEMPT_1_MINUTES=15
RETRY_DELAY_ATTEMPT_2_MINUTES=1440
FINAL_NO_ANSWER_DISPOSITION=no_answer_retry
```

- Attempt 1 retry happens after 15 minutes.
- Attempt 2 retry happens the next day.
- After max attempts, mark the final no-answer disposition as `no_answer_retry`.

## 4. What Is Blocked

- Live call testing is blocked by Exotel credits being `0`.
- Production calling is blocked until Exotel KYC is approved.
- GHL live integration is blocked until GHL subscription/access is available.
- WhatsApp automation is blocked until WABB/Meta sender access and templates are available.
- Final production domain/TLS cutover is blocked until deployment target and domain are confirmed.

## 5. Before Exotel KYC / Top-Up

Do now:

- Keep live-call debugging paused.
- Finalize client onboarding data.
- Prepare client-specific config from examples.
- Prepare WhatsApp message templates for approval.
- Prepare GHL field and pipeline plan.
- Keep current Bot 1 script safe.
- Keep AWS bridge untouched unless explicitly approved.

Avoid:

- Paid call tests.
- Exotel flow changes.
- ElevenLabs live agent overwrites.
- AWS bridge restarts or infrastructure changes.

## 6. After Exotel KYC / Top-Up

Do next:

- Confirm credits are active.
- Confirm production/trial number status.
- Verify the Exotel number maps to the intended Voicebot flow.
- Run one controlled call.
- Monitor EC2 bridge logs.
- Validate Exotel WebSocket connection.
- Measure latency by stage: Exotel, bridge, turn detection, LLM, TTS.
- Only then tune latency settings safely.

## 7. Before GHL Subscription

Do now:

- Keep CRM mode as mock/local/webhook-ready.
- Finalize field mapping.
- Finalize pipeline stages.
- Finalize tags and dispositions.
- Prepare sample webhook payloads.
- Define owner assignment rules.
- Define callback/demo booking rules.

Do not:

- Build live GHL integration.
- Hardcode GHL IDs.
- Require GHL credentials.

## 8. After GHL Subscription

Configure:

- `{{ghl_location_id}}`
- Pipeline ID
- Calendar ID
- Owner/user IDs
- Custom fields
- Tags
- Webhook/API credentials
- Contact creation/update workflow
- Opportunity creation/update workflow
- Callback/demo booking workflow

Then test:

- Lead created
- Call started
- Call completed
- Qualified lead
- Hot lead
- Demo booked
- Follow-up requested
- No answer / retry
- DNC

## 9. WABB WhatsApp Automation Plan Summary

WABB will handle WhatsApp sending and Meta/WhatsApp verification.

Required:

- WABB API access
- Sender number: `{{wabb_sender}}`
- Approved templates
- Delivery/read webhooks
- Incoming reply webhook
- DNC/compliance handling

Planned automations:

- No-answer follow-up
- Qualified lead follow-up
- Callback/demo confirmation
- Hot lead human alert
- DNC acknowledgement and suppression

All templates must use placeholders:

`{{agency_name}}`, `{{client_name}}`, `{{service_name}}`, `{{city}}`, `{{phone}}`, `{{website}}`, `{{whatsapp_link}}`

## 10. AWS Migration Notes

The current AWS account is temporary/testing and may change.

Keep portable:

- Do not hardcode AWS account ID.
- Do not hardcode EC2 IP.
- Do not hardcode Exotel number.
- Do not hardcode ElevenLabs agent ID.
- Do not hardcode GHL IDs.
- Do not hardcode WABB tokens.
- Keep runtime values in `.env` or config.

When moving to official AWS:

- Provision EC2.
- Install Docker, Docker Compose, Nginx, Certbot.
- Deploy bridge.
- Add secure `.env`.
- Configure domain and TLS.
- Update Exotel to final `wss://` URL.
- Validate health and WebSocket.
- Run controlled call tests.

## 11. Next 5 Actions Only

Production readiness summary: see `docs/production-readiness-status.md`.

1. Wait for Exotel KYC approval and top up credits.
2. Finalize one client onboarding config using `configs/client.example.json`.
3. Prepare WABB sender/template requirements for approval.
4. Prepare GHL custom fields and pipeline from `docs/ghl-integration-plan.md`.
5. After Exotel credits are active, run one controlled live call and capture EC2 logs.

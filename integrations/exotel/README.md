# Exotel Integration

This folder contains the Exotel call-trigger adapter interface.

Default mode is mock. Live mode is guarded and must not trigger a phone call unless `EXOTEL_LIVE_CALL_APPROVED=true` is set after explicit approval.

## Run Mock Adapter

```bash
npm run mock:exotel-call
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run mock:exotel-call
```

## Live Dry Run / Auth Validation

Keep Exotel secrets outside the repo, for example:

```text
C:\Users\badgu\Downloads\exotel-live.env
```

Run auth validation only:

```powershell
npm.cmd run exotel:auth
```

Run live dry-run request preview for an approved test number without triggering a call:

```powershell
npm.cmd run exotel:dry-run -- --from +917038555308 --lead-id ghl-e2e-harshal-test --client-id ranchi-digital-marketing-agency
```

The dry run prints only masked phone numbers and never prints API keys/tokens.

## Environment Placeholders

- `EXOTEL_SID`
- `EXOTEL_API_KEY`
- `EXOTEL_API_TOKEN`
- `EXOTEL_CALLER_ID`
- `EXOTEL_SUBDOMAIN`
- `EXOTEL_APP_ID_OR_FLOW_ID`
- `EXOTEL_STATUS_CALLBACK_URL`
- `EXOTEL_TIMEOUT_SECONDS`
- `EXOTEL_TIME_LIMIT_SECONDS`

Do not commit real values for these variables.

## Input

Default input:

```text
examples/bot1-call-trigger-payload.json
```

The adapter expects:

- `lead_id`
- `caller_phone`
- `exotel_number`
- `bot_agent_id`
- `client_id`
- `lead_received_at`
- `call_triggered_at`
- `sla_status`

## Output

The mock response includes:

- `provider`
- `mode`
- `call_triggered`
- `provider_call_id`
- `lead_id`
- `client_id`
- `caller_phone_masked`
- `sla_status`
- `next_action`

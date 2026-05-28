# Exotel Call Trigger Adapter

This adapter prepares the outbound Exotel call trigger. Mock mode remains the default. Live mode is guarded by an explicit approval flag.

## Current Status

- Mode: `mock` by default
- Live Exotel API calls: available only with `EXOTEL_LIVE_CALL_APPROVED=true`
- Input: Bot 1 call trigger payload
- Output: mock Exotel trigger response
- Phone logging: masked

## Run

```bash
npm run mock:exotel-call
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run mock:exotel-call
```

Auth validation only, with no live call:

```powershell
npm.cmd run exotel:auth
```

Live dry-run preview, with no live call:

```powershell
npm.cmd run exotel:dry-run -- --from +917038555308 --lead-id ghl-e2e-harshal-test --client-id ranchi-digital-marketing-agency
```

## Input Payload

Default input:

```text
examples/bot1-call-trigger-payload.json
```

Required fields:

- `lead_id`
- `caller_phone`
- `exotel_number`
- `bot_agent_id`
- `client_id`
- `lead_received_at`
- `call_triggered_at`
- `sla_status`

## Mock Response

The adapter returns:

```json
{
  "provider": "exotel",
  "mode": "mock",
  "call_triggered": true,
  "provider_call_id": "{{exotel_call_sid}}",
  "lead_id": "{{lead_id}}",
  "client_id": "{{client_id}}",
  "caller_phone_masked": "{{phone_masked}}",
  "sla_status": "within_sla",
  "next_action": "wait_for_call_status"
}
```

## Live Env Placeholders

- `EXOTEL_SID`
- `EXOTEL_API_KEY`
- `EXOTEL_API_TOKEN`
- `EXOTEL_CALLER_ID`
- `EXOTEL_SUBDOMAIN`
- `EXOTEL_APP_ID_OR_FLOW_ID`
- `EXOTEL_STATUS_CALLBACK_URL`
- `EXOTEL_TIMEOUT_SECONDS`
- `EXOTEL_TIME_LIMIT_SECONDS`

Keep real values in local/server environment only. Do not commit secrets.

## Live Mode Guardrails

- Exotel KYC and credits must be active.
- Production caller ID must be confirmed.
- Exotel flow and Voicebot URL must be published.
- The adapter requires explicit live mode configuration.
- A real call requires `EXOTEL_LIVE_CALL_APPROVED=true`.
- Logs must continue to mask caller phone numbers.
- Failed live trigger should queue immediate retry without delaying the lead-to-call SLA path.

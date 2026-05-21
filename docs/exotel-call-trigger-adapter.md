# Exotel Call Trigger Adapter

This adapter prepares the future outbound Exotel call trigger. It is mock-only right now and must not make real phone calls.

## Current Status

- Mode: `mock`
- Live Exotel API calls: disabled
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

## Future Live Env Placeholders

- `EXOTEL_SID`
- `EXOTEL_API_KEY`
- `EXOTEL_API_TOKEN`
- `EXOTEL_CALLER_ID`
- `EXOTEL_SUBDOMAIN`

Keep real values in local/server environment only. Do not commit secrets.

## Live Mode Guardrails

Before live mode is added:

- Exotel KYC and credits must be active.
- Production caller ID must be confirmed.
- Exotel flow and Voicebot URL must be published.
- The adapter must require explicit live mode configuration.
- Logs must continue to mask caller phone numbers.
- Failed live trigger should queue immediate retry without delaying the lead-to-call SLA path.

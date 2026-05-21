# Exotel Integration

This folder contains the Exotel call-trigger adapter interface.

Current mode is mock only. It validates a Bot 1 call trigger payload and returns the response shape that the live Exotel adapter should return later. It must not make live Exotel API calls until explicitly approved.

## Run Mock Adapter

```bash
npm run mock:exotel-call
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run mock:exotel-call
```

## Future Environment Placeholders

- `EXOTEL_SID`
- `EXOTEL_API_KEY`
- `EXOTEL_API_TOKEN`
- `EXOTEL_CALLER_ID`
- `EXOTEL_SUBDOMAIN`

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

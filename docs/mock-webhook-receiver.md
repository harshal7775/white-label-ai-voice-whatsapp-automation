# Mock Webhook Receiver

This local-only receiver prepares the future lead webhook entry point for ads, forms, or GHL. It validates the incoming lead, loads the matching client config, builds a Bot 1 call trigger payload, calls the mock Exotel adapter internally, and tracks the 10-second lead-to-call SLA.

It does not call live Exotel, ElevenLabs, GHL, WABB, or any external service.

## Endpoint

```text
POST /webhooks/lead-created
```

Default local URL:

```text
http://localhost:3100/webhooks/lead-created
```

## Required Fields

- `lead_id`
- `agency_id`
- `client_id`
- `phone` or `lead.phone`
- `lead_received_at`

## Run

```bash
npm run start:mock-webhook
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run start:mock-webhook
```

Optional port override:

```powershell
$env:MOCK_WEBHOOK_PORT=3200
npm.cmd run start:mock-webhook
```

## Test With Curl

```bash
curl -X POST http://localhost:3100/webhooks/lead-created \
  -H "Content-Type: application/json" \
  --data @examples/mock-lead-created.json
```

## Test With PowerShell

```powershell
$payload = Get-Content .\examples\mock-lead-created.json -Raw
Invoke-RestMethod `
  -Method Post `
  -Uri http://localhost:3100/webhooks/lead-created `
  -ContentType "application/json" `
  -Body $payload
```

For a real timestamp SLA test:

```powershell
$lead = Get-Content .\examples\mock-lead-created.json -Raw | ConvertFrom-Json
$lead.lead_received_at = (Get-Date).ToUniversalTime().ToString("o")
$json = $lead | ConvertTo-Json -Depth 10
Invoke-RestMethod `
  -Method Post `
  -Uri http://localhost:3100/webhooks/lead-created `
  -ContentType "application/json" `
  -Body $json
```

## Response

The response includes:

- `lead_id`
- `client_id`
- `call_trigger_ready`
- `call_trigger_delay_seconds`
- `sla_status`
- `exotel_mock_call_triggered`
- `provider`
- `mode`
- `provider_call_id`
- `next_action`
- `exotel_response`
- `call_trigger_payload`

`next_action` is `wait_for_call_status` after the internal mock Exotel adapter accepts the call trigger payload.

## Logging

The server logs only non-sensitive routing data:

- `lead_id`
- `client_id`
- `delay_seconds`
- `sla_status`
- `provider`
- `next_action`

It must not log API keys, tokens, passwords, PEM files, or private credentials.

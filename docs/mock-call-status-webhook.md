# Mock Call Status Webhook

This local-only endpoint prepares the future Exotel call status webhook. It accepts mock call status events and maps provider statuses into internal dispositions for later CRM, retry, and WhatsApp workflows.

It does not trigger live GHL, WABB, AWS, Exotel, or ElevenLabs actions.

## Endpoint

```text
POST /webhooks/exotel/call-status
```

Default local URL:

```text
http://localhost:3101/webhooks/exotel/call-status
```

## Run

```bash
npm run start:mock-call-status
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run start:mock-call-status
```

Optional port override:

```powershell
$env:MOCK_CALL_STATUS_PORT=3201
npm.cmd run start:mock-call-status
```

## Required Fields

- `lead_id`
- `client_id`
- `provider_call_id`
- `call_status`
- `call_started_at`
- `call_ended_at`
- `call_duration_seconds`

## Supported Statuses

- `initiated`
- `ringing`
- `answered`
- `completed`
- `no_answer`
- `busy`
- `failed`
- `disconnected`

## Status Mapping

| Provider status | Internal disposition | Next action |
| --- | --- | --- |
| `initiated` | `call_initiated` | `wait_for_answer` |
| `ringing` | `call_ringing` | `wait_for_answer` |
| `answered` | `call_answered` | `wait_for_call_completion` |
| `completed` | `call_completed` | `wait_for_call_summary` |
| `no_answer` | `no_answer_retry` | `queue_retry` |
| `busy` | `retry_required` | `queue_retry` |
| `failed` | `retry_required` | `queue_retry` |
| `disconnected` | `call_disconnected` | `review_call_disconnect` |

## Test With Curl

```bash
curl -X POST http://localhost:3101/webhooks/exotel/call-status \
  -H "Content-Type: application/json" \
  --data @examples/exotel-call-status-webhook.json
```

## Test With PowerShell

```powershell
$payload = Get-Content .\examples\exotel-call-status-webhook.json -Raw
Invoke-RestMethod `
  -Method Post `
  -Uri http://localhost:3101/webhooks/exotel/call-status `
  -ContentType "application/json" `
  -Body $payload
```

## Logging

Logs include only non-sensitive workflow identifiers and status values:

- `lead_id`
- `client_id`
- `call_status`
- `internal_disposition`
- `next_action`

Do not log API keys, tokens, caller phone numbers, passwords, PEM files, or credentials.

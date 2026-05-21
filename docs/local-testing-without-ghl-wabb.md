# Local Testing Without GHL Or WABB

## Purpose

Test the data flow locally while Exotel KYC/credits, GHL subscription, and WABB access are pending.

No real API calls are required.

## Test Flow

```text
examples/mock-lead-created.json
  -> Bot 1 call trigger payload
  -> examples/bot1-call-summary.json
  -> examples/ghl-contact-update-payload.json
  -> examples/wabb-whatsapp-trigger-payload.json
```

## What To Validate

- Client config uses placeholders only.
- GHL payload is GHL-ready but mock mode.
- WABB payload is WABB-ready but mock mode.
- DNC handling is respected.
- Vague callback time does not become booked meeting.
- Hot lead criteria are applied.
- Lead-to-call trigger delay is tracked.
- `sla_status=within_sla` when `call_trigger_delay_seconds <= 10`.
- `sla_status=breached` when `call_trigger_delay_seconds > 10`.

## Verify Lead-To-Call Delay Locally

Use `examples/mock-lead-created.json` as the incoming webhook event.

Local validation steps:

1. Set `lead_received_at` to the time the mock webhook event is accepted.
2. Create the Bot 1 call trigger payload immediately after required field validation.
3. Set `call_triggered_at` at the moment the mock trigger payload is created.
4. Calculate `call_trigger_delay_seconds = call_triggered_at - lead_received_at`.
5. Confirm the delay is `<= 10`.
6. If delay is greater than `10`, set `sla_status=breached`.

Important:

- Test this as an instant webhook flow.
- Do not simulate polling.
- Do not wait for GHL, WABB, enrichment, or optional fields.
- If a future live Exotel call trigger fails, queue retry immediately and preserve the original delay log.

## What Not To Do

- Do not call Exotel.
- Do not call GHL APIs.
- Do not call WABB APIs.
- Do not call ElevenLabs APIs.
- Do not use real credentials.

## Required Config

Use:

- `configs/client-config.example.json`
- `configs/ghl.example.json`
- `configs/wabb.example.json`

Runtime secrets belong only in `.env`, never in git.

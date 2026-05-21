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


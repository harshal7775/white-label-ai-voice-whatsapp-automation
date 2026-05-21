# Mock Payload Validation

Use the local validator before live Exotel, GHL, or WABB integration.

## What It Checks

The validator checks:

- `examples/mock-lead-created.json`
- `examples/bot1-call-summary.json`
- `examples/ghl-contact-update-payload.json`
- `examples/wabb-whatsapp-trigger-payload.json`

Validation includes:

- Required fields exist.
- Critical fields are not empty.
- Phone number exists.
- `lead_id`, `agency_id`, and `client_id` exist where needed.
- `lead_received_at`, `call_triggered_at`, `call_trigger_delay_seconds`, and `sla_status` exist.
- `sla_status` is valid.
- If `call_trigger_delay_seconds > 10`, `sla_status` must be `breached`.
- Disposition and next action values are valid.
- DNC handling is consistent.
- WABB payload has a message template/event type.
- GHL payload has contact and opportunity fields.

## Run

From the repo root:

```bash
node scripts/validate-mock-payloads.js
```

Expected success output:

```text
Mock payload validation passed.
Checked 4 files.
```

## Current Scope

This is local-only. It does not call:

- AWS
- Exotel
- ElevenLabs
- GHL
- WABB

Do not add real credentials to example payloads.


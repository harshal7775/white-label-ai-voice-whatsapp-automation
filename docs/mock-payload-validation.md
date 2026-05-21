# Mock Payload Validation

Use the local validator before live Exotel, GHL, or WABB integration.

## What It Checks

The validator checks:

- `examples/mock-lead-created.json`
- `examples/bot1-call-trigger-payload.json`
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
- Call trigger payload has `caller_phone`, `client_brand_name`, `bot_agent_id`, `exotel_number`, and language fields.
- Call trigger `bot_agent_id` and `exotel_number` remain placeholders, not real production values.
- No real secrets, API keys, PEM/private keys, real agent IDs, or credentials appear in the call trigger payload.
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
Checked 5 files.
```

## Current Scope

This is local-only. It does not call:

- AWS
- Exotel
- ElevenLabs
- GHL
- WABB

Do not add real credentials to example payloads.

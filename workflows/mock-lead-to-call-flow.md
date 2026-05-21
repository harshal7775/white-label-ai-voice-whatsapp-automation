# Mock Lead To Bot 1 Call Flow

## Purpose

Prepare the local/mock integration layer before Exotel KYC, GHL subscription, and WABB access are ready.

No live AWS, Exotel, ElevenLabs, GHL, or WABB calls are made by this workflow.

## Flow

```text
mock lead input
  -> instant webhook trigger
  -> validate required fields only
  -> create Bot 1 call trigger payload
  -> pass payload to Exotel trigger later
  -> queue immediate retry if call trigger fails
  -> log lead-to-call delay and SLA status
  -> store lead event locally/mock
```

## Critical SLA

As soon as a new lead is received, the AI outbound call must be triggered within `10` seconds.

Required timing fields:

- `lead_received_at`
- `call_triggered_at`
- `call_trigger_delay_seconds`
- `sla_status`

`sla_status` values:

- `within_sla`
- `breached`
- `not_triggered`

## Trigger Rules

- Use an instant webhook trigger, not polling.
- Validate only required fields before triggering the call:
  - `lead_id`
  - `phone`
  - `client_id`
  - `elevenlabs_agent_id`
  - `exotel_number`
- Do not wait for enrichment, CRM sync, WhatsApp setup, or optional fields before triggering the call.
- If the Exotel call trigger fails, queue retry immediately.
- Log delay and mark `sla_status=breached` if `call_trigger_delay_seconds > 10`.

## Input

See:

```text
examples/mock-lead-created.json
```

## Bot 1 Call Trigger Payload

The future call trigger should include:

```json
{
  "agency_id": "{{agency_id}}",
  "client_id": "{{client_id}}",
  "lead_id": "{{lead_id}}",
  "lead_received_at": "{{lead_received_at}}",
  "call_triggered_at": "{{call_triggered_at}}",
  "call_trigger_delay_seconds": 0,
  "sla_status": "within_sla",
  "exotel_number": "{{exotel_number}}",
  "caller_phone": "{{phone}}",
  "elevenlabs_agent_id": "{{elevenlabs_agent_id}}",
  "service_context": "{{service_name}}",
  "language_mode": "hindi_english_hinglish_adaptive",
  "crm_mode": "mock",
  "whatsapp_mode": "mock"
}
```

## Current Mode

Use mock/local payload generation only.

## Later Live Mode

When Exotel KYC and credits are active:

- Replace mock call trigger with real Exotel outbound call trigger.
- Keep payload shape stable.
- Keep IDs and secrets in `.env`, not code.

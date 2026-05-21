# Mock Lead To Bot 1 Call Flow

## Purpose

Prepare the local/mock integration layer before Exotel KYC, GHL subscription, and WABB access are ready.

No live AWS, Exotel, ElevenLabs, GHL, or WABB calls are made by this workflow.

## Flow

```text
mock lead input
  -> validate client config
  -> create Bot 1 call trigger payload
  -> pass payload to Exotel trigger later
  -> store lead event locally/mock
```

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


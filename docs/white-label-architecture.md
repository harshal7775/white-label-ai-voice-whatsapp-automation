# White-Label Architecture

## Goal

Allow `{{agency_name}}` to onboard multiple clients by changing config and templates.

## Flow

```text
Ad lead
  -> Lead receiver / webhook
  -> Exotel outbound or inbound Voice Bot 1 call
  -> ElevenLabs SDR qualification
  -> Structured call summary
  -> WABB WhatsApp follow-up
  -> GHL contact + opportunity
  -> Human callback / demo booking
```

## Configurable Per Agency

- `agency_id`
- `{{agency_name}}`
- WABB sender
- GHL location
- Default owner
- Default pipeline

## Configurable Per Client

- `client_id`
- `{{client_name}}`
- `{{service_name}}`
- `{{city}}`
- `{{phone}}`
- `{{website}}`
- `{{whatsapp_link}}`
- `{{exotel_number}}`
- `{{elevenlabs_agent_id}}`
- Voice preference
- Qualification questions
- Handoff rules


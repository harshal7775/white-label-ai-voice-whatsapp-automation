# GHL To WABB Trigger Flow

## Purpose

Prepare WhatsApp follow-up events for WABB after call summary and GHL-ready mapping.

Current mode is mock until WABB access and Meta/WhatsApp verification are active.

## Flow

```text
GHL-ready payload
  -> inspect disposition / next_action
  -> choose WhatsApp template
  -> create WABB-ready trigger payload
  -> mock send locally
```

## Input

See:

```text
examples/ghl-contact-update-payload.json
```

## Output

See:

```text
examples/wabb-whatsapp-trigger-payload.json
```

## Trigger Mapping

- `no_answer_retry` -> no-answer follow-up template
- `interested` -> qualified lead follow-up
- `hot_lead_detected` -> hot lead follow-up + human alert
- `demo_booked` -> callback/demo confirmation
- `follow_up_requested` -> callback follow-up
- `do_not_contact` -> no marketing message; mark DNC

## WABB Requirements Later

- WABB sender: `{{wabb_sender}}`
- Approved template IDs
- API credentials in `.env`
- Delivery/read webhook
- Incoming reply webhook


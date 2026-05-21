# Call Summary To GHL Payload

## Purpose

Convert Bot 1 call summary into a GHL-ready contact and opportunity update payload.

GHL is the final CRM, but current mode is mock until subscription/access is active.

## Flow

```text
Bot 1 call summary
  -> normalize disposition
  -> score hot lead
  -> map contact fields
  -> map opportunity fields
  -> produce GHL-ready payload
```

## Input

See:

```text
examples/bot1-call-summary.json
```

## Output

See:

```text
examples/ghl-contact-update-payload.json
```

## Rules

- Do not create live GHL records in mock mode.
- Do not hardcode GHL location, pipeline, calendar, or owner IDs.
- If callback time is vague, set `next_action=human_confirm_time`.
- If user requests DNC, set:
  - `disposition=do_not_contact`
  - `next_action=mark_dnc`
  - `do_not_contact=true`

## Hot Lead Criteria

Set `hot_lead=true` if the lead has:

- Clear service requirement
- Immediate/this week/this month urgency
- Decision maker available
- Demo/pricing/human request
- Active marketing problem or active ad spend


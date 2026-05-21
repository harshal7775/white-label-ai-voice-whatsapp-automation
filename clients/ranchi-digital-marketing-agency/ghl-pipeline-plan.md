# GHL Pipeline Plan

GHL is the final CRM, but subscription/access is not active yet. Keep this in mock mode until GHL is purchased.

## Custom Fields

- `agency_id`
- `client_id`
- `business_name`
- `business_type`
- `city_or_region`
- `target_market`
- `service_interest`
- `current_marketing_status`
- `current_lead_source`
- `lead_handling_process`
- `pain_points`
- `monthly_lead_volume`
- `urgency`
- `decision_maker_status`
- `language_preference`
- `callback_datetime`
- `bot1_summary`
- `disposition`
- `next_action`
- `human_handoff_required`
- `hot_lead`
- `do_not_contact`

## Pipeline Stages

- New Lead
- Bot 1 Called
- Qualified
- Hot Lead
- Callback/Demo Booked
- Follow-Up Required
- No Answer / Retry
- Not Interested
- DNC

## Tags

- `ranchi_agency`
- `bot1_called`
- `marketing_lead`
- `qualified_lead`
- `hot_lead`
- `callback_booked`
- `whatsapp_followup_sent`
- `no_answer`
- `dnc`

## After GHL Subscription

Configure:

- `{{ghl_location_id}}`
- Pipeline ID
- Calendar ID
- Owner/user ID
- API/webhook access
- Contact create/update workflow
- Opportunity create/update workflow
- Callback/demo workflow


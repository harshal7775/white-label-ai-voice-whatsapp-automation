# GHL Integration Plan

Final CRM target: GoHighLevel only.

## Required Custom Fields

- `agency_id`
- `agency_name`
- `client_id`
- `client_name`
- `lead_source`
- `source_channel`
- `ad_platform`
- `campaign_id`
- `campaign_name`
- `lead_form_name`
- `service_interest`
- `business_name`
- `business_type`
- `city_or_region`
- `target_market`
- `current_marketing_status`
- `current_lead_source`
- `lead_handling_process`
- `pain_points`
- `monthly_lead_volume`
- `urgency`
- `decision_maker_status`
- `language_preference`
- `call_disposition`
- `next_action`
- `callback_datetime`
- `booked_meeting_datetime`
- `bot1_summary`
- `hot_lead`
- `human_handoff_required`
- `do_not_contact`

## Pipeline Stages

- New Lead
- Called
- Qualified
- Hot Lead
- Follow-up Required
- Callback/Demo Booked
- Not Interested
- DNC
- No Answer / Retry

## Tags

- `bot1_called`
- `qualified_lead`
- `hot_lead`
- `callback_booked`
- `whatsapp_sent`
- `no_answer`
- `dnc`

## Call Outcome Mapping

- `interested`
- `demo_booked`
- `follow_up_requested`
- `no_answer_retry`
- `not_interested`
- `wrong_number`
- `do_not_contact`
- `human_handoff_required`
- `hot_lead_detected`
- `incomplete_qualification`
- `decision_maker_unavailable`

## Configure After GHL Purchase

- `{{ghl_location_id}}`
- API/private integration
- Pipeline ID
- Calendar ID
- Owner/user IDs
- Webhook endpoint
- Contact and opportunity creation workflows


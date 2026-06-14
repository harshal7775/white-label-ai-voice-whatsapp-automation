# GHL Pipeline Plan

GHL is the final CRM for this outbound Bot 1 flow. Current mode remains mock/local until GHL subscription and access are active.

Bot 1 must save structured data into GHL fields, not only a free-text note. The call summary should update both the contact and opportunity/pipeline stage.

## Contact Custom Fields

Use GHL-ready custom field names:

- `agency_id`
- `agency_name`
- `client_id`
- `client_name`
- `lead_id`
- `lead_source`
- `campaign_name`
- `ad_platform`
- `lead_form_name`
- `business_name`
- `business_type`
- `industry`
- `city_or_region`
- `target_market`
- `service_interest`
- `requested_services`
- `current_marketing_status`
- `current_ad_status`
- `current_lead_source`
- `lead_handling_process`
- `pain_points`
- `monthly_lead_volume`
- `urgency`
- `start_timeline`
- `decision_maker_status`
- `preferred_follow_up_channel`
- `booked_meeting_datetime`
- `callback_datetime`
- `language_preference`
- `objections_raised`
- `assigned_owner`
- `bot1_call_disposition`
- `bot1_summary`
- `next_action`
- `next_action_date`
- `human_handoff_required`
- `hot_lead`
- `do_not_contact`
- `bot2_enabled`
- `bot2_context_ready`

## Opportunity Fields

- `pipeline_id`
- `pipeline_stage`
- `opportunity_name`
- `opportunity_value`
- `source_campaign`
- `service_interest`
- `requested_services`
- `urgency`
- `decision_maker_status`
- `assigned_owner`
- `bot1_disposition`
- `next_step`
- `meeting_datetime`
- `human_handoff_required`
- `bot2_enabled`

## Pipeline Stages

Support these stages exactly:

1. `New lead`
2. `Bot 1 contacted`
3. `Interested`
4. `Demo/consultation booked`
5. `Follow-up requested`
6. `No answer / retry`
7. `Not interested`
8. `Wrong number / invalid lead`
9. `Do not contact`

## Disposition Mapping

| Bot 1 disposition | GHL stage | Next action |
| --- | --- | --- |
| `new_lead` | `New lead` | `trigger_bot1_call` |
| `bot1_contacted` | `Bot 1 contacted` | `save_summary` |
| `interested` | `Interested` | `book_human_demo` |
| `demo_booked` | `Demo/consultation booked` | `send_confirmation` |
| `follow_up_requested` | `Follow-up requested` | `schedule_follow_up` |
| `no_answer_retry` | `No answer / retry` | `retry_call` |
| `not_interested` | `Not interested` | `close_nurture_optional` |
| `wrong_number` | `Wrong number / invalid lead` | `close_invalid_lead` |
| `do_not_contact` | `Do not contact` | `mark_dnc` |
| `human_handoff_required` | `Interested` | `notify_human_owner` |
| `hot_lead_detected` | `Interested` | `priority_human_callback` |

## Routing Rules

- If interested, book or request a human sales calendar by default.
- If `bot2_enabled=true`, pass structured context to Bot 2 instead.
- Bot 2 must not run unless the paid Bot 2 plan is active.
- If DNC is requested, stop future contact automatically.
- If no answer, use controlled retry logic.
- If complex pricing, negotiation, or a technical question comes up, create human handoff/internal notification.

## GHL Workflows Required

- Lead form submission -> create/update contact -> trigger Bot 1 callback flow.
- Bot 1 call completed -> save structured summary, disposition, next step, and opportunity stage.
- Interested -> send WhatsApp/email follow-up -> book human sales calendar by default.
- Demo booked -> send confirmation and reminders.
- No answer -> retry with controlled attempts and timing.
- DNC requested -> set DNC flag and stop future contact.
- Stale lead list uploaded -> place lead in reactivation campaign and Bot 1 outreach queue.
- Hot lead, booked meeting, complex question, or pricing negotiation -> internal notification/task for assigned owner.

## Tags

- `ranchi_agency`
- `bot1_contacted`
- `marketing_lead`
- `interested`
- `qualified_lead`
- `hot_lead`
- `demo_booked`
- `follow_up_requested`
- `no_answer_retry`
- `not_interested`
- `wrong_number`
- `dnc`
- `human_handoff_required`

## After GHL Subscription

Configure:

- `{{ghl_location_id}}`
- Pipeline ID
- Stage IDs
- Calendar ID for human sales calendar
- Owner/user ID
- API/webhook access
- Contact create/update workflow
- Opportunity create/update workflow
- WhatsApp/email confirmation workflow
- Internal notification workflow

Do not hardcode GHL IDs in code. Keep them configurable per account/campaign.

## Live GHL Mapping

Live GHL location inspected and configured on 2026-05-28:

- Location: `YLO`
- Location ID: `TwuVQX4WFmw01ynlWBsE`
- Pipeline: `Marketing Pipeline`
- Pipeline ID: `bqJtjuYbWi12D2zUo8mH`

Created Bot 1 custom fields and tags are mapped in:

```text
clients/ranchi-digital-marketing-agency/ghl-live-mapping.json
```

Current Bot 1 pipeline mapping:

| Bot 1 stage | Stage ID |
| --- | --- |
| `Bot 1 contacted` | `fbb072a1-3ff5-4a25-97aa-ad57ceee538c` |
| `Interested` | `79123c67-3a46-417c-a8f9-6d4fe3b60304` |
| `Demo/consultation booked` | `56ed6675-747e-45c3-9d1e-55b4cddfd8be` |
| `Follow-up requested` | `b4e9a1e2-e347-4cf0-970e-b2931ff3b4d8` |
| `No answer / retry` | `2a66d20e-b483-4f83-977f-ddb05443ca73` |
| `Not interested` | `fd42e769-a8fe-43db-b355-17a1623cbe71` |
| `Wrong number / invalid lead` | `fd02caa6-a6b0-4d95-8216-314b0d2a6c80` |
| `Do not contact` | `c5255c94-04a2-4a92-9cc3-eba351ed3ac9` |

The exact Bot 1 stages were created manually in GHL. The checked-in mapping
contains IDs only, never a private integration token.

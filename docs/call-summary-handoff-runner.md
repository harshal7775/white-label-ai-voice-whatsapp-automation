# Call Summary Handoff Runner

This local-only runner takes a Bot 1 call summary and prepares mock payloads for:

- GHL contact and opportunity update
- WABB WhatsApp follow-up trigger

It does not call live GHL, WABB, Exotel, ElevenLabs, AWS, or any external service.

## Run

```bash
npm run run:summary-handoff
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run run:summary-handoff
```

## Input

```text
examples/bot1-call-summary.json
```

Required fields:

- `lead_id`
- `agency_id`
- `client_id`
- `summary.phone`
- `summary.disposition`
- `summary.next_action`

## Output

```text
examples/call-summary-handoff-result.json
```

The output includes:

- `ghl_payload`
- `wabb_payload`
- `whatsapp_action`
- `disposition`
- `next_action`
- `hot_lead`
- `do_not_contact`

## Rules

- If `do_not_contact=true` or `disposition=do_not_contact`, no WABB follow-up payload is generated and `whatsapp_action=blocked_dnc`.
- If `hot_lead=true`, GHL `next_action=human_handoff_required` and WABB `event=hot_lead_followup`.
- If `disposition=no_answer_retry`, WABB `event=missed_call_followup`.
- If `disposition=demo_booked`, WABB `event=demo_confirmation`.
- Console logs mask phone numbers.

## Validation

After running the handoff:

```bash
npm run validate:mock
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run validate:mock
```

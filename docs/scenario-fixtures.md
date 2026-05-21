# Scenario Fixtures

These local fixtures verify special Bot 1 handoff behavior without calling live GHL, WABB, Exotel, ElevenLabs, or AWS.

## Run

```bash
npm run test:scenarios
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run test:scenarios
```

## Fixtures

Inputs:

- `examples/scenarios/dnc-call-summary.json`
- `examples/scenarios/hot-lead-call-summary.json`

Generated expected outputs:

- `examples/scenarios/dnc-handoff-result.json`
- `examples/scenarios/hot-lead-handoff-result.json`

## DNC Rule

For do-not-contact leads:

- `disposition=do_not_contact`
- `do_not_contact=true`
- WABB follow-up is blocked
- `whatsapp_action=blocked_dnc`
- GHL `next_action=mark_dnc`

## Hot Lead Rule

For hot leads:

- `hot_lead=true`
- `human_handoff_required=true`
- `disposition=hot_lead_detected` or `interested`
- GHL `next_action=human_handoff_required`
- WABB `event=hot_lead_followup`

## Logging

Console logs mask phone numbers and show only workflow identifiers, disposition, next action, WhatsApp action, and output file.

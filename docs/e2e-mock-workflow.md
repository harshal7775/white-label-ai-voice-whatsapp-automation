# End-to-End Mock Workflow

This command runs the full local mock flow without calling any live service:

```text
mock lead received
-> client config lookup
-> call trigger payload
-> mock Exotel call trigger
-> mock call status completed
-> mock Bot 1 call summary
-> GHL-ready payload
-> WABB-ready follow-up payload
```

No live Exotel, GHL, WABB, ElevenLabs, or AWS calls are made.

## Run

```bash
npm run test:e2e-mock
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run test:e2e-mock
```

## Validation

```bash
npm run validate:mock
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run validate:mock
```

## Inputs

- `examples/mock-lead-created.json`
- `examples/bot1-call-summary.json`
- matching client config from `clients/*/client-config.json.example`

## Output

```text
examples/e2e-mock-workflow-result.json
```

The output includes:

- `lead_id`
- `agency_id`
- `client_id`
- `sla_status`
- `exotel_mock_call_triggered`
- `call_status`
- `internal_disposition`
- `ghl_payload_ready`
- `wabb_payload_ready`
- `next_action`
- full mock payloads for traceability

## Timestamp Tracking

The runner records:

- `lead_received_at`
- `call_triggered_at`
- `call_status_received_at`
- `summary_processed_at`
- `handoff_generated_at`

It calculates:

- `call_trigger_delay_seconds`
- `total_mock_workflow_seconds`

## SLA Rule

If `call_trigger_delay_seconds <= 10`, `sla_status=within_sla`.

If `call_trigger_delay_seconds > 10`, `sla_status=sla_breached`.

## Logging

Console logs mask phone numbers and show only workflow status, SLA metrics, and readiness flags.

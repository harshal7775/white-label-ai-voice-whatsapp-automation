# Lead To Call SLA Test

This local-only mock test verifies that the time from lead receipt to Bot 1 call trigger payload creation stays within the required `10` second SLA.

It does not trigger Exotel, ElevenLabs, GHL, WABB, AWS, or any live service.

## Run

```bash
npm run test:lead-to-call
```

On Windows PowerShell, if `npm` is blocked by execution policy, use:

```bash
npm.cmd run test:lead-to-call
```

## What It Does

1. Reads `examples/mock-lead-created.json`.
2. Loads the matching client config using `agency_id` and `client_id`.
3. Sets `lead_received_at` to the current timestamp.
4. Builds a Bot 1 call trigger payload.
5. Sets a real `call_triggered_at`.
6. Calculates `call_trigger_delay_seconds`.
7. Marks:
   - `sla_status=met` if delay is `<= 10`
   - `sla_status=breached` if delay is `> 10`
8. Creates `outputs/mock-test-runs/` if missing.
9. Writes a timestamped output file such as:

```text
outputs/mock-test-runs/lead-to-call-test-2026-05-21T18-30-00Z.json
```

Generated outputs are ignored by git. Keep `examples/` for stable sample payloads only.

## Expected Console Output

```text
lead_id: {{lead_id}}
client_id: {{client_id}}
delay_seconds: 0
sla_status: met
output_file: outputs/mock-test-runs/lead-to-call-test-2026-05-21T18-30-00Z.json
```

# Retry And No-Answer Scenarios

These local fixtures test call status outcomes that require retry or review logic. They do not make real Exotel, GHL, WABB, ElevenLabs, or AWS calls.

## Run

```bash
npm run test:retry
```

Windows PowerShell/Codex fallback:

```powershell
npm.cmd run test:retry
```

## Input Fixtures

- `examples/scenarios/no-answer-call-status.json`
- `examples/scenarios/busy-call-status.json`
- `examples/scenarios/failed-call-status.json`
- `examples/scenarios/disconnected-call-status.json`

## Output

```text
examples/scenarios/retry-result.json
```

## Retry Config

Defaults:

```text
MAX_RETRY_ATTEMPTS=2
RETRY_DELAY_ATTEMPT_1_MINUTES=15
RETRY_DELAY_ATTEMPT_2_MINUTES=1440
FINAL_NO_ANSWER_DISPOSITION=no_answer_retry
```

These are config values and can be changed per client later.

Default behavior:

- Attempt 1 retry is scheduled after `15` minutes.
- Attempt 2 retry is scheduled after `1440` minutes, which is the next day.
- After max retry attempts, mark the final no-answer disposition as `no_answer_retry`.
- Local tests can override these values with environment variables.

## Expected Mapping

| Call status | Internal disposition | Next action | Retry delay |
| --- | --- | --- | --- |
| `no_answer` | `no_answer_retry` | `retry_call` | `15` |
| `busy` | `retry_required` | `retry_call` | `15` |
| `failed` | `retry_required` | `check_provider_error` | `15` |
| `disconnected` | `call_disconnected` | `manual_review_or_retry` | `15` |

## Logging

Console logs mask caller phone numbers and show only scenario, lead/client placeholders, disposition, next action, retry attempt, and retry delay.

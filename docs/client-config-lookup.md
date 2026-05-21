# Client Config Lookup

Use this local-only flow to convert a mock lead event into a Bot 1 call trigger payload.

No live AWS, Exotel, ElevenLabs, GHL, or WABB changes are made.

## Input

Default input:

```text
examples/mock-lead-created.json
```

The script reads:

- `agency_id`
- `client_id`
- `lead_id`
- `lead.phone`
- `lead_received_at`

## Config Lookup

The script scans:

```text
clients/*/client-config.json
clients/*/client-config.json.example
```

It loads the first config where:

```text
config.agency_id == lead.agency_id
config.client_id == lead.client_id
```

For explicit testing, set:

```bash
CLIENT_CONFIG_PATH=clients/ranchi-digital-marketing-agency/client-config.json.example
```

## Run

From repo root:

```bash
node scripts/build-call-trigger-payload.js
```

Optional:

```bash
node scripts/build-call-trigger-payload.js examples/mock-lead-created.json examples/bot1-call-trigger-payload.json
```

## Output

Default output:

```text
examples/bot1-call-trigger-payload.json
```

The output includes:

- `lead_id`
- `agency_id`
- `client_id`
- `caller_phone`
- `client_brand_name`
- `bot_agent_id`
- `exotel_number`
- `language_preference`
- `lead_received_at`
- `call_triggered_at`
- `call_trigger_delay_seconds`
- `sla_status`

## SLA Rule

The call trigger payload must be created within `10` seconds of `lead_received_at`.

- `call_trigger_delay_seconds <= 10` -> `sla_status=within_sla`
- `call_trigger_delay_seconds > 10` -> `sla_status=breached`


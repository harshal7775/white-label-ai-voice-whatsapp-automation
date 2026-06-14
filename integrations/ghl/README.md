# GHL Live Adapter

This folder contains the GoHighLevel / LeadConnector integration for the first outbound Bot 1 client.

Current safety mode:

- Dry-run by default.
- No contacts or opportunities are created unless `--execute` is passed and `GHL_LIVE_MODE=true`.
- The API token must come from an environment variable or local file outside the repo.
- Do not commit tokens or `.env` files.

## Dry Run

```bash
npm run ghl:dry-run
```

This builds the contact upsert, opportunity upsert, and note request shapes from:

```text
examples/bot1-call-summary.json
clients/ranchi-digital-marketing-agency/ghl-live-mapping.json
```

## Live Execution

Only run after explicit approval:

```bash
GHL_LIVE_MODE=true GHL_TOKEN_FILE=/secure/local/path/ghl-token.txt GHL_NOTE_USER_ID={{ghl_user_id}} node integrations/ghl/ghl-live-adapter.js --execute
```

On Windows PowerShell:

```powershell
$env:GHL_LIVE_MODE = "true"
$env:GHL_TOKEN_FILE = "C:\Users\badgu\Downloads\ghl-token.txt.txt"
$env:GHL_NOTE_USER_ID = "{{ghl_user_id}}"
node integrations\ghl\ghl-live-adapter.js --execute
```

If `GHL_NOTE_USER_ID` or `GHL_OWNER_ID` is missing, the adapter still upserts the contact and opportunity but skips note creation and reports the skip reason. Current YLO GHL location has no users returned/available, so note creation is intentionally skipped for now.

## Webhook Endpoints

Local dry-run GHL lead webhook:

```bash
npm run start:ghl-lead-webhook
```

Endpoint:

```text
POST /webhooks/ghl/lead-created
```

This validates a GHL lead payload, builds the Bot 1 call trigger payload, preserves the 10-second lead-to-call SLA fields, and does not trigger Exotel unless a live Exotel adapter is later approved.

Local dry-run post-call sync webhook:

```bash
npm run start:ghl-post-call-sync
```

Endpoint:

```text
POST /webhooks/bot1/call-summary
```

This prepares or executes GHL contact custom field updates, opportunity stage updates, tags, and note/timeline summary creation depending on `GHL_LIVE_MODE`.

## Current Live Mapping

Live IDs are stored in the configured mapping file:

```text
clients/ranchi-digital-marketing-agency/ghl-live-mapping.json
```

Set `GHL_MAPPING_PATH` when onboarding another client. Verify every field and stage ID with a dry run before enabling `GHL_LIVE_MODE`.

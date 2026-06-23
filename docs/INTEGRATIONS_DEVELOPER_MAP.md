# Integrations Developer Map

## Exotel

**Purpose:** outbound calling and bidirectional call media.

**Code:** `bridge.py` receives Exotel WebSocket media; `integrations/exotel/
exotel-call-adapter.js` constructs/executes provider REST call requests;
`server/exotel-call-status-webhook.js` processes status callbacks.

**Configuration names:** `EXOTEL_SID`, `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`,
`EXOTEL_SUBDOMAIN`, `EXOTEL_CALLER_ID`, `EXOTEL_APP_ID_OR_FLOW_ID`,
`EXOTEL_STATUS_CALLBACK_URL`, `EXOTEL_LIVE_MODE`,
`EXOTEL_LIVE_CALL_APPROVED`.

**Flow:** lead event → normalised trigger payload → guarded Exotel request →
provider voice flow opens bridge WebSocket → status callback → retry/outcome
processing.

**Common code-level failures:** invalid phone normalisation, missing custom
parameters, unapproved live mode, WebSocket proxy issues, media sample-rate
mismatch, or status payload alias mismatch.

## ElevenLabs

**Purpose:** realtime STT for caller audio and streaming TTS for bot speech.

**Code:** `ElevenLabsRealtimeSTTClient`, `ElevenLabsClient`,
`ConversationBridge._receive_elevenlabs_messages`,
`_stream_direct_tts_sync` in `bridge.py`.

**Configuration names:** `ELEVENLABS_AGENT_ID`, `ELEVENLABS_API_KEY`,
`ELEVENLABS_REGION`, direct-voice/controller switches, and agent-derived TTS
voice settings/pronunciation dictionaries.

**Flow:** bridge sends PCM caller audio to realtime STT; committed transcript
goes to Bot 1; final plain text goes to streaming TTS; returned PCM is
resampled/frame-paced for Exotel.

**Common failures:** WebSocket connection/region mismatch, realtime keyterm
constraints, uncommitted/partial transcript handling, missing TTS voice
configuration, provider timeout, or output sample-rate mismatch.

## OpenAI

**Purpose:** optional semantic classification and short business-answer help
only for controller-approved unknown/ambiguous business questions.

**Code:** `bot1_state_controller.py` external-NLU functions; bridge
post-controller unknown-answer helpers.

**Configuration names:** `OPENAI_API_KEY`, `BOT1_EXTERNAL_NLU_ENABLED`,
`BOT1_EXTERNAL_NLU_TIMEOUT_MS`, `BOT1_EXTERNAL_NLU_MODEL`.

**Flow:** deterministic local classification → narrow eligibility gate →
strict structured response → validator → controller-owned continuation.

**Common failures:** disabled/missing environment configuration, timeout,
invalid JSON/schema, model access/rate limit, or overly broad eligibility.
All should degrade to a local response without state mutation.

## GHL / CRM

**Purpose:** lead upsert, opportunity stage/tags, notes, and post-call handoff.

**Code:** `integrations/ghl/ghl-live-adapter.js`,
`server/ghl-lead-webhook.js`, `server/ghl-post-call-sync.js`,
`scripts/run-call-summary-handoff.js`, client `ghl-live-mapping.json`.

**Configuration names:** `GHL_LIVE_MODE`, token-file/location/owner settings,
and mapping-path settings. Values remain outside the repository.

**Flow:** an approved lead may be saved to CRM before an outbound call; Bot 1
handoff after a call is normalised into contact/opportunity/note writes.

**Common failures:** authentication, incorrect mapping IDs, invalid custom
field values, contact lookup/upsert differences, or a mismatch between
controller field names and summary mapper expectations.

## WhatsApp / WABB

**Purpose:** conditional follow-up after post-call processing.

**Code:** `integrations/wabb/wabb-webhook-adapter.js`,
`server/ghl-post-call-sync.js`, `buildWabbPayload` in the summary mapper.

**Configuration names:** `WABB_LIVE_MODE` and provider endpoint/auth settings
held outside source control.

**Flow:** validated post-call summary → client config determines action → WABB
payload → one guarded webhook send.

**Common failures:** client-config lookup failure, wrong disposition/next-action
mapping, endpoint response error, or accidental live-mode enablement.

## AWS/container/domain architecture

The repository provides container and reverse-proxy architecture templates.
The bridge container runs the Python service; a reverse proxy exposes a secure
WebSocket endpoint for Exotel; separate Node services can host lead/status/
post-call endpoints. Cloud account, host, domain, TLS, credentials, and
provider values are deployment-owned runtime configuration, not source code.

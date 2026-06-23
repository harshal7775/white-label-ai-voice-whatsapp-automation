# Codebase Structure

## Top-level folders

| Path | Purpose | Modification risk |
| --- | --- | --- |
| `bridge/exotel-elevenlabs-bridge/` | Python real-time voice bridge and Bot 1 runtime. | Highest: affects live calls, media, STT/TTS, and controller state. |
| `clients/` | Per-client brains, prompts, CRM mappings, and business policy. | Tenant isolation/data-mapping risk. |
| `integrations/` | Provider adapters for Exotel, GHL, and WABB. | External side-effect risk. |
| `server/` | Node webhook services for intake, call status, and post-call sync. | Validation/deduplication/CRM workflow risk. |
| `scripts/` | Payload builders, summary mappers, scenario validators, and client lookup. | Contract risk, not real-time audio risk. |
| `configs/`, `deployment/` | Sanitised configuration contracts and runtime architecture templates. | Keep values environment-specific and secret-free. |
| `examples/`, `workflows/`, `prompts/`, `docs/` | Fixtures, product flow notes, templates, and developer documentation. | Do not let examples or prompts become a runtime source of truth. |

## Real-time bridge files

| File | Called/imported by | Calls/imports | Important responsibilities and state | Risk |
| --- | --- | --- | --- | --- |
| `bridge/exotel-elevenlabs-bridge/bridge.py` | Exotel WebSocket routes; optional ElevenLabs client-tool requests. | `bot1_state_controller`, `bot1_session_policy`, ElevenLabs APIs. | `ConversationBridge`, audio queues, call/stream IDs, latency metrics, active bridge map, direct STT/controller/TTS path. | Do not modify casually; can break stable telephony transport. |
| `bot1_state_controller.py` | `ConversationBridge._process_direct_transcript`; fallback Bot 1 HTTP tool endpoint. | Client brain JSON; optional OpenAI API; local parsing helpers. | `Bot1StateController`, `FLOW`, `QUESTIONS`, fields, history, response metadata, handoff payload. | Controls dialogue, state, field capture, and safe closeout. |
| `bot1_session_policy.py` | `bridge.py` fallback tool/session path. | Standard Python only. | Session-key precedence, generated fallback keys, TTL/reset rules. | Incorrect logic can merge callers or reset a valid conversation. |
| `analytics.py` | Offline use only. | Bridge logs. | Funnel/session parsing. | Reporting-only risk. |
| `docker-compose.yml` | Container runtime. | `.env`, bridge image. | Bridge service port and health check. | Architecture/config risk, not controller logic. |
| `.env.example` | Configuration reference. | Read manually at runtime setup. | Environment-variable names only. | Never add credentials. |
| `nginx-exotel-bridge-http.conf` | Reverse proxy architecture. | WebSocket bridge route. | Upgrade headers and HTTP/WebSocket forwarding. | Incorrect proxy settings break calls. |

## Bot 1 tests

| File | Primary coverage | Why it matters |
| --- | --- | --- |
| `tests/test_bot1_state_controller.py` | Flow, fields, language, service capture, interruptions, basic caller questions, speech cleanup, optional NLU guards. | Main executable contract for controller behaviour. |
| `tests/test_bot1_session_policy.py` | Provider-ID/session fallback precedence and reset handling. | Guards against cross-call state leakage. |
| `tests/test_bridge_lifecycle.py` | Bridge lifecycle and route/media-related behavior. | Protects the stable audio path from controller-side changes. |

## Client assets

`clients/ranchi-digital-marketing-agency/bot1_brain.json` is loaded by
`load_bot1_brain(client_id)` and provides client wording/service-answer data.
The controller applies strict defaults so client content cannot replace safety
or state-machine policy. `ghl-live-mapping.json` is consumed by the GHL adapter
and determines CRM custom-field/tag/pipeline mapping. The client state-schema
and markdown flow documents are conceptual references; the executable field
shape is `empty_fields()` and the executable flow is `FLOW`.

## Lead, call, CRM, and WhatsApp files

| File | Who calls it | What it calls | Key data | Risk |
| --- | --- | --- | --- | --- |
| `server/lead-intake.js` | GHL lead webhook, Exotel adapter. | None external. | Normalised lead, E.164 phone, dedupe key. | Duplicate/invalid outbound calls. |
| `server/ghl-lead-webhook.js` | Lead-source HTTP webhooks. | Client lookup, payload builder, Exotel adapter. | Lead event and call-trigger payload. | Can request live Exotel calls when gates are enabled. |
| `server/exotel-call-status-webhook.js` | Exotel status callback. | Mock status processor/retry policy. | Normalised status, call ID, duration, retry state. | Incorrect retry/outcome tracking. |
| `server/ghl-post-call-sync.js` | Post-call summary HTTP endpoint. | GHL adapter, WABB adapter, summary mapper. | Bot 1 handoff/summary, disposition, next action. | CRM and messaging side effects. |
| `integrations/exotel/exotel-call-adapter.js` | Lead webhook and E2E orchestrator. | Exotel REST API. | Sanitised request builder, call ID/status. | Direct calling boundary; preserve gates and phone validation. |
| `integrations/ghl/ghl-live-adapter.js` | Post-call sync and E2E orchestration. | GHL REST API. | Contact/opportunity/note body builders. | CRM data integrity. |
| `integrations/wabb/wabb-webhook-adapter.js` | Post-call sync. | WABB webhook. | Notification payload/delivery result. | External message delivery. |
| `scripts/run-call-summary-handoff.js` | GHL post-call sync/tests. | Client lookup/config. | Normalises controller handoff to external summary contract. | Can lose/mis-map qualification data. |
| `scripts/load-client-config.js` | Node services/scripts. | `clients/*` config JSON. | Agency/client config selection. | Cross-tenant configuration risk. |

## Configuration and deployment architecture

`deployment/env.example`, `configs/*.example.json`, and root/bridge READMEs
describe variable names and provider contracts. They must remain placeholders.
The bridge reads its runtime configuration from environment variables; the
Node adapters use provider-specific runtime configuration. Do not commit real
environment files, private logs, generated correlation records, or credentials.

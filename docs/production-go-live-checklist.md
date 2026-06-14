# Bot 1 Production Go-Live Checklist

## Ready in Code

- [x] Exotel call trigger supports dry-run and explicit live approval gates.
- [x] Bridge health, direct STT/controller/TTS path, session continuity, and no-`call_id` fallback are covered by tests.
- [x] Lead endpoints accept GHL, website, and Meta-compatible payloads.
- [x] Lead input accepts `name`, `phone`, `city`, `source`, `service_interest`, and `client_id`.
- [x] Invalid/missing phone numbers return `422` and never call Exotel.
- [x] Duplicate leads return `409`.
- [x] Call-status, retry, DNC, hot-lead, demo, summary, GHL, and WABB payload paths are implemented.
- [x] Secrets remain environment-only and provider errors avoid response-body logging.

## Required Environment Variables

Use `deployment/env.example` as the source of variable names. At minimum:

- Core: `AGENCY_ID`, `CLIENT_ID`, `CLIENT_CONFIG_PATH`, `DEFAULT_PHONE_COUNTRY_CODE`.
- Voice: `ELEVENLABS_AGENT_ID`, `ELEVENLABS_API_KEY`, bridge and Bot 1 direct voice variables.
- Exotel live: `EXOTEL_LIVE_MODE`, `EXOTEL_LIVE_CALL_APPROVED`, `EXOTEL_SID`, `EXOTEL_API_KEY`, `EXOTEL_API_TOKEN`, `EXOTEL_CALLER_ID`, `EXOTEL_APP_ID_OR_FLOW_ID`, `EXOTEL_STATUS_CALLBACK_URL`.
- GHL live: `GHL_LIVE_MODE`, `GHL_PRIVATE_INTEGRATION_TOKEN` or `GHL_TOKEN_FILE`, `GHL_MAPPING_PATH`.
- WABB live: `WABB_LIVE_MODE`, `WABB_WEBHOOK_URL`, `WABB_AUTH_TOKEN`, `WABB_SENDER`.

Run `npm run validate:production-env` before starting live mode.

## Client Inputs Still Required

- [ ] Approved Exotel number/flow and callback URL.
- [ ] Approved ElevenLabs agent/voice and API access.
- [ ] GHL location, pipeline, stages, fields, owner, and token.
- [ ] WABB sender, webhook/auth details, approved template IDs, and opt-in/DNC policy.
- [ ] Client escalation contacts and team alert destination.

## GHL Connection

1. Populate a private client config from `client-config.json.example`.
2. Populate `ghl-live-mapping.json` with verified GHL IDs.
3. Run `npm run ghl:dry-run`.
4. Start the lead and post-call webhooks in dry-run mode.
5. Send one QA lead and verify contact/opportunity payloads.
6. Set `GHL_LIVE_MODE=true` only after written approval.

## WABB Connection

1. Copy approved template IDs into the private client config.
2. Keep DNC/not-interested messaging disabled unless compliance approves it.
3. Configure `WABB_WEBHOOK_URL`, auth header/scheme, token, and sender in the runtime secret store.
4. Post sample completed, no-answer, demo, hot, and retry payloads in dry-run.
5. Set `WABB_LIVE_MODE=true` and send one opted-in QA message.
6. Verify WABB delivery and incoming-reply webhooks outside this service.

## Live Test

1. Confirm all health endpoints return `200`.
2. Submit one unique QA lead with a valid phone.
3. Confirm the lead is accepted once and duplicate submission returns `409`.
4. Confirm Exotel starts within the SLA and the same session key survives all turns.
5. Complete the Bot 1 flow and verify GHL/WABB payloads, callback time, and call summary.
6. Test no-answer and DNC without contacting a real client lead.

## Rollback and Safe Fallback

- Keep `EXOTEL_LIVE_MODE=false`, `GHL_LIVE_MODE=false`, and `WABB_LIVE_MODE=false` as the default fallback.
- Restore the previous bridge/controller files from the timestamped production backup and recreate only `exotel-bridge`.
- If an integration fails, preserve the call summary, log the integration status, and retry through the approved operations workflow.
- Never roll back `.env` by copying from source control; restore runtime secrets from the secret owner.

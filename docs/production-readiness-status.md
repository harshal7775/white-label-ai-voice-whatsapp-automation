# Production Readiness Status

## Ready

- Exotel-to-ElevenLabs bridge health, direct voice path, safe audio pacing, and Bot 1 controller integration.
- Stable call/session identity, including blank `call_id` continuity and completed-session protection.
- Generic lead intake for GHL, website, and Meta-through-GHL/Zapier/Make payloads.
- Phone validation, duplicate lead protection, and 10-second lead-to-call SLA timestamps.
- Dry-run-by-default Exotel, GHL, and WABB adapters.
- Exotel call-status normalization and retry decisions for no-answer, busy, failed, and disconnected calls.
- GHL contact, opportunity, tags, call summary, next action, callback, and Bot 2 handoff payloads.
- WABB payloads for completed calls, no-answer, demo booked, hot leads, retry follow-up, and optional compliance-approved closeout messages.
- Health endpoints and production environment validation.

## Pending Client Inputs

- Final client name, business rules, owner/team assignment, and escalation contacts.
- Exotel number, app/flow ID, status callback URL, and live credentials.
- ElevenLabs agent/voice IDs and API key.
- GHL location, pipeline/stage/custom-field IDs, owner ID, and private integration token.
- WABB sender, live webhook URL, authentication method, approved template IDs, and opt-in policy.
- One controlled end-to-end QA lead and rollback owner.

## Known Constraints

- Duplicate protection is process-local. Use Redis or another shared store before horizontally scaling the lead webhook.
- DNC and not-interested WhatsApp messages are disabled by default. Enable only after compliance approval.
- Protect the public Exotel status webhook at the ingress layer or add provider request verification before accepting live callbacks.
- WABB inbound messages and delivery receipts remain a client-specific connection step; outbound payload generation and delivery retries are ready.
- Live integrations remain gated by explicit `*_LIVE_MODE` variables and must be tested with a non-client QA lead first.
- Experimental OpenAI-brain files and deployment scratch artifacts are not part of the production runtime.

## Verification

Run:

```bash
npm run test:mock-all
npm run test:production-readiness
npm run validate:production-env
python -m unittest discover -s bridge/exotel-elevenlabs-bridge/tests -p "test_*.py"
```

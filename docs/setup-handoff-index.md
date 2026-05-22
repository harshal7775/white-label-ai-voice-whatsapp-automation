# Setup Handoff Index

Use this as the starting point for any developer or Codex session. It summarizes the repo without needing chat history.

## 1. Project Overview

White-label AI voice + WhatsApp + GHL automation foundation for agencies. Flow: ads lead -> Bot 1 SDR call -> qualification -> WABB WhatsApp follow-up -> GHL pipeline -> human callback/demo booking.

Main overview docs:

- `README.md`
- `docs/white-label-architecture.md`
- `docs/project-control-center.md`

## 2. Current Status

- Exotel + ElevenLabs bridge worked in testing.
- Live call debugging is paused.
- Exotel KYC is pending and credits are `0`.
- GHL subscription/access is pending.
- WABB access/templates are pending.
- Final AWS account/domain/SSL are pending.

See: `docs/production-readiness-status.md`

## 3. Repo Structure

- `bridge/exotel-elevenlabs-bridge/`: sanitized bridge source.
- `clients/ranchi-digital-marketing-agency/`: client-specific Bot 1 setup.
- `configs/`: white-label config examples.
- `deployment/`: portable deployment notes and env example.
- `docs/`: handover, architecture, integration, and readiness docs.
- `examples/`: stable mock payloads and scenario fixtures.
- `prompts/`: Bot 1 prompt templates and language behavior.
- `scripts/`: local mock runners and validators.
- `server/`: local mock webhook receivers.
- `workflows/`: workflow plans.

## 4. Local Mock Test Commands

- `npm run validate:mock`: validates stable mock payload examples.
- `npm run test:lead-to-call`: tests the 10-second mock lead-to-call SLA.
- `npm run start:mock-webhook`: starts the local lead-created webhook receiver.
- `npm run mock:exotel-call`: runs the mock Exotel call-trigger adapter.
- `npm run start:mock-call-status`: starts the mock Exotel call-status webhook.
- `npm run run:summary-handoff`: generates GHL/WABB-ready handoff payloads.
- `npm run test:e2e-mock`: runs the full local mock workflow.
- `npm run test:scenarios`: tests DNC and hot-lead scenarios.
- `npm run test:retry`: tests no-answer, busy, failed, and disconnected retry handling.
- `npm run test:mock-all`: runs all local mock validation and test flows.

Windows fallback: use `npm.cmd`, for example `npm.cmd run test:mock-all`.

## 5. Bot 1 Prompt / Config Location

- General prompt templates: `prompts/`
- Ranchi client prompt: `clients/ranchi-digital-marketing-agency/bot1-system-prompt.md`
- Question flow: `clients/ranchi-digital-marketing-agency/bot1-question-flow.md`
- Client config example: `clients/ranchi-digital-marketing-agency/client-config.json.example`

## 6. Client-Specific Ranchi Agency Folder

Main path:

```text
clients/ranchi-digital-marketing-agency/
```

Contains client brief, Bot 1 prompt, question flow, lead fields, GHL plan, WABB flow, test checklist, and go-live readiness.

## 7. Exotel Bridge Location

```text
bridge/exotel-elevenlabs-bridge/
```

Includes sanitized bridge source, Docker Compose example, env example, Nginx HTTP config, and smoke test script.

## 8. Exotel KYC / Credits Blocker

Live phone testing and production calling are blocked until:

- Exotel KYC is approved.
- Exotel credits/top-up are active.
- Number and Voicebot flow mapping are confirmed.

## 9. GHL Integration Plan Location

- `docs/ghl-integration-plan.md`
- `configs/ghl.example.json`
- `examples/ghl-contact-update-payload.json`

GHL is final CRM. Current mode is mock/local only.

## 10. WABB WhatsApp Automation Plan Location

- `docs/wabb-whatsapp-automation-plan.md`
- `configs/wabb.example.json`
- `configs/wabb-templates.example.json`
- `examples/wabb-whatsapp-trigger-payload.json`

WABB/Meta sender and templates are pending.

## 11. AWS Migration Notes

- `docs/aws-migration-checklist.md`
- `deployment/aws-ec2-setup-notes.md`
- `deployment/env.example`

Keep deployment portable because AWS account may change later.

## 12. Production Readiness Summary

See:

```text
docs/production-readiness-status.md
```

## 13. 10-Second Lead-To-Call SLA

Requirement: trigger outbound call within 10 seconds of lead receipt.

Docs/tests:

- `workflows/mock-lead-to-call-flow.md`
- `docs/lead-to-call-sla-test.md`
- `npm run test:lead-to-call`
- `npm run test:e2e-mock`

## 14. Next 5 Actions

1. Wait for Exotel KYC approval and add call credits.
2. Finalize real client config using placeholders.
3. Prepare WABB sender and WhatsApp templates for approval.
4. Purchase/configure GHL, then create fields, pipeline, calendar, and owner rules.
5. Confirm final AWS account/domain/SSL plan before production cutover.

## 15. Strict Rules

- No secrets in repo.
- No live AWS, Exotel, ElevenLabs, GHL, or WABB changes without approval.
- Do not change bot prompts/questions unless approved.
- Keep everything portable because AWS account may change later.
- Do not hardcode AWS, Exotel, ElevenLabs, GHL, WABB, IPs, API keys, PEM files, passwords, or credentials.

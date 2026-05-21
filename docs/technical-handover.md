# Technical Handover

## Current AWS EC2 Setup Summary

- Region: `ap-south-1`
- Runtime pattern: Docker container behind Nginx
- Bridge purpose: receive Exotel WebSocket audio and connect to ElevenLabs Conversational AI
- Health route: `/health`
- WebSocket routes:
  - `/v1/convai/conversation/exotel`
  - `/media`

## Current Bridge URL

Testing HTTP/WebSocket endpoint:

```text
ws://13.201.187.212/v1/convai/conversation/exotel
```

Production should later move to a domain-backed TLS endpoint:

```text
wss://{{voice_domain}}/v1/convai/conversation/exotel
```

## Current Exotel Number / Flow Status

- Trial number: `{{exotel_number}}`
- Current testing number used earlier: `09513886363`
- Flow: `yourlocalonline2 Landing Flow`
- Voicebot applet is first in flow.
- Live testing paused because credits are `0` and KYC is pending.

## Current ElevenLabs Agent Status

- Live agent exists.
- Duplicate test agent can be used for latency experiments.
- Keep `{{elevenlabs_agent_id}}` configurable per client.

## What Is Working

- Bridge deployment pattern is validated.
- Exotel flow can be configured to Voicebot applet.
- ElevenLabs connection can be validated through the bridge.
- Background sound is disabled.
- Agent ID can be routed through configuration.

## Blocked

- Exotel credits are `0`.
- Exotel KYC is pending.
- GHL is not purchased.
- WABB/Meta access is not configured.

## What Not To Touch

- Do not overwrite live ElevenLabs agent without approval.
- Do not change bot questions or call flow without approval.
- Do not restart production bridge during live calling windows.
- Do not commit secrets.

## Migration Notes

When moving to the official AWS account:

1. Provision EC2 in target region.
2. Install Docker, Docker Compose, Nginx, Certbot.
3. Deploy the same repo and `.env` values securely.
4. Point DNS to the new EC2 IP.
5. Configure TLS.
6. Update Exotel Voicebot URL to the new `wss://` URL.
7. Validate `/health`.
8. Run controlled test calls.

## Environment Variables

See [deployment/env.example](../deployment/env.example). Never store real secrets in git.


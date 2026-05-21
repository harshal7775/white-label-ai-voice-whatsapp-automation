# AWS Migration Checklist

Use this when moving from test AWS to official/company AWS.

## Before Migration

- Export current non-secret config.
- Confirm no secrets are committed.
- Confirm Exotel KYC and credits.
- Confirm production domain.

## New AWS Account Setup

- Create EC2 in target region.
- Attach Elastic IP if needed.
- Security group:
  - SSH 22: admin IP only
  - HTTP 80: public
  - HTTPS 443: public
- Install Docker and Docker Compose plugin.
- Install Nginx and Certbot.
- Deploy bridge repo.
- Create secure `.env`.

## DNS And TLS

- A record: `{{voice_domain}} -> EC2 public IP`
- Certbot TLS certificate
- Nginx reverse proxy for WebSocket upgrade

## Cutover

- Validate `/health`.
- Validate WebSocket route.
- Update Exotel Voicebot URL.
- Run 3-5 controlled calls.
- Monitor logs.


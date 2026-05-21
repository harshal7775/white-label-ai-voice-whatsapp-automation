# AWS EC2 Setup Notes

## Base Setup

- Ubuntu 24.04 LTS
- Docker
- Docker Compose plugin
- Nginx
- Certbot

## Security Group

- SSH 22: admin IP only
- HTTP 80: public
- HTTPS 443: public

## Runtime

- Run bridge container on localhost port `10002`.
- Nginx proxies public traffic to container.
- Use TLS before production.

## Do Not Hardcode

- AWS account ID
- EC2 IP
- Exotel number
- ElevenLabs agent ID
- GHL location ID
- WABB sender
- API keys


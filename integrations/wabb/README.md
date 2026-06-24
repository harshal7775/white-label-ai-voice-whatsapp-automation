# WABB Integration

`wabb-webhook-adapter.js` sends the normalized WhatsApp handoff payload to a configurable HTTPS webhook.

It is dry-run by default. Live delivery requires:

```env
WABB_LIVE_MODE=true
WABB_WEBHOOK_URL=https://example.com/approved-wabb-webhook
WABB_AUTH_TOKEN=
WABB_AUTH_HEADER=authorization
WABB_AUTH_SCHEME=Bearer
WABB_TIMEOUT_MS=5000
WABB_MAX_ATTEMPTS=2
```

Templates and event text belong in client/config files, not application code. Supported events include completed call, missed/no-answer, demo booked, hot lead, and retry follow-up.

DNC and not-interested messaging is disabled by default. It can only be enabled in the private client config with `send_dnc_acknowledgement` or `send_not_interested_message` after compliance approval.

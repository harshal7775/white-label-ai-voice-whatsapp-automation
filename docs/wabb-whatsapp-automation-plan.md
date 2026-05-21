# WABB WhatsApp Automation Plan

## Access Needed

- WABB API key or token
- Sender ID / sender number: `{{wabb_sender}}`
- Webhook documentation
- Message template approval status
- Delivery/read event webhook support
- Meta verification status

## Required Webhooks

- Send template message
- Send free-form session message where allowed
- Receive replies
- Delivery status
- Read status
- Failed message status

## Automations

### No Answer

Send a short follow-up:

```text
Hi {{name}}, this is {{agency_name}} regarding your {{service_name}} enquiry for {{client_name}}. We tried calling you. Please reply here or call {{phone}} when convenient.
```

### Qualified Lead

```text
Hi {{name}}, thanks for speaking with us. Based on your requirement for {{service_name}} in {{city}}, our team will connect with you shortly.
```

### Callback Booking

```text
Hi {{name}}, your callback/demo is noted for {{callback_datetime}}. Team {{agency_name}} will contact you on time.
```

### DNC

If user asks not to contact:

- Stop WhatsApp follow-up.
- Mark `do_not_contact=true`.
- Set `next_action=mark_dnc`.


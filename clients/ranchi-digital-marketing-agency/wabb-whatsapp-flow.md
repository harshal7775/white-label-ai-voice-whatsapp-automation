# WABB WhatsApp Flow

WABB will handle WhatsApp automation and Meta/WhatsApp verification.

## Access Needed

- WABB account access
- Sender number: `{{wabb_sender}}`
- Approved templates
- API/webhook documentation
- Incoming reply webhook
- Delivery/read status webhook

## No Answer Follow-Up

```text
Hi {{name}}, this is {{agency_name}} regarding your {{service_name}} enquiry for {{client_name}}. We tried calling you. Reply here or call {{phone}} when convenient.
```

## Qualified Lead Follow-Up

```text
Hi {{name}}, thanks for speaking with us. Based on your requirement for {{service_name}}, our team will connect with you shortly.
```

## Callback Confirmation

```text
Hi {{name}}, your callback/demo is noted for {{callback_datetime}}. Team {{agency_name}} will contact you on time.
```

## DNC

If lead asks not to contact:

- Stop WhatsApp messages.
- Set `do_not_contact=true`.
- Set `disposition=do_not_contact`.
- Set `next_action=mark_dnc`.


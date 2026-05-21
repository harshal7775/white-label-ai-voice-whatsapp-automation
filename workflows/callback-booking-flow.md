# Callback Booking Flow

## Exact Time

If exact date/time is available:

- Set `disposition=demo_booked`
- Set `booked_meeting_datetime`
- Create GHL calendar event later when GHL is active.

## Vague Time

If user says "tomorrow evening" or similar:

- Store raw text.
- Set `next_action=human_confirm_time`.
- Do not mark as booked until confirmed.


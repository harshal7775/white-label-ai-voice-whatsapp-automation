# Bot 1 Controller Brain

## State machine

`bot1_state_controller.py` is a deterministic qualification controller. Its
executable flow is:

`opening_permission -> business_understanding -> need_discovery -> current_process -> pain_points -> volume_urgency -> decision_readiness -> scheduling -> completed`

The seven qualification states and preset questions are intentionally stable:

| State | Captured data | Question purpose |
| --- | --- | --- |
| `business_understanding` | `business_category`, `city_or_area` | Identify the business and target market. |
| `need_discovery` | `service_interest` | Identify desired marketing service/outcome. |
| `current_process` | process, ad, sales-team fields | Understand current lead/follow-up handling. |
| `pain_points` | `pain_points` | Identify conversion, follow-up, or lead-quality problem. |
| `volume_urgency` | volume and timing | Establish monthly lead scale and start timeline. |
| `decision_readiness` | decision-maker/other participant | Determine decision path. |
| `scheduling` | demo/callback and time | Capture the next human conversation time. |

`opening_permission` and `completed` are controller messages around the seven
questions. `question_for` selects the appropriate language/template; the
question bank itself should not be changed merely to repair an intent bug.

## Controller state

`empty_fields()` defines the state data contract. Important groups are:

* business context: `enquiry_confirmed`, `business_category`, `business`,
  `city_or_area`, `lead_language`;
* qualification: `service_interest`, `current_lead_process`,
  `already_running_ads`, `salesperson_present`, `pain_points`,
  `monthly_lead_volume`, `urgency_timeline`, `decision_maker_status`,
  `include_other_person`;
* scheduling/outcome: `demo_consultation_interest`, `callback_time`,
  `early_callback_time`, `disposition`, `do_not_contact`,
  `conversation_completed`;
* turn control: partial-input flags, clarification attempts, pending/resume
  state, and interruption markers.

`merge_fields`, `scrub_fragment_fields`, and the `clean_*` helpers ensure a
partial/noisy transcript cannot overwrite a clean qualification value.
`earliest_missing_state` and `next_logical_state_after_capture` choose the
next state. The LLM is not allowed to do either job.

## Routing and field capture

`Bot1StateController._advance_with_nlu` is the primary dispatcher. It handles
opening permission, language requests, low-signal/partial speech, repeats,
safety controls, deterministic service selection, decision/scheduling logic,
then bounded NLU classification. `extract_fields` delegates to narrow
detectors for city, business category, service, process, pain, volume,
urgency, decision maker, and callback time. `_local_nlu_fields` and
`sanitize_nlu_fields` remove accidental fields from pure questions while
preserving legitimate mixed answer-plus-question capture.

The final reply always flows through `_record_and_return` and
`build_natural_response`. That is the controller's final text boundary.

## Interruptions and caller questions

Hard controls such as DNC, wrong number, busy, hold, not interested, and
decision-not-ready take precedence over ordinary state capture.

`BASIC_CALLER_INTENTS` covers questions such as who is calling, where the call
is from, why it was made, and how the number was obtained. They are global,
local deterministic interrupts. The controller answers locally, does not call
OpenAI, clears resume-after-brain flags, and speaks the current pending preset
question in the same turn. In the opening state it continues to the business
question.

Known FAQ/service interruptions use fixed or client-brain wording and preserve
the qualification flow. Unknown business questions may be eligible for the
bounded external NLU route; unrelated questions remain local redirection.

## Service answer versus service question

In `need_discovery`, a simple selection is a field answer:

* “ads chahiye” captures `['ads']` and proceeds to `current_process`.
* “full marketing management chahiye” captures the service and proceeds.

`is_explicit_service_explanation_request` distinguishes a selection from a
real service question. If the caller adds “isme kya milega”, “kya provide karte
ho”, or “kaise kaam karega”, the controller captures the selected service,
speaks one short safe explanation, then asks the next preset question. This is
deterministic and does not need OpenAI.

## Language and tone

`response_language`, `detect_language`, and `requested_language` preserve
Hinglish by default and switch to English for clear English turns or explicit
preference. `QUESTIONS`, `ENGLISH_QUESTIONS`, continuation questions, and fixed
answer banks are the template stores. `load_bot1_brain(client_id)` loads
client-specific wording but strict defaults protect controller policy.

`render_bot1_speech_text` is a plain-text SSML-like presentation layer. It
removes markup/excited phrasing, normalises pronunciation-sensitive terms, uses
punctuation/short chunks, and keeps the final output suitable for telephony
TTS. It does not emit XML tags.

## Handoff and scheduling

`qualification_gate_complete` prevents a scheduling transition before required
qualification data is available. `closeout_gate_complete` applies stricter
requirements for final completion. `build_bot1_handoff` serialises the
controller's fields into lead profile, qualification outcome, and next-action
data for CRM/post-call processing.

# Current Brain Limitations

## Controlled flow by design

Bot 1 is a qualification controller with a fixed state order. This makes
handoff data predictable and keeps external LLM behavior bounded, but it means
the bot is not yet a fully natural free-form conversational agent. A senior
developer should preserve this safety property while improving turn handling.

## Current conversational limitations

| Limitation | Why it happens | Improvement direction |
| --- | --- | --- |
| Mixed answer + question turns are difficult. | A caller can capture a field and ask for an answer in one utterance. | Maintain independent local capture, detect explicit question priority, answer briefly, then ask the correct next state. |
| Some explicit questions can be answered after state advancement. | Rule ordering has to reconcile capture, interruption, and next-question logic. | Add scenario tests for every answer-plus-question combination before changing route order. |
| Repeated acknowledgements can sound robotic. | Question templates, bridge prefixes, and answer templates can each add acknowledgement text. | Treat acknowledgement as a deliberate response component; deduplicate before the final speech renderer. |
| Hindi/Hinglish STT varies widely. | Roman Hindi, Devanagari, English terms, partial audio, and phonetic spelling reach the same parser. | Expand conservative normalisation and synonym tests; do not loosen field validation blindly. |
| Filler/short replies are ambiguous. | “haan”, “boliye”, silence fragments, and interruption audio may be either continuation or a new turn. | Keep low-signal and partial-turn guards before NLU, and use state-specific follow-up prompts. |
| Pricing/service questions are broad. | The same terms can be a simple field selection or request for explanation. | Preserve the service-answer vs explicit-service-question distinction and keep explanations short. |
| OpenAI cannot solve flow defects. | It intentionally cannot write fields or choose questions. | Fix deterministic routing first; use the LLM only for eligible semantic gaps. |

## Recommended next focus areas

1. Build a scenario matrix for each state: plain answer, explicit question,
   answer-plus-question, correction, filler, DNC, and language switch.
2. Improve question-first routing for mixed turns without allowing an LLM to
   mutate state.
3. Add response-composition tests that assert one concise answer followed by
   one question, with no duplicate acknowledgement.
4. Create a replayable, secret-free transcript corpus from anonymised call
   patterns to measure classification/capture changes.
5. Decide whether persistent session storage is needed for failover/restart;
   current controller state is in process memory.

## Non-negotiable constraints

* retain the seven preset qualification questions and explicit state order
  unless product policy changes deliberately;
* keep basic caller questions local and immediate;
* keep safety/DNC/busy/wrong-number routing deterministic;
* retain the OpenAI 800 ms ceiling and local fallback;
* keep every final `spoken_reply` through the TTS-safe rendering layer; and
* do not alter stable `bridge.py` for controller-only conversation fixes.

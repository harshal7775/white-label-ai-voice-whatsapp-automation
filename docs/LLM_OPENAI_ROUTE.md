# LLM and OpenAI Route

## Design intent

OpenAI is a bounded semantic helper, not the Bot 1 brain. The deterministic
controller owns field writes, state transitions, question selection,
qualification gates, dispositions, and closeout. An external response may
help classify an unresolved business question or supply a short natural answer,
but it is not permitted to replace the flow.

## Enablement and timeout

The controller enables its OpenAI external-NLU route only when both of these
runtime conditions are true:

* `OPENAI_API_KEY` is present in the environment; and
* `BOT1_EXTERNAL_NLU_ENABLED=true`.

`BOT1_EXTERNAL_NLU_MODEL` selects the model. `nlu_timeout_ms()` reads
`BOT1_EXTERNAL_NLU_TIMEOUT_MS` and hard-caps it at **800 ms**. Missing config,
invalid output, provider error, or timeout produces a deterministic local
fallback rather than blocking a caller turn.

## Eligibility

`external_nlu_candidate_decision` decides whether a turn may call OpenAI.
Eligible cases are unresolved, business-related questions such as an unknown
service/package/pricing question or ambiguous business intent that local rules
cannot safely classify.

OpenAI must not run for:

* normal preset answers and clear field capture;
* simple service choices, volume, timing, or decision-maker answers;
* opening, greeting, repeat, filler, low-signal, and partial turns;
* basic caller identity/source/purpose questions;
* DNC, busy, hold, wrong number, not interested, or decision-not-ready;
* known deterministic FAQs and service explanations; or
* unrelated/non-business questions.

## Request and validation path

1. `classify_with_nlu` obtains local intent and independently extracted local
   fields.
2. It calls `external_nlu_candidate_decision`.
3. For an eligible turn, `classify_with_external_nlu` calls
   `classify_with_openai_nlu`.
4. `nlu_request_context` prepares bounded context: normalised caller text,
   current state, pending priority, and safe captured context.
5. `openai_nlu_response_schema` and `nlu_schema_instruction` require strict
   structured JSON.
6. `validate_external_nlu_result` accepts only allowed intents and a valid
   schema.
7. `classify_with_nlu` clears external field data and external advancement
   flags. It retains only independently detected local capture fields for a
   legitimate mixed turn.
8. `Bot1StateController` decides the actual field merge, state, question, and
   spoken result.

## Fallback behaviour

Timeout/error information is kept as safe telemetry (`used_openai_api`,
provider, latency, timeout, answer source) without credentials. The caller
receives deterministic known-answer or safe-fallback text. The state remains
under controller control, so an unavailable model cannot corrupt the flow.

## Bridge-level unknown-answer layer

`bridge.py` also contains `bot1_unknown_llm_*` helpers. They run after the
controller has produced a base reply and are separately guarded. The bridge
validates a short answer and applies a local fallback. Its result is merged
with the controller response without allowing any LLM to write captured fields
or select a next question.

## Safe improvement rules

* Add deterministic patterns before broadening model eligibility.
* Change prompt/schema and validator together.
* Preserve the 800 ms cap and safe fallback.
* Keep only minimal, relevant state in request context.
* Never accept model-proposed field updates, state names, actions, or raw TTS
  markup.
* Add mocked tests for each new eligibility and failure path.

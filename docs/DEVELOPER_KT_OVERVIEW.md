# Developer KT Overview

## Product

This repository is a white-label automation foundation for marketing and
service businesses. The current production-oriented use case is **Bot 1**: an
outbound qualification voice bot that receives an Exotel call stream, turns
caller speech into text through ElevenLabs, gathers a fixed set of lead
qualification fields, speaks the next safe reply, and produces a structured
handoff for CRM and follow-up systems.

The architecture intentionally separates real-time media handling from the
lead/CRM workflow. `bridge.py` is the live media boundary; the Bot 1 controller
is the deterministic conversation boundary; Node services/adapters own lead
intake, provider calls, CRM updates, and WhatsApp actions.

## Current Bot 1 snapshot

The controller is a deterministic state machine. Its seven qualification
questions remain fixed in order. It owns captured fields, state transitions,
closeout, and the exact next spoken question. An optional OpenAI route is only
an advisory classifier/short-answer aid for eligible unresolved business
questions; it never writes fields or advances state.

The current validated controller behaviour includes:

* basic caller identity/source/purpose questions answered locally, followed by
  the pending preset question in the same turn;
* simple service choices captured as `service_interest` without an unnecessary
  explanation;
* service choice plus an explicit question answered briefly before the flow
  continues;
* no OpenAI call for simple field answers, safety controls, or preset flow;
* final text cleaned for calm phone-call delivery before direct TTS.

## What is working

* Exotel WebSocket event handling, PCM buffering/framing, resampling, and
  direct caller-audio/agent-audio paths live in the bridge.
* ElevenLabs realtime STT produces committed transcripts for the controller;
  ElevenLabs HTTP TTS returns streamed PCM for Exotel playback.
* Bot 1 provides deterministic qualification, language routing, interruption
  handling, field capture, and structured CRM handoff data.
* GHL, Exotel, and WABB integrations have separate adapter boundaries and
  explicit live-mode gates.
* Tests cover the controller, session identity policy, and bridge lifecycle.

## Where senior-developer attention is still useful

Bot 1 is intentionally a controlled question flow, not a general-purpose
conversational agent. Its main improvement areas are:

1. **Question-first mixed turns.** A caller may provide one field and ask an
   unrelated explicit question. The controller should preserve the field while
   choosing the correct answer-before-next-question ordering.
2. **Tone and acknowledgement discipline.** Keep short phone-style answers;
   avoid stacking acknowledgements from templates, transition prefixes, and
   FAQ answers.
3. **STT robustness.** Hindi/Hinglish transcription variation, partial turns,
   and code-switching require conservative normalisation and validation.
4. **Bounded semantic coverage.** Expand deterministic intent patterns before
   expanding LLM scope. The optional OpenAI route should remain narrow,
   structured, time-bounded, and unable to mutate state.
5. **Session persistence.** Current in-call state is in memory. If resilience
   across process restarts becomes a product requirement, add a deliberate
   persistence design rather than serialising controller objects ad hoc.

## Reading order for a new developer

1. [Codebase structure](CODEBASE_STRUCTURE.md)
2. [Voice-call architecture](VOICE_CALL_ARCHITECTURE.md)
3. [Bot 1 controller brain](BOT1_CONTROLLER_BRAIN.md)
4. [LLM/OpenAI route](LLM_OPENAI_ROUTE.md)
5. [Integration map](INTEGRATIONS_DEVELOPER_MAP.md)
6. [Current brain limitations](CURRENT_BRAIN_LIMITATIONS.md)

The current production bridge baseline must be verified from the running
production container or an independently verified snapshot before changing or
committing a local `bridge.py` copy.

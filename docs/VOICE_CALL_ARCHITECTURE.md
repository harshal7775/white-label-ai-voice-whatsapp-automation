# Voice Call Architecture

## Direct Bot 1 media path

```mermaid
sequenceDiagram
  participant Exotel
  participant Bridge as bridge.py
  participant STT as ElevenLabs Realtime STT
  participant Bot1 as Bot1StateController
  participant TTS as ElevenLabs TTS

  Exotel->>Bridge: WebSocket start + media frames
  Bridge->>Bridge: Create ConversationBridge and call metadata
  Bridge->>STT: PCM caller audio
  STT-->>Bridge: committed transcript
  Bridge->>Bot1: advance(transcript)
  Bot1-->>Bridge: spoken reply + state + fields
  Bridge->>TTS: plain cleaned response text
  TTS-->>Bridge: streamed PCM
  Bridge-->>Exotel: framed/resampled media
```

## Where each stage lives

| Stage | File/function | Notes |
| --- | --- | --- |
| Exotel ingress | `bridge.py`, routes `/v1/convai/conversation/exotel` and `/media`, `_handle_exotel_stream` | Parses `connected`, `start`, `media`, `dtmf`, `mark`, `clear`, and `stop` events. |
| Session creation | `ConversationBridge.start` | Stores call/stream metadata, creates buffers/logging, creates Bot 1 when enabled, starts STT and playback workers. |
| Caller audio | `ConversationBridge.process_exotel_audio` and `_send_audio_to_elevenlabs` | Decodes base64 media and forwards PCM to realtime STT. |
| Transcript handling | `_receive_elevenlabs_messages` and `_process_direct_transcript` | Ignores partial text for controller advancement; sends committed transcripts to Bot 1. |
| Bot response | `bot1_controller.advance(transcript)` | Controller returns current state, captured fields, exact spoken reply, safety metadata, and handoff. |
| TTS | `_speak_direct_text`, `_stream_direct_tts_sync` | Fetches/caches agent TTS config, sends plain text to ElevenLabs streaming TTS, receives PCM. |
| Audio return | `_playback_agent_audio`, `_send_media_to_exotel` | Resamples/frame-paces PCM and emits Exotel media events. |

## Session/state model

`ConversationBridge` owns resources for one active Exotel stream: WebSocket,
audio buffers, agent connection, playback generation, active flag, call/stream
IDs, latency timing, and direct reply lock. `Bot1StateController` owns the
conversation state: current qualification state, captured fields, history,
pending interruption data, and final reply metadata.

`bridge.py` also keeps a separate in-memory controller session map for the
fallback `/bot1/openai-brain/next` endpoint. `bot1_session_policy.py` resolves
the session key using an explicit call ID first, then provider metadata/header
IDs, then unambiguous active/recent Exotel state, and only finally a short-TTL
generated fallback. The direct media path does not depend on that fallback map.

## Latency controls

* realtime STT uses audio buffering and committed transcripts rather than
  waiting for a provider-agent response;
* direct Bot 1 avoids an ElevenLabs conversational LLM/tool round trip;
* `direct_reply_lock` serialises state changes so overlapping transcripts do
  not race;
* direct TTS uses streamed PCM with `optimize_streaming_latency` and begins
  playback on early chunks;
* audio is resampled to the Exotel format and paced in telephony-size frames;
* optional external NLU has a hard controller-side 800 ms cap and deterministic
  fallback;
* `clear` and TTS generation counters stop stale audio during interruption.

## Architecture boundaries

The bridge is transport infrastructure. `bridge.py` should not contain
qualification policy. Conversation policy belongs in
`bot1_state_controller.py`; provider lead/CRM/WhatsApp work belongs in the
Node services and adapters. This boundary is intentional and should be kept.

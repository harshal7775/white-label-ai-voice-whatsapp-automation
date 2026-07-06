import os
import sys
import json
import wave
import array
import base64
import audioop
import re
import signal
import logging
import asyncio
import argparse
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from queue import Queue, Empty
from contextlib import contextmanager
from copy import deepcopy

import websockets
from flask import Flask, request
from flask_sock import Sock
from dotenv import load_dotenv

try:
    from exotel.bot1_state_controller import Bot1StateController
except Exception:
    try:
        from bot1_state_controller import Bot1StateController
    except Exception:
        Bot1StateController = None

try:
    from exotel.bot1_session_policy import (
        bot1_fallback_call_id,
        bot1_resolve_session_key,
        bot1_should_reset_fallback_session,
    )
except Exception:
    from bot1_session_policy import (
        bot1_fallback_call_id,
        bot1_resolve_session_key,
        bot1_should_reset_fallback_session,
    )

LOGS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
os.makedirs(LOGS_DIR, exist_ok=True)
BOT1_BRAIN_LOG_PATH = os.path.join(LOGS_DIR, "bot1-openai-brain.log")
BOT1_RECENT_EXOTEL_CALL_CONTEXT_PATH = os.path.join(
    LOGS_DIR, "bot1-recent-exotel-call-context.json"
)
BOT1_RECENT_EXOTEL_CALL_CONTEXT_LOCK_PATH = (
    BOT1_RECENT_EXOTEL_CALL_CONTEXT_PATH + ".lock"
)
BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS = 120
BOT1_SESSION_TTL_SECONDS = 20 * 60
EXOTEL_PLAYBACK_FRAME_DURATION_S = 0.02
ELEVENLABS_DIRECT_STT_SAMPLE_RATE = 16000
ELEVENLABS_DIRECT_STT_MODEL = "scribe_v2_realtime"
# Force the realtime STT input language. Without this, scribe auto-detect locks
# onto English on phone-quality audio and DROPS every Hindi word (logs showed
# Hindi turns arriving as blanks plus a few English tokens like "leads"/"30 40").
# RIVA greets in Hindi/Hinglish, so "hi" is the right default — it makes Hindi
# transcribe correctly in Devanagari. Set BOT1_DIRECT_STT_LANGUAGE_CODE to "en"
# for an English-primary deployment, or "" to fall back to auto-detect.
ELEVENLABS_DIRECT_STT_LANGUAGE_CODE = os.getenv(
    "BOT1_DIRECT_STT_LANGUAGE_CODE", "hi"
).strip()
# Realtime STT keyterms must stay SHORT. Over-long phrases have historically
# tripped ElevenLabs realtime STT with a 1008 invalid_request (call cut), so
# every keyterm here is kept <= 20 chars AND the ws_url builder filters
# defensively (drops blanks / duplicates / over-length) so a long term can
# never reach the wire again. Long phrases below are covered by shorter stems
# ("digital marketing agency" -> "digital marketing"; "social media marketing"
# -> "social media").
ELEVENLABS_DIRECT_STT_KEYTERM_MAX_LEN = 20
ELEVENLABS_DIRECT_STT_KEYTERMS = [
    "interior designing",
    "interior design",
    "digital marketing",
    "social media",
    "salon",
    "beauty parlour",
    "clinic",
    "real estate",
    "restaurant",
    "coaching",
    "education",
    "gym",
    "jewellery",
    "fashion",
    "travel",
    "hotel",
    "architecture",
    "furniture",
]


def _safe_stt_keyterms(terms):
    """STT keyterms safe for the realtime websocket: stripped, de-duplicated, and
    with any phrase longer than ELEVENLABS_DIRECT_STT_KEYTERM_MAX_LEN dropped, so
    an over-long keyterm can never re-trigger a 1008 invalid_request / call cut."""
    seen = set()
    safe = []
    for term in terms or []:
        cleaned = str(term or "").strip()
        if not cleaned or len(cleaned) > ELEVENLABS_DIRECT_STT_KEYTERM_MAX_LEN:
            continue
        marker = cleaned.lower()
        if marker in seen:
            continue
        seen.add(marker)
        safe.append(cleaned)
    return safe


ELEVENLABS_DIRECT_TTS_FALLBACK_MODEL = "eleven_flash_v2_5"
BOT1_TOOL_UNCLEAR_AUDIO_REPLY = "Sorry जी, audio clear नहीं आया। एक बार repeat करेंगे?"
BOT1_TOOL_COMPLETED_REPLY = "Thank you."
BOT1_TOOL_INTERNAL_ERROR_REPLY = (
    "Sorry, system side से issue आ रहा है। Team आपसे connect करेगी।"
)
BOT1_OPENAI_URL = "https://api.openai.com/v1/chat/completions"
BOT1_OPENAI_DEFAULT_MODEL = "gpt-4.1-mini"
bot1_tool_sessions = {}
bot1_tool_sessions_lock = threading.Lock()
bot1_recent_call_context_lock = threading.Lock()
_elevenlabs_agent_tts_config_cache: Dict[str, Dict[str, Any]] = {}
_elevenlabs_agent_tts_config_lock = threading.Lock()

# --- Inbound caller name resolution (optional, opt-in via environment) ------
# For OUTBOUND calls the lead name arrives in Exotel custom parameters (from GHL),
# so the bot can already greet "Namaste <name> ji". For INBOUND calls (a lead
# dials the number) Exotel only provides a phone number, so the name must be
# looked up. This optional map lets known/test numbers be greeted by name WITHOUT
# committing any PII to the repo: set BOT1_KNOWN_CONTACTS_JSON to a JSON object
# like {"9876543210": "Harshal"}, or BOT1_KNOWN_CONTACTS_FILE to a JSON file path.
# In production this hook can be replaced by a GHL phone -> contact lookup.
_known_contacts_cache: Optional[Dict[str, str]] = None
_known_contacts_lock = threading.Lock()


def _phone_match_key(phone: str) -> str:
    """Normalise a phone number to its last 10 digits for tolerant matching."""
    digits = re.sub(r"\D", "", str(phone or ""))
    return digits[-10:] if len(digits) >= 10 else digits


def _load_known_contacts() -> Dict[str, str]:
    global _known_contacts_cache
    with _known_contacts_lock:
        if _known_contacts_cache is not None:
            return _known_contacts_cache
        raw = os.getenv("BOT1_KNOWN_CONTACTS_JSON", "").strip()
        if not raw:
            path = os.getenv("BOT1_KNOWN_CONTACTS_FILE", "").strip()
            if not path:
                # Default: an optional local, git-ignored file next to this module.
                # Lets test/known numbers be greeted by name with no env setup,
                # while keeping phone numbers (PII) out of the committed repo.
                path = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    "known_contacts.local.json",
                )
            if path and os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as fh:
                        raw = fh.read()
                except Exception:
                    raw = ""
        contacts: Dict[str, str] = {}
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    for number, name in data.items():
                        key = _phone_match_key(number)
                        if key and isinstance(name, str) and name.strip():
                            contacts[key] = name.strip()
            except Exception:
                contacts = {}
        _known_contacts_cache = contacts
        return contacts


def resolve_known_contact_name(phone: str) -> str:
    """Return a configured contact name for an inbound caller number, else ''."""
    if not phone:
        return ""
    return _load_known_contacts().get(_phone_match_key(phone), "")


DIRECT_TTS_TEXT_REPLACEMENTS = (
    (
        "Hello, Your Local Online team से बोल रहा हूँ। Marketing enquiry के regarding call किया था। क्या अभी बात कर सकते हैं?",
        "हेलो। योर लोकल ऑनलाइन टीम से बोल रहा हूँ। मार्केटिंग इन्क्वायरी के बारे में कॉल किया था। क्या अभी बात कर सकते हैं?",
    ),
    ("अच्छा, Interior Designing।", "अच्छा, इंटीरियर डिज़ाइनिंग।"),
    (
        "Hamari Team aapse kab connect kare toh sahi rahega?",
        "हमारी टीम आपसे कब कनेक्ट करे तो सही रहेगा?",
    ),
    ("हाँ, यह दोनों ही common problem है।", "जी, दोनों ही आम समस्याएँ हैं।"),
    ("अच्छा, ठीक है।", "जी, ठीक है।"),
)


BARGE_IN_INTERRUPT_WORDS = {
    # Explicit "stop and listen to me" signals — always allowed to barge in.
    "stop", "wait", "hello", "hold", "listen", "excuse", "sorry", "no",
    "ruko", "rukiye", "suno", "suniye", "arre", "nahi", "band", "ek",
    "रुको", "रुकिए", "सुनो", "सुनिए", "नहीं", "हेलो",
}


def is_substantive_interruption(transcript: str) -> bool:
    """While RIVA is speaking, only a REAL interruption may cut her off.

    Background voices, TVs, and stray syllables commit as 1-2 junk words and —
    without this gate — would clear her audio mid-sentence and be processed as
    the caller's answer. A genuine interruption is a proper sentence (3+
    words), contains digits (an answer), or starts with an explicit
    stop/wait/hello word in either language.
    """
    words = re.findall(r"[A-Za-zऀ-ॿ']+", transcript)
    if len(words) >= 3:
        return True
    if re.search(r"\d", transcript):
        return True
    lowered = [w.lower() for w in words]
    return any(w in BARGE_IN_INTERRUPT_WORDS for w in lowered)


def prepare_direct_tts_text(text: str) -> str:
    spoken_text = str(text or "")
    for source, replacement in DIRECT_TTS_TEXT_REPLACEMENTS:
        spoken_text = spoken_text.replace(source, replacement)
    return spoken_text


# ── Async log writer (keeps file I/O off the request path) ──────────────────
_bot1_log_queue: Queue = Queue(maxsize=2000)


def _bot1_log_writer():
    """Background thread: drains the log queue and writes to disk."""
    while True:
        entry = _bot1_log_queue.get()
        if entry is None:          # sentinel → thread exit
            break
        try:
            with open(BOT1_BRAIN_LOG_PATH, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except Exception:
            pass


_bot1_log_writer_thread = threading.Thread(
    target=_bot1_log_writer, daemon=True, name="bot1-log-writer"
)
_bot1_log_writer_thread.start()


def append_bot1_brain_log(entry: Dict[str, Any]):
    try:
        _bot1_log_queue.put_nowait(entry)
    except Exception:
        pass  # queue full – drop silently rather than block the request


def bot1_log_event(label: str, payload: Dict[str, Any]):
    entry = {"label": label, **payload}
    logger.info("BOT1_BRAIN %s", label)  # avoid expensive json.dumps on the hot path
    append_bot1_brain_log(entry)


# ── In-memory cache for recent-call context (avoid file read per request) ───
_bot1_call_ctx_cache: Dict[str, Any] = {}
_bot1_call_ctx_cache_lock = threading.Lock()
_BOT1_CALL_CTX_CACHE_TTL = 2.0  # seconds – refresh at most every 2 s


def _bot1_invalidate_call_ctx_cache():
    """Call this whenever the on-disk call context changes."""
    with _bot1_call_ctx_cache_lock:
        _bot1_call_ctx_cache.clear()


def bot1_safe_headers(headers) -> Dict[str, str]:
    redacted_terms = (
        "authorization",
        "api-key",
        "apikey",
        "token",
        "secret",
        "signature",
        "password",
        "credential",
        "cookie",
    )
    safe = {}
    for key, value in headers.items():
        key_text = str(key)
        if any(term in key_text.lower() for term in redacted_terms):
            safe[key_text] = "[REDACTED]"
        else:
            safe[key_text] = str(value)
    return safe


def bot1_safe_payload_for_log(payload: Dict[str, Any]) -> Dict[str, Any]:
    safe_payload = deepcopy(payload)
    context = safe_payload.get("_request_context")
    if isinstance(context, dict):
        headers = context.get("headers")
        if isinstance(headers, dict):
            context["headers"] = bot1_safe_headers(headers)
    return safe_payload


def bot1_is_real_call_sid(call_sid: Any) -> bool:
    value = str(call_sid or "").strip()
    return bool(value and value.upper() != "N/A" and not value.startswith("unknown_"))


def bot1_load_recent_call_context_unlocked() -> Dict[str, Any]:
    try:
        with open(BOT1_RECENT_EXOTEL_CALL_CONTEXT_PATH, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def bot1_save_recent_call_context_unlocked(data: Dict[str, Any]):
    tmp_path = BOT1_RECENT_EXOTEL_CALL_CONTEXT_PATH + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False)
    os.replace(tmp_path, BOT1_RECENT_EXOTEL_CALL_CONTEXT_PATH)
    _bot1_invalidate_call_ctx_cache()  # keep in-memory cache consistent



@contextmanager
def bot1_recent_call_file_lock():
    fd = None
    deadline = time.time() + 1.0
    while fd is None:
        try:
            fd = os.open(
                BOT1_RECENT_EXOTEL_CALL_CONTEXT_LOCK_PATH,
                os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            )
            os.write(fd, str(os.getpid()).encode("utf-8"))
        except FileExistsError:
            try:
                lock_age = time.time() - os.path.getmtime(
                    BOT1_RECENT_EXOTEL_CALL_CONTEXT_LOCK_PATH
                )
                if lock_age > 5:
                    os.remove(BOT1_RECENT_EXOTEL_CALL_CONTEXT_LOCK_PATH)
                    continue
            except Exception:
                pass
            if time.time() >= deadline:
                break
            time.sleep(0.02)
    try:
        yield
    finally:
        if fd is not None:
            try:
                os.close(fd)
            finally:
                try:
                    os.remove(BOT1_RECENT_EXOTEL_CALL_CONTEXT_LOCK_PATH)
                except FileNotFoundError:
                    pass


# Background queue and worker thread for recent call context operations
_bot1_call_ctx_queue: Queue = Queue()


def _bot1_call_ctx_worker():
    """Background thread: drains call context updates and writes them to disk sequentially."""
    while True:
        item = _bot1_call_ctx_queue.get()
        if item is None:
            break
        op, call_sid, stream_sid = item
        try:
            if op == "record":
                _bot1_record_recent_exotel_call_sync(call_sid, stream_sid)
            elif op == "clear":
                _bot1_clear_recent_exotel_call_sync(call_sid, stream_sid)
        except Exception as e:
            logger.error(f"Error in background call context worker: {e}")
        finally:
            _bot1_call_ctx_queue.task_done()


_bot1_call_ctx_thread = threading.Thread(
    target=_bot1_call_ctx_worker, daemon=True, name="bot1-call-ctx-worker"
)
_bot1_call_ctx_thread.start()


def _bot1_record_recent_exotel_call_sync(call_sid: Any, stream_sid: Any = ""):
    if not bot1_is_real_call_sid(call_sid):
        return

    now = time.time()
    call_sid_text = str(call_sid).strip()
    stream_sid_text = str(stream_sid or "").strip()
    active_key = stream_sid_text or call_sid_text

    with bot1_recent_call_context_lock:
        with bot1_recent_call_file_lock():
            data = bot1_load_recent_call_context_unlocked()
            active_calls = data.get("active_calls")
            if not isinstance(active_calls, dict):
                active_calls = {}

            active_calls[active_key] = {
                "call_sid": call_sid_text,
                "stream_sid": stream_sid_text,
                "updated_at": now,
            }
            data["active_calls"] = active_calls
            data["latest_recent_exotel_call_sid"] = call_sid_text
            data["latest_recent_exotel_call_seen_at"] = now
            bot1_save_recent_call_context_unlocked(data)


def _bot1_clear_recent_exotel_call_sync(call_sid: Any = "", stream_sid: Any = ""):
    call_sid_text = str(call_sid or "").strip()
    stream_sid_text = str(stream_sid or "").strip()

    with bot1_recent_call_context_lock:
        with bot1_recent_call_file_lock():
            data = bot1_load_recent_call_context_unlocked()
            active_calls = data.get("active_calls")
            if not isinstance(active_calls, dict):
                return

            for key, entry in list(active_calls.items()):
                if stream_sid_text and key == stream_sid_text:
                    active_calls.pop(key, None)
                    continue
                if call_sid_text and str(entry.get("call_sid") or "").strip() == call_sid_text:
                    active_calls.pop(key, None)

            data["active_calls"] = active_calls
            bot1_save_recent_call_context_unlocked(data)


def bot1_record_recent_exotel_call(call_sid: Any, stream_sid: Any = ""):
    if not bot1_is_real_call_sid(call_sid):
        return
    try:
        _bot1_call_ctx_queue.put(("record", call_sid, stream_sid))
    except Exception:
        pass


def bot1_clear_recent_exotel_call(call_sid: Any = "", stream_sid: Any = ""):
    try:
        _bot1_call_ctx_queue.put(("clear", call_sid, stream_sid))
    except Exception:
        pass


def bot1_recent_exotel_call_context(now: Optional[float] = None) -> Dict[str, Any]:
    now = time.time() if now is None else now

    # ── Fast path: serve from in-memory cache (2 s TTL) ────────────────────
    cache_bucket = int(now / _BOT1_CALL_CTX_CACHE_TTL)
    with _bot1_call_ctx_cache_lock:
        cached = _bot1_call_ctx_cache.get("result")
        if cached and _bot1_call_ctx_cache.get("bucket") == cache_bucket:
            return cached
    # ── Slow path: read file ─────────────────────────────────────────────────
    with bot1_recent_call_context_lock:
        with bot1_recent_call_file_lock():
            data = bot1_load_recent_call_context_unlocked()
            active_calls = data.get("active_calls")
            if not isinstance(active_calls, dict):
                active_calls = {}

            fresh_active_calls = {}
            fresh_call_sids = []
            for key, entry in active_calls.items():
                if not isinstance(entry, dict):
                    continue
                call_sid = str(entry.get("call_sid") or "").strip()
                updated_at = float(entry.get("updated_at") or 0)
                if (
                    bot1_is_real_call_sid(call_sid)
                    and updated_at
                    and now - updated_at <= BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS
                ):
                    fresh_active_calls[key] = entry
                    if call_sid not in fresh_call_sids:
                        fresh_call_sids.append(call_sid)

            if fresh_active_calls != active_calls:
                data["active_calls"] = fresh_active_calls
                bot1_save_recent_call_context_unlocked(data)

            latest_sid = str(data.get("latest_recent_exotel_call_sid") or "").strip()
            latest_seen_at = float(data.get("latest_recent_exotel_call_seen_at") or 0)
            latest_age = None
            if bot1_is_real_call_sid(latest_sid) and latest_seen_at:
                latest_age = max(0.0, now - latest_seen_at)
                if latest_age > BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS:
                    latest_sid = ""
                    latest_age = None
            else:
                latest_sid = ""

        active_calls_count = len(fresh_call_sids)
        result = {
            "recent_active_calls_count": active_calls_count,
            "recent_active_call_sids": fresh_call_sids,
            "recent_active_call_sid_candidate": (
                fresh_call_sids[0] if active_calls_count == 1 else ""
            ),
            "latest_recent_exotel_call_sid": latest_sid,
            "latest_recent_exotel_call_age_seconds": latest_age,
            "ambiguous_active_calls": active_calls_count > 1,
        }
        with _bot1_call_ctx_cache_lock:
            _bot1_call_ctx_cache["result"] = result
            _bot1_call_ctx_cache["bucket"] = cache_bucket
        return result



def bot1_cleanup_sessions():
    now = time.time()
    expired = []
    with bot1_tool_sessions_lock:
        for call_id, session in bot1_tool_sessions.items():
            if now - session.get("updated_at", 0) > BOT1_SESSION_TTL_SECONDS:
                expired.append(call_id)
        for call_id in expired:
            bot1_tool_sessions.pop(call_id, None)


# Periodic background cleanup – runs every 5 min, keeps request path clean
def _bot1_session_cleanup_loop():
    while True:
        time.sleep(300)
        bot1_cleanup_sessions()


_bot1_session_cleanup_thread = threading.Thread(
    target=_bot1_session_cleanup_loop, daemon=True, name="bot1-session-cleanup"
)
_bot1_session_cleanup_thread.start()


def bot1_get_session(call_id: str) -> Optional[Dict[str, Any]]:
    # No cleanup here – done periodically in background
    with bot1_tool_sessions_lock:
        return bot1_tool_sessions.get(call_id)


def bot1_delete_session(call_id: str):
    with bot1_tool_sessions_lock:
        bot1_tool_sessions.pop(call_id, None)


def bot1_save_session(call_id: str, controller: "Bot1StateController", missing_count: int = 0):
    with bot1_tool_sessions_lock:
        bot1_tool_sessions[call_id] = {
            "controller": controller,
            "missing_transcript_count": missing_count,
            "updated_at": time.time(),
        }


def bot1_increment_missing_count(call_id: str) -> int:
    with bot1_tool_sessions_lock:
        session = bot1_tool_sessions.get(call_id, {})
        next_count = int(session.get("missing_transcript_count", 0)) + 1
        bot1_tool_sessions[call_id] = {
            **session,
            "missing_transcript_count": next_count,
            "updated_at": time.time(),
        }
    return next_count


def bot1_reset_missing_count(call_id: str):
    with bot1_tool_sessions_lock:
        session = bot1_tool_sessions.get(call_id)
        if not session:
            return
        session["missing_transcript_count"] = 0
        session["updated_at"] = time.time()


def bot1_first_non_blank(*values) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def bot1_parse_maybe_json(value):
    if not isinstance(value, str):
        return value
    trimmed = value.strip()
    if not trimmed:
        return value
    if not (trimmed.startswith("{") or trimmed.startswith("[")):
        return value
    try:
        return json.loads(trimmed)
    except Exception:
        return value


def bot1_merge_payloads(base: Dict[str, Any], extra: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(extra, dict):
        return base
    merged = dict(base)
    merged.update(extra)
    return merged


def bot1_normalize_payload(payload: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    queue = [payload or {}]
    merged: Dict[str, Any] = {}
    while queue:
        current = bot1_parse_maybe_json(queue.pop(0))
        if not isinstance(current, dict):
            continue
        merged = bot1_merge_payloads(merged, current)
        for key in ["args", "arguments", "body", "payload", "data", "input"]:
            nested = bot1_parse_maybe_json(current.get(key))
            if isinstance(nested, dict):
                queue.append(nested)
    return merged


def bot1_extract_user_transcript(payload: Dict[str, Any]) -> str:
    return bot1_first_non_blank(
        payload.get("user_transcript"),
        payload.get("transcript"),
        payload.get("input"),
        payload.get("message"),
        payload.get("text"),
        payload.get("latest_user_message"),
        payload.get("userMessage"),
        payload.get("prompt"),
        payload.get("query"),
        payload.get("utterance"),
    )


def bot1_should_end_call(state_name: str) -> bool:
    return state_name in {"call_summary", "completed"}


def bot1_disposition_candidate(state_name: str, scheduling_allowed: bool) -> str:
    if state_name in {"call_summary", "completed"}:
        return "qualified_callback_scheduled"
    if scheduling_allowed:
        return "qualified_follow_up"
    return "qualification_in_progress"


def bot1_build_tool_response(
    call_id: str,
    state_result: Dict[str, Any],
    spoken_reply: str,
    latency_ms: int,
    fallback_reason: Optional[str] = None,
    tool_ok: bool = True,
    used_openai_api: bool = False,
    openai_model: str = "",
    openai_available: Optional[bool] = None,
    openai_latency_ms: Optional[int] = None,
) -> Dict[str, Any]:
    current_state = state_result.get("current_state", "")
    scheduling_allowed = bool(state_result.get("scheduling_allowed", False))
    captured_fields = state_result.get("captured_fields", {})
    conversation_completed = bool(
        state_result.get("conversation_completed")
        or captured_fields.get("conversation_completed")
        or bot1_should_end_call(current_state)
    )
    should_end_call = bool(
        state_result.get("should_end_call")
        or conversation_completed
        or bot1_should_end_call(current_state)
    )
    response = {
        "call_id": call_id,
        "current_state": current_state,
        "captured_fields": captured_fields,
        "bot1_handoff": state_result.get("bot1_handoff", {}),
        "missing_required_field": state_result.get("missing_required_field", ""),
        "exact_next_question": spoken_reply,
        "spoken_reply": spoken_reply,
        "used_openai_api": used_openai_api,
        "openai_model": openai_model if used_openai_api else "",
        "fallback_reason": fallback_reason,
        "latency_ms": latency_ms,
        "tool_ok": tool_ok,
        "scheduling_allowed": scheduling_allowed,
        "conversation_completed": conversation_completed,
        "should_end_call": should_end_call,
        "end_call": should_end_call,
        "disposition_candidate": bot1_disposition_candidate(
            current_state, scheduling_allowed
        ),
        "bot1_openai_brain_enabled": True,
        "openai_available": False if openai_available is None else openai_available,
        "answer": state_result.get("answer", ""),
        "answer_source": state_result.get("answer_source", ""),
        "resume_question": state_result.get("resume_question", ""),
        "faq_intent": state_result.get("faq_intent", ""),
        "faq_route_ms": int(state_result.get("faq_route_ms", 0) or 0),
        "llm_elapsed_ms": int(state_result.get("llm_elapsed_ms", 0) or 0),
        "llm_timeout": bool(state_result.get("llm_timeout", False)),
    }
    if openai_latency_ms is not None:
        response["openai_latency_ms"] = openai_latency_ms
    return response


def bot1_bool_env(name: str, default: bool = False) -> bool:
    value = str(os.getenv(name, "true" if default else "false")).strip().lower()
    return value in {"1", "true", "yes", "on"}


def bot1_openai_available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


def bot1_openai_model() -> str:
    return os.getenv("OPENAI_MODEL", BOT1_OPENAI_DEFAULT_MODEL).strip() or BOT1_OPENAI_DEFAULT_MODEL


def bot1_openai_rewrite_enabled() -> bool:
    return bot1_bool_env("BOT1_OPENAI_REWRITE_ENABLED", False)


def bot1_openai_timeout_seconds() -> float:
    raw = os.getenv("BOT1_OPENAI_REWRITE_TIMEOUT_MS", "900").strip()
    try:
        return max(0.2, min(float(raw) / 1000.0, 3.0))
    except ValueError:
        return 0.9


def bot1_word_count(text: str) -> int:
    return len([part for part in str(text or "").strip().split() if part])


def bot1_sanitize_openai_reply(reply: str, base_reply: str) -> str:
    value = re.sub(r"\s+", " ", str(reply or "")).strip()
    if not value:
        return base_reply
    value = value.replace("?", "?", 1)
    if value.count("?") > 1:
        value = value.split("?")[0].strip() + "?"
    if bot1_word_count(value) > 14 or len(value) > 120:
        return base_reply
    forbidden = [
        "thank you for your response",
        "i understand",
        "let me assist",
        "qualification",
        "decision maker status",
        "current lead process",
        "details noted",
        "senior team",
        "complete digital marketing",
        "regarding your enquiry",
        "solutions",
        "consultation schedule",
    ]
    lower = value.lower()
    if any(term in lower for term in forbidden):
        return base_reply
    if base_reply.endswith("?") and not value.endswith("?"):
        return base_reply
    if not base_reply.endswith("?") and value.endswith("?"):
        return base_reply
    return value


def bot1_openai_rewrite_guard(state_result: Dict[str, Any], base_reply: str) -> bool:
    if not bot1_openai_rewrite_enabled() or not bot1_openai_available():
        return False
    state_name = state_result.get("current_state", "")
    if state_name in {"call_summary", "completed"}:
        return False
    if not base_reply or base_reply in {
        BOT1_TOOL_UNCLEAR_AUDIO_REPLY,
        BOT1_TOOL_INTERNAL_ERROR_REPLY,
        BOT1_TOOL_COMPLETED_REPLY,
    }:
        return False
    return True


def bot1_rewrite_spoken_reply(
    state_result: Dict[str, Any],
    base_reply: str,
    user_transcript: str,
) -> Dict[str, Any]:
    if not bot1_openai_rewrite_guard(state_result, base_reply):
        return {
            "reply": base_reply,
            "used_openai_api": False,
            "openai_model": "",
            "openai_latency_ms": 0,
            "fallback_reason": None,
        }

    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = bot1_openai_model()
    started_at = time.time()
    payload = {
        "model": model,
        "temperature": float(os.getenv("BOT1_OPENAI_REWRITE_TEMPERATURE", "0.25")),
        "max_completion_tokens": int(os.getenv("BOT1_OPENAI_REWRITE_MAX_TOKENS", "32")),
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Rewrite one deterministic Bot 1 phone reply into natural Indian Hinglish. "
                    "Do not change the meaning or next field. Keep one sentence only. "
                    "Keep under 10-12 words where possible. No advice, no pitch, no extra question. "
                    "Return JSON only: {\"reply\":\"...\"}."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "base_reply": base_reply,
                        "current_state": state_result.get("current_state", ""),
                        "missing_required_field": state_result.get("missing_required_field", ""),
                        "captured_fields": state_result.get("captured_fields", {}),
                        "user_transcript": user_transcript,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
    }
    request_obj = urllib.request.Request(
        BOT1_OPENAI_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(
            request_obj, timeout=bot1_openai_timeout_seconds()
        ) as response:
            raw = response.read().decode("utf-8")
        data = json.loads(raw)
        content = (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        parsed = json.loads(content)
        reply = bot1_sanitize_openai_reply(parsed.get("reply", ""), base_reply)
        return {
            "reply": reply,
            "used_openai_api": reply != base_reply,
            "openai_model": model if reply != base_reply else "",
            "openai_latency_ms": int((time.time() - started_at) * 1000),
            "fallback_reason": None if reply != base_reply else "openai_sanitized_to_base",
        }
    except urllib.error.HTTPError as exc:
        fallback_reason = f"openai_http_{exc.code}"
    except Exception as exc:
        fallback_reason = "openai_timeout_or_error"
        if "timed out" not in str(exc).lower():
            fallback_reason = "openai_error"
    return {
        "reply": base_reply,
        "used_openai_api": False,
        "openai_model": "",
        "openai_latency_ms": int((time.time() - started_at) * 1000),
        "fallback_reason": fallback_reason,
    }


def bot1_unknown_llm_enabled() -> bool:
    return bot1_bool_env("BOT1_UNKNOWN_LLM_ENABLED", False)


def bot1_unknown_llm_timeout_ms() -> int:
    raw = os.getenv("BOT1_UNKNOWN_LLM_TIMEOUT_MS", "800").strip()
    try:
        return max(50, min(int(raw), 800))
    except ValueError:
        return 800


def bot1_unknown_llm_max_output_tokens() -> int:
    raw = os.getenv("BOT1_UNKNOWN_LLM_MAX_OUTPUT_TOKENS", "80").strip()
    try:
        return max(16, min(int(raw), 80))
    except ValueError:
        return 80


def bot1_unknown_llm_model() -> str:
    configured = os.getenv("BOT1_UNKNOWN_LLM_MODEL", "").strip()
    return configured or bot1_openai_model()


def bot1_unknown_llm_guard(state_result: Dict[str, Any]) -> bool:
    if not bot1_unknown_llm_enabled() or not bot1_openai_available():
        return False
    if state_result.get("faq_intent") != "related_unknown":
        return False
    if not state_result.get("llm_eligible"):
        return False
    if state_result.get("current_state") in {"call_summary", "completed"}:
        return False
    return bool(state_result.get("resume_question"))


def bot1_validate_unknown_llm_answer(answer: str) -> str:
    value = re.sub(r"\s+", " ", str(answer or "")).strip()
    if not value or len(value) > 320 or bot1_word_count(value) > 45:
        return ""
    if "?" in value:
        return ""
    sentences = [
        part.strip()
        for part in re.split(r"[.!]+", value)
        if part.strip()
    ]
    if not sentences or len(sentences) > 2:
        return ""
    lower = value.lower()
    forbidden = [
        "guarantee",
        "guaranteed",
        "assured",
        "fixed result",
        "100%",
        "discount",
        "offer price",
        "best in india",
        "number one",
        "no. 1",
    ]
    if any(term in lower for term in forbidden):
        return ""
    if re.search(r"(?:₹|\$|€|£|\b(?:rs|inr|usd)\b|\d)", value, re.IGNORECASE):
        return ""
    return value


def bot1_unknown_llm_request(user_question: str) -> Dict[str, str]:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = bot1_unknown_llm_model()
    payload = {
        "model": model,
        "temperature": 0.1,
        "max_completion_tokens": bot1_unknown_llm_max_output_tokens(),
        "response_format": {"type": "json_object"},
        "messages": [
            {
                "role": "system",
                "content": (
                    "Answer one phone-call question using only these approved facts: "
                    "Your Local Online helps businesses with digital ads, lead generation, "
                    "CRM and follow-up, AI calling, WhatsApp automation, websites, landing "
                    "pages, website chatbots, social media, content, branding, reviews and "
                    "online reputation. Reply in the user's language, in one or two short "
                    "sentences. Do not quote prices, discounts, guarantees or assured results. "
                    "Do not ask a question, add a sales pitch, or claim unsupported company "
                    "facts. Return JSON only: {\"answer\":\"...\"}."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"latest_question": str(user_question or "").strip()},
                    ensure_ascii=False,
                ),
            },
        ],
    }
    request_obj = urllib.request.Request(
        BOT1_OPENAI_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    timeout_seconds = bot1_unknown_llm_timeout_ms() / 1000.0
    with urllib.request.urlopen(request_obj, timeout=timeout_seconds) as response:
        raw = response.read().decode("utf-8")
    data = json.loads(raw)
    content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
    parsed = json.loads(content)
    return {
        "answer": bot1_validate_unknown_llm_answer(parsed.get("answer", "")),
        "model": model,
    }


def bot1_unknown_llm_base_result(
    state_result: Dict[str, Any],
    base_reply: str,
    *,
    fallback_reason: Optional[str] = None,
    elapsed_ms: int = 0,
    timed_out: bool = False,
) -> Dict[str, Any]:
    return {
        "reply": base_reply,
        "answer": state_result.get("answer", ""),
        "answer_source": state_result.get("answer_source", ""),
        "used_openai_api": False,
        "openai_model": "",
        "llm_elapsed_ms": elapsed_ms,
        "llm_timeout": timed_out,
        "fallback_reason": fallback_reason,
    }


def bot1_unknown_llm_success_result(
    state_result: Dict[str, Any],
    answer: str,
    model: str,
    elapsed_ms: int,
) -> Dict[str, Any]:
    resume_question = str(state_result.get("resume_question") or "").strip()
    return {
        "reply": f"{answer} {resume_question}".strip(),
        "answer": answer,
        "answer_source": "llm_capped",
        "used_openai_api": True,
        "openai_model": model,
        "llm_elapsed_ms": elapsed_ms,
        "llm_timeout": False,
        "fallback_reason": None,
    }


def bot1_state_with_unknown_resolution(
    state_result: Dict[str, Any],
    unknown_resolution: Dict[str, Any],
) -> Dict[str, Any]:
    response_state = dict(state_result)
    response_state.update(
        {
            "answer": unknown_resolution.get("answer", ""),
            "answer_source": unknown_resolution.get("answer_source", ""),
            "llm_elapsed_ms": unknown_resolution.get("llm_elapsed_ms", 0),
            "llm_timeout": unknown_resolution.get("llm_timeout", False),
        }
    )
    return response_state


def bot1_resolve_unknown_question_sync(
    state_result: Dict[str, Any],
    base_reply: str,
    user_question: str,
) -> Dict[str, Any]:
    if not bot1_unknown_llm_guard(state_result):
        return bot1_unknown_llm_base_result(state_result, base_reply)

    timeout_ms = bot1_unknown_llm_timeout_ms()
    started_at = time.perf_counter()
    result_queue: Queue = Queue(maxsize=1)

    def worker() -> None:
        try:
            result_queue.put(("ok", bot1_unknown_llm_request(user_question)))
        except Exception as exc:
            result_queue.put(("error", exc))

    threading.Thread(target=worker, daemon=True).start()
    try:
        status, result = result_queue.get(timeout=timeout_ms / 1000.0)
    except Empty:
        elapsed_ms = int((time.perf_counter() - started_at) * 1000)
        return bot1_unknown_llm_base_result(
            state_result,
            base_reply,
            fallback_reason="unknown_llm_timeout",
            elapsed_ms=elapsed_ms,
            timed_out=True,
        )

    elapsed_ms = int((time.perf_counter() - started_at) * 1000)
    if status != "ok":
        reason = "unknown_llm_error"
        if isinstance(result, urllib.error.HTTPError):
            reason = f"unknown_llm_http_{result.code}"
        return bot1_unknown_llm_base_result(
            state_result,
            base_reply,
            fallback_reason=reason,
            elapsed_ms=elapsed_ms,
        )
    answer = str(result.get("answer") or "").strip()
    if not answer:
        return bot1_unknown_llm_base_result(
            state_result,
            base_reply,
            fallback_reason="unknown_llm_invalid_output",
            elapsed_ms=elapsed_ms,
        )
    return bot1_unknown_llm_success_result(
        state_result,
        answer,
        str(result.get("model") or bot1_unknown_llm_model()),
        elapsed_ms,
    )


async def bot1_resolve_unknown_question(
    state_result: Dict[str, Any],
    base_reply: str,
    user_question: str,
) -> Dict[str, Any]:
    if not bot1_unknown_llm_guard(state_result):
        return bot1_unknown_llm_base_result(state_result, base_reply)
    return await asyncio.to_thread(
        bot1_resolve_unknown_question_sync,
        state_result,
        base_reply,
        user_question,
    )


def iso_from_timestamp(timestamp: float) -> str:
    if not timestamp:
        return ""
    return datetime.utcfromtimestamp(timestamp).isoformat() + "Z"


class CallLogger:
    def __init__(self, call_sid: str, stream_sid: str = None):
        self.call_sid = call_sid or f"unknown_{int(time.time())}"
        self.stream_sid = stream_sid
        self.start_time = datetime.now()

        timestamp = self.start_time.strftime("%Y%m%d_%H%M%S")
        self.filename = f"{timestamp}_{self.call_sid}.txt"
        self.filepath = os.path.join(LOGS_DIR, self.filename)

        self.logger = logging.getLogger(f"Call_{self.call_sid}")
        self.logger.setLevel(logging.DEBUG)

        # Ensure logs go to stdout for GCP Cloud Logging
        if not self.logger.handlers:
            stream_handler = logging.StreamHandler(sys.stdout)
            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            stream_handler.setFormatter(formatter)
            self.logger.addHandler(stream_handler)

        try:
            self.file_handler = logging.FileHandler(
                self.filepath, mode="w", encoding="utf-8"
            )
            self.file_handler.setLevel(logging.DEBUG)
            formatter = logging.Formatter(
                "%(asctime)s | %(levelname)-8s | %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            )
            self.file_handler.setFormatter(formatter)
            self.logger.addHandler(self.file_handler)
        except Exception:
            self.file_handler = None

        self._write_header()

    def _write_header(self):
        self.logger.info("=" * 70)
        self.logger.info(f"CALL LOG - {self.call_sid}")
        self.logger.info("=" * 70)
        self.logger.info(f"Start Time: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info(f"Stream SID: {self.stream_sid}")
        self.logger.info(f"Log File: {self.filename}")
        self.logger.info("=" * 70)

    def log(self, level: str, source: str, message: str):
        log_line = f"[{source}] {message}"
        if level == "DEBUG":
            self.logger.debug(log_line)
        elif level == "INFO":
            self.logger.info(log_line)
        elif level == "WARNING":
            self.logger.warning(log_line)
        elif level == "ERROR":
            self.logger.error(log_line)
        else:
            self.logger.info(log_line)

    def info(self, source: str, message: str):
        self.log("INFO", source, message)

    def debug(self, source: str, message: str):
        self.log("DEBUG", source, message)

    def warning(self, source: str, message: str):
        self.log("WARNING", source, message)

    def error(self, source: str, message: str):
        self.log("ERROR", source, message)

    def log_exotel(self, message: str, level: str = "INFO"):
        self.log(level, "EXOTEL", message)

    def log_elevenlabs(self, message: str, level: str = "INFO"):
        self.log(level, "ELEVENLABS", message)

    def log_bridge(self, message: str, level: str = "INFO"):
        self.log(level, "BRIDGE", message)

    def log_transcript(self, speaker: str, text: str):
        self.logger.info(f"[TRANSCRIPT] {speaker}: {text}")

    def close(self):
        end_time = datetime.now()
        duration = (end_time - self.start_time).total_seconds()

        self.logger.info("=" * 70)
        self.logger.info("CALL ENDED")
        self.logger.info(f"End Time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
        self.logger.info(f"Duration: {duration:.2f} seconds")
        self.logger.info("=" * 70)

        self.file_handler.close()
        self.logger.removeHandler(self.file_handler)


load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("Bridge")
exotel_logger = logging.getLogger("Exotel")
elevenlabs_logger = logging.getLogger("ElevenLabs")
logging.getLogger("websockets").setLevel(logging.WARNING)
logging.getLogger("websockets.client").setLevel(logging.WARNING)

app = Flask(__name__)
sock = Sock(app)

EXOTEL_SAMPLE_RATE = int(os.getenv("EXOTEL_SAMPLE_RATE", "16000"))
EXOTEL_BIT_DEPTH = 16
EXOTEL_CHANNELS = 1
BYTES_PER_SAMPLE = EXOTEL_BIT_DEPTH // 8

CHUNK_ALIGNMENT = 320
MIN_CHUNK_SIZE = 3200
MAX_CHUNK_SIZE = 102400
DEFAULT_CHUNK_SIZE = 6400
DEFAULT_URL_AGENT_ID_FALLBACK = os.getenv(
    "DEFAULT_URL_AGENT_ID_FALLBACK", os.getenv("ELEVENLABS_AGENT_ID", "")
)
BOT1_STATE_CONTROLLER_TOOL_NAME = os.getenv(
    "BOT1_STATE_CONTROLLER_TOOL_NAME", "bot1_next_question"
)


def env_bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class BridgeConfig:
    elevenlabs_agent_id: str
    elevenlabs_api_key: str
    elevenlabs_region: str = "default"
    exotel_port: int = 10002
    audio_sample_rate: int = 8000
    chunk_size: int = DEFAULT_CHUNK_SIZE
    log_level: str = "INFO"
    bg_sound_file: str = ""
    bg_sound_volume: float = 0.3
    bot1_state_controller_enabled: bool = False
    bot1_state_controller_tool_name: str = BOT1_STATE_CONTROLLER_TOOL_NAME
    bot1_direct_voice_enabled: bool = True
    bot1_direct_stt_silence_seconds: float = 0.8


@dataclass
class StreamMetadata:
    stream_sid: str
    call_sid: str = ""
    account_sid: str = ""
    from_number: str = ""
    to_number: str = ""
    encoding: str = "raw"
    sample_rate: int = 8000
    bit_rate: int = 16
    custom_parameters: Dict[str, str] = field(default_factory=dict)


class AudioBuffer:
    """Simple queue-based buffer for passing audio data (base64 strings) directly."""

    def __init__(self, chunk_size: int = DEFAULT_CHUNK_SIZE):
        self.buffer = Queue()
        self.closed = False
        self.chunk_size = chunk_size

    def put(self, data: Any):
        """Put audio data directly into the buffer."""
        if not self.closed and data:
            self.buffer.put(data)

    def get(self, timeout: float = 0.1) -> Optional[str]:
        """Get base64 audio string from the buffer."""
        try:
            return self.buffer.get(timeout=timeout)
        except Empty:
            return None

    def get_nowait(self) -> Optional[str]:
        """Get base64 audio string without blocking the event loop."""
        try:
            return self.buffer.get_nowait()
        except Empty:
            return None

    def clear(self):
        """Clear all pending audio."""
        while not self.buffer.empty():
            try:
                self.buffer.get_nowait()
            except Empty:
                break

    def empty(self) -> bool:
        return self.buffer.empty()

    def flush(self):
        """No-op for compatibility."""
        pass

    def close(self):
        self.closed = True
        self.buffer.put(None)


class BackgroundSoundMixer:
    """Loads a WAV file matching the call sample rate and provides looping chunks."""

    def __init__(self, filepath: str, volume: float = 0.3, sample_rate: int = 8000):
        self.volume = volume
        self.position = 0
        self.sample_rate = sample_rate
        self.pcm_data = self._load_audio(filepath)
        self.enabled = True

    def _load_audio(self, filepath: str) -> bytes:
        with wave.open(filepath, "rb") as wf:
            if (
                wf.getnchannels() != 1
                or wf.getsampwidth() != 2
                or wf.getframerate() != self.sample_rate
            ):
                raise ValueError(
                    f"Background WAV must be {self.sample_rate}Hz, 16-bit, mono. "
                    f"Got: {wf.getframerate()}Hz, {wf.getsampwidth() * 8}-bit, {wf.getnchannels()}ch. "
                    f"Convert with: ffmpeg -i input.mp3 -ar {self.sample_rate} -ac 1 -sample_fmt s16 output.wav"
                )
            return wf.readframes(wf.getnframes())

    def get_chunk(self, num_bytes: int) -> bytes:
        """Get a chunk of background audio, looping seamlessly."""
        if not self.pcm_data or not self.enabled:
            return b"\x00" * num_bytes

        result = bytearray()
        remaining = num_bytes

        while remaining > 0:
            available = len(self.pcm_data) - self.position
            take = min(remaining, available)
            result.extend(self.pcm_data[self.position : self.position + take])
            self.position += take
            remaining -= take

            if self.position >= len(self.pcm_data):
                self.position = 0

        return bytes(result)


def mix_audio(primary: bytes, background: bytes, bg_volume: float = 0.3) -> bytes:
    """Mix two raw PCM buffers (16-bit signed LE, mono). Clips to int16 range."""
    min_len = min(len(primary), len(background))
    min_len -= min_len % 2

    samples_primary = array.array("h")
    samples_primary.frombytes(primary[:min_len])

    samples_bg = array.array("h")
    samples_bg.frombytes(background[:min_len])

    mixed = array.array(
        "h",
        [
            max(-32768, min(32767, int(p + b * bg_volume)))
            for p, b in zip(samples_primary, samples_bg)
        ],
    )

    result = mixed.tobytes()
    if len(primary) > min_len:
        result += primary[min_len:]
    return result


def parse_pcm_sample_rate(format_name: Optional[str], default: int) -> int:
    """Extract a rate from ElevenLabs format names like pcm_16000."""
    if not format_name:
        return default

    for token in str(format_name).replace("-", "_").split("_"):
        if token.isdigit():
            sample_rate = int(token)
            if 4000 <= sample_rate <= 48000:
                return sample_rate
    return default


def resample_pcm16_mono(
    pcm: bytes, from_rate: int, to_rate: int, state=None
) -> tuple[bytes, object]:
    """Resample raw 16-bit mono PCM while preserving converter state."""
    if not pcm or from_rate == to_rate:
        return pcm, state

    # audioop.ratecv works on complete samples.
    if len(pcm) % BYTES_PER_SAMPLE:
        pcm = pcm[: -(len(pcm) % BYTES_PER_SAMPLE)]

    converted, new_state = audioop.ratecv(
        pcm,
        BYTES_PER_SAMPLE,
        EXOTEL_CHANNELS,
        from_rate,
        to_rate,
        state,
    )
    return converted, new_state


class ElevenLabsClient:
    REGION_URLS = {
        "default": "wss://api.elevenlabs.io",
        "us": "wss://api.us.elevenlabs.io",
        "eu": "wss://api.eu.residency.elevenlabs.io",
        "india": "wss://api.in.residency.elevenlabs.io",
    }

    def __init__(
        self,
        agent_id: str,
        api_key: str,
        region: str = "default",
        call_logger: CallLogger = None,
    ):
        self.agent_id = agent_id
        self.api_key = api_key
        self.base_url = self.REGION_URLS.get(region, self.REGION_URLS["default"])
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.conversation_id: Optional[str] = None
        self.connected = False
        self.audio_format_out: Optional[str] = None
        self.audio_format_in: Optional[str] = None
        self.call_logger = call_logger

    @property
    def ws_url(self) -> str:
        return f"{self.base_url}/v1/convai/conversation?agent_id={self.agent_id}"

    async def connect(self) -> bool:
        try:
            extra_headers = {}
            if self.api_key:
                extra_headers["xi-api-key"] = self.api_key

            elevenlabs_logger.info("=" * 50)
            elevenlabs_logger.info("Connecting to ElevenLabs...")
            elevenlabs_logger.info(f"    URL: {self.ws_url}")
            elevenlabs_logger.info(f"    Agent ID: {self.agent_id}")
            elevenlabs_logger.info(f"    Region: {self.base_url}")
            elevenlabs_logger.info(
                f"    API Key: {'***' + self.api_key[-4:] if self.api_key else 'Not provided'}"
            )
            elevenlabs_logger.info("=" * 50)

            if self.call_logger:
                self.call_logger.log_elevenlabs(f"Connecting to ElevenLabs...")
                self.call_logger.log_elevenlabs(f"URL: {self.ws_url}")
                self.call_logger.log_elevenlabs(f"Agent ID: {self.agent_id}")

            self.ws = await websockets.connect(
                self.ws_url,
                additional_headers=extra_headers,
                ping_interval=20,
                ping_timeout=10,
            )
            self.connected = True
            elevenlabs_logger.info("Connected to ElevenLabs successfully!")
            if self.call_logger:
                self.call_logger.log_elevenlabs("Connected to ElevenLabs successfully!")
            return True
        except Exception as e:
            elevenlabs_logger.error(f"Failed to connect to ElevenLabs: {e}")
            if self.call_logger:
                self.call_logger.log_elevenlabs(f"Failed to connect: {e}", "ERROR")
            self.connected = False
            return False

    async def send_audio(self, audio_base64: str):
        if self.ws and self.connected:
            message = {"user_audio_chunk": audio_base64}
            elevenlabs_logger.debug(
                f">>> SEND audio chunk ({len(audio_base64)} chars base64)"
            )
            await self.ws.send(json.dumps(message))

    async def send_pong(self, event_id: int):
        if self.ws and self.connected:
            message = {"type": "pong", "event_id": event_id}
            elevenlabs_logger.debug(f">>> SEND pong (event_id: {event_id})")
            await self.ws.send(json.dumps(message))

    async def send_client_tool_result(
        self, tool_call_id: str, result: Dict[str, Any], is_error: bool = False
    ):
        if self.ws and self.connected:
            message = {
                "type": "client_tool_result",
                "tool_call_id": tool_call_id,
                "result": json.dumps(result),
                "is_error": is_error,
            }
            elevenlabs_logger.info(
                f">>> SEND client_tool_result (tool_call_id: {tool_call_id}, is_error: {is_error})"
            )
            elevenlabs_logger.debug(f">>> Tool result: {json.dumps(result, indent=2)}")
            await self.ws.send(json.dumps(message))

    async def send_conversation_config(self, initiation_data: dict = None):
        """Send conversation initiation client data to ElevenLabs.

        Args:
            initiation_data: Dict containing optional fields:
                - dynamic_variables: Dict of variables accessible in agent prompt via {{var_name}}
                - conversation_config_override: Dict to override agent config (prompt, first_message, etc.)
        """
        if self.ws and self.connected:
            message = {"type": "conversation_initiation_client_data"}

            # Merge in any provided initiation data (dynamic_variables, conversation_config_override)
            if initiation_data:
                if "dynamic_variables" in initiation_data:
                    message["dynamic_variables"] = initiation_data["dynamic_variables"]
                if "conversation_config_override" in initiation_data:
                    message["conversation_config_override"] = initiation_data[
                        "conversation_config_override"
                    ]

            elevenlabs_logger.info(f">>> SEND conversation_initiation_client_data")
            elevenlabs_logger.debug(f">>> Config: {json.dumps(message, indent=2)}")
            await self.ws.send(json.dumps(message))

    async def close(self):
        elevenlabs_logger.info("Closing ElevenLabs connection...")
        self.connected = False
        if self.ws:
            await self.ws.close()
            self.ws = None
        elevenlabs_logger.info("ElevenLabs connection closed")


class ElevenLabsRealtimeSTTClient:
    REGION_URLS = ElevenLabsClient.REGION_URLS

    def __init__(
        self,
        api_key: str,
        region: str = "default",
        silence_seconds: float = 0.8,
        call_logger: CallLogger = None,
    ):
        self.api_key = api_key
        self.base_url = self.REGION_URLS.get(region, self.REGION_URLS["default"])
        self.silence_seconds = silence_seconds
        self.call_logger = call_logger
        self.ws: Optional[websockets.WebSocketClientProtocol] = None
        self.connected = False

    @property
    def ws_url(self) -> str:
        query_params = {
            "model_id": ELEVENLABS_DIRECT_STT_MODEL,
            "audio_format": f"pcm_{ELEVENLABS_DIRECT_STT_SAMPLE_RATE}",
            "commit_strategy": "vad",
            "vad_silence_threshold_secs": self.silence_seconds,
            "vad_threshold": 0.5,
            "min_speech_duration_ms": 100,
            "min_silence_duration_ms": 100,
            "keyterms": _safe_stt_keyterms(ELEVENLABS_DIRECT_STT_KEYTERMS),
        }
        if ELEVENLABS_DIRECT_STT_LANGUAGE_CODE:
            query_params["language_code"] = ELEVENLABS_DIRECT_STT_LANGUAGE_CODE
        query = urllib.parse.urlencode(query_params, doseq=True)
        return f"{self.base_url}/v1/speech-to-text/realtime?{query}"

    async def connect(self) -> bool:
        headers = {"xi-api-key": self.api_key} if self.api_key else {}
        bases = [self.base_url]
        default_base = self.REGION_URLS["default"]
        if default_base not in bases:
            bases.append(default_base)

        last_error = None
        for base_url in bases:
            self.base_url = base_url
            try:
                self.ws = await websockets.connect(
                    self.ws_url,
                    additional_headers=headers,
                    ping_interval=20,
                    ping_timeout=10,
                )
                self.connected = True
                elevenlabs_logger.info(
                    "Connected to ElevenLabs realtime STT "
                    f"base_url={base_url} "
                    f"model={ELEVENLABS_DIRECT_STT_MODEL} "
                    f"language_code={ELEVENLABS_DIRECT_STT_LANGUAGE_CODE or 'auto'} "
                    f"silence_seconds={self.silence_seconds}"
                )
                if self.call_logger:
                    self.call_logger.log_elevenlabs(
                        "Connected to realtime STT "
                        f"base_url={base_url} "
                        f"model={ELEVENLABS_DIRECT_STT_MODEL} "
                        f"silence_seconds={self.silence_seconds}"
                    )
                return True
            except Exception as exc:
                last_error = exc
                elevenlabs_logger.warning(
                    f"Realtime STT connection failed base_url={base_url}: {exc}"
                )

        elevenlabs_logger.error(f"Failed to connect to realtime STT: {last_error}")
        if self.call_logger:
            self.call_logger.log_elevenlabs(
                f"Failed to connect to realtime STT: {last_error}", "ERROR"
            )
        self.connected = False
        return False

    async def send_audio(self, audio_base64: str):
        if self.ws and self.connected:
            await self.ws.send(
                json.dumps(
                    {
                        "message_type": "input_audio_chunk",
                        "audio_base_64": audio_base64,
                    }
                )
            )

    async def close(self):
        self.connected = False
        if self.ws:
            await self.ws.close()
            self.ws = None


class ConversationBridge:
    def __init__(self, config: BridgeConfig, agent_id_override: Optional[str] = None):
        self.config = config
        self.elevenlabs_agent_id = agent_id_override or config.elevenlabs_agent_id
        self.elevenlabs: Optional[ElevenLabsClient] = None
        self.exotel_ws = None
        self.stream_sid: Optional[str] = None
        self.call_sid: Optional[str] = None
        self.metadata: Optional[StreamMetadata] = None
        self.active = False

        self.user_audio_buffer = AudioBuffer()
        self.agent_audio_buffer = AudioBuffer(chunk_size=config.chunk_size)

        self.outbound_sequence = 0
        self.outbound_chunk = 0

        self.pending_marks: Dict[str, Any] = {}
        self.mark_counter = 0

        self.loop: Optional[asyncio.AbstractEventLoop] = None

        self.start_time: float = 0

        self.bg_mixer: Optional[BackgroundSoundMixer] = None

        self.call_logger: Optional[CallLogger] = None

        self.elevenlabs_input_sample_rate = config.audio_sample_rate
        self.elevenlabs_output_sample_rate = config.audio_sample_rate
        self.user_resample_state = None
        self.agent_resample_state = None
        self.agent_playback_remainder = b""
        self.logged_user_resample = False
        self.logged_agent_resample = False
        self.last_user_transcript = ""
        self.last_safe_result = None
        self.bot1_controller = None
        self.direct_voice_active = False
        self.direct_reply_lock: Optional[asyncio.Lock] = None
        self.direct_reply_tasks = set()
        self.direct_audio_generation = 0
        self.direct_tts_in_progress = 0
        self.direct_tts_finished_at = 0.0
        self.last_stt_activity_at = 0.0
        self.silence_nudges_sent = 0
        self.direct_close_after_playback = False
        self.direct_tts_config: Dict[str, Any] = {}
        self.first_user_audio_at: float = 0.0
        self.first_user_audio_after_agent_at: float = 0.0
        self.first_user_audio_forwarded_to_elevenlabs_at: float = 0.0
        self.first_user_audio_forwarded_after_agent_at: float = 0.0
        self.first_agent_response_at: float = 0.0
        self.first_agent_audio_sent_at: float = 0.0
        self.first_user_transcript_at: float = 0.0
        self.first_client_tool_call_at: float = 0.0
        self.forwarded_user_audio_chunks: int = 0
        self.forwarded_user_audio_chunks_after_agent: int = 0
        self.turn_latency_counter: int = 0
        self.current_turn_latency: Dict[str, Any] = {}
        self.waiting_for_user_audio_logged = False
        self.waiting_for_user_transcript_logged = False
        self.closed_before_user_transcript_logged = False
        self.elevenlabs_close_code: Optional[int] = None
        self.elevenlabs_close_reason: str = ""
        self.exotel_close_reason: str = ""
        self.exotel_close_source: str = ""
        self.elevenlabs_session_closed_by_remote = False

    def _elapsed_ms(self) -> int:
        if not self.start_time:
            return 0
        return int((time.time() - self.start_time) * 1000)

    def _log_lifecycle(self, message: str, level: str = "INFO"):
        bridge_message = f"[LIFECYCLE] {message}"
        getattr(logger, level.lower(), logger.info)(bridge_message)
        if self.call_logger:
            self.call_logger.log_bridge(bridge_message, level)

    def _start_or_update_turn_audio(
        self, now: float, chunk: Any = None, timestamp: Any = None
    ):
        if (
            self.current_turn_latency.get("user_transcript_at")
            and not self.current_turn_latency.get("agent_audio_sent_at")
        ):
            return

        if (
            not self.current_turn_latency
            or self.current_turn_latency.get("agent_audio_sent_at")
        ):
            self.turn_latency_counter += 1
            self.current_turn_latency = {
                "turn_id": self.turn_latency_counter,
                "first_user_audio_at": now,
                "first_user_audio_elapsed_ms": self._elapsed_ms(),
                "first_user_audio_chunk": chunk,
                "first_user_audio_exotel_timestamp": timestamp,
            }

        self.current_turn_latency["last_user_audio_at"] = now
        self.current_turn_latency["last_user_audio_elapsed_ms"] = self._elapsed_ms()
        self.current_turn_latency["last_user_audio_chunk"] = chunk
        self.current_turn_latency["last_user_audio_exotel_timestamp"] = timestamp

    def _mark_turn_transcript(self, transcript: str):
        if not self.current_turn_latency:
            self.turn_latency_counter += 1
            self.current_turn_latency = {"turn_id": self.turn_latency_counter}
        if self.current_turn_latency.get("user_transcript_at"):
            return
        now = time.time()
        self.current_turn_latency["user_transcript_at"] = now
        self.current_turn_latency["user_transcript_elapsed_ms"] = self._elapsed_ms()
        self.current_turn_latency["user_transcript"] = transcript

    def _mark_turn_agent_response(self, response: str):
        if not self.current_turn_latency.get("user_transcript_at"):
            return
        if self.current_turn_latency.get("agent_response_at"):
            return
        now = time.time()
        self.current_turn_latency["agent_response_at"] = now
        self.current_turn_latency["agent_response_elapsed_ms"] = self._elapsed_ms()
        self.current_turn_latency["agent_response"] = response

    def _mark_turn_agent_audio_sent(self):
        if not self.current_turn_latency.get("agent_response_at"):
            return
        if self.current_turn_latency.get("agent_audio_sent_at"):
            return
        now = time.time()
        self.current_turn_latency["agent_audio_sent_at"] = now
        self.current_turn_latency["agent_audio_sent_elapsed_ms"] = self._elapsed_ms()
        self._log_turn_latency()

    def _delta_ms(self, newer_key: str, older_key: str) -> Optional[int]:
        newer = self.current_turn_latency.get(newer_key)
        older = self.current_turn_latency.get(older_key)
        if not newer or not older:
            return None
        return int((newer - older) * 1000)

    def _log_turn_latency(self):
        turn = self.current_turn_latency
        bot1_record_recent_exotel_call(self.call_sid, self.stream_sid)
        payload = {
            "event": "TURN_LATENCY",
            "call_sid": self.call_sid or "",
            "stream_sid": self.stream_sid or "",
            "turn_id": turn.get("turn_id"),
            "first_user_audio_at": iso_from_timestamp(
                turn.get("first_user_audio_at", 0.0)
            ),
            "last_user_audio_before_transcript_at": iso_from_timestamp(
                turn.get("last_user_audio_at", 0.0)
            ),
            "user_transcript_received_at": iso_from_timestamp(
                turn.get("user_transcript_at", 0.0)
            ),
            "elevenlabs_agent_response_at": iso_from_timestamp(
                turn.get("agent_response_at", 0.0)
            ),
            "first_agent_audio_sent_to_exotel_at": iso_from_timestamp(
                turn.get("agent_audio_sent_at", 0.0)
            ),
            "first_user_audio_elapsed_ms": turn.get("first_user_audio_elapsed_ms"),
            "last_user_audio_elapsed_ms": turn.get("last_user_audio_elapsed_ms"),
            "user_transcript_elapsed_ms": turn.get("user_transcript_elapsed_ms"),
            "agent_response_elapsed_ms": turn.get("agent_response_elapsed_ms"),
            "agent_audio_sent_elapsed_ms": turn.get("agent_audio_sent_elapsed_ms"),
            "stt_wait_ms": self._delta_ms(
                "user_transcript_at", "last_user_audio_at"
            ),
            "transcript_to_agent_response_ms": self._delta_ms(
                "agent_response_at", "user_transcript_at"
            ),
            "tts_first_audio_wait_ms": self._delta_ms(
                "agent_audio_sent_at", "agent_response_at"
            ),
            "total_first_audio_to_reply_audio_ms": self._delta_ms(
                "agent_audio_sent_at", "first_user_audio_at"
            ),
            "user_transcript": turn.get("user_transcript", ""),
            "agent_response": turn.get("agent_response", ""),
            "note": (
                "webhook/brain timings are logged separately in "
                "bot1_next_question_request/response"
            ),
        }
        message = f"TURN_LATENCY {json.dumps(payload, ensure_ascii=False)}"
        logger.info(message)
        if self.call_logger:
            self.call_logger.log_bridge(message)

    def _warn_closed_before_user_transcript(self, origin: str):
        if self.closed_before_user_transcript_logged:
            return
        if self.first_user_transcript_at:
            return

        warning_payload = {
            "warning": "CALL_CLOSED_BEFORE_USER_TRANSCRIPT",
            "call_sid": self.call_sid or "",
            "stream_sid": self.stream_sid or "",
            "origin": origin,
            "elapsed_ms": self._elapsed_ms(),
            "first_agent_response_ms": (
                int((self.first_agent_response_at - self.start_time) * 1000)
                if self.first_agent_response_at and self.start_time
                else None
            ),
            "first_agent_audio_sent_ms": (
                int((self.first_agent_audio_sent_at - self.start_time) * 1000)
                if self.first_agent_audio_sent_at and self.start_time
                else None
            ),
            "first_user_audio_ms": (
                int((self.first_user_audio_at - self.start_time) * 1000)
                if self.first_user_audio_at and self.start_time
                else None
            ),
            "first_user_audio_after_agent_ms": (
                int((self.first_user_audio_after_agent_at - self.start_time) * 1000)
                if self.first_user_audio_after_agent_at and self.start_time
                else None
            ),
            "first_user_audio_forwarded_to_elevenlabs_ms": (
                int(
                    (self.first_user_audio_forwarded_to_elevenlabs_at - self.start_time)
                    * 1000
                )
                if self.first_user_audio_forwarded_to_elevenlabs_at and self.start_time
                else None
            ),
            "first_user_audio_forwarded_after_agent_ms": (
                int(
                    (self.first_user_audio_forwarded_after_agent_at - self.start_time)
                    * 1000
                )
                if self.first_user_audio_forwarded_after_agent_at and self.start_time
                else None
            ),
            "forwarded_user_audio_chunks": self.forwarded_user_audio_chunks,
            "forwarded_user_audio_chunks_after_agent": self.forwarded_user_audio_chunks_after_agent,
            "elevenlabs_close_code": self.elevenlabs_close_code,
            "elevenlabs_close_reason": self.elevenlabs_close_reason,
            "exotel_close_source": self.exotel_close_source,
            "exotel_close_reason": self.exotel_close_reason,
        }
        logger.warning(json.dumps(warning_payload, ensure_ascii=False))
        if self.call_logger:
            self.call_logger.log_bridge(
                f"CALL_CLOSED_BEFORE_USER_TRANSCRIPT {json.dumps(warning_payload, ensure_ascii=False)}",
                "WARNING",
            )
        self.closed_before_user_transcript_logged = True

    def _elevenlabs_http_base_url(self) -> str:
        ws_base = ElevenLabsClient.REGION_URLS.get(
            self.config.elevenlabs_region,
            ElevenLabsClient.REGION_URLS["default"],
        )
        return ws_base.replace("wss://", "https://", 1)

    def _load_direct_tts_config_sync(self) -> Dict[str, Any]:
        preferred_base = self._elevenlabs_http_base_url()
        base_urls = [preferred_base]
        if "https://api.elevenlabs.io" not in base_urls:
            base_urls.append("https://api.elevenlabs.io")

        for base_url in base_urls:
            cache_key = f"{base_url}:{self.elevenlabs_agent_id}"
            with _elevenlabs_agent_tts_config_lock:
                cached = _elevenlabs_agent_tts_config_cache.get(cache_key)
            if cached:
                return deepcopy(cached)

            try:
                request_obj = urllib.request.Request(
                    f"{base_url}/v1/convai/agents/"
                    f"{urllib.parse.quote(self.elevenlabs_agent_id)}",
                    headers={"xi-api-key": self.config.elevenlabs_api_key},
                )
                with urllib.request.urlopen(request_obj, timeout=15) as response:
                    agent_data = json.load(response)
            except Exception:
                if base_url != base_urls[-1]:
                    continue
                raise

            tts_config = (
                agent_data.get("conversation_config", {}).get("tts", {}) or {}
            )
            config = {
                "voice_id": str(tts_config.get("voice_id") or "").strip(),
                "model_id": str(
                    tts_config.get("model_id")
                    or ELEVENLABS_DIRECT_TTS_FALLBACK_MODEL
                ).strip(),
                "stability": tts_config.get("stability"),
                "similarity_boost": tts_config.get("similarity_boost"),
                "style": tts_config.get("style"),
                "use_speaker_boost": tts_config.get("use_speaker_boost"),
                "speed": tts_config.get("speed"),
                "pronunciation_dictionary_locators": tts_config.get(
                    "pronunciation_dictionary_locators"
                )
                or [],
                "base_url": base_url,
            }
            if not config["voice_id"]:
                raise ValueError("ElevenLabs agent configuration has no TTS voice_id")
            with _elevenlabs_agent_tts_config_lock:
                _elevenlabs_agent_tts_config_cache[cache_key] = deepcopy(config)
            return config
        raise RuntimeError("Unable to load ElevenLabs direct TTS configuration")

    def _stream_direct_tts_sync(self, text: str, generation: int):
        config = self.direct_tts_config
        voice_id = config["voice_id"]
        output_rate = ELEVENLABS_DIRECT_STT_SAMPLE_RATE
        query = urllib.parse.urlencode(
            {
                "output_format": f"pcm_{output_rate}",
                "optimize_streaming_latency": 2,
            }
        )
        url = (
            f"{config.get('base_url') or self._elevenlabs_http_base_url()}"
            f"/v1/text-to-speech/"
            f"{urllib.parse.quote(voice_id)}/stream?{query}"
        )
        voice_settings = {
            key: config.get(key)
            for key in (
                "stability",
                "similarity_boost",
                "style",
                "use_speaker_boost",
                "speed",
            )
            if config.get(key) is not None
        }
        body: Dict[str, Any] = {
            "text": text,
            "model_id": config.get("model_id")
            or ELEVENLABS_DIRECT_TTS_FALLBACK_MODEL,
        }
        if voice_settings:
            body["voice_settings"] = voice_settings
        if config.get("pronunciation_dictionary_locators"):
            body["pronunciation_dictionary_locators"] = config[
                "pronunciation_dictionary_locators"
            ]

        request_obj = urllib.request.Request(
            url,
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
            headers={
                "xi-api-key": self.config.elevenlabs_api_key,
                "Content-Type": "application/json",
                "Accept": "application/octet-stream",
            },
            method="POST",
        )
        target_rate = (
            self.metadata.sample_rate
            if self.metadata and self.metadata.sample_rate
            else self.config.audio_sample_rate
        )
        resample_state = None
        source_remainder = b""
        output_bytes = 0
        first_chunk = True

        with urllib.request.urlopen(request_obj, timeout=30) as response:
            while self.active and generation == self.direct_audio_generation:
                chunk = response.read(4096)
                if not chunk:
                    break
                chunk = source_remainder + chunk
                complete_bytes = len(chunk) - (len(chunk) % BYTES_PER_SAMPLE)
                source_remainder = chunk[complete_bytes:]
                chunk = chunk[:complete_bytes]
                if not chunk:
                    continue
                converted, resample_state = resample_pcm16_mono(
                    chunk, output_rate, target_rate, resample_state
                )
                if converted:
                    if first_chunk:
                        first_chunk = False
                        self.current_turn_latency["tts_first_byte_at"] = time.time()
                        self.current_turn_latency[
                            "tts_first_byte_elapsed_ms"
                        ] = self._elapsed_ms()
                    output_bytes += len(converted)
                    self.agent_audio_buffer.put(converted)

        if generation != self.direct_audio_generation:
            return
        frame_bytes = int(
            target_rate * BYTES_PER_SAMPLE * EXOTEL_PLAYBACK_FRAME_DURATION_S
        )
        padding = (-output_bytes) % frame_bytes if frame_bytes else 0
        if padding:
            self.agent_audio_buffer.put(b"\x00" * padding)

    async def _speak_direct_text(self, text: str):
        if not text or not self.active:
            return
        tts_text = prepare_direct_tts_text(text)
        generation = self.direct_audio_generation
        self.direct_tts_in_progress += 1
        started_at = time.time()
        elevenlabs_logger.info(
            "DIRECT_TTS_REQUEST "
            f"text={json.dumps(tts_text, ensure_ascii=False)} "
            f"controller_text={json.dumps(text, ensure_ascii=False)} "
            f"voice_id={self.direct_tts_config.get('voice_id', '')} "
            f"model_id={self.direct_tts_config.get('model_id', '')}"
        )
        try:
            await asyncio.to_thread(
                self._stream_direct_tts_sync, tts_text, generation
            )
        except Exception as exc:
            elevenlabs_logger.error(f"DIRECT_TTS_ERROR {exc}")
            if self.call_logger:
                self.call_logger.log_elevenlabs(f"DIRECT_TTS_ERROR {exc}", "ERROR")
        finally:
            self.direct_tts_in_progress = max(
                0, self.direct_tts_in_progress - 1
            )
            self.direct_tts_finished_at = time.time()
            elevenlabs_logger.info(
                f"DIRECT_TTS_STREAM_COMPLETE elapsed_ms={int((time.time() - started_at) * 1000)}"
            )

    async def _process_direct_transcript(self, transcript: str):
        if not self.bot1_controller or not transcript.strip():
            return
        if self.direct_reply_lock is None:
            self.direct_reply_lock = asyncio.Lock()

        async with self.direct_reply_lock:
            if not self.active:
                return
            received_at = time.time()
            state_before = self.bot1_controller.current_state
            fields_before = deepcopy(self.bot1_controller.fields)
            state_result = self.bot1_controller.advance(transcript)
            controller_ms = int((time.time() - received_at) * 1000)
            base_spoken_reply = state_result.get("exact_next_question", "")
            unknown_resolution = await bot1_resolve_unknown_question(
                state_result,
                base_spoken_reply,
                transcript,
            )
            spoken_reply = unknown_resolution["reply"]
            response_state = bot1_state_with_unknown_resolution(
                state_result,
                unknown_resolution,
            )
            total_response_ms = int((time.time() - received_at) * 1000)
            safe_result = bot1_build_tool_response(
                call_id=self.stream_sid or self.call_sid or "",
                state_result=response_state,
                spoken_reply=spoken_reply,
                latency_ms=total_response_ms,
                fallback_reason=unknown_resolution.get("fallback_reason"),
                used_openai_api=unknown_resolution.get("used_openai_api", False),
                openai_model=unknown_resolution.get("openai_model", ""),
                openai_available=bot1_openai_available(),
            )
            safe_result.update(
                {
                    "response_path": "direct_stt_controller_tts",
                    "current_state_before": state_before,
                    "current_state_after": state_result.get("current_state", ""),
                    "captured_fields_before": fields_before,
                    "captured_fields_after": deepcopy(
                        state_result.get("captured_fields", {})
                    ),
                    "transcript_to_agent_response_ms": total_response_ms,
                }
            )
            self.last_safe_result = safe_result
            self._mark_turn_agent_response(spoken_reply)
            log_payload = {
                "event": "DIRECT_BOT1_RESPONSE",
                "call_sid": self.call_sid or "",
                "stream_sid": self.stream_sid or "",
                "user_transcript": transcript,
                "current_state_before": state_before,
                "current_state_after": state_result.get("current_state", ""),
                "captured_fields_before": fields_before,
                "captured_fields_after": state_result.get("captured_fields", {}),
                "spoken_reply": spoken_reply,
                "controller_ms": controller_ms,
                "answer_source": unknown_resolution.get("answer_source", ""),
                "faq_intent": state_result.get("faq_intent", ""),
                "faq_route_ms": state_result.get("faq_route_ms", 0),
                "llm_elapsed_ms": unknown_resolution.get("llm_elapsed_ms", 0),
                "llm_timeout": unknown_resolution.get("llm_timeout", False),
                "transcript_to_agent_response_ms": total_response_ms,
                "used_openai_api": unknown_resolution.get(
                    "used_openai_api", False
                ),
            }
            logger.info(json.dumps(log_payload, ensure_ascii=False))
            if self.call_logger:
                self.call_logger.log_bridge(
                    f"DIRECT_BOT1_RESPONSE {json.dumps(log_payload, ensure_ascii=False)}"
                )

            await self._speak_direct_text(spoken_reply)
            if safe_result.get("should_end_call"):
                self.direct_close_after_playback = True
                self._log_lifecycle(
                    "Direct Bot1 closeout queued; waiting for TTS playback to finish"
                )

    def start(self, exotel_ws, metadata: StreamMetadata):
        self.exotel_ws = exotel_ws
        self.stream_sid = metadata.stream_sid
        self.call_sid = metadata.call_sid
        self.metadata = metadata
        self.active = True
        self.start_time = time.time()
        bot1_record_recent_exotel_call(metadata.call_sid, metadata.stream_sid)

        self.call_logger = CallLogger(
            call_sid=metadata.call_sid, stream_sid=metadata.stream_sid
        )
        self.call_logger.log_exotel(f"Call started")
        self.call_logger.log_exotel(f"From: {metadata.from_number}")
        self.call_logger.log_exotel(f"To: {metadata.to_number}")
        self.call_logger.log_exotel(f"Account SID: {metadata.account_sid}")
        self.call_logger.log_exotel(
            f"Encoding: {metadata.encoding}, Sample Rate: {metadata.sample_rate}, Bit Rate: {metadata.bit_rate}"
        )
        if metadata.custom_parameters:
            self.call_logger.log_exotel(
                f"Custom Parameters: {json.dumps(metadata.custom_parameters)}"
            )

        if self.config.bot1_state_controller_enabled:
            if Bot1StateController is None:
                logger.error("BOT1 state controller enabled but module is unavailable")
                self.call_logger.log_bridge(
                    "BOT1 state controller enabled but module is unavailable", "ERROR"
                )
            else:
                params = metadata.custom_parameters or {}
                self.bot1_controller = Bot1StateController(
                    lead_id=params.get("lead_id") or metadata.call_sid or "",
                    agency_id=params.get("agency_id") or "",
                    client_id=params.get("client_id") or "",
                    conversation_id=metadata.stream_sid or "",
                    lead_name=(
                        params.get("name")
                        or params.get("lead_name")
                        or resolve_known_contact_name(metadata.from_number)
                        or ""
                    ),
                )
                self.call_logger.log_bridge(
                    f"BOT1 state controller enabled; tool={self.config.bot1_state_controller_tool_name}"
                )

        self.outbound_sequence = 0
        self.outbound_chunk = 0
        self.mark_counter = 0

        self.user_audio_buffer = AudioBuffer()
        self.agent_audio_buffer = AudioBuffer(chunk_size=self.config.chunk_size)

        self.bg_mixer = None
        if self.config.bg_sound_file and os.path.isfile(self.config.bg_sound_file):
            try:
                self.bg_mixer = BackgroundSoundMixer(
                    self.config.bg_sound_file,
                    self.config.bg_sound_volume,
                    metadata.sample_rate or self.config.audio_sample_rate,
                )
                logger.info(
                    f"Background sound loaded: {self.config.bg_sound_file} "
                    f"(volume={self.config.bg_sound_volume})"
                )
                if self.call_logger:
                    self.call_logger.log_bridge(
                        f"Background sound: {self.config.bg_sound_file} "
                        f"(volume={self.config.bg_sound_volume})"
                    )
            except Exception as e:
                logger.error(f"Failed to load background sound: {e}")
                if self.call_logger:
                    self.call_logger.log_bridge(
                        f"Failed to load background sound: {e}", "ERROR"
                    )

        self.elevenlabs_thread = threading.Thread(
            target=self._run_elevenlabs_client, daemon=True
        )
        self.elevenlabs_thread.start()

        self.playback_thread = threading.Thread(
            target=self._playback_agent_audio, daemon=True
        )
        self.playback_thread.start()

        logger.info(f"Bridge started for stream: {self.stream_sid}")
        self.call_logger.log_bridge(f"Bridge started for stream: {self.stream_sid}")
        self._log_lifecycle(
            f"Exotel WebSocket opened call_sid={self.call_sid or 'N/A'} stream_sid={self.stream_sid or 'N/A'}"
        )

    def _run_elevenlabs_client(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        try:
            self.loop.run_until_complete(self._elevenlabs_session())
        except Exception as e:
            logger.error(f"ElevenLabs session error: {e}")
        finally:
            self.loop.close()

    async def _elevenlabs_session(self):
        if (
            self.config.bot1_state_controller_enabled
            and self.config.bot1_direct_voice_enabled
            and self.bot1_controller
        ):
            direct_started = await self._direct_bot1_session()
            if direct_started:
                return
            self._log_lifecycle(
                "Direct Bot1 voice path unavailable; falling back to Conversational Agent",
                "WARNING",
            )

        await self._conversational_agent_session()

    async def _direct_silence_watchdog(self):
        """Never let the call sit in dead air. A live recording showed 34s of
        mutual silence after the STT dropped a caller turn — the caller finally
        said "Hello?". If neither side has produced audio for a while, RIVA
        checks in and re-asks the pending question; after repeated silence she
        closes warmly instead of leaving the lead hanging."""
        nudge_after = float(os.getenv("BOT1_SILENCE_NUDGE_SECONDS", "10"))
        max_nudges = int(os.getenv("BOT1_SILENCE_MAX_NUDGES", "2"))
        while self.active and self.direct_voice_active:
            try:
                await asyncio.sleep(1.0)
                if self.direct_tts_in_progress > 0:
                    continue
                if self.direct_reply_lock is not None and self.direct_reply_lock.locked():
                    continue
                controller = self.bot1_controller
                if controller is None:
                    continue
                if controller.fields.get("conversation_completed"):
                    return
                last_bot = self.direct_tts_finished_at or 0.0
                last_user = self.last_stt_activity_at or 0.0
                base = max(last_bot, last_user)
                if not base:
                    continue
                idle = time.time() - base
                if idle < nudge_after:
                    continue
                english = (
                    str(controller.fields.get("lead_language") or "english")
                    == "english"
                )
                pending = str(controller.exact_next_question or "").strip()
                if self.silence_nudges_sent >= max_nudges:
                    farewell = (
                        "It seems the line dropped. No problem — my team will "
                        "call you back shortly. You take care!"
                        if english
                        else "लगता है line कट गई है. कोई बात नहीं — हमारी team "
                        "आपको थोड़ी देर में दोबारा call करेगी. अपना ख़याल रखिए!"
                    )
                    self._log_lifecycle(
                        f"SILENCE_WATCHDOG closing after {self.silence_nudges_sent} nudges idle={idle:.1f}s"
                    )
                    async with self.direct_reply_lock:
                        await self._speak_direct_text(farewell)
                    self._close_exotel_stream("silence_timeout")
                    return
                self.silence_nudges_sent += 1
                attention = (
                    "Hello? Can you hear me okay? "
                    if english
                    else "हेलो? क्या आप मुझे सुन पा रहे हैं? "
                )
                nudge = (attention + pending).strip()
                self._log_lifecycle(
                    f"SILENCE_WATCHDOG nudge #{self.silence_nudges_sent} idle={idle:.1f}s"
                )
                async with self.direct_reply_lock:
                    await self._speak_direct_text(nudge)
            except asyncio.CancelledError:
                return
            except Exception as exc:
                elevenlabs_logger.warning(f"SILENCE_WATCHDOG error: {exc}")

    async def _direct_bot1_session(self) -> bool:
        logger.info("Starting direct Bot1 STT -> controller -> TTS session")
        self.elevenlabs = ElevenLabsRealtimeSTTClient(
            api_key=self.config.elevenlabs_api_key,
            region=self.config.elevenlabs_region,
            silence_seconds=self.config.bot1_direct_stt_silence_seconds,
            call_logger=self.call_logger,
        )
        if not await self.elevenlabs.connect():
            return False

        try:
            self.direct_tts_config = await asyncio.to_thread(
                self._load_direct_tts_config_sync
            )
        except Exception as exc:
            logger.error(f"Unable to load direct TTS configuration: {exc}")
            if self.call_logger:
                self.call_logger.log_bridge(
                    f"Unable to load direct TTS configuration: {exc}", "ERROR"
                )
            await self.elevenlabs.close()
            return False

        self.direct_voice_active = True
        self.direct_reply_lock = asyncio.Lock()
        self.elevenlabs_input_sample_rate = ELEVENLABS_DIRECT_STT_SAMPLE_RATE
        self.elevenlabs_output_sample_rate = ELEVENLABS_DIRECT_STT_SAMPLE_RATE
        self._log_lifecycle(
            "Direct voice path active: realtime STT -> Bot1 controller -> streaming TTS "
            f"voice_id={self.direct_tts_config['voice_id']} "
            f"model_id={self.direct_tts_config['model_id']}"
        )
        if self.call_logger:
            self.call_logger.log_bridge(
                "DIRECT_VOICE_PATH active; no ElevenLabs Agent LLM/tool passes"
            )

        send_task = asyncio.create_task(self._send_audio_to_elevenlabs())
        receive_task = asyncio.create_task(self._receive_from_realtime_stt())
        watchdog_task = asyncio.create_task(self._direct_silence_watchdog())

        initial_result = self.bot1_controller.response()
        initial_text = initial_result.get("exact_next_question", "")
        elevenlabs_logger.info(
            f"DIRECT_BOT1_GREETING {json.dumps(initial_text, ensure_ascii=False)}"
        )
        async with self.direct_reply_lock:
            await self._speak_direct_text(initial_text)

        results = await asyncio.gather(
            send_task,
            receive_task,
            return_exceptions=True,
        )
        watchdog_task.cancel()
        try:
            await watchdog_task
        except (asyncio.CancelledError, Exception):
            pass
        for result in results:
            if isinstance(result, Exception):
                self._log_lifecycle(
                    f"Direct voice task returned exception: {result}", "ERROR"
                )

        if self.direct_reply_tasks:
            await asyncio.gather(*list(self.direct_reply_tasks), return_exceptions=True)
        await self.elevenlabs.close()
        self._log_lifecycle("Direct Bot1 voice session ended")
        if self.active:
            self._close_exotel_stream("direct_voice_session_end")
        return True

    async def _receive_from_realtime_stt(self):
        elevenlabs_logger.info("Starting realtime STT receiver")
        while self.active and self.elevenlabs and self.elevenlabs.connected:
            try:
                if not self.elevenlabs.ws:
                    await asyncio.sleep(0.01)
                    continue
                message = await asyncio.wait_for(
                    self.elevenlabs.ws.recv(), timeout=0.1
                )
                data = json.loads(message)
                await self._handle_realtime_stt_message(data)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed as exc:
                if self.elevenlabs:
                    self.elevenlabs.connected = False
                self.elevenlabs_close_code = getattr(exc, "code", None)
                self.elevenlabs_close_reason = getattr(exc, "reason", "") or ""
                elevenlabs_logger.info(
                    "Realtime STT WebSocket closed "
                    f"code={self.elevenlabs_close_code} "
                    f"reason={self.elevenlabs_close_reason or 'N/A'}"
                )
                break
            except json.JSONDecodeError as exc:
                elevenlabs_logger.error(f"Realtime STT JSON error: {exc}")
            except Exception as exc:
                elevenlabs_logger.error(f"Realtime STT receive error: {exc}")
                await asyncio.sleep(0.1)
        elevenlabs_logger.info("Realtime STT receiver stopped")

    async def _handle_realtime_stt_message(self, data: Dict[str, Any]):
        message_type = data.get("message_type") or data.get("type") or ""
        if message_type == "session_started":
            elevenlabs_logger.info(
                f"Realtime STT session started id={data.get('session_id', '')}"
            )
            return
        if message_type == "partial_transcript":
            # Partials mean the caller is mid-speech: they keep the silence
            # watchdog quiet so a slow talker is never interrupted.
            self.last_stt_activity_at = time.time()
            elevenlabs_logger.debug(
                f"Realtime STT partial={json.dumps(data.get('text', ''), ensure_ascii=False)}"
            )
            return
        if message_type == "committed_transcript":
            self.last_stt_activity_at = time.time()
            transcript = str(data.get("text") or "").strip()
            elevenlabs_logger.info(
                f"Realtime STT committed={json.dumps(transcript, ensure_ascii=False)}"
            )
            if not transcript or transcript == "...":
                return
            if self.direct_tts_in_progress > 0 and not is_substantive_interruption(transcript):
                # RIVA is mid-sentence and the mic picked up a stray fragment —
                # background voices, a TV, a "hmm". Cutting her off and treating
                # it as the caller's answer derails the call. Only a substantive
                # interruption (a real sentence, digits, or an explicit
                # stop/wait/hello) is allowed to barge in.
                elevenlabs_logger.info(
                    f"BARGE_NOISE_IGNORED during_tts={json.dumps(transcript, ensure_ascii=False)}"
                )
                if self.call_logger:
                    self.call_logger.log_bridge(
                        f"BARGE_NOISE_IGNORED {transcript[:60]}"
                    )
                return
            self.last_user_transcript = transcript
            self.silence_nudges_sent = 0
            self.direct_audio_generation += 1
            if not self.first_user_transcript_at:
                self.first_user_transcript_at = time.time()
                self._log_lifecycle(
                    f"First user transcript received at {self._elapsed_ms()}ms"
                )
            self._mark_turn_transcript(transcript)
            if self.call_logger:
                self.call_logger.log_transcript("USER", transcript)
            self.agent_audio_buffer.clear()
            self.agent_playback_remainder = b""
            self._send_clear_to_exotel()
            task = asyncio.create_task(self._process_direct_transcript(transcript))
            self.direct_reply_tasks.add(task)
            task.add_done_callback(self.direct_reply_tasks.discard)
            return
        if message_type in {"error", "auth_error", "quota_exceeded"}:
            elevenlabs_logger.error(
                f"Realtime STT error: {json.dumps(data, ensure_ascii=False)}"
            )
            return
        elevenlabs_logger.debug(
            f"Realtime STT unhandled message: {json.dumps(data, ensure_ascii=False)}"
        )

    async def _conversational_agent_session(self):
        logger.info("Starting ElevenLabs session...")
        if self.call_logger:
            self.call_logger.log_bridge("Starting ElevenLabs session...")

        self.elevenlabs = ElevenLabsClient(
            agent_id=self.elevenlabs_agent_id,
            api_key=self.config.elevenlabs_api_key,
            region=self.config.elevenlabs_region,
            call_logger=self.call_logger,
        )

        if not await self.elevenlabs.connect():
            logger.error("Failed to establish ElevenLabs connection")
            if self.call_logger:
                self.call_logger.log_bridge(
                    "Failed to establish ElevenLabs connection", "ERROR"
                )
            return

        self._log_lifecycle(
            f"ElevenLabs connected conversation_agent_id={self.elevenlabs_agent_id}"
        )

        # Pass caller info to ElevenLabs agent as dynamic variables
        # These can be used in the agent's prompt with {{caller_number}}, {{called_number}}, etc.
        conversation_initiation_data = None
        if self.metadata:
            dynamic_vars = {
                "caller_number": self.metadata.from_number or "",
                "called_number": self.metadata.to_number or "",
                "call_sid": self.metadata.call_sid or "",
                # Add defaults for any agent-required dynamic variables
                "name": "",  # Can be overridden via custom_parameters
                "recent_history": "",  # Can be overridden via custom_parameters
            }
            # Add any custom parameters from Exotel as dynamic variables too
            if self.metadata.custom_parameters:
                dynamic_vars.update(self.metadata.custom_parameters)

            # Format per ElevenLabs docs: dynamic_variables at top level
            conversation_initiation_data = {
                "dynamic_variables": dynamic_vars,
                # Optional: Add conversation_config_override here if needed
                # "conversation_config_override": {
                #     "agent": {
                #         "first_message": "Hello! I see you're calling from {{caller_number}}.",
                #         "language": "en"
                #     }
                # }
            }
            logger.info(f"Passing dynamic variables to agent: {dynamic_vars}")
            if self.call_logger:
                self.call_logger.log_bridge(
                    f"Dynamic variables: {json.dumps(dynamic_vars)}"
                )

        await self.elevenlabs.send_conversation_config(conversation_initiation_data)

        logger.info("ElevenLabs session active - starting audio streams")
        if self.call_logger:
            self.call_logger.log_bridge(
                "ElevenLabs session active - starting audio streams"
            )
        if not self.waiting_for_user_audio_logged:
            self._log_lifecycle("Waiting for user audio from Exotel")
            self.waiting_for_user_audio_logged = True

        session_results = await asyncio.gather(
            self._send_audio_to_elevenlabs(),
            self._receive_from_elevenlabs(),
            return_exceptions=True,
        )

        for result in session_results:
            if isinstance(result, Exception):
                self._log_lifecycle(
                    f"Session task returned exception: {result}", "ERROR"
                )

        logger.info("ElevenLabs session ended")
        if self.call_logger:
            self.call_logger.log_bridge("ElevenLabs session ended")
        self._log_lifecycle(
            "ElevenLabs session ended "
            f"remote_closed={self.elevenlabs_session_closed_by_remote} "
            f"close_code={self.elevenlabs_close_code} "
            f"close_reason={self.elevenlabs_close_reason or 'N/A'}"
        )
        self._warn_closed_before_user_transcript("elevenlabs_session_end")

        # Close Exotel WebSocket to trigger transfer flow
        # When we close, Exotel will proceed to the next applet (Connect)
        self._close_exotel_stream("elevenlabs_session_end")

    async def _send_audio_to_elevenlabs(self):
        """Send caller audio to ElevenLabs after any required resampling."""
        elevenlabs_logger.info(
            "Starting caller audio stream (Exotel -> ElevenLabs)"
        )
        chunks_sent = 0

        while self.active and self.elevenlabs and self.elevenlabs.connected:
            audio_base64 = self.user_audio_buffer.get_nowait()

            if audio_base64:
                await self.elevenlabs.send_audio(audio_base64)
                chunks_sent += 1
                self.forwarded_user_audio_chunks = chunks_sent

                if not self.first_user_audio_forwarded_to_elevenlabs_at:
                    self.first_user_audio_forwarded_to_elevenlabs_at = time.time()
                    self._log_lifecycle(
                        "First caller audio forwarded to ElevenLabs "
                        f"at {self._elapsed_ms()}ms"
                    )

                if (
                    self.first_agent_audio_sent_at
                    and not self.first_user_audio_forwarded_after_agent_at
                ):
                    self.first_user_audio_forwarded_after_agent_at = time.time()
                    self.forwarded_user_audio_chunks_after_agent = 1
                    self._log_lifecycle(
                        "First caller audio forwarded to ElevenLabs after agent greeting "
                        f"at {self._elapsed_ms()}ms"
                    )
                elif self.first_agent_audio_sent_at:
                    self.forwarded_user_audio_chunks_after_agent += 1

                if chunks_sent == 1:
                    elevenlabs_logger.info(
                        ">>> SEND - First caller audio chunk sent to ElevenLabs"
                    )
                await asyncio.sleep(0)
                continue

            await asyncio.sleep(0.01)

        elevenlabs_logger.info(f"Audio passthrough stopped (sent {chunks_sent} chunks)")
        if self.call_logger:
            self.call_logger.log_bridge(
                f"[LIFECYCLE] Caller audio passthrough stopped after {chunks_sent} chunks"
            )

    async def _receive_from_elevenlabs(self):
        elevenlabs_logger.info("Starting receiver thread (ElevenLabs -> Bridge)")
        messages_received = 0

        while self.active and self.elevenlabs and self.elevenlabs.connected:
            try:
                if self.elevenlabs.ws:
                    message = await asyncio.wait_for(
                        self.elevenlabs.ws.recv(), timeout=0.1
                    )
                    messages_received += 1
                    data = json.loads(message)
                    await self._handle_elevenlabs_message(data)
            except asyncio.TimeoutError:
                continue
            except websockets.ConnectionClosed as exc:
                self.elevenlabs_session_closed_by_remote = True
                self.elevenlabs_close_code = getattr(exc, "code", None)
                self.elevenlabs_close_reason = getattr(exc, "reason", "") or ""
                if self.elevenlabs:
                    self.elevenlabs.connected = False
                elevenlabs_logger.info(
                    "ElevenLabs WebSocket connection closed "
                    f"(code={self.elevenlabs_close_code}, reason={self.elevenlabs_close_reason or 'N/A'})"
                )
                if self.call_logger:
                    self.call_logger.log_elevenlabs(
                        "WebSocket connection closed "
                        f"(code={self.elevenlabs_close_code}, reason={self.elevenlabs_close_reason or 'N/A'})"
                    )
                break
            except json.JSONDecodeError as e:
                elevenlabs_logger.error(f"JSON decode error: {e}")
            except Exception as e:
                elevenlabs_logger.error(f"Error receiving from ElevenLabs: {e}")
                await asyncio.sleep(0.1)

        elevenlabs_logger.info(
            f"Receiver stopped (received {messages_received} messages)"
        )

    async def _handle_elevenlabs_message(self, data: dict):
        msg_type = data.get("type")

        if msg_type != "audio":
            elevenlabs_logger.info(f"<<< RECV [{msg_type}]")
        else:
            elevenlabs_logger.debug(f"<<< RECV [{msg_type}]")

        if msg_type == "conversation_initiation_metadata":
            event = data.get("conversation_initiation_metadata_event", {})
            self.elevenlabs.conversation_id = event.get("conversation_id")
            self.elevenlabs.audio_format_out = event.get("agent_output_audio_format")
            self.elevenlabs.audio_format_in = event.get("user_input_audio_format")
            self.elevenlabs_output_sample_rate = parse_pcm_sample_rate(
                self.elevenlabs.audio_format_out, self.config.audio_sample_rate
            )
            self.elevenlabs_input_sample_rate = parse_pcm_sample_rate(
                self.elevenlabs.audio_format_in, self.config.audio_sample_rate
            )
            elevenlabs_logger.info(
                f"    Conversation ID: {self.elevenlabs.conversation_id}"
            )
            elevenlabs_logger.info(
                f"    Agent Output Audio Format: {self.elevenlabs.audio_format_out}"
            )
            elevenlabs_logger.info(
                f"    User Input Audio Format: {self.elevenlabs.audio_format_in}"
            )
            exotel_rate = (
                self.metadata.sample_rate
                if self.metadata and self.metadata.sample_rate
                else self.config.audio_sample_rate
            )
            elevenlabs_logger.info(
                f"    Resampling path: Exotel {exotel_rate}Hz -> "
                f"ElevenLabs {self.elevenlabs_input_sample_rate}Hz -> "
                f"Exotel {exotel_rate}Hz"
            )
            elevenlabs_logger.debug(f"    Full event: {json.dumps(event, indent=2)}")
            if self.call_logger:
                self.call_logger.log_elevenlabs(
                    f"Conversation ID: {self.elevenlabs.conversation_id}"
                )
                self.call_logger.log_elevenlabs(
                    f"Audio Format - Out: {self.elevenlabs.audio_format_out}, In: {self.elevenlabs.audio_format_in}"
                )
                self.call_logger.log_bridge(
                    f"Resampling path: Exotel {exotel_rate}Hz -> "
                    f"ElevenLabs {self.elevenlabs_input_sample_rate}Hz -> "
                    f"Exotel {exotel_rate}Hz"
                )

        elif msg_type == "audio":
            audio_event = data.get("audio_event", {})
            audio_base64 = audio_event.get("audio_base_64")
            event_id = audio_event.get("event_id")
            if audio_base64:
                elevenlabs_logger.debug(
                    f"    Audio chunk received (event_id: {event_id}, {len(audio_base64)} b64 chars)"
                )
                source_rate = self.elevenlabs_output_sample_rate
                target_rate = (
                    self.metadata.sample_rate
                    if self.metadata and self.metadata.sample_rate
                    else self.config.audio_sample_rate
                )
                try:
                    agent_pcm = base64.b64decode(audio_base64)
                    agent_pcm, self.agent_resample_state = resample_pcm16_mono(
                        agent_pcm,
                        source_rate,
                        target_rate,
                        self.agent_resample_state,
                    )
                    if source_rate != target_rate and not self.logged_agent_resample:
                        elevenlabs_logger.info(
                            f"Resampling agent audio {source_rate}Hz -> {target_rate}Hz"
                        )
                        self.logged_agent_resample = True
                    self.agent_audio_buffer.put(agent_pcm)
                except Exception as e:
                    elevenlabs_logger.error(f"Error converting agent audio: {e}")

        elif msg_type == "agent_response":
            event = data.get("agent_response_event", {})
            response = event.get("agent_response", "")
            self._mark_turn_agent_response(response)
            if not self.first_agent_response_at:
                self.first_agent_response_at = time.time()
                self._log_lifecycle(
                    f"First agent response received at {self._elapsed_ms()}ms"
                )
                if not self.waiting_for_user_transcript_logged:
                    self._log_lifecycle(
                        "Waiting for user transcript after first agent response"
                    )
                    self.waiting_for_user_transcript_logged = True
            elevenlabs_logger.info(f'    Agent says: "{response}"')
            if self.call_logger:
                self.call_logger.log_transcript("AGENT", response)

        elif msg_type == "user_transcript":
            event = data.get("user_transcription_event", {})
            transcript = event.get("user_transcript", "")
            self.last_user_transcript = transcript or self.last_user_transcript
            if transcript and transcript.strip() and transcript.strip() != "...":
                if not self.first_user_transcript_at:
                    self.first_user_transcript_at = time.time()
                    self._log_lifecycle(
                        f"First user transcript received at {self._elapsed_ms()}ms"
                    )
                self._mark_turn_transcript(transcript)
            elevenlabs_logger.info(f'    User said: "{transcript}"')
            if transcript and transcript.strip() and transcript.strip() != "...":
                # Drop any stale TTS that may still be queued locally. This keeps
                # the next agent reply from playing behind older audio.
                self.agent_audio_buffer.clear()
                self.agent_playback_remainder = b""
                self._send_clear_to_exotel()
            if self.call_logger:
                self.call_logger.log_transcript("USER", transcript)

        elif msg_type == "ping":
            ping_event = data.get("ping_event", {})
            event_id = ping_event.get("event_id")
            ping_ms = ping_event.get("ping_ms")
            elevenlabs_logger.debug(
                f"    Ping received (event_id: {event_id}, ping_ms: {ping_ms})"
            )
            if event_id is not None:
                await self.elevenlabs.send_pong(event_id)

        elif msg_type == "interruption":
            event = data.get("interruption_event", {})
            event_id = event.get("event_id")
            elevenlabs_logger.info(f"    User interrupted agent (event_id: {event_id})")
            if self.call_logger:
                self.call_logger.log_elevenlabs("User interrupted agent")
            self.agent_audio_buffer.clear()
            self._send_clear_to_exotel()

        elif msg_type == "agent_response_correction":
            event = data.get("agent_response_correction_event", {})
            original = event.get("original_agent_response", "")
            corrected = event.get("corrected_agent_response", "")
            elevenlabs_logger.info(f"    Agent correction:")
            elevenlabs_logger.info(f'       Original: "{original}"')
            elevenlabs_logger.info(f'       Corrected: "{corrected}"')

        elif msg_type == "client_tool_call":
            tool_call = data.get("client_tool_call", {})
            tool_name = tool_call.get("tool_name")
            tool_call_id = tool_call.get("tool_call_id")
            parameters = tool_call.get("parameters", {})
            if not self.first_client_tool_call_at:
                self.first_client_tool_call_at = time.time()
                self._log_lifecycle(
                    f"First client tool call received at {self._elapsed_ms()}ms tool={tool_name}"
                )
            elevenlabs_logger.info(f"    Tool call: {tool_name}")
            elevenlabs_logger.info(f"       Call ID: {tool_call_id}")
            elevenlabs_logger.info(f"       Parameters: {json.dumps(parameters)}")
            await self._handle_client_tool_call(tool_name, tool_call_id, parameters)

        elif msg_type == "vad_score":
            event = data.get("vad_score_event", {})
            vad_score = event.get("vad_score")
            elevenlabs_logger.debug(f"    VAD score: {vad_score}")

        elif msg_type == "internal_tentative_agent_response":
            event = data.get("tentative_agent_response_internal_event", {})
            tentative = event.get("tentative_agent_response", "")
            elevenlabs_logger.debug(f'    Tentative response: "{tentative}"')

        elif msg_type == "contextual_update":
            text = data.get("text", "")
            elevenlabs_logger.info(f'    Contextual update: "{text}"')

        else:
            elevenlabs_logger.warning(f"    Unhandled message type: {msg_type}")
            elevenlabs_logger.debug(f"    Full data: {json.dumps(data, indent=2)}")

    async def _handle_client_tool_call(
        self, tool_name: str, tool_call_id: str, parameters: Dict[str, Any]
    ):
        """Handle ElevenLabs client tools without touching the audio stream."""
        received_at = time.time()
        received_at_iso = iso_from_timestamp(received_at)
        if (
            not self.config.bot1_state_controller_enabled
            or tool_name != self.config.bot1_state_controller_tool_name
        ):
            return

        if not self.elevenlabs or not tool_call_id:
            return

        if not self.bot1_controller:
            result = {
                "error": "bot1_state_controller_not_available",
                "exact_next_question": "",
                "scheduling_allowed": False,
            }
            await self.elevenlabs.send_client_tool_result(
                tool_call_id, result, is_error=True
            )
            return

        user_text = (
            parameters.get("user_transcript")
            or parameters.get("transcript")
            or parameters.get("user_text")
            or self.last_user_transcript
            or ""
        )
        elevenlabs_logger.info(
            "    CLIENT_TOOL_CALL_RECEIVED "
            f"timestamp={received_at_iso} tool={tool_name} "
            f"tool_call_id={tool_call_id} user_transcript={json.dumps(user_text, ensure_ascii=False)}"
        )
        if self.call_logger:
            self.call_logger.log_bridge(
                "CLIENT_TOOL_CALL_RECEIVED "
                f"timestamp={received_at_iso} tool={tool_name} "
                f"user_transcript={json.dumps(user_text, ensure_ascii=False)}"
            )

        if user_text:
            result = self.bot1_controller.advance(user_text)
        else:
            result = self.bot1_controller.response()

        controller_latency_ms = int((time.time() - received_at) * 1000)
        base_spoken_reply = result.get("exact_next_question", "")
        safe_result = bot1_build_tool_response(
            call_id=self.stream_sid or self.call_sid or "",
            state_result=result,
            spoken_reply=base_spoken_reply,
            latency_ms=controller_latency_ms,
            used_openai_api=False,
            openai_model="",
            openai_available=False,
        )
        safe_result["client_tool_received_at"] = received_at_iso
        safe_result["client_tool_result_sent_at"] = iso_from_timestamp(time.time())
        self.last_safe_result = safe_result
        safe_result["client_tool_ms"] = controller_latency_ms
        safe_result["deterministic_base_reply"] = base_spoken_reply
        elevenlabs_logger.info(
            f"    BOT1 controller state={safe_result['current_state']} "
            f"missing={safe_result['missing_required_field']} "
            f"scheduling_allowed={safe_result['scheduling_allowed']} "
            f"client_tool_ms={safe_result['client_tool_ms']} "
            f"used_openai_api={safe_result['used_openai_api']}"
        )
        elevenlabs_logger.info(
            "    CLIENT_TOOL_RESULT_READY "
            f"timestamp={safe_result['client_tool_result_sent_at']} "
            f"tool={tool_name} tool_call_id={tool_call_id} "
            f"spoken_reply={json.dumps(safe_result['spoken_reply'], ensure_ascii=False)} "
            f"latency_ms={safe_result['latency_ms']}"
        )
        if self.call_logger:
            self.call_logger.log_bridge(
                "CLIENT_TOOL_RESULT_READY "
                f"timestamp={safe_result['client_tool_result_sent_at']} "
                f"tool={tool_name} "
                f"client_tool_ms={safe_result['client_tool_ms']} "
                f"spoken_reply={json.dumps(safe_result['spoken_reply'], ensure_ascii=False)}"
            )
        # ── Send ONLY spoken_reply + should_end_call to ElevenLabs ──────────
        # If we send the full result (current_state, missing_required_field etc.)
        # the LLM reads those fields and generates its OWN question instead of
        # speaking spoken_reply verbatim. Stripping them forces verbatim output.
        elevenlabs_result = {
            "spoken_reply": safe_result["spoken_reply"],
            "should_end_call": safe_result["should_end_call"],
        }
        await self.elevenlabs.send_client_tool_result(tool_call_id, elevenlabs_result)

    def _send_clear_to_exotel(self):
        if self.exotel_ws and self.active:
            try:
                message = json.dumps({"event": "clear", "stream_sid": self.stream_sid})
                self.exotel_ws.send(message)
                exotel_logger.info(f">>> SEND [clear] - Clearing pending audio")
            except Exception as e:
                exotel_logger.error(f"Error sending clear to Exotel: {e}")

    def _close_exotel_stream(self, reason: str = "bridge_requested_close"):
        """Close the Exotel WebSocket to signal end of stream.

        This triggers Exotel to proceed to the next applet in the flow,
        which should be the Connect applet for call transfer.
        """
        if self.exotel_ws:
            try:
                self.exotel_close_source = "bridge"
                self.exotel_close_reason = reason
                exotel_logger.info(">>> Closing Exotel WebSocket (AI ended call)")
                exotel_logger.info(
                    ">>> This will trigger Exotel to proceed to Connect applet"
                )
                self._log_lifecycle(
                    f"Closing Exotel WebSocket reason={reason} elapsed_ms={self._elapsed_ms()}"
                )
                self.active = False
                # Flask-Sock uses .close() without .closed attribute
                self.exotel_ws.close()
            except Exception as e:
                exotel_logger.error(f"Error closing Exotel WebSocket: {e}")

    def _send_mark_to_exotel(self, mark_name: str):
        if self.exotel_ws and self.active:
            self.outbound_sequence += 1
            try:
                message = json.dumps(
                    {
                        "event": "mark",
                        "sequence_number": self.outbound_sequence,
                        "stream_sid": self.stream_sid,
                        "mark": {"name": mark_name},
                    }
                )
                self.exotel_ws.send(message)
                exotel_logger.debug(f">>> SEND [mark] - name: {mark_name}")
            except Exception as e:
                exotel_logger.error(f"Error sending mark to Exotel: {e}")

    def _send_media_to_exotel(self, payload_base64: str):
        """Send a media event to the Exotel WebSocket."""
        elapsed_ms = int((time.time() - self.start_time) * 1000)
        self.outbound_sequence += 1
        if not self.first_agent_audio_sent_at:
            self.first_agent_audio_sent_at = time.time()
            self._log_lifecycle(
                f"First agent audio sent back to Exotel at {elapsed_ms}ms"
            )
        self._mark_turn_agent_audio_sent()

        message = json.dumps(
            {
                "event": "media",
                "streamSid": self.stream_sid,
                "media": {
                    "payload": payload_base64,
                    "timestamp": str(elapsed_ms),
                    "sequenceNumber": str(self.outbound_sequence),
                },
            }
        )
        self.exotel_ws.send(message)

    def _playback_agent_audio(self):
        """Stream audio to Exotel in small telephony-friendly frames."""
        exotel_logger.info(
            "Starting agent audio playback (with background sound mixing)"
        )

        playback_sample_rate = (
            self.metadata.sample_rate
            if self.metadata and self.metadata.sample_rate
            else self.config.audio_sample_rate
        )
        BYTES_PER_SECOND = playback_sample_rate * BYTES_PER_SAMPLE
        # Keep telephony frames short to avoid audible gaps while preserving clock sync.
        BG_CHUNK_DURATION_S = EXOTEL_PLAYBACK_FRAME_DURATION_S
        BG_CHUNK_BYTES = int(BYTES_PER_SECOND * BG_CHUNK_DURATION_S)
        FRAME_BYTES = BG_CHUNK_BYTES - (BG_CHUNK_BYTES % BYTES_PER_SAMPLE)
        exotel_logger.info(
            f"Playback pacing: {playback_sample_rate}Hz, {BYTES_PER_SECOND} bytes/sec, frame_duration={BG_CHUNK_DURATION_S}s"
        )

        # Use a shorter poll timeout when background sound is active so we
        # keep sending ambient audio even while the agent is silent.
        poll_timeout = BG_CHUNK_DURATION_S if self.bg_mixer else 0.1

        # Track pacing start to prevent cumulative delay drift
        burst_start: Optional[float] = None
        sent_duration = 0.0

        while self.active and self.exotel_ws:
            agent_pcm_bytes = self.agent_audio_buffer.get(timeout=poll_timeout)

            if agent_pcm_bytes:
                try:
                    # agent_pcm_bytes contains raw PCM bytes, avoiding double base64 conversion
                    agent_bytes = self.agent_playback_remainder + agent_pcm_bytes

                    full_frame_bytes = len(agent_bytes) - (len(agent_bytes) % FRAME_BYTES)
                    if full_frame_bytes <= 0:
                        self.agent_playback_remainder = agent_bytes
                        continue

                    self.agent_playback_remainder = agent_bytes[full_frame_bytes:]
                    frames = agent_bytes[:full_frame_bytes]

                    # Initialize pacing clock at the start of a new audio stream segment
                    if burst_start is None:
                        burst_start = time.time()
                        sent_duration = 0.0

                    for offset in range(0, len(frames), FRAME_BYTES):
                        if not self.active:
                            break

                        frame = frames[offset : offset + FRAME_BYTES]
                        if self.bg_mixer:
                            bg_bytes = self.bg_mixer.get_chunk(len(frame))
                            frame = mix_audio(frame, bg_bytes, self.bg_mixer.volume)

                        self.outbound_chunk += 1
                        frame_base64 = base64.b64encode(frame).decode()
                        self._send_media_to_exotel(frame_base64)

                        if self.outbound_chunk <= 5 or self.outbound_chunk % 100 == 0:
                            exotel_logger.info(
                                f">>> SEND [media] chunk={self.outbound_chunk}, "
                                f"{len(frame_base64)} b64 chars"
                            )

                        # Accumulate sent audio duration
                        sent_duration += BG_CHUNK_DURATION_S

                        # Clock-synchronized pacing to prevent accumulative drift under GIL / network write block
                        target_time = burst_start + sent_duration
                        sleep_time = target_time - time.time()
                        if sleep_time > 0:
                            time.sleep(sleep_time)

                except Exception as e:
                    exotel_logger.error(f"Error sending audio to Exotel: {e}")

            else:
                # Reset pacing clock when the playback buffer runs dry
                burst_start = None
                sent_duration = 0.0

                if (
                    self.direct_close_after_playback
                    and not self.direct_tts_in_progress
                    and self.direct_tts_finished_at
                    and time.time() - self.direct_tts_finished_at >= 0.15
                ):
                    self._close_exotel_stream("direct_bot1_closeout_complete")
                    break

                if self.bg_mixer and self.bg_mixer.enabled and self.bg_mixer.volume > 0:
                    # Agent is silent -- keep the ambient sound playing
                    try:
                        bg_bytes = self.bg_mixer.get_chunk(BG_CHUNK_BYTES)
                        # Apply volume (bg_bytes is raw PCM, scale each sample)
                        samples = array.array("h")
                        samples.frombytes(bg_bytes)
                        vol = self.bg_mixer.volume
                        scaled = array.array(
                            "h",
                            [max(-32768, min(32767, int(s * vol))) for s in samples],
                        )
                        bg_base64 = base64.b64encode(scaled.tobytes()).decode()
                        self._send_media_to_exotel(bg_base64)
                    except Exception as e:
                        exotel_logger.error(f"Error sending background audio: {e}")

        exotel_logger.info(
            f"Agent audio playback stopped (sent {self.outbound_chunk} chunks)"
        )

    def process_exotel_audio(
        self, payload: str, chunk: int = None, timestamp: str = None
    ):
        """Convert caller audio to the sample rate ElevenLabs expects."""
        if self.active and payload:
            now = time.time()
            self._start_or_update_turn_audio(now, chunk=chunk, timestamp=timestamp)
            if not self.first_user_audio_at:
                self.first_user_audio_at = now
                self._log_lifecycle(
                    f"First user audio received from Exotel at {self._elapsed_ms()}ms"
                )
            if self.first_agent_audio_sent_at and not self.first_user_audio_after_agent_at:
                self.first_user_audio_after_agent_at = now
                self._log_lifecycle(
                    "First caller audio received from Exotel after agent greeting "
                    f"at {self._elapsed_ms()}ms"
                )
            source_rate = (
                self.metadata.sample_rate
                if self.metadata and self.metadata.sample_rate
                else self.config.audio_sample_rate
            )
            target_rate = self.elevenlabs_input_sample_rate or self.config.audio_sample_rate

            try:
                caller_pcm = base64.b64decode(payload)
                caller_pcm, self.user_resample_state = resample_pcm16_mono(
                    caller_pcm,
                    source_rate,
                    target_rate,
                    self.user_resample_state,
                )
                if source_rate != target_rate and not self.logged_user_resample:
                    exotel_logger.info(
                        f"Resampling caller audio {source_rate}Hz -> {target_rate}Hz"
                    )
                    self.logged_user_resample = True
                self.user_audio_buffer.put(base64.b64encode(caller_pcm).decode())
            except Exception as e:
                exotel_logger.error(f"Error converting caller audio: {e}")

    def process_dtmf(self, digit: str, duration: int = None):
        exotel_logger.info(f"    DTMF digit: {digit} (duration: {duration}ms)")
        if self.call_logger:
            self.call_logger.log_exotel(f"DTMF digit: {digit} (duration: {duration}ms)")

    def handle_exotel_mark(self, mark_name: str):
        exotel_logger.info(f"    Mark completed: {mark_name}")
        if mark_name in self.pending_marks:
            del self.pending_marks[mark_name]

    def stop(self):
        logger.info(f"Stopping bridge for stream: {self.stream_sid}")
        bot1_clear_recent_exotel_call(self.call_sid, self.stream_sid)
        if self.call_logger:
            self.call_logger.log_bridge(
                f"Stopping bridge for stream: {self.stream_sid}"
            )
        self._warn_closed_before_user_transcript(
            self.exotel_close_reason or "bridge_stop"
        )
        self._log_lifecycle(
            "Bridge stop summary "
            f"duration_ms={self._elapsed_ms()} "
            f"first_agent_response_ms="
            f"{int((self.first_agent_response_at - self.start_time) * 1000) if self.first_agent_response_at and self.start_time else 'N/A'} "
            f"first_agent_audio_ms="
            f"{int((self.first_agent_audio_sent_at - self.start_time) * 1000) if self.first_agent_audio_sent_at and self.start_time else 'N/A'} "
            f"first_user_audio_ms="
            f"{int((self.first_user_audio_at - self.start_time) * 1000) if self.first_user_audio_at and self.start_time else 'N/A'} "
            f"first_user_audio_after_agent_ms="
            f"{int((self.first_user_audio_after_agent_at - self.start_time) * 1000) if self.first_user_audio_after_agent_at and self.start_time else 'N/A'} "
            f"first_user_audio_forwarded_to_elevenlabs_ms="
            f"{int((self.first_user_audio_forwarded_to_elevenlabs_at - self.start_time) * 1000) if self.first_user_audio_forwarded_to_elevenlabs_at and self.start_time else 'N/A'} "
            f"first_user_audio_forwarded_after_agent_ms="
            f"{int((self.first_user_audio_forwarded_after_agent_at - self.start_time) * 1000) if self.first_user_audio_forwarded_after_agent_at and self.start_time else 'N/A'} "
            f"first_user_transcript_ms="
            f"{int((self.first_user_transcript_at - self.start_time) * 1000) if self.first_user_transcript_at and self.start_time else 'N/A'} "
            f"first_client_tool_call_ms="
            f"{int((self.first_client_tool_call_at - self.start_time) * 1000) if self.first_client_tool_call_at and self.start_time else 'N/A'} "
            f"forwarded_user_audio_chunks={self.forwarded_user_audio_chunks} "
            f"forwarded_user_audio_chunks_after_agent={self.forwarded_user_audio_chunks_after_agent} "
            f"elevenlabs_close_code={self.elevenlabs_close_code if self.elevenlabs_close_code is not None else 'N/A'} "
            f"elevenlabs_close_reason={self.elevenlabs_close_reason or 'N/A'} "
            f"exotel_close_source={self.exotel_close_source or 'N/A'} "
            f"exotel_close_reason={self.exotel_close_reason or 'N/A'}"
        )

        self.active = False

        self.agent_audio_buffer.flush()

        self.user_audio_buffer.close()
        self.agent_audio_buffer.close()

        if self.loop and not self.loop.is_closed() and self.elevenlabs:
            asyncio.run_coroutine_threadsafe(self.elevenlabs.close(), self.loop)

        if self.call_logger:
            self.call_logger.close()
            self.call_logger = None


# Global configuration
config: Optional[BridgeConfig] = None


def init_config():
    global config
    # Try to load from environment variables for cloud hosting
    agent_id = os.getenv("ELEVENLABS_AGENT_ID")
    api_key = os.getenv("ELEVENLABS_API_KEY")

    if agent_id:
        config = BridgeConfig(
            elevenlabs_agent_id=agent_id,
            elevenlabs_api_key=api_key or "",
            elevenlabs_region=os.getenv("ELEVENLABS_REGION", "default"),
            exotel_port=int(os.getenv("BRIDGE_PORT", 10002)),
            audio_sample_rate=int(os.getenv("EXOTEL_SAMPLE_RATE", EXOTEL_SAMPLE_RATE)),
            chunk_size=int(os.getenv("CHUNK_SIZE", DEFAULT_CHUNK_SIZE)),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
            bg_sound_file=os.getenv("BG_SOUND_FILE", ""),
            bg_sound_volume=float(os.getenv("BG_SOUND_VOLUME", "0.3")),
            bot1_state_controller_enabled=env_bool(
                "BOT1_STATE_CONTROLLER_ENABLED", "false"
            ),
            bot1_state_controller_tool_name=os.getenv(
                "BOT1_STATE_CONTROLLER_TOOL_NAME",
                BOT1_STATE_CONTROLLER_TOOL_NAME,
            ),
            bot1_direct_voice_enabled=env_bool(
                "BOT1_DIRECT_VOICE_ENABLED", "true"
            ),
            bot1_direct_stt_silence_seconds=float(
                os.getenv("BOT1_DIRECT_STT_SILENCE_SECONDS", "0.8")
            ),
        )

        log_level = getattr(logging, config.log_level.upper(), logging.INFO)
        logger.setLevel(log_level)
        exotel_logger.setLevel(log_level)
        elevenlabs_logger.setLevel(log_level)
        app.logger.setLevel(log_level)


# Initialize config on module load
init_config()

active_bridges: dict = {}


def bot1_active_call_context() -> Dict[str, Any]:
    recent_context = bot1_recent_exotel_call_context()
    active_call_sids = []
    for bridge in active_bridges.values():
        candidate = str(getattr(bridge, "call_sid", "") or "").strip()
        if bot1_is_real_call_sid(candidate) and candidate not in active_call_sids:
            active_call_sids.append(candidate)
    for candidate in recent_context["recent_active_call_sids"]:
        if candidate not in active_call_sids:
            active_call_sids.append(candidate)

    active_calls_count = len(active_call_sids)
    active_call_sid_candidate = (
        active_call_sids[0] if active_calls_count == 1 else ""
    )
    return {
        "active_calls_count": active_calls_count,
        "active_call_sid_candidate": active_call_sid_candidate,
        "latest_recent_exotel_call_sid": recent_context[
            "latest_recent_exotel_call_sid"
        ],
        "latest_recent_exotel_call_age_seconds": recent_context[
            "latest_recent_exotel_call_age_seconds"
        ],
        "ambiguous_active_calls": active_calls_count > 1,
    }


def _handle_exotel_stream(ws, agent_id_override: Optional[str] = None):
    exotel_logger.info("=" * 60)
    exotel_logger.info("New WebSocket connection accepted")
    exotel_logger.info("=" * 60)
    if agent_id_override:
        exotel_logger.info(f"Using agent override from URL: {agent_id_override}")

    bridge: Optional[ConversationBridge] = None
    stream_sid: Optional[str] = None
    message_count = 0
    media_message_count = 0

    try:
        while True:
            try:
                message = ws.receive(timeout=1)
            except Exception as recv_error:
                if "closed" in str(recv_error).lower():
                    if bridge:
                        bridge.exotel_close_source = "remote"
                        bridge.exotel_close_reason = str(recv_error)
                    exotel_logger.info("WebSocket connection closed by remote")
                    break
                continue

            if message is None:
                continue

            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                exotel_logger.warning(f"<<< RECV [INVALID JSON]: {message[:200]}...")
                continue

            event_type = data.get("event")
            sequence_number = data.get("sequence_number")
            message_count += 1

            if event_type != "media":
                exotel_logger.info(f"<<< RECV [{event_type}] seq={sequence_number}")

            if event_type == "connected":
                exotel_logger.info(f"    Protocol: {data.get('protocol', 'N/A')}")
                exotel_logger.info(f"    Version: {data.get('version', 'N/A')}")
                exotel_logger.debug(f"    Full message: {json.dumps(data, indent=2)}")

            elif event_type == "start":
                start_data = data.get("start", {})
                stream_sid = data.get("stream_sid") or start_data.get("stream_sid")

                media_format = start_data.get("media_format", {})

                sample_rate_raw = media_format.get("sample_rate", 8000)
                try:
                    sample_rate = int(
                        str(sample_rate_raw).replace("Hz", "").replace("hz", "").strip()
                    )
                except:
                    sample_rate = 8000

                bit_rate_raw = media_format.get("bit_rate", 16)
                try:
                    bit_rate_str = (
                        str(bit_rate_raw)
                        .lower()
                        .replace("kbps", "")
                        .replace("bps", "")
                        .strip()
                    )
                    bit_rate = int(bit_rate_str)
                except:
                    bit_rate = 16

                metadata = StreamMetadata(
                    stream_sid=stream_sid,
                    call_sid=start_data.get("call_sid", ""),
                    account_sid=start_data.get("account_sid", ""),
                    from_number=start_data.get("from", ""),
                    to_number=start_data.get("to", ""),
                    encoding=media_format.get("encoding", "raw"),
                    sample_rate=sample_rate,
                    bit_rate=bit_rate,
                    custom_parameters=start_data.get("custom_parameters", {}),
                )

                exotel_logger.info(f"    Stream SID: {metadata.stream_sid}")
                exotel_logger.info(f"    Call SID: {metadata.call_sid}")
                exotel_logger.info(f"    Account SID: {metadata.account_sid}")
                exotel_logger.info(f"    From: {metadata.from_number}")
                exotel_logger.info(f"    To: {metadata.to_number}")
                exotel_logger.info(
                    f"    Media Format: encoding={metadata.encoding}, sample_rate={metadata.sample_rate}, bit_rate={metadata.bit_rate}"
                )
                if metadata.custom_parameters:
                    exotel_logger.info(
                        f"    Custom Parameters: {json.dumps(metadata.custom_parameters)}"
                    )
                exotel_logger.debug(
                    f"    Full start data: {json.dumps(start_data, indent=2)}"
                )

                bridge = ConversationBridge(config, agent_id_override=agent_id_override)
                bridge.start(ws, metadata)
                active_bridges[stream_sid] = bridge

            elif event_type == "media":
                media_message_count += 1
                if bridge:
                    media_data = data.get("media", {})
                    payload = media_data.get("payload")
                    chunk = media_data.get("chunk")
                    timestamp = media_data.get("timestamp")

                    if media_message_count == 1:
                        exotel_logger.info(
                            f"<<< RECV [media] - First audio chunk received"
                        )
                        exotel_logger.info(f"    Chunk: {chunk}")
                        exotel_logger.info(f"    Timestamp: {timestamp}ms")
                        if payload:
                            decoded_size = len(base64.b64decode(payload))
                            exotel_logger.info(
                                f"    Payload: {len(payload)} base64 chars ({decoded_size} bytes)"
                            )
                    elif media_message_count % 100 == 0:
                        exotel_logger.debug(
                            f"<<< RECV [media] - Chunk #{chunk} (ts: {timestamp}ms)"
                        )

                    if payload:
                        bridge.process_exotel_audio(payload, chunk, timestamp)

            elif event_type == "dtmf":
                dtmf_data = data.get("dtmf", {})
                digit = dtmf_data.get("digit")
                duration = dtmf_data.get("duration")
                exotel_logger.info(f"    Digit: {digit}")
                exotel_logger.info(f"    Duration: {duration}ms")
                if bridge:
                    bridge.process_dtmf(digit, duration)

            elif event_type == "mark":
                mark_data = data.get("mark", {})
                mark_name = mark_data.get("name", "N/A")
                exotel_logger.info(f"    Mark name: {mark_name}")
                if bridge:
                    bridge.handle_exotel_mark(mark_name)

            elif event_type == "clear":
                exotel_logger.info(f"    Clear event received")
                if bridge:
                    bridge.agent_audio_buffer.clear()

            elif event_type == "stop":
                stop_data = data.get("stop", {})
                reason = stop_data.get("reason", "N/A")
                call_sid = stop_data.get("call_sid", "N/A")
                account_sid = stop_data.get("account_sid", "N/A")
                if bridge:
                    bridge.exotel_close_source = "stop_event"
                    bridge.exotel_close_reason = reason
                exotel_logger.info(f"    Reason: {reason}")
                exotel_logger.info(f"    Call SID: {call_sid}")
                exotel_logger.info(f"    Account SID: {account_sid}")
                break

            else:
                exotel_logger.warning(f"    Unknown event type: {event_type}")
                exotel_logger.debug(f"    Full data: {json.dumps(data, indent=2)}")

    except Exception as e:
        exotel_logger.error(f"Error in handler: {e}", exc_info=True)

    finally:
        if bridge:
            bridge.stop()
        if stream_sid and stream_sid in active_bridges:
            del active_bridges[stream_sid]

        exotel_logger.info("=" * 60)
        exotel_logger.info(f"Connection closed")
        exotel_logger.info(f"    Total messages: {message_count}")
        exotel_logger.info(f"    Media messages: {media_message_count}")
        exotel_logger.info("=" * 60)


# Register WebSocket routes
@sock.route("/v1/convai/conversation/exotel")
def handle_exotel_stream(ws):
    agent_id_override = (
        request.args.get("agent_id") or request.args.get("agentId") or ""
    ).strip() or DEFAULT_URL_AGENT_ID_FALLBACK
    return _handle_exotel_stream(ws, agent_id_override=agent_id_override)


@sock.route("/media")
def handle_exotel_stream_legacy(ws):
    agent_id_override = (
        request.args.get("agent_id") or request.args.get("agentId") or ""
    ).strip() or DEFAULT_URL_AGENT_ID_FALLBACK
    return _handle_exotel_stream(ws, agent_id_override=agent_id_override)


@app.route("/health")
def health_check():
    return (
        json.dumps(
            {
                "status": "healthy",
                "active_calls": len(active_bridges),
                "pending_transfers": len(pending_transfers),
                "config": {
                    "chunk_size": config.chunk_size if config else DEFAULT_CHUNK_SIZE,
                    "sample_rate": config.audio_sample_rate if config else EXOTEL_SAMPLE_RATE,
                    "bg_sound_file": config.bg_sound_file if config else "",
                    "bg_sound_volume": config.bg_sound_volume if config else 0,
                },
            }
        ),
        200,
        {"Content-Type": "application/json"},
    )


@app.route("/bot1/logs")
def get_bot1_logs():
    token = request.args.get("token")
    if token != "ylo-debug-token-2026":
        return "Unauthorized", 401
    try:
        if not os.path.exists(BOT1_BRAIN_LOG_PATH):
            return f"Log file not found at: {BOT1_BRAIN_LOG_PATH}", 404
        with open(BOT1_BRAIN_LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
            return "".join(lines[-150:]), 200, {"Content-Type": "text/plain; charset=utf-8"}
    except Exception as e:
        return f"Error reading log: {str(e)}", 500


@app.route("/bot1/openai-brain/next", methods=["POST"])
def bot1_openai_brain_next():
    started_at = time.time()
    request_received_at = datetime.utcnow().isoformat() + "Z"
    raw_body = request.get_data(as_text=True)
    parsed_body: Dict[str, Any] = {}
    normalized_payload: Dict[str, Any] = {}
    call_id = ""
    session_key_source = ""
    raw_call_id = ""
    call_id_missing = True
    active_call_sid_candidate = ""
    active_calls_count = 0
    latest_recent_exotel_call_sid = ""
    latest_recent_exotel_call_age_seconds = None
    ambiguous_active_calls = False
    session_created = False
    session_reused = False
    current_state_before = ""
    current_state_after = ""
    captured_fields_before: Dict[str, Any] = {}
    captured_fields_after: Dict[str, Any] = {}
    response_json: Dict[str, Any]

    try:
        parsed_body = request.get_json(silent=True) or {}
        normalized_payload = bot1_normalize_payload(parsed_body)
        normalized_payload["_request_context"] = {
            "user_agent": request.headers.get("User-Agent", ""),
            "host": request.host or "",
            "content_type": request.headers.get("Content-Type", ""),
            "remote_addr": request.remote_addr or "",
            "headers": {key: value for key, value in request.headers.items()},
        }
        raw_call_id = bot1_first_non_blank(
            normalized_payload.get("call_id"),
            normalized_payload.get("callId"),
        )
        call_id_missing = not raw_call_id
        active_call_context = bot1_active_call_context()
        active_call_sid_candidate = active_call_context["active_call_sid_candidate"]
        active_calls_count = active_call_context["active_calls_count"]
        latest_recent_exotel_call_sid = active_call_context[
            "latest_recent_exotel_call_sid"
        ]
        latest_recent_exotel_call_age_seconds = active_call_context[
            "latest_recent_exotel_call_age_seconds"
        ]
        ambiguous_active_calls = active_call_context["ambiguous_active_calls"]
        session_identity = bot1_resolve_session_key(
            raw_call_id,
            normalized_payload,
            active_call_sid_candidate=active_call_sid_candidate,
            active_calls_count=active_calls_count,
            latest_recent_exotel_call_sid=latest_recent_exotel_call_sid,
            latest_recent_exotel_call_age_seconds=(
                latest_recent_exotel_call_age_seconds
            ),
            ambiguous_active_calls=ambiguous_active_calls,
        )
        call_id = session_identity["session_key"]
        session_key_source = session_identity["session_key_source"]
        user_transcript = bot1_extract_user_transcript(normalized_payload)
        session = bot1_get_session(call_id)
        controller = session.get("controller") if session else None
        previous_response = controller.response() if controller else {}
        previous_state = previous_response.get("current_state", "") if controller else ""
        current_state_before = previous_state
        captured_fields_before = deepcopy(
            previous_response.get("captured_fields", {}) if controller else {}
        )
        session_reset = False
        session_reset_reason = ""

        should_reset_session, session_reset_reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript=user_transcript,
            call_id_missing=call_id_missing,
        )
        if should_reset_session:
            bot1_delete_session(call_id)
            session = None
            controller = None
            session_reset = True
            current_state_before = ""
            captured_fields_before = {}

        if controller is None:
            controller = Bot1StateController(
                lead_id=str(normalized_payload.get("lead_id", "")),
                agency_id=str(normalized_payload.get("agency_id", "")),
                client_id=str(normalized_payload.get("client_id", "")),
                conversation_id=call_id,
                lead_name=str(normalized_payload.get("name", "") or normalized_payload.get("lead_name", "")),
            )
            bot1_save_session(call_id, controller, 0)
            session_created = True
        else:
            session_reused = True

        if not user_transcript:
            state_result = controller.response()
            if bot1_should_end_call(state_result.get("current_state", "")):
                controller.fields["conversation_completed"] = True
                controller.current_state = "completed"
                controller.exact_next_question = BOT1_TOOL_COMPLETED_REPLY
                state_result = controller.response()
                response_json = bot1_build_tool_response(
                    call_id=call_id,
                    state_result=state_result,
                    spoken_reply=BOT1_TOOL_COMPLETED_REPLY,
                    latency_ms=int((time.time() - started_at) * 1000),
                    fallback_reason="missing_user_transcript_after_final",
                )
            elif state_result.get("exact_next_question"):
                missing_count = bot1_increment_missing_count(call_id)
                spoken_reply = (
                    BOT1_TOOL_UNCLEAR_AUDIO_REPLY
                    if missing_count == 1
                    else state_result.get("exact_next_question", BOT1_TOOL_UNCLEAR_AUDIO_REPLY)
                )
                response_json = bot1_build_tool_response(
                    call_id=call_id,
                    state_result=state_result,
                    spoken_reply=spoken_reply,
                    latency_ms=int((time.time() - started_at) * 1000),
                    fallback_reason=(
                        "missing_user_transcript_soft_repeat"
                        if missing_count == 1
                        else "missing_user_transcript_reused_state"
                    ),
                )
            else:
                response_json = bot1_build_tool_response(
                    call_id=call_id,
                    state_result={
                        "current_state": "",
                        "captured_fields": {},
                        "missing_required_field": "",
                        "scheduling_allowed": False,
                    },
                    spoken_reply=BOT1_TOOL_UNCLEAR_AUDIO_REPLY,
                    latency_ms=int((time.time() - started_at) * 1000),
                    fallback_reason="missing_user_transcript",
                )
        else:
            bot1_reset_missing_count(call_id)
            state_result = controller.advance(user_transcript)
            bot1_save_session(call_id, controller, 0)
            base_spoken_reply = state_result.get("exact_next_question", "")
            unknown_resolution = bot1_resolve_unknown_question_sync(
                state_result,
                base_spoken_reply,
                user_transcript,
            )
            spoken_reply = unknown_resolution["reply"]
            response_state = bot1_state_with_unknown_resolution(
                state_result,
                unknown_resolution,
            )
            response_json = bot1_build_tool_response(
                call_id=call_id,
                state_result=response_state,
                spoken_reply=spoken_reply,
                latency_ms=int((time.time() - started_at) * 1000),
                fallback_reason=unknown_resolution.get("fallback_reason"),
                used_openai_api=unknown_resolution.get("used_openai_api", False),
                openai_model=unknown_resolution.get("openai_model", ""),
                openai_available=bot1_openai_available(),
            )
            response_json["deterministic_base_reply"] = base_spoken_reply

        current_state_after = response_json.get("current_state", "")
        captured_fields_after = deepcopy(response_json.get("captured_fields", {}))
        response_json["session_key"] = call_id
        response_json["session_key_source"] = session_key_source
        response_json["raw_call_id"] = raw_call_id
        response_json["session_created"] = session_created
        response_json["session_reused"] = session_reused
        response_json["session_reset"] = session_reset
        response_json["session_reset_reason"] = session_reset_reason
        response_json["current_state_before"] = current_state_before
        response_json["current_state_after"] = current_state_after
        response_json["captured_fields_before"] = captured_fields_before
        response_json["captured_fields_after"] = captured_fields_after
        response_generated_at = datetime.utcnow().isoformat() + "Z"
        response_json["timings"] = {
            "request_received_at": request_received_at,
            "brain_response_generated_at": response_generated_at,
            "webhook_response_sent_at": datetime.utcnow().isoformat() + "Z",
            "webhook_brain_ms": response_json.get("latency_ms", 0),
            "total_response_ms": int((time.time() - started_at) * 1000),
        }

        bot1_log_event(
            "bot1_next_question_request",
            {
                "timestamp": request_received_at,
                "method": request.method,
                "path": request.path,
                "headers": {
                    **bot1_safe_headers(request.headers),
                    "host": request.host or "",
                },
                "raw_body": raw_body,
                "parsed_body": parsed_body,
                "normalized_payload": bot1_safe_payload_for_log(normalized_payload),
                "raw_call_id": raw_call_id,
                "resolved_session_key": call_id,
                "session_key": call_id,
                "session_key_source": session_key_source,
                "session_created": session_created,
                "session_reused": session_reused,
                "active_call_sid_candidate": active_call_sid_candidate,
                "latest_recent_exotel_call_sid": latest_recent_exotel_call_sid,
                "latest_recent_exotel_call_age_seconds": (
                    latest_recent_exotel_call_age_seconds
                ),
                "active_calls_count": active_calls_count,
                "ambiguous_active_calls": ambiguous_active_calls,
                "call_id_missing": call_id_missing,
                "session_reset": session_reset,
                "session_reset_reason": session_reset_reason,
                "current_state_before": current_state_before,
                "current_state_after": current_state_after,
                "captured_fields_before": captured_fields_before,
                "captured_fields_after": captured_fields_after,
            },
        )
        bot1_log_event(
            "bot1_next_question_response",
            {
                "timestamp": response_generated_at,
                "call_id": call_id,
                "raw_call_id": raw_call_id,
                "resolved_session_key": call_id,
                "session_key": call_id,
                "session_key_source": session_key_source,
                "session_created": session_created,
                "session_reused": session_reused,
                "active_call_sid_candidate": active_call_sid_candidate,
                "latest_recent_exotel_call_sid": latest_recent_exotel_call_sid,
                "latest_recent_exotel_call_age_seconds": (
                    latest_recent_exotel_call_age_seconds
                ),
                "active_calls_count": active_calls_count,
                "ambiguous_active_calls": ambiguous_active_calls,
                "previous_state": previous_state,
                "call_id_missing": call_id_missing,
                "session_reset": session_reset,
                "session_reset_reason": session_reset_reason,
                "current_state_before": current_state_before,
                "current_state_after": current_state_after,
                "captured_fields_before": captured_fields_before,
                "captured_fields_after": captured_fields_after,
                "response_json": response_json,
            },
        )
        user_agent = request.headers.get("User-Agent", "").lower()
        is_test = request.headers.get("X-Test-Request", "").lower() == "true"
        if "elevenlabs" in user_agent and not is_test:
            stripped_response = {
                "spoken_reply": response_json["spoken_reply"],
                "should_end_call": response_json["should_end_call"],
            }
            return (
                json.dumps(stripped_response, ensure_ascii=False),
                200,
                {"Content-Type": "application/json"},
            )
        return (
            json.dumps(response_json, ensure_ascii=False),
            200,
            {"Content-Type": "application/json"},
        )
    except Exception as exc:
        response_json = bot1_build_tool_response(
            call_id=call_id or bot1_fallback_call_id(""),
            state_result={
                "current_state": "",
                "captured_fields": {},
                "missing_required_field": "",
                "scheduling_allowed": False,
            },
            spoken_reply=BOT1_TOOL_INTERNAL_ERROR_REPLY,
            latency_ms=int((time.time() - started_at) * 1000),
            fallback_reason="internal_error",
            tool_ok=False,
        )
        response_json["error_message"] = str(exc)
        response_json["session_key"] = call_id
        response_json["session_key_source"] = session_key_source
        response_json["timings"] = {
            "request_received_at": request_received_at,
            "brain_response_generated_at": datetime.utcnow().isoformat() + "Z",
            "webhook_response_sent_at": datetime.utcnow().isoformat() + "Z",
            "webhook_brain_ms": response_json.get("latency_ms", 0),
            "total_response_ms": int((time.time() - started_at) * 1000),
        }
        bot1_log_event(
            "bot1_next_question_error",
            {
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "call_id": call_id,
                "session_key": call_id,
                "session_key_source": session_key_source,
                "active_call_sid_candidate": active_call_sid_candidate,
                "latest_recent_exotel_call_sid": latest_recent_exotel_call_sid,
                "latest_recent_exotel_call_age_seconds": (
                    latest_recent_exotel_call_age_seconds
                ),
                "active_calls_count": active_calls_count,
                "ambiguous_active_calls": ambiguous_active_calls,
                "raw_call_id": raw_call_id,
                "call_id_missing": call_id_missing,
                "raw_body": raw_body,
                "parsed_body": parsed_body,
                "error": str(exc),
            },
        )
        user_agent = request.headers.get("User-Agent", "").lower()
        is_test = request.headers.get("X-Test-Request", "").lower() == "true"
        if "elevenlabs" in user_agent and not is_test:
            stripped_response = {
                "spoken_reply": response_json["spoken_reply"],
                "should_end_call": response_json["should_end_call"],
            }
            return (
                json.dumps(stripped_response, ensure_ascii=False),
                200,
                {"Content-Type": "application/json"},
            )
        return (
            json.dumps(response_json, ensure_ascii=False),
            200,
            {"Content-Type": "application/json"},
        )


# ============================================================================
# Background Sound Control
# ============================================================================


@app.route("/bg-sound", methods=["GET"])
def get_bg_sound_status():
    """Get current background sound status across all active calls."""
    statuses = {}
    for sid, bridge in active_bridges.items():
        mixer = bridge.bg_mixer
        statuses[sid] = {
            "enabled": mixer.enabled if mixer else False,
            "volume": mixer.volume if mixer else 0,
            "loaded": mixer is not None,
        }
    return (
        json.dumps({"active_calls": len(active_bridges), "calls": statuses}),
        200,
        {"Content-Type": "application/json"},
    )


@app.route("/bg-sound", methods=["POST"])
def control_bg_sound():
    """Control background sound for all active calls.

    JSON body (all fields optional):
      - enabled: bool   (start/stop)
      - volume:  float  (0.0 - 1.0)
    """
    data = request.get_json(silent=True) or {}
    enabled = data.get("enabled")
    volume = data.get("volume")

    if enabled is None and volume is None:
        return (
            json.dumps({"error": "Provide 'enabled' (bool) and/or 'volume' (float)"}),
            400,
            {"Content-Type": "application/json"},
        )

    updated = 0
    for bridge in active_bridges.values():
        mixer = bridge.bg_mixer
        if mixer:
            if enabled is not None:
                mixer.enabled = bool(enabled)
            if volume is not None:
                mixer.volume = max(0.0, min(1.0, float(volume)))
            updated += 1

    result = {"updated_calls": updated}
    if enabled is not None:
        result["enabled"] = bool(enabled)
    if volume is not None:
        result["volume"] = volume
    logger.info(f"Background sound control: {result}")
    return json.dumps(result), 200, {"Content-Type": "application/json"}


# ============================================================================
# Transfer Management for Exotel Programmable Connect
# ============================================================================

# Store pending transfers from post-call webhooks
# Key: caller_number (from Exotel's CallFrom)
# Value: {"team_1": bool, "team_2": bool, "timestamp": float, "conversation_id": str}
pending_transfers: dict = {}

# Transfer destination phone numbers (configure via environment variables)
TRANSFER_TEAM_1_NUMBER = os.getenv("TRANSFER_TEAM_1_NUMBER", "")
TRANSFER_TEAM_2_NUMBER = os.getenv("TRANSFER_TEAM_2_NUMBER", "")
TRANSFER_TIMEOUT_SECONDS = int(
    os.getenv("TRANSFER_TIMEOUT_SECONDS", "300")
)  # 5 minutes


def normalize_phone_number(phone: str) -> str:
    """Normalize phone number to ensure consistent format for matching.

    Handles variations like:
    - +917021235464 -> 7021235464
    - 917021235464 -> 7021235464
    - 07021235464 -> 7021235464
    - 7021235464 -> 7021235464
    """
    if not phone:
        return ""

    # Remove any whitespace and non-digit chars except leading +
    cleaned = phone.strip()

    # Remove leading +
    if cleaned.startswith("+"):
        cleaned = cleaned[1:]

    # Remove digits only
    cleaned = "".join(c for c in cleaned if c.isdigit())

    # Remove India country code (91) if present at start and number is long enough
    # Indian mobile numbers are 10 digits, so with 91 prefix = 12 digits
    if len(cleaned) == 12 and cleaned.startswith("91"):
        cleaned = cleaned[2:]

    # Remove leading zero (common in local format)
    if cleaned.startswith("0") and len(cleaned) == 11:
        cleaned = cleaned[1:]

    return cleaned


def cleanup_old_transfers():
    """Remove transfer entries older than TRANSFER_TIMEOUT_SECONDS."""
    current_time = time.time()
    expired_keys = [
        key
        for key, value in pending_transfers.items()
        if current_time - value.get("timestamp", 0) > TRANSFER_TIMEOUT_SECONDS
    ]
    for key in expired_keys:
        del pending_transfers[key]
        logger.debug(f"Cleaned up expired transfer for: {key}")


@app.route("/webhook/post-call", methods=["POST"])
def handle_post_call_webhook():
    """
    Receive post-call transcription webhook from ElevenLabs.
    Extracts data collection results to determine transfer routing.

    Expected payload structure:
    {
        "type": "post_call_transcription",
        "data": {
            "conversation_id": "...",
            "analysis": {
                "data_collection_results": {
                    "should_transfer_to_team_1": {"value": "true"/"false"},
                    "should_transfer_to_team_2": {"value": "true"/"false"}
                }
            },
            "conversation_initiation_client_data": {
                "dynamic_variables": {
                    "caller_number": "...",
                    "called_number": "...",
                    "call_sid": "..."
                }
            }
        }
    }
    """
    try:
        payload = request.get_json()

        if not payload:
            logger.warning("Post-call webhook received empty payload")
            return (
                json.dumps({"status": "error", "message": "Empty payload"}),
                400,
                {"Content-Type": "application/json"},
            )

        event_type = payload.get("type")
        logger.info(f"Post-call webhook received: type={event_type}")

        if event_type != "post_call_transcription":
            logger.info(f"Ignoring non-transcription event: {event_type}")
            return (
                json.dumps({"status": "ok", "message": "Event ignored"}),
                200,
                {"Content-Type": "application/json"},
            )

        data = payload.get("data", {})
        conversation_id = data.get("conversation_id", "unknown")

        # Extract caller number from dynamic variables
        init_data = data.get("conversation_initiation_client_data", {})
        dynamic_vars = init_data.get("dynamic_variables", {})
        caller_number = dynamic_vars.get("caller_number") or dynamic_vars.get(
            "system__caller_id", ""
        )
        call_sid = dynamic_vars.get("call_sid", "")

        # Extract data collection results
        analysis = data.get("analysis", {})
        data_collection = analysis.get("data_collection_results", {})

        # Get transfer decision - single field with values: "team_1", "team_2", or "none"
        transfer_result = data_collection.get("should_transfer", {})
        transfer_value = (transfer_result.get("value") or "none").strip().lower()

        # Normalize values - accept variations like "Team 1", "team1", "team_1", etc.
        if transfer_value in (
            "team_1",
            "team1",
            "team 1",
            "existing",
            "existing_booking",
        ):
            transfer_target = "team_1"
        elif transfer_value in ("team_2", "team2", "team 2", "new", "new_booking"):
            transfer_target = "team_2"
        else:
            transfer_target = "none"

        logger.info(f"Post-call analysis for conversation {conversation_id}:")
        logger.info(f"  Caller: {caller_number}")
        logger.info(
            f"  Transfer target: {transfer_target} (raw value: {transfer_value})"
        )

        # Store transfer decision if transfer is needed
        if transfer_target != "none":
            # Clean up old entries first
            cleanup_old_transfers()

            # Normalize caller number for consistent lookup
            normalized_caller = normalize_phone_number(caller_number)

            # Use normalized caller_number as key for lookup by Programmable Connect
            if normalized_caller:
                pending_transfers[normalized_caller] = {
                    "transfer_target": transfer_target,
                    "timestamp": time.time(),
                    "conversation_id": conversation_id,
                    "call_sid": call_sid,
                    "original_number": caller_number,  # Keep original for debugging
                }
                logger.info(
                    f"Stored pending transfer for caller {caller_number} (normalized: {normalized_caller}) -> {transfer_target}"
                )
            else:
                logger.warning("No caller_number found, cannot store transfer decision")

        # Also log transcript summary if available
        transcript_summary = analysis.get("transcript_summary", "")
        if transcript_summary:
            logger.info(f"  Summary: {transcript_summary[:200]}...")

        # Forward to ticket service (elevenlabsapibot) for ticket creation
        ticket_result = None
        try:
            import requests as http_requests

            ticket_service_url = os.getenv(
                "TICKET_SERVICE_URL",
                "http://127.0.0.1:8000/api/webhook/elevenlabs-post-call",
            )
            logger.info(f"Forwarding to ticket service: {ticket_service_url}")

            # Forward original headers including ElevenLabs signature
            forward_headers = {"Content-Type": "application/json"}
            elevenlabs_sig = request.headers.get(
                "elevenlabs-signature"
            ) or request.headers.get("ElevenLabs-Signature")
            if elevenlabs_sig:
                forward_headers["elevenlabs-signature"] = elevenlabs_sig
                logger.info(f"Forwarding ElevenLabs signature header")

            # Forward the original payload with signature
            ticket_response = http_requests.post(
                ticket_service_url,
                data=request.get_data(),  # Use raw data to preserve signature
                headers=forward_headers,
                timeout=10,
            )
            ticket_result = ticket_response.json()
            logger.info(f"Ticket service response: {ticket_result}")
        except Exception as ticket_error:
            logger.warning(f"Failed to forward to ticket service: {ticket_error}")
            ticket_result = {"error": str(ticket_error)}

        return (
            json.dumps(
                {
                    "status": "ok",
                    "conversation_id": conversation_id,
                    "transfer_target": transfer_target,
                    "ticket_result": ticket_result,
                }
            ),
            200,
            {"Content-Type": "application/json"},
        )

    except Exception as e:
        logger.error(f"Error processing post-call webhook: {e}", exc_info=True)
        return (
            json.dumps({"status": "error", "message": str(e)}),
            500,
            {"Content-Type": "application/json"},
        )


@app.route("/exotel/connect", methods=["GET"])
def handle_programmable_connect():
    """
    Exotel Programmable Connect endpoint.
    Returns transfer destination based on post-call analysis.

    Exotel sends GET request with query params:
    - CallSid: Unique call identifier
    - CallFrom: Caller's number
    - CallTo: Called number (ExoPhone)
    - Direction: 'incoming' or 'outbound-dial'
    - etc.

    Returns JSON response for Programmable Connect:
    {
        "destination": {"numbers": ["+919812345678"]},
        "record": true,
        ...
    }
    """
    try:
        # Get Exotel request parameters
        call_sid = request.args.get("CallSid", "")
        call_from = request.args.get("CallFrom", "")
        call_to = request.args.get("CallTo", "")
        direction = request.args.get("Direction", "")

        logger.info(f"Programmable Connect request:")
        logger.info(f"  CallSid: {call_sid}")
        logger.info(f"  CallFrom: {call_from}")
        logger.info(f"  CallTo: {call_to}")
        logger.info(f"  Direction: {direction}")

        # Clean up old entries
        cleanup_old_transfers()

        # Normalize caller number for consistent lookup
        normalized_from = normalize_phone_number(call_from)
        logger.info(f"  Normalized CallFrom: {normalized_from}")

        # Look up pending transfer by normalized caller number
        # Wait up to 10 seconds for post-call webhook to arrive (race condition fix)
        transfer_info = None
        max_wait_seconds = 10
        poll_interval = 0.5
        waited = 0

        while waited < max_wait_seconds:
            transfer_info = pending_transfers.get(normalized_from)
            if transfer_info:
                logger.info(f"  Found transfer after {waited:.1f}s wait")
                break
            time.sleep(poll_interval)
            waited += poll_interval
            if waited < max_wait_seconds:
                logger.info(f"  Waiting for transfer... ({waited:.1f}s)")

        if not transfer_info:
            # No pending transfer found after waiting
            logger.info(
                f"No pending transfer found for {call_from} (normalized: {normalized_from}) after {max_wait_seconds}s"
            )
            return (
                json.dumps(
                    {
                        "destination": {"numbers": []},
                        "error": "No pending transfer for this caller",
                    }
                ),
                200,
                {"Content-Type": "application/json"},
            )

        # Determine transfer destination based on transfer_target
        destination_number = None
        transfer_target = transfer_info.get("transfer_target", "none")

        if transfer_target == "team_1" and TRANSFER_TEAM_1_NUMBER:
            destination_number = TRANSFER_TEAM_1_NUMBER
            logger.info(
                f"Routing {call_from} to Team 1 (existing booking): {destination_number}"
            )
        elif transfer_target == "team_2" and TRANSFER_TEAM_2_NUMBER:
            destination_number = TRANSFER_TEAM_2_NUMBER
            logger.info(
                f"Routing {call_from} to Team 2 (new booking): {destination_number}"
            )
        else:
            logger.warning(f"Transfer requested but no destination configured")
            logger.warning(f"  Transfer target: {transfer_target}")
            logger.warning(f"  Team 1 Number: {TRANSFER_TEAM_1_NUMBER}")
            logger.warning(f"  Team 2 Number: {TRANSFER_TEAM_2_NUMBER}")

        # Remove the pending transfer entry (one-time use)
        del pending_transfers[normalized_from]

        if not destination_number:
            return (
                json.dumps(
                    {
                        "destination": {"numbers": []},
                        "error": "No destination number configured for requested team",
                    }
                ),
                200,
                {"Content-Type": "application/json"},
            )

        # Return Programmable Connect response
        response = {
            "fetch_after_attempt": False,
            "destination": {"numbers": [destination_number]},
            "record": True,
            "recording_channels": "dual",
            "max_ringing_duration": 45,
            "max_conversation_duration": 3600,
            "music_on_hold": {"type": "operator_tone"},
        }

        logger.info(f"Programmable Connect response: {json.dumps(response)}")
        return json.dumps(response), 200, {"Content-Type": "application/json"}

    except Exception as e:
        logger.error(f"Error in Programmable Connect: {e}", exc_info=True)
        return (
            json.dumps({"destination": {"numbers": []}, "error": str(e)}),
            500,
            {"Content-Type": "application/json"},
        )


@app.route("/transfers", methods=["GET"])
def list_pending_transfers():
    """Debug endpoint to list pending transfers."""
    cleanup_old_transfers()
    return (
        json.dumps(
            {
                "pending_transfers": {
                    k: {
                        "team_1": v.get("team_1"),
                        "team_2": v.get("team_2"),
                        "conversation_id": v.get("conversation_id"),
                        "age_seconds": int(time.time() - v.get("timestamp", 0)),
                    }
                    for k, v in pending_transfers.items()
                },
                "config": {
                    "team_1_number": TRANSFER_TEAM_1_NUMBER or "(not configured)",
                    "team_2_number": TRANSFER_TEAM_2_NUMBER or "(not configured)",
                    "timeout_seconds": TRANSFER_TIMEOUT_SECONDS,
                },
            }
        ),
        200,
        {"Content-Type": "application/json"},
    )


def signal_handler(sig, frame):
    logger.info("Shutting down...")

    for bridge in active_bridges.values():
        bridge.stop()

    sys.exit(0)


def main():
    global config

    parser = argparse.ArgumentParser(
        description="Exotel <-> ElevenLabs Conversational AI Bridge"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("BRIDGE_PORT", 10002)),
        help="Port for the WebSocket server (default: 10002)",
    )
    parser.add_argument(
        "--agent-id",
        type=str,
        default=os.getenv("ELEVENLABS_AGENT_ID"),
        help="ElevenLabs Agent ID",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=os.getenv("ELEVENLABS_API_KEY"),
        help="ElevenLabs API Key",
    )
    parser.add_argument(
        "--region",
        type=str,
        default=os.getenv("ELEVENLABS_REGION", "default"),
        choices=["default", "us", "eu", "india"],
        help="ElevenLabs region (default: default)",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=int(os.getenv("CHUNK_SIZE", DEFAULT_CHUNK_SIZE)),
        help=f"Audio chunk size in bytes (default: {DEFAULT_CHUNK_SIZE}, must be multiple of {CHUNK_ALIGNMENT})",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default=os.getenv("LOG_LEVEL", "INFO"),
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    parser.add_argument(
        "--bg-sound-file",
        type=str,
        default=os.getenv("BG_SOUND_FILE", ""),
        help="Path to background sound WAV file (8kHz, 16-bit, mono)",
    )
    parser.add_argument(
        "--bg-sound-volume",
        type=float,
        default=float(os.getenv("BG_SOUND_VOLUME", "0.3")),
        help="Background sound volume (0.0-1.0, default: 0.3)",
    )

    args = parser.parse_args()

    if args.chunk_size % CHUNK_ALIGNMENT != 0:
        parser.error(f"--chunk-size must be a multiple of {CHUNK_ALIGNMENT} bytes")
    if args.chunk_size < MIN_CHUNK_SIZE:
        parser.error(f"--chunk-size must be at least {MIN_CHUNK_SIZE} bytes")
    if args.chunk_size > MAX_CHUNK_SIZE:
        parser.error(f"--chunk-size must be at most {MAX_CHUNK_SIZE} bytes")

    if not args.agent_id:
        parser.error("--agent-id is required (or set ELEVENLABS_AGENT_ID env var)")

    if not args.api_key:
        logger.warning("No API key provided. Some features may not work.")

    log_level = getattr(logging, args.log_level.upper())
    logger.setLevel(log_level)
    exotel_logger.setLevel(log_level)
    elevenlabs_logger.setLevel(log_level)
    app.logger.setLevel(log_level)

    config = BridgeConfig(
        elevenlabs_agent_id=args.agent_id,
        elevenlabs_api_key=args.api_key or "",
        elevenlabs_region=args.region,
        exotel_port=args.port,
        chunk_size=args.chunk_size,
        log_level=args.log_level,
        bg_sound_file=args.bg_sound_file,
        bg_sound_volume=args.bg_sound_volume,
        bot1_state_controller_enabled=env_bool(
            "BOT1_STATE_CONTROLLER_ENABLED", "false"
        ),
        bot1_state_controller_tool_name=os.getenv(
            "BOT1_STATE_CONTROLLER_TOOL_NAME", BOT1_STATE_CONTROLLER_TOOL_NAME
        ),
        bot1_direct_voice_enabled=env_bool(
            "BOT1_DIRECT_VOICE_ENABLED", "true"
        ),
        bot1_direct_stt_silence_seconds=float(
            os.getenv("BOT1_DIRECT_STT_SILENCE_SECONDS", "0.8")
        ),
    )

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    print("\n" + "=" * 60)
    print("  Exotel <-> ElevenLabs Conversational AI Bridge")
    print("=" * 60)
    print(f"  Server:      http://0.0.0.0:{args.port}")
    print(f"  WebSocket:   ws://0.0.0.0:{args.port}/v1/conversation/exotel")
    print(f"  Health:      http://0.0.0.0:{args.port}/health")
    print("-" * 60)
    print(f"  Agent ID:    {args.agent_id}")
    print(f"  Region:      {args.region}")
    print(f"  Chunk Size:  {args.chunk_size} bytes ({args.chunk_size // 16}ms @ 8kHz)")
    print(f"  Log Level:   {args.log_level}")
    print(
        f"  Bot1 State:  {'enabled' if config.bot1_state_controller_enabled else 'disabled'}"
    )
    print(
        f"  Bot1 Direct: {'enabled' if config.bot1_direct_voice_enabled else 'disabled'}"
    )
    if args.bg_sound_file:
        print(f"  BG Sound:    {args.bg_sound_file} (volume={args.bg_sound_volume})")
    else:
        print(f"  BG Sound:    (none)")
    print("=" * 60 + "\n")

    app.run(host="0.0.0.0", port=args.port, debug=False)


if __name__ == "__main__":
    main()

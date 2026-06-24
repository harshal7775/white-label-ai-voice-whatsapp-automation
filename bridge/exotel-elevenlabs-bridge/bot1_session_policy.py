import re
import time
import uuid
from typing import Any, Dict, Optional, Tuple


BOT1_FALLBACK_SESSION_RESET_SECONDS = 120
BOT1_MISSING_CALL_ID_FALLBACK_TTL_SECONDS = 120
BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS = 120
BOT1_COMPLETED_STATES = {"call_summary", "completed", "closed"}
BOT1_NEW_CALL_OPENINGS = {
    "haan",
    "ji haan",
    "hello",
    "yes",
    "boliye",
    "haan boliye",
    "yeah hello",
}
_stable_missing_call_id_session = {"session_key": "", "updated_at": 0.0}
_stable_missing_call_id_sessions: Dict[str, Dict[str, Any]] = {}


def _normalize_text(text: str) -> str:
    value = str(text or "").strip().lower()
    value = re.sub(r"[^\w\s\u0900-\u097f]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def bot1_is_new_call_opening(text: str) -> bool:
    value = _normalize_text(text)
    return value in BOT1_NEW_CALL_OPENINGS


def bot1_session_state(session: Optional[Dict[str, Any]]) -> str:
    if not session:
        return ""
    controller = session.get("controller")
    if controller is None:
        return ""
    try:
        return str(controller.response().get("current_state", "") or "")
    except Exception:
        return ""


def bot1_should_reset_fallback_session(
    session: Optional[Dict[str, Any]],
    user_transcript: str,
    call_id_missing: bool,
    now: Optional[float] = None,
) -> Tuple[bool, str]:
    if not call_id_missing or not session:
        return False, ""

    now = time.time() if now is None else now
    updated_at = float(session.get("updated_at", 0) or 0)
    state = bot1_session_state(session)

    if updated_at and now - updated_at > BOT1_FALLBACK_SESSION_RESET_SECONDS:
        return True, "fallback_session_idle_timeout"

    if state in BOT1_COMPLETED_STATES and not bot1_is_closing_text(user_transcript):
        return True, "fallback_session_completed"

    return False, ""


def _first_non_blank(*values) -> str:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return ""


def bot1_request_header_value(payload: Dict[str, Any], *names: str) -> str:
    headers = payload.get("_request_context", {}).get("headers", {})
    if not isinstance(headers, dict):
        return ""
    normalized = {str(k).lower(): v for k, v in headers.items()}
    for name in names:
        value = normalized.get(name.lower())
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def bot1_missing_call_id_source_key(payload: Dict[str, Any]) -> str:
    context = payload.get("_request_context", {})
    if not isinstance(context, dict):
        context = {}

    user_agent = str(context.get("user_agent") or "").strip().lower()
    host = str(context.get("host") or "").strip().lower()
    remote_addr = str(context.get("remote_addr") or "").strip().lower()
    content_type = str(context.get("content_type") or "").strip().lower()
    source = "|".join(
        [
            host or "unknown-host",
            remote_addr or "unknown-remote",
            user_agent or "unknown-user-agent",
            content_type or "unknown-content-type",
        ]
    )
    source = re.sub(r"[^a-z0-9_.:@|/-]+", "-", source)
    return source[:180] or "unknown-source"


def bot1_is_closing_text(text: str) -> bool:
    value = _normalize_text(text)
    return value in {
        "",
        "ok",
        "okay",
        "theek hai",
        "thank you",
        "thanks",
        "okay thank you",
        "ok thank you",
        "theek hai thank you",
        "dhanyavad",
        "shukriya",
    }


def bot1_resolve_session_key(
    value: Any,
    payload: Optional[Dict[str, Any]] = None,
    active_call_sid_candidate: str = "",
    active_calls_count: int = 0,
    latest_recent_exotel_call_sid: str = "",
    latest_recent_exotel_call_age_seconds: Optional[float] = None,
    ambiguous_active_calls: bool = False,
    now: Optional[float] = None,
) -> Dict[str, str]:
    explicit_call_id = "" if value is None else str(value).strip()
    if explicit_call_id:
        return {
            "session_key": explicit_call_id,
            "session_key_source": "payload_call_id",
            "raw_call_id": explicit_call_id,
        }

    payload = payload or {}
    metadata_candidates = [
        (
            "payload_exotel_call_sid",
            _first_non_blank(
                payload.get("exotel_call_sid"),
                payload.get("exotelCallSid"),
                payload.get("call_sid"),
                payload.get("callSid"),
                payload.get("CallSid"),
            ),
        ),
        (
            "payload_stream_sid",
            _first_non_blank(
                payload.get("stream_sid"),
                payload.get("streamSid"),
                payload.get("StreamSid"),
            ),
        ),
        (
            "payload_elevenlabs_conversation_id",
            _first_non_blank(
                payload.get("elevenlabs_conversation_id"),
                payload.get("elevenLabsConversationId"),
                payload.get("conversation_id"),
                payload.get("conversationId"),
            ),
        ),
        (
            "payload_session_id",
            _first_non_blank(
                payload.get("session_id"),
                payload.get("sessionId"),
                payload.get("request_session_id"),
                payload.get("requestSessionId"),
            ),
        ),
        (
            "header_exotel_call_sid",
            bot1_request_header_value(
                payload,
                "x-exotel-call-sid",
                "x-exotel-callsid",
                "x-call-sid",
                "x-call-id",
            ),
        ),
        (
            "header_stream_sid",
            bot1_request_header_value(
                payload,
                "x-stream-sid",
                "x-streamsid",
                "x-exotel-stream-sid",
                "x-exotel-streamsid",
            ),
        ),
        (
            "header_elevenlabs_conversation_id",
            bot1_request_header_value(
                payload,
                "x-elevenlabs-conversation-id",
                "x-elevenlabs-conversationid",
                "x-conversation-id",
            ),
        ),
        (
            "header_session_id",
            bot1_request_header_value(
                payload,
                "x-session-id",
                "x-request-session-id",
            ),
        ),
    ]
    for source, candidate in metadata_candidates:
        session_key = str(candidate or "").strip()
        if session_key:
            return {
                "session_key": session_key,
                "session_key_source": source,
                "raw_call_id": "",
            }

    active_call_sid = str(active_call_sid_candidate or "").strip()
    if active_calls_count == 1 and active_call_sid:
        return {
            "session_key": active_call_sid,
            "session_key_source": "active_exotel_call_sid",
            "raw_call_id": "",
        }

    latest_call_sid = str(latest_recent_exotel_call_sid or "").strip()
    recent_age = latest_recent_exotel_call_age_seconds
    if (
        latest_call_sid
        and not ambiguous_active_calls
        and active_calls_count <= 1
        and recent_age is not None
        and recent_age <= BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS
    ):
        return {
            "session_key": latest_call_sid,
            "session_key_source": "latest_recent_exotel_call_sid",
            "raw_call_id": "",
        }

    generated = bot1_stable_missing_call_id_session_key(payload=payload, now=now)
    return {
        "session_key": generated,
        "session_key_source": "generated_missing_call_id",
        "raw_call_id": "",
    }


def bot1_stable_missing_call_id_session_key(
    payload: Optional[Dict[str, Any]] = None,
    now: Optional[float] = None,
) -> str:
    now = time.time() if now is None else now
    payload = payload or {}
    source_key = bot1_missing_call_id_source_key(payload)
    current_session = _stable_missing_call_id_sessions.get(source_key, {})
    current = str(current_session.get("session_key") or "")
    updated_at = float(current_session.get("updated_at") or 0)
    if current and now - updated_at <= BOT1_MISSING_CALL_ID_FALLBACK_TTL_SECONDS:
        current_session["updated_at"] = now
        _stable_missing_call_id_sessions[source_key] = current_session
        _stable_missing_call_id_session["session_key"] = current
        _stable_missing_call_id_session["updated_at"] = now
        return current

    generated = f"bot1-missing-call-id-{int(now * 1000)}-{uuid.uuid4().hex}"
    session = {
        "session_key": generated,
        "updated_at": now,
        "source_key": source_key,
    }
    _stable_missing_call_id_sessions[source_key] = session
    _stable_missing_call_id_session["session_key"] = generated
    _stable_missing_call_id_session["updated_at"] = now
    return generated


def bot1_fallback_call_id(value: Any, payload: Optional[Dict[str, Any]] = None) -> str:
    return bot1_resolve_session_key(value, payload).get("session_key", "")

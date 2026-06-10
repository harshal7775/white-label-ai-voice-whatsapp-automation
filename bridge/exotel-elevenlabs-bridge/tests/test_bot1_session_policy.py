import time
import unittest

from bot1_session_policy import (
    BOT1_MISSING_CALL_ID_FALLBACK_TTL_SECONDS,
    BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS,
    _stable_missing_call_id_session,
    _stable_missing_call_id_sessions,
    bot1_resolve_session_key,
    bot1_should_reset_fallback_session,
)
from bot1_state_controller import Bot1StateController


def make_session(controller, updated_at=None):
    return {
        "controller": controller,
        "missing_transcript_count": 0,
        "updated_at": time.time() if updated_at is None else updated_at,
    }


class Bot1FallbackSessionPolicyTests(unittest.TestCase):
    def test_completed_previous_session_with_missing_call_id_resets_after_idle_on_haan(self):
        controller = Bot1StateController(lead_id="lead_reset_1")
        for utterance in [
            "haan",
            "interior designing",
            "pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
            "kal 5 baje",
            "okay thank you",
        ]:
            controller.advance(utterance)
        session = make_session(controller, updated_at=time.time() - 121)

        should_reset, reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="haan",
            call_id_missing=True,
        )

        self.assertTrue(should_reset)
        self.assertEqual(reason, "fallback_session_idle_timeout")

        fresh = Bot1StateController(lead_id="lead_reset_1_fresh")
        result = fresh.advance("haan")
        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")

    def test_old_missing_call_id_session_older_than_two_minutes_resets(self):
        controller = Bot1StateController(lead_id="lead_reset_2")
        controller.advance("haan")
        controller.advance("interior designing")
        session = make_session(controller, updated_at=time.time() - 121)

        should_reset, reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="pune",
            call_id_missing=True,
        )

        self.assertTrue(should_reset)
        self.assertEqual(reason, "fallback_session_idle_timeout")

    def test_active_mid_call_within_two_minutes_continues_normally(self):
        controller = Bot1StateController(lead_id="lead_reset_3")
        controller.advance("haan")
        controller.advance("interior designing")
        session = make_session(controller, updated_at=time.time() - 10)

        should_reset, reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="pune",
            call_id_missing=True,
        )

        self.assertFalse(should_reset)
        self.assertEqual(reason, "")

    def test_recent_call_summary_with_thank_you_does_not_reset(self):
        controller = Bot1StateController(lead_id="lead_reset_recent")
        for utterance in [
            "haan",
            "interior designing",
            "pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
            "kal 5 baje",
        ]:
            controller.advance(utterance)
        self.assertEqual(controller.current_state, "call_summary")
        session = make_session(controller)

        should_reset, reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="okay thank you",
            call_id_missing=True,
        )

        self.assertFalse(should_reset)
        self.assertEqual(reason, "")

    def test_recent_closeout_ack_or_silence_does_not_reset(self):
        for closing_text in ["okay", "thank you", ""]:
            with self.subTest(closing_text=closing_text):
                controller = Bot1StateController(lead_id="lead_closeout_guard")
                for utterance in [
                    "haan",
                    "interior designing",
                    "pune",
                    "manually",
                    "dono",
                    "dono",
                    "kal",
                    "haan",
                    "kal 5 baje",
                ]:
                    controller.advance(utterance)
                session = make_session(controller)

                should_reset, reason = bot1_should_reset_fallback_session(
                    session=session,
                    user_transcript=closing_text,
                    call_id_missing=True,
                )

                self.assertFalse(should_reset)
                self.assertEqual(reason, "")

    def test_previous_call_summary_with_hello_resets_after_idle(self):
        controller = Bot1StateController(lead_id="lead_reset_4")
        for utterance in [
            "haan",
            "interior designing",
            "pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
            "kal 5 baje",
        ]:
            controller.advance(utterance)
        self.assertEqual(controller.current_state, "call_summary")
        session = make_session(controller, updated_at=time.time() - 121)

        should_reset, reason = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="hello",
            call_id_missing=True,
        )

        self.assertTrue(should_reset)
        self.assertEqual(reason, "fallback_session_idle_timeout")

    def test_full_no_call_id_live_like_flow_still_reaches_completed(self):
        controller = Bot1StateController(lead_id="lead_reset_5")
        turns = [
            ("hello", "Haan ji. Toh aapka business kis type ka hai?"),
            ("interior designing", "Achha, Interior Designing! Nice. Aur aapka business kon se city mein hai?"),
            ("Pune", "Pune mein. Thik hai. Abhi leads kahan se aa rahi hain aapko?"),
            ("manually", "Samajh gaya. Sabse bada issue kya hai, leads ki quality, follow up, ya dono?"),
            ("dono", "Haan, yeh dono hi common problem hai. Toh aapko mainly kisme help chahiye, ads, automation, ya dono?"),
            ("dono", "Thik hai. Aur kab se start karna chahenge aap?"),
            ("kal", "Noted. Yeh decision aap hi lete hain, ya koi aur bhi involved hai?"),
            ("haan", "Achha, thik hai. Hamari Team aapse kab connect kare toh sahi rahega?"),
            ("kal 5 baje", "Perfect. Saari details note kar li hain. Hamari team aapse jald connect karegi. Thank you!"),
            ("okay thank you", "Thank you."),
        ]

        for utterance, expected_reply in turns:
            result = controller.advance(utterance)
            self.assertEqual(result["exact_next_question"], expected_reply)

        self.assertEqual(result["current_state"], "completed")

    def test_fresh_no_call_id_session_does_not_jump_to_callback(self):
        stale = Bot1StateController(lead_id="lead_reset_6_stale")
        for utterance in [
            "haan",
            "interior designing",
            "pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
            "kal 5 baje",
            "okay thank you",
        ]:
            stale.advance(utterance)
        session = make_session(stale, updated_at=time.time() - 121)

        should_reset, _ = bot1_should_reset_fallback_session(
            session=session,
            user_transcript="ji haan",
            call_id_missing=True,
        )
        self.assertTrue(should_reset)

        fresh = Bot1StateController(lead_id="lead_reset_6_fresh")
        result = fresh.advance("ji haan")
        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")
        self.assertNotEqual(result["exact_next_question"], "Best callback time kya rahega?")


class Bot1SessionIdentityTests(unittest.TestCase):
    def setUp(self):
        _stable_missing_call_id_session["session_key"] = ""
        _stable_missing_call_id_session["updated_at"] = 0.0
        _stable_missing_call_id_sessions.clear()

    def test_elevenlabs_conversation_header_is_session_key(self):
        identity = bot1_resolve_session_key(
            "",
            {
                "_request_context": {
                    "headers": {
                        "X-ElevenLabs-Conversation-Id": "conv-live-123",
                    }
                }
            },
        )

        self.assertEqual(identity["session_key"], "conv-live-123")
        self.assertEqual(
            identity["session_key_source"], "header_elevenlabs_conversation_id"
        )

    def test_missing_call_id_and_one_active_call_uses_active_call_sid(self):
        identity = bot1_resolve_session_key(
            "",
            {
                "_request_context": {
                    "headers": {},
                    "user_agent": "ElevenLabs",
                    "host": "voice.ylo.co.in",
                }
            },
            active_call_sid_candidate="a50b8162d5562d1713d180800c0c1a68",
            active_calls_count=1,
        )

        self.assertEqual(
            identity["session_key"], "a50b8162d5562d1713d180800c0c1a68"
        )
        self.assertEqual(identity["session_key_source"], "active_exotel_call_sid")

    def test_missing_call_id_active_call_preserves_state_across_turns(self):
        sessions = {}

        def advance_for(transcript):
            identity = bot1_resolve_session_key(
                "",
                {"_request_context": {"headers": {}}},
                active_call_sid_candidate="a50b8162d5562d1713d180800c0c1a68",
                active_calls_count=1,
            )
            key = identity["session_key"]
            controller = sessions.get(key)
            if controller is None:
                controller = Bot1StateController(conversation_id=key)
                sessions[key] = controller
            return key, controller.advance(transcript)

        key1, turn1 = advance_for("Ji haan bolo")
        key2, turn2 = advance_for("interior business")
        key3, turn3 = advance_for("Pune")

        self.assertEqual(key1, "a50b8162d5562d1713d180800c0c1a68")
        self.assertEqual(key1, key2)
        self.assertEqual(key2, key3)
        self.assertEqual(turn1["current_state"], "business_category")
        self.assertEqual(turn1["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")
        self.assertEqual(turn2["current_state"], "city_or_area")
        self.assertEqual(turn2["exact_next_question"], "Achha, Interior Designing! Nice. Aur aapka business kon se city mein hai?")
        self.assertEqual(turn3["current_state"], "current_lead_process")
        self.assertEqual(
            turn3["exact_next_question"],
            "Pune mein. Thik hai. Abhi leads kahan se aa rahi hain aapko?",
        )

    def test_missing_call_id_uses_latest_recent_call_sid_when_active_candidate_unavailable(self):
        identity = bot1_resolve_session_key(
            "",
            {"_request_context": {"headers": {}}},
            active_call_sid_candidate="",
            active_calls_count=0,
            latest_recent_exotel_call_sid="f802cea428322d756bf33937cf3a1a68",
            latest_recent_exotel_call_age_seconds=5.0,
        )

        self.assertEqual(
            identity["session_key"], "f802cea428322d756bf33937cf3a1a68"
        )
        self.assertEqual(
            identity["session_key_source"], "latest_recent_exotel_call_sid"
        )

    def test_missing_call_id_latest_recent_call_preserves_state_across_turns(self):
        sessions = {}

        def advance_for(transcript):
            identity = bot1_resolve_session_key(
                "",
                {"_request_context": {"headers": {}}},
                active_call_sid_candidate="",
                active_calls_count=0,
                latest_recent_exotel_call_sid="f802cea428322d756bf33937cf3a1a68",
                latest_recent_exotel_call_age_seconds=7.0,
            )
            key = identity["session_key"]
            controller = sessions.get(key)
            if controller is None:
                controller = Bot1StateController(conversation_id=key)
                sessions[key] = controller
            return key, controller.advance(transcript)

        key1, turn1 = advance_for("Ji haan bolo")
        key2, turn2 = advance_for("interior business")
        key3, turn3 = advance_for("Pune")

        self.assertEqual(key1, "f802cea428322d756bf33937cf3a1a68")
        self.assertEqual(key1, key2)
        self.assertEqual(key2, key3)
        self.assertEqual(turn1["current_state"], "business_category")
        self.assertEqual(turn1["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")
        self.assertEqual(turn2["current_state"], "city_or_area")
        self.assertEqual(turn2["exact_next_question"], "Achha, Interior Designing! Nice. Aur aapka business kon se city mein hai?")
        self.assertEqual(turn3["current_state"], "current_lead_process")
        self.assertEqual(
            turn3["exact_next_question"],
            "Pune mein. Thik hai. Abhi leads kahan se aa rahi hain aapko?",
        )

    def test_two_explicit_call_id_values_do_not_share_state(self):
        sessions = {}

        def advance_for(call_id, transcript):
            identity = bot1_resolve_session_key(call_id, {})
            key = identity["session_key"]
            controller = sessions.get(key)
            if controller is None:
                controller = Bot1StateController(conversation_id=key)
                sessions[key] = controller
            return key, controller.advance(transcript)

        key_a, turn_a1 = advance_for("explicit-a", "Ji haan bolo")
        _, turn_a2 = advance_for("explicit-a", "interior designing")
        key_b, turn_b1 = advance_for("explicit-b", "Ji haan bolo")

        self.assertEqual(key_a, "explicit-a")
        self.assertEqual(key_b, "explicit-b")
        self.assertEqual(turn_a1["current_state"], "business_category")
        self.assertEqual(turn_a1["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")
        self.assertEqual(turn_a2["current_state"], "city_or_area")
        self.assertEqual(turn_a2["exact_next_question"], "Achha, Interior Designing! Nice. Aur aapka business kon se city mein hai?")
        self.assertEqual(turn_b1["current_state"], "business_category")
        self.assertEqual(turn_b1["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")

    def test_no_active_call_generated_fallback_is_stable_with_ttl(self):
        payload = {
            "_request_context": {
                "headers": {},
                "user_agent": "ElevenLabs",
                "host": "voice.ylo.co.in",
            }
        }
        first = bot1_resolve_session_key(
            "",
            payload,
            now=1000.0,
        )
        second = bot1_resolve_session_key(
            "",
            payload,
            now=1000.0 + BOT1_MISSING_CALL_ID_FALLBACK_TTL_SECONDS - 1,
        )
        third = bot1_resolve_session_key(
            "",
            payload,
            now=1000.0 + (BOT1_MISSING_CALL_ID_FALLBACK_TTL_SECONDS * 2),
        )

        self.assertEqual(first["session_key_source"], "generated_missing_call_id")
        self.assertEqual(second["session_key_source"], "generated_missing_call_id")
        self.assertEqual(first["session_key"], second["session_key"])
        self.assertNotEqual(second["session_key"], third["session_key"])
        self.assertNotEqual(first["session_key"], "elevenlabs-preview-active")
        self.assertNotEqual(second["session_key"], "elevenlabs-preview-active")

    def test_generated_fallback_only_when_no_explicit_id_and_no_recent_sid_exists(self):
        identity = bot1_resolve_session_key(
            "",
            {"_request_context": {"headers": {}}},
            active_call_sid_candidate="",
            active_calls_count=0,
            latest_recent_exotel_call_sid="",
            latest_recent_exotel_call_age_seconds=None,
            now=2000.0,
        )

        self.assertEqual(identity["session_key_source"], "generated_missing_call_id")
        self.assertTrue(identity["session_key"].startswith("bot1-missing-call-id-"))

    def test_ambiguous_active_calls_do_not_use_latest_recent_call_sid(self):
        identity = bot1_resolve_session_key(
            "",
            {"_request_context": {"headers": {}}},
            active_call_sid_candidate="",
            active_calls_count=2,
            latest_recent_exotel_call_sid="f802cea428322d756bf33937cf3a1a68",
            latest_recent_exotel_call_age_seconds=1.0,
            ambiguous_active_calls=True,
            now=3000.0,
        )

        self.assertEqual(identity["session_key_source"], "generated_missing_call_id")
        self.assertNotEqual(
            identity["session_key"], "f802cea428322d756bf33937cf3a1a68"
        )

    def test_stale_latest_recent_call_sid_uses_generated_fallback(self):
        identity = bot1_resolve_session_key(
            "",
            {"_request_context": {"headers": {}}},
            active_call_sid_candidate="",
            active_calls_count=0,
            latest_recent_exotel_call_sid="f802cea428322d756bf33937cf3a1a68",
            latest_recent_exotel_call_age_seconds=(
                BOT1_RECENT_EXOTEL_CALL_TTL_SECONDS + 1
            ),
            now=4000.0,
        )

        self.assertEqual(identity["session_key_source"], "generated_missing_call_id")

    def test_two_different_calls_do_not_share_controller_state(self):
        sessions = {}

        def advance_for(payload, transcript):
            identity = bot1_resolve_session_key("", payload)
            key = identity["session_key"]
            controller = sessions.get(key)
            if controller is None:
                controller = Bot1StateController(conversation_id=key)
                sessions[key] = controller
            return key, controller.advance(transcript)

        call_a = {
            "_request_context": {
                "headers": {"X-ElevenLabs-Conversation-Id": "conv-a"}
            }
        }
        call_b = {
            "_request_context": {
                "headers": {"X-ElevenLabs-Conversation-Id": "conv-b"}
            }
        }

        key_a, result_a = advance_for(call_a, "Ji haan bolo")
        self.assertEqual(key_a, "conv-a")
        self.assertEqual(result_a["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")

        _, result_a = advance_for(call_a, "interior designing")
        self.assertEqual(result_a["current_state"], "city_or_area")
        self.assertEqual(result_a["exact_next_question"], "Achha, Interior Designing! Nice. Aur aapka business kon se city mein hai?")

        key_b, result_b = advance_for(call_b, "Ji haan bolo")
        self.assertEqual(key_b, "conv-b")
        self.assertEqual(result_b["current_state"], "business_category")
        self.assertEqual(result_b["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")

    def test_fresh_call_starts_at_business_category_after_first_haan(self):
        identity = bot1_resolve_session_key(
            "",
            {
                "_request_context": {
                    "headers": {"X-ElevenLabs-Conversation-Id": "conv-fresh"}
                }
            },
        )
        controller = Bot1StateController(conversation_id=identity["session_key"])

        result = controller.advance("Ji haan bolo")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["exact_next_question"], "Haan ji. Toh aapka business kis type ka hai?")


if __name__ == "__main__":
    unittest.main()







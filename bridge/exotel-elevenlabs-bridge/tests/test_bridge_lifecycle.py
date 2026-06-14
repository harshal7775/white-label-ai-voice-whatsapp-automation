import asyncio
import base64
import json
import os
import unittest
import urllib.parse
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

try:
    import bridge as bridge_module
    from bridge import BridgeConfig, ConversationBridge
    from bot1_state_controller import Bot1StateController
    from bot1_session_policy import _stable_missing_call_id_sessions
    BRIDGE_IMPORT_ERROR = ""
except Exception as exc:  # pragma: no cover - environment-dependent
    BridgeConfig = None
    ConversationBridge = None
    Bot1StateController = None
    _stable_missing_call_id_sessions = None
    BRIDGE_IMPORT_ERROR = str(exc)


class DummyWebSocket:
    def __init__(self):
        self.closed = False
        self.sent_messages = []

    def close(self):
        self.closed = True

    def send(self, message):
        self.sent_messages.append(message)


class DummyCallLogger:
    def __init__(self):
        self.bridge_messages = []

    def log_bridge(self, message, _level="INFO"):
        self.bridge_messages.append(message)

    def log_transcript(self, _speaker, _text):
        pass

    def log_elevenlabs(self, _message, _level="INFO"):
        pass

    def close(self):
        pass


class DummyElevenLabsClient:
    def __init__(self):
        self.sent_tool_results = []

    async def send_client_tool_result(self, tool_call_id, result, is_error=False):
        self.sent_tool_results.append(
            {
                "tool_call_id": tool_call_id,
                "result": result,
                "is_error": is_error,
            }
        )


class DummyAsyncWebSocket:
    def __init__(self):
        self.sent_messages = []

    async def send(self, message):
        self.sent_messages.append(message)


class DummyOpenAiResponse:
    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _traceback):
        return False

    def read(self):
        return json.dumps(
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"reply": "Business type kya hai?"}
                            )
                        }
                    }
                ]
            }
        ).encode("utf-8")


class DummyAudioBuffer:
    def __init__(self):
        self.items = []

    def put(self, item):
        self.items.append(item)


class DummyTTSResponse:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _traceback):
        return False

    def read(self, _size):
        return self.chunks.pop(0) if self.chunks else b""


@unittest.skipUnless(BridgeConfig and ConversationBridge, BRIDGE_IMPORT_ERROR or "bridge import unavailable")
class BridgeLifecycleTests(unittest.TestCase):
    def setUp(self):
        config = BridgeConfig(
            elevenlabs_agent_id="agent_test",
            elevenlabs_api_key="",
        )
        self.bridge = ConversationBridge(config)
        self.bridge.active = True
        self.bridge.start_time = 1.0
        self.bridge.stream_sid = "stream_test"
        self.bridge.call_sid = "call_test"
        self.bridge.exotel_ws = DummyWebSocket()
        self.bridge.call_logger = DummyCallLogger()
        self.bridge.user_audio_buffer = DummyAudioBuffer()
        self.bridge.metadata = SimpleNamespace(sample_rate=16000)

    def test_agent_response_does_not_close_exotel_socket(self):
        asyncio.run(
            self.bridge._handle_elevenlabs_message(
                {
                    "type": "agent_response",
                    "agent_response_event": {
                        "agent_response": "Hello, mai Y L O team se bol raha hoon."
                    },
                }
            )
        )

        self.assertTrue(self.bridge.active)
        self.assertFalse(self.bridge.exotel_ws.closed)
        self.assertGreater(self.bridge.first_agent_response_at, 0.0)
        self.assertEqual(self.bridge.first_user_transcript_at, 0.0)

    def test_exotel_playback_uses_20ms_frames(self):
        self.assertEqual(bridge_module.EXOTEL_PLAYBACK_FRAME_DURATION_S, 0.02)

    def test_user_transcript_marks_first_transcript_time(self):
        asyncio.run(
            self.bridge._handle_elevenlabs_message(
                {
                    "type": "user_transcript",
                    "user_transcription_event": {
                        "user_transcript": "haan boliye"
                    },
                }
            )
        )

        self.assertEqual(self.bridge.last_user_transcript, "haan boliye")
        self.assertGreater(self.bridge.first_user_transcript_at, 0.0)

    def test_realtime_stt_client_sends_raw_audio_without_agent_message(self):
        client = bridge_module.ElevenLabsRealtimeSTTClient(api_key="test")
        client.ws = DummyAsyncWebSocket()
        client.connected = True

        asyncio.run(client.send_audio("YWJj"))

        self.assertEqual(len(client.ws.sent_messages), 1)
        payload = json.loads(client.ws.sent_messages[0])
        self.assertEqual(payload["message_type"], "input_audio_chunk")
        self.assertEqual(payload["audio_base_64"], "YWJj")
        self.assertNotIn("user_audio_chunk", payload)

    def test_realtime_stt_url_biases_common_business_categories(self):
        client = bridge_module.ElevenLabsRealtimeSTTClient(api_key="test")

        query = urllib.parse.parse_qs(urllib.parse.urlparse(client.ws_url).query)

        self.assertIn("interior designing", query["keyterms"])
        self.assertIn("digital marketing", query["keyterms"])
        self.assertIn("salon", query["keyterms"])

    def test_committed_transcript_uses_direct_controller_reply(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_direct_voice_enabled = True
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")
        direct_tts = AsyncMock()
        self.bridge._speak_direct_text = direct_tts

        async def run_turn():
            await self.bridge._handle_realtime_stt_message(
                {
                    "message_type": "committed_transcript",
                    "text": "haan",
                }
            )
            tasks = list(self.bridge.direct_reply_tasks)
            if tasks:
                await asyncio.gather(*tasks)
            else:
                await asyncio.sleep(0)

        asyncio.run(run_turn())

        self.assertEqual(
            self.bridge.last_safe_result["response_path"],
            "direct_stt_controller_tts",
        )
        self.assertEqual(
            self.bridge.last_safe_result["spoken_reply"],
            "हाँ जी। तो आपका business किस type का है?",
        )
        self.assertEqual(
            self.bridge.last_safe_result["current_state_before"],
            "confirm_enquiry",
        )
        self.assertEqual(
            self.bridge.last_safe_result["current_state_after"],
            "business_category",
        )
        self.assertFalse(self.bridge.last_safe_result["used_openai_api"])
        direct_tts.assert_awaited_once_with(
            "हाँ जी। तो आपका business किस type का है?"
        )

    def test_direct_tts_stream_queues_pcm_for_exotel(self):
        self.bridge.config.elevenlabs_api_key = "test-key"
        self.bridge.metadata = SimpleNamespace(sample_rate=8000)
        self.bridge.agent_audio_buffer = DummyAudioBuffer()
        self.bridge.direct_tts_config = {
            "voice_id": "voice_test",
            "model_id": "eleven_flash_v2_5",
        }
        pcm_16khz = b"\x00\x00" * 1600

        with patch.object(
            bridge_module.urllib.request,
            "urlopen",
            return_value=DummyTTSResponse([pcm_16khz]),
        ) as urlopen_mock:
            self.bridge._stream_direct_tts_sync(
                "Test reply",
                self.bridge.direct_audio_generation,
            )

        self.assertTrue(self.bridge.agent_audio_buffer.items)
        self.assertGreater(
            sum(len(item) for item in self.bridge.agent_audio_buffer.items),
            0,
        )
        request_obj = urlopen_mock.call_args.args[0]
        self.assertIn("output_format=pcm_16000", request_obj.full_url)
        self.assertIn("/v1/text-to-speech/voice_test/stream", request_obj.full_url)

    def test_direct_tts_text_uses_pronunciation_safe_rendering(self):
        self.assertEqual(
            bridge_module.prepare_direct_tts_text(
                "ठीक है। और आपका business किस शहर में है?"
            ),
            "ठीक है। और आपका business किस शहर में है?",
        )
        self.assertEqual(
            bridge_module.prepare_direct_tts_text(
                "ठीक है। सबसे बड़ी परेशानी क्या है?"
            ),
            "ठीक है। सबसे बड़ी परेशानी क्या है?",
        )
        self.assertEqual(
            bridge_module.prepare_direct_tts_text(
                "हाँ, यह दोनों ही common problem है। तो mainly किसमें help चाहिए?"
            ),
            "जी, दोनों ही आम समस्याएँ हैं। तो mainly किसमें help चाहिए?",
        )
        self.assertEqual(
            bridge_module.prepare_direct_tts_text(
                "Hamari Team aapse kab connect kare toh sahi rahega?"
            ),
            "हमारी टीम आपसे कब कनेक्ट करे तो सही रहेगा?",
        )

    def test_direct_tts_intro_uses_single_language_script(self):
        controller_text = (
            "Hello, Your Local Online team से बोल रहा हूँ। Marketing enquiry के "
            "regarding call किया था। क्या अभी बात कर सकते हैं?"
        )

        self.assertEqual(
            bridge_module.prepare_direct_tts_text(controller_text),
            "हेलो। योर लोकल ऑनलाइन टीम से बोल रहा हूँ। मार्केटिंग इन्क्वायरी के "
            "बारे में कॉल किया था। क्या अभी बात कर सकते हैं?",
        )

    def test_direct_path_closes_only_after_closeout_audio_is_queued(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_direct_voice_enabled = True
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")
        direct_tts = AsyncMock()
        self.bridge._speak_direct_text = direct_tts

        for transcript in [
            "haan",
            "interior designing",
            "Pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
        ]:
            asyncio.run(self.bridge._process_direct_transcript(transcript))

        self.assertFalse(self.bridge.direct_close_after_playback)
        asyncio.run(self.bridge._process_direct_transcript("kal 5 baje"))

        self.assertTrue(self.bridge.last_safe_result["conversation_completed"])
        self.assertTrue(self.bridge.last_safe_result["should_end_call"])
        self.assertTrue(self.bridge.last_safe_result["end_call"])
        self.assertTrue(self.bridge.direct_close_after_playback)
        self.assertFalse(self.bridge.exotel_ws.closed)

    def test_post_greeting_user_audio_is_tracked_without_closing(self):
        self.bridge.first_agent_audio_sent_at = 2.0
        payload = base64.b64encode(b"\x00\x01\x02\x03").decode()

        self.bridge.process_exotel_audio(payload, chunk=1, timestamp="20")

        self.assertTrue(self.bridge.active)
        self.assertFalse(self.bridge.exotel_ws.closed)
        self.assertGreater(self.bridge.first_user_audio_at, 0.0)
        self.assertGreater(self.bridge.first_user_audio_after_agent_at, 0.0)
        self.assertEqual(len(self.bridge.user_audio_buffer.items), 1)

    def test_turn_latency_breakdown_is_logged(self):
        payload = base64.b64encode(b"\x00\x01\x02\x03").decode()

        self.bridge.process_exotel_audio(payload, chunk=1, timestamp="20")
        asyncio.run(
            self.bridge._handle_elevenlabs_message(
                {
                    "type": "user_transcript",
                    "user_transcription_event": {
                        "user_transcript": "interior designing"
                    },
                }
            )
        )
        asyncio.run(
            self.bridge._handle_elevenlabs_message(
                {
                    "type": "agent_response",
                    "agent_response_event": {
                        "agent_response": "Aapka business kis city mein hai?"
                    },
                }
            )
        )
        self.bridge._send_media_to_exotel(payload)

        latency_logs = [
            message
            for message in self.bridge.call_logger.bridge_messages
            if "TURN_LATENCY" in message
        ]
        self.assertEqual(len(latency_logs), 1)
        self.assertIn("stt_wait_ms", latency_logs[0])
        self.assertIn("transcript_to_agent_response_ms", latency_logs[0])
        self.assertIn("tts_first_audio_wait_ms", latency_logs[0])
        self.assertIn("total_first_audio_to_reply_audio_ms", latency_logs[0])

    def test_audio_after_transcript_does_not_make_stt_wait_negative(self):
        self.bridge.current_turn_latency = {
            "turn_id": 1,
            "first_user_audio_at": 10.0,
            "last_user_audio_at": 11.0,
            "user_transcript_at": 12.0,
        }

        self.bridge._start_or_update_turn_audio(13.0, chunk=9, timestamp="13000")

        self.assertEqual(self.bridge.current_turn_latency["last_user_audio_at"], 11.0)

    def test_bot1_client_tool_result_matches_webhook_contract(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_state_controller_tool_name = "bot1_next_question"
        self.bridge.elevenlabs = DummyElevenLabsClient()
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")

        asyncio.run(
            self.bridge._handle_client_tool_call(
                "bot1_next_question",
                "tool_call_1",
                {"user_transcript": "haan bolo"},
            )
        )

        self.assertEqual(len(self.bridge.elevenlabs.sent_tool_results), 1)
        sent = self.bridge.elevenlabs.sent_tool_results[0]
        self.assertFalse(sent["is_error"])
        self.assertEqual(sent["tool_call_id"], "tool_call_1")
        result = self.bridge.last_safe_result
        self.assertEqual(result["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")
        self.assertEqual(result["exact_next_question"], result["spoken_reply"])
        self.assertTrue(result["tool_ok"])
        self.assertFalse(result["used_openai_api"])
        self.assertEqual(result["current_state"], "business_category")
        self.assertIn("captured_fields", result)
        self.assertIn("latency_ms", result)
        self.assertIn("client_tool_ms", result)
        self.assertIn("client_tool_received_at", result)
        self.assertIn("client_tool_result_sent_at", result)
        self.assertEqual(sent["result"]["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")

    def test_bot1_client_tool_ignores_openai_env_for_live_turns(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_state_controller_tool_name = "bot1_next_question"
        self.bridge.elevenlabs = DummyElevenLabsClient()
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")

        env = {
            "OPENAI_API_KEY": "test-key",
            "BOT1_OPENAI_REWRITE_ENABLED": "true",
            "BOT1_OPENAI_REWRITE_TIMEOUT_MS": "500",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            bridge_module.urllib.request,
            "urlopen",
            side_effect=AssertionError("OpenAI must not be called in live Bot1 turns"),
        ) as urlopen_mock:
            asyncio.run(
                self.bridge._handle_client_tool_call(
                    "bot1_next_question",
                    "tool_call_no_openai",
                    {"user_transcript": "haan bolo"},
                )
            )

        result = self.bridge.last_safe_result
        self.assertEqual(result["deterministic_base_reply"], "हाँ जी। तो आपका business किस type का है?")
        self.assertEqual(result["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")
        self.assertFalse(result["used_openai_api"])
        self.assertFalse(result["openai_available"])
        self.assertEqual(result["openai_model"], "")
        self.assertEqual(self.bridge.elevenlabs.sent_tool_results[0]["result"]["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")
        urlopen_mock.assert_not_called()

    def test_bot1_client_tool_uses_last_transcript_without_call_id_or_conversation_id(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_state_controller_tool_name = "bot1_next_question"
        self.bridge.elevenlabs = DummyElevenLabsClient()
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")
        self.bridge.last_user_transcript = "interior designing"

        asyncio.run(
            self.bridge._handle_client_tool_call(
                "bot1_next_question",
                "tool_call_2",
                {},
            )
        )

        sent = self.bridge.elevenlabs.sent_tool_results[0]
        result = self.bridge.last_safe_result
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["spoken_reply"], "हाँ जी। तो और आपका business किस शहर में है?")
        self.assertTrue(result["tool_ok"])
        self.assertFalse(result["used_openai_api"])
        self.assertEqual(sent["result"]["spoken_reply"], "हाँ जी। तो और आपका business किस शहर में है?")

    def test_bot1_client_tool_full_flow_reaches_final_close(self):
        self.bridge.config.bot1_state_controller_enabled = True
        self.bridge.config.bot1_state_controller_tool_name = "bot1_next_question"
        self.bridge.elevenlabs = DummyElevenLabsClient()
        self.bridge.bot1_controller = Bot1StateController(conversation_id="")

        turns = [
            ("haan", "हाँ जी। तो आपका business किस type का है?"),
            ("interior designing", "ठीक है। और आपका business किस शहर में है?"),
            ("Pune", "ठीक है। अभी leads कहाँ से आ रही हैं आपको?"),
            ("manually", "ठीक है। सबसे बड़ी परेशानी क्या है, leads की quality, follow-up, या दोनों?"),
            ("dono", "हाँ, यह दोनों ही common problem है। तो mainly किसमें help चाहिए, ads, automation, या दोनों?"),
            ("dono", "ठीक है। और कब से start करना चाहेंगे?"),
            ("kal", "Noted. यह decision आप ही लेते हैं, या कोई और भी involved है?"),
            ("haan", "Hamari Team aapse kab connect kare toh sahi rahega?"),
            ("kal 5 baje", "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।"),
        ]
        for index, (transcript, expected_question) in enumerate(turns, start=1):
            asyncio.run(
                self.bridge._handle_client_tool_call(
                    "bot1_next_question",
                    f"tool_call_full_{index}",
                    {"user_transcript": transcript},
                )
            )
            self.assertEqual(self.bridge.last_safe_result["spoken_reply"], expected_question)
            sent = self.bridge.elevenlabs.sent_tool_results[-1]
            self.assertEqual(sent["result"]["spoken_reply"], expected_question)

        result = self.bridge.last_safe_result
        self.assertEqual(result["current_state"], "call_summary")
        self.assertEqual(
            result["spoken_reply"],
            "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।",
        )
        self.assertEqual(result["exact_next_question"], result["spoken_reply"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])
        self.assertTrue(result["tool_ok"])
        self.assertFalse(result["used_openai_api"])


@unittest.skipUnless(BridgeConfig and ConversationBridge, BRIDGE_IMPORT_ERROR or "bridge import unavailable")
class Bot1EndpointSessionIdentityTests(unittest.TestCase):
    def setUp(self):
        bridge_module.bot1_tool_sessions.clear()
        _stable_missing_call_id_sessions.clear()
        self.active_context_patch = patch.object(
            bridge_module,
            "bot1_active_call_context",
            return_value={
                "active_call_sid_candidate": "",
                "active_calls_count": 0,
                "latest_recent_exotel_call_sid": "",
                "latest_recent_exotel_call_age_seconds": None,
                "ambiguous_active_calls": False,
            },
        )
        self.active_context_patch.start()
        self.client = bridge_module.app.test_client()

    def tearDown(self):
        self.active_context_patch.stop()
        bridge_module.bot1_tool_sessions.clear()
        _stable_missing_call_id_sessions.clear()

    def post_next(self, payload, headers=None):
        req_headers = {"Content-Type": "application/json", "X-Test-Request": "true"}
        if headers:
            req_headers.update(headers)
        response = self.client.post(
            "/bot1/openai-brain/next",
            data=json.dumps(payload),
            headers=req_headers,
        )
        self.assertEqual(response.status_code, 200)
        return json.loads(response.get_data(as_text=True))

    def test_fresh_conversation_id_call_starts_at_business_category_after_haan(self):
        result = self.post_next(
            {"user_transcript": "Ji haan bolo"},
            headers={"X-ElevenLabs-Conversation-Id": "conv-fresh-1"},
        )

        self.assertEqual(result["session_key"], "conv-fresh-1")
        self.assertEqual(
            result["session_key_source"], "header_elevenlabs_conversation_id"
        )
        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")

    def test_two_live_conversations_do_not_share_bot1_state(self):
        first_id = "conv-live-a"
        second_id = "conv-live-b"

        first = self.post_next(
            {"user_transcript": "Ji haan bolo"},
            headers={"X-ElevenLabs-Conversation-Id": first_id},
        )
        self.assertEqual(first["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")

        first = self.post_next(
            {"user_transcript": "interior designing"},
            headers={"X-ElevenLabs-Conversation-Id": first_id},
        )
        self.assertEqual(first["current_state"], "city_or_area")
        self.assertEqual(first["spoken_reply"], "ठीक है। और आपका business किस शहर में है?")

        second = self.post_next(
            {"user_transcript": "Ji haan bolo"},
            headers={"X-ElevenLabs-Conversation-Id": second_id},
        )
        self.assertEqual(second["session_key"], second_id)
        self.assertEqual(second["current_state"], "business_category")
        self.assertEqual(second["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")

    def test_blank_call_id_three_turns_reuses_fallback_session(self):
        first = self.post_next(
            {"call_id": "", "user_transcript": "haan"},
            headers={"User-Agent": "ElevenLabs"},
        )
        second = self.post_next(
            {"call_id": "", "user_transcript": "interior designing"},
            headers={"User-Agent": "ElevenLabs"},
        )
        third = self.post_next(
            {"call_id": "", "user_transcript": "Pune"},
            headers={"User-Agent": "ElevenLabs"},
        )

        self.assertEqual(first["current_state"], "business_category")
        self.assertEqual(first["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")
        self.assertTrue(first["session_created"])
        self.assertFalse(first["session_reused"])

        self.assertEqual(second["session_key"], first["session_key"])
        self.assertEqual(second["current_state_before"], "business_category")
        self.assertEqual(second["current_state"], "city_or_area")
        self.assertEqual(second["spoken_reply"], "ठीक है। और आपका business किस शहर में है?")
        self.assertEqual(
            second["captured_fields_after"]["business_category"],
            "interior",
        )
        self.assertFalse(second["session_created"])
        self.assertTrue(second["session_reused"])

        self.assertEqual(third["session_key"], first["session_key"])
        self.assertEqual(third["current_state_before"], "city_or_area")
        self.assertEqual(third["current_state"], "current_lead_process")
        self.assertEqual(
            third["spoken_reply"],
            "ठीक है। अभी leads कहाँ से आ रही हैं आपको?",
        )
        self.assertEqual(third["captured_fields_after"]["city_or_area"], "Pune")
        self.assertTrue(third["session_reused"])

        self.assertEqual(first["session_key_source"], "generated_missing_call_id")
        self.assertEqual(second["session_key_source"], "generated_missing_call_id")
        self.assertEqual(third["session_key_source"], "generated_missing_call_id")
        self.assertNotEqual(first["session_key"], "elevenlabs-preview-active")

    def test_blank_call_id_immediate_thank_you_after_summary_does_not_restart(self):
        turns = [
            "haan",
            "interior designing",
            "Pune",
            "manually",
            "dono",
            "dono",
            "kal",
            "haan",
            "kal 5 baje",
        ]
        result = None
        for turn in turns:
            result = self.post_next(
                {"call_id": "", "user_transcript": turn},
                headers={"User-Agent": "ElevenLabs"},
            )

        self.assertEqual(result["current_state"], "call_summary")
        session_key = result["session_key"]

        final = self.post_next(
            {"call_id": "", "user_transcript": "okay thank you"},
            headers={"User-Agent": "ElevenLabs"},
        )

        self.assertEqual(final["session_key"], session_key)
        self.assertEqual(final["current_state_before"], "call_summary")
        self.assertEqual(final["current_state"], "completed")
        self.assertEqual(final["spoken_reply"], "ठीक है।")
        self.assertTrue(final["session_reused"])
        self.assertFalse(final["session_created"])
        self.assertFalse(final["session_reset"])

    def test_blank_call_id_idle_over_two_minutes_starts_fresh_session(self):
        first = self.post_next(
            {"call_id": "", "user_transcript": "haan"},
            headers={"User-Agent": "ElevenLabs"},
        )
        old_key = first["session_key"]
        self.assertEqual(first["current_state"], "business_category")

        bridge_module.bot1_tool_sessions[old_key]["updated_at"] -= 121
        for session in _stable_missing_call_id_sessions.values():
            session["updated_at"] -= 121

        fresh = self.post_next(
            {"call_id": "", "user_transcript": "haan"},
            headers={"User-Agent": "ElevenLabs"},
        )

        self.assertNotEqual(fresh["session_key"], old_key)
        self.assertTrue(fresh["session_created"])
        self.assertFalse(fresh["session_reused"])
        self.assertEqual(fresh["current_state_before"], "")
        self.assertEqual(fresh["current_state"], "business_category")
        self.assertEqual(fresh["spoken_reply"], "हाँ जी। तो आपका business किस type का है?")

    def test_blank_call_id_does_not_generate_new_fallback_id_per_turn(self):
        keys = []
        for transcript in ["haan", "interior designing", "Pune"]:
            result = self.post_next(
                {"call_id": "", "user_transcript": transcript},
                headers={"User-Agent": "ElevenLabs"},
            )
            keys.append(result["session_key"])

        self.assertEqual(keys[0], keys[1])
        self.assertEqual(keys[1], keys[2])
        self.assertTrue(keys[0].startswith("bot1-missing-call-id-"))

    def test_stable_call_id_still_works_unchanged(self):
        first = self.post_next(
            {"call_id": "stable-call-1", "user_transcript": "haan"},
            headers={"User-Agent": "ElevenLabs"},
        )
        second = self.post_next(
            {"call_id": "stable-call-1", "user_transcript": "interior designing"},
            headers={"User-Agent": "ElevenLabs"},
        )

        self.assertEqual(first["session_key"], "stable-call-1")
        self.assertEqual(first["session_key_source"], "payload_call_id")
        self.assertEqual(second["session_key"], "stable-call-1")
        self.assertEqual(second["session_key_source"], "payload_call_id")
        self.assertEqual(second["current_state_before"], "business_category")
        self.assertEqual(second["current_state"], "city_or_area")


if __name__ == "__main__":
    unittest.main()




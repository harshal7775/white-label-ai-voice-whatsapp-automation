import json
import os
import tempfile
import unittest
from unittest.mock import patch

import bot1_state_controller as controller_module
from bot1_state_controller import Bot1StateController, question_for


class Bot1StateControllerTests(unittest.TestCase):
    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    def test_explicit_english_request_repeats_current_question_in_english(self):
        controller = Bot1StateController(lead_id="lead_english_request")

        result = controller.advance("Can we speak in English?")

        self.assertEqual(result["current_state"], "confirm_enquiry")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(
            result["exact_next_question"],
            (
                "Hello, I am calling from the Your Local Online team regarding your "
                "marketing enquiry. Is this a good time to talk?"
            ),
        )

    def test_english_answer_automatically_switches_follow_up_to_english(self):
        controller = Bot1StateController(lead_id="lead_auto_english")

        result = controller.advance("Yes, please go ahead")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(
            result["exact_next_question"],
            "Sure. Aapka business kis type ka hai?",
        )

    def test_mid_flow_english_request_does_not_capture_or_advance_state(self):
        controller = Bot1StateController(lead_id="lead_mid_flow_english")
        controller.advance("haan")

        result = controller.advance("Please speak in English")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(
            result["exact_next_question"],
            "Aapka business kis type ka hai?",
        )

    def test_english_preference_phrase_switches_without_advancing_state(self):
        controller = Bot1StateController(lead_id="lead_prefer_english")
        controller.advance("haan")

        result = controller.advance("I prefer English")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(
            result["exact_next_question"],
            "Aapka business kis type ka hai?",
        )

    def test_clear_english_sentence_switches_mid_flow_automatically(self):
        controller = Bot1StateController(lead_id="lead_auto_english_mid_flow")
        controller.advance("haan")
        controller.advance("interior designing")

        result = controller.advance("It is based in Pune")

        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(
            result["exact_next_question"],
            "Got it. Where are your leads currently coming from?",
        )

    def test_explicit_hindi_request_switches_back_without_advancing(self):
        controller = Bot1StateController(lead_id="lead_switch_back_hindi")
        controller.advance("Yes, please go ahead")

        result = controller.advance("Hindi mein baat karein")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["lead_language"], "hinglish")
        self.assertEqual(
            result["exact_next_question"],
            "Aapka business kis type ka hai?",
        )

    def test_short_entity_answer_keeps_existing_conversation_language(self):
        controller = Bot1StateController(lead_id="lead_language_short_entity")
        controller.advance("haan")
        controller.advance("interior designing")

        result = controller.advance("Pune")

        self.assertEqual(result["captured_fields"]["lead_language"], "hinglish")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_full_english_flow_uses_english_questions_and_closeout(self):
        controller = Bot1StateController(lead_id="lead_full_english")
        turns = [
            "Yes, please go ahead",
            "My business is interior designing",
            "It is based in Pune",
            "My leads currently come manually",
            "Both are a problem",
            "I need help with both",
            "I want to start next week",
            "I make the final decision",
        ]
        for turn in turns:
            result = controller.advance(turn)

        self.assertEqual(result["current_state"], "callback_or_demo")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(
            result["exact_next_question"],
            "Alright. When should our team contact you?",
        )

        result = controller.advance("Call me tomorrow evening")

        self.assertEqual(result["current_state"], "call_summary")
        self.assertEqual(
            result["exact_next_question"],
            "Perfect. I have noted all the details. Our team will contact you. Thank you.",
        )
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_early_callback_is_stored_but_scheduling_is_blocked(self):
        controller = Bot1StateController(lead_id="lead_1")
        controller.advance("haan right")
        result = controller.advance("mujhe kal shaam 5 baje call karna")

        self.assertEqual(
            result["captured_fields"]["early_callback_time"],
            "mujhe kal shaam 5 baje call karna",
        )
        self.assertFalse(result["scheduling_allowed"])
        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["missing_required_field"], "business_category")
        self.assertEqual(
            result["exact_next_question"],
            "Sure, pehle ek cheez, Aapka business kis type ka hai?",
        )

    def test_business_category_capture_moves_to_city(self):
        controller = Bot1StateController(lead_id="lead_2")
        controller.advance("haan right")
        result = controller.advance("interior designing ka business hai")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["exact_next_question"], "ठीक है। और आपका business किस शहर में है?")

    def test_unknown_business_category_is_cleaned_and_captured(self):
        controller = Bot1StateController(lead_id="lead_unknown_business")
        controller.advance("haan")

        result = controller.advance("bakery ka business hai")

        self.assertEqual(result["captured_fields"]["business_category"], "bakery")
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। और आपका business किस शहर में है?",
        )

    def test_common_spoken_business_categories_are_canonicalized(self):
        answers = {
            "interior designing": "interior",
            "interier designer": "interior",
            "digital marketing": "digital marketing",
            "digital marketing agency": "digital marketing",
            "social media marketing": "digital marketing",
            "saloon": "salon",
            "beauty parlour": "salon",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_business_alias")
                controller.advance("haan")

                result = controller.advance(answer)

                self.assertEqual(
                    result["captured_fields"]["business_category"], expected
                )
                self.assertEqual(result["current_state"], "city_or_area")

    def test_unrelated_business_transcript_is_not_echoed_as_category(self):
        controller = Bot1StateController(lead_id="lead_bad_business_transcript")
        controller.advance("haan")

        result = controller.advance("aap batao kuch aur")

        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["current_state"], "business_category")
        self.assertNotIn("Aap Batao", result["exact_next_question"])

    def test_clear_english_unknown_business_is_captured_and_switches_language(self):
        controller = Bot1StateController(lead_id="lead_english_unknown_business")
        controller.advance("haan")

        result = controller.advance("My business is solar panel manufacturing")

        self.assertEqual(
            result["captured_fields"]["business_category"],
            "solar panel manufacturing",
        )
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(
            result["exact_next_question"],
            "Got it. Which city is your business based in?",
        )

    def test_devanagari_interior_designing_capture_moves_to_city(self):
        controller = Bot1StateController(lead_id="lead_hindi_interior")
        controller.advance("haan")

        result = controller.advance("इंटीरियर डिज़ाइनिंग")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। और आपका business किस शहर में है?",
        )

    def test_misheard_sentence_is_not_echoed_as_business_category(self):
        controller = Bot1StateController(lead_id="lead_misheard_business")
        controller.advance("haan")

        result = controller.advance("inke baare mein jana hai")

        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["lead_language"], "hinglish")
        self.assertEqual(
            result["exact_next_question"],
            "Aapka business kis type ka hai?",
        )

    def test_live_noise_does_not_capture_business_category(self):
        controller = Bot1StateController(lead_id="lead_live_noise")
        controller.advance("This call will be recorded.")
        result = controller.advance("\u092f\u0947 \u0939\u093e\u0901 \u092c\u094b\u0932\u094b\u0964\u092c\u094b\u0932\u094b\u0964")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["exact_next_question"], "Aapka business kis type ka hai?")

    def test_confused_user_repeat_does_not_use_fake_acknowledgement(self):
        controller = Bot1StateController(lead_id="lead_city_confused")
        controller.advance("haan")
        controller.advance("interior designing")
        result = controller.advance("Hello, kya bol rahe ho aap?")

        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["captured_fields"]["city_or_area"], "")
        self.assertEqual(result["exact_next_question"], "आपका business किस शहर में है?")

    def test_city_only_answer_moves_to_lead_source(self):
        controller = Bot1StateController(lead_id="lead_city")
        controller.advance("haan")
        controller.advance("interior business")
        result = controller.advance("pune")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "current_lead_process")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_unclean_city_does_not_get_noted_in_lead_source_question(self):
        fields = {
            "city_or_area": "not sure maybe",
            "decision_maker_status": "",
            "early_callback_time": "",
        }

        self.assertEqual(
            question_for("current_lead_process", fields, []),
            "अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_missing_city_uses_plain_lead_source_question(self):
        fields = {
            "city_or_area": "",
            "decision_maker_status": "",
            "early_callback_time": "",
        }

        self.assertEqual(
            question_for("current_lead_process", fields, []),
            "अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_manually_is_treated_as_current_lead_source(self):
        controller = Bot1StateController(lead_id="lead_manual")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("ranchi")
        result = controller.advance("manually")

        self.assertEqual(result["captured_fields"]["current_lead_process"], "manual")
        self.assertEqual(result["current_state"], "pain_point")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। सबसे बड़ी परेशानी क्या है, leads की quality, follow-up, या दोनों?",
        )

    def test_dono_issue_moves_to_service_interest(self):
        controller = Bot1StateController(lead_id="lead_dono_issue")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("mumbai")
        controller.advance("manually")
        result = controller.advance("mujhe dono issue hai mere bhai")

        self.assertEqual(result["captured_fields"]["pain_point_status"], "both")
        self.assertEqual(result["current_state"], "service_interest")
        self.assertEqual(
            result["exact_next_question"],
            "हाँ, यह दोनों ही common problem है। तो mainly किसमें help चाहिए, ads, automation, या दोनों?",
        )

    def test_dono_service_interest_moves_to_timeline(self):
        controller = Bot1StateController(lead_id="lead_dono_service")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        result = controller.advance("dono")

        self.assertIn("ads", result["captured_fields"]["service_interest"])
        self.assertIn("automation", result["captured_fields"]["service_interest"])
        self.assertEqual(result["current_state"], "urgency_timeline")
        self.assertEqual(result["exact_next_question"], "ठीक है। और कब से start करना चाहेंगे?")

    def test_hindi_city_pune_is_normalized(self):
        controller = Bot1StateController(lead_id="lead_hindi_city")
        controller.advance("haan")
        controller.advance("interior business")
        result = controller.advance("\u092e\u0947\u0930\u093e business \u092a\u0941\u0923\u0947 \u092e\u0947\u0902 \u0939\u0948")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "current_lead_process")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_hindi_ranchi_is_normalized(self):
        controller = Bot1StateController(lead_id="lead_hindi_ranchi")
        controller.advance("haan")
        controller.advance("interior business")
        result = controller.advance("\u0930\u093e\u0902\u091a\u0940")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Ranchi")
        self.assertEqual(result["current_state"], "current_lead_process")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है। अभी leads कहाँ से आ रही हैं आपको?",
        )

    def test_hindi_service_both_moves_to_timeline(self):
        controller = Bot1StateController(lead_id="lead_hindi_service")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        result = controller.advance("\u092e\u0941\u091d\u0947 \u0926\u094b\u0928\u094b\u0902 \u092e\u0947\u0902 help \u091a\u093e\u0939\u093f\u090f")

        self.assertEqual(result["captured_fields"]["service_interest"], ["ads", "automation"])
        self.assertEqual(result["current_state"], "urgency_timeline")

    def test_hindi_decision_yes_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_hindi_decision")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("kal tak")
        result = controller.advance("\u091c\u0940 \u0939\u093e\u0901")

        self.assertEqual(result["captured_fields"]["decision_maker_status"], "decision_maker")
        self.assertEqual(result["current_state"], "callback_or_demo")
        self.assertEqual(result["exact_next_question"], "Hamari Team aapse kab connect kare toh sahi rahega?")

    def test_live_decision_confirmation_moves_to_callback(self):
        for answer in [
            "haan",
            "ji haan",
            "main hi",
            "mai hi",
            "main bataunga",
            "Ji haan, main hi bataunga.",
            "yes",
            "I decide",
            "I will tell",
        ]:
            with self.subTest(answer=answer):
                controller = Bot1StateController(
                    lead_id="lead_live_decision_confirmation"
                )
                controller.fields.update(
                    {
                        "enquiry_confirmed": True,
                        "business_category": "interior",
                        "city_or_area": "Pune",
                        "current_lead_process": "manual",
                        "pain_points": ["leads", "follow_up"],
                        "service_interest": ["ads", "automation"],
                        "urgency_timeline": "this_week",
                    }
                )
                controller.current_state = "decision_maker"

                result = controller.advance(answer)

                self.assertEqual(
                    result["captured_fields"]["decision_maker_status"],
                    "decision_maker",
                )
                self.assertEqual(result["current_state"], "callback_or_demo")
                expected_question = (
                    "Alright. When should our team contact you?"
                    if answer in {"I decide", "I will tell"}
                    else "Hamari Team aapse kab connect kare toh sahi rahega?"
                )
                self.assertEqual(
                    result["exact_next_question"],
                    expected_question,
                )

    def test_non_decision_maker_still_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_non_decision_maker")
        controller.fields.update(
            {
                "enquiry_confirmed": True,
                "business_category": "interior",
                "city_or_area": "Pune",
                "current_lead_process": "manual",
                "pain_points": ["leads", "follow_up"],
                "service_interest": ["ads", "automation"],
                "urgency_timeline": "this_week",
            }
        )
        controller.current_state = "decision_maker"

        result = controller.advance("Nahi, mere boss final decision lete hain.")

        self.assertEqual(
            result["captured_fields"]["decision_maker_status"],
            "decision_maker_unavailable",
        )
        self.assertEqual(result["current_state"], "callback_or_demo")
        self.assertEqual(result["exact_next_question"], "Hamari Team aapse kab connect kare toh sahi rahega?")

    def test_out_of_order_answers_capture_multiple_fields(self):
        controller = Bot1StateController(lead_id="lead_3")
        result = controller.advance(
            "haan, interior business hai, Pune mein, Instagram leads aa rahi hain, leads aur follow-up dono issue hai, ads aur automation dono chahiye"
        )

        captured = result["captured_fields"]
        self.assertTrue(captured["enquiry_confirmed"])
        self.assertEqual(captured["business_category"], "interior")
        self.assertEqual(captured["city_or_area"], "Pune")
        self.assertIn("Instagram leads", captured["current_lead_process"])
        self.assertEqual(captured["pain_point_status"], "both")
        self.assertIn("ads", captured["service_interest"])
        self.assertIn("automation", captured["service_interest"])
        self.assertTrue(result["scheduling_allowed"])
        self.assertEqual(result["current_state"], "urgency_timeline")
        self.assertEqual(result["exact_next_question"], "हाँ जी। तो और कब से start करना चाहेंगे?")

    def test_callback_is_not_reasked_after_capture(self):
        controller = Bot1StateController(lead_id="lead_4")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("instagram se")
        controller.advance("dono issue hai")
        controller.advance("ads aur automation dono")
        controller.advance("kal tak")
        controller.advance("haan main leta hoon")
        result = controller.advance("kal 5 baje")

        self.assertEqual(result["current_state"], "call_summary")
        self.assertEqual(result["captured_fields"]["callback_time"], "kal 5 baje")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])
        follow_up = controller.advance("kal 6 baje")
        self.assertEqual(follow_up["current_state"], "completed")
        self.assertEqual(
            follow_up["exact_next_question"], "ठीक है।"
        )
        self.assertEqual(follow_up["captured_fields"]["callback_time"], "kal 5 baje")

    def test_happy_path_ends_in_completed_state(self):
        controller = Bot1StateController(lead_id="lead_5")
        controller.advance("haan")
        controller.advance("marketing category")
        controller.advance("Ranchi")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono mein help")
        controller.advance("15 din mein")
        controller.advance("haan")
        result = controller.advance("kal 5 baje")

        self.assertEqual(result["current_state"], "call_summary")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])
        self.assertEqual(
            result["exact_next_question"],
            "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।",
        )
        final_result = controller.advance("okay thank you")
        self.assertEqual(final_result["current_state"], "completed")
        self.assertEqual(
            final_result["exact_next_question"], "ठीक है।"
        )
        self.assertTrue(final_result["captured_fields"]["conversation_completed"])
        self.assertTrue(final_result["conversation_completed"])
        self.assertTrue(final_result["should_end_call"])
        self.assertTrue(final_result["end_call"])

    def test_full_live_flow_reaches_callback_closeout(self):
        controller = Bot1StateController(lead_id="lead_full_live_flow")
        turns = [
            "haan",
            "interior designing",
            "Pune",
            "manually",
            "dono",
            "dono",
            "next week",
        ]
        for turn in turns:
            controller.advance(turn)

        decision = controller.advance("Ji haan, main hi bataunga.")
        self.assertEqual(decision["current_state"], "callback_or_demo")
        self.assertEqual(decision["exact_next_question"], "Hamari Team aapse kab connect kare toh sahi rahega?")

        result = controller.advance("kal 5 baje")
        self.assertEqual(result["captured_fields"]["callback_time"], "kal 5 baje")
        self.assertEqual(result["current_state"], "call_summary")
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])
        self.assertEqual(
            result["exact_next_question"],
            "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।",
        )

    def test_callback_time_variants_close_conversation(self):
        for callback_time in [
            "kal 5 baje",
            "shaam",
            "tomorrow",
            "after 3",
            "10 to 3",
            "next week",
            "Monday",
            "evening",
        ]:
            with self.subTest(callback_time=callback_time):
                controller = Bot1StateController(lead_id=f"lead_{callback_time}")
                controller.fields.update(
                    {
                        "enquiry_confirmed": True,
                        "business_category": "interior",
                        "city_or_area": "Pune",
                        "current_lead_process": "manual",
                        "pain_points": ["leads", "follow_up"],
                        "service_interest": ["ads", "automation"],
                        "urgency_timeline": "this_week",
                        "decision_maker_status": "decision_maker",
                    }
                )
                controller.current_state = "callback_or_demo"

                result = controller.advance(callback_time)

                self.assertEqual(
                    result["captured_fields"]["callback_time"],
                    callback_time,
                )
                self.assertEqual(result["current_state"], "call_summary")
                self.assertTrue(result["conversation_completed"])
                self.assertTrue(result["should_end_call"])
                self.assertTrue(result["end_call"])
                self.assertEqual(
                    result["exact_next_question"],
                    "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।",
                )

    def test_callback_time_state_alias_closes_conversation(self):
        controller = Bot1StateController(lead_id="lead_callback_time_alias")
        controller.fields.update(
            {
                "enquiry_confirmed": True,
                "business_category": "interior",
                "city_or_area": "Pune",
                "current_lead_process": "manual",
                "pain_points": ["leads", "follow_up"],
                "service_interest": ["ads", "automation"],
                "urgency_timeline": "this_week",
                "decision_maker_status": "decision_maker",
            }
        )
        controller.current_state = "callback_time"

        result = controller.advance("Monday evening")

        self.assertEqual(result["captured_fields"]["callback_time"], "Monday evening")
        self.assertEqual(result["current_state"], "call_summary")
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_blank_does_not_restart_decision_or_callback_states(self):
        controller = Bot1StateController(lead_id="lead_blank_late_states")
        controller.fields.update(
            {
                "enquiry_confirmed": True,
                "business_category": "interior",
                "city_or_area": "Pune",
                "current_lead_process": "manual",
                "pain_points": ["leads", "follow_up"],
                "service_interest": ["ads", "automation"],
                "urgency_timeline": "this_week",
            }
        )
        controller.current_state = "decision_maker"

        decision_result = controller.advance("")
        self.assertEqual(decision_result["current_state"], "decision_maker")
        self.assertNotEqual(decision_result["current_state"], "business_category")

        controller.fields["decision_maker_status"] = "decision_maker"
        controller.current_state = "callback_or_demo"
        callback_result = controller.advance("")
        self.assertEqual(callback_result["current_state"], "callback_or_demo")
        self.assertEqual(
            callback_result["exact_next_question"],
            "Hamari Team aapse kab connect kare toh sahi rahega?",
        )
        self.assertNotEqual(callback_result["current_state"], "business_category")

    def test_user_says_okay_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_okay_after_close")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("15 days")
        controller.advance("haan")
        controller.advance("kal 5 baje")
        result = controller.advance("okay")

        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(result["exact_next_question"], "ठीक है।")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_user_says_thank_you_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_thanks_after_close")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("15 days")
        controller.advance("haan")
        controller.advance("kal 5 baje")
        result = controller.advance("thank you")

        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(result["exact_next_question"], "ठीक है।")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_blank_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_blank_after_close")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("15 days")
        controller.advance("haan")
        controller.advance("kal 5 baje")
        result = controller.advance("")

        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(result["exact_next_question"], "ठीक है।")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_same_session_does_not_restart_business_category_after_closeout(self):
        controller = Bot1StateController(lead_id="lead_no_restart_after_close")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("15 days")
        controller.advance("haan")
        controller.advance("kal 5 baje")
        result = controller.advance("haan")

        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(result["exact_next_question"], "ठीक है।")
        self.assertNotEqual(result["current_state"], "business_category")
        self.assertNotEqual(
            result["exact_next_question"], "Aapka business kis type ka hai?"
        )
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_bot1_handoff_contains_captured_fields_after_callback(self):
        controller = Bot1StateController(
            lead_id="lead_handoff",
            agency_id="agency_ylo",
            client_id="ranchi-digital-marketing-agency",
        )
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("Pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("kal tak")
        controller.advance("ji haan")
        result = controller.advance("kal shaam 5 baje")

        handoff = result["bot1_handoff"]
        self.assertEqual(handoff["source_bot"], "bot1_lead_qualification")
        self.assertEqual(handoff["handoff_version"], "v1")
        self.assertEqual(handoff["lead_profile"]["business_category"], "interior")
        self.assertEqual(handoff["lead_profile"]["city"], "Pune")
        self.assertEqual(handoff["lead_profile"]["lead_source"], "manual")
        self.assertCountEqual(handoff["lead_profile"]["pain"], ["leads", "follow_up"])
        self.assertCountEqual(handoff["lead_profile"]["service_interest"], ["ads", "automation"])
        self.assertEqual(handoff["lead_profile"]["timeline"], "this_week")
        self.assertEqual(handoff["lead_profile"]["decision_maker"], "decision_maker")
        self.assertEqual(handoff["lead_profile"]["callback_time"], "kal shaam 5 baje")
        self.assertEqual(
            handoff["qualification"]["call_outcome"],
            "qualified_callback_scheduled",
        )
        self.assertEqual(handoff["qualification"]["lead_temperature"], "warm")
        self.assertEqual(handoff["qualification"]["next_action"], "human_callback")
        self.assertTrue(handoff["bot2_ready"])

    def test_full_live_like_hindi_flow(self):
        controller = Bot1StateController(lead_id="lead_full_hindi")
        responses = [
            controller.advance("hello"),
            controller.advance("interior designing"),
            controller.advance("\u092a\u0941\u0923\u0947"),
            controller.advance("manually"),
            controller.advance("\u0926\u094b\u0928\u094b\u0902"),
            controller.advance("\u092e\u0941\u091d\u0947 \u0926\u094b\u0928\u094b\u0902 \u092e\u0947\u0902 help \u091a\u093e\u0939\u093f\u090f"),
            controller.advance("\u0915\u0932 \u0924\u0915"),
            controller.advance("\u091c\u0940 \u0939\u093e\u0901"),
            controller.advance("\u0915\u0932 \u0936\u093e\u092e 5 \u092c\u091c\u0947"),
            controller.advance("thank you"),
        ]

        final_result = responses[-1]
        captured = final_result["captured_fields"]
        self.assertEqual(captured["city_or_area"], "Pune")
        self.assertEqual(captured["current_lead_process"], "manual")
        self.assertEqual(captured["pain_point_status"], "both")
        self.assertEqual(captured["pain_points"], ["follow_up", "leads"])
        self.assertEqual(captured["service_interest"], ["ads", "automation"])
        self.assertEqual(captured["urgency_timeline"], "this_week")
        self.assertEqual(captured["decision_maker_status"], "decision_maker")
        self.assertEqual(final_result["current_state"], "completed")
        self.assertEqual(final_result["exact_next_question"], "ठीक है।")

        bot_lines = [turn["text"] for turn in controller.history if turn["speaker"] == "bot"]
        self.assertEqual(bot_lines.count("Hamari Team aapse kab connect kare toh sahi rahega?"), 1)
        self.assertEqual(
            bot_lines.count(
                "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।"
            ),
            1,
        )
        self.assertEqual(bot_lines.count("ठीक है।"), 1)

    def test_callback_phrase_is_captured_and_closes(self):
        controller = Bot1StateController(lead_id="lead_callback")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("kal tak")
        controller.advance("haan")
        result = controller.advance("kal shaam 5 baje")

        self.assertEqual(result["captured_fields"]["callback_time"], "kal shaam 5 baje")
        self.assertEqual(result["current_state"], "call_summary")
        self.assertTrue(result["captured_fields"]["conversation_completed"])
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertTrue(result["end_call"])

    def test_busy_lead_moves_to_callback_with_new_wording(self):
        controller = Bot1StateController(lead_id="lead_busy")
        result = controller.advance("Busy hoon")

        self.assertTrue(result["captured_fields"]["busy_callback_requested"])
        self.assertEqual(result["current_state"], "callback_or_demo")
        self.assertEqual(
            result["exact_next_question"],
            "बिल्कुल। Hamari Team aapse kab connect kare toh sahi rahega?",
        )

    def test_exact_busy_word_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_exact_busy")
        result = controller.advance("Busy")

        self.assertTrue(result["captured_fields"]["busy_callback_requested"])
        self.assertEqual(result["current_state"], "callback_or_demo")

    def test_not_interested_uses_updated_closeout(self):
        controller = Bot1StateController(lead_id="lead_not_interested")
        result = controller.advance("Not interested")

        self.assertEqual(result["captured_fields"]["disposition"], "not_interested")
        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(
            result["exact_next_question"],
            "ठीक है जी, कोई बात नहीं। कभी भी ज़रूरत हो तो हमारी team available है। Thank you.",
        )

    def test_dnc_request_closes_and_marks_do_not_contact(self):
        controller = Bot1StateController(lead_id="lead_dnc")
        result = controller.advance("Please do not call me again")

        self.assertEqual(result["captured_fields"]["disposition"], "do_not_contact")
        self.assertTrue(result["captured_fields"]["do_not_contact"])
        self.assertEqual(result["current_state"], "completed")
        self.assertTrue(result["conversation_completed"])
        self.assertTrue(result["should_end_call"])
        self.assertEqual(
            result["bot1_handoff"]["qualification"]["next_action"],
            "mark_dnc",
        )
        self.assertTrue(
            result["bot1_handoff"]["qualification"]["do_not_contact"],
        )
        self.assertIn("will not contact you again", result["exact_next_question"])

    def test_exact_do_not_call_again_marks_dnc(self):
        controller = Bot1StateController(lead_id="lead_exact_dnc")
        result = controller.advance("Do not call again")

        self.assertEqual(result["captured_fields"]["disposition"], "do_not_contact")
        self.assertTrue(result["captured_fields"]["do_not_contact"])
        self.assertEqual(result["current_state"], "completed")
        self.assertTrue(result["end_call"])

    def test_why_call_faq_answers_without_advancing_flow(self):
        controller = Bot1StateController(lead_id="lead_why_call")
        result = controller.advance("Why are you calling?")

        self.assertEqual(result["current_state"], "confirm_enquiry")
        self.assertFalse(result["captured_fields"]["enquiry_confirmed"])
        self.assertIn(
            "You had enquired for marketing services",
            result["exact_next_question"],
        )
        self.assertTrue(
            result["exact_next_question"].endswith("Is this a good time to talk?")
        )

    def test_company_and_source_faqs_resume_current_question(self):
        cases = {
            "Which company is this?": "We are from Your Local Online.",
            "Where calling from?": "I'm calling from the Your Local Online team.",
        }
        for user_text, expected_answer in cases.items():
            with self.subTest(user_text=user_text):
                controller = Bot1StateController(lead_id="lead_company_faq")
                controller.advance("Yes, please go ahead")
                fields_before = dict(controller.fields)

                result = controller.advance(user_text)

                self.assertEqual(result["current_state"], "business_category")
                self.assertEqual(result["captured_fields"], fields_before)
                self.assertEqual(result["answer_source"], "local_brain")
                self.assertEqual(result["resume_question"], "Aapka business kis type ka hai?")
                self.assertIn(expected_answer, result["exact_next_question"])
                self.assertTrue(
                    result["exact_next_question"].endswith(
                        "Aapka business kis type ka hai?"
                    )
                )

    def test_services_faq_resumes_without_a_sales_pitch(self):
        controller = Bot1StateController(lead_id="lead_services_faq")
        controller.advance("Yes, please go ahead")

        result = controller.advance("What service?")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["llm_eligible"])
        self.assertIn("digital ads, lead generation, CRM follow-up", result["exact_next_question"])
        self.assertNotIn("guarantee", result["exact_next_question"].lower())
        self.assertTrue(
            result["exact_next_question"].endswith("Aapka business kis type ka hai?")
        )

    def test_whatsapp_faq_does_not_capture_whatsapp_as_lead_source(self):
        controller = Bot1StateController(lead_id="lead_whatsapp_faq")
        controller.advance("haan")
        controller.advance("interior designing")
        controller.advance("Pune")

        result = controller.advance("Details WhatsApp par bhej do")

        self.assertEqual(result["current_state"], "current_lead_process")
        self.assertEqual(result["captured_fields"]["current_lead_process"], "")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertIn("WhatsApp par share kar sakti hai", result["exact_next_question"])
        self.assertTrue(
            result["exact_next_question"].endswith(
                question_for(
                    "current_lead_process",
                    result["captured_fields"],
                    result["history"],
                )
            )
        )

    def test_pricing_question_answers_without_advancing_flow(self):
        controller = Bot1StateController(lead_id="lead_pricing")
        result = controller.advance("Pricing batao")

        self.assertEqual(result["current_state"], "confirm_enquiry")
        self.assertFalse(result["captured_fields"]["enquiry_confirmed"])
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertEqual(result["faq_intent"], "pricing")
        self.assertFalse(result["llm_eligible"])
        self.assertIn(
            "Pricing depends on your business requirement",
            result["exact_next_question"],
        )
        self.assertTrue(
            result["exact_next_question"].endswith("Kya abhi baat kar sakte hain?")
        )

    def test_pricing_kya_hai_uses_pricing_answer(self):
        controller = Bot1StateController(lead_id="lead_pricing_kya_hai")
        result = controller.advance("Pricing kya hai?")

        self.assertEqual(result["current_state"], "confirm_enquiry")
        self.assertFalse(result["captured_fields"]["enquiry_confirmed"])
        self.assertIn(
            "Pricing depends on your business requirement",
            result["exact_next_question"],
        )

    def test_ads_question_answers_and_preserves_business_category_state(self):
        controller = Bot1StateController(lead_id="lead_ads_question")
        controller.advance("haan")

        result = controller.advance("Ads kaise kaam karte hain?")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertIn(
            "relevant enquiries generate karne mein help",
            result["exact_next_question"],
        )
        self.assertTrue(
            result["exact_next_question"].endswith(
                question_for(
                    "business_category",
                    result["captured_fields"],
                    result["history"],
                )
            )
        )

    def test_broad_service_question_categories_preserve_pending_state(self):
        examples = {
            "How does lead generation work?": "relevant prospects",
            "CRM follow-up kaise help karega?": (
                "CRM leads ko organize karne, status track karne aur timely follow-up"
            ),
            "WhatsApp automation kaise help karega?": (
                "WhatsApp automation details sharing, demo confirmation, reminders"
            ),
            "Website chatbot kaise help karta hai?": "visitor details capture",
            "Branding kaise help karegi?": "online visibility",
            "Google reviews kaise improve karoge?": "customer trust build",
        }

        for transcript, expected_answer in examples.items():
            with self.subTest(transcript=transcript):
                controller = Bot1StateController(lead_id=f"lead_{transcript}")
                controller.advance("haan")
                fields_before = dict(controller.fields)

                result = controller.advance(transcript)

                self.assertEqual(result["current_state"], "business_category")
                self.assertEqual(result["captured_fields"], fields_before)
                self.assertEqual(result["answer_source"], "local_brain")
                self.assertFalse(result["llm_eligible"])
                self.assertIn(expected_answer, result["exact_next_question"])
                self.assertTrue(
                    result["exact_next_question"].endswith(
                        question_for(
                            "business_category",
                            result["captured_fields"],
                            result["history"],
                        )
                    )
                )

    def test_automation_question_answers_and_preserves_city_state(self):
        controller = Bot1StateController(lead_id="lead_automation_question")
        controller.advance("haan")
        controller.advance("interior designing")

        result = controller.advance("Automation kaise help karega?")

        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["captured_fields"]["city_or_area"], "")
        self.assertIn(
            "WhatsApp automation details sharing",
            result["exact_next_question"],
        )
        self.assertTrue(
            result["exact_next_question"].endswith(
                question_for(
                    "city_or_area",
                    result["captured_fields"],
                    result["history"],
                )
            )
        )

    def test_unknown_marketing_question_gets_safe_answer_without_field_capture(self):
        controller = Bot1StateController(lead_id="lead_unknown_marketing_question")
        controller.advance("Yes, please go ahead")

        result = controller.advance("Can you explain SEO for my business?")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertEqual(result["faq_intent"], "related_unknown")
        self.assertFalse(result["llm_eligible"])
        self.assertIn(
            "seo website ki search visibility",
            result["exact_next_question"].lower(),
        )
        self.assertTrue(
            result["exact_next_question"].endswith(
                "Aapka business kis type ka hai?"
            )
        )

    def test_out_of_scope_question_is_bounded_and_resumes_flow(self):
        controller = Bot1StateController(lead_id="lead_out_of_scope_question")
        controller.advance("haan")

        result = controller.advance("Aaj weather kaisa hai?")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["llm_eligible"])
        self.assertIn(
            "marketing enquiry aur related services",
            result["exact_next_question"],
        )

    def test_compound_answer_plus_faq_advances_once_and_resumes_new_question(self):
        controller = Bot1StateController(lead_id="lead_compound_faq")
        controller.advance("Yes, please go ahead")

        result = controller.advance("Interior designing, what services do you provide?")

        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertEqual(result["faq_intent"], "services")
        self.assertIn("digital ads, lead generation", result["exact_next_question"])
        self.assertTrue(
            result["exact_next_question"].endswith(
                question_for(
                    "city_or_area",
                    result["captured_fields"],
                    result["history"],
                )
            )
        )

    def test_compound_answer_plus_unknown_preserves_capture_and_uses_brain(self):
        controller = Bot1StateController(lead_id="lead_compound_unknown")
        controller.advance("Yes, please go ahead")

        result = controller.advance("Interior designing, can you explain SEO?")

        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertEqual(result["faq_intent"], "related_unknown")
        self.assertFalse(result["llm_eligible"])
        self.assertTrue(
            result["exact_next_question"].endswith(
                question_for(
                    "city_or_area",
                    result["captured_fields"],
                    result["history"],
                )
            )
        )

    def test_bot1_brain_custom_config_drives_faq_and_service_answers(self):
        custom_brain = {
            "brand_name": "Acme Growth",
            "company_intro": "We are Acme Growth and help local brands grow.",
            "call_purpose": "Custom purpose: you asked for marketing help, so I am confirming details.",
            "location_or_identity_answer": "I'm calling from the Acme Growth team.",
            "services_summary": "Custom services: ads, SEO, CRM and WhatsApp follow-up.",
            "pricing_policy": "Custom pricing depends on scope and setup.",
            "guarantee_policy": "Custom guarantee policy: no fixed sales promise is given.",
            "unknown_business_fallback": "Custom unknown fallback for your business setup.",
            "service_categories": {
                "seo": {
                    "answer": "Custom SEO answer from Acme Growth.",
                    "aliases": ["seo", "seo strategy"],
                }
            },
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "bot1_brain.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(custom_brain, handle)
            with patch.dict(os.environ, {"BOT1_BRAIN_CONFIG_PATH": path}, clear=False):
                controller_module._BOT1_BRAIN_CACHE.clear()

                cases = {
                    "Where are you calling from?": "I'm calling from the Acme Growth team.",
                    "Why did you call?": "Custom purpose: you asked for marketing help",
                    "Which company is this?": "We are Acme Growth",
                    "What services do you provide?": "Custom services: ads, SEO, CRM",
                    "Pricing batao": "Custom pricing depends on scope and setup.",
                    "Do you guarantee results?": "Custom guarantee policy",
                    "SEO strategy mein exactly kya karoge?": "Custom SEO answer from Acme Growth.",
                    "Marketing attribution kaise handle karoge?": "Custom unknown fallback",
                }
                for transcript, expected in cases.items():
                    with self.subTest(transcript=transcript):
                        controller = Bot1StateController(
                            lead_id="lead_custom_brain",
                            client_id="custom-client",
                        )
                        controller.advance("Yes, please go ahead")
                        fields_before = dict(controller.fields)

                        result = controller.advance(transcript)

                        self.assertEqual(result["current_state"], "business_category")
                        fields_after = dict(result["captured_fields"])
                        comparable_before = dict(fields_before)
                        comparable_before.pop("lead_language", None)
                        fields_after.pop("lead_language", None)
                        self.assertEqual(fields_after, comparable_before)
                        self.assertEqual(result["answer_source"], "local_brain")
                        self.assertFalse(result["llm_eligible"])
                        self.assertIn(expected, result["exact_next_question"])
                        self.assertTrue(
                            result["exact_next_question"].endswith(
                                question_for(
                                    "business_category",
                                    result["captured_fields"],
                                    result["history"],
                                )
                            )
                        )

    def test_missing_bot1_brain_config_uses_safe_defaults(self):
        missing_path = os.path.join(tempfile.gettempdir(), "missing-bot1-brain.json")
        with patch.dict(os.environ, {"BOT1_BRAIN_CONFIG_PATH": missing_path}, clear=False):
            controller_module._BOT1_BRAIN_CACHE.clear()
            controller = Bot1StateController(lead_id="lead_missing_brain")
            controller.advance("Yes, please go ahead")

            result = controller.advance("Where are you calling from?")

            self.assertEqual(result["answer_source"], "local_brain")
            self.assertIn("Your Local Online", result["exact_next_question"])
            self.assertTrue(
                result["exact_next_question"].endswith(
                    "Aapka business kis type ka hai?"
                )
            )

    def test_short_timeline_answer_with_question_mark_is_still_captured(self):
        controller = Bot1StateController(lead_id="lead_short_timeline")
        controller.fields.update(
            {
                "enquiry_confirmed": True,
                "business_category": "interior",
                "city_or_area": "Pune",
                "current_lead_process": "manual",
                "pain_points": ["leads", "follow_up"],
                "service_interest": ["ads", "automation"],
            }
        )
        controller.current_state = "urgency_timeline"

        result = controller.advance("kal?")

        self.assertTrue(result["captured_fields"]["urgency_timeline"])
        self.assertEqual(result["current_state"], "decision_maker")

    def test_timeline_within_15_days_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_15_days")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        result = controller.advance("15 days")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "within_15_days")
        self.assertEqual(result["current_state"], "decision_maker")
        self.assertEqual(result["exact_next_question"], "Noted. यह decision आप ही लेते हैं, या कोई और भी involved है?")

    def test_timeline_next_week_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_next_week")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        result = controller.advance("next week")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "this_week")
        self.assertEqual(result["current_state"], "decision_maker")
        self.assertEqual(result["exact_next_question"], "Noted. यह decision आप ही लेते हैं, या कोई और भी involved है?")

    def test_timeline_agle_month_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_agle_month")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        result = controller.advance("agle month")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "later")
        self.assertEqual(result["current_state"], "decision_maker")
        self.assertEqual(result["exact_next_question"], "Noted. यह decision आप ही लेते हैं, या कोई और भी involved है?")

    def test_sanitize_quoted_preview_payload_text(self):
        controller = Bot1StateController(lead_id="lead_quotes")
        controller.advance('"haan"')
        result = controller.advance('"haan interior designing ka business hai"')

        self.assertTrue(result["captured_fields"]["enquiry_confirmed"])
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "city_or_area")

    def test_confusion_word_does_not_capture_pain_point(self):
        controller = Bot1StateController(lead_id="lead_confused_pain")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        result = controller.advance("kya?")

        self.assertEqual(result["current_state"], "pain_point")
        self.assertEqual(result["captured_fields"]["pain_points"], [])
        self.assertEqual(
            result["exact_next_question"],
            "सबसे बड़ी परेशानी क्या है, leads की quality, follow-up, या दोनों?",
        )

    def test_hello_does_not_capture_service_interest_mid_call(self):
        controller = Bot1StateController(lead_id="lead_confused_service")
        controller.advance("haan")
        controller.advance("interior business")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        result = controller.advance("hello?")

        self.assertEqual(result["current_state"], "service_interest")
        self.assertEqual(result["captured_fields"]["service_interest"], [])
        self.assertEqual(
            result["exact_next_question"],
            "mainly किसमें help चाहिए, ads, automation, या दोनों?",
        )

    def test_partial_business_transcript_does_not_advance(self):
        controller = Bot1StateController(lead_id="lead_partial_business")
        controller.advance("haan")
        result = controller.advance("mera business, a")

        self.assertEqual(result["current_state"], "business_category")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["exact_next_question"], "Aapka business kis type ka hai?")

    def test_business_answer_does_not_become_city(self):
        controller = Bot1StateController(lead_id="lead_business_not_city")
        controller.advance("haan")
        controller.advance("mera business, a")
        result = controller.advance("interior designing, ma'am")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["captured_fields"]["city_or_area"], "")
        self.assertEqual(result["current_state"], "city_or_area")
        self.assertEqual(result["exact_next_question"], "ठीक है। और आपका business किस शहर में है?")

    def test_service_fragment_does_not_become_timeline(self):
        controller = Bot1StateController(lead_id="lead_service_fragment")
        controller.advance("haan")
        controller.advance("interior designing")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("mujhe dono problem hai")
        controller.advance("mujhe dono chahiye")
        result = controller.advance("nahi to ads chah")

        self.assertEqual(result["current_state"], "urgency_timeline")
        self.assertEqual(result["captured_fields"]["urgency_timeline"], "")
        self.assertEqual(result["exact_next_question"], "और कब से start करना चाहेंगे?")

    def test_decision_maker_unavailable_does_not_generic_schedule(self):
        controller = Bot1StateController(lead_id="lead_decision_unavailable")
        controller.advance("haan")
        controller.advance("interior designing")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        controller.advance("kal")
        result = controller.advance("Decision nahi leta hoon")

        self.assertEqual(
            result["captured_fields"]["decision_maker_status"],
            "decision_maker_unavailable",
        )
        self.assertEqual(result["current_state"], "callback_or_demo")
        self.assertEqual(result["exact_next_question"], "Hamari Team aapse kab connect kare toh sahi rahega?")

    def test_devanagari_urgency_timeline_advances(self):
        controller = Bot1StateController(lead_id="lead_devanagari_urgency")
        controller.advance("haan")
        controller.advance("interior designing")
        controller.advance("pune")
        controller.advance("manually")
        controller.advance("dono")
        controller.advance("dono")
        # In state urgency_timeline, send Devanagari Hindi text "अ, अगले 15 दिनों से।"
        result = controller.advance("\u0905, \u0905\u0917\u0932\u0947 15 \u0926\u093f\u0928\u094b\u0902 \u0938\u0947\u0964")
        
        self.assertEqual(result["captured_fields"]["urgency_timeline"], "within_15_days")
        self.assertEqual(result["current_state"], "decision_maker")
        self.assertEqual(result["exact_next_question"], "Noted. यह decision आप ही लेते हैं, या कोई और भी involved है?")

    def test_timeline_time_does_not_skip_callback_question(self):
        controller = Bot1StateController(lead_id="lead_timeline_time")
        for utterance in [
            "haan",
            "interior designing",
            "pune",
            "manually",
            "dono",
            "dono",
        ]:
            controller.advance(utterance)

        timeline = controller.advance("kal 5 baje")
        self.assertEqual(timeline["current_state"], "decision_maker")
        self.assertEqual(timeline["captured_fields"]["early_callback_time"], "")
        self.assertEqual(timeline["captured_fields"]["callback_time"], "")

        decision = controller.advance("haan")
        self.assertEqual(decision["current_state"], "callback_or_demo")
        self.assertEqual(
            decision["exact_next_question"],
            "Hamari Team aapse kab connect kare toh sahi rahega?",
        )

        callback = controller.advance("kal 5 baje")
        self.assertEqual(callback["captured_fields"]["callback_time"], "kal 5 baje")
        self.assertTrue(callback["conversation_completed"])
        self.assertTrue(callback["should_end_call"])
        self.assertTrue(callback["end_call"])

    def test_spoken_pandrah_din_advances_without_repeating_timeline(self):
        for answer in [
            "अगले पंद्रह दिनों में",
            "अगले पन्द्रह दिन में",
            "agle pandrah din mein",
            "within fifteen days",
            "दो हफ्ते में",
        ]:
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_spoken_15_days")
                controller.advance("haan")
                controller.advance("interior business")
                controller.advance("pune")
                controller.advance("manually")
                controller.advance("dono")
                controller.advance("dono")

                result = controller.advance(answer)

                self.assertEqual(
                    result["captured_fields"]["urgency_timeline"],
                    "within_15_days",
                )
                self.assertEqual(result["current_state"], "decision_maker")

    def test_any_valid_start_time_advances_without_repeating_timeline(self):
        answers = {
            "आज से": "this_week",
            "कल से start करना है": "this_week",
            "परसों से": "this_week",
            "3 दिन में": "this_week",
            "10 days mein": "within_15_days",
            "20 दिन में": "this_month",
            "2 weeks mein": "within_15_days",
            "Monday se": "this_week",
            "अगले महीने": "later",
            "3 months baad": "later",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_any_start_time")
                controller.advance("haan")
                controller.advance("interior business")
                controller.advance("pune")
                controller.advance("manually")
                controller.advance("dono")
                controller.advance("dono")

                result = controller.advance(answer)

                self.assertEqual(
                    result["captured_fields"]["urgency_timeline"],
                    expected,
                )
                self.assertEqual(result["current_state"], "decision_maker")

    def test_any_genuine_city_or_locality_is_captured(self):
        answers = {
            "My business is based in Jamshedpur": "Jamshedpur",
            "hamara business Satara mein hai": "Satara",
            "Hinjewadi Phase 2": "Hinjewadi Phase 2",
            "Navi Mumbai": "Navi Mumbai",
            "our office is in Sri City Andhra Pradesh": "Sri City Andhra Pradesh",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_open_city")
                controller.advance("haan")
                controller.advance("solar panel manufacturing")

                result = controller.advance(answer)

                self.assertEqual(result["captured_fields"]["city_or_area"], expected)
                self.assertEqual(result["current_state"], "current_lead_process")

    def test_open_ended_start_timeline_is_captured(self):
        answers = [
            "quarter ke end tak",
            "after Diwali",
            "when budget is approved",
        ]
        for answer in answers:
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_open_timeline")
                for utterance in [
                    "haan",
                    "interior designing",
                    "Jamshedpur",
                    "referrals",
                    "dono",
                    "dono",
                ]:
                    controller.advance(utterance)

                result = controller.advance(answer)

                self.assertTrue(result["captured_fields"]["urgency_timeline"])
                self.assertEqual(result["current_state"], "decision_maker")

    def test_open_ended_callback_time_is_cleaned_and_closes(self):
        answers = {
            "you can call me after lunch": "after lunch",
            "aap mujhe call kar lena jab free ho": "jab free ho",
            "Thursday ko 4:30 pm": "Thursday ko 4:30 pm",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_open_callback")
                controller.fields.update(
                    {
                        "enquiry_confirmed": True,
                        "business_category": "interior",
                        "city_or_area": "Jamshedpur",
                        "current_lead_process": "referrals",
                        "pain_points": ["leads"],
                        "service_interest": ["ads"],
                        "urgency_timeline": "quarter ke end tak",
                        "decision_maker_status": "decision_maker",
                    }
                )
                controller.current_state = "callback_or_demo"

                result = controller.advance(answer)

                self.assertEqual(result["captured_fields"]["callback_time"], expected)
                self.assertTrue(result["conversation_completed"])
                self.assertTrue(result["should_end_call"])
                self.assertTrue(result["end_call"])

    def test_callback_acknowledgement_does_not_fake_a_time(self):
        controller = Bot1StateController(lead_id="lead_callback_ack")
        controller.fields.update(
            {
                "enquiry_confirmed": True,
                "business_category": "interior",
                "city_or_area": "Jamshedpur",
                "current_lead_process": "referrals",
                "pain_points": ["leads"],
                "service_interest": ["ads"],
                "urgency_timeline": "this_week",
                "decision_maker_status": "decision_maker",
            }
        )
        controller.current_state = "callback_or_demo"

        for answer in ["okay", "not sure"]:
            with self.subTest(answer=answer):
                result = controller.advance(answer)

                self.assertEqual(result["captured_fields"]["callback_time"], "")
                self.assertEqual(result["current_state"], "callback_or_demo")
                self.assertFalse(result["conversation_completed"])


if __name__ == "__main__":
    unittest.main()







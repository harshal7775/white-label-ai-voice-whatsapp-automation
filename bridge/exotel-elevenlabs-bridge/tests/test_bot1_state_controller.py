import json
import os
import tempfile
import unittest
from unittest.mock import patch

import bot1_state_controller as controller_module
from bot1_state_controller import Bot1StateController, question_for, repeat_question_for, QUESTIONS, ENGLISH_QUESTIONS


class Bot1StateControllerTests(unittest.TestCase):
    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    def test_explicit_english_request_repeats_current_question_in_english(self):
        controller = Bot1StateController(lead_id="lead_english_request")
        result = controller.advance("Can we speak in English?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["exact_next_question"], ENGLISH_QUESTIONS["business_understanding"])

    def test_english_answer_automatically_switches_follow_up_to_english(self):
        controller = Bot1StateController(lead_id="lead_auto_english")
        result = controller.advance("Yes, please go ahead")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["exact_next_question"], ENGLISH_QUESTIONS["business_understanding"])

    def test_mid_flow_english_request_does_not_capture_or_advance_state(self):
        controller = Bot1StateController(lead_id="lead_mid_flow_english")
        controller.advance("haan")

        result = controller.advance("Please speak in English")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["exact_next_question"], ENGLISH_QUESTIONS["business_understanding"])

    def test_english_preference_phrase_switches_without_advancing_state(self):
        controller = Bot1StateController(lead_id="lead_prefer_english")
        controller.advance("haan")

        result = controller.advance("I prefer English")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["exact_next_question"], ENGLISH_QUESTIONS["business_understanding"])

    def test_clear_english_sentence_switches_mid_flow_automatically(self):
        controller = Bot1StateController(lead_id="lead_auto_english_mid_flow")
        controller.advance("haan")
        controller.advance("interior designing")

        result = controller.advance("It is based in Pune")

        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "need_discovery")
        self.assertEqual(result["exact_next_question"], "Got it. " + ENGLISH_QUESTIONS["need_discovery"])

    def test_explicit_hindi_request_switches_back_without_advancing(self):
        controller = Bot1StateController(lead_id="lead_switch_back_hindi")
        controller.advance("Yes, please go ahead")

        result = controller.advance("Hindi mein baat karein")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["lead_language"], "hinglish")
        self.assertEqual(result["exact_next_question"], QUESTIONS["business_understanding"])

    def test_short_entity_answer_keeps_existing_conversation_language(self):
        controller = Bot1StateController(lead_id="lead_language_short_entity")
        controller.advance("haan")
        controller.advance("interior designing")

        result = controller.advance("Pune")

        self.assertEqual(result["captured_fields"]["lead_language"], "hinglish")
        self.assertEqual(result["current_state"], "need_discovery")
        self.assertEqual(result["exact_next_question"], "Thik hai. " + QUESTIONS["need_discovery"])

    def test_full_english_flow_uses_english_questions_and_closeout(self):
        controller = Bot1StateController(lead_id="lead_full_english")
        turns = [
            ("Yes, please go ahead", "business_understanding", ENGLISH_QUESTIONS["business_understanding"]),
            ("My business is interior designing", "business_understanding", "Got it, interior. Which city or market do you serve?"),
            ("It is based in Pune", "need_discovery", "Got it. " + ENGLISH_QUESTIONS["need_discovery"]),
            ("I need appointment booking", "current_process", "Alright. " + ENGLISH_QUESTIONS["current_process"]),
            ("We do not run ads and have no salesperson", "pain_points", "Alright. " + ENGLISH_QUESTIONS["pain_points"]),
            ("Our leads go cold fast", "volume_urgency", "Yes, both are common challenges. " + ENGLISH_QUESTIONS["volume_urgency"]),
            ("We get 50 leads and want to start next week", "decision_readiness", "Noted. " + ENGLISH_QUESTIONS["decision_readiness"]),
            ("I am the decision maker", "scheduling", "Alright. " + ENGLISH_QUESTIONS["scheduling"]),
            ("Call me tomorrow at 5 PM", "completed", ENGLISH_QUESTIONS["completed"]),
        ]
        for utterance, expected_state, expected_question in turns:
            result = controller.advance(utterance)
            self.assertEqual(result["current_state"], expected_state)
            self.assertEqual(result["exact_next_question"], expected_question)

        self.assertTrue(controller.fields["conversation_completed"])

    def test_early_callback_is_stored_but_scheduling_is_blocked(self):
        controller = Bot1StateController(lead_id="lead_early_callback")
        controller.advance("haan")
        result = controller.advance("mujhe kal shaam 5 baje call karna")

        self.assertEqual(result["captured_fields"]["early_callback_time"], "mujhe kal shaam 5 baje call karna")
        self.assertFalse(result["scheduling_allowed"])
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Sure, pehle ek cheez, Aap kaunsa business chala rahe hain? Aur aap kis city ya market ko serve karte hain?")

    def test_business_category_capture_moves_to_city(self):
        controller = Bot1StateController(lead_id="lead_business_moves_to_city")
        controller.advance("haan")
        result = controller.advance("interior designing ka business hai")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Samajh gaya, interior. Aap kis city ya market ko serve karte hain?")

    def test_unknown_business_category_is_cleaned_and_captured(self):
        controller = Bot1StateController(lead_id="lead_unknown_business")
        controller.advance("haan")
        result = controller.advance("bakery ka business hai")

        self.assertEqual(result["captured_fields"]["business_category"], "bakery")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Samajh gaya, bakery. Aap kis city ya market ko serve karte hain?")

    def test_common_spoken_business_categories_are_canonicalized(self):
        aliases = {
            "interior designing": "interior",
            "interier designer": "interior",
            "digital marketing agency": "digital marketing",
            "beauty parlour": "salon",
        }
        for answer, expected in aliases.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_canonical")
                controller.advance("haan")
                result = controller.advance(answer)
                self.assertEqual(result["captured_fields"]["business_category"], expected)

    def test_unrelated_business_transcript_is_not_echoed_as_category(self):
        controller = Bot1StateController(lead_id="lead_unrelated_business")
        controller.advance("haan")
        result = controller.advance("aap batao kuch aur")

        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_clear_english_unknown_business_is_captured_and_switches_language(self):
        controller = Bot1StateController(lead_id="lead_english_unknown")
        controller.advance("haan")
        result = controller.advance("My business is solar panel manufacturing")

        self.assertEqual(result["captured_fields"]["business_category"], "solar panel manufacturing")
        self.assertEqual(result["captured_fields"]["lead_language"], "english")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Got it, solar panel manufacturing. Which city or market do you serve?")

    def test_devanagari_interior_designing_capture_moves_to_city(self):
        controller = Bot1StateController(lead_id="lead_devanagari_interior")
        controller.advance("haan")
        result = controller.advance("इंटीरियर डिज़ाइनिंग")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Samajh gaya, interior. Aap kis city ya market ko serve karte hain?")

    def test_misheard_sentence_is_not_echoed_as_business_category(self):
        controller = Bot1StateController(lead_id="lead_misheard_business")
        controller.advance("haan")
        result = controller.advance("inke baare mein jana hai")

        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_live_noise_does_not_capture_business_category(self):
        controller = Bot1StateController(lead_id="lead_noise_category")
        controller.advance("This call will be recorded.")
        result = controller.advance("ये हाँ बोलो।बोलो।")

        self.assertEqual(result["captured_fields"]["business_category"], "")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_confused_user_repeat_does_not_use_fake_acknowledgement(self):
        controller = Bot1StateController(lead_id="lead_confused_repeat")
        controller.advance("haan")
        controller.advance("interior designing")
        result = controller.advance("Hello, kya bol rahe ho aap?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["city_or_area"], "")

    def test_city_only_answer_moves_to_lead_source(self):
        controller = Bot1StateController(lead_id="lead_city_only")
        controller.advance("haan")
        result = controller.advance("pune")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], "Samajh gaya, Pune. Aap kaunsa business chala rahe hain?")

    def test_unclean_city_does_not_get_noted_in_lead_source_question(self):
        fields = {
            "city_or_area": "not sure maybe",
        }
        self.assertEqual(question_for("need_discovery", fields, []), QUESTIONS["need_discovery"])

    def test_missing_city_uses_plain_lead_source_question(self):
        fields = {
            "city_or_area": "",
        }
        self.assertEqual(question_for("need_discovery", fields, []), QUESTIONS["need_discovery"])

    def test_manually_is_treated_as_current_lead_source(self):
        controller = Bot1StateController(lead_id="lead_manual_source")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
        })
        controller.current_state = "current_process"
        result = controller.advance("manually")

        self.assertEqual(result["captured_fields"]["current_lead_process"], "manual")
        self.assertEqual(result["current_state"], "pain_points")

    def test_dono_issue_moves_to_service_interest(self):
        controller = Bot1StateController(lead_id="lead_dono_issue")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": [],
        })
        controller.current_state = "need_discovery"
        result = controller.advance("mujhe dono issue hai mere bhai") # wait, need_discovery captures services
        self.assertEqual(result["current_state"], "need_discovery") # no service interest captured yet

    def test_dono_service_interest_moves_to_timeline(self):
        controller = Bot1StateController(lead_id="lead_dono_service")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": [],
        })
        controller.current_state = "need_discovery"
        result = controller.advance("dono") # "dono" captures ads and automation

        self.assertIn("ads", result["captured_fields"]["service_interest"])
        self.assertIn("automation", result["captured_fields"]["service_interest"])
        self.assertEqual(result["current_state"], "current_process")

    def test_hindi_city_pune_is_normalized(self):
        controller = Bot1StateController(lead_id="lead_hindi_city_pune")
        controller.advance("haan")
        result = controller.advance("मेरा business पुणे में है")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_hindi_ranchi_is_normalized(self):
        controller = Bot1StateController(lead_id="lead_hindi_ranchi")
        controller.advance("haan")
        result = controller.advance("रांची")

        self.assertEqual(result["captured_fields"]["city_or_area"], "Ranchi")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_hindi_service_both_moves_to_timeline(self):
        controller = Bot1StateController(lead_id="lead_hindi_service_both")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
        })
        controller.current_state = "need_discovery"
        result = controller.advance("मुझे दोनों में help चाहिए")

        self.assertEqual(result["captured_fields"]["service_interest"], ["ads", "automation"])
        self.assertEqual(result["current_state"], "current_process")

    def test_hindi_decision_yes_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_hindi_decision_yes")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
        })
        controller.current_state = "decision_readiness"
        result = controller.advance("हाँ मैं ही देखता हूँ")

        self.assertEqual(result["captured_fields"]["decision_maker_status"], "decision_maker")
        self.assertEqual(result["current_state"], "scheduling")

    def test_live_decision_confirmation_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_live_decision_confirm")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
        })
        controller.current_state = "decision_readiness"
        result = controller.advance("yes I am the owner")

        self.assertEqual(result["captured_fields"]["decision_maker_status"], "decision_maker")
        self.assertEqual(result["current_state"], "scheduling")

    def test_non_decision_maker_still_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_non_decision_maker")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
        })
        controller.current_state = "decision_readiness"
        result = controller.advance("nahi mere partner dekhte hain")

        self.assertEqual(result["captured_fields"]["decision_maker_status"], "decision_maker_unavailable")
        self.assertEqual(result["current_state"], "scheduling")

    def test_out_of_order_answers_capture_multiple_fields(self):
        controller = Bot1StateController(lead_id="lead_out_of_order")
        controller.advance("haan")
        result = controller.advance("interior designing in Pune")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "need_discovery")

    def test_callback_is_not_reasked_after_capture(self):
        controller = Bot1StateController(lead_id="lead_no_reask")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
            "callback_time": "tomorrow 5pm",
        })
        controller.current_state = "decision_readiness"
        result = controller.advance("yes I make the decision")

        self.assertEqual(result["current_state"], "completed")

    def test_happy_path_ends_in_completed_state(self):
        controller = Bot1StateController(lead_id="lead_happy_path")
        turns = [
            ("haan", "business_understanding"),
            ("interior designer in Ranchi", "need_discovery"),
            ("leads chahiye and follow up automation", "current_process"),
            ("hum ads chalate hain but salesperson nahi hai", "pain_points"),
            ("leads quality kharab hai", "volume_urgency"),
            ("100 leads aati hain and next week start karna hai", "decision_readiness"),
            ("haan main owner hoon", "scheduling"),
            ("kal shaam 5 baje demo call karo", "completed"),
        ]
        for utterance, expected_state in turns:
            result = controller.advance(utterance)
            self.assertEqual(result["current_state"], expected_state)

        self.assertTrue(controller.fields["conversation_completed"])

    def test_full_live_flow_reaches_callback_closeout(self):
        controller = Bot1StateController(lead_id="lead_live_flow")
        controller.advance("haan")
        controller.advance("solar panel manufacturing in Satara")
        controller.advance("appointment booking")
        controller.advance("telecaller")
        controller.advance("leads cold ho jati hain")
        controller.advance("50 leads within 15 days")
        controller.advance("yes I decides")
        result = controller.advance("demo kal 4:30 pm")

        self.assertEqual(result["current_state"], "completed")
        self.assertTrue(result["conversation_completed"])

    def test_callback_time_variants_close_conversation(self):
        variants = ["tomorrow evening", "after lunch", "Thursday 4 PM"]
        for time_val in variants:
            with self.subTest(time_val=time_val):
                controller = Bot1StateController(lead_id="lead_cb_variants")
                controller.fields.update({
                    "business_category": "interior",
                    "city_or_area": "Pune",
                    "service_interest": ["ads"],
                    "current_lead_process": "manual",
                    "pain_points": ["leads"],
                    "monthly_lead_volume": "10",
                    "urgency_timeline": "immediate",
                    "decision_maker_status": "decision_maker",
                })
                controller.current_state = "scheduling"
                result = controller.advance(time_val)
                self.assertEqual(result["current_state"], "completed")

    def test_callback_time_state_alias_closes_conversation(self):
        controller = Bot1StateController(lead_id="lead_alias_close")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
        })
        controller.current_state = "scheduling"
        result = controller.advance("kal shaam 5 baje call karo")

        self.assertEqual(result["current_state"], "completed")

    def test_blank_does_not_restart_decision_or_callback_states(self):
        controller = Bot1StateController(lead_id="lead_blank_restart")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
        })
        controller.current_state = "scheduling"
        result = controller.advance("")

        self.assertEqual(result["current_state"], "scheduling")

    def test_user_says_okay_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_okay_terminal")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
            "callback_time": "tomorrow 5pm",
            "conversation_completed": True,
        })
        controller.current_state = "completed"
        result = controller.advance("okay")

        self.assertEqual(result["current_state"], "completed")
        self.assertEqual(result["exact_next_question"], QUESTIONS["completed"])

    def test_user_says_thank_you_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_thanks_terminal")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
            "callback_time": "tomorrow 5pm",
            "conversation_completed": True,
        })
        controller.current_state = "completed"
        result = controller.advance("thank you")

        self.assertEqual(result["current_state"], "completed")

    def test_blank_after_closeout_stays_terminal(self):
        controller = Bot1StateController(lead_id="lead_blank_terminal")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
            "callback_time": "tomorrow 5pm",
            "conversation_completed": True,
        })
        controller.current_state = "completed"
        result = controller.advance("")

        self.assertEqual(result["current_state"], "completed")

    def test_same_session_does_not_restart_business_category_after_closeout(self):
        controller = Bot1StateController(lead_id="lead_no_restart")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
            "callback_time": "tomorrow 5pm",
            "conversation_completed": True,
        })
        controller.current_state = "completed"
        result = controller.advance("hello")

        self.assertEqual(result["current_state"], "completed")

    def test_bot1_handoff_contains_captured_fields_after_callback(self):
        controller = Bot1StateController(lead_id="lead_handoff")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
        })
        controller.current_state = "scheduling"
        result = controller.advance("tomorrow 5 PM")

        self.assertIn("bot1_handoff", result)
        self.assertEqual(result["bot1_handoff"]["lead_profile"]["business_category"], "interior")

    def test_full_live_like_hindi_flow(self):
        controller = Bot1StateController(lead_id="lead_hindi_live")
        controller.advance("haan")
        controller.advance("interior designing Pune")
        controller.advance("zyada leads chahiye")
        controller.advance("telecaller hai hamare paas")
        controller.advance("leads convert nahi ho rahi")
        controller.advance("100 leads aati hain and urgent hai")
        controller.advance("haan owner hoon")
        result = controller.advance("kal shaam 5 baje call")

        self.assertEqual(result["current_state"], "completed")

    def test_callback_phrase_is_captured_and_closes(self):
        controller = Bot1StateController(lead_id="lead_phrase_callback")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
        })
        controller.current_state = "scheduling"
        result = controller.advance("you can call me at 4 PM tomorrow")

        self.assertEqual(result["captured_fields"]["callback_time"], "4 PM tomorrow")
        self.assertEqual(result["current_state"], "completed")

    def test_busy_lead_moves_to_callback_with_new_wording(self):
        controller = Bot1StateController(lead_id="lead_busy")
        result = controller.advance("main abhi busy hoon baad mein call karna")

        self.assertEqual(result["current_state"], "scheduling")
        self.assertTrue(result["captured_fields"]["busy_callback_requested"])
        self.assertEqual(result["exact_next_question"], "Sure, kaunsa callback time best rahega?")

    def test_exact_busy_word_moves_to_callback(self):
        controller = Bot1StateController(lead_id="lead_exact_busy")
        result = controller.advance("busy")

        self.assertEqual(result["current_state"], "scheduling")
        self.assertTrue(result["captured_fields"]["busy_callback_requested"])
        self.assertEqual(result["exact_next_question"], "Sure, kaunsa callback time best rahega?")

    def test_not_interested_uses_updated_closeout(self):
        controller = Bot1StateController(lead_id="lead_not_interested")
        result = controller.advance("not interested")

        self.assertTrue(result["captured_fields"]["soft_save_attempted"])
        self.assertEqual(result["current_state"], "opening_permission")

        # second time saying not interested should trigger hard close
        result2 = controller.advance("no details needed not interested")
        self.assertEqual(result2["current_state"], "completed")
        self.assertEqual(result2["captured_fields"]["disposition"], "not_interested")

    def test_dnc_request_closes_and_marks_do_not_contact(self):
        controller = Bot1StateController(lead_id="lead_dnc")
        result = controller.advance("don't call me again")

        self.assertEqual(result["current_state"], "completed")
        self.assertTrue(result["captured_fields"]["do_not_contact"])
        self.assertEqual(result["captured_fields"]["disposition"], "do_not_contact")

    def test_exact_do_not_call_again_marks_dnc(self):
        controller = Bot1StateController(lead_id="lead_exact_dnc")
        result = controller.advance("Do not call again")

        self.assertEqual(result["captured_fields"]["disposition"], "do_not_contact")
        self.assertTrue(result["captured_fields"]["do_not_contact"])
        self.assertEqual(result["current_state"], "completed")

    def test_why_call_faq_answers_and_resumes_flow(self):
        controller = Bot1StateController(lead_id="lead_why_call")
        result = controller.advance("Why are you calling?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertEqual(result["resume_question"], QUESTIONS["business_understanding"])
        self.assertIn(QUESTIONS["business_understanding"], result["exact_next_question"])

    def test_company_and_source_faqs_resume_current_question(self):
        cases = {
            "Which company is this?": "Main Your Local Online team se bol raha hu.",
            "Where calling from?": "Main Your Local Online team se bol raha hu.",
        }
        for user_text, expected_answer in cases.items():
            with self.subTest(user_text=user_text):
                controller = Bot1StateController(lead_id="lead_company_faq")
                controller.advance("Yes, please go ahead")
                result = controller.advance(user_text)

                self.assertEqual(result["current_state"], "business_understanding")
                self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
                self.assertIn(expected_answer, result["exact_next_question"])
                self.assertIn("business", result["exact_next_question"].lower())

    def test_services_faq_resumes_without_a_sales_pitch(self):
        controller = Bot1StateController(lead_id="lead_services_faq", client_id="ranchi-digital-marketing-agency")
        controller.advance("Yes, please go ahead")
        result = controller.advance("What service?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertIn("Hum ads, lead generation, website", result["exact_next_question"])

    def test_whatsapp_faq_does_not_capture_whatsapp_as_lead_source(self):
        controller = Bot1StateController(lead_id="lead_whatsapp_faq")
        controller.advance("haan")
        controller.advance("interior designing in Pune")
        result = controller.advance("Details WhatsApp par bhej do")

        self.assertEqual(result["current_state"], "need_discovery")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertIn("WhatsApp par share", result["exact_next_question"])

    def test_pricing_question_answers_without_advancing_flow(self):
        controller = Bot1StateController(lead_id="lead_pricing")
        result = controller.advance("Pricing batao")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertEqual(result["faq_intent"], "pricing")

    def test_pricing_kya_hai_uses_pricing_answer(self):
        controller = Bot1StateController(lead_id="lead_pricing_kya_hai")
        result = controller.advance("Pricing kya hai?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertIn("Pricing services aur requirement", result["exact_next_question"])

    def test_ads_question_answers_and_preserves_business_category_state(self):
        controller = Bot1StateController(lead_id="lead_ads_question")
        controller.advance("haan")
        result = controller.advance("Ads kaise kaam karte hain?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["faq_intent"], "ads_explanation")

    def test_broad_service_question_categories_preserve_pending_state(self):
        examples = {
            "How does lead generation work?": "relevant prospects",
            "CRM follow-up kaise help karega?": "CRM leads ko organize",
        }
        for transcript, expected in examples.items():
            with self.subTest(transcript=transcript):
                controller = Bot1StateController(lead_id="lead_broad_services")
                controller.advance("haan")
                result = controller.advance(transcript)
                self.assertEqual(result["current_state"], "business_understanding")
                self.assertIn(expected, result["exact_next_question"])

    def test_automation_question_answers_and_preserves_city_state(self):
        controller = Bot1StateController(lead_id="lead_automation_q")
        controller.advance("haan")
        controller.advance("interior designing")
        result = controller.advance("Automation kaise help karega?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertIn("WhatsApp automation details sharing", result["exact_next_question"])

    def test_unknown_marketing_question_gets_safe_answer_without_field_capture(self):
        controller = Bot1StateController(lead_id="lead_unknown_mktg")
        controller.advance("Yes, please go ahead")
        result = controller.advance("Can you explain SEO for my business?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["faq_intent"], "seo_explanation")

    def test_out_of_scope_question_is_bounded_and_resumes_flow(self):
        controller = Bot1StateController(lead_id="lead_out_of_scope")
        controller.advance("haan")
        result = controller.advance("Aaj weather kaisa hai?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["faq_intent"], "unrelated_redirect")

    def test_compound_answer_plus_faq_advances_once_and_resumes_new_question(self):
        controller = Bot1StateController(lead_id="lead_compound_faq")
        controller.advance("Yes, please go ahead")
        result = controller.advance("Interior designing, what services do you provide?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["faq_intent"], "services")

    def test_compound_answer_plus_unknown_preserves_capture_and_uses_brain(self):
        controller = Bot1StateController(lead_id="lead_compound_unk")
        controller.advance("Yes, please go ahead")
        result = controller.advance("Interior designing, can you explain SEO?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["faq_intent"], "seo_explanation")

    def test_bot1_brain_custom_config_cannot_override_strict_faq_answers(self):
        custom_brain = {
            "brand_name": "Acme Growth",
            "company_intro": "We are Acme Growth.",
            "call_purpose": "Custom purpose",
            "location_or_identity_answer": "Calling from Acme Growth",
            "services_summary": "Acme services",
            "pricing_policy": "Acme pricing",
            "guarantee_policy": "Acme guarantee",
            "unknown_business_fallback": "Acme unknown",
            "service_categories": {},
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "bot1_brain.json")
            with open(path, "w", encoding="utf-8") as h:
                json.dump(custom_brain, h)
            with patch.dict(os.environ, {"BOT1_BRAIN_CONFIG_PATH": path}, clear=False):
                controller_module._BOT1_BRAIN_CACHE.clear()
                controller = Bot1StateController(lead_id="lead_custom_brain")
                controller.advance("Yes, please go ahead")
                result = controller.advance("Pricing kya hai?")
                self.assertIn("Pricing services aur requirement", result["exact_next_question"])
                self.assertNotIn("Acme pricing", result["exact_next_question"])

    def test_missing_bot1_brain_config_uses_safe_defaults(self):
        missing_path = os.path.join(tempfile.gettempdir(), "missing-bot1-brain.json")
        with patch.dict(os.environ, {"BOT1_BRAIN_CONFIG_PATH": missing_path}, clear=False):
            controller_module._BOT1_BRAIN_CACHE.clear()
            controller = Bot1StateController(lead_id="lead_missing_brain")
            controller.advance("Yes, please go ahead")
            result = controller.advance("Pricing kya hai?")
            self.assertIn("Pricing services aur requirement", result["exact_next_question"])

    def test_short_timeline_answer_with_question_mark_is_still_captured(self):
        controller = Bot1StateController(lead_id="lead_timeline_qmark")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("kal?")

        self.assertTrue(result["captured_fields"]["urgency_timeline"])
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_timeline_within_15_days_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_15")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("within 15 days")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "within_15_days")
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_timeline_next_week_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_week")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("next week")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "this_week")
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_timeline_agle_month_advances_to_decision_maker(self):
        controller = Bot1StateController(lead_id="lead_timeline_month")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("agle month")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "later")
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_sanitize_quoted_preview_payload_text(self):
        controller = Bot1StateController(lead_id="lead_quotes")
        controller.advance('"haan"')
        result = controller.advance('"haan interior designing ka business hai"')

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["current_state"], "business_understanding")

    def test_confusion_word_does_not_capture_pain_point(self):
        controller = Bot1StateController(lead_id="lead_confusion_pain")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
        })
        controller.current_state = "pain_points"
        result = controller.advance("kya?")

        self.assertEqual(result["current_state"], "pain_points")
        self.assertEqual(result["captured_fields"]["pain_points"], [])

    def test_hello_does_not_capture_service_interest_mid_call(self):
        controller = Bot1StateController(lead_id="lead_hello_service")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
        })
        controller.current_state = "need_discovery"
        result = controller.advance("hello?")

        self.assertEqual(result["current_state"], "need_discovery")
        self.assertEqual(result["captured_fields"]["service_interest"], [])

    def test_partial_business_transcript_does_not_advance(self):
        controller = Bot1StateController(lead_id="lead_partial_business")
        controller.advance("haan")
        result = controller.advance("mera business, a")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["captured_fields"]["business_category"], "")

    def test_business_answer_does_not_become_city(self):
        controller = Bot1StateController(lead_id="lead_biz_not_city")
        controller.advance("haan")
        result = controller.advance("interior designing, ma'am")

        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["captured_fields"]["city_or_area"], "")

    def test_service_fragment_does_not_become_timeline(self):
        controller = Bot1StateController(lead_id="lead_serv_not_time")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("nahi to ads chah")

        self.assertEqual(result["current_state"], "volume_urgency")
        self.assertEqual(result["captured_fields"]["urgency_timeline"], "")

    def test_decision_maker_unavailable_does_not_generic_schedule(self):
        controller = Bot1StateController(lead_id="lead_dm_unavail")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
        })
        controller.current_state = "decision_readiness"
        result = controller.advance("Decision nahi leta hoon")

        self.assertEqual(result["captured_fields"]["decision_maker_status"], "decision_maker_unavailable")
        self.assertEqual(result["current_state"], "scheduling")

    def test_devanagari_urgency_timeline_advances(self):
        controller = Bot1StateController(lead_id="lead_devanagari_urgency")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"
        result = controller.advance("अ, अगले 15 दिनों से।")

        self.assertEqual(result["captured_fields"]["urgency_timeline"], "within_15_days")
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_timeline_time_does_not_skip_callback_question(self):
        controller = Bot1StateController(lead_id="lead_timeline_time_skip")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
        })
        controller.current_state = "volume_urgency"

        # user provides timeline time Kal 5 baje
        result = controller.advance("kal 5 baje")
        self.assertEqual(result["current_state"], "decision_readiness")

    def test_spoken_pandrah_din_advances_without_repeating_timeline(self):
        for answer in [
            "अगले पंद्रह दिनों में",
            "अगले पन्द्रह दिन में",
            "agle pandrah din mein",
            "within fifteen days",
            "दो हफ्ते में",
        ]:
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_spoken_pandrah")
                controller.fields.update({
                    "business_category": "interior",
                    "city_or_area": "Pune",
                    "service_interest": ["ads"],
                    "current_lead_process": "manual",
                    "pain_points": ["leads"],
                    "monthly_lead_volume": "10",
                })
                controller.current_state = "volume_urgency"
                result = controller.advance(answer)
                self.assertEqual(result["captured_fields"]["urgency_timeline"], "within_15_days")
                self.assertEqual(result["current_state"], "decision_readiness")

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
                controller = Bot1StateController(lead_id="lead_any_start")
                controller.fields.update({
                    "business_category": "interior",
                    "city_or_area": "Pune",
                    "service_interest": ["ads"],
                    "current_lead_process": "manual",
                    "pain_points": ["leads"],
                    "monthly_lead_volume": "10",
                })
                controller.current_state = "volume_urgency"
                result = controller.advance(answer)
                self.assertEqual(result["captured_fields"]["urgency_timeline"], expected)
                self.assertEqual(result["current_state"], "decision_readiness")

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
                self.assertEqual(result["current_state"], "need_discovery")

    def test_open_ended_start_timeline_is_captured(self):
        answers = [
            "quarter ke end tak",
            "after Diwali",
            "when budget is approved",
        ]
        for answer in answers:
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_open_timeline")
                controller.fields.update({
                    "business_category": "interior",
                    "city_or_area": "Pune",
                    "service_interest": ["ads"],
                    "current_lead_process": "manual",
                    "pain_points": ["leads"],
                    "monthly_lead_volume": "10",
                })
                controller.current_state = "volume_urgency"
                result = controller.advance(answer)

                self.assertTrue(result["captured_fields"]["urgency_timeline"])
                self.assertEqual(result["current_state"], "decision_readiness")

    def test_open_ended_callback_time_is_cleaned_and_closes(self):
        answers = {
            "you can call me after lunch": "after lunch",
            "aap mujhe call kar lena jab free ho": "jab free ho",
            "Thursday ko 4:30 pm": "Thursday ko 4:30 pm",
        }
        for answer, expected in answers.items():
            with self.subTest(answer=answer):
                controller = Bot1StateController(lead_id="lead_open_cb")
                controller.fields.update({
                    "business_category": "interior",
                    "city_or_area": "Pune",
                    "service_interest": ["ads"],
                    "current_lead_process": "manual",
                    "pain_points": ["leads"],
                    "monthly_lead_volume": "10",
                    "urgency_timeline": "immediate",
                    "decision_maker_status": "decision_maker",
                })
                controller.current_state = "scheduling"
                result = controller.advance(answer)

                self.assertEqual(result["captured_fields"]["callback_time"], expected)
                self.assertTrue(result["conversation_completed"])

    def test_callback_acknowledgement_does_not_fake_a_time(self):
        controller = Bot1StateController(lead_id="lead_cb_ack")
        controller.fields.update({
            "business_category": "interior",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
            "current_lead_process": "manual",
            "pain_points": ["leads"],
            "monthly_lead_volume": "10",
            "urgency_timeline": "immediate",
            "decision_maker_status": "decision_maker",
        })
        controller.current_state = "scheduling"

        for answer in ["okay", "not sure"]:
            with self.subTest(answer=answer):
                result = controller.advance(answer)
                self.assertEqual(result["captured_fields"]["callback_time"], "")
                self.assertEqual(result["current_state"], "scheduling")
                self.assertFalse(result["conversation_completed"])
    def test_new_bot1_fixes_scenarios(self):
        # Scenario 1: "Interior designing, what services do you provide?"
        # - captures business: "interior designing"
        # - captures business_category: "interior"
        # - answers FAQ: services response
        # - resumes with the missing city question immediately
        controller = Bot1StateController(lead_id="test_scenario_1")
        controller.advance("Yes, please go ahead")
        result = controller.advance("Interior designing, what services do you provide?")
        
        self.assertEqual(result["captured_fields"]["business"], "Interior designing")
        self.assertEqual(result["captured_fields"]["business_category"], "interior")
        self.assertEqual(result["faq_intent"], "services")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("city", result["exact_next_question"].lower())

        # Scenario 2: "It is based in Pune"
        # - English detection works (language set to english)
        # - city capture works (city_or_area set to Pune)
        controller2 = Bot1StateController(lead_id="test_scenario_2")
        controller2.advance("haan")
        controller2.advance("interior designing")
        result2 = controller2.advance("It is based in Pune")

        self.assertEqual(result2["captured_fields"]["lead_language"], "english")
        self.assertEqual(result2["captured_fields"]["city_or_area"], "Pune")

        # Scenario 3: "Yes, please go ahead"
        # - resume intent works despite English marker cleanup
        controller3 = Bot1StateController(lead_id="test_scenario_3")
        result3 = controller3.advance("Yes, please go ahead")
        
        self.assertEqual(result3["captured_fields"]["lead_language"], "english")
        self.assertEqual(result3["current_state"], "business_understanding")
        self.assertEqual(result3["exact_next_question"], ENGLISH_QUESTIONS["business_understanding"])

        # Scenario 4: Make sure `i` marker does not cause bad matching inside other words.
        controller4 = Bot1StateController(lead_id="test_scenario_4")
        result4 = controller4.advance("Mera business hai")
        self.assertEqual(result4["captured_fields"]["lead_language"], "hinglish")


class LiveTranscriptQATests(unittest.TestCase):
    """Live transcript fixture tests for identity/source FAQ intents and ads/salesperson capture."""

    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    def test_aap_kaun_bol_rahe_ho_classifies_who_are_you_and_resumes(self):
        """'aap kaun bol rahe ho' -> who_are_you answer plus business question"""
        controller = Bot1StateController(lead_id="live_who_1")
        result = controller.advance("aap kaun bol rahe ho")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertIn(result["faq_intent"], {"who_are_you", "where_from", "company"})
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])
        self.assertIn("Your Local Online", result["exact_next_question"])

    def test_kaun_baat_kar_raha_classifies_who_are_you(self):
        """'kaun baat kar raha hai' -> who_are_you intent"""
        controller = Bot1StateController(lead_id="live_who_2")
        result = controller.advance("kaun baat kar raha hai")

        self.assertIn(result["faq_intent"], {"who_are_you", "company"})
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])
        self.assertIn("Your Local Online", result["exact_next_question"])

    def test_kaha_se_bol_rahe_ho_classifies_where_from_and_resumes(self):
        """'kaha se bol rahe ho' -> where_from answer plus business question"""
        controller = Bot1StateController(lead_id="live_where_1")
        result = controller.advance("kaha se bol rahe ho")

        self.assertEqual(result["faq_intent"], "where_from")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Your Local Online", result["exact_next_question"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_call_kyun_kiya_classifies_why_call_and_resumes(self):
        """'call kyun kiya' -> why_call answer plus business question"""
        controller = Bot1StateController(lead_id="live_why_1")
        result = controller.advance("call kyun kiya")

        self.assertEqual(result["faq_intent"], "why_call")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_kyu_call_kiya_classifies_why_call(self):
        """'kyu call kiya' -> why_call intent"""
        controller = Bot1StateController(lead_id="live_why_2")
        result = controller.advance("kyu call kiya")

        self.assertEqual(result["faq_intent"], "why_call")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_why_did_you_call_english_classifies_why_call(self):
        """'why did you call' -> why_call intent"""
        controller = Bot1StateController(lead_id="live_why_3")
        result = controller.advance("why did you call")

        self.assertEqual(result["faq_intent"], "why_call")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_number_kaha_se_mila_classifies_lead_source_and_resumes(self):
        """'aapko mera number kaha se mila' -> lead_source answer plus business question"""
        controller = Bot1StateController(lead_id="live_leadsrc_1")
        result = controller.advance("aapko mera number kaha se mila")

        self.assertEqual(result["faq_intent"], "lead_source")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])
        self.assertIn("marketing inquiry", result["exact_next_question"])

    def test_number_kahan_se_mila_variant_classifies_lead_source(self):
        """'number kahan se mila' -> lead_source intent"""
        controller = Bot1StateController(lead_id="live_leadsrc_2")
        result = controller.advance("number kahan se mila")

        self.assertEqual(result["faq_intent"], "lead_source")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_aap_log_kya_karte_ho_classifies_services_and_resumes(self):
        """'aap log kya karte ho' -> services answer plus business question"""
        controller = Bot1StateController(lead_id="live_services_1")
        result = controller.advance("aap log kya karte ho")

        self.assertEqual(result["faq_intent"], "services")
        self.assertEqual(result["answer_source"], "local_brain")
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("ads", result["exact_next_question"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_ads_chalata_hu_captures_already_running_ads(self):
        """'ads chalata hu' -> already_running_ads=yes captured at current_process state"""
        controller = Bot1StateController(lead_id="live_ads_1")
        controller.fields.update({
            "business_category": "restaurant",
            "city_or_area": "Pune",
            "service_interest": ["ads"],
        })
        controller.current_state = "current_process"
        result = controller.advance("ads chalata hu")

        self.assertEqual(result["captured_fields"]["already_running_ads"], "yes")

    def test_hum_ads_run_karte_hain_captures_already_running_ads(self):
        """'hum ads run karte hain' -> already_running_ads=yes"""
        controller = Bot1StateController(lead_id="live_ads_2")
        controller.fields.update({
            "business_category": "salon",
            "city_or_area": "Mumbai",
            "service_interest": ["leads"],
        })
        controller.current_state = "current_process"
        result = controller.advance("hum ads run karte hain aur telecaller hai")

        self.assertEqual(result["captured_fields"]["already_running_ads"], "yes")
        self.assertEqual(result["captured_fields"]["salesperson_present"], "yes")

    def test_compound_ads_and_salesperson_captured_from_live_stt(self):
        """'hum ads run karte hain aur telecaller hai' captures both fields"""
        from bot1_state_controller import detect_current_process_fields
        result = detect_current_process_fields("hum ads run karte hain aur telecaller hai")
        self.assertEqual(result.get("already_running_ads"), "yes")
        self.assertEqual(result.get("salesperson_present"), "yes")

    def test_identity_faq_immediately_resumes_pending_preset_question(self):
        """Identity FAQ answers and appends the pending preset question in one turn"""
        controller = Bot1StateController(lead_id="live_resume_1")
        result1 = controller.advance("aap kaun bol rahe ho")
        self.assertFalse(result1["captured_fields"]["awaiting_resume_after_brain"])
        self.assertEqual(result1["current_state"], "business_understanding")
        self.assertIn("business", result1["exact_next_question"].lower())

    def test_why_call_faq_immediately_resumes_pending_question(self):
        """why_call FAQ answers and appends the pending preset question in one turn"""
        controller = Bot1StateController(lead_id="live_resume_2")
        result1 = controller.advance("call kyun kiya")
        self.assertFalse(result1["captured_fields"]["awaiting_resume_after_brain"])
        self.assertEqual(result1["current_state"], "business_understanding")
        self.assertIn("business", result1["exact_next_question"].lower())

    def test_restaurant_in_pune_after_faq_captures_business_and_city(self):
        """'Restaurant in Pune' after FAQ still captures business + city and advances"""
        controller = Bot1StateController(lead_id="live_biz_after_faq")
        # First trigger a FAQ
        controller.advance("aap log kya karte ho")
        # Then user provides actual answer
        result = controller.advance("Restaurant in Pune")

        self.assertEqual(result["captured_fields"]["business_category"], "restaurant")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "need_discovery")

    def test_which_company_is_this_classifies_who_are_you(self):
        """'Which company is this?' -> who_are_you intent, answer contains brand name"""
        controller = Bot1StateController(lead_id="live_company_1")
        result = controller.advance("Which company is this?")

        self.assertIn(result["faq_intent"], {"who_are_you", "company"})
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Your Local Online", result["exact_next_question"])
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_mixed_devanagari_identity_question_does_not_fall_to_unrelated(self):
        """Mixed Devanagari/Hinglish identity questions should NOT classify as unrelated_redirect"""
        mixed_inputs = [
            "aap kaun bol rahe ho",
            "kaha se bol rahe ho",
            "call kyun kiya",
            "number kaha se mila",
        ]
        for text in mixed_inputs:
            with self.subTest(text=text):
                controller = Bot1StateController(lead_id="live_devanagari_test")
                result = controller.advance(text)
                self.assertNotEqual(result["faq_intent"], "unrelated_redirect",
                    f"'{text}' should not be unrelated_redirect")
                self.assertNotEqual(result.get("off_flow_intent", ""), "unrelated_redirect",
                    f"'{text}' should not be unrelated_redirect as off_flow_intent")

    def test_identity_answer_contains_brand_name_not_generic_line(self):
        """Identity/source answers must mention brand name, not the old generic redirect line"""
        identity_queries = [
            "aap kaun bol rahe ho",
            "kaha se bol rahe ho",
            "call kyun kiya",
            "aapko mera number kaha se mila",
            "aap log kya karte ho",
        ]
        old_generic = "Main is call mein mainly"
        for text in identity_queries:
            with self.subTest(text=text):
                controller = Bot1StateController(lead_id="live_brand_check")
                result = controller.advance(text)
                self.assertNotIn(old_generic, result["exact_next_question"],
                    f"'{text}' returned old generic redirect instead of proper answer")


class ConfigurableStartupAndScenariosTests(unittest.TestCase):
    """Tests for configurable startup flow and Scenarios A-G."""

    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    def _get_mock_brain(self):
        import copy
        mock_brain = copy.deepcopy(controller_module.BOT1_BRAIN_DEFAULT_CONFIG)
        mock_brain["start_state"] = "confirm_enquiry"
        mock_brain["call_purpose"] = "Aapne marketing services ke liye inquiry ki thi, isi follow up ke liye call kiya hai."
        mock_brain["lead_source_policy"] = "Aapka contact marketing inquiry ke through mila tha. Main sirf requirement confirm kar raha hu."
        return mock_brain

    def test_default_startup_state_is_opening_permission(self):
        """By default, the controller should start with the strict opening permission line."""
        controller = Bot1StateController(lead_id="test_default")
        self.assertEqual(controller.current_state, "opening_permission")
        self.assertEqual(controller.exact_next_question, controller_module.OPENING_PERMISSION)

    def test_config_cannot_override_strict_opening_permission(self):
        """Config start_state cannot override the strict first backend line."""
        mock_brain = self._get_mock_brain()
        mock_brain["brand_name"] = "Custom Brand"
        controller_module._BOT1_BRAIN_CACHE["mock_client|"] = mock_brain

        controller = Bot1StateController(lead_id="test_config_intro", client_id="mock_client")
        self.assertEqual(controller.current_state, "opening_permission")
        self.assertEqual(controller.exact_next_question, controller_module.OPENING_PERMISSION)

    def test_scenario_a_haan_bolo_from_confirm_enquiry(self):
        """Scenario A: User says 'Haan bolo' at confirm_enquiry -> transitions to business_understanding."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_a|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_a", client_id="mock_client_a")
        res = controller.advance("Haan bolo")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business chala rahe hain?", res["exact_next_question"])
        self.assertEqual(res["exact_next_question"], QUESTIONS["business_understanding"])

    def test_scenario_b_identity_faq_at_confirm_enquiry(self):
        """Scenario B: 'Aap kaun bol rahe ho?' at opening -> answers identity and resumes."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_b|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_b", client_id="mock_client_b")
        res = controller.advance("Aap kaun bol rahe ho?")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertEqual(res["answer_source"], "local_brain")
        self.assertIn(res["faq_intent"] or res["captured_fields"]["last_brain_intent"], {"who_are_you", "company"})
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Your Local Online team se bol raha hu", res["exact_next_question"])
        self.assertIn("Aap kaunsa business", res["exact_next_question"])

    def test_scenario_c_where_from_faq_at_confirm_enquiry(self):
        """Scenario C: 'Kaha se bol rahe ho?' at opening -> answers where_from and resumes."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_c|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_c", client_id="mock_client_c")
        res = controller.advance("Kaha se bol rahe ho?")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertEqual(res["answer_source"], "local_brain")
        self.assertEqual(res["faq_intent"], "where_from")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("marketing inquiry follow up call hai", res["exact_next_question"])
        self.assertIn("Aap kaunsa business", res["exact_next_question"])

    def test_scenario_d_why_call_faq_at_confirm_enquiry(self):
        """Scenario D: 'Call kyun kiya?' at opening -> answers why_call and resumes."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_d|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_d", client_id="mock_client_d")
        res = controller.advance("Call kyun kiya?")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertEqual(res["answer_source"], "local_brain")
        self.assertEqual(res["faq_intent"], "why_call")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("inquiry ki thi, isi follow up ke liye call kiya hai", res["exact_next_question"])
        self.assertIn("Aap kaunsa business", res["exact_next_question"])

    def test_scenario_e_lead_source_faq_at_confirm_enquiry(self):
        """Scenario E: 'Aapko mera number kaha se mila?' at opening -> answers lead_source and resumes."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_e|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_e", client_id="mock_client_e")
        res = controller.advance("Aapko mera number kaha se mila?")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertEqual(res["answer_source"], "local_brain")
        self.assertEqual(res["faq_intent"], "lead_source")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("inquiry ke through mila tha", res["exact_next_question"])
        self.assertIn("Aap kaunsa business", res["exact_next_question"])

    def test_scenario_f_haan_bolo_after_faq_resumes(self):
        """Scenario F: After identity FAQ, 'Haan bolo' resumes and transitions to business_understanding."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_f|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_f", client_id="mock_client_f")
        res = controller.advance("Aap kaun bol rahe ho?")

        self.assertEqual(res["current_state"], "business_understanding")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("Aap kaunsa business chala rahe hain?", res["exact_next_question"])

    def test_scenario_g_fields_captured_advances_past_business_understanding(self):
        """Scenario G: 'Restaurant in Pune' captures business + city and advances directly to need_discovery."""
        mock_brain = self._get_mock_brain()
        controller_module._BOT1_BRAIN_CACHE["mock_client_g|"] = mock_brain

        controller = Bot1StateController(lead_id="test_scen_g", client_id="mock_client_g")
        res = controller.advance("Restaurant in Pune")

        self.assertEqual(res["captured_fields"]["business_category"], "restaurant")
        self.assertEqual(res["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(res["current_state"], "need_discovery")
        self.assertFalse(res["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn("leads chahiye, appointment booking chahiye", res["exact_next_question"])


class StrictPriorityRouterTests(unittest.TestCase):
    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    def assertNoDevanagari(self, text):
        self.assertNotRegex(text, r"[\u0900-\u097f]")

    def test_first_response_is_always_exact_opening_permission(self):
        controller = Bot1StateController(lead_id="strict_first")
        result = controller.response()

        self.assertEqual(result["current_state"], "opening_permission")
        self.assertEqual(result["exact_next_question"], controller_module.OPENING_PERMISSION)
        self.assertNotIn("Aap kaunsa business", result["exact_next_question"])

    def test_haan_bolo_after_opening_asks_business_understanding(self):
        controller = Bot1StateController(lead_id="strict_haan")
        result = controller.advance("haan bolo")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertEqual(result["exact_next_question"], QUESTIONS["business_understanding"])

    def test_opening_faq_answers_and_asks_business_understanding(self):
        cases = {
            "aap kaun bol rahe ho": "Main Your Local Online team se bol raha hu.",
            "kaha se bol rahe ho": "Ye marketing inquiry follow up call hai.",
            "call kyun kiya": "Aapne marketing services ke liye inquiry ki thi",
            "aapko mera number kaha se mila": "Aapka contact marketing inquiry ke through mila tha.",
        }
        for user_text, answer_part in cases.items():
            with self.subTest(user_text=user_text):
                controller = Bot1StateController(lead_id="strict_faq")
                result = controller.advance(user_text)

                self.assertEqual(result["current_state"], "business_understanding")
                self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
                self.assertIn(answer_part, result["exact_next_question"])
                self.assertIn(QUESTIONS["business_understanding"], result["exact_next_question"])
                self.assertNoDevanagari(result["exact_next_question"])

    def test_restaurant_pune_captures_and_advances(self):
        controller = Bot1StateController(lead_id="strict_restaurant")
        controller.advance("haan bolo")
        result = controller.advance("Restaurant Pune")

        self.assertEqual(result["captured_fields"]["business_category"], "restaurant")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "need_discovery")
        self.assertIn(QUESTIONS["need_discovery"], result["exact_next_question"])

    def test_restaurant_pune_services_question_captures_answers_and_advances(self):
        controller = Bot1StateController(lead_id="strict_restaurant_services")
        controller.advance("haan bolo")
        result = controller.advance("Restaurant Pune hai, aap log kya karte ho?")

        self.assertEqual(result["captured_fields"]["business_category"], "restaurant")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["faq_intent"], "services")
        self.assertIn("Hum ads, lead generation, website", result["exact_next_question"])
        self.assertIn(QUESTIONS["need_discovery"], result["exact_next_question"])

    def test_ads_chalata_hu_captures_ads_but_still_asks_business(self):
        controller = Bot1StateController(lead_id="strict_ads_missing_business")
        controller.advance("haan bolo")
        result = controller.advance("ads chalata hu")

        self.assertEqual(result["captured_fields"]["already_running_ads"], "yes")
        self.assertEqual(result["current_state"], "business_understanding")
        self.assertIn("Aap kaunsa business", result["exact_next_question"])

    def test_hold_busy_wrong_number_and_unclear_priorities(self):
        hold = Bot1StateController(lead_id="strict_hold").advance("ek minute")
        self.assertEqual(hold["exact_next_question"], "Sure, boliye.")

        busy = Bot1StateController(lead_id="strict_busy").advance("busy")
        self.assertEqual(busy["current_state"], "scheduling")
        self.assertNotIn("Aap kaunsa business", busy["exact_next_question"])

        wrong = Bot1StateController(lead_id="strict_wrong").advance("wrong number")
        self.assertEqual(wrong["current_state"], "completed")
        self.assertTrue(wrong["captured_fields"]["do_not_contact"])

        unclear = Bot1StateController(lead_id="strict_unclear").advance("")
        self.assertEqual(
            unclear["exact_next_question"],
            "Sorry, clear nahi hua. Aap ek baar dobara bolenge?",
        )
        self.assertEqual(unclear["current_state"], "opening_permission")


class BasicCallerInterruptTests(unittest.TestCase):
    """Caller-origin questions stay local and resume the controller immediately."""

    def setUp(self):
        controller_module._BOT1_BRAIN_CACHE.clear()

    @patch("bot1_state_controller.classify_with_external_nlu")
    @patch.dict(
        os.environ,
        {
            "OPENAI_API_KEY": "test-only-key",
            "BOT1_EXTERNAL_NLU_ENABLED": "true",
            "BOT1_ALLOW_EXTERNAL_NLU_IN_TESTS": "true",
        },
        clear=False,
    )
    def test_basic_caller_questions_are_local_global_interrupts(self, mocked_external):
        cases = {
            "aap kaun bol rahe ho?": "who_are_you",
            "aap kahan se baat kar rahe ho?": "where_from",
            "call kyu kiya?": "why_call",
            "mera number kahan se mila?": "lead_source",
            "kaunsi company?": "who_are_you",
            "who are you?": "who_are_you",
            "why are you calling?": "why_call",
            "how did you get my number?": "lead_source",
        }
        for user_text, expected_intent in cases.items():
            with self.subTest(user_text=user_text):
                controller = Bot1StateController(lead_id="basic_interrupt")
                controller.current_state = "need_discovery"
                result = controller.advance(user_text)

                self.assertEqual(result["nlu_intent"], expected_intent)
                self.assertFalse(result["used_openai_api"])
                self.assertEqual(result["answer_source"], "local_guard")
                self.assertEqual(result["current_state"], "need_discovery")
                self.assertFalse(
                    result["captured_fields"]["awaiting_continue_after_interruption"]
                )
                self.assertFalse(
                    result["captured_fields"]["awaiting_resume_after_brain"]
                )
                expected_question = (
                    ENGLISH_QUESTIONS["need_discovery"]
                    if result["captured_fields"]["lead_language"] == "english"
                    else QUESTIONS["need_discovery"]
                )
                self.assertIn(expected_question, result["spoken_reply"])
                self.assertNotIn("Sorry, clear nahi hua", result["spoken_reply"])
        mocked_external.assert_not_called()

    @patch("bot1_state_controller.classify_with_external_nlu")
    @patch.dict(
        os.environ,
        {
            "OPENAI_API_KEY": "test-only-key",
            "BOT1_EXTERNAL_NLU_ENABLED": "true",
            "BOT1_ALLOW_EXTERNAL_NLU_IN_TESTS": "true",
        },
        clear=False,
    )
    def test_mixed_business_and_caller_question_captures_then_resumes(self, mocked_external):
        controller = Bot1StateController(lead_id="mixed_basic_interrupt")
        controller.current_state = "business_understanding"
        result = controller.advance(
            "Mera interior designing business hai, Pune target karta hu. "
            "Aap kahan se bol rahe ho?"
        )

        self.assertEqual(result["captured_fields"]["business_category"], "interior designing")
        self.assertEqual(result["captured_fields"]["city_or_area"], "Pune")
        self.assertEqual(result["current_state"], "need_discovery")
        self.assertFalse(result["used_openai_api"])
        self.assertFalse(result["captured_fields"]["awaiting_resume_after_brain"])
        self.assertIn(QUESTIONS["need_discovery"], result["spoken_reply"])
        mocked_external.assert_not_called()

    @patch("bot1_state_controller.classify_with_external_nlu")
    @patch.dict(
        os.environ,
        {
            "OPENAI_API_KEY": "test-only-key",
            "BOT1_EXTERNAL_NLU_ENABLED": "true",
            "BOT1_ALLOW_EXTERNAL_NLU_IN_TESTS": "true",
        },
        clear=False,
    )
    def test_opening_caller_question_continues_with_first_business_question(self, mocked_external):
        controller = Bot1StateController(lead_id="opening_basic_interrupt")
        result = controller.advance("Aap kaun bol rahe ho?")

        self.assertEqual(result["current_state"], "business_understanding")
        self.assertTrue(result["captured_fields"]["enquiry_confirmed"])
        self.assertFalse(result["used_openai_api"])
        self.assertFalse(
            result["captured_fields"]["awaiting_continue_after_interruption"]
        )
        self.assertIn(QUESTIONS["business_understanding"], result["spoken_reply"])
        mocked_external.assert_not_called()


if __name__ == "__main__":
    unittest.main()

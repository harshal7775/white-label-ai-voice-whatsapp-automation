
import json
import logging
import os
import re
import sys
import time
import urllib.error
import urllib.request
from copy import deepcopy
from typing import Any, Dict, List, Optional, Tuple


logger = logging.getLogger("bot1_state_controller")


REQUIRED_BEFORE_CALLBACK = [
    "business_category",
    "current_lead_process",
    "pain_points",
    "service_interest",
]

FLOW = [
    "opening_permission",
    "business_understanding",
    "need_discovery",
    "current_process",
    "pain_points",
    "volume_urgency",
    "decision_readiness",
    "scheduling",
    "completed",
]

FIELD_BY_STATE = {
    "business_understanding": "business_category",
    "need_discovery": "service_interest",
    "current_process": "current_lead_process",
    "pain_points": "pain_points",
    "volume_urgency": "monthly_lead_volume",
    "decision_readiness": "decision_maker_status",
    "scheduling": "callback_time",
}

OPENING_PERMISSION = (
    "Namaste, main RIVA bol rahi hoon Next In Wave se. "
    "Aapne AI sales aur marketing automation me interest dikhaya tha, "
    "toh socha aapse khud baat kar loon. "
    "Kya abhi do minute baat kar sakte hain?"
)

ENGLISH_OPENING_PERMISSION = (
    "Hi, this is RIVA from Next In Wave. "
    "You'd shown interest in our AI sales and marketing automation, "
    "so I thought I'd personally reach out. "
    "I'll keep it quick — is now a good time to chat?"
)


def clean_lead_name(lead_name: str) -> str:
    """Return a short, speakable first name for the greeting, or '' if unusable.

    The lead name arrives from GHL via Exotel custom parameters and can be empty,
    a full name, or junk ("null", a phone number, a title). We keep only the first
    name token and reject anything that does not look like a real name, so the bot
    never greets the caller with garbage. Returning '' keeps the original
    non-personalised greeting and preserves existing nameless behaviour.
    """
    if not lead_name:
        return ""
    raw = str(lead_name).strip()
    if not raw:
        return ""
    if raw.lower() in {"null", "none", "undefined", "lead", "customer", "unknown", "test", "na"}:
        return ""
    parts = [p.strip(".,;:!?\"'()[]{}") for p in raw.split()]
    parts = [p for p in parts if p]
    if not parts:
        return ""
    first = parts[0]
    if first.lower() in {"mr", "mrs", "ms", "dr", "shri", "smt", "sri"} and len(parts) > 1:
        first = parts[1]
    if not any(ch.isalpha() for ch in first):
        return ""
    if not (2 <= len(first) <= 20):
        return ""
    return first[:1].upper() + first[1:]


def opening_permission_for(lead_name: str = "", english: bool = False) -> str:
    """Opening greeting, personalised with the lead's first name when available.

    Falls back to the original non-personalised greeting when no usable name is
    present, so behaviour and tests are unchanged for nameless calls.
    """
    name = clean_lead_name(lead_name)
    if not name:
        return ENGLISH_OPENING_PERMISSION if english else OPENING_PERMISSION
    if english:
        return (
            f"Hi {name}, this is RIVA from Next In Wave. "
            "You'd shown interest in our AI sales and marketing automation, "
            "so I thought I'd personally reach out. "
            "I'll keep it quick — is now a good time to chat?"
        )
    return (
        f"Namaste {name} ji. Main RIVA bol rahi hoon Next In Wave se. "
        "Aapne AI sales aur marketing automation me interest dikhaya tha, "
        "toh socha aapse khud baat kar loon. "
        "Kya abhi do minute baat kar sakte hain?"
    )


HOLD_REPLY = "Theek hai, main line par hi hoon."
ENGLISH_HOLD_REPLY = "Sure, I'm on the line."
UNCLEAR_REPLY = "Oh, maaf kijiye — main theek se sun nahi paayi. Ek baar phir bata denge?"
BUSY_CALLBACK_QUESTION = "Bilkul, koi baat nahi. Aapke liye callback ka kaunsa time theek rahega?"
ENGLISH_BUSY_CALLBACK_QUESTION = "No problem at all — what time would be good for a quick callback?"
ENGLISH_UNCLEAR_REPLY = "Sorry, I didn't quite catch that — could you say it once more for me?"
ENGLISH_PARTIAL_CONTINUATION_REPLY = "Please go ahead and finish what you were saying."
ENGLISH_VOLUME_PARTIAL_CONTINUATION_REPLY = "Please go ahead and finish what you were saying."
ENGLISH_VOLUME_RANGE_CONFIRMATION_REPLY = "Did you mean 15-16 leads, or starting in 15-16 days?"
ENGLISH_VOLUME_SIMPLIFIED_QUESTION = "Roughly how many leads come in a month, and when would you like to get started?"
ENGLISH_DECISION_NOT_READY_REPLY = "Understood, no problem at all. Our team will guide you through it."
VOLUME_PARTIAL_CONTINUATION_REPLY = "Aap apni baat poori kar dijiye, main sun rahi hoon."
VOLUME_RANGE_CONFIRMATION_REPLY = "Aap 15-16 leads keh rahe hain, ya 15-16 din me start karne ki baat kar rahe hain?"
VOLUME_SIMPLIFIED_QUESTION = "Mahine mein lagbhag kitni leads aati hain, aur aap kab se shuru karna chahenge?"
PARTIAL_CONTINUATION_REPLY = "Haan haan, aap aaraam se boliye — main sun rahi hoon."
OPENING_PERMISSION_CONFIRMED_REPLY = (
    "Bahut achha. Pehle thoda aapke business ke baare mein bata dijiye — aap karte kya hain, aur aap kis city ko target karte hain?"
)

QUESTIONS = {
    "opening_permission": OPENING_PERMISSION,
    "confirm_enquiry": OPENING_PERMISSION,
    "business_understanding": "Pehle thoda aapke business ke baare mein bata dijiye — aap karte kya hain, aur aap kis city ko target karte hain?",
    "need_discovery": "Aur main aapki kaise madad karoon — zyada leads chahiye, ya follow-up aur booking sambhalni hai, ya poori marketing hum dekh lein?",
    "current_process": "Aur abhi customers kaise aate hain aapke paas — kuch ads-vads chalte hain, ya zyadatar aap khud hi sambhaalte hain?",
    "pain_points": "Aur abhi sabse badi dikkat kahan aati hai — leads hi kam aati hain, ya aa kar bhi baat aage nahi badhti?",
    "volume_urgency": VOLUME_SIMPLIFIED_QUESTION,
    "decision_readiness": "Ye decision aap khud lete hain, ya kisi partner ko bhi saath rakhna chahenge?",
    "scheduling": "Ek chhoti si demo aapke liye set kar deti hoon — aapko kaunsa time theek rahega?",
    "completed": "Bahut bahut shukriya aapke time ke liye — aapse baat karke bahut achha laga. Maine sab note kar liya hai, hamari team bahut jaldi aapse baat karegi. Apna khayal rakhiye!",
}

ENGLISH_QUESTIONS = {
    "opening_permission": ENGLISH_OPENING_PERMISSION,
    "confirm_enquiry": ENGLISH_OPENING_PERMISSION,
    "business_understanding": "I'd love to understand your business a little — what do you do, and which city are you targeting?",
    "need_discovery": "So I can help you the right way — are you mainly looking for more leads, more bookings and follow-up, or would you like us to handle the whole marketing for you?",
    "current_process": "And how are you bringing in customers right now — running any ads, a small team, or mostly doing it yourself?",
    "pain_points": "What's troubling you the most right now — leads going cold, follow-up being slow, or not enough of them turning into customers?",
    "volume_urgency": "Roughly how many leads come in a month — and when are you hoping to get started?",
    "decision_readiness": "Do you usually take these decisions yourself, or would you like to bring a partner along too?",
    "scheduling": "Let's set up a quick demo at a time that suits you — when works best for you?",
    "completed": "Thank you so much — it was really lovely speaking with you. I've noted everything down, and our team will reach out to you very soon. You take care!",
}

REPEAT_QUESTIONS = QUESTIONS
ENGLISH_REPEAT_QUESTIONS = ENGLISH_QUESTIONS

CONTINUATION_QUESTIONS = {
    "business_understanding": "Bas itna bata dijiye, aapka business kya hai aur aap kis city ko target karte hain?",
    "need_discovery": "Aapko zyada leads chahiye, follow-up, ya poori marketing hum sambhaal lein?",
    "current_process": "Abhi leads aur follow-up aap kaise sambhaalte hain?",
    "pain_points": "Abhi sabse badi dikkat kya aa rahi hai, conversion kam hai, follow-up dheema hai, ya leads cold ho rahi hain?",
    "volume_urgency": "Mahine me lagbhag kitni leads aati hain, aur start kab karna chahenge?",
    "decision_readiness": "Ye decision aap khud lete hain, ya kisi partner ko bhi saath rakhna chahenge?",
    "scheduling": "Callback ke liye aapko kaunsa time theek rahega?",
}

ENGLISH_CONTINUATION_QUESTIONS = {
    "business_understanding": "So, what business do you run, and in which city?",
    "need_discovery": "Would you like more leads, help with follow-up, or the whole marketing handled?",
    "current_process": "How are you managing leads and follow-up at the moment?",
    "pain_points": "What's been the biggest headache lately?",
    "volume_urgency": "About how many leads come in monthly, and when would you like to start?",
    "decision_readiness": "Do you take the final call yourself, or is someone else involved too?",
    "scheduling": "No problem — what time would suit you best for the demo?",
}

BOT1_BRAIN_DEFAULT_CONFIG: Dict[str, Any] = {
    "brand_name": "Next In Wave",
    "start_state": "opening_permission",
    "intro_permission_message": OPENING_PERMISSION,
    "company_intro": (
        "We are from {brand_name}. We help businesses with leads, ads, "
        "automation and follow up systems."
    ),
    "call_purpose": (
        "Aapne marketing ke liye madad maangi thi, isi baare mein baat karne ke liye call kiya hai."
    ),
    "location_or_identity_answer": "Main Next In Wave team se bol rahi hoon. Aapko marketing mein madad ke liye call kiya hai.",
    "who_are_you_answer": "Main Next In Wave team se bol rahi hoon. Aapko marketing mein madad ke liye call kiya hai.",
    "services_summary": (
        "Hum ads, lead generation, website, C R M follow-up, WhatsApp aur A I calling sab me aapki madad karte hain."
    ),
    "pricing_policy": "Pricing aapki zaroorat aur kaam ke hisaab se tay hoti hai. Hamari team baat-cheet mein aapko sab bata degi.",
    "guarantee_policy": "Result aapke budget, offer, market aur follow-up ke hisaab se hota hai. Hamari team baat-cheet mein aapko sahi plan samjha degi.",
    "callback_policy": "Hamari team callback par aapko sab achhe se samjha degi.",
    "whatsapp_policy": (
        "Aapki zaroorat samajhne ke baad hamari team zaroori jaankari WhatsApp par bhej degi."
    ),
    "unknown_business_fallback": (
        "Ye aapke business aur abhi ke tareeke ke hisaab se hota hai. Hamari team callback par aapko achhe se samjha degi."
    ),
    "unrelated_redirect": "Main aapki marketing aur usse judi cheezon mein madad kar sakti hoon.",
    "greeting_policy": "Namaste, main Next In Wave team se bol rahi hoon.",
    "lead_source_policy": "Aapka number marketing mein interest ke through aaya tha. Main bas aapki zaroorat samajhna chahti hoon.",
    "competitor_policy": "Hum sahi targeting, automation aur C R M par dhyaan dete hain. Hamari team baat-cheet mein kaam ki poori jaankari de degi.",
    "existing_agency_policy": "Achha. Hum aapka abhi ka setup dekh kar kahan kami hai woh nikalne mein madad kar sakte hain, baaki hamari team callback par samjha degi.",
    "talk_to_manager_policy": "Main team ko bata deti hoon. Aapki khaas zaroorat ke liye senior manager callback par baat kar lenge.",
    "wrong_number_policy": "Oh, sorry! Lagta hai galat number dial ho gaya.",
    "already_using_policy": "Achha, aapke ads pehle se chal rahe hain. Toh hamari team unhe dekh kar aur behtar banane mein madad kar degi.",
    "budget_issue_policy": "Bilkul samajh sakti hoon. Budget ke hisaab se kaam adjust ho jaata hai, hamari team aapko alag-alag tareeke bata degi.",
    "trust_scam_policy": "Hum ek registered marketing team hain aur poori imaandaari se kaam karte hain. Hamare customer reviews aur kaam ki jaankari team aapko de degi.",
    "angry_lead_policy": "Maaf kijiye agar aapko pareshani hui. Main bilkul jaldi karungi, bas do chhoti baatein.",
    "process_question": "Pehle aapki zaroorat samajhte hain, phir hamari team ads, follow-up ya automation ka plan banati hai.",
    "demo_question": "Haan, ek chhota demo ya team se baat-cheet rakhi ja sakti hai. Team call par poori jaankari aapko de degi.",
    "timeline_setup_question": "Time aapki zaroorat aur kaam ke hisaab se lagta hai. Baat-cheet ke baad poora plan banta hai.",
    "human_callback_faq": "Theek hai, main likh rahi hoon. Hamari team aapko callback par samjha degi.",
    "data_privacy": "Aapka number marketing mein interest ke through aaya hai. Hum sirf isi baare mein baat karne ke liye call kar rahe hain.",
    "agency_experience": "Hamari team local businesses ke liye leads, ads, website aur follow-up par kaam karti hai.",
    "local_market": "Haan, aapke sheher aur market ke hisaab se plan ban sakta hai. Hamari team aapke area ke hisaab se aapko samjha degi.",
    "do_not_call_policy": "Understood. Main do not contact note kar rahi hoon.",
    "service_categories": {
        "paid_ads": {
            "answer": (
                "Paid ads sahi logon tak pahunch kar achhi enquiries laane mein madad karte hain."
            ),
            "aliases": ["ads", "paid ads", "advertising"],
        },
        "google_ads": {
            "answer": (
                "Google Ads aapko un logon tak pahunchate hain jo Google par aapke jaisa kaam search kar rahe hote hain."
            ),
            "aliases": ["google ads", "google ad", "google adwords"],
        },
        "meta_ads": {
            "answer": (
                "Meta ads sahi logon tak Facebook aur Instagram par pahunch kar unse enquiries laane mein madad karte hain."
            ),
            "aliases": ["meta ads", "facebook ads", "instagram ads", "fb ads", "insta ads"],
        },
        "lead_generation": {
            "answer": (
                "Lead generation sahi logon ko aapke business ki taraf laakar unhe enquiries mein badalne mein madad karta hai."
            ),
            "aliases": ["lead generation", "generate leads", "more leads", "leads"],
        },
        "crm_followup": {
            "answer": (
                "C R M aapke leads ko ek jagah rakhne, unka status dekhne aur sahi samay par follow-up karne mein madad karta hai."
            ),
            "aliases": ["crm", "follow-up", "follow up", "lead followup"],
        },
        "ai_calling": {
            "answer": (
                "A I calling aapke leads ko call karke unse baat kar sakti hai, follow-up le sakti hai aur team ko update deti rehti hai."
            ),
            "aliases": ["ai calling", "voice bot", "calling bot", "ai call"],
        },
        "whatsapp_automation": {
            "answer": (
                "WhatsApp automation jaankari bhejne, demo confirm karne, reminder dene aur miss call ke baad follow-up karne mein madad karta hai."
            ),
            "aliases": ["whatsapp automation", "whatsapp", "whatsapp follow-up"],
        },
        "website_landing_page": {
            "answer": (
                "Website ya landing page aapke business ko customer ko saaf samjhata hai aur unki enquiry lene mein madad karta hai."
            ),
            "aliases": ["website", "landing page", "web page"],
        },
        "website_chatbot": {
            "answer": (
                "Website chatbot logon ke aam sawaalon ka jawaab de kar unki details lene mein madad karta hai."
            ),
            "aliases": ["website chatbot", "chatbot", "site chatbot"],
        },
        "social_media_content": {
            "answer": (
                "Social media, branding aur content aapke business ki online pehchaan, logon ka jurav aur unka bharosa badhane mein madad karte hain."
            ),
            "aliases": ["social media", "branding", "content", "instagram"],
        },
        "online_reputation": {
            "answer": (
                "Reviews aur online image customer ka bharosa badhane aur aapke business ki online pehchaan behtar karne mein madad karte hain."
            ),
            "aliases": ["reviews", "google reviews", "online reputation", "reputation"],
        },
        "seo": {
            "answer": (
                "S E O aapki website ko Google par upar laata hai jisse aapke paas khud achhi enquiries aati hain."
            ),
            "aliases": ["seo", "search engine optimization", "seo strategy"],
        },
        "local_seo_gbp": {
            "answer": (
                "Local S E O aur Google Business Profile aaspaas ke customers ko aapka business dhoondhne mein madad karte hain."
            ),
            "aliases": ["local seo", "google business profile", "gbp", "google listing"],
        },
        "performance_marketing": {
            "answer": (
                "Performance marketing mein har campaign ko leads, kharch aur result ke aankdon ke hisaab se behtar banaya jaata hai."
            ),
            "aliases": ["performance marketing", "performance campaign"],
        },
        "retargeting": {
            "answer": (
                "Retargeting un logon tak dobara pahunchta hai jo pehle interested the, jisse woh customer ban-ne ke chance badh jaate hain."
            ),
            "aliases": ["retargeting", "remarketing"],
        },
        "ad_creatives": {
            "answer": (
                "Ad creatives aapke offer ko achhe se dikha kar logon ka dhyaan kheenchte hain aur behtar enquiries laate hain."
            ),
            "aliases": ["ad creatives", "creative", "creatives", "ad design"],
        },
        "landing_page_optimization": {
            "answer": (
                "Landing page ko behtar banane se form, likhaai aur design sudhar jaate hain, jisse zyada enquiries milti hain."
            ),
            "aliases": ["landing page optimization", "page optimization", "conversion page"],
        },
        "analytics_tracking": {
            "answer": (
                "Analytics aur tracking se pata chalta hai ki aapke leads kahan se aa rahe hain aur har campaign kaisa chal raha hai."
            ),
            "aliases": ["analytics", "tracking", "pixel", "conversion tracking"],
        },
        "marketing_funnel": {
            "answer": (
                "Marketing funnel shuruaat se le kar enquiry aur follow-up tak ka poora kaam tarteeb se chalata hai."
            ),
            "aliases": ["marketing funnel", "funnel", "sales funnel"],
        },
        "lead_quality": {
            "answer": (
                "Sahi targeting, offer, form aur follow-up ko behtar karke serious enquiries badhane mein madad milti hai."
            ),
            "aliases": ["lead quality", "quality leads", "better leads"],
        },
        "conversion_improvement": {
            "answer": (
                "Conversion behtar karne mein page, message aur follow-up ko sudhaar kar enquiries ko customers banane par dhyaan diya jaata hai."
            ),
            "aliases": ["conversion improvement", "conversion", "convert leads"],
        },
        "branding": {
            "answer": (
                "Branding aapke business ko professional, yaad rehne wala aur bharosemand dikhane mein madad karti hai."
            ),
            "aliases": ["branding", "brand", "brand awareness"],
        },
        "email_sms_automation": {
            "answer": (
                "Email aur S M S automation sahi samay par reminder, updates aur follow-up bhejne mein madad karti hai."
            ),
            "aliases": ["email automation", "sms automation", "email sms", "sms"],
        },
    },
}

BOT1_BRAIN_INTENT_SERVICE_MAP = {
    "lead_generation_explanation": "lead_generation",
    "ads_explanation": "paid_ads",
    "google_ads_explanation": "google_ads",
    "meta_ads_explanation": "meta_ads",
    "seo_explanation": "seo",
    "website_explanation": "website_landing_page",
    "website_chatbot_explanation": "website_chatbot",
    "whatsapp_automation_explanation": "whatsapp_automation",
    "crm_followup_explanation": "crm_followup",
    "automation_explanation": "whatsapp_automation",
    "ai_calling_explanation": "ai_calling",
    "social_media_explanation": "social_media_content",
    "reputation_explanation": "online_reputation",
    "analytics_explanation": "analytics_tracking",
    "retargeting_explanation": "retargeting",
    "conversion_explanation": "conversion_improvement",
    "service_process": "marketing_funnel",
}

_BOT1_BRAIN_CACHE: Dict[str, Dict[str, Any]] = {}

STRICT_BOT1_BRAIN_KEYS = [
    "brand_name",
    "start_state",
    "intro_permission_message",
    "call_purpose",
    "location_or_identity_answer",
    "who_are_you_answer",
    "services_summary",
    "pricing_policy",
    "lead_source_policy",
]


def enforce_strict_bot1_brain_config(brain: Dict[str, Any]) -> Dict[str, Any]:
    strict = deepcopy(brain)
    for key in STRICT_BOT1_BRAIN_KEYS:
        strict[key] = deepcopy(BOT1_BRAIN_DEFAULT_CONFIG[key])
    return strict

ACKNOWLEDGEMENTS = [
    "Achha.",
    "Samajh gayi.",
    "Bilkul.",
    "Okay.",
    "Got it.",
    "Makes sense.",
    "Accha accha.",
]

UNCLEAR_ACKS = {
    "haan",
    "ha",
    "han",
    "ji",
    "yes",
    "ok",
    "okay",
    "theek hai",
    "thik hai",
    "hmm",
    "ji haan",
    "ji han",
    "haan ji",
    "han ji",
    "yes please",
    "ok please",
    "okay please",
    "sure",
    "right",
    "ji haan bolo",
    "haan bolo",
    "haan ji bolo",
    "ji haan boliye",
    "haan boliye",
    "haan ji boliye",
    "yes please go ahead",
    "yes, please go ahead",
    "please go ahead",
    "go ahead",
}

CONFUSION_UTTERANCES = {
    "hello",
    "hello?",
    "hello hello",
    "hello hello?",
    "kya",
    "kya?",
    "what",
    "what?",
    "hello kya bol rahe ho",
    "haan?",
    "haan bolo",
    "haan boliye",
    "ji boliye",
    "bolo",
    "boliye",
    "yeah hello",
    "ji?",
    "sorry",
    "repeat",
    "dobara",
    "ek baar fir",
    "ek baar phir",
    "clear nahi",
    "samjha nahi",
    "samajh nahi",
    "kya bol rahe ho",
    "kya bol rahe ho aap",
    "not sure",
    "don't know",
    "do not know",
    "pata nahi",
    "malum nahi",
    "kya bol raha hai",
    "kya bol rahe hai",
}


def empty_fields() -> Dict[str, Any]:
    return {
        "enquiry_confirmed": False,
        "business_category": "",
        "city_or_area": "",
        "current_lead_process": "",
        "pain_points": [],
        "pain_point_status": "",
        "service_interest": [],
        "urgency_timeline": "",
        "decision_maker_status": "",
        "callback_time": "",
        "early_callback_time": "",
        "busy_callback_requested": False,
        "do_not_contact": False,
        "disposition": "",
        "conversation_completed": False,
        "lead_language": "english",
        "language_locked": False,
        "awaiting_resume_after_brain": False,
        "pending_state_before_brain": "",
        "last_brain_intent": "",
        "awaiting_continue_after_interruption": False,
        "soft_save_attempted": False,
        "already_running_ads": "",
        "salesperson_present": "",
        "monthly_lead_volume": "",
        "include_other_person": "",
        "demo_consultation_interest": "",
        "pending_volume_urgency_partial": "",
        "pending_volume_urgency_prompted": False,
        "pending_partial_prompted": False,
        "clarification_attempts": {},
    }


def sanitize_user_text(text: str) -> str:
    cleaned = str(text or "").strip()
    cleaned = cleaned.replace("\\\"", "\"").replace("\\'", "'")
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {'"', "'"}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def repair_devanagari_mojibake(text: str) -> str:
    value = sanitize_user_text(text)
    mojibake_markers = (
        "\u00e0\u00a4",
        "\u00e0\u00a5",
        "\u00e0\u00ac",
        "\u00e0\u00ad",
        "\u00c3\u00a0\u00c2\u00a4",
        "\u00c3\u00a0\u00c2\u00a5",
    )
    if not any(marker in value for marker in mojibake_markers):
        return value
    for _ in range(3):
        if not any(marker in value for marker in mojibake_markers):
            break
        repaired = ""
        try:
            raw_bytes = bytearray()
            for char in value:
                codepoint = ord(char)
                if codepoint <= 255:
                    raw_bytes.append(codepoint)
                else:
                    raw_bytes.extend(char.encode("cp1252"))
            repaired = bytes(raw_bytes).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError, ValueError):
            repaired = ""
        for encoding in ("cp1252", "latin1"):
            if repaired:
                break
            try:
                repaired = value.encode(encoding).decode("utf-8")
                break
            except (UnicodeEncodeError, UnicodeDecodeError):
                repaired = ""
        if not repaired:
            break
        if repaired == value:
            break
        value = repaired
    return value


def normalize(text: str) -> str:
    value = repair_devanagari_mojibake(text).lower()
    substitutions = [
        (r"\u0915\u0939\u093e\u0901", "kaha"),
        (r"\u0915\u0939\u093e\u0902", "kaha"),
        (r"\u0915\u0939\u093e", "kaha"),
        (r"\u0915\u093f\u0927\u0930", "kaha"),
        (r"\u0915\u094c\u0928", "kaun"),
        (r"\u0915\u094b\u0928", "kaun"),
        (r"\u0915\u094d\u092f\u093e", "kya"),
        (r"\u0915\u094d\u092f\u094b\u0902", "kyu"),
        (r"\u0915\u094d\u092f\u0942\u0901", "kyu"),
        (r"\u0915\u094d\u092f\u0942", "kyu"),
        (r"\u0915\u094d\u092f\u0941", "kyu"),
        (r"\u092c\u094b\u0932\s+\u0930\u0939[\u0947\u093e]?", "bol"),
        (r"\u092c\u094b\u0932", "bol"),
        (r"\u092c\u093e\u0924\s+\u0915\u0930", "baat"),
        (r"\u092c\u093e\u0924", "baat"),
        (r"\u0928\u0902\u092c\u0930", "number"),
        (r"\u092e\u094b\u092c\u093e\u0907\u0932", "number"),
        (r"\u092e\u093f\u0932\u093e", "mila"),
        (r"\u0932\u093f\u092f\u093e", "liya"),
        (r"\u0930\u092b\u0932\u0940", "roughly"),
        (r"\u0932\u0940\u091f\u0930", "leads"),
        (r"\u0932\u0940\u0921\u094d\u0938", "leads"),
        (r"\u0932\u0940\u0921", "lead"),
        (r"\u092c\u0924\u093e\u0907\u090f", "batao"),
        (r"\u092c\u0924\u093e\u0913", "batao"),
        (r"\u0915\u093f\u0938\u0932\u093f\u090f", "kisliye"),
        (r"\u0915\u093f\u0938\s+\u0932\u093f\u092f[\u0947\u0947]", "kisliye"),
        (r"\u0915\u0949\u0932", "call"),
        (r"\u0905\u092d\u0940", "abhi"),
        (r"\u092e\u0941\u091d\u0947", "mujhe"),
        (r"\u0906\u092a", "aap"),
        (r"\u0938\u0947", "se"),
        (r"\u0928\u0939\u0940\u0902", "nahi"),
        (r"\u0928\u0939\u0940", "nahi"),
        (r"\u0928\u093e", "nahi"),
        (r"\u0915\u0930\u0928\u093e", "karna"),
        (r"\u0915\u0930\u094b", "karna"),
        (r"\u092a\u0941\u0923\u0947", "pune"),
        (r"\bpoona\b", "pune"),
        (r"\u0930\u093e\u0902\u091a\u0940", "ranchi"),
        (r"\u092e\u0941\u0902\u092c\u0908", "mumbai"),
        (r"\u0926\u093f\u0932\u094d\u0932\u0940", "delhi"),
        (r"\u092c\u0948\u0902\u0917\u0932\u094b\u093er", "bangalore"),
        (r"\u092a\u091f\u0928\u093e", "patna"),
        (r"\u0915\u094b\u0932\u0915\u093e\u0924\u093e", "kolkata"),
        (r"\u091c\u092f\u092a\u0941\u093e", "jaipur"),
        (r"\u0932\u0916\u0928\u090a", "lucknow"),
        (r"\u0928\u093e\u0917\u092a\u0941\u093e", "nagpur"),
        (r"\u0926\u094b\u0928\u094b\u0902", "dono"),
        (r"\u0926\u094b\u0928\u094b", "dono"),
        (r"\bdino\b", "din"),
        (r"\bdinon\b", "din"),
        (r"\u092a\u0902\u0926\u094d?\u0930\u0939", "15"),
        (r"\u092a\u0928\u094d\u0926\u094d?\u0930\u0939", "15"),
        (r"\bpandrah\b", "15"),
        (r"\bpandra\b", "15"),
        (r"\bfifteen\b", "15"),
        (r"\u0926\u094b\s+\u0939\u092b\u094d\u0924[\u0947\u093e]", "2 week"),
        (r"\bdo\s+hafte?\b", "2 week"),
        # Devanagari digits -> ASCII digits (STT with language_code=hi emits these)
        (r"\u0966", "0"), (r"\u0967", "1"), (r"\u0968", "2"), (r"\u0969", "3"), (r"\u096a", "4"),
        (r"\u096b", "5"), (r"\u096c", "6"), (r"\u096d", "7"), (r"\u096e", "8"), (r"\u096f", "9"),
        # Hindi number words (Devanagari + roman) -> digits, so lead-volume and
        # time answers like "\u091a\u093e\u0932\u0940\u0938 \u092a\u091a\u093e\u0938 \u0932\u0940\u0921\u094d\u0938" / "chalis pachas leads" capture.
        (r"\u092a\u093e\u0901\u091a|\u092a\u093e\u0902\u091a|\bpaanch\b|\bpanch\b", "5"),
        (r"\u0926\u0938\b|\bdas\b", "10"),
        (r"\u092a\u0902\u0926\u094d\u0930\u0939", "15"),
        (r"\u092c\u0940\u0938|\bbees\b", "20"),
        (r"\u0924\u0940\u0938|\btees\b|\bteess\b", "30"),
        (r"\u091a\u093e\u0932\u0940\u0938|\bchalis\b|\bchaalis\b|\bchaalees\b", "40"),
        (r"\u092a\u091a\u093e\u0938|\bpachas\b|\bpachaas\b", "50"),
        (r"\u0938\u093e\u0920|\bsaath\s+leads\b", "60"),
        (r"\u0938\u0924\u094d\u0924\u0930|\bsattar\b", "70"),
        (r"\u0905\u0938\u094d\u0938\u0940|\bassi\b", "80"),
        (r"\u0928\u092c\u094d\u092c\u0947|\bnabbe\b", "90"),
        (r"\u0938\u094c\b|\bsau\b", "100"),
        # Decision-maker phrasing in Devanagari -> the roman forms the
        # decision detector already understands.
        (r"\u092b\u093c?\u0948\u0938\u0932\u093e|\u092b\u0948\u0938\u0932\u093e|\u0928\u093f\u0930\u094d\u0923\u092f", "decision"),
        (r"\u092e\u0948\u0902\s*\u0939\u0940", "main hi"),
        (r"\u092e\u0948\u0902", "main"),
        (r"\u0932\u0947\u0924\u093e", "leta"), (r"\u0932\u0947\u0924\u0940", "leti"),
        (r"\u0939\u0942\u0901|\u0939\u0942\u0902", "hoon"),
        # Scheduling words so "\u0915\u0932 \u0936\u093e\u092e \u092a\u093e\u0901\u091a \u092c\u091c\u0947" captures a callback time.
        (r"\u0936\u093e\u092e", "shaam"), (r"\u0938\u0941\u092c\u0939", "subah"), (r"\u0926\u094b\u092a\u0939\u0930", "dopahar"),
        (r"\u092c\u091c\u0947", "baje"),
        # Pain phrasing "\u092c\u093e\u0924 \u0906\u0917\u0947 \u0928\u0939\u0940\u0902 \u092c\u0922\u093c\u0924\u0940" must romanize so the conversion
        # marker "aage nahi badh" can match the lead's echoed answer.
        (r"\u0906\u0917\u0947", "aage"), (r"\u092c\u0922\u093c\u0924\u0940|\u092c\u0922\u0924\u0940", "badhti"), (r"\u092c\u0922\u093c\u0924\u093e|\u092c\u0922\u0924\u093e", "badhta"),
        (r"\u092c\u0922\u093c|\u092c\u0922", "badh"),
        # Repetition complaints ("\u0906\u092a \u092c\u093e\u0930 \u092c\u093e\u0930 \u0935\u0939\u0940 \u0938\u0935\u093e\u0932...") must romanize so the
        # already-asked apology fires instead of an FAQ answer.
        (r"\u092c\u093e\u0930", "baar"), (r"\u0938\u0935\u093e\u0932", "sawal"), (r"\u0935\u0939\u0940", "wahi"),
        # Anaphoric service questions ("\u0909\u0938\u092e\u0947\u0902 \u0906\u092a \u0915\u094d\u092f\u093e \u0915\u0930\u0924\u0947 \u0939\u094b?") need isme/usme.
        (r"\u0907\u0938\u092e\u0947\u0902|\u0907\u0938\u092e\u0947", "isme"), (r"\u0909\u0938\u092e\u0947\u0902|\u0909\u0938\u092e\u0947", "usme"),
        (r"\u091c\u0940\s+\u0939\u093e\u0901", "ji haan"),
        (r"\u0905\u091a\u094d?\u091b\u093e", "accha"),
        (r"\u0920\u0940\u0915", "thik"),
        (r"\u0939\u093e\u0901", "haan"),
        (r"\u0939\u093e\u0902", "haan"),
        (r"\u0928\u093e\u0939\u0940\u0902", "nahi"),
        (r"\u0928\u093e\u0939\u0940", "nahi"),
        (r"\u0916\u0941\u0926", "khud"),
        (r"\u0906\u091c", "today"),
        (r"\u0915\u0932", "kal"),
        (r"\u092a\u0930\u0938\u094b\u0902?", "parso"),
        (r"\u0926\u093f\u0928\u094b\u0902?", "din"),
        (r"\u0926\u093f\u0928", "din"),
        (r"\u092e\u0939\u0940\u0928\u0947", "mahine"),
        (r"\u092e\u0939\u0940\u0928\u093e", "mahine"),
        (r"\u0939\u092b\u094d\u0924\u0947", "week"),
        (r"\u0939\u092b\u094d\u0924\u093e", "week"),
        (r"\u0936\u0941\u0930\u0942", "shuru"),
        (r"\u0938\u094d\u091f\u093e\u0930\u094d\u091f", "start"),
        (r"\u0905\u092d\u0940", "abhi"),
        (r"\u0924\u0941\u0930\u0902\u0924", "turant"),
        (r"\u0905\u0917\u0932[\u0947\u094e]", "agle"),
        (r"\bagale\b", "agle"),
        (r"\bagley\b", "agle"),
        (r"\u0907\u0902\u091f\u0940?\u0930\u093f\u092f\u0930", "interior"),
        (r"\u0907\u0928\u094d\u091f\u0940?\u0930\u093f\u092f\u0930", "interior"),
        (r"\u0921\u093f\u091c\u093c?\u093e\u0907\u0928\u093f\u0902\u0917", "designing"),
        (r"\binterier\b", "interior"),
        (r"\bindia designing\b", "interior designing"),
        (r"\bindian designing\b", "interior designing"),
        (r"\bindia designer\b", "interior designer"),
        (r"\bintirior\b", "interior"),
        (r"\binteror\b", "interior"),
        (r"\bin\s+terior\b", "interior"),
        (r"\binter\s*design\b", "interior"),
        (r"\binterior designing\b", "interior"),
        (r"\binterior design\b", "interior"),
        (r"\bfollowup\b", "follow-up"),
        (r"\bfollow up\b", "follow-up"),
        (r"\badvertisement\b", "ads"),
        (r"\badvertising\b", "ads"),
        (r"\bmeta ads\b", "ads"),
    ]
    for pattern, replacement in substitutions:
        value = re.sub(pattern, replacement, value)
    return value.strip()


def includes_any(text: str, terms: List[str]) -> bool:
    return any(term in text for term in terms)


def includes_any_word(text: str, terms: List[str]) -> bool:
    """Like includes_any but single-token terms must match a whole word.

    Plain substring matching makes short Hindi markers fire inside English
    words (e.g. "han" inside "than", "ho" inside "host"), which wrongly flips
    an English call to Hindi. Multi-word terms keep substring behaviour.
    """
    for term in terms:
        if " " in term:
            if term in text:
                return True
        elif re.search(r"\b" + re.escape(term) + r"\b", text):
            return True
    return False


def includes_token_or_phrase(text: str, terms: List[str]) -> bool:
    return any(
        term in text if " " in term else bool(re.search(r"\b" + re.escape(term) + r"\b", text))
        for term in terms
    )


def is_ack_only(text: str) -> bool:
    value = re.sub(r"[.,!?]", "", normalize(text)).strip()
    return value in UNCLEAR_ACKS


def compact_text(text: str) -> str:
    value = normalize(text)
    value = re.sub(r"[.,!?;:\-â€“â€”]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


ALLOWED_NLU_INTENTS = {
    "continue",
    "who_are_you",
    "where_from",
    "why_call",
    "lead_source",
    "services",
    "pricing",
    "process_question",
    "content_support",
    "full_marketing_management",
    "ads_management",
    "lead_generation_explanation",
    "crm_followup_explanation",
    "ai_calling_explanation",
    "whatsapp_automation_explanation",
    "website_chatbot_explanation",
    "seo_explanation",
    "reporting_explanation",
    "creative_content_explanation",
    "marketing_strategy_explanation",
    "results_tracking_explanation",
    "demo_question",
    "timeline_question",
    "human_callback",
    "privacy",
    "local_market",
    "existing_agency",
    "budget_issue",
    "trust_scam",
    "busy",
    "hold",
    "wrong_number",
    "do_not_call",
    "not_interested",
    "unclear",
    "answer_business_city",
    "answer_need_discovery",
    "answer_current_process",
    "answer_pain_points",
    "answer_volume_urgency",
    "answer_decision_readiness",
    "answer_scheduling",
    "decision_not_ready",
}

NLU_FIELD_KEYS = [
    "business",
    "business_category",
    "city_or_area",
    "current_lead_process",
    "service_interest",
    "already_running_ads",
    "salesperson_present",
    "pain_points",
    "monthly_lead_volume",
    "urgency_timeline",
    "decision_maker_status",
    "include_other_person",
    "demo_consultation_interest",
    "callback_time",
    "early_callback_time",
]

QUESTION_ONLY_INTENTS = {
    "who_are_you",
    "where_from",
    "why_call",
    "lead_source",
    "services",
    "pricing",
    "process_question",
    "content_support",
    "full_marketing_management",
    "ads_management",
    "lead_generation_explanation",
    "crm_followup_explanation",
    "ai_calling_explanation",
    "whatsapp_automation_explanation",
    "website_chatbot_explanation",
    "seo_explanation",
    "reporting_explanation",
    "creative_content_explanation",
    "marketing_strategy_explanation",
    "results_tracking_explanation",
    "demo_question",
    "timeline_question",
    "human_callback",
    "privacy",
    "local_market",
    "existing_agency",
    "budget_issue",
    "trust_scam",
}

# These caller-origin questions are global controller interrupts. They are
# deliberately narrower than the business FAQ set: the answer is always local,
# and the deterministic flow resumes in the same spoken turn.
BASIC_CALLER_INTENTS = {
    "who_are_you",
    "where_from",
    "why_call",
    "lead_source",
}

# The external route is intentionally narrower than the controller's complete
# intent vocabulary. It may identify a business FAQ, never a state-changing
# answer, terminal disposition, or capture intent.
EXTERNAL_NLU_ALLOWED_INTENTS = QUESTION_ONLY_INTENTS | {
    "unclear", "correction", "contextual_question", "ambiguous",
}

BUSINESS_FAQ_INTENTS = {
    "full_marketing_management",
    "content_support",
    "ads_management",
    "lead_generation_explanation",
    "crm_followup_explanation",
    "ai_calling_explanation",
    "whatsapp_automation_explanation",
    "website_chatbot_explanation",
    "seo_explanation",
    "reporting_explanation",
    "creative_content_explanation",
    "marketing_strategy_explanation",
    "results_tracking_explanation",
}

# Off-flow intents that are the lead asking us to EXPLAIN a service/approach
# ("how do you do it / solve this / provide marketing"). When one of these rides
# along with a qualification answer in the same turn, we answer it AND continue.
SERVICE_EXPLANATION_INTENTS = BUSINESS_FAQ_INTENTS | {
    "service_process", "ads_explanation", "google_ads_explanation",
    "meta_ads_explanation", "website_explanation", "automation_explanation",
    "social_media_explanation", "reputation_explanation", "analytics_explanation",
    "retargeting_explanation", "conversion_explanation", "delivery_timeline",
}

FIXED_ANSWER_BANK = {
    "hinglish": {
        "who_are_you": "Hello, main RIVA bol rahi hoon, Next In Wave ki A I voice assistant. Hum ek A I sales aur marketing agency hain jo business ko zyada leads dilane, turant follow-up karne aur zyada sales close karne mein madad karte hain. Main bas yeh dekhne ke liye call kar rahi hoon ki aapke business ko aage badhane mein kaise madad kar sakte hain.",
        "where_from": "Main Next In Wave se call kar rahi hoon.",
        "why_call": "Main bas aapne jo marketing enquiry ki thi, uska follow-up kar rahi hoon. Bilkul short rakhungi, sirf yeh samajhna tha ki aapko kya chahiye taaki meri team aapki madad kar sake.",
        "lead_source": "Aapka number aapki hi marketing services wali enquiry se aaya hai. Aapne interest dikhaya tha, toh main bas uska follow-up kar rahi hoon.",
        "services": "Hum A I se aapko zyada leads dilate hain aur unhe sales mein badalte hain. Matlab ads se lead generation, har nayi lead ko turant A I call, automatic follow-up aur closing, aur saath mein WhatsApp automation, website aur online reviews. Aasaan shabdon mein, customer laane ka pura kaam, aur koi bhi lead cold nahi padne dete.",
        "pricing": "Kitne kaam ki zaroorat hai, ads, website aur kitne leads chahiye, usi ke hisaab se rate tay hota hai. Aapki zaroorat samajhne ke baad team aapko sahi package bata degi.",
        "process_question": "Yeh kaafi simple hai. Pehle hum samajhte hain ki aapko theek-theek kya chahiye, phir meri team ek plan suggest karti hai, woh ads ho sakta hai, follow-up ya automation, jo bhi aapke business ke liye best ho.",
        "content_support": "Content ke liye hum posts, reels aur ads ke creatives bana dete hain.",
        "full_marketing_management": "Poore marketing me strategy, ads, content, leads par nazar aur reporting sab shaamil hota hai. Sahi plan aapke business aur city ke hisaab se banta hai.",
        "ads_management": "Ads se nayi enquiries aa sakti hain, par result sahi audience, achhe creative, offer aur jaldi follow-up par tikta hai.",
        "lead_generation_explanation": "Lead generation me ads, page aur follow-up milkar kaam karte hain. Maksad yahi hota hai ki achhi quality ki enquiries aayein.",
        "crm_followup_explanation": "Follow-up ke liye har lead ka status aur agla kaam yaad rakha jaata hai, taaki koi bhi lead chhoot na jaaye.",
        "ai_calling_explanation": "A I calling lead ko turant call karke uski basic jaankari le leti hai, aur serious leads ko team tak pahuncha deti hai.",
        "whatsapp_automation_explanation": "WhatsApp par lead ko follow-up, reminder aur update apne aap chale jaate hain.",
        "website_chatbot_explanation": "Website ya page lead lene ke liye zaroori hota hai. Agar page saaf-saaf samajh aaye, to enquiry bhi badhti hai aur kaam bhi banta hai.",
        "seo_explanation": "S E O me hum aapki website ko Google par upar laane ke liye behtar karte hain. Isse aage chalke aapko muft me leads milti rehti hain.",
        "reporting_explanation": "Reporting me aapko saaf-saaf dikhta hai ki kitne leads aaye, kitna kharch hua aur kya result mila. Isse pata chalta hai ki kya kaam aa raha hai.",
        "creative_content_explanation": "Creatives me hum ads ki images, captions aur reels bana dete hain. Maksad yahi hota hai ki log aapko notice karein aur aap par bharosa karein.",
        "marketing_strategy_explanation": "Strategy me hum aapka business, city, customer, offer aur budget samajhte hain, phir tay karte hain ki kaunsa tareeka sabse achha rahega.",
        "results_tracking_explanation": "Hum leads, calls aur follow-up sab par nazar rakhte hain. Sirf ads chala kar nahi chhodte, result bhi dekhte rehte hain.",
        "demo_question": "Haan, ek chhota demo ya team se baat-cheet rakhi ja sakti hai. Team call par poori jaankari aapko de degi.",
        "timeline_question": "Yeh aapki zaroorat aur setup kitna bada hai, us par depend karta hai, toh thoda alag hota hai. Ek chhoti baat-cheet ke baad, meri team ek clear timeline bata degi taaki aapko sab pata ho.",
        "human_callback": "Bilkul, main aapke liye yeh arrange kar deti hoon. Main abhi note kar rahi hoon, aur meri team aapko callback karke aaraam se sab kuch sahi guide kar degi. Aapko kis time call karna theek rahega?",
        "privacy": "Aapka number marketing mein interest ke through aaya hai. Hum sirf isi baare mein baat karne ke liye call kar rahe hain.",
        "local_market": "Haan, aapke sheher aur market ke hisaab se plan ban sakta hai. Hamari team aapke area ke hisaab se aapko samjha degi.",
        "related_unknown": "Iska sahi jawaab hamari team aapko achhe se samjha degi.",
        "unrelated_redirect": "Is baat ke liye hamari team aapko achhe se bata degi. Pehle aapki basic zaroorat samajh lete hain.",
    },
    "english": {
        "who_are_you": "Hi, I'm RIVA, the A I voice assistant from Next In Wave. We're an A I sales and marketing agency, so we help businesses get more leads, follow up instantly, and close more sales. I'm just reaching out to see how we can help your business grow.",
        "where_from": "I'm calling from Next In Wave.",
        "why_call": "I'm just following up on the marketing enquiry you made with us. I'll keep it really short, I just wanted to understand what you're looking for so my team can help.",
        "lead_source": "Your number came through from your own enquiry about our marketing services. You'd shown interest, so I'm just following up on that.",
        "services": "We use A I to get you more leads and turn them into sales. So that's lead generation with ads, instant A I calling for every new lead, automatic follow-up and closing, plus WhatsApp automation, websites, and online reviews. Basically everything to bring in customers and never let a lead go cold.",
        "pricing": "It really depends on what you need, so I won't throw a random number at you. After a short talk, my team will share the right package for your business. Would that work for you?",
        "process_question": "It's pretty simple. First we understand exactly what you need, then my team suggests a plan, that could be ads, follow-up, or automation, whatever fits your business best.",
        "content_support": "For content, we plan posts, reel ideas, and ad creatives.",
        "full_marketing_management": "We manage ads, leads, follow up, content, and reporting in one flow.",
        "ads_management": "We target the right audience and generate relevant leads through ads.",
        "lead_generation_explanation": "We bring the right audience to your enquiry flow and support follow up.",
        "crm_followup_explanation": "CRM follow up keeps each lead status and next action clear.",
        "ai_calling_explanation": "AI calling quickly qualifies basic lead details for your team.",
        "whatsapp_automation_explanation": "WhatsApp automation sends lead follow up, reminders, and updates automatically.",
        "website_chatbot_explanation": "A website chatbot can collect basic visitor details. It captures enquiries and makes team follow up easier.",
        "seo_explanation": "For SEO, we improve the website for Google search. It helps long term visibility and organic leads.",
        "reporting_explanation": "Reporting gives a clear view of leads, spend, response, and conversion. It shows what is working.",
        "creative_content_explanation": "For creatives, we plan ad images, captions, reel ideas, and content angles. The goal is attention and trust.",
        "marketing_strategy_explanation": "For strategy, we understand the business, city, audience, offer, and budget. Then we decide the best channel.",
        "results_tracking_explanation": "For results tracking, we measure leads, calls, follow up, and conversion. We do not just run ads, we watch performance.",
        "demo_question": "Absolutely, we can set up a quick demo for you. My team will walk you through how everything works and how we'd set it up for your business.",
        "timeline_question": "It depends on what you need and how big the setup is, so it varies a little. After a short talk, my team will share a clear timeline so you know exactly what to expect.",
        "human_callback": "Absolutely, I'll arrange that for you. I'm noting it down now, and my team will call you back and guide you properly at a time that suits you. When would be a good time to reach you?",
        "privacy": "Great that you asked. Your contact came to us only through your own marketing enquiry, and I'm simply calling to follow up on that. Your data is never misused or shared, that's a promise.",
        "local_market": "Yes, absolutely. We tailor the plan to your city and your market, because every area works a little differently. My team will guide you based on exactly where you are.",
        "related_unknown": "Our team can clarify the exact answer in a short consultation.",
        "unrelated_redirect": "I can help with your marketing and bringing in more customers.",
    },
}


CALM_TTS_ACKNOWLEDGEMENTS = (
    "Thik hai, samajh gayi.",
    "Got it.",
    "Accha, samajh gayi.",
    "Samajh gayi.",
)

SPEECH_ACKNOWLEDGEMENT_PATTERN = re.compile(
    r"^\s*(?:Thik hai, samajh gayi\.|Accha, samajh gayi\.|Samajh gayi\.|Got it\.|Thik hai\.|Accha\.)\s*",
    re.IGNORECASE,
)


SPEECH_PRONUNCIATION_DICTIONARY = {
    "NIW": "N I W",
    "CRM": "C R M",
    "GHL": "G H L",
    "SEO": "S E O",
    "ROI": "R O I",
    "API": "A P I",
    "GBP": "G B P",
    "RIVA": "Riva",
}


def render_bot1_speech_text(text: str, speech_intent: str = "", max_words: int = 32) -> str:
    """Render a controller reply as calm, pronunciation-friendly plain text.

    This is deliberately a text-only SSML-like layer. The ElevenLabs request
    path receives no XML tags, while punctuation and short sentences provide
    predictable phone-call pacing.
    """
    value = str(text or "").strip()
    if value in CALM_TTS_ACKNOWLEDGEMENTS:
        return value

    protected: Dict[str, str] = {}
    for index, phrase in enumerate(CALM_TTS_ACKNOWLEDGEMENTS):
        token = f"__BOT1_ACK_{index}__"
        if phrase in value:
            value = value.replace(phrase, token)
            protected[token] = phrase

    # API-suggested text is untrusted presentation data too: never pass markup
    # through to a TTS provider, even though state and fields were already kept
    # outside the API's control.
    value = re.sub(r"<[^>]*>", " ", value)
    # Strip only exclamatory fake-enthusiasm ("Great!", "Perfect!"), never a word
    # that simply begins a real sentence ("Great that you asked", "...that's great,").
    value = re.sub(
        r"\b(?:Great|Awesome|Perfect(?:\s+sir)?|Excellent|Amazing|Bahut\s+badhiya)\s*!+\s*",
        "",
        value,
        flags=re.IGNORECASE,
    )
    for source, replacement in SPEECH_PRONUNCIATION_DICTIONARY.items():
        value = re.sub(rf"\b{source}\b", replacement, value, flags=re.IGNORECASE)
    value = re.sub(r"\bY\s*L\s*O\s*team\b", "Next In Wave team", value, flags=re.IGNORECASE)
    value = re.sub(r"\bY\s*L\s*Oteam\b", "Next In Wave team", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:inquiry|enquiry)\b", "request", value, flags=re.IGNORECASE)
    value = re.sub(r"\b(?:inquiries|enquiries)\b", "requests", value, flags=re.IGNORECASE)
    value = re.sub(r"\benquired\b", "requested", value, flags=re.IGNORECASE)
    value = re.sub(r"\bfollow\s*up\b", "follow-up", value, flags=re.IGNORECASE)
    value = re.sub(r"\bdemo\s+consultation\b", "demo", value, flags=re.IGNORECASE)
    value = re.sub(r"\btarget\s+city\b", "city or area", value, flags=re.IGNORECASE)
    value = re.sub(r"\bwhatsapp\b", "WhatsApp", value, flags=re.IGNORECASE)
    for joined, spaced in {
        "leadschahiye": "leads chahiye",
        "kisiaur": "kisi aur",
        "sebol": "se bol",
        "Onlineteam": "Online team",
    }.items():
        value = re.sub(rf"\b{joined}\b", spaced, value, flags=re.IGNORECASE)
    value = re.sub(r"\bJi,\s*", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\bAcha\b", "Accha", value)
    value = re.sub(r"\s+([,.!?])", r"\1", value)
    value = re.sub(r"\s*[—–]\s*", " — ", value)
    value = re.sub(r"\s+", " ", value).strip()
    for token, phrase in protected.items():
        value = value.replace(token, phrase)

    # Prefix construction and question templates may both acknowledge the last
    # answer. Preserve the first acknowledgement and drop any consecutive ones.
    leading_ack = SPEECH_ACKNOWLEDGEMENT_PATTERN.match(value)
    if leading_ack:
        first_ack = leading_ack.group(0).strip()
        remainder = value[leading_ack.end():].lstrip()
        while True:
            duplicate_ack = SPEECH_ACKNOWLEDGEMENT_PATTERN.match(remainder)
            if not duplicate_ack:
                break
            remainder = remainder[duplicate_ack.end():].lstrip()
        value = f"{first_ack} {remainder}".strip()

    sentences = re.split(r"(?<=[.!?])\s+", value)
    paced: List[str] = []
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        ending = sentence[-1] if sentence[-1] in ".!?" else "."
        words = sentence.rstrip(".!?").split()
        if len(words) <= max_words:
            paced.append(" ".join(words) + ending)
            continue
        chunks = [
            " ".join(words[index:index + max_words]).rstrip(", ")
            for index in range(0, len(words), max_words)
        ]
        paced.append(", ".join(chunks) + ending)
    result = " ".join(paced)
    # Long answers can stack commas (chunk joins meeting existing commas, plus a
    # second render pass). Collapse any run of commas back to a single pause.
    result = re.sub(r"\s+([,.!?])", r"\1", result)
    result = re.sub(r"(?:,\s*){2,}", ", ", result)
    return result


def calm_tts_text(text: str, max_words: int = 32) -> str:
    """Compatibility wrapper for the controller's final speech renderer."""
    return render_bot1_speech_text(text, max_words=max_words)


def tts_safe_reply(text: str) -> str:
    value = str(text or "")
    replacements = [
        ("baare mein", "bare me"),
        ("Baare mein", "Bare me"),
        ("decision-maker", "decision maker"),
        ("Decision-maker", "Decision maker"),
        ("aurko", "aur ko"),
        ("demokal", "demo kal"),
        ("managekarte", "manage karte"),
        ("handlekar", "handle kar"),
        ("Aapkabusiness", "Aapka business"),
    ]
    for old, new in replacements:
        value = value.replace(old, new)
    value = re.sub(r"kyaaa+", "kya", value, flags=re.IGNORECASE)
    value = re.sub(r",\s*([.!?])", r"\1", value)
    value = re.sub(r"\s+", " ", value).strip()
    return render_bot1_speech_text(value)


# --- Devanagari spoken output (natural Hindi TTS pronunciation) ---------------
# RIVA's Hindi replies are authored in roman Hinglish; a multilingual TTS voice
# mispronounces roman Hindi. We transliterate ONLY the spoken text (not any
# controller logic) at the single build_natural_response boundary, leaving
# English/brand words in Latin. Disable instantly with BOT1_TTS_DEVANAGARI_ENABLED=false.
BOT1_TTS_DEVANAGARI_ENABLED = os.getenv("BOT1_TTS_DEVANAGARI_ENABLED", "true").strip().lower() in {"1", "true", "yes", "on"}

DEVANAGARI_SPEECH_MAP = {
    "aa": "आ", "aage": "आगे", "aakhri": "आख़िरी", "aam": "आम",
    "aane": "आने", "aankdon": "आँकड़ों", "aap": "आप", "aapka": "आपका",
    "aapke": "आपके", "aapki": "आपकी", "aapko": "आपको", "aapne": "आपने",
    "aapse": "आपसे", "aaraam": "आराम", "aas-paas": "आस-पास", "aasaan": "आसान",
    "aasaani": "आसानी", "aaspaas": "आसपास", "aate": "आते", "aati": "आती",
    "aaya": "आया", "aaye": "आए", "aayein": "आएं", "aayi": "आई",
    "abhi": "अभी", "accha": "अच्छा", "achha": "अच्छा", "achhe": "अच्छे",
    "achhi": "अच्छी", "ads-vads": "ऐड्स-वैड्स", "agar": "अगर", "agla": "अगला",
    "agli": "अगली", "aisa": "ऐसा", "alag": "अलग", "alag-alag": "अलग-अलग",
    "apna": "अपना", "apne": "अपने", "apni": "अपनी", "asli": "असली",
    "aur": "और", "awaaz": "आवाज़", "aya": "आया", "baad": "बाद",
    "baaki": "बाकी", "baare": "बारे", "baat": "बात", "baat-cheet": "बात-चीत",
    "bada": "बड़ा", "badal": "बदल", "badalne": "बदलने", "badalte": "बदलते",
    "badh": "बढ़", "badhane": "बढ़ाने", "badhta": "बढ़ता", "badhti": "बढ़ती",
    "badi": "बड़ी", "badle": "बदले", "bahut": "बहुत", "baith": "बैठ",
    "ban": "बन", "ban-ne": "बन-ने", "bana": "बना", "banane": "बनाने",
    "banate": "बनाते", "banati": "बनाती", "banaya": "बनाया", "bane": "बने",
    "banne": "बनने", "banta": "बनता", "barabar": "बराबर", "bas": "बस",
    "bata": "बता", "bataiye": "बताइए", "batao": "बताओ", "bataungi": "बताऊँगी",
    "beech": "बीच", "behtar": "बेहतर", "bhai": "भाई", "bharosa": "भरोसा",
    "bharosemand": "भरोसेमंद", "bhej": "भेज", "bhejna": "भेजना", "bhejne": "भेजने",
    "bhi": "भी", "bilkul": "बिल्कुल", "bol": "बोल", "bolkar": "बोलकर",
    "chahenge": "चाहेंगे", "chahiye": "चाहिए", "chahti": "चाहती", "chal": "चल",
    "chala": "चला", "chalata": "चलाता", "chalate": "चलाते", "chale": "चले",
    "chalke": "चलके", "chalta": "चलता", "chalte": "चलते", "chalti": "चलती",
    "cheez": "चीज़", "cheezon": "चीज़ों", "chhodte": "छोड़ते", "chhoot": "छूट",
    "chhota": "छोटा", "chhoti": "छोटी", "de": "दे", "degi": "देगी",
    "dekh": "देख", "dekha": "देखा", "dekhne": "देखने", "dekhte": "देखते",
    "dene": "देने", "deta": "देता", "dete": "देते", "deti": "देती",
    "dheema": "धीमा", "dhoondhne": "ढूँढने", "dhundh": "ढूंढ", "dhyaan": "ध्यान",
    "dijiye": "दीजिए", "dikha": "दिखा", "dikhane": "दिखाने", "dikhate": "दिखाते",
    "dikhaya": "दिखाया", "dikhta": "दिखता", "dikhte": "दिखते", "dikkat": "दिक्कत",
    "dilana": "दिलाना", "dilane": "दिलाने", "dilate": "दिलाते", "dilchaspi": "दिलचस्पी",
    "din": "दिन", "diya": "दिया", "do": "दो", "dobara": "दोबारा",
    "dungi": "दूँगी", "ek": "एक", "galat": "ग़लत", "gaya": "गया",
    "gayi": "गई", "ha": "हाँ", "haal": "हाल", "haan": "हाँ",
    "hai": "है", "hain": "हैं", "hamara": "हमारा", "hamare": "हमारे",
    "hamari": "हमारी", "hamesha": "हमेशा", "han": "हाँ", "har": "हर",
    "hisaab": "हिसाब", "ho": "हो", "hoga": "होगा", "hoon": "हूँ",
    "hota": "होता", "hote": "होते", "hoti": "होती", "hua": "हुआ",
    "hum": "हम", "humein": "हमें", "imaandaari": "ईमानदारी", "is": "इस",
    "isi": "इसी", "isko": "इसको", "isliye": "इसलिए", "isse": "इससे",
    "itna": "इतना", "izzat": "इज़्ज़त", "ja": "जा", "jaankari": "जानकारी",
    "jaanta": "जानता", "jaata": "जाता", "jaate": "जाते", "jaati": "जाती",
    "jaaye": "जाए", "jab": "जब", "jagah": "जगह", "jahaan": "जहाँ",
    "jaisa": "जैसा", "jaisi": "जैसी", "jaldi": "जल्दी", "jawaab": "जवाब",
    "jhooti": "झूठी", "jis": "जिस", "jisse": "जिससे", "jo": "जो",
    "jodta": "जोड़ता", "judi": "जुड़ी", "judte": "जुड़ते", "jurav": "जुड़ाव",
    "ka": "का", "kaafi": "काफ़ी", "kaam": "काम", "kab": "कब",
    "kabhi": "कभी", "kahaan": "कहाँ", "kahan": "कहाँ", "kahin": "कहीं",
    "kaisa": "कैसा", "kaise": "कैसे", "kam": "कम", "kami": "कमी",
    "kar": "कर", "karega": "करेगा", "karegi": "करेगी", "karein": "करें",
    "karenge": "करेंगे", "karke": "करके", "karna": "करना", "karne": "करने",
    "karo": "करो", "karoon": "करूँ", "karta": "करता", "karte": "करते",
    "karti": "करती", "karwa": "करवा", "kaun": "कौन", "kaunsa": "कौन-सा",
    "ke": "के", "keh": "कह", "khaas": "ख़ास", "khaasiyat": "ख़ासियत",
    "kharch": "ख़र्च", "khayal": "ख़याल", "kheenchte": "खींचते", "khud": "ख़ुद",
    "khud-ba-khud": "ख़ुद-ब-ख़ुद", "khushi": "ख़ुशी", "ki": "की", "kijiye": "कीजिए",
    "kis": "किस", "kisi": "किसी", "kitna": "कितना", "kitne": "कितने",
    "kitni": "कितनी", "kiya": "किया", "ko": "को", "koi": "कोई",
    "kon": "कौन", "kuch": "कुछ", "kya": "क्या", "kyunki": "क्योंकि",
    "laakar": "लाकर", "laane": "लाने", "laate": "लाते", "laayak": "लायक",
    "lag": "लग", "laga": "लगा", "lagbhag": "लगभग", "lage": "लगे",
    "lagta": "लगता", "lagti": "लगती", "le": "ले", "lein": "लें",
    "lene": "लेने", "lenge": "लेंगे", "leta": "लेता", "lete": "लेते",
    "leti": "लेती", "likh": "लिख", "likhaai": "लिखाई", "liya": "लिया",
    "liye": "लिए", "log": "लोग", "logon": "लोगों", "loongi": "लूँगी",
    "maaf": "माफ़", "maangi": "माँगी", "maangti": "माँगती", "madad": "मदद",
    "mahine": "महीने", "main": "मैं", "maine": "मैंने", "maksad": "मक़सद",
    "matlab": "मतलब", "me": "में", "mein": "में", "meri": "मेरी",
    "mil": "मिल", "mila": "मिला", "milkar": "मिलकर", "milte": "मिलते",
    "milti": "मिलती", "muft": "मुफ़्त", "mujhe": "मुझे", "na": "ना",
    "naam": "नाम", "nahi": "नहीं", "namaste": "नमस्ते", "nayi": "नई",
    "nazar": "नज़र", "nikalne": "निकलने", "paas": "पास", "padne": "पड़ने",
    "pahunch": "पहुँच", "pahuncha": "पहुँचा", "pahunchate": "पहुँचाते", "pahunchta": "पहुँचता",
    "pahunchte": "पहुँचते", "pakka": "पक्का", "par": "पर", "pata": "पता",
    "pe": "पे", "pehchaan": "पहचान", "pehle": "पहले", "phir": "फिर",
    "poochh-taachh": "पूछ-ताछ", "poochha": "पूछा", "poochhna": "पूछना", "poora": "पूरा",
    "poore": "पूरे", "poori": "पूरी", "pucha": "पूछा", "pura": "पूरा",
    "raha": "रहा", "rahe": "रहे", "rahega": "रहेगा", "rahi": "रही",
    "rakha": "रखा", "rakhi": "रखी", "rakhiye": "रखिए", "rakhna": "रखना",
    "rakhne": "रखने", "rakhte": "रखते", "rakhungi": "रखूँगी", "rehne": "रहने",
    "rehta": "रहता", "rehte": "रहते", "rehti": "रहती", "roz": "रोज़",
    "saaf": "साफ़", "saaf-saaf": "साफ़-साफ़", "saari": "सारी", "saath": "साथ",
    "sab": "सब", "sabse": "सबसे", "sachche": "सच्चे", "safar": "सफ़र",
    "sahi": "सही", "sake": "सके", "sakein": "सकें", "sakta": "सकता",
    "sakte": "सकते", "sakti": "सकती", "samajh": "समझ", "samajhna": "समझना",
    "samajhne": "समझने", "samajhte": "समझते", "samay": "समय", "sambhaal": "संभाल",
    "sambhaalte": "संभालते", "sambhalni": "संभालनी", "samjha": "समझा", "samjhata": "समझाता",
    "samjhi": "समझी", "sawaal": "सवाल", "sawaalon": "सवालों", "se": "से",
    "shaamil": "शामिल", "shabdon": "शब्दों", "shahar": "शहर", "sheher": "शहर",
    "shukriya": "शुक्रिया", "shuruaat": "शुरुआत", "si": "सी", "sirf": "सिर्फ़",
    "soch": "सोच", "sudhaar": "सुधार", "sudhaara": "सुधारा", "sudhar": "सुधर",
    "sun": "सुन", "taaki": "ताकि", "tak": "तक", "taraf": "तरफ़",
    "tarah": "तरह", "tareeka": "तरीका", "tareeke": "तरीके", "tarteeb": "तरतीब",
    "tay": "तय", "tha": "था", "theek": "ठीक", "theek-theek": "ठीक-ठीक",
    "thi": "थी", "thik": "ठीक", "thoda": "थोड़ा", "tikta": "टिकता",
    "to": "तो", "toh": "तो", "turant": "तुरंत", "un": "उन",
    "unhe": "उन्हें", "unka": "उनका", "unki": "उनकी", "unse": "उनसे",
    "upar": "ऊपर", "us": "उस", "use": "उसे", "usi": "उसी",
    "uska": "उसका", "uski": "उसकी", "usse": "उससे", "waale": "वाले",
    "wahaan": "वहाँ", "wala": "वाला", "wali": "वाली", "woh": "वह",
    "ya": "या", "yaad": "याद", "yaad-dilane": "याद-दिलाने", "yahaan": "यहाँ",
    "yahi": "यही", "ye": "ये", "yeh": "यह", "zaroorat": "ज़रूरत",
    "zaroori": "ज़रूरी", "zor": "ज़ोर",
    "zyada": "ज़्यादा", "zyaada": "ज़्यादा", "jyada": "ज़्यादा",
    "zyadatar": "ज़्यादातर", "zyaadatar": "ज़्यादातर", "shuru": "शुरू",
    "shuroo": "शुरू", "bare": "बारे",
    "hi": "ही", "sambhal": "संभाल", "sambhalte": "संभालते",
    "sambhalti": "संभालती", "sambhalna": "संभालना", "sabhal": "संभाल",
    "paayi": "पाई", "paaya": "पाया", "paate": "पाते", "baar": "बार",
    "bolenge": "बोलेंगे", "bolengi": "बोलेंगी", "bataye": "बताए",
    "bataaye": "बताए", "kripya": "कृपया", "dhanyavaad": "धन्यवाद",
    "hee": "ही", "kyon": "क्यों", "achanak": "अचानक", "pasand": "पसंद",
    "ab": "अब", "hindi": "हिंदी", "badhiya": "बढ़िया", "shandar": "शानदार",
}

# Valid Hindi words here that are ALSO common English words. They ARE
# transliterated inside a Hindi line, but must not, on their own, make an English
# reply look Hindi -- so they are excluded from the "is this a Hindi line" vote.
DEVANAGARI_AMBIGUOUS_LATIN = {
    "is", "do", "me", "main", "sun", "log", "par", "pe", "na", "to", "an",
    "am", "in", "a", "ok", "hi", "ho", "de", "le", "so", "be", "we", "my", "he",
    "bare", "ab", "hindi",
}


def to_devanagari_speech(text: str) -> str:
    """Transliterate RIVA's romanized-Hindi spoken words to Devanagari for natural
    TTS pronunciation, leaving English/brand words and punctuation untouched. A
    line is transliterated only when it carries >=2 UNAMBIGUOUS Hindi words, so a
    pure-English reply (even one containing 'is'/'do') is never altered."""
    if not BOT1_TTS_DEVANAGARI_ENABLED or not text:
        return text
    parts = re.split(r"([A-Za-z][A-Za-z'\-]*)", text)
    strong = 0
    for p in parts:
        if p and p[:1].isalpha():
            low = p.lower()
            if DEVANAGARI_SPEECH_MAP.get(low) and low not in DEVANAGARI_AMBIGUOUS_LATIN:
                strong += 1
    if strong < 2:
        return text
    out = []
    for p in parts:
        if p and p[:1].isalpha():
            dv = DEVANAGARI_SPEECH_MAP.get(p.lower())
            out.append(dv if dv else p)
        else:
            out.append(p)
    return "".join(out)


def build_natural_response(text: str, speech_intent: str = "") -> str:
    """Single final spoken-reply boundary for every controller response path."""
    return to_devanagari_speech(
        render_bot1_speech_text(tts_safe_reply(text), speech_intent=speech_intent)
    )


def fixed_answer(intent: str, language: str = "hinglish") -> str:
    bank = FIXED_ANSWER_BANK.get("english" if language == "english" else "hinglish", {})
    return tts_safe_reply(bank.get(intent, ""))


def fixed_or_brain_answer(
    *,
    answer_intent: str,
    intent: str = "",
    text: str = "",
    brain: Dict[str, Any],
    language: str = "hinglish",
    as_off_flow: bool = False,
) -> str:
    fixed = fixed_answer(answer_intent, language)
    if fixed:
        return fixed
    if as_off_flow:
        return bot1_brain_reply(off_flow_intent=answer_intent, text=text, brain=brain, language=language)
    return bot1_brain_reply(faq_intent=answer_intent or intent, text=text, brain=brain, language=language)

CLARIFICATION_REPLY = "Maaf kijiye, theek se samajh nahi paayi. Aap ek baar dobara bolenge?"
BUSINESS_CATEGORY_CLARIFICATION_REPLY = "Aapka business kis tarah ka hai, ye thoda aur bata dijiye?"
DECISION_NOT_READY_REPLY = "Samajh gayi, koi baat nahi. Hamari team aapko sab samjha degi."
DECISION_CLARIFICATION_REPLY = "Ye decision aap khud lete hain, ya kisi partner ko bhi saath rakhna chahenge?"
DECISION_MAKER_CALLBACK_REPLY = "Theek hai. Jo final decision lete hain, unse baat karna achha rahega. Unke liye callback ka kaunsa time theek rahega?"
PRICING_SCHEDULING_REPLY = "Pricing aapki zaroorat ke hisaab se tay hoti hai. Aapki baat note kar li hai, hamari team aapke liye sahi package bata degi. Ek chhoti demo ke liye kaunsa time theek rahega?"
ENGLISH_CLARIFICATION_REPLY = "Sorry, that wasn't clear. Could you please say that again?"
ENGLISH_BUSINESS_CATEGORY_CLARIFICATION_REPLY = "Could you tell me a little more about what your business does?"
ENGLISH_DECISION_CLARIFICATION_REPLY = "Do you make this decision yourself, or would you like to include a partner as well?"
ENGLISH_DECISION_MAKER_CALLBACK_REPLY = "Got it. It's best to speak with whoever makes the final decision. What callback time works for them?"
ENGLISH_PRICING_SCHEDULING_REPLY = "Pricing depends on your requirement. I've noted your details and our team will suggest the right package. What time works for a quick demo?"
ENGLISH_UNKNOWN_FALLBACK_REPLY = "Our team will guide you on the details. First, let's quickly understand your requirement."


def clarification_reply_for(state: str, language: str = "english") -> str:
    """Language-aware clarification line (English-primary, clean Hindi on Hindi)."""
    english = language == "english"
    if state == "business_understanding":
        return (
            ENGLISH_BUSINESS_CATEGORY_CLARIFICATION_REPLY
            if english
            else BUSINESS_CATEGORY_CLARIFICATION_REPLY
        )
    return ENGLISH_CLARIFICATION_REPLY if english else CLARIFICATION_REPLY
ENGLISH_PRICING_SCHEDULING_REPLY = (
    "Pricing depends on the scope. The team will suggest the right package. "
    "What time works for a quick demo?"
)


def nlu_blank_fields() -> Dict[str, Any]:
    return {
        "business": "",
        "business_category": "",
        "city_or_area": "",
        "current_lead_process": "",
        "service_interest": [],
        "already_running_ads": "",
        "salesperson_present": "",
        "pain_points": [],
        "monthly_lead_volume": "",
        "urgency_timeline": "",
        "decision_maker_status": "",
        "include_other_person": "",
        "demo_consultation_interest": "",
        "callback_time": "",
        "early_callback_time": "",
    }


def nlu_result_template(
    *,
    intent: str = "",
    is_question: bool = False,
    is_answer: bool = False,
    fields: Dict[str, Any] = None,
    confidence: float = 0.0,
    should_advance: bool = False,
    needs_clarification: bool = False,
    clarification_reason: str = "",
    provider: str = "local_stub",
    latency_ms: int = 0,
    timeout_or_error: str = "",
) -> Dict[str, Any]:
    return {
        "intent": intent,
        "is_question": bool(is_question),
        "is_answer": bool(is_answer),
        "fields": fields if fields is not None else nlu_blank_fields(),
        "confidence": float(confidence or 0.0),
        "should_advance": bool(should_advance),
        "needs_clarification": bool(needs_clarification),
        "clarification_reason": clarification_reason,
        "_provider": provider,
        "_latency_ms": int(latency_ms or 0),
        "_timeout_or_error": timeout_or_error,
    }


def external_nlu_enabled() -> bool:
    """Return whether the production-only OpenAI intent tie-breaker is usable.

    The controller is intentionally fail-closed: a key alone never enables a
    network call, and an enable flag alone is insufficient without a key.
    """
    enabled = str(
        os.getenv("BOT1_EXTERNAL_NLU_ENABLED", "false")
    ).strip().lower() in {"1", "true", "yes", "on"}
    return enabled and bool(os.getenv("OPENAI_API_KEY", "").strip())


def external_nlu_env_skip_reason() -> str:
    """Return a public configuration reason without reading or exposing a key."""
    enabled = str(
        os.getenv("BOT1_EXTERNAL_NLU_ENABLED", "false")
    ).strip().lower() in {"1", "true", "yes", "on"}
    if not enabled:
        return "disabled_by_flag"
    if not os.getenv("OPENAI_API_KEY", "").strip():
        return "env_missing"
    return ""


def use_nlu_api() -> bool:
    """Compatibility name for controller telemetry; uses the new env gate."""
    return external_nlu_enabled()


def nlu_provider_name() -> str:
    return "openai"


def nlu_model_name(provider: str = None) -> str:
    selected_provider = (provider or nlu_provider_name()).strip().lower()
    if selected_provider == "openai":
        return (
            os.getenv("BOT1_EXTERNAL_NLU_MODEL", "gpt-4.1-mini").strip()
            or "gpt-4.1-mini"
        )
    model = os.getenv("NLU_MODEL", "").strip()
    if model:
        return model
    if selected_provider == "gemini":
        return "gemini-2.5-flash-lite"
    return ""


def nlu_timeout_ms() -> int:
    try:
        # The semantic tie-breaker only runs on genuinely ambiguous turns, where a
        # short "let me think" pause is natural. A real LLM (gpt-4.1-mini ~1s)
        # cannot answer inside 800ms, so allow up to ~3s (configurable); the
        # controller still falls back to the deterministic answer on timeout.
        return min(
            4000,
            max(100, int(os.getenv("BOT1_EXTERNAL_NLU_TIMEOUT_MS", "2500"))),
        )
    except ValueError:
        return 2500


def nlu_request_timed_out(timeout_or_error: str) -> bool:
    return "timeout" in str(timeout_or_error or "").lower()


def nlu_min_confidence() -> float:
    try:
        return float(os.getenv("NLU_MIN_CONFIDENCE", "0.70"))
    except ValueError:
        return 0.70


def normalize_transcript_for_intent(text: str) -> str:
    return compact_text(repair_devanagari_mojibake(text))


def normalize_bot1_turn(text: str, current_state: str = "") -> Dict[str, Any]:
    """Layer 1: produce a safe, local-only view of a committed STT turn."""
    cleaned = repair_devanagari_mojibake(text)
    return {
        "text": cleaned,
        "normalized": compact_text(cleaned),
        "unsupported_script": has_unsupported_script(cleaned),
        "partial": is_incomplete_speech_turn(cleaned),
        "repeat": is_repeat_intent(cleaned),
        "state": current_state,
    }


def is_system_recording_announcement(text: str) -> bool:
    """Ignore common telephony recording notices that are not caller intent."""
    value = compact_text(repair_devanagari_mojibake(text))
    return includes_any(
        value,
        [
            "this call will be recorded",
            "this call may be recorded",
            "call will be recorded",
            "call may be recorded",
        ],
    )


def is_opening_permission_continue(text: str) -> bool:
    """Recognize permission to proceed before any optional semantic routing."""
    raw = repair_devanagari_mojibake(text).lower()
    value = compact_text(raw)
    if is_resume_intent(raw):
        return True
    roman_continue_terms = [
        "ji haan", "haan bolo", "ji bolo", "bolo bhai", "bolo na",
        "aage bolo", "aage bolo na", "theek hai bolo", "thik hai bolo",
        "chalo bolo", "go ahead", "yes go ahead", "tell me", "proceed",
    ]
    devanagari_continue_terms = [
        "\u091c\u0940 \u0939\u093e\u0901", "\u0939\u093e\u0901", "\u0939\u093e\u0902",
        "\u092c\u094b\u0932\u094b", "\u092c\u094b\u0932\u093f\u090f", "\u0906\u0917\u0947 \u092c\u094b\u0932\u094b",
        "\u0906\u0917\u0947 \u092c\u094b\u0932 \u0928\u093e", "\u092c\u094b\u0932 \u092d\u093e\u0908",
        "\u0920\u0940\u0915 \u0939\u0948 \u092c\u094b\u0932\u094b", "\u091a\u0932\u094b \u092c\u094b\u0932\u094b",
    ]
    if any(term in value for term in roman_continue_terms) or any(
        term in raw for term in devanagari_continue_terms
    ):
        return True
    # The lead is answering "is now a good time?" — almost any non-decline,
    # non-question reply is a yes. Accept common spoken grants the lists miss
    # (yeah, yep, fine, alright, "good time", "make it quick", "i have 2 minutes").
    decline = includes_any(
        value,
        ["not now", "not interested", "busy", "baad me", "baad mein", "later",
         "abhi nahi", "mat karo", "stop calling", "dont call", "do not call",
         "call me later", "phir karna", "kaat do", "rakhta hu", "rakhti hu",
         "no thanks", "no thank"],
    )
    has_question = "?" in raw or includes_any_word(
        value,
        ["kya", "kaun", "kyun", "kyu", "kaise", "kahan", "kaha", "kitna", "kitni",
         "what", "who", "why", "how", "where", "which", "konsi", "konsa"],
    )
    tokens = value.split()
    affirm = {
        "yes", "yeah", "yah", "ya", "yep", "yup", "sure", "ok", "okay", "haan",
        "ha", "han", "fine", "alright", "right", "cool", "good", "great",
        "perfect", "bilkul", "theek", "thik", "ji", "sahi", "done", "absolutely",
        "definitely", "sahi hai",
    }
    if tokens and not decline and not has_question:
        if tokens[0] in affirm:
            return True
        if includes_any(
            value,
            ["good time", "make it quick", "be quick", "make it fast", "two minutes",
             "2 minutes", "i have time", "thoda time", "time hai", "chalega",
             "carry on", "fire away", "go for it", "sounds good", "kar lo",
             "kar lijiye", "sun raha", "sun rahi", "bol sakte", "no problem"],
        ):
            return True
    return False


def is_opening_greeting_or_connection_check(text: str) -> bool:
    """A bare 'hello' / 'are you there' at the opening is a line check, not noise."""
    value = compact_text(text)
    if not value:
        return False
    greet = {
        "hello", "hello hello", "hello hello hello", "hi", "hii", "hey",
        "ji", "haan ji", "hello ji", "yes hello", "hello are you there",
        "suniye", "suno", "are you there", "you there", "is anyone there",
        "anyone there", "can you hear me", "hear me", "sun rahe ho",
        "sun rahe hain", "sun pa rahe ho", "awaaz aa rahi hai",
    }
    if value in greet:
        return True
    return word_count(value) <= 5 and includes_any(
        value,
        ["are you there", "you there", "can you hear", "hear me", "sun rahe",
         "sun pa rahe", "awaaz aa rahi", "anyone there", "hello hello"],
    )


def is_correction_or_challenge(text: str) -> bool:
    """Recognize a general repair signal, rather than one production phrase."""
    value = normalize_transcript_for_intent(text)
    correction_patterns = [
        "maine ye nahi pucha", "maine aisa nahi bola", "aap galat samjhe",
        "aap galat samjha", "aapne galat samjha", "mera matlab", "main kuch aur bol",
        "nahi mera matlab", "ye nahi pucha", "ye nahi bola",
        "i did not ask", "i didnt ask", "that is not what i asked",
        "you misunderstood", "you got it wrong", "that is not what i said",
        "i meant something else", "thats not what i meant",
    ]
    return bool(
        includes_any(value, correction_patterns)
        or re.search(r"\b(?:maine|main ne)\b.*\bnahi\s+pucha\b", value)
        or re.search(r"\b(?:i\s+did\s+not|i\s+didnt)\s+ask\b", value)
    )


def safe_external_short_answer(value: Any) -> str:
    """Keep an API-suggested answer bounded and non-commercially committal."""
    answer = re.sub(r"\s+", " ", str(value or "")).strip()
    if not answer or len(answer) > 260 or len(answer.split()) > 42:
        return ""
    if "?" in answer or re.search(r"(?:₹|\$|€|£|\b(?:rs|inr|usd)\b|\d)", answer, re.I):
        return ""
    prohibited = ["guarantee", "guaranteed", "100%", "discount", "best in india"]
    if any(term in answer.lower() for term in prohibited):
        return ""
    return calm_tts_text(answer)


def is_high_confidence_deterministic_field_capture(
    transcript: str,
    current_state: str,
    local_result: Dict[str, Any],
) -> bool:
    """Keep only unambiguous answers to the pending controller question local."""
    intent = str(local_result.get("intent") or "")
    fields = local_result.get("fields") or {}
    expected_intents = {
        "business_understanding": "answer_business_city",
        "need_discovery": "answer_need_discovery",
        "current_process": "answer_current_process",
        "current_lead_process": "answer_current_process",
        "pain_points": "answer_pain_points",
        "volume_urgency": "answer_volume_urgency",
        "decision_readiness": "answer_decision_readiness",
        "scheduling": "answer_scheduling",
    }
    return bool(
        intent == expected_intents.get(current_state)
        and nlu_fields_have_value(fields)
        and float(local_result.get("confidence") or 0.0) >= 0.90
        and is_answer_to_pending_question(transcript, current_state)
        and not is_real_question_or_interruption(transcript, current_state)
        and not is_correction_or_challenge(transcript)
    )


def is_clear_deterministic_faq_question(
    transcript: str,
    current_state: str,
    local_result: Dict[str, Any],
) -> bool:
    """Allow a tiny set of short, canonical FAQs to avoid needless API turns."""
    intent = str(local_result.get("intent") or "")
    if intent not in QUESTION_ONLY_INTENTS or nlu_fields_have_value(local_result.get("fields") or {}):
        return False
    if not is_real_question_or_interruption(transcript, current_state):
        return False
    # Detailed, package, pricing, or state-conflicting questions are not generic
    # FAQs. They need the bounded semantic route.
    value = normalize_transcript_for_intent(transcript)
    if len(value.split()) > 7 or includes_any(
        value,
        ["package", "pricing", "price", "charges", "cost", "custom", "mere", "my", "business", "for "],
    ):
        return False
    return intent in {"who_are_you", "where_from", "why_call", "lead_source", "privacy", "services"}


def external_nlu_candidate_decision(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    local_result: Dict[str, Any],
) -> Tuple[bool, str]:
    """Route all meaningful non-deterministic turns to bounded semantic NLU."""
    env_reason = external_nlu_env_skip_reason()
    if env_reason:
        return False, env_reason
    if is_repeat_intent(transcript):
        return False, "repeat_request"
    local_intent = str(local_result.get("intent") or "")
    hard_controls = {
        "do_not_call", "not_interested", "wrong_number", "busy", "hold",
    }
    if local_intent in hard_controls:
        return False, "clear_safety_control"
    if is_high_confidence_deterministic_field_capture(
        transcript, current_state, local_result
    ):
        return False, "high_confidence_field_capture"
    # Keep a mixed qualification answer plus a basic identity question local.
    # The controller can safely capture the known fields first, answer the
    # fixed identity question, and continue the seven-question flow.
    if (
        nlu_fields_have_value(local_result.get("fields") or {})
        and str(local_result.get("intent") or "")
        in {"who_are_you", "where_from", "why_call", "lead_source"}
    ):
        return False, "mixed_capture_with_basic_question"
    if is_clear_deterministic_faq_question(transcript, current_state, local_result):
        return False, "deterministic_known_faq"
    if not normalize_transcript_for_intent(transcript) or has_unsupported_script(transcript):
        return False, "no_api_needed"
    if is_incomplete_speech_turn(transcript) and not is_correction_or_challenge(transcript):
        return False, "no_api_needed"
    if is_correction_or_challenge(transcript):
        return True, "correction_or_challenge"
    if captured_fields.get("awaiting_continue_after_interruption") and is_resume_intent(transcript):
        return False, "interruption_resume"
    if str(local_result.get("_legacy_off_flow_intent") or "") == "related_unknown":
        if external_nlu_is_eligible(transcript, current_state):
            return True, "unknown_business_question"
        return False, "unrelated_or_nonbusiness_question"
    if captured_fields.get("awaiting_continue_after_interruption"):
        if external_nlu_is_eligible(transcript, current_state):
            return True, "contextual_business_question"
        return False, "interruption_nonbusiness_question"
    is_question = is_real_question_or_interruption(transcript, current_state)
    has_answer = nlu_fields_have_value(local_result.get("fields") or {})
    if is_question and has_answer:
        if external_nlu_is_eligible(transcript, current_state):
            return True, "mixed_business_answer_and_question"
        return False, "mixed_capture_with_known_or_nonbusiness_question"
    if (
        str(local_result.get("_legacy_faq_intent") or "")
        and current_state in {"current_process", "current_lead_process", "pain_points", "volume_urgency"}
        and has_answer
    ):
        if external_nlu_is_eligible(transcript, current_state):
            return True, "business_question_conflicts_with_pending_state"
        return False, "deterministic_pending_capture"
    if local_intent == "unclear" and not is_time_only_or_noise(transcript):
        if external_nlu_is_eligible(transcript, current_state):
            return True, "business_question_local_uncertain"
        return False, "nonbusiness_local_uncertain"
    if float(local_result.get("confidence") or 0.0) < 0.90:
        if external_nlu_is_eligible(transcript, current_state):
            return True, "business_question_low_confidence"
        return False, "nonbusiness_low_confidence"
    if is_question and local_intent not in QUESTION_ONLY_INTENTS:
        if external_nlu_is_eligible(transcript, current_state):
            return True, "unresolved_business_question"
        return False, "nonbusiness_question"
    return False, "deterministic_statement"


def external_nlu_is_eligible(text: str, current_state: str) -> bool:
    """Layer 2: allow the optional API only for unresolved business questions."""
    value = normalize_transcript_for_intent(text)
    if (
        not value
        or has_unsupported_script(text)
        or is_time_only_or_noise(text)
        or is_incomplete_speech_turn(text)
        or is_repeat_intent(text)
        or is_acknowledgement_without_answer(text)
    ):
        return False
    business_terms = {
        "ad", "ads", "automation", "business", "campaign", "content", "package",
        "crm", "lead", "leads", "marketing", "price", "pricing", "funnel",
        "follow", "followup", "conversion", "sales", "strategy", "roi",
        "competitor", "audience", "landing", "creative", "reporting",
        "service", "services", "seo", "website", "whatsapp",
    }
    # A business-side question is always eligible for the semantic tie-breaker.
    if is_real_question_or_interruption(text, current_state) and (
        set(value.split()) & business_terms
    ):
        return True
    # Also let the LLM help understand a messy, off-script ANSWER at a
    # qualification state (this branch only runs when the local router is already
    # uncertain, so clear answers stay fast and deterministic).
    qualification_states = {
        "business_understanding", "need_discovery", "current_process",
        "current_lead_process", "pain_points", "volume_urgency",
        "decision_readiness", "scheduling",
    }
    if current_state in qualification_states and len(value.split()) >= 2:
        return True
    return False


def is_time_only_or_noise(text: str) -> bool:
    value = normalize_transcript_for_intent(text)
    if not value:
        return True
    time_tokens = {"period", "am", "pm", "baje", "subah", "dopahar", "shaam", "sham", "raat"}
    has_time = bool(re.search(r"\b\d{1,2}(?:\s*:\s*\d{2})?\s*(?:am|pm)?\b", value))
    if has_time and all(part in time_tokens or re.fullmatch(r"\d{1,2}:?\d{0,2}", part) for part in value.split()):
        return True
    return value in {"period", "period 9 00 am", "9 00 am", "9 am"}


def has_lead_volume_context(text: str) -> bool:
    value = normalize_transcript_for_intent(text)
    return includes_any(
        value,
        [
            "lead",
            "leads",
            "enquiry",
            "enquiries",
            "inquiry",
            "inquiries",
            "month",
            "monthly",
            "mahina",
            "mahine",
            "per month",
            "ek month",
            "roughly",
        ],
    )


def detect_decision_not_ready(text: str) -> bool:
    raw = repair_devanagari_mojibake(text).lower()
    value = normalize_transcript_for_intent(text)
    raw_negative_terms = [
        "abhi decision nahi",
        "decision nahi karna",
        "decision nahi lena",
        "not ready",
        "abhi decide nahi",
        "\u0905\u092d\u0940 decision \u0928\u093e \u0915\u0930\u094b",
        "decision \u0928\u093e \u0915\u0930\u094b",
        "decision \u0928\u0939\u0940\u0902",
        "\u0905\u092d\u0940 decision \u0928\u0939\u0940\u0902",
    ]
    if includes_any(raw, raw_negative_terms):
        return True
    return includes_any(
        value,
        [
            "abhi decision nahi karna",
            "abhi decision nahi karo",
            "abhi decision na karo",
            "decision nahi lena",
            "decision nahi karna",
            "abhi final nahi",
            "baad mein decision",
            "baad me decision",
            "not ready",
            "abhi decide nahi",
        ],
    )


def is_real_question_or_interruption(text: str, current_state: str = "") -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not value or is_non_answer_noise(raw):
        return False

    # A first-person process description is an ANSWER even when phone STT
    # garbles it into question shape ("Or could you need it by, by myself?" =
    # "Mostly doing it by myself"). Misrouting it to FAQ shifts the whole flow
    # one state late and every later answer lands on the wrong question.
    if current_state == "current_process" and includes_any(
        value, ["by myself", "khud hi", "khud karta", "khud karti", "main khud", "myself"]
    ):
        return False

    phrasal_terms = [
        "can you", "could you", "do you", "does it", "is there", "are there",
        "will you", "bata sakte", "bataoge", "samjhao", "explain", "tell me",
    ]
    if includes_any(value, phrasal_terms):
        return True
    # Hindi/romanized question words are reliably interrogative anywhere.
    hindi_wh = [
        "kya", "kyu", "kyun", "kaise", "kaisa", "kaisi", "kahan", "kahaan",
        "kitna", "kitne", "kaun", "kon",
    ]
    if includes_any_word(value, hindi_wh):
        return True
    # English wh-words double as relative pronouns inside declaratives
    # ("a person who handles calls", "we do it how we like"). Only treat them as
    # a question when they lead the turn or the turn ends with a question mark.
    english_wh = ["why", "what", "where", "which", "who", "how"]
    head = " ".join(value.split()[:3])
    ends_q = raw.rstrip().endswith("?")
    for term in english_wh:
        pat = r"\b" + re.escape(term) + r"\b"
        if re.search(pat, head) or (ends_q and re.search(pat, value)):
            return True
    if re.search(
        r"[\u0915]\u094d?[\u092f]\u093e|"
        r"[\u0915]\u0948[\u0938]\u0947|"
        r"[\u0915]\u0939\u093e\u0901|"
        r"[\u0915]\u093f\u0924\u0928|"
        r"[\u0915]\u094c\u0928|"
        r"[\u0915]\u094d?\u092f\u094b\u0902",
        raw,
    ):
        return True
    return raw.rstrip().endswith("?") and len(value.split()) >= 2


def has_conversational_question_signal(text: str, current_state: str = "") -> bool:
    """Cover natural Hinglish question forms missed by punctuation/STT heuristics."""
    if is_real_question_or_interruption(text, current_state):
        return True
    value = normalize_transcript_for_intent(text)
    signals = [
        "kaha", "kahan", "kaise", "kyu", "kyun", "kitna", "kitne", "kaun",
        "batao", "bataiye", "samjhao", "explain", "what", "why", "how",
        "where", "who", "which", "price", "pricing", "package", "bhej", "send", "share",
    ]
    return includes_token_or_phrase(value, signals)


def detect_question_only_intent(text: str) -> str:
    value = normalize_transcript_for_intent(text)
    # Telephony transcripts often omit both a question mark and the final
    # question word. These caller-origin forms remain unambiguous enough to
    # handle locally before the general question heuristic applies.
    if includes_any(
        value,
        [
            "number kaha se mila",
            "number kahan se mila",
            "mera number kaha se",
            "mera number kahan se",
            "mobile number kaha se",
            "mobile number kahan se",
            "contact kaha se",
            "contact kahan se",
            "where did you get my number",
            "how did you get my number",
            "where did you get my contact",
            "how did you get my contact",
            "how did you get my details",
            "source kya",
        ],
    ):
        return "lead_source"
    if includes_any(value, ["who are you", "who is this", "kaun bol", "kaun baat", "kaun ho", "aap kaun", "ap kaun", "which company", "company name", "kaunsi company", "kaun si company"]):
        return "who_are_you"
    if includes_any(value, ["where are you calling from", "where calling from", "where are you from", "calling from where", "kaha se call", "kahan se call", "kaha se bol", "kahan se bol", "kaha se baat", "kahan se baat", "aap kaha se", "aap kahan se"]):
        return "where_from"
    if includes_any(value, ["why did you call", "why are you calling", "what is this call about", "reason for calling", "call kyu", "call kyun", "kyu call", "kyun call", "kisliye call", "kis liye call", "call kisliye", "call ka reason"]) or re.search(r"\bwhy\b[\w ]{0,25}\bcall(?:ing|ed)?\b", value):
        return "why_call"
    if includes_any(value, ["kis service", "kaunsi service", "kaun si service", "konsi service", "kaunsi sevice", "service ke baare", "service ke liye", "kya service", "service kya", "kis cheez ke liye", "kis baare me call", "what service is this", "which service is this", "what is this service"]):
        return "services"
    if not is_real_question_or_interruption(text):
        return ""
    if includes_any(
        value,
        [
            "content me kaise help",
            "content mein kaise help",
            "content marketing kaise",
            "posts aur reels",
            "post aur reels",
            "posts reels",
            "reels me help",
            "reels mein help",
            "content support kaise",
            "how do you help with content",
            "how does content marketing work",
        ],
    ):
        return "content_support"
    if includes_any(
        value,
        [
            "full marketing management kaise",
            "full marketing kaise manage",
            "complete marketing kaise handle",
            "complete marketing kaise manage",
            "marketing management me kya kya",
            "marketing management mein kya kya",
            "full marketing management",
            "full marketing manage",
            "complete marketing handle",
            "complete marketing management",
            "how do you manage full marketing",
            "how do you manage complete marketing",
            "how will you manage complete marketing",
            "what is included in marketing management",
        ],
    ):
        return "full_marketing_management"
    if includes_any(
        value,
        [
            "ads kaise chalate",
            "ads kaise chalaoge",
            "ad kaise chalate",
            "ad kaise chalaoge",
            "campaign kaise chalate",
            "how do you run ads",
            "how will you run ads",
            "how do you manage ads",
        ],
    ):
        return "ads_management"
    if includes_any(
        value,
        [
            "lead generation kaise",
            "leads kaise generate",
            "lead kaise generate",
            "lead generation kaise karte",
            "how do you generate leads",
            "how will you generate leads",
        ],
    ):
        return "lead_generation_explanation"
    if includes_any(
        value,
        [
            "follow up kaise improve",
            "crm follow up kaise help",
            "crm kaise help",
            "follow up improve",
            "how will crm help",
            "how does crm help",
            "how do you improve follow up",
        ],
    ):
        return "crm_followup_explanation"
    if includes_any(
        value,
        [
            "ai calling kaise kaam",
            "ai call kaise kaam",
            "ai calling kaise work",
            "how does ai calling work",
            "how will ai calling work",
        ],
    ):
        return "ai_calling_explanation"
    if includes_any(
        value,
        [
            "whatsapp automation kaise",
            "whatsapp automation kaise kaam",
            "whatsapp automation kaise work",
            "how does whatsapp automation work",
            "how will whatsapp automation work",
        ],
    ):
        return "whatsapp_automation_explanation"
    if includes_any(
        value,
        [
            "website chatbot kya karega",
            "chatbot kya karega",
            "website chatbot kaise",
            "what will website chatbot do",
            "what does website chatbot do",
        ],
    ):
        return "website_chatbot_explanation"
    if includes_any(
        value,
        [
            "seo kaise help",
            "seo se kya help",
            "how will seo help",
            "how does seo help",
        ],
    ):
        return "seo_explanation"
    if includes_any(
        value,
        [
            "reporting kaise milegi",
            "report kaise milega",
            "reports kaise milenge",
            "how will reporting work",
            "how will i get reports",
        ],
    ):
        return "reporting_explanation"
    if includes_any(
        value,
        [
            "creative kaun banayega",
            "creatives kaun banayega",
            "content kaun banayega",
            "creative content kaun banayega",
            "who will make creatives",
            "who will create content",
        ],
    ):
        return "content_support"
    if includes_any(
        value,
        [
            "strategy kaise banaoge",
            "strategy kaise banayenge",
            "marketing strategy kaise",
            "how will you make strategy",
            "how do you create strategy",
        ],
    ):
        return "marketing_strategy_explanation"
    if includes_any(
        value,
        [
            "results kaise track",
            "result kaise track",
            "performance kaise track",
            "how will you track results",
            "how do you track results",
        ],
    ):
        return "results_tracking_explanation"
    if includes_any(value, ["price", "pricing", "cost", "budget", "kitna charge"]):
        return "pricing"
    if includes_any(value, ["services", "service", "kya karte", "what do you do", "what services", "do you provide", "provide"]):
        return "services"
    if includes_any(value, ["process", "kaise kaam", "how does it work"]):
        return "process_question"
    if includes_any(value, ["demo", "consultation"]):
        return "demo_question"
    if includes_any(value, ["timeline", "kitna time", "kab tak"]):
        return "timeline_question"
    if includes_any(value, ["human", "team se", "manager se", "person se"]):
        return "human_callback"
    if includes_any(value, ["privacy", "data"]):
        return "privacy"
    if includes_any(value, ["local market", "market ke according", "city ke according"]):
        return "local_market"
    return ""


def sanitize_nlu_fields(fields: Dict[str, Any], transcript: str, current_state: str) -> Dict[str, Any]:
    clean: Dict[str, Any] = nlu_blank_fields()
    source = fields if isinstance(fields, dict) else {}
    if (
        is_live_fragment(transcript, current_state)
        or is_repeat_intent(transcript)
        or has_unsupported_script(transcript)
        or (
            current_state == "volume_urgency"
            and is_invalid_volume_urgency_input(transcript)
        )
    ):
        return clean
    for key in NLU_FIELD_KEYS:
        value = source.get(key, clean[key])
        if isinstance(clean[key], list):
            clean[key] = [str(item).strip() for item in (value if isinstance(value, list) else [value]) if str(item or "").strip()]
        else:
            clean[key] = str(value or "").strip()

    if clean["business_category"] and not clean["business"]:
        clean["business"] = clean["business_category"]
    if clean["business"] and not clean["business_category"]:
        clean["business_category"] = clean["business"]
    if current_state != "need_discovery":
        clean["service_interest"] = []
    if clean.get("business_category"):
        cleaned_category = clean_business_category_answer(str(clean["business_category"]))
        normalized_category = detect_business_category(cleaned_category) or detect_business_category(str(clean["business_category"]))
        if normalized_category:
            clean["business_category"] = normalized_category
            clean["business"] = normalized_category
        elif is_city_name(cleaned_category) or not is_clean_business_category_value(cleaned_category):
            clean["business_category"] = ""
            clean["business"] = ""
        else:
            clean["business_category"] = cleaned_category
            clean["business"] = cleaned_category

    flow_answer_signal = bool(
        clean["business_category"]
        or clean["city_or_area"]
        or clean["service_interest"]
        or clean["current_lead_process"]
        or clean["already_running_ads"]
        or clean["salesperson_present"]
        or clean["pain_points"]
        or clean["monthly_lead_volume"]
        or clean["urgency_timeline"]
        or clean["decision_maker_status"]
        or clean["include_other_person"]
        or clean["demo_consultation_interest"]
        or clean["callback_time"]
    )
    question_only_intent = detect_question_only_intent(transcript)
    pending_answer = is_answer_to_pending_question(transcript, current_state)
    hard_question_only = question_only_intent in {"who_are_you", "where_from", "why_call", "lead_source"}
    pure_question_without_answer = (
        is_real_question_or_interruption(transcript, current_state)
        and not pending_answer
    )
    business_faq_question = question_only_intent in BUSINESS_FAQ_INTENTS
    preserve_mixed_basic_capture = bool(
        hard_question_only
        and current_state == "business_understanding"
        and (clean.get("business_category") or clean.get("city_or_area"))
    )
    at_volume_number = current_state == "volume_urgency" and bool(
        detect_monthly_lead_volume(transcript, "volume_urgency")
    )
    at_decision_answer = current_state == "decision_readiness" and bool(
        detect_decision_readiness_fields(transcript)
    )
    if (
        (pure_question_without_answer or hard_question_only)
        and not preserve_mixed_basic_capture
    ) or is_ack_only(transcript) or is_time_only_or_noise(transcript):
        if current_state != "scheduling":
            for key in [
                "business",
                "business_category",
                "city_or_area",
                "service_interest",
                "current_lead_process",
                "already_running_ads",
                "salesperson_present",
                "pain_points",
                "monthly_lead_volume",
                "urgency_timeline",
                "decision_maker_status",
                "include_other_person",
                "demo_consultation_interest",
                "callback_time",
                "early_callback_time",
            ]:
                # A bare number at volume_urgency only looks like a clock time;
                # keep the captured volume/urgency instead of wiping it.
                if at_volume_number and key in {"monthly_lead_volume", "urgency_timeline"}:
                    continue
                # A bare "yes"/"haan" at the decision gate is an ack AND the
                # answer; keep the captured decision instead of wiping it.
                if at_decision_answer and key in {"decision_maker_status", "include_other_person"}:
                    continue
                clean[key] = [] if isinstance(clean[key], list) else ""
    if business_faq_question and not pending_answer and current_state != "scheduling":
        preserve_business_context = bool(clean.get("business_category") or clean.get("city_or_area"))
        for key in [
            "business",
            "business_category",
            "city_or_area",
            "service_interest",
            "current_lead_process",
            "already_running_ads",
            "salesperson_present",
            "pain_points",
            "monthly_lead_volume",
            "urgency_timeline",
            "decision_maker_status",
            "include_other_person",
            "demo_consultation_interest",
            "callback_time",
            "early_callback_time",
        ]:
            if preserve_business_context and key in {"business", "business_category", "city_or_area"}:
                continue
            clean[key] = [] if isinstance(clean[key], list) else ""
    if question_only_intent and current_state != "scheduling":
        clean["callback_time"] = ""
        clean["early_callback_time"] = ""
    if (
        clean.get("monthly_lead_volume")
        and not has_lead_volume_context(transcript)
        and current_state != "volume_urgency"
    ):
        clean["monthly_lead_volume"] = ""
    if current_state != "scheduling" and is_time_only_or_noise(transcript):
        clean["callback_time"] = ""
    if detect_decision_not_ready(transcript):
        clean["decision_maker_status"] = ""
        clean["include_other_person"] = ""
    return clean


def nlu_fields_have_value(fields: Dict[str, Any]) -> bool:
    for value in fields.values():
        if isinstance(value, list):
            if value:
                return True
        elif value:
            return True
    return False


def validate_nlu_result(raw: Any, transcript: str, current_state: str, provider: str, latency_ms: int, timeout_or_error: str = "") -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return nlu_result_template(intent="unclear", confidence=0.0, needs_clarification=True, clarification_reason="invalid_nlu_payload", provider=provider, latency_ms=latency_ms, timeout_or_error=timeout_or_error or "invalid_nlu_payload")
    if detect_decision_not_ready(transcript):
        return nlu_result_template(
            intent="decision_not_ready",
            is_question=False,
            is_answer=True,
            fields=nlu_blank_fields(),
            confidence=1.0,
            should_advance=False,
            needs_clarification=False,
            clarification_reason="",
            provider=provider,
            latency_ms=latency_ms,
            timeout_or_error=timeout_or_error,
        )
    intent = str(raw.get("intent") or "").strip()
    if intent and intent not in ALLOWED_NLU_INTENTS:
        return nlu_result_template(intent="unclear", confidence=0.0, needs_clarification=True, clarification_reason="unknown_intent", provider=provider, latency_ms=latency_ms, timeout_or_error=timeout_or_error or "unknown_intent")
    fields = sanitize_nlu_fields(raw.get("fields") or {}, transcript, current_state)
    try:
        confidence = max(0.0, min(1.0, float(raw.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0
    result = nlu_result_template(
        intent=intent,
        is_question=bool(raw.get("is_question")),
        is_answer=bool(raw.get("is_answer")),
        fields=fields,
        confidence=confidence,
        should_advance=bool(raw.get("should_advance")) and nlu_fields_have_value(fields),
        needs_clarification=bool(raw.get("needs_clarification")),
        clarification_reason=str(raw.get("clarification_reason") or ""),
        provider=provider,
        latency_ms=latency_ms,
        timeout_or_error=timeout_or_error,
    )
    if confidence < nlu_min_confidence():
        result["needs_clarification"] = True
        result["clarification_reason"] = result["clarification_reason"] or "low_confidence"
    return result


def validate_external_nlu_result(
    raw: Any,
    transcript: str,
    current_state: str,
    latency_ms: int,
    timeout_or_error: str = "",
) -> Dict[str, Any]:
    """Discard any API result that could influence deterministic flow control."""
    raw_value = raw if isinstance(raw, dict) else {}
    normalized_raw = {
        **raw_value,
        "is_question": bool(raw_value.get("is_user_question")),
        "is_answer": False,
        "fields": nlu_blank_fields(),
        "should_advance": False,
        "needs_clarification": False,
        "clarification_reason": "",
    }
    result = validate_nlu_result(
        normalized_raw,
        transcript,
        current_state,
        "openai",
        latency_ms,
        timeout_or_error,
    )
    if result.get("intent") not in EXTERNAL_NLU_ALLOWED_INTENTS:
        return nlu_result_template(
            intent="unclear",
            confidence=0.0,
            needs_clarification=True,
            clarification_reason="external_intent_not_allowed",
            provider="openai",
            latency_ms=latency_ms,
            timeout_or_error=timeout_or_error or "external_intent_not_allowed",
        )
    result["fields"] = nlu_blank_fields()
    result["should_advance"] = False
    result["is_answer"] = False
    result["transcript_interpretation"] = str(
        raw_value.get("transcript_interpretation") or ""
    )[:240]
    result["is_correction"] = bool(raw_value.get("is_correction")) or result.get("intent") == "correction"
    result["is_user_question"] = bool(raw_value.get("is_user_question"))
    result["is_answer_to_pending_question"] = bool(
        raw_value.get("is_answer_to_pending_question")
    )
    result["should_answer_now"] = bool(raw_value.get("should_answer_now"))
    result["suggested_short_answer"] = safe_external_short_answer(
        raw_value.get("suggested_short_answer")
    )
    result["should_resume_pending_question"] = bool(
        raw_value.get("should_resume_pending_question", True)
    )
    result["local_router_should_not_faq_match"] = bool(
        raw_value.get("local_router_should_not_faq_match")
    )
    result["suspicious_transcript_reason"] = str(
        raw_value.get("suspicious_transcript_reason") or ""
    )[:120]
    return result


def is_non_answer_noise(text: str) -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not value:
        return True
    if value in CONFUSION_UTTERANCES or value in UNCLEAR_ACKS:
        return True
    if includes_any(
        value,
        [
            "this call will be recorded",
            "call will be recorded",
            "recorded",
            "can you hear me",
            "are you there",
            "kya bol rahe",
            "kya bol raha",
            "repeat karo",
            "dobara bolo",
        ],
    ):
        return True
    if re.search(r"[\u092c]\u094b\u0932[\u094b\u093f\u092f\u0947]*", raw) and (
        "haan" in value or "hello" in value or len(value) <= 18
    ):
        return True
    if re.search(r"[\u0915]\u094d?[\u092f]\u093e\s+[\u092c]\u094b\u0932", raw):
        return True
    return False


def has_unsupported_script(text: str) -> bool:
    value = repair_devanagari_mojibake(text)
    for char in value:
        codepoint = ord(char)
        if char.isalpha() and codepoint > 127 and not (0x0900 <= codepoint <= 0x097F):
            return True
    return False


def is_invalid_volume_urgency_input(text: str) -> bool:
    value = compact_text(text)
    if not value or has_unsupported_script(text):
        return True
    if "street" in value:
        return True
    if "roughly" in value and not includes_token_or_phrase(
        value, ["lead", "leads", "month", "monthly"]
    ):
        return True
    has_numeric_range = bool(re.search(r"\b\d{1,3}\s*(?:to|se|-)\s*\d{1,3}\b", value))
    timeline_terms = [
        "day", "days", "din", "week", "weeks", "month", "months", "mahine",
        "today", "tomorrow", "kal", "urgent", "jaldi", "start", "shuru", "later",
    ]
    return has_numeric_range and not includes_token_or_phrase(value, timeline_terms + ["lead", "leads"])


def is_volume_partial_fragment(text: str) -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not re.search(r"(?:\.\.\.|\u2026)\s*$", raw):
        return False
    return bool(
        re.fullmatch(r"monthly(?:\s+around)?", value)
        or re.fullmatch(r"\d{1,3}\s*(?:to|se|-)?", value)
    )


def volume_partial_with_context(existing: str, text: str) -> str:
    value = compact_text(text).strip(" .")
    numeric_range = re.search(r"\b(\d{1,3})\s*(?:to|se|-)\s*(\d{1,3})\b", value)
    if numeric_range:
        value = f"{numeric_range.group(1)} to {numeric_range.group(2)}"
    if not value or has_unsupported_script(text):
        return str(existing or "")
    existing_value = compact_text(existing)
    if value in existing_value:
        return existing_value
    combined = " ".join(part for part in [existing_value, value] if part).strip()
    return combined[:80]


def volume_partial_has_range(text: str) -> bool:
    return bool(re.search(r"\b\d{1,3}\s*(?:to|se|-)\s*\d{1,3}\b", compact_text(text)))


def is_live_fragment(text: str, current_state: str = "") -> bool:
    """Reject short committed STT fragments before they can become lead data."""
    raw = repair_devanagari_mojibake(text)
    value = compact_text(raw)
    raw_lower = raw.lower().strip()
    if not value:
        return False
    if re.search(r"(?:\.\.\.|\u2026)\s*$", raw_lower):
        return True
    if value in {
        "um", "uh", "hmm", "hm", "bhai", "and", "actually", "matlab",
        "haan matlab", "to main", "to mein", "main issue", "mujhe",
        "full marketing", "ads chah", "leads", "lead", "yeah that's it",
        "yeah that is it", "that's it",
    }:
        return True
    if re.fullmatch(
        r"(?:um+\s+bhai|uh+\s+bhai|um+|uh+|h+m+|hmm+|bhai|haan|han|ha|actually|matlab|and|to main|to mein)"
        r"\s+(?:lead|leads|ads|ad|marketing|issue)",
        value,
    ):
        return True
    if re.fullmatch(
        r"(?:\u0905\u0902|\u0909\u092e|\u0939\u092e+)\s*(?:\u092d\u093e\u0908)?\s*(?:lead|leads)?",
        raw_lower,
    ):
        return True
    return False


def is_low_signal_transcript(text: str) -> bool:
    """Keep repeated STT noise out of intent and callback routing."""
    raw = repair_devanagari_mojibake(text)
    value = compact_text(raw)
    ascii_tokens = re.findall(r"[a-z0-9]+", value)
    if ascii_tokens and len(ascii_tokens) >= 3 and len(set(ascii_tokens)) == 1:
        return True
    native_tokens = [
        re.sub(r"[^\u0900-\u097f]", "", token)
        for token in re.split(r"[\s,]+", raw)
    ]
    native_tokens = [token for token in native_tokens if token]
    if native_tokens and len(native_tokens) >= 3 and len(set(native_tokens)) == 1:
        return True
    if not ascii_tokens and not native_tokens:
        return True
    if value in {"kya", "what", "huh"}:
        return True
    return False


def is_incomplete_speech_turn(text: str) -> bool:
    """Identify committed STT segments that visibly end mid-thought."""
    raw = repair_devanagari_mojibake(text).strip()
    value = compact_text(raw)
    if not raw:
        return False
    if re.search(r"(?:\.\.\.|\u2026)\s*$", raw):
        return True
    if re.search(r"\b([a-z]{3,})-\s*\1[a-z]*\b", raw, re.IGNORECASE):
        return True
    if re.search(r"(?:\b(?:to|aur|but|lekin|so|phir|is|us)\b|\u0915\u0947\s+\u0932\u093f\u090f)\s*$", value):
        return True
    if re.search(r"(?:\u0924\u094b\s+\u0906\u092a\s+\u0907\u0938|^\s*\u0915\u0947\s+\u0932\u093f\u090f)\b", raw):
        return True
    return False


def is_acknowledgement_without_answer(text: str) -> bool:
    return compact_text(text) in {
        "hmm", "hm", "accha", "acha", "thik hai", "theek hai", "ji haan",
        "yeah that's it", "yeah that is it", "that's it",
    }


def is_non_flow_chitchat(text: str) -> bool:
    value = compact_text(text)
    if value in {"hello", "hi", "hey", "good day"}:
        return True
    return bool(re.fullmatch(r"(?:good day|hello|hi|hey)[, ]+.+how are you", value))


def meaningful_text(text: str) -> bool:
    value = compact_text(text)
    return len(value) >= 3 and not is_ack_only(value) and not is_non_answer_noise(text)


def is_confusion_only(text: str, current_state: str) -> bool:
    if current_state in {"opening_permission", "business_understanding", "confirm_enquiry"}:
        return False
    value = compact_text(text)
    if current_state == "decision_readiness":
        norm = normalize(text)
        if includes_any(
            norm,
            [
                "yes", "haan", "han", "ha", "ji", "right", "main", "mai", "owner",
                "partner", "final", "decide", "tell", "nahi", "nahin", "no", "not me",
                "ok", "okay", "theek hai", "thik hai", "correct"
            ]
        ):
            return False
    if re.search(r"[\u0915][\u094d]?[\u092f][\u093e]", str(text or "")):
        return True
    return value in CONFUSION_UTTERANCES or is_non_answer_noise(text)


def detect_language(text: str) -> str:
    if re.search(r"[\u0900-\u097f]", str(text or "")):
        return "hindi"
    value = normalize(text)
    if includes_any_word(value, ["hai", "hain", "haan", "han", "nahi", "nahin", "chahiye", "kaise", "karna", "hoon", "raha", "rahi", "rahe", "kya", "aap", "mujhe", "hum"]):
        return "hinglish"
    return "english"


def requested_language(text: str) -> str:
    """Recognise a language-switch request in the many ways people phrase it,
    including a bare 'Hindi.' / 'English.' answer to 'which language?'."""
    value = normalize(text)
    tokens = re.findall(r"[a-z]+", value)
    if not tokens:
        return ""
    has_hindi = "hindi" in tokens or bool(re.search(r"[ऀ-ॿ]", str(text)))
    has_english = "english" in tokens or "angrezi" in tokens or "angreji" in tokens
    if not (has_hindi or has_english):
        return ""
    # Filler words that surround a switch request; if nothing meaningful is left
    # besides the language word, it is a bare switch ("Hindi", "in hindi please").
    filler = {
        "please", "i", "want", "wanna", "to", "can", "we", "could", "let", "us",
        "lets", "in", "me", "mein", "only", "kar", "do", "karo", "switch", "talk",
        "speak", "chat", "reply", "continue", "prefer", "would", "be", "better",
        "baat", "bol", "bolo", "language", "the", "a", "an", "na", "ji", "sir",
        "maam", "madam", "just", "actually", "ok", "okay", "ho", "jaaye", "jaye",
        "karenge", "kare", "karna", "lo", "convert", "change", "pe", "par",
        "hum", "aap", "mujhe", "k,", "and", "is", "it",
        # Live STT spellings: "kya hum hindi MAI BAT kar SAKTEY HAI"
        "kya", "hai", "hain", "mai", "main", "bat", "sakte", "saktey",
        "sakta", "sakti", "sake", "sakenge", "karein", "karen", "kr",
        "krna", "toh", "ab", "abhi", "se", "bhi", "hi",
    }
    content = [t for t in tokens if t not in filler and t not in {"hindi", "english", "angrezi", "angreji"}]
    bare = len(content) == 0
    # Only phrases that explicitly pair a language with a switch action count as
    # an explicit request. Soft/ambiguous triggers ("prefer", "change to",
    # "reply in", "want to chat", "would be better", "switch to"...) are dropped:
    # they false-fired on any sentence that merely mentioned "hindi"/"english",
    # which — now that an explicit request LOCKS the call — would wrongly pin the
    # language for the rest of the call. A bare "Hindi." / "English." still
    # switches via the `bare` path below.
    explicit = includes_any(
        value,
        [
            "in hindi", "in english", "hindi me", "hindi mein", "english me",
            "english mein", "hindi please", "english please", "speak hindi",
            "speak english", "talk hindi", "talk english", "hindi only",
            "english only", "hindi bol", "english bol", "baat hindi",
            "baat english", "hindi mein bol", "hindi me bol", "talk in",
            "speak in",
            # Live STT spellings of the same request: "hindi MAI BAT kar
            # saktey", "hindi BOLSAKATEY hai" (glued), "hindi chalega?"
            "hindi mai", "english mai", "hindi bat", "english bat",
            "bat kar sak", "baat kar sak", "bolsak", "bol sak",
            "hindi chalega", "hindi chal", "hindi theek", "hindi thik",
        ],
    )
    # "english medium school" is a business description, not a switch request
    # ("english me" would otherwise match inside "english medium").
    if "medium" in value:
        explicit = False
    if has_hindi and not has_english and (bare or explicit):
        return "hinglish"
    if has_english and not has_hindi and (bare or explicit):
        return "english"
    return ""


def language_switch_ack(language: str) -> str:
    """Warmly confirm an explicit language-switch request before continuing, so
    the caller hears they were understood instead of a silent switch."""
    if language == "english":
        return "Sure, let's continue in English."
    return "Bilkul, ab hum Hindi mein baat karte hain."


# Unambiguous Hindi content words (do not appear inside English words). A single
# one of these is enough to switch an English call to Hindi.
STRONG_HINDI_MARKERS = [
    "chahiye", "chaiye", "kya", "kyun", "kyu", "kaise", "kaun", "kaunsa",
    "kaunsi", "konsa", "konsi", "kaun si", "kaun sa", "nahi", "nahin",
    "mujhe", "mera", "meri", "hum", "humein", "hamein", "karna", "karenge",
    "karta", "karti", "karte", "raha", "rahe", "rahi", "hoon", "batao",
    "bataiye", "boliye", "bolo", "kitna", "kitni", "mahine", "mahina",
    "jaldi", "dukaan", "dukan", "kaam", "sheher", "dono", "bhej", "dijiye",
    "lijiye", "samajh", "zyada", "thoda", "thodi", "bahut", "bilkul",
    "kahan", "kab se", "jana hai", "jaanna hai", "sakta", "sakti", "sakte",
    "hota", "main hi", "mai hi", "chalata", "chalati", "wala", "wali",
    "milega", "likhte", "likhta", "kapde", "kapda", "kirana",
    "bhai", "bhaiya", "bhaisaab", "arre", "yaar", "sahab", "saab",
    "batao na", "bolo na", "suniye", "dekhiye", "haanji",
]

# Weak / ambiguous tokens (backchannel or STT homophones). On their own they must
# NOT change an established call's language in either direction.
LANGUAGE_BACKCHANNEL = {
    "haan", "han", "haa", "ji", "hmm", "hm", "ok", "okay", "k", "yes",
    "yeah", "yep", "yup", "accha", "acha", "achha", "theek", "thik",
    "hai", "hain", "ho", "right", "haanji", "ya", "sure", "hello", "hi",
}

# Phrases that signal a genuine English sentence (not a lone brand word).
# Shared by response_language() and confident_language() so the
# "is this clearly English" test stays identical in both places.
ENGLISH_SENTENCE_MARKERS = [
    "i ", "i'm ", "i am ", "my ", "we ", "our ", "it is ", "this is ",
    "they are ", "please ", "currently ", "based in ", "coming from ",
    "both are ", "leads are ", "we get ", "want ", "need ", "would like ",
    "final decision", "i decide", "i handle", "call me", "contact me",
    "not interested", "no requirement", "do not call", "don't call",
    "dont call", "why ", "where ", "what ", "which ", "who ", "how ",
    "how much", "can you ", "do you ", "does ", "will ",
]
BARE_WH_MARKERS = ["what ", "which ", "where ", "who ", "how ", "why "]

# Weaker / ambiguous Hindi markers (common verbs, time words, homophones). One of
# these alone is NOT enough to LOCK a call (many overlap with backchannel), but a
# couple in a multi-word turn signal Hindi content. Shared by response_language()
# and confident_language().
WEAK_HINDI_MARKERS = [
    "kaun", "kaunsi", "kaunsa", "konsi", "konsa", "kaun si", "kaun sa",
    "kis service", "mahine", "mahina", "jaldi", "kitni", "kitna", "din",
    "saal", "abhi", "kab se", "haan", "han", "nahi", "nahin", "ji", "bolo",
    "boliye", "chahiye", "karna", "karenge", "mera", "meri", "mujhe", "hum",
    "aap", "kahan", "kaise", "kya", "kyu", "kyun", "hota", "hai", "hain",
    "hoon", "hu", "raha", "rahe", "rahi", "karta", "karti", "karte", "kiya",
    "sakta", "sakti", "sakte", "tha", "thi", "hua", "hui", "chal", "thandi",
    "thande", "dono", "kal", "parso", "baje", "mein", "main hi", "mai hi",
    "inke", "iske", "bare", "baare", "jana hai", "jaanna hai",
]


def response_language(text: str, current_language: str) -> str:
    requested = requested_language(text)
    if requested:
        return requested
    raw = sanitize_user_text(text)
    value = normalize(raw)
    if not value:
        return current_language or "english"
    if re.search(r"[\u0900-\u097f]", raw):
        return "hinglish"
    if includes_any(value, ["explain in english", "answer in english", "reply in english", "in english please"]):
        return "english"
    hindi_marker_hit = includes_any_word(value, WEAK_HINDI_MARKERS)
    if value in {"yes please", "sure please", "go ahead"}:
        return "english"
    strong_english_markers = [m for m in ENGLISH_SENTENCE_MARKERS if m not in BARE_WH_MARKERS]
    eng_strong_hits = sum(1 for m in strong_english_markers if includes_any_word(value, [m.strip()]))
    eng_bare_wh = includes_any(value, BARE_WH_MARKERS)
    wc = word_count(value)
    cur = current_language or "english"
    strong_hindi_hit = includes_any_word(value, STRONG_HINDI_MARKERS)

    # A turn made only of backchannel / ambiguous tokens (haan, ji, ok, hai...)
    # keeps the call in its current language — it is agreement, not a switch.
    word_tokens = re.findall(r"[a-z']+", value)
    if word_tokens and all(tok in LANGUAGE_BACKCHANNEL for tok in word_tokens):
        return cur

    english_signal = (
        eng_strong_hits >= 2
        or (eng_strong_hits >= 1 and wc >= 4)
        or (eng_bare_wh and wc >= 4)
    )

    if cur == "english":
        # Established/primary English: only a clear Hindi signal flips it. A lone
        # weak token (hai/haan) or an STT homophone must never switch the call.
        if strong_hindi_hit:
            return "hinglish"
        return "english"
    # Established Hindi/Hinglish: only a clear, multi-word English sentence flips
    # it; a single English brand word, a disfluent fragment, or a turn that still
    # carries any Hindi marker (abhi/aati/hai) must not.
    if english_signal and not strong_hindi_hit and not hindi_marker_hit:
        return "english"
    if hindi_marker_hit or strong_hindi_hit:
        return "hinglish"
    if english_signal:
        return "english"
    return "hinglish"


def confident_language(text: str) -> Optional[str]:
    """Classify a turn's language ONLY when the evidence is confident and
    dominant enough to establish/lock a call. Returns "hinglish" / "english", or
    None when the turn is backchannel, a lone ambiguous token, a garbled
    fragment, or genuinely mixed — so it neither locks nor mis-locks.

    Key guards (each fixes a real mis-lock):
    - Pure backchannel in EITHER script ('haan', 'ji', 'ok', 'अच्छा', 'ठीक') ->
      None (normalize romanises Devanagari first, so both scripts behave alike).
    - A lone Hindi filler ('bhai', 'yaar', 'raha') inside a clearly-English
      sentence yields the DOMINANT language, not a flip.
    - Bare wh-words alone ('who are you and what') do NOT lock English — that is
      exactly what garbled Hindi STT produces.
    - Weak-marker Hindi ('website banwani hai') with enough words DOES establish
      Hindi, so a Hindi lead is not stuck on the English default.
    """
    raw = sanitize_user_text(text)
    value = normalize(raw)
    if not value:
        return None
    word_tokens = re.findall(r"[a-z']+", value)
    deva_tokens = re.findall(r"[ऀ-ॿ]+", raw)
    deva_backchannel = {
        "हाँ", "हां", "हा", "जी", "अच्छा", "अच्छे", "ठीक", "है", "हैं",
        "हो", "ओके", "हेलो", "हैलो", "ना",
    }
    all_roman_backchannel = not word_tokens or all(
        tok in LANGUAGE_BACKCHANNEL for tok in word_tokens
    )
    all_deva_backchannel = not deva_tokens or all(
        tok in deva_backchannel for tok in deva_tokens
    )
    if (word_tokens or deva_tokens) and all_roman_backchannel and all_deva_backchannel:
        return None
    if re.search(r"[ऀ-ॿ]", raw):
        return "hinglish"
    wc = word_count(value)
    strong_hindi_hits = sum(1 for m in STRONG_HINDI_MARKERS if includes_any_word(value, [m]))
    weak_hindi = includes_any_word(value, WEAK_HINDI_MARKERS)
    hindi_signal = strong_hindi_hits >= 1 or (weak_hindi and wc >= 3)
    strong_english_markers = [m for m in ENGLISH_SENTENCE_MARKERS if m not in BARE_WH_MARKERS]
    eng_strong_hits = sum(1 for m in strong_english_markers if includes_any_word(value, [m.strip()]))
    english_signal = eng_strong_hits >= 2 or (eng_strong_hits >= 1 and wc >= 3)
    if hindi_signal and not english_signal:
        return "hinglish"
    if english_signal and not hindi_signal:
        return "english"
    if hindi_signal and english_signal:
        # Both present -> the dominant side wins; a genuine tie stays None so a
        # mixed/garbled turn never locks the wrong language.
        if strong_hindi_hits >= 2 and eng_strong_hits < 2:
            return "hinglish"
        if eng_strong_hits >= 2 and strong_hindi_hits < 2:
            return "english"
        return None
    return None


HINGLISH_SAFE_ANSWER_BANK = {
    "full_marketing_management": "Poore marketing me strategy, ads, content, leads par nazar aur reporting sab shaamil hota hai. Sahi plan aapke business aur city ke hisaab se banta hai.",
    "crm_followup_explanation": "Follow-up ke liye har lead ka status aur agla kaam yaad rakha jaata hai, taaki koi bhi lead chhoot na jaaye.",
    "conversion_explanation": "Zyada kaam banane ke liye hum lead ki quality, offer, jaldi follow-up aur page sab dekhte hain. Pehle aapka abhi ka tareeka samajhna zaroori hai.",
    "pricing": "Kitne kaam ki zaroorat hai, ads, website aur kitne leads chahiye, usi ke hisaab se rate tay hota hai. Aapki zaroorat samajhne ke baad team aapko sahi package bata degi.",
    "lead_generation_explanation": "Lead generation me ads, page aur follow-up milkar kaam karte hain. Maksad yahi hota hai ki achhi quality ki enquiries aayein.",
    "ads_management": "Ads se nayi enquiries aa sakti hain, par result sahi audience, achhe creative, offer aur jaldi follow-up par tikta hai.",
    "website_chatbot_explanation": "Website ya page lead lene ke liye zaroori hota hai. Agar page saaf-saaf samajh aaye, to enquiry bhi badhti hai aur kaam bhi banta hai.",
    "whatsapp_automation_explanation": "WhatsApp par lead ko sahi samay par message, reminder aur update milte rehte hain, jisse follow-up barabar chalta rehta hai.",
    "ai_calling_explanation": "A I calling lead ko turant call karke uski basic jaankari le leti hai, aur serious leads ko team tak pahuncha deti hai.",
    "services": "Hum ads, lead generation, website, C R M follow-up, WhatsApp aur A I calling sab me aapki madad karte hain.",
}


def hinglish_business_answer_intent(text: str, intent: str = "") -> str:
    """Infer a safe local answer topic; never use API text as a language fallback."""
    if intent in HINGLISH_SAFE_ANSWER_BANK:
        return intent
    value = compact_text(text)
    checks = (
        ("full_marketing_management", ["full marketing management", "marketing management", "complete marketing"]),
        ("crm_followup_explanation", ["follow up", "follow-up", "crm"]),
        ("conversion_explanation", ["conversion", "convert"]),
        ("pricing", ["pricing", "price", "cost", "package", "charge", "budget"]),
        ("lead_generation_explanation", ["lead generation", "generate leads", "leads kaise"]),
        ("ads_management", ["ads", "ad campaign", "campaign"]),
        ("website_chatbot_explanation", ["website", "landing page", "chatbot"]),
        ("whatsapp_automation_explanation", ["whatsapp automation", "whatsapp"]),
        ("ai_calling_explanation", ["ai calling", "a i calling", "ai call", "a i call"]),
    )
    for answer_intent, markers in checks:
        if includes_any(value, markers):
            return answer_intent
    return ""


def is_english_heavy_answer(answer: str) -> bool:
    value = str(answer or "").strip()
    lower = value.lower()
    if lower.startswith(("we provide", "we handle", "we can", "our team", "it includes", "the process")):
        return True
    # Roman-script Hinglish is intentionally ASCII too, but it is not an
    # English paragraph and must be allowed through unchanged.
    if includes_any(
        normalize(value),
        [
            "hai", "hain", "hoga", "hogi", "ka", "ki", "ke", "aur",
            "aap", "apna", "aapka", "hume", "hum", "mein", "me", "se",
            "karta", "karte", "hota", "hote", "karegi", "samajh", "zaroori",
        ],
    ):
        return False
    words = re.findall(r"[A-Za-z]+|[\u0900-\u097f]+", value)
    if len(words) < 6:
        return False
    ascii_words = sum(bool(re.fullmatch(r"[A-Za-z]+", word)) for word in words)
    return ascii_words / max(1, len(words)) >= 0.85


def language_safe_short_answer(
    answer: str,
    intent: str,
    transcript: str,
    current_language: str,
) -> str:
    """Prevent English-heavy API suggestions from reaching Hindi/Hinglish calls."""
    reply_language = requested_language(transcript) or current_language
    if reply_language == "english":
        return answer
    fallback_intent = hinglish_business_answer_intent(transcript, intent)
    if is_english_heavy_answer(answer):
        return HINGLISH_SAFE_ANSWER_BANK.get(
            fallback_intent,
            "Iska exact plan business aur requirement ke hisaab se decide hota hai. Pehle current process samajh lete hain.",
        )
    return answer


def is_explicit_service_selection(text: str, answer_intent: str) -> bool:
    """Return whether the caller is selecting a service, not merely naming it."""
    value = compact_text(text)
    raw = repair_devanagari_mojibake(text).lower()
    has_service = bool(detect_service_interest(text, "need_discovery"))
    wants_service = bool(
        re.search(r"\b(?:chahiye|chaiye|need|want|karwana|looking for)\b", value)
        or "\u091a\u093e\u0939\u093f\u090f" in raw
        or "\u091a\u093e\u0939\u093f\u092f\u0947" in raw
    )
    return has_service and wants_service


def is_explicit_service_explanation_request(text: str) -> bool:
    """Require an actual question before explaining a selected service."""
    value = compact_text(text)
    return includes_any(
        value,
        [
            "isme kya",
            "isme kya milega",
            "kya provide",
            "kya karte ho",
            "kaise kaam",
            "kaise work",
            "result kaise",
            "explain",
            "details batao",
            "what is included",
            "what do you provide",
            "how does it work",
            "how will it work",
            "how do results",
            "how will you provide", "how do you provide", "how will you do",
            "how do you do", "how will you handle", "how do you handle",
            "how will you manage", "how do you manage", "how will you give",
            "how do you give", "tell me how", "kaise karoge", "kaise karte",
            "kaise provide", "kaise handle", "kaise manage", "kaise do",
            "batao kaise", "thoda batao", "tell me a little", "tell me about",
            "usme kya", "isme kya", "usme aap", "isme aap", "kya hota hai",
            "kya milega", "kuch batao", "kuch bata",
        ],
    )


# When the lead has just picked a service and asks about it with a pronoun
# ("usme aap kya karte ho?" — "what do you do in THAT?"), resolve "that" to the
# service they picked and answer with its explanation.
SERVICE_TO_EXPLANATION_INTENT = {
    "full marketing management": "full_marketing_management",
    "lead_generation": "lead_generation_explanation",
    "ads": "ads_explanation",
    "automation": "crm_followup_explanation",
    "appointment booking": "crm_followup_explanation",
    "follow_up": "crm_followup_explanation",
}


def anaphoric_service_question(text: str) -> bool:
    value = normalize(text)
    refers_back = includes_any_word(value, ["isme", "usme", "ismein", "usmein"]) or includes_any(
        value, ["in that", "in this", "with that", "under that"]
    )
    asks = includes_any_word(value, ["kya", "karte", "karoge", "hota", "milega", "batao", "bata", "what", "how"])
    return bool(refers_back and asks)


def deterministic_hinglish_service_question(text: str, current_state: str) -> str:
    """Recognize known Hindi/Hinglish service questions before field capture."""
    answer_intent = hinglish_business_answer_intent(text)
    if not answer_intent or not has_conversational_question_signal(text, current_state):
        return ""
    if current_state == "need_discovery" and is_explicit_service_selection(text, answer_intent):
        return ""
    return answer_intent


def questions_for_language(language: str) -> Dict[str, str]:
    return ENGLISH_QUESTIONS if language == "english" else QUESTIONS


def repeat_questions_for_language(language: str) -> Dict[str, str]:
    return ENGLISH_REPEAT_QUESTIONS if language == "english" else REPEAT_QUESTIONS


def is_busy_lead(text: str) -> bool:
    value = compact_text(text)
    return includes_any(
        value,
        [
            "busy",
            "busy hoon",
            "busy hu",
            "busy hun",
            "meeting mein hoon",
            "meeting me hu",
            "meeting me hoon",
            "abhi baat nahi kar sakta",
            "abhi baat nahi kar sakti",
            "abhi baat nahi ho payegi",
            "call later",
            "later call",
            "baad me call",
            "baad mein call",
            "baad me baat",
            "baad mein baat",
            "kal call",
            "kal baat",
        ],
    )


def is_hold_intent(text: str) -> bool:
    value = compact_text(text)
    hold_terms = [
        "ek minute", "one minute", "ek second", "one sec", "ek sec",
        "ruko", "ruk jao", "zara ruko", "hold on", "hold", "wait",
        "pehle suno", "pahle suno", "thoda ruko", "ek minute ruko",
    ]
    if not includes_any(value, hold_terms):
        return False
    # "wait, who are you?" / "ek minute, price kya hai" is a question with a
    # filler, not a pure please-hold — do not swallow the real question.
    if "?" in str(text):
        return False
    # "wait, actually no, I meant..." is a correction, not a please-hold.
    if is_correction_or_challenge(text):
        return False
    if includes_any_word(
        value,
        ["kya", "kaun", "kyun", "kyu", "kaise", "kitna", "kitni", "kahan",
         "what", "who", "why", "how", "where", "which", "price", "cost",
         "charge", "rate", "robot", "bot", "machine"],
    ):
        return False
    if detect_faq_intent(value):
        return False
    return True


def is_unclear_speech(text: str, current_state: str = "") -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not value:
        return True
    if is_resume_intent(raw) or detect_faq_intent(raw) or is_hold_intent(raw):
        return False
    if value in {
        "hmm",
        "hm",
        "umm",
        "um",
        "uh",
        "noise",
        "garbled",
        "unclear",
        "audio unclear",
    }:
        return True
    if is_confusion_only(raw, current_state):
        return True
    if not re.search(r"[a-zA-Z0-9\u0900-\u097f]", raw):
        return True
    return False


def is_not_interested(text: str) -> bool:
    value = compact_text(text)
    return includes_any(
        value,
        [
            "interest nahi hai",
            "interested nahi hoon",
            "not interested",
            "requirement nahi hai",
            "requirement nhi hai",
            "no requirement",
            "zarurat nahi hai",
            "need nahi hai",
        ],
    )


def is_do_not_contact(text: str) -> bool:
    value = compact_text(text)
    return includes_any(
        value,
        [
            "do not call",
            "don't call",
            "dont call",
            "do not call again",
            "don't call again",
            "dont call again",
            "do not call me again",
            "don't call me again",
            "dont call me again",
            "do not contact me",
            "don't contact me",
            "dont contact me",
            "stop calling me",
            "remove my number",
            "number delete karo",
            "dobara call mat karna",
            "wapas call mat karna",
            "mujhe contact mat karna",
            "mujhe call mat karna",
            "aage se call mat karna",
        ],
    )


def is_budget_services_question(text: str) -> bool:
    value = compact_text(text)
    budget_terms = [
        "budget kya hoga",
        "budget kya hoga?",
        "pricing batao",
        "pricing kya hai",
        "pricing kya h",
        "price kya hoga",
        "kitna charge",
        "cost kya",
    ]
    service_terms = [
        "kya services dete ho",
        "services kya hai",
        "kya service dete ho",
        "what services",
        "services batao",
    ]
    return includes_any(value, budget_terms + service_terms)


def detect_faq_intent(text: str) -> str:
    value = compact_text(text)
    
    # greeting check
    # Check if first word or whole text is a greeting
    words = value.split()
    if words and words[0] in ["hello", "hi", "hey", "namaste", "pranam", "salaam"] and value not in ["hello kya bol rahe ho", "yeah hello"]:
        return "greeting"
    if value in ["namaste", "pranam", "salaam", "ram ram", "hey", "hi", "hello"]:
        return "greeting"
        
    whatsapp_request = "whatsapp" in value and includes_any(
        value,
        [
            "send",
            "share",
            "details",
            "detail",
            "message",
            "bhej",
            "bata do",
            "information",
        ],
    )
    if whatsapp_request:
        return "whatsapp_details"
    if includes_any(
        value,
        [
            "why did you call",
            "why are you calling",
            "what is this call about",
            "reason for calling",
            "call kyu kiya",
            "call kyun kiya",
            "kyu call kiya",
            "kyun call kiya",
            "kis liye call",
            "call kisliye",
            "call ka reason",
        ],
    ):
        return "why_call"
    if includes_any(
        value,
        [
            "which company",
            "what company",
            "company name",
            "company ka naam",
            "kaunsi company",
            "kon si company",
            "kaun si company",
            "who are you",
            "who is this",
            "aap kaun bol rahe ho",
            "kaun baat kar raha hai",
            "kaun bol raha hai",
            "kaun ho",
            "kon bol raha hai",
            "kaun bol raha",
            "aap kaun ho",
            "ap kaun ho",
            "what is next in wave",
            "what's next in wave",
            "who is next in wave",
            "next in wave kya hai",
            "next in wave kaun",
            "tell me about next in wave",
            "tell me about yourself",
            "are you a robot",
            "am i talking to a robot",
            "talking to a robot",
            "am i talking to a machine",
            "talking to a machine",
            "am i speaking to a robot",
            "am i talking to a person",
            "am i talking to a human",
            "are you a bot",
            "are you ai",
            "are you a i",
            "are you an ai",
            "are you a real person",
            "are you a machine",
            "is this a recording",
            "kya aap robot ho",
            "aap robot ho",
            "robot ho kya",
            "aap insaan ho",
            "aap asli ho",
            "ai ho kya",
        ],
    ):
        return "who_are_you"
    if includes_any(
        value,
        [
            "where did you get my number",
            "how did you get my number",
            "number kahan se mila",
            "number kaha se mila",
            "number kisne diya",
            "source kya hai",
            "source kya h",
        ],
    ):
        return "lead_source"
    if includes_any(
        value,
        [
            "where are you calling from",
            "where calling from",
            "where are you from",
            "calling from where",
            "kahan se call",
            "kahaan se call",
            "kaha se call",
            "aap kahan se",
            "aap kaha se",
            "kaha se bol rahe ho",
            "kahan se bol rahe ho",
            "kaha se bol rahe",
            "kahan se bol rahe",
            "kaha se",
            "kahan se",
        ],
    ):
        return "where_from"
    if includes_any(
        value,
        [
            "what services",
            "what service",
            "which services",
            "which service",
            "services do you provide",
            "what do you do",
            "kya services dete ho",
            "services kya hai",
            "kya service dete ho",
            "services batao",
            "aap kya karte ho",
            "aap log kya karte ho",
            "aap log kya karte hain",
            "kya karte ho",
            "kya karte hain",
            "kya karte h",
        ],
    ):
        return "services"
    if includes_any(
        value,
        [
            "pricing batao",
            "pricing kya hai",
            "pricing kya h",
            "price kya hoga",
            "budget kya hoga",
            "kitna charge",
            "cost kya",
            "what is the price",
            "what is the pricing",
            "how much does it cost",
            "how much do you charge",
            "kitne paise", "kitna paisa", "paise kitne", "kitne ka", "kitne ki",
            "kitna kharcha", "kharcha kitna", "kitna lagega", "kitne lagenge",
            "kitna dena", "kitne dene", "fees kitni", "fees kya", "fee kitni",
            "rate kya", "rate kitna", "charges kya", "charges kitne",
            "kitne me ho jayega", "kitne mein", "how much for",
        ],
    ):
        return "pricing"
    if includes_any(
        value,
        [
            "process kya",
            "kaise kaam",
            "kaise work",
            "how does it work",
            "how do you work",
            "what is the process",
            "process batao",
            "apna process",
            "working process",
            "work process",
        ],
    ):
        service_terms = ["ads", "ad", "meta", "google", "leads", "lead", "seo", "website", "landing page", "whatsapp", "automation", "chatbot", "crm"]
        if not includes_any(value, service_terms):
            return "process_question"
    if includes_any(
        value,
        [
            "demo dikhao",
            "demo call",
            "can i see a demo",
            "show me a demo",
            "sample dikhao",
            "consultation",
            "free consultation",
            "demo",
        ],
    ):
        return "demo_question"
    if includes_any(
        value,
        [
            "kitna time",
            "kitne din",
            "how long",
            "how much time",
            "kab tak",
            "timeline kya",
            "timeline",
            "expected timeline",
            "setup time",
            "kab tak start",
            "kitne din me start",
        ],
    ):
        return "timeline_setup_question"
    if includes_any(
        value,
        [
            "human se",
            "person se",
            "team se",
            "manager se",
            "expert se",
            "speak to someone",
            "talk to someone",
            "talk to your team",
            "kaun call karega",
            "who will call",
            "kiski call",
        ],
    ):
        return "human_callback_faq"
    if includes_any(
        value,
        [
            "data privacy",
            "privacy",
            "secure",
            "data leak",
            "data share",
            "data safe",
            "data safety",
            "number leak",
            "privacy policy",
            "leak",
        ],
    ):
        return "data_privacy"
    if includes_any(
        value,
        [
            "experience kya",
            "kitna experience",
            "agency experience",
            "past work",
            "portfolio",
            "case studies",
            "experience detail",
            "your experience",
            "client experience",
        ],
    ):
        return "agency_experience"
    if includes_any(
        value,
        [
            "local market",
            "pune market",
            "local ads",
            "near me",
            "local area",
            "particular city",
            "specific city",
            "market check",
        ],
    ):
        return "local_market"
    return ""


def is_lead_question(text: str, current_state: str = "") -> bool:
    return is_real_question_or_interruption(text, current_state)


def detect_off_flow_question_intent(text: str, current_state: str = "") -> str:
    value = compact_text(text)
    
    # 1. Hard Stops & Objections (matched always, no question check needed)
    if is_wrong_number(text):
        return "wrong_number"
        
    if includes_any(value, ["irritate", "badtameez", "abuse", "time waste", "waste of time", "dont waste time", "gussa", "angry", "chutiya", "bakwas", "bakwaas", "stupid", "idiot", "useless", "get lost", "shut up", "nonsense", "rubbish", "bullshit", "bekaar", "faltu", "pareshan mat", "tang mat", "dimag mat", "fuck", "fucking", "fck", "wtf", "asshole", "bastard", "piss off", "go to hell", "bloody hell", "madarchod", "behenchod", "bhosdi", "gandu", "saala kutta", "kamine", "harami"]):
        return "angry_lead"
        
    if includes_any(value, ["already have an agency", "already agency", "already working with", "existing agency", "meri agency hai", "dusri agency", "agency kaam kar rahi", "agency hai"]):
        return "existing_agency"
        
    if includes_any(value, ["talk to owner", "talk to manager", "owner se baat", "manager se baat", "boss se baat", "senior se baat", "director se baat"]) or re.search(
        r"\b(?:talk|speak|connect|baat)\s+(?:me\s+|karni\s+|karna\s+)?(?:to\s+|hai\s+|se\s+)?(?:a\s+|the\s+|your\s+|any\s+|kisi\s+)?(?:manager|owner|senior|boss|director|incharge|head|maalik|malik)\b",
        value,
    ):
        return "talk_to_manager"
        
    if includes_any(value, ["already doing marketing", "already running ads", "ads chal rahe", "already using", "already run", "khud karte hain", "hum khud", "khud hi karte"]):
        return "already_using"
        
    if current_state != "volume_urgency" and includes_any(value, ["no budget", "costly", "expensive", "budget nahi", "budget nhi", "paisa nahi", "paise nahi", "mehenga", "bohot mehenga", "budget issue", "charges jyada", "budget kam", "budget thoda", "kam budget", "low budget", "limited budget", "budget low", "paisa kam"]):
        return "budget_issue"
        
    if includes_any(value, ["scam", "fake", "fraud", "fake call", "spam"]):
        return "trust_scam"

    if includes_any(value, ["competitor", "competitors", "how are you different", "baaki agency", "dusri agency se alag", "different from others", "why choose you", "why you", "dusri company", "better than", "how are you better", "why are you better", "what makes you different", "what makes you better", "why should i choose", "kyun chunu", "aap behtar kaise", "dusro se behtar"]):
        return "competitor_comparison"

    if includes_any(value, ["proposal", "custom proposal", "quotation", "quote bana", "proposal bana"]):
        return "proposal_question"

    if includes_any(value, ["contract", "commercial", "commercial terms", "agreement", "terms and conditions", "payment terms"]):
        return "commercial_terms"

    if includes_any(value, ["robotic", "robot jaisa", "ai voice", "voice robotic", "human jaisa", "human like"]):
        return "ai_voice_concern"

    if includes_any(value, ["weather", "cricket", "match score", "score kya", "joke sunao", "joke batao"]):
        return "unrelated_redirect"

    # 2. Service Explanations (require question context to avoid false matches during qualification responses)
    is_q = is_lead_question(text, current_state) or "?" in text or includes_any(value, ["kya", "kaise", "help", "work", "what", "how", "explain", "details", "batao", "bataiye"])
    
    if is_q:
        if includes_any(value, ["guarantee", "guaranteed", "result milega", "results milenge", "kitni leads", "how many leads", "sales guarantee"]):
            return "results_expectation"
        if includes_any(value, ["content marketing", "content support", "posts aur reels", "post aur reels", "reels ideas", "captions", "content kaise"]):
            return "content_support"
        if includes_any(value, ["full marketing management", "full marketing manage", "complete marketing", "marketing management", "complete marketing handle", "full marketing", "whole marketing", "poori marketing", "puri marketing", "entire marketing", "provide a full marketing", "provide full marketing", "handle the marketing", "handle my marketing", "do the marketing", "do my marketing"]):
            return "full_marketing_management"
        if includes_any(value, ["strategy kaise", "marketing strategy", "strategy bana", "strategy create"]):
            return "marketing_strategy_explanation"
        if includes_any(value, ["reporting", "report kaise", "reports", "report mile", "reporting mile"]):
            return "reporting_explanation"
        if includes_any(value, ["results track", "result track", "performance track", "track results", "track result"]):
            return "results_tracking_explanation"
        if includes_any(value, ["creative", "creatives", "content kaun", "content create", "content ban"]):
            return "creative_content_explanation"
        if includes_any(value, ["google ads", "google ad", "google adwords", "adwords"]):
            return "google_ads_explanation"
        if includes_any(value, ["meta ads", "facebook ads", "instagram ads", "fb ads", "insta ads", "meta ad", "facebook ad", "instagram ad"]):
            return "meta_ads_explanation"
        if includes_any(value, ["paid ads", "ads", "advertising"]):
            return "ads_explanation"
        if "seo" in value:
            return "seo_explanation"
        if includes_any(value, ["lead generation", "leads", "generate leads", "leads kaise", "lead kaise"]):
            return "lead_generation_explanation"
        if "chatbot" in value:
            return "website_chatbot_explanation"
        if "website" in value or "landing page" in value:
            return "website_explanation"
        if "whatsapp" in value:
            return "whatsapp_automation_explanation"
        if "automation" in value:
            return "automation_explanation"
        if "crm" in value or "follow up" in value or "follow-up" in value:
            return "crm_followup_explanation"
        if "ai calling" in value or "calling bot" in value or "voice bot" in value or "ai call" in value:
            return "ai_calling_explanation"
        if includes_any(value, ["social media", "content", "instagram", "branding", "brand"]):
            return "social_media_explanation"
        if includes_any(value, ["reviews", "google reviews", "reputation"]):
            return "reputation_explanation"
        if includes_any(value, ["analytics", "tracking", "pixel"]):
            return "analytics_explanation"
        if includes_any(value, ["retargeting", "remarketing"]):
            return "retargeting_explanation"
        if includes_any(value, ["conversion", "convert"]):
            return "conversion_explanation"
        if includes_any(value, [
            "process kya", "kaise kaam", "kaise work", "how does it work",
            "how do you work", "what is the process",
            # Generic "how do you actually do/handle/solve this" — the lead wants
            # RIVA to EXPLAIN her approach, not be deflected to "our team will tell".
            "how do you do", "how will you do", "how do you provide",
            "how will you provide", "how do you handle", "how will you handle",
            "how do you manage", "how will you manage", "how do you solve",
            "how will you solve", "how do you fix", "how will you fix",
            "how do you help", "how will you help", "how do you get me",
            "how will you get me", "what will you do", "what do you do exactly",
            "what exactly will you do", "how exactly", "kaise karte ho",
            "kaise karoge", "kaise kar", "kaise provide", "kaise solve",
            "kaise theek", "kaise sudharoge", "kaise banaoge", "kaise hota hai",
            "kaise laate", "kaise laoge", "kaise dilaoge", "kaise dilate",
            "aap kaise", "kya karoge", "kya karte ho",
        ]):
            return "service_process"
        if includes_any(value, ["kitna time", "kitne din", "how long", "how much time", "kab tak"]):
            return "delivery_timeline"
        if includes_any(value, ["human se", "person se", "team se", "manager se", "expert se", "speak to someone", "talk to someone", "talk to your team"]):
            return "human_callback"

    # 3. Fallbacks
    if is_lead_question(text, current_state):
        marketing_terms = [
            "marketing",
            "lead",
            "leads",
            "ads",
            "campaign",
            "website",
            "automation",
            "whatsapp",
            "crm",
            "calling",
            "social media",
            "content",
            "seo",
            "local seo",
            "google business profile",
            "performance marketing",
            "retargeting",
            "remarketing",
            "creative",
            "creatives",
            "analytics",
            "tracking",
            "funnel",
            "conversion",
            "branding",
            "email",
            "sms",
            "service",
            "business",
            "price",
            "pricing",
            "cost",
            "team",
        ]
        return "related_unknown" if includes_any(value, marketing_terms) else "unrelated_redirect"

    return ""


def _deep_merge_dict(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = deepcopy(base)
    for key, value in (override or {}).items():
        if (
            isinstance(value, dict)
            and isinstance(merged.get(key), dict)
        ):
            merged[key] = _deep_merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def bot1_repo_root() -> str:
    dirname = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(dirname, "..", "clients")):
        return os.path.abspath(os.path.join(dirname, ".."))
    return os.path.abspath(os.path.join(dirname, "..", ".."))


def bot1_brain_candidate_paths(client_id: str = "") -> List[str]:
    root = bot1_repo_root()
    candidates: List[str] = []
    configured = os.getenv("BOT1_BRAIN_CONFIG_PATH", "").strip()
    if configured:
        if os.path.isabs(configured):
            candidates.append(configured)
        else:
            candidates.append(os.path.join(root, configured))
        return candidates
    if client_id:
        candidates.append(os.path.join(root, "clients", client_id, "bot1_brain.json"))
    
    # Avoid fallback to client-specific config during general unit tests unless requested
    import sys
    is_unittest = "unittest" in sys.modules or "pytest" in sys.modules
    if not is_unittest:
        candidates.extend(
            [
                os.path.join(
                    root,
                    "clients",
                    "ranchi-digital-marketing-agency",
                    "bot1_brain.json",
                ),
                os.path.join(root, "config", "bot1_brain.json"),
            ]
        )
    return candidates


def load_bot1_brain(client_id: str = "") -> Dict[str, Any]:
    cache_key = f"{client_id}|{os.getenv('BOT1_BRAIN_CONFIG_PATH', '').strip()}"
    if cache_key in _BOT1_BRAIN_CACHE:
        return deepcopy(_BOT1_BRAIN_CACHE[cache_key])
    brain = deepcopy(BOT1_BRAIN_DEFAULT_CONFIG)
    for path in bot1_brain_candidate_paths(client_id):
        if not os.path.isfile(path):
            continue
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict):
                brain = _deep_merge_dict(brain, loaded)
            break
        except Exception:
            continue
    brain = enforce_strict_bot1_brain_config(brain)
    _BOT1_BRAIN_CACHE[cache_key] = deepcopy(brain)
    return brain


def _brain_text(brain: Dict[str, Any], key: str) -> str:
    value = brain.get(key, BOT1_BRAIN_DEFAULT_CONFIG.get(key, ""))
    if not isinstance(value, str):
        value = str(value or "")
    brand = str(brain.get("brand_name") or BOT1_BRAIN_DEFAULT_CONFIG["brand_name"])
    return value.replace("{brand_name}", brand).strip()


def _brain_service_categories(brain: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    categories = brain.get("service_categories", {})
    return categories if isinstance(categories, dict) else {}


def detect_bot1_brain_service_key(
    text: str,
    brain: Dict[str, Any],
    off_flow_intent: str = "",
) -> str:
    categories = _brain_service_categories(brain)
    mapped = BOT1_BRAIN_INTENT_SERVICE_MAP.get(off_flow_intent, "")
    if mapped and mapped in categories:
        return mapped
    value = compact_text(text)
    for key, config in categories.items():
        aliases = []
        if isinstance(config, dict):
            aliases = config.get("aliases", [])
        if isinstance(aliases, str):
            aliases = [aliases]
        if aliases and includes_any(value, [str(alias) for alias in aliases]):
            return key
    return ""


def bot1_brain_service_answer(
    brain: Dict[str, Any],
    service_key: str,
) -> str:
    config = _brain_service_categories(brain).get(service_key, {})
    if isinstance(config, dict):
        answer = str(config.get("answer") or "").strip()
        if answer:
            return answer.replace(
                "{brand_name}",
                str(brain.get("brand_name") or BOT1_BRAIN_DEFAULT_CONFIG["brand_name"]),
            )
    return ""


ENGLISH_BRAIN_REPLIES = {
    "who_are_you": "Hi, I'm RIVA, the A I voice assistant from Next In Wave. We're an A I sales and marketing agency, so we help businesses get more leads, follow up instantly, and close more sales. I'm just reaching out to see how we can help your business grow.",
    "company": "Hi, I'm RIVA, the A I voice assistant from Next In Wave. We're an A I sales and marketing agency, so we help businesses get more leads, follow up instantly, and close more sales. I'm just reaching out to see how we can help your business grow.",
    "where_from": "Hi, I'm RIVA, the A I voice assistant from Next In Wave. We're an A I sales and marketing agency, so we help businesses get more leads, follow up instantly, and close more sales. I'm just reaching out to see how we can help your business grow.",
    "services": "We use A I to get you more leads and turn them into sales. So that's lead generation with ads, instant A I calling for every new lead, automatic follow-up and closing, plus WhatsApp automation, websites, and online reviews. Basically everything to bring in customers and never let a lead go cold.",
    "why_call": "I'm just following up on the marketing enquiry you made with us. I'll keep it really short, I just wanted to understand what you're looking for so my team can help.",
    "lead_source": "Your number came through from your own enquiry about our marketing services. You'd shown interest, so I'm just following up on that.",
    "pricing": "It really depends on what you need, so I won't throw a random number at you. After a short talk, my team will share the right package for your business. Would that work for you?",
    "results_expectation": "I won't give you a false guarantee, that wouldn't be fair. Results depend on your budget, your offer, the market, and how well we follow up. After understanding your business, my team will share a realistic plan you can count on.",
    "whatsapp_details": "Of course, my team will send you all the details on WhatsApp right after this call, so you can go through everything comfortably.",
    "process_question": "It's pretty simple. First we understand exactly what you need, then my team suggests a plan, that could be ads, follow-up, or automation, whatever fits your business best.",
    "demo_question": "Absolutely, we can set up a quick demo for you. My team will walk you through how everything works and how we'd set it up for your business.",
    "timeline_setup_question": "It depends on what you need and how big the setup is, so it varies a little. After a short talk, my team will share a clear timeline so you know exactly what to expect.",
    "existing_agency": "That's totally fine, no problem at all. If you ever feel there's a gap in your leads or follow-up, my team is happy to give you an honest second opinion, no pressure.",
    "already_using": "That's great to hear, it means you already value growth. If there's ever a gap between the leads you get and the sales you actually close, my team can quickly review it and guide you. No pressure at all.",
    "trust_scam": "I completely understand the caution, it's a fair question. This is only a follow-up call from Next In Wave, I'll never ask for any payment or sensitive details on the phone. A senior person from my team simply guides you on the next call.",
    "talk_to_manager": "Of course, that's no problem at all. I'll note that down, and a senior manager from Next In Wave will connect with you on the callback to understand your custom needs. Would that work for you?",
    "budget_issue": "That's totally fine, we always work around the budget. Our plan stays flexible, so the team can suggest a suitable option that fits comfortably within what you have in mind. Nothing is fixed.",
    "competitor_comparison": "Fair question. Our real strength is proper targeting plus automation and a solid C R M, so the leads you get are never wasted and every one is followed up. On the callback my team can share a few real examples for you.",
    "data_privacy": "Great that you asked. Your contact came to us only through your own marketing enquiry, and I'm simply calling to follow up on that. Your data is never misused or shared, that's a promise.",
    "agency_experience": "Good question. My team works on leads, ads, websites and follow-up for local businesses every day, so we understand this work well. Whether it's the right fit for you is something we decide together in a short, honest talk.",
    "local_market": "Yes, absolutely. We tailor the plan to your city and your market, because every area works a little differently. My team will guide you based on exactly where you are.",
    "human_callback": "Absolutely, I'll arrange that for you. I'm noting it down now, and my team will call you back and guide you properly at a time that suits you. When would be a good time to reach you?",
    "delivery_timeline": "Absolutely, I'll arrange that for you. I'm noting it down now, and my team will call you back and guide you properly at a time that suits you. When would be a good time to reach you?",
    "ai_voice_concern": "I totally get that, and honestly I take it as a compliment that you noticed. I'm RIVA, Next In Wave's A I voice assistant, tuned to talk as naturally as possible. On the callback my team can show you the full setup in a quick demo, so you see how smooth it really feels.",
    "greeting": "Hello, this is Riva from Next In Wave.",
    "do_not_call_policy": "Understood. I'm noting your number for do-not-contact.",
    "angry_lead": "I'm really sorry if I caught you at a bad moment. I'll be very quick, just a couple of small things.",
    "proposal_question": "A custom proposal is shared after the team understands your requirement. Let's confirm the basics first.",
    "commercial_terms": "Commercial terms depend on the scope. The team will share clear details in a short consultation.",
    "out_of_scope": "I can help with your marketing requirement and related services.",
    "unrelated_redirect": "I can help with your marketing requirement and related services.",
}


def bot1_brain_reply(
    *,
    faq_intent: str = "",
    off_flow_intent: str = "",
    text: str = "",
    brain: Dict[str, Any],
    language: str = "",
) -> str:
    brand = _brain_text(brain, "brand_name")
    # English-primary: when the lead is speaking English, never fall through to a
    # Hindi brain policy. Trust the established lead language first; only fall back
    # to detecting from this turn when the caller did not pass one (detect_language
    # alone misreads short Hindi turns like "whatsapp pe details bhejo" as English).
    reply_language = language or detect_language(text)
    if reply_language == "english":
        english_reply = (
            ENGLISH_BRAIN_REPLIES.get(faq_intent)
            or ENGLISH_BRAIN_REPLIES.get(off_flow_intent)
        )
        if english_reply:
            return english_reply
    if faq_intent == "why_call":
        return _brain_text(brain, "call_purpose")
    if faq_intent == "where_from":
        return _brain_text(brain, "location_or_identity_answer")
    if faq_intent in {"company", "who_are_you"}:
        who_are_you = _brain_text(brain, "who_are_you_answer")
        if who_are_you:
            return who_are_you
        intro = _brain_text(brain, "company_intro")
        return intro if brand in intro else f"This is {brand}. {intro}".strip()
    if faq_intent == "services":
        return _brain_text(brain, "services_summary")
    if faq_intent == "pricing":
        return _brain_text(brain, "pricing_policy")
    if faq_intent == "whatsapp_details":
        return _brain_text(brain, "whatsapp_policy")
    if faq_intent == "greeting":
        return _brain_text(brain, "greeting_policy")
    if faq_intent == "lead_source":
        return _brain_text(brain, "lead_source_policy")
    if faq_intent == "process_question":
        return _brain_text(brain, "process_question")
    if faq_intent == "demo_question":
        return _brain_text(brain, "demo_question")
    if faq_intent == "timeline_setup_question":
        return _brain_text(brain, "timeline_setup_question")
    if faq_intent == "human_callback_faq":
        return _brain_text(brain, "human_callback_faq")
    if faq_intent == "data_privacy":
        return _brain_text(brain, "data_privacy")
    if faq_intent == "agency_experience":
        return _brain_text(brain, "agency_experience")
    if faq_intent == "local_market":
        return _brain_text(brain, "local_market")
    if faq_intent == "do_not_call_policy":
        return _brain_text(brain, "do_not_call_policy")

    if off_flow_intent == "results_expectation":
        return _brain_text(brain, "guarantee_policy")
    if off_flow_intent in {"human_callback", "delivery_timeline"}:
        return _brain_text(brain, "callback_policy")
    if off_flow_intent in {"out_of_scope", "unrelated_redirect"}:
        return _brain_text(brain, "unrelated_redirect")
    if off_flow_intent == "competitor_comparison":
        return _brain_text(brain, "competitor_policy")
    if off_flow_intent == "existing_agency":
        return _brain_text(brain, "existing_agency_policy")
    if off_flow_intent == "talk_to_manager":
        return _brain_text(brain, "talk_to_manager_policy")
    if off_flow_intent == "wrong_number":
        return _brain_text(brain, "wrong_number_policy")
    if off_flow_intent == "already_using":
        return _brain_text(brain, "already_using_policy")
    if off_flow_intent == "budget_issue":
        return _brain_text(brain, "budget_issue_policy")
    if off_flow_intent == "trust_scam":
        return _brain_text(brain, "trust_scam_policy")
    if off_flow_intent == "angry_lead":
        return _brain_text(brain, "angry_lead_policy")
    if off_flow_intent == "proposal_question":
        return "Custom proposal team requirement samajhne ke baad share kar degi. Pehle basic requirement confirm kar lete hain."
    if off_flow_intent == "commercial_terms":
        return "Commercial terms scope par depend karte hain. Team short consultation me clear details share kar degi."
    if off_flow_intent == "ai_voice_concern":
        return "AI voice natural conversation ke liye tune hoti hai. Final setup team demo me dikha degi."

    service_key = detect_bot1_brain_service_key(text, brain, off_flow_intent)
    if service_key and reply_language != "english":
        # The brain's service_categories answers are Hindi-only; never serve them
        # to an English lead. English leads fall through to the English fallback.
        answer = bot1_brain_service_answer(brain, service_key)
        if answer:
            return answer
    if off_flow_intent:
        if reply_language == "english":
            return ENGLISH_UNKNOWN_FALLBACK_REPLY
        return _brain_text(brain, "unknown_business_fallback")
    return ""


def faq_reply(intent: str, language: str = "hinglish") -> str:
    english_replies = {
        "why_call": (
            "You had enquired for marketing services, so this is a quick follow-up call. "
            "I'll keep it short and just confirm a few details so the team can guide you properly."
        ),
        "where_from": (
            "I'm calling from the Next In Wave team. "
            "We help businesses with leads, ads, automation and follow-up systems."
        ),
        "company": (
            "This is Next In Wave. "
            "You had shown interest in marketing or lead generation services."
        ),
        "services": (
            "We help businesses with digital ads, lead generation, CRM follow-up, AI calling, "
            "WhatsApp automation and websites. The right service depends on your business requirement."
        ),
        "whatsapp_details": (
            "Yes, the team can share the relevant details on WhatsApp. "
            "I'll just confirm your requirement first so they can send the right information."
        ),
        "pricing": (
            "Pricing depends on your business requirement, services needed and setup. "
            "The team can explain the right scope in a short consultation."
        ),
    }
    hinglish_replies = {
        "why_call": (
            "Aapne marketing services ke liye enquiry ki thi, isliye yeh quick follow-up call hai. "
            "Main short rakhungi aur bas kuch details confirm karungi, taaki team aapko properly guide kar sake."
        ),
        "where_from": (
            "Main Next In Wave team se call kar rahi hoon. "
            "Hum leads, ads, automation aur follow-up systems mein help karte hain."
        ),
        "company": (
            "Yeh Next In Wave hai. "
            "Aapne marketing ya lead generation services mein interest dikhaya tha."
        ),
        "services": (
            "Hum digital ads, lead generation, CRM follow-up, AI calling, WhatsApp automation "
            "aur websites mein help karte hain. Sahi service aapki business requirement par depend karti hai."
        ),
        "whatsapp_details": (
            "Haan, team relevant details WhatsApp par share kar sakti hai. "
            "Main pehle aapki requirement confirm kar leti hoon, taaki sahi information bheji ja sake."
        ),
        "pricing": (
            "Pricing aapki business requirement, required services aur setup par depend karti hai. "
            "Team short consultation mein sahi scope explain kar degi."
        ),
    }
    replies = english_replies if language == "english" else hinglish_replies
    return replies.get(intent, "")


def off_flow_question_reply(intent: str, language: str = "hinglish") -> str:
    english_replies = {
        "lead_generation_explanation": (
            "Lead generation helps attract relevant prospects and turn their interest into enquiries "
            "for your business."
        ),
        "ads_explanation": (
            "Ads help generate relevant enquiries for your business by reaching the right audience."
        ),
        "website_explanation": (
            "A website gives customers a clear place to understand your business and submit enquiries."
        ),
        "crm_followup_explanation": (
            "CRM helps organize leads, track their status, maintain follow-up reminders and call "
            "summaries, so serious leads are not missed."
        ),
        "whatsapp_automation_explanation": (
            "WhatsApp automation is used for missed-call follow-up, sharing details, demo confirmation "
            "and reminders, so leads receive timely updates."
        ),
        "automation_explanation": (
            "Automation helps respond to leads quickly, organize follow-ups and reduce missed enquiries."
        ),
        "ai_calling_explanation": (
            "AI calling can contact, qualify and follow up with leads while keeping the team updated."
        ),
        "website_chatbot_explanation": (
            "A website chatbot can answer common questions, capture enquiry details and help visitors "
            "take the next step."
        ),
        "social_media_explanation": (
            "Social media and content help improve online visibility, engagement and customer trust."
        ),
        "reputation_explanation": (
            "Online reviews and reputation management help build trust and improve how customers "
            "see your business."
        ),
        "results_expectation": (
            "Results depend on the business, market and campaign, so we do not promise a fixed guarantee. "
            "The team can explain a realistic scope."
        ),
        "service_process": (
            "The team first understands your requirement, then recommends a suitable marketing and "
            "follow-up setup."
        ),
        "delivery_timeline": (
            "The timeline depends on the services and setup required. "
            "The team can confirm the exact estimate during the callback."
        ),
        "human_callback": (
            "Certainly. A team member will connect with you. "
            "I will first confirm the basic requirement for them."
        ),
        "related_unknown": (
            "Iski exact information hamari team aapko callback par confirm karegi."
        ),
        "out_of_scope": (
            "I can help with your marketing enquiry and the related services."
        ),
    }
    hinglish_replies = {
        "lead_generation_explanation": (
            "Lead generation relevant prospects ko attract karke unke interest ko business enquiries "
            "mein convert karne mein help karta hai."
        ),
        "ads_explanation": (
            "Ads sahi audience tak pahunch kar aapke business ke liye relevant enquiries generate "
            "karne mein help karte hain."
        ),
        "website_explanation": (
            "Website par customers aapke business ko clearly samajh sakte hain aur enquiry submit "
            "kar sakte hain."
        ),
        "crm_followup_explanation": (
            "CRM leads ko organize karne, status track karne, follow-up reminders aur call summaries "
            "maintain karne mein help karta hai, taaki serious leads miss na ho."
        ),
        "whatsapp_automation_explanation": (
            "WhatsApp automation missed call follow-up, details sharing, demo confirmation aur reminders "
            "ke liye use hota hai, so lead ko timely update mil sake."
        ),
        "automation_explanation": (
            "Automation leads ko jaldi response dene, follow-up organize karne aur missed enquiries "
            "kam karne mein help karta hai."
        ),
        "ai_calling_explanation": (
            "AI calling leads ko contact, qualify aur follow-up kar sakti hai, aur team ko update "
            "rakhti hai."
        ),
        "website_chatbot_explanation": (
            "Website chatbot common questions ka answer de sakta hai, enquiry details capture kar "
            "sakta hai aur visitor ko next step lene mein help karta hai."
        ),
        "social_media_explanation": (
            "Social media aur content online visibility, engagement aur customer trust improve "
            "karne mein help karte hain."
        ),
        "reputation_explanation": (
            "Online reviews aur reputation management customer trust build karne aur business ki "
            "online image improve karne mein help karte hain."
        ),
        "results_expectation": (
            "Results business, market aur campaign par depend karte hain, isliye fixed guarantee "
            "commit nahi ki ja sakti. Team realistic scope explain kar degi."
        ),
        "service_process": (
            "Team pehle aapki requirement samajhti hai, phir suitable marketing aur follow-up setup "
            "suggest karti hai."
        ),
        "delivery_timeline": (
            "Timeline required services aur setup par depend karti hai. "
            "Team callback par exact estimate confirm kar degi."
        ),
        "human_callback": (
            "Bilkul, team member aapse connect karega. "
            "Main pehle unke liye basic requirement confirm kar leti hoon."
        ),
        "related_unknown": (
            "Iski exact information hamari team aapko callback par confirm karegi."
        ),
        "out_of_scope": (
            "Main aapki marketing enquiry aur related services mein help kar sakti hoon."
        ),
    }
    replies = english_replies if language == "english" else hinglish_replies
    return replies.get(intent, "")


def resume_question_after_faq(
    state: str,
    fields: Dict[str, Any],
    history: List[Dict[str, Any]],
) -> str:
    language = str(fields.get("lead_language") or "english")
    if state in {"opening_permission", "confirm_enquiry"}:
        if language == "english":
            return "Is this a good time to talk?"
        return "Kya abhi baat kar sakte hain?"
    return question_for(state, fields, history)


def should_block_fallback_capture(text: str) -> bool:
    return (
        has_garbled_text(text)
        or is_busy_lead(text)
        or is_resume_intent(text)
        or is_hold_intent(text)
        or is_not_interested(text)
        or is_do_not_contact(text)
        or is_time_only_or_noise(text)
        or bool(detect_question_only_intent(text))
        or bool(detect_faq_intent(text))
        or bool(detect_off_flow_question_intent(text))
    )


def detect_business_category(text: str) -> str:
    value = normalize(text)
    category_aliases = [
        (
            "interior designing",
            [
                r"\binteri(?:or|er|ar)\b",
                r"\binterior\s+design(?:ing|er)?\b",
                r"\binter(?:ior)?\s*design(?:ing|er)?\b",
                r"\binteriors?\b",
                r"\bhome\s+interior\b",
                r"\bmodular\s+kitchen\b",
                r"\barchitecture\s+interior\b",
                r"\bin\s+terior\b",
            ],
        ),
        (
            "marketing agency",
            [
                r"\bdigital\s+marketing\s+agency\b",
                r"\bmarketing\s+agency\b",
                r"\badvertising\s+agency\b",
                r"\bdigital\s+market(?:ing|er)?\b",
                r"\bonline\s+marketing\b",
                r"\bsocial\s+media\s+marketing\b",
                r"\bperformance\s+marketing\b",
            ],
        ),
        (
            "restaurant",
            [
                r"\brestaurant\b",
                r"\bcafe\b",
                r"\bfood\s+business\b",
                r"\bhotel\b",
                r"\bcloud\s+kitchen\b",
            ],
        ),
        (
            "salon",
            [
                r"\bsal(?:o|oo)n\b",
                r"\bbeauty\s+parlou?r\b",
                r"\bbeauty\s+salon\b",
                r"\bhair\s+salon\b",
            ],
        ),
        (
            "clinic",
            [
                r"\bclinic\b",
                r"\bdental\s+clinic\b",
                r"\bdoctor\s+clinic\b",
                r"\bhealthcare\s+clinic\b",
                r"\bhospital\b",
                r"\bdentist\b",
            ],
        ),
        (
            "real estate",
            [
                r"\breal\s+estate\b",
                r"\bproperty\s+business\b",
                r"\bbuilder\b",
                r"\bdeveloper\b",
            ],
        ),
        (
            "education",
            [
                r"\bcoaching\s+class(?:es)?\b",
                r"\btuition\s+class(?:es)?\b",
                r"\bschool\b",
                r"\binstitute\b",
                r"\bacademy\b",
                r"\btraining\s+cent(?:er|re)\b",
            ],
        ),
        (
            "gym",
            [
                r"\bgym\b",
                r"\bfitness\s+cent(?:er|re)\b",
                r"\byoga\s+studio\b",
            ],
        ),
        (
            "ecommerce",
            [
                r"\be[\s-]?commerce\b",
                r"\bonline\s+store\b",
                r"\bclothing\s+brand\b",
                r"\bboutique\b",
                r"\bfashion\s+brand\b",
            ],
        ),
        (
            "event decor",
            [
                r"\bevent\s+planner\b",
                r"\bdecor\s+business\b",
                r"\bdecoration\s+business\b",
                r"\bgifting\s+business\b",
            ],
        ),
        (
            "grocery store",
            [
                r"\bkirana\b",
                r"\bkiraana\b",
                r"\bgeneral\s+store\b",
                r"\bgrocery\b",
                r"\bprovision\s+store\b",
                r"\bration\s+(?:shop|store)\b",
            ],
        ),
        (
            "clothing store",
            [
                r"\bkapd[aeo]\b",
                r"\bkapdo?n?\b",
                r"\breadymade\b",
                r"\bgarments?\b",
                r"\bclothing\b",
                r"\bcloth(?:es)?\s+(?:shop|store|business|dukaan|dukan)\b",
                r"\bsaree\b",
                r"\bgarment\s+(?:shop|store)\b",
            ],
        ),
        (
            "pharmacy",
            [
                r"\bmedical\s+store\b",
                r"\bpharmacy\b",
                r"\bchemist\b",
                r"\bmedicine\s+(?:shop|store)\b",
                r"\bdawai\b",
                r"\bdawa\s+(?:shop|store)\b",
            ],
        ),
        (
            "education",
            [
                r"\bcoaching\b",
                r"\btuition\b",
                r"\btutorial\b",
                r"\bclasses\b",
                r"\bcoaching\s+institute\b",
            ],
        ),
        (
            "mobile shop",
            [
                r"\bmobile\s+(?:shop|store)\b",
                r"\belectronics?\s+(?:shop|store)\b",
                r"\brecharge\s+shop\b",
            ],
        ),
        (
            "jewellery store",
            [
                r"\bjewell?ery\b",
                r"\bjewell?er\b",
                r"\bsarafa\b",
                r"\bgold\s+shop\b",
            ],
        ),
        (
            "bakery",
            [
                r"\bbakery\b",
                r"\bsweet\s+shop\b",
                r"\bmithai\b",
                r"\bconfectionery\b",
            ],
        ),
        (
            "hardware store",
            [
                r"\bhardware\b",
                r"\bsanitary\b",
                r"\bpaint\s+(?:shop|store)\b",
            ],
        ),
        (
            "furniture store",
            [
                r"\bfurniture\b",
                r"\bsofa\b",
            ],
        ),
        (
            "auto garage",
            [
                r"\bgarage\b",
                r"\bworkshop\b",
                r"\bcar\s+repair\b",
                r"\bbike\s+repair\b",
                r"\bservice\s+cent(?:er|re)\b",
            ],
        ),
        (
            "shop",
            [
                r"\bdukaan\b",
                r"\bdukan\b",
            ],
        ),
    ]
    for category, patterns in category_aliases:
        if any(re.search(pattern, value) for pattern in patterns):
            return category
    return ""


def word_count(text: str) -> int:
    return len([word for word in compact_text(text).split() if word])


def is_weak_business_fallback(text: str) -> bool:
    value = compact_text(text)
    if not value:
        return True
    if is_non_answer_noise(text):
        return True
    if len(value) < 4:
        return True
    if "business" in value and word_count(value) <= 3:
        return True
    if includes_any(value, ["mera business", "my business", "business hai"]):
        return True
    if includes_any(
        value,
        [
            "inke bare",
            "inke baare",
            "iske bare",
            "iske baare",
            "jana hai",
            "jaanna hai",
            "pata nahi",
            "samajh nahi",
            "kuch aur",
            "kya keh rahe",
            "kya bol rahe",
            "aap batao",
            "aap boliye",
            "hello",
        ],
    ):
        return True
    if includes_any(value, ["uh", "umm", "à¤…", "à¤†"]) and word_count(value) <= 4:
        return True
    return False


def is_city_name(text: str) -> bool:
    return bool(detect_city(text)) and word_count(text) <= 3


def has_garbled_text(text: str) -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    mojibake_markers = ("\u00e0", "\u00c3", "\u00c2", "\u00a4", "\u00a5", "\ufffd")
    if sum(raw.count(marker) for marker in mojibake_markers) >= 2:
        return True
    if re.search(r"[\u0900-\u097f]", raw) and not detect_business_category(raw):
        return True
    # A single replacement character can occur inside an otherwise useful
    # real-time transcript. Preserve visible language/intent for local routing.
    if "\ufffd" in raw:
        visible = raw.replace("\ufffd", " ")
        if len(compact_text(visible).split()) < 3:
            return True
    if sum(1 for ch in raw if ch in {"à", "¤", "¥", "�"}) >= 2:
        return True
    if includes_any(value, ["garbled", "unclear transcript"]):
        return True
    return False


def is_clean_business_category_value(text: str) -> bool:
    raw = sanitize_user_text(text).strip(" .,!?:;-")
    value = compact_text(raw)
    if not value:
        return False
    if detect_business_category(raw):
        return True
    if has_garbled_text(raw):
        return False
    if re.search(r"[\u0900-\u097f]", raw):
        return False
    if "?" in raw or is_lead_question(raw, "business_understanding"):
        return False
    if is_city_name(raw):
        return False
    if word_count(raw) > 4:
        return False
    if len(value) > 35:
        return False
    forbidden_fragments = [
        "main",
        "mera",
        "meri",
        "business",
        "baat",
        "kar raha",
        "kar rahi",
        "kya",
        "kaise",
        "aap",
        "call",
        "help",
        "chahiye",
        "budget",
        "paisa",
        "kam hai",
        "mehnga",
        "mehenga",
        "expensive",
        "costly",
    ]
    if includes_any(value, forbidden_fragments):
        return False
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z &/-]{2,34}", raw):
        return False
    return True


def is_noisy_business_category_value(text: str) -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not raw:
        return True
    if has_garbled_text(raw):
        return True
    if word_count(raw) > 4:
        return True
    if len(value) > 35 and not detect_business_category(raw):
        return True
    if re.search(r"[\u0900-\u097f]", raw) and not detect_business_category(raw):
        return True
    if includes_any(
        value,
        ["main", "mera", "business", "baat", "kar raha", "kya", "kaise", "aap"],
    ) and not detect_business_category(raw):
        return True
    return False


def clean_business_category_answer(text: str) -> str:
    value = sanitize_user_text(text).strip(" .,!?:;-")
    prefix_patterns = [
        r"^(?:my|our)\s+business\s+(?:is|is\s+in|is\s+an?|is\s+into)\s+",
        r"^(?:i|we)\s+(?:run|own|have|operate|do)\s+(?:an?\s+)?",
        r"^(?:mera|meri|hamara|hamari|humara|humari)\s+business\s+",
        r"^(?:\u092e\u0947\u0930\u093e|\u092e\u0947\u0930\u0940|\u0939\u092e\u093e\u0930\u093e|\u0939\u092e\u093e\u0930\u0940)\s+business\s+",
    ]
    suffix_patterns = [
        r"\s+(?:ka|ki)\s+business\s+(?:hai|hain|h)$",
        r"\s+business\s+(?:hai|hain|h)$",
        r"\s+(?:ka|ki)\s+kaam\s+(?:hai|hain|karte hain|karta hoon|karti hoon)$",
        r"\s+(?:me|mein|\u092e\u0947\u0902|\u092e\u0947)\s+(?:hai|hain|h|\u0939\u0948|\u0939\u0948\u0902)$",
    ]
    for pattern in prefix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    for pattern in suffix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    return value or sanitize_user_text(text).strip()


def clean_city_answer(text: str) -> str:
    original = sanitize_user_text(text).strip(" .,!?:;-")
    value = original
    prefix_patterns = [
        r"^(?:my|our)\s+business\s+(?:is\s+)?(?:based|located)\s+(?:in|at)\s+",
        r"^(?:my|our)\s+business\s+(?:is\s+)?(?:in|at)\s+",
        r"^(?:i\s+am|i'm|we\s+are)\s+(?:based|located)\s+(?:in|at)\s+",
        r"^(?:i\s+am|i'm|we\s+are)\s+(?:in|at)\s+",
        r"^(?:it\s+is|this\s+is)\s+(?:based|located)\s+(?:in|at)\s+",
        r"^(?:mera|meri|hamara|hamari|humara|humari)\s+business\s+",
        r"^(?:\u092e\u0947\u0930\u093e|\u092e\u0947\u0930\u0940|\u0939\u092e\u093e\u0930\u093e|\u0939\u092e\u093e\u0930\u0940)\s+business\s+",
        r"^(?:my|our)\s+(?:office|shop|store)\s+(?:is\s+)?(?:based|located)?\s*(?:in|at)\s+",
        r"^(?:business|office|shop|store)\s+(?:is\s+)?(?:based|located)?\s*(?:in|at)\s+",
        r"^(?:business|office|shop|store)\s+",
    ]
    suffix_patterns = [
        r"\s+(?:mein|me|main)\s+(?:based|located)\s+(?:hai|hain|h)$",
        r"\s+(?:city|sheher|shahar)\s+(?:mein|me|main)\s+(?:hai|hain|h)$",
        r"\s+(?:mein|me|main|se)\s+(?:hai|hain|h)$",
        r"\s+(?:\u092e\u0947\u0902|\u092e\u0947)\s+(?:\u0939\u0948|\u0939\u0948\u0902)$",
        r"\s+(?:is\s+where\s+we\s+are\s+based|is\s+our\s+location)$",
    ]
    for pattern in prefix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    for pattern in suffix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    value = value.strip(" .,!?:;-")
    if not value:
        return original
    if re.fullmatch(r"[A-Za-z][A-Za-z0-9 .'-]*", value):
        return value.title()
    return value


def is_plausible_city_fallback(text: str) -> bool:
    value = compact_text(text)
    if not meaningful_text(text):
        return False
    if includes_any(
        value,
        ["not sure", "don't know", "do not know", "pata nahi", "malum nahi"],
    ):
        return False
    if word_count(value) > 8:
        return False
    if includes_any(
        value,
        [
            "business",
            "interior",
            "design",
            "designing",
            "designer",
            "salon",
            "clinic",
            "restaurant",
            "ads",
            "lead",
            "leads",
            "follow-up",
            "automation",
            "problem",
            "issue",
            "chahiye",
            "decision",
            "ma'am",
            "mam",
            "manufacturing",
            "manufacturer",
            "agency",
            "consulting",
            "marketing",
            "developer",
            "services",
            "service",
            "google",
            "facebook",
            "instagram",
            "youtube",
            "digital",
            "shop",
            "store",
        ],
    ):
        return False
    return True


def clean_timeline_answer(text: str) -> str:
    original = sanitize_user_text(text).strip(" .,!?:;-")
    value = original
    prefix_patterns = [
        r"^(?:i|we)\s+(?:want|would like|plan)\s+to\s+(?:start|begin)\s+",
        r"^(?:i|we)\s+can\s+(?:start|begin)\s+",
    ]
    suffix_patterns = [
        r"\s+(?:se|mein|me)\s+(?:start|shuru)\s+(?:karna|karenge|karna chahte|karna chahta|karna chahti)\s*(?:hai|hain|hoon)?$",
        r"\s+(?:we\s+can\s+start|i\s+can\s+start|to\s+start)$",
    ]
    for pattern in prefix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    for pattern in suffix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    return value.strip(" .,!?:;-") or original


def is_plausible_timeline_fallback(text: str) -> bool:
    candidate = clean_timeline_answer(text)
    value = compact_text(candidate)
    if not meaningful_text(candidate):
        return False
    if includes_any(
        value,
        [
            "ads",
            "automation",
            "follow-up",
            "lead",
            "leads",
            "chahiye",
            "problem",
            "issue",
            "decision",
            "team",
        ],
    ):
        return False
    if is_confusion_only(candidate, "urgency_timeline"):
        return False
    if includes_any(
        value,
        [
            "today",
            "kal",
            "tomorrow",
            "week",
            "din",
            "month",
            "mahine",
            "jaldi",
            "urgent",
            "abhi",
            "baad",
            "start",
            "shuru",
            "planning",
            "sochna",
            "soch",
            "thoda",
            "time",
            "baad mein",
            "quarter",
            "budget",
            "approval",
            "approve",
            "festival",
            "diwali",
            "season",
        ],
    ):
        return True
    return word_count(value) >= 2


def clean_callback_time_answer(text: str) -> str:
    original = sanitize_user_text(text).strip(" .,!?:;-")
    value = original
    prefix_patterns = [
        r"^(?:please\s+)?(?:call|contact)\s+me\s+(?:at\s+|on\s+|ko\s+|par\s+)?",
        r"^(?:you|your team|the team)\s+can\s+(?:call|contact|connect)\s+(?:me\s+)?(?:at\s+|on\s+|ko\s+|par\s+)?",
        r"^(?:aap|team|aapki team|apki team)\s+(?:mujhe\s+)?(?:call|contact|connect)\s+(?:kar lena|kar sakti hai|kar sakte hain|kare)\s+(?:at\s+|on\s+|ko\s+|par\s+)?",
    ]
    suffix_patterns = [
        r"\s+(?:ko|mein|me)\s+(?:call|contact|connect)\s+(?:kar lena|kar sakte hain|kar sakti hai|kare)$",
    ]
    for pattern in prefix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    for pattern in suffix_patterns:
        value = re.sub(pattern, "", value, flags=re.IGNORECASE).strip()
    return value.strip(" .,!?:;-") or original


def is_plausible_callback_time_fallback(text: str) -> bool:
    candidate = clean_callback_time_answer(text)
    value = compact_text(candidate)
    if not meaningful_text(candidate) or is_confusion_only(candidate, "callback_or_demo"):
        return False
    if value in {
        "yes",
        "haan",
        "han",
        "ji",
        "ok",
        "okay",
        "theek hai",
        "thik hai",
        "thank you",
        "thanks",
        "hello",
        "not sure",
        "pata nahi",
        "malum nahi",
    }:
        return False
    scheduling_terms = [
        "today",
        "tomorrow",
        "kal",
        "parso",
        "morning",
        "afternoon",
        "evening",
        "shaam",
        "dopahar",
        "raat",
        "week",
        "weekend",
        "month",
        "monday",
        "tuesday",
        "wednesday",
        "thursday",
        "friday",
        "saturday",
        "sunday",
        "somvar",
        "mangalvar",
        "budhvar",
        "guruwar",
        "shukrawar",
        "shanivar",
        "ravivar",
        "after",
        "baad",
        "pehle",
        "lunch",
        "office",
        "meeting",
        "free",
        "available",
        "convenient",
        "whenever",
        "any time",
        "anytime",
        "baje",
        "am",
        "pm",
    ]
    if includes_any(value, scheduling_terms):
        return True
    if re.search(r"\b\d{1,2}(?::[0-5]\d)?\b", value):
        return True
    return word_count(value) >= 2


def detect_city(text: str) -> str:
    value = normalize(text)
    # Multi-word names first so "navi mumbai" / "new delhi" win over "mumbai".
    cities = {
        "navi mumbai": "Navi Mumbai", "new delhi": "Delhi",
        "greater noida": "Greater Noida", "hubli dharwad": "Hubli",
        "ranchi": "Ranchi", "pune": "Pune", "mumbai": "Mumbai", "delhi": "Delhi",
        "bangalore": "Bangalore", "bengaluru": "Bengaluru", "hyderabad": "Hyderabad",
        "patna": "Patna", "kolkata": "Kolkata", "jaipur": "Jaipur",
        "lucknow": "Lucknow", "nagpur": "Nagpur", "nasik": "Nasik",
        "nashik": "Nasik", "jamshedpur": "Jamshedpur", "chennai": "Chennai",
        "ahmedabad": "Ahmedabad", "surat": "Surat", "indore": "Indore",
        "bhopal": "Bhopal", "kanpur": "Kanpur", "vadodara": "Vadodara",
        "baroda": "Vadodara", "rajkot": "Rajkot", "coimbatore": "Coimbatore",
        "kochi": "Kochi", "cochin": "Kochi", "visakhapatnam": "Visakhapatnam",
        "vizag": "Visakhapatnam", "vijayawada": "Vijayawada", "thane": "Thane",
        "faridabad": "Faridabad", "ghaziabad": "Ghaziabad", "ludhiana": "Ludhiana",
        "agra": "Agra", "varanasi": "Varanasi", "banaras": "Varanasi",
        "meerut": "Meerut", "amritsar": "Amritsar", "prayagraj": "Prayagraj",
        "allahabad": "Prayagraj", "raipur": "Raipur", "jodhpur": "Jodhpur",
        "gwalior": "Gwalior", "dhanbad": "Dhanbad", "bareilly": "Bareilly",
        "aligarh": "Aligarh", "moradabad": "Moradabad", "mysore": "Mysuru",
        "mysuru": "Mysuru", "gurgaon": "Gurugram", "gurugram": "Gurugram",
        "noida": "Noida", "chandigarh": "Chandigarh", "guwahati": "Guwahati",
        "bhubaneswar": "Bhubaneswar", "cuttack": "Cuttack", "siliguri": "Siliguri",
        "dehradun": "Dehradun", "udaipur": "Udaipur", "ajmer": "Ajmer",
        "kota": "Kota", "bhilai": "Bhilai", "jalandhar": "Jalandhar",
        "madurai": "Madurai", "salem": "Salem", "trichy": "Tiruchirappalli",
        "tiruchirappalli": "Tiruchirappalli", "warangal": "Warangal",
        "guntur": "Guntur", "nellore": "Nellore", "belgaum": "Belgaum",
        "mangalore": "Mangalore", "mangaluru": "Mangalore", "hubli": "Hubli",
        "solapur": "Solapur", "aurangabad": "Aurangabad", "kolhapur": "Kolhapur",
        "sangli": "Sangli", "amravati": "Amravati", "nanded": "Nanded",
        "akola": "Akola", "latur": "Latur", "goa": "Goa", "panaji": "Panaji",
        "shimla": "Shimla", "jammu": "Jammu", "srinagar": "Srinagar",
        "thiruvananthapuram": "Thiruvananthapuram", "trivandrum": "Thiruvananthapuram",
        "kozhikode": "Kozhikode", "calicut": "Kozhikode", "thrissur": "Thrissur",
        "tirupati": "Tirupati", "tirupur": "Tirupur", "erode": "Erode",
        "durgapur": "Durgapur", "asansol": "Asansol", "rourkela": "Rourkela",
        "bokaro": "Bokaro", "muzaffarpur": "Muzaffarpur", "gaya": "Gaya",
        "bhagalpur": "Bhagalpur", "gorakhpur": "Gorakhpur", "jhansi": "Jhansi",
        "saharanpur": "Saharanpur", "panipat": "Panipat", "rohtak": "Rohtak",
        "hisar": "Hisar", "karnal": "Karnal", "ambala": "Ambala",
        "patiala": "Patiala", "bathinda": "Bathinda", "bikaner": "Bikaner",
        "bareli": "Bareilly",
    }
    for city, normalized_city in cities.items():
        if re.search(r"\b" + re.escape(city) + r"\b", value):
            return normalized_city
    return ""


NON_CITY_FALLBACK_WORDS = {
    "mahine", "mahina", "month", "months", "week", "hafte", "din", "saal",
    "customer", "customers", "grahak", "leads", "lead", "sales", "patient",
    "patients", "students", "student", "clients", "client", "business",
    "kaam", "dukan", "dukaan", "shop", "store", "koi", "kuch", "nahi",
    "haan", "ads", "marketing", "online", "website", "growth", "more",
    "zyada", "this", "here", "there", "abhi", "jaldi", "yes", "okay",
    "manual", "everything", "nothing", "kabhi", "jyada", "thoda", "bahut",
    "owner", "myself", "khud", "team", "people", "log",
}


def detect_lead_process(text: str, current_state: str) -> str:
    if is_real_question_or_interruption(text, current_state):
        return ""
    value = normalize(text)
    if "whatsapp" in value or "website" in value:
        if includes_any(value, ["send", "share", "bhej", "detail", "details", "message", "bata do", "par bhej", "kardo", "kar do"]):
            return ""
    if current_state in {"current_lead_process", "current_process"} and includes_any(
        value, ["nahi", "none", "kuch nahi", "abhi nahi"]
    ):
        return "no_current_marketing"
    if includes_any(
        value,
        [
            "instagram",
            "facebook",
            "meta",
            "google",
            "referral",
            "walk",
            "organic",
            "telecaller",
            "sales team",
            "manual",
            "manually",
            "khud",
            "follow-up",
            "crm",
        ],
    ):
        if includes_any(value, ["manual", "manually", "khud"]):
            return "manual"
        return sanitize_user_text(text)
    # Only capture "ads" or "website" as lead process when explicitly in current_process state
    if current_state in {"current_lead_process", "current_process"}:
        if includes_any(value, ["ads", "website", "whatsapp"]):
            if includes_any(value, ["manual", "manually", "khud"]):
                return "manual"
            return sanitize_user_text(text)
    return ""


def detect_pain_points(text: str, current_state: str) -> List[str]:
    value = normalize(text)
    points: List[str] = []
    explicit_pain = current_state == "pain_points" or includes_any(
        value,
        [
            "problem",
            "issue",
            "main issue",
            "dikkat",
            "slow",
            "kam",
            "cold",
            "quality",
            "fake",
            "convert",
        ],
    )
    if not explicit_pain:
        return points

    lead_terms = ["lead", "leads", "enquiry", "enquiries", "inquiry"]
    follow_terms = ["follow-up", "callback", "call back", "convert"]
    both_terms = [
        "both",
        "dono",
        "dono hi",
        "dono mein",
        "leads aur follow-up",
        "leads and follow-up",
    ]
    has_lead = includes_any(value, lead_terms)
    has_follow = includes_any(value, follow_terms)

    if (has_lead and has_follow) or includes_any(value, ["leads and follow-up", "lead and follow up"]):
        points.extend(["leads", "follow_up"])
    elif current_state == "pain_points" and includes_any(value, both_terms):
        points.extend(["leads", "follow_up"])
    else:
        if has_lead:
            points.append("leads")
        if has_follow:
            points.append("follow_up")
    if includes_any(value, ["slow", "late", "cold"]):
        points.append("follow_up")
    if includes_any(value, ["conversion", "convert"]):
        points.append("conversion")
    # The question itself offers "not enough of them turning into customers" —
    # leads echo that wording back, so recognise our own option as the answer.
    if includes_any(value, [
        "turning into", "turn into", "not converting", "don't become",
        "not enough", "aage nahi badhti", "baat aage nahi", "kaam nahi banta",
    ]) and current_state == "pain_points":
        points.append("conversion")
    # "All of them are a problem" — the lead picked every option we offered.
    if includes_any(value, [
        "all of them", "all three", "all these", "all are", "everything",
        "sab kuch", "sabhi", "saari", "sari problem", "sab problem",
        "teeno", "tino", "sab hi",
        "सब कुछ", "सभी", "सारी", "तीनों", "सब", "पूरा",
    ]) and current_state == "pain_points":
        points.extend(["leads", "follow_up", "conversion"])
    if includes_any(value, ["quality", "fake", "bad"]):
        points.append("leads")
    if includes_any(value, both_terms) and has_lead:
        points.extend(["leads", "follow_up"])
    return sorted(set(points))


def detect_service_interest(text: str, current_state: str) -> List[str]:
    value = normalize(text)
    services: List[str] = []
    explicit_need = current_state in {"service_interest", "need_discovery"} or includes_any(
        value, ["chahiye", "need", "help", "karwana", "start", "looking for"]
    )
    if explicit_need and includes_any(
        value,
        ["full marketing management", "full marketing", "complete marketing"],
    ):
        services.append("full marketing management")
    if explicit_need and includes_any(
        value,
        ["appointment booking", "appointments", "booking chahiye", "bookings",
         "table booking", "table bookings", "reservation", "reservations",
         "more bookings", "seats", "appointment", "zyada booking"],
    ):
        services.append("appointment booking")
    if explicit_need and includes_token_or_phrase(
        value, ["ads", "advertising", "meta", "google"]
    ):
        services.append("ads")
    # "dono" = both ads + automation, but only when NOT used in a problem/issue context
    if explicit_need and includes_any(value, ["dono", "dono mein", "both"]) and not includes_any(value, ["issue", "problem", "dikkat", "pareshani"]):
        services.extend(["ads", "automation"])
    if explicit_need and includes_token_or_phrase(
        value,
        ["lead generation", "more leads", "zyada leads", "leads", "lead",
         "customers", "customer", "more customers", "zyada customer",
         "zyada customers", "naye customer", "new customers", "patients",
         "more patients", "zyada patient", "clients", "more clients",
         "sales", "more sales", "zyada sales", "enquiries", "enquiry",
         "inquiries", "inquiry", "students", "more students", "zyada student",
         "members", "orders", "more orders", "grahak", "zyada grahak",
         "footfall", "walk ins", "walkins", "walk in", "business badhana", "growth",
         "admissions", "admission", "revenue", "grow", "grow my business",
         "more business", "more revenue", "more sales chahiye", "income"],
    ):
        services.append("lead_generation")
    if (
        explicit_need
        and includes_token_or_phrase(
            value, ["follow-up", "follow up", "calling", "telecaller"]
        )
        and not includes_any(value, ["ai calling", "ai call"])
    ):
        services.append("follow_up")
    if "website" in value:
        services.append("website")
    if includes_any(value, ["social", "content", "reels", "post"]):
        services.append("social_media_content")
    is_wa_details_request = "whatsapp" in value and includes_any(value, ["send", "share", "details", "detail", "message", "bhej", "bata do", "information"])
    if not is_wa_details_request:
        if includes_any(value, ["automation", "crm", "ai calling", "whatsapp", "whatsapp automation", "whatsapp follow-up"]):
            services.append("automation")
    # Lenient fallback: phone STT often garbles "full marketing management" down
    # to a bare "marketing". If the lead is clearly answering the need question
    # and nothing more specific matched, treat it as full marketing management
    # instead of looping "Sorry, clear nahi hua".
    if explicit_need and not services and "marketing" in value:
        services.append("full marketing management")
    return sorted(set(services))


def is_incomplete_pending_answer(text: str, current_state: str) -> bool:
    value = compact_text(text)
    if not value or is_live_fragment(text, current_state):
        return True
    # At volume_urgency a number (bare, range, or per-day) is a complete answer.
    if current_state == "volume_urgency" and re.search(r"\d", value):
        return False
    if current_state not in {
        "business_understanding",
        "need_discovery",
        "current_process",
        "pain_points",
        "volume_urgency",
    }:
        return False
    if value in {
        "mujhe", "hume", "hum", "yes", "haan", "han", "ha", "wo", "actually",
        "full marketing", "content", "ads", "whatsapp", "ai calling",
        "lead generation",
    }:
        return True
    return len(value.split()) == 1 and not has_lead_volume_context(text)


def leading_answer_segment(text: str, current_state: str) -> Tuple[str, bool]:
    """Return the answer portion before a caller switches into a question."""
    answer_parts: List[str] = []
    for part in re.split(r"[,;.!?]+", sanitize_user_text(text)):
        candidate = part.strip()
        if not candidate:
            continue
        if is_real_question_or_interruption(candidate, current_state):
            return " ".join(answer_parts).strip(), True
        answer_parts.append(candidate)
    return " ".join(answer_parts).strip(), False


def is_answer_to_pending_question(text: str, current_state: str) -> bool:
    answer_text, has_real_question = leading_answer_segment(text, current_state)
    value = normalize(answer_text)
    if current_state == "business_understanding":
        return bool(detect_business_category(answer_text) or detect_city(answer_text))
    if is_incomplete_pending_answer(answer_text, current_state):
        return False

    answer_markers = [
        "chahiye", "chaiye", "need", "requirement", "interested in", "want",
        "looking for", "wahi", "yes", "haan", "han", "ha", "correct",
    ]
    has_answer_marker = any(
        term in value if " " in term else bool(re.search(r"\b" + re.escape(term) + r"\b", value))
        for term in answer_markers
    )
    if current_state == "need_discovery":
        services = detect_service_interest(answer_text, current_state)
        return bool(services) and (has_answer_marker or not has_real_question)
    if current_state in {"current_process", "current_lead_process"}:
        process_fields = detect_current_process_fields(answer_text)
        lead_process = detect_lead_process(answer_text, current_state)
        return bool(process_fields or lead_process) and (
            has_answer_marker or not has_real_question or answer_text != sanitize_user_text(text)
        )
    if current_state == "volume_urgency":
        return bool(
            detect_monthly_lead_volume(answer_text, current_state)
            or detect_urgency(answer_text, current_state)
        ) and (not has_real_question or answer_text != sanitize_user_text(text))
    if current_state == "pain_points":
        return bool(detect_pain_points(answer_text, current_state)) and (
            not has_real_question or answer_text != sanitize_user_text(text)
        )
    if current_state == "decision_readiness":
        decision_terms = [
            "yes", "haan", "han", "ha", "owner", "myself", "main", "mai",
            "i decide", "decision maker", "partner", "manager", "nahi", "not me",
        ]
        return bool(detect_decision_readiness_fields(answer_text)) and includes_token_or_phrase(
            value, decision_terms
        ) and (
            not has_real_question or answer_text != sanitize_user_text(text)
        )
    if current_state == "scheduling":
        return bool(detect_callback_time(answer_text, current_state)) and (
            not has_real_question or answer_text != sanitize_user_text(text)
        )
    return False


def pending_answer_segment(text: str, current_state: str) -> str:
    if not is_answer_to_pending_question(text, current_state):
        return text
    answer_text, _ = leading_answer_segment(text, current_state)
    return answer_text or text


def detect_urgency(text: str, current_state: str) -> str:
    value = normalize(text)
    raw = repair_devanagari_mojibake(text).lower()
    explicit_start = current_state == "volume_urgency" or includes_any(
        value,
        [
            "start",
            "shuru",
            "karna hai",
            "urgent",
            "jaldi",
            "week",
            "month",
            "mahine",
            "days",
            "din",
            "as soon as possible",
        ],
    )
    if not explicit_start:
        return ""
    duration_range_match = re.search(
        r"\b(\d{1,3})\s*(?:to|se|-)\s*(\d{1,3})\s*(din|day|days)\b",
        value,
    )
    if duration_range_match:
        return f"{duration_range_match.group(1)}-{duration_range_match.group(2)} days"
    duration_match = re.search(
        r"\b(\d{1,3})\s*(din|day|days|week|weeks|mahine|month|months)\b",
        value,
    )
    if duration_match:
        amount = int(duration_match.group(1))
        unit = duration_match.group(2)
        if unit in {"din", "day", "days"}:
            if amount <= 7:
                return "this_week"
            if amount <= 15:
                return "within_15_days"
            if amount <= 31:
                return "this_month"
            return "later"
        if unit in {"week", "weeks"}:
            if amount <= 1:
                return "this_week"
            if amount <= 2:
                return "within_15_days"
            if amount <= 4:
                return "this_month"
            return "later"
        if unit in {"mahine", "month", "months"}:
            return "this_month" if amount <= 1 else "later"
    if includes_any(
        value,
        [
            "15 din",
            "15 days",
            "15 day",
            "next 15 days",
            "within 15 days",
            "agle 15 din",
            "aane wale 15 din",
            "2 week",
            "2 weeks",
            "two weeks",
        ],
    ):
        return "within_15_days"
    if includes_any(
        value,
        [
            "today",
            "abhi",
            "jaldi",
            "urgent",
            "this week",
            "next week",
            "agle week",
            "week",
            "kal",
            "parso",
            "tomorrow",
            "day after tomorrow",
            "as soon as possible",
            "asap",
            "a s a p",
            "immediately",
            "right away",
            "right now",
            "instantly",
            "soon",
            "turant",
            "fatafat",
            "jaldi se jaldi",
            "jitna jaldi",
            "abhi se",
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        ],
    ):
        return "this_week"
    if includes_any(value, ["next month", "agle mahine", "agle month"]) or re.search(
        r"\u0905\u0917\u0932[\u0947\u0947]\s+\u092e\u093e\u0939(?:\s*\u0938\u0947)?",
        raw,
    ):
        return "later"
    if includes_any(value, ["month", "mahine"]):
        return "this_month"
    if includes_any(value, ["later", "baad"]):
        return "later"
    if includes_any(value, ["quarter", "diwali", "festival"]):
        return "later"
    if includes_any(value, ["budget approved", "budget approval", "when budget", "planning", "soch", "decide"]):
        return "planning_stage"
    return ""


def detect_decision_maker(text: str, current_state: str) -> str:
    value = normalize(text)
    explicit_decision = current_state == "decision_readiness" or includes_any(
        value,
        [
            "decision",
            "owner",
            "partner",
            "final",
            "main leta",
            "main hi",
            "main bataunga",
            "main hi bataunga",
            "main decide",
            "mai leta",
            "mai hi",
            "mai bataunga",
            "mai hi bataunga",
            "owner hoon",
            "final main",
            "i decide",
            "i will tell",
        ],
    )
    if not explicit_decision:
        return ""
    if includes_any(
        value,
        [
            "nahi",
            "nahin",
            "no",
            "not me",
            "decision nahi",
            "nahi leta",
            "main nahi",
            "mai nahi",
            "boss",
            "manager",
            "partner se",
            "owner se",
        ],
    ):
        return "decision_maker_unavailable"
    if includes_any(
        value,
        [
            "yes",
            "haan",
            "han",
            "ha",
            "ji",
            "ji haan",
            "ji han",
            "right",
            "ok",
            "okay",
            "theek hai",
            "thik hai",
            "main",
            "i am",
            "i decide",
            "owner",
            "owner hoon",
            "partner",
            "final",
            "leta hoon",
            "main hi leta hoon",
            "main leta hoon",
            "main bataunga",
            "main hi bataunga",
            "mai hi",
            "mai bataunga",
            "mai hi bataunga",
            "i will tell",
        ],
    ):
        return "decision_maker"
    return ""


def decision_response_is_ambiguous(text: str) -> bool:
    value = normalize(text)
    self_decides = includes_any(
        value,
        [
            "main hi decision", "main hi final", "main decision leta", "main final", "main decide",
            "mai hi decision", "mai decision leta", "i decide", "i make the decision",
            "i am the decision maker", "i take the final call",
        ],
    )
    someone_else_decides = includes_any(
        value,
        [
            "partner decide", "partner handle", "partner se", "manager decide",
            "manager handle", "boss decide", "boss handle", "owner decide",
            "not me", "main nahi", "mai nahi",
        ],
    )
    return self_decides and someone_else_decides


def decision_status_from_response(text: str) -> str:
    if decision_response_is_ambiguous(text):
        return ""
    value = normalize(text)
    if includes_any(
        value,
        [
            "partner decide", "partner handles", "partner handle", "manager decide",
            "manager handles", "manager handle", "boss decides", "boss decide",
            "not me", "main nahi", "mai nahi", "i do not decide", "i dont decide",
        ],
    ):
        return "decision_maker_unavailable"
    if includes_any(
        value,
        [
            "main hi decision", "main hi final", "main decision leta", "main final", "main decide",
            "mai hi decision", "mai decision leta", "i decide", "i make the decision",
            "i am the decision maker", "i take the final call", "main owner hu",
            "main owner hoon", "owner hu", "owner hoon",
        ],
    ):
        return "decision_maker"
    return ""


def suspicious_monthly_lead_volume(text: str) -> str:
    """Return a comma-form number that needs confirmation before handoff capture."""
    if not has_lead_volume_context(text):
        return ""
    value = normalize_transcript_for_intent(text)
    if includes_any(value, ["k leads", "thousand", "hazar", "hazaar", "lakh", "lac"]):
        return ""
    match = re.search(r"\b\d{1,3}(?:,\d{3})+\b", sanitize_user_text(text))
    return match.group(0) if match else ""


def volume_scale_confirmation_reply(volume: str, english: bool = False) -> str:
    if english:
        return f"Did you mean around {volume} leads, or closer to 50-60 leads?"
    return (
        f"Aap around {volume} leads bol rahe hain, ya 50-60 leads ke around?"
    )


def detect_monthly_lead_volume(text: str, current_state: str = "") -> str:
    value = normalize(text)
    at_volume = current_state == "volume_urgency"
    if not at_volume and is_time_only_or_noise(text):
        return ""
    # At volume_urgency a bare number / range IS the answer, so don't require a
    # volume keyword there; elsewhere keep requiring context to avoid stray digits.
    if not at_volume and not has_lead_volume_context(text):
        return ""
    if not at_volume and suspicious_monthly_lead_volume(text):
        return ""
    # Per-day / per-week phrasing ("din me 10-12", "roz ka 10", "hafte me 50").
    has_day = bool(re.search(r"\b(roz|din|daily|pratidin|prati din)\b", value))
    has_week = bool(re.search(r"\b(hafte|hafte|week|weekly|saptah)\b", value))
    nums = re.findall(r"\d+", value)
    if (has_day or has_week) and nums:
        unit_word = "din" if has_day else "hafte"
        rng = f"{nums[0]}-{nums[1]}" if len(nums) >= 2 else nums[0]
        return f"{rng} per {unit_word}"
    # Hindi number words ("das bees" = 10-20) when a number is the expected answer.
    if at_volume and not nums:
        hindi_nums = {"das": 10, "dus": 10, "pandrah": 15, "bees": 20, "bis": 20,
                      "pachees": 25, "pachis": 25, "tees": 30, "chalis": 40,
                      "pachas": 50, "pachaas": 50, "sattar": 70, "assi": 80,
                      "nabbe": 90, "sau": 100}
        found = [hindi_nums[w] for w in re.findall(r"[a-z]+", value) if w in hindi_nums]
        if found:
            if len(found) >= 2:
                return f"{found[0]}-{found[1]} leads"
            return f"{found[0]} leads"
    # English number words ("around fifty", "twenty to thirty") at volume_urgency.
    if at_volume and not nums:
        eng_nums = {"two": 2, "three": 3, "four": 4,
                    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
                    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
                    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
                    "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
                    "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
                    "eighty": 80, "ninety": 90, "hundred": 100, "dozen": 12}
        ef = [eng_nums[w] for w in re.findall(r"[a-z]+", value) if w in eng_nums]
        if ef:
            if len(ef) >= 2:
                return f"{ef[0]}-{ef[1]} leads"
            return f"{ef[0]} leads"
    scaled_match = re.search(
        r"\b(\d+(?:\.\d+)?)\s*(k|thousand|hazar|hazaar|lakh|lac)\s*(?:leads?|enquir(?:y|ies))?\b",
        value,
    )
    if scaled_match:
        scale = scaled_match.group(2)
        scale = {"thousand": "k", "hazar": "k", "hazaar": "k", "lac": "lakh"}.get(scale, scale)
        return f"{scaled_match.group(1)}{scale} leads"
    range_match = re.search(r"\b(\d+)\s*(?:se|to|-)\s*(\d+)\b", value)
    if range_match:
        return f"{range_match.group(1)}-{range_match.group(2)} leads"
    if at_volume:
        # Spoken ranges often arrive with no connector at all — "30 40 leads",
        # "चालीस पचास" (normalized to "40 50"). Two ascending numbers = a range.
        pair = re.search(r"\b(\d{1,4})\s+(\d{1,4})\b", value)
        if pair and int(pair.group(2)) > int(pair.group(1)):
            return f"{pair.group(1)}-{pair.group(2)} leads"
    match = re.search(r"\b(\d+)\b", value)
    if match:
        return f"{match.group(1)} leads"
    if includes_any(value, ["hundred", "thousand", "no leads", "zero", "zero leads", "none", "very few", "no lead", "nahi aati"]):
        return value
    return ""


def detect_current_process_fields(text: str) -> Dict[str, str]:
    value = normalize(text)
    res = {}
    
    ads_yes = ["run ads", "ads run", "ads chalate", "ads chalata", "ads chalta", "ads chal", "running ads", "campaign active", "yes running", "chal raha hai", "chalate hain", "chalate hai"]
    ads_no = ["don't run", "don't have", "no ads", "never run", "ads nahi", "nahi chalate", "ads closed"]
    
    tele_yes = ["telecaller", "salesperson", "caller", "sales team", "calling team", "tele callers", "employ", "hai telecaller", "telecaller hai", "caller hai", "salesman"]
    tele_no = ["no telecaller", "telecaller nahi", "no salesperson", "no caller", "telecaller nahi hai", "khud", "hud", "self"]
    
    if includes_any(value, ads_yes):
        res["already_running_ads"] = "yes"
    elif includes_any(value, ads_no):
        res["already_running_ads"] = "no"
        
    if includes_any(value, tele_yes):
        res["salesperson_present"] = "yes"
    elif includes_any(value, tele_no):
        res["salesperson_present"] = "no"
        
    return res


def detect_decision_readiness_fields(text: str) -> Dict[str, str]:
    value = normalize(text)
    res = {}

    explicit_status = decision_status_from_response(text)
    if explicit_status:
        res["decision_maker_status"] = explicit_status
        res["include_other_person"] = "yes" if explicit_status == "decision_maker_unavailable" else "no"
        return res
    if decision_response_is_ambiguous(text):
        return res
    
    dm_yes = ["yes", "yeah", "yep", "yup", "haan", "han", "ha", "ji", "owner",
              "boss", "myself", "i make", "me only", "decide", "decision maker",
              "owner hoon", "main hi", "mai hi", "main hoon", "mai hoon",
              "me", "i am", "im", "i'm", "its me", "it's me", "thats me",
              "that's me", "correct", "i do", "malik", "maalik", "main hu",
              "mai hu", "mai khud", "main khud", "haan ji", "bilkul main",
              "मैं ही", "मैं खुद",
              "मालिक", "मैं हूं",
              "हाँ मैं", "मैं ही हूं"]
    dm_no = ["no", "nahi", "nahin", "manager", "director", "boss decides", "not me", "partner decides", "partner hi decide"]

    is_negated = includes_any(value, ["nahi", "nahin", "nhi", "not ", "nope"])
    if not is_negated and includes_token_or_phrase(value, dm_yes):
        res["decision_maker_status"] = "decision_maker"
    elif includes_token_or_phrase(value, dm_no):
        res["decision_maker_status"] = "decision_maker_unavailable"
    elif includes_token_or_phrase(value, ["partner", "पार्टनर"]):
        # The question itself offers "bring a partner along too" — a bare
        # "partner" / "I have a partner, we'll discuss" means YES, book the
        # demo with the partner included; it is not a refusal to decide.
        res["decision_maker_status"] = "decision_maker"
        res["include_other_person"] = "yes"
        return res
        
    inc_yes = ["include", "partner", "wife", "husband", "manager", "boss", "other person", "someone else", "co-owner", "director", "unko bhi", "unhe bhi", "unko", "unhe"]
    inc_no = ["no", "only me", "no one", "single", "kisi aur ko nahi", "nahi chahiye", "kisi aur"]
    
    if includes_token_or_phrase(value, inc_yes):
        res["include_other_person"] = "yes"
    elif includes_token_or_phrase(value, inc_no):
        res["include_other_person"] = "no"
        
    if res.get("decision_maker_status") == "decision_maker" and "include_other_person" not in res:
        if not includes_any(value, ["partner", "wife", "husband", "boss", "director"]):
            res["include_other_person"] = "no"
            
    return res


def detect_demo_consultation_interest(text: str) -> str:
    value = normalize(text)
    if "not sure" in value:
        return ""
    if includes_any(value, ["not interested", "no demo", "no consultation", "no", "nahi"]):
        return "no"
    if includes_any(value, ["yes", "haan", "ji", "sure", "interested", "demo", "consultation", "quick demo", "milna hai", "connect"]):
        return "yes"
    return ""


def is_repeat_intent(text: str) -> bool:
    # A COMPLAINT about repetition ("why do you repeat the question again and
    # again?") contains the word "repeat" but is the opposite of a repeat
    # request — repeating the question verbatim there enrages the caller.
    if is_already_asked_complaint(text):
        return False
    raw = repair_devanagari_mojibake(text).lower()
    norm = normalize(text)
    repeat_terms = [
        "repeat", "didn't hear", "please repeat", "kya bola", "dobara bolo",
        "kya bol rahe", "kya bol raha", "question repeat", "question dobara",
        "samajh nahi aaya", "samajh nahi aya", "samajh nahi aa raha",
        "pichla question", "previous question", "pichla sawal", "pucha hi nahi",
        "ask again", "dobara", "ek baar fir", "ek baar phir", "say again", "pardon",
        "aapne abhi kya pucha", "aapne kya pucha", "mujhe samjha nahi",
        # audio / connection issues -> just re-deliver the question
        "louder", "speak louder", "talk louder", "speak up", "speak loud",
        "bolo zor se", "zor se bolo", "thodi zor se", "awaaz", "aawaz",
        "voice low", "low voice", "voice is low", "cant hear", "can't hear",
        "cannot hear", "not audible", "no sound", "sound nahi", "hear you",
        "are you there", "you there", "anyone there", "no one", "hello hello",
        "kuch sunai", "sunai nahi", "thik se nahi", "break ho raha",
        # plain-English "please repeat" phrasings heard on live calls
        "what did you say", "what you say", "what you said", "what you told",
        "what was that", "come again", "sorry what", "once more",
    ]
    if includes_any(norm, repeat_terms):
        return True
    if compact_text(text) in {"clear nahi hai", "clear nahi", "not clear"}:
        return True
    # A bare "What?" / "Kya?" turn is the caller asking us to say it again.
    if compact_text(text) in {
        "what", "what what", "kya", "kya kya", "huh", "haan kya",
        "क्या", "क्या क्या", "हैं", "हां क्या",
    }:
        return True
    return bool(
        re.search(
            r"(?:\u0926\u094b\u092c\u093e\u0930\u093e|\u092b\u093f\u0930\s+\u0938\u0947).*(?:\u092c\u094b\u0932|\u092c\u0924|\u092a\u094d\u0930\u0936\u094d\u0928)"
            r"|\u0915\u094d\u092f\u093e\s+\u092c\u094b\u0932"
            r"|\u0938\u092e\u091d.*\u0928\u0939\u0940.*(?:\u0906|\u0939\u094b)",
            raw,
        )
    )


def is_already_asked_complaint(text: str) -> bool:
    """The lead is protesting that we repeated a question ('you already asked
    me that') — this deserves a brief apology + the short pending question,
    never an FAQ answer."""
    value = normalize(text)
    return includes_any(value, [
        "already asked", "asked me that", "asked that before", "asked before",
        "asked earlier", "asked me before", "same question", "already told",
        "already answered", "already said", "bata diya", "pehle hi bataya",
        "pehle bataya", "wahi sawal", "phir wahi", "fir wahi", "dobara wahi",
        "fir se wahi", "why are you asking again", "asking again",
        "why do you repeat", "repeat the question again", "again and again",
        "repeating the same", "same thing again", "baar baar", "bar bar",
        "wahi wahi", "kitni baar", "how many times",
    ])


def scrub_fragment_fields(fields: Dict[str, Any]) -> None:
    """Remove legacy fragment values before routing the next committed transcript."""
    process_value = str(fields.get("current_lead_process") or "")
    if is_live_fragment(process_value, "current_process"):
        fields["current_lead_process"] = ""
        if str(fields.get("already_running_ads") or "") == "unknown":
            fields["already_running_ads"] = ""
        if str(fields.get("salesperson_present") or "") == "unknown":
            fields["salesperson_present"] = ""
    elif not process_value:
        if str(fields.get("already_running_ads") or "") == "unknown":
            fields["already_running_ads"] = ""
        if str(fields.get("salesperson_present") or "") == "unknown":
            fields["salesperson_present"] = ""

    pain_values = fields.get("pain_points") or []
    if isinstance(pain_values, str):
        pain_values = [pain_values]
    if all(str(item).strip().lower() == "other stated pain" for item in pain_values):
        fields["pain_points"] = []

    timeline_value = str(fields.get("urgency_timeline") or "")
    if is_live_fragment(timeline_value, "volume_urgency") or is_invalid_volume_urgency_input(timeline_value):
        fields["urgency_timeline"] = ""

    for key in [
        "business_category", "business", "city_or_area", "current_lead_process",
        "monthly_lead_volume", "urgency_timeline", "decision_maker_status", "callback_time",
    ]:
        if has_unsupported_script(str(fields.get(key) or "")):
            fields[key] = ""
    for key in ["pain_points", "service_interest"]:
        values = fields.get(key) or []
        if isinstance(values, str):
            values = [values]
        fields[key] = [str(value) for value in values if not has_unsupported_script(str(value))]


def detect_callback_time(text: str, current_state: str) -> str:
    value = normalize(text)
    if current_state in {"callback_time", "scheduling"}:
        current_state = "callback_or_demo"
    if includes_any(value, ["start", "shuru"]) and not includes_any(
        value, ["call", "callback", "call back"]
    ):
        return ""
    if (
        current_state != "callback_or_demo"
        and not includes_any(value, ["call", "callback", "call back", "baje"])
        and not re.search(r"\b([1-9]|1[0-2])(:[0-5][0-9])?\s*(am|pm)\b", value)
    ):
        return ""
    if current_state == "callback_or_demo" and (
        includes_any(
            value,
            [
                "today",
                "tomorrow",
                "kal",
                "morning",
                "subah",
                "afternoon",
                "evening",
                "shaam",
                "dopahar",
                "raat",
                "next week",
                "this week",
                "next month",
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
                "somvar",
                "mangalvar",
                "budhvar",
                "guruwar",
                "shukrawar",
                "shanivar",
                "ravivar",
                "after",
                "baad",
                "any time",
                "anytime",
            ],
        )
        or re.search(r"\b([1-9]|1[0-2])(:[0-5][0-9])?\s*(am|pm|baje)?\b", value)
        or re.search(r"\b([1-9]|1[0-2])\s*(to|-)\s*([1-9]|1[0-2])\b", value)
    ):
        return clean_callback_time_answer(text)
    if re.search(r"\b([1-9]|1[0-2])(:[0-5][0-9])?\s*(am|pm)?\b", value) and includes_any(
        value,
        ["kal", "tomorrow", "baje", "shaam", "morning", "afternoon", "evening", "dopahar"],
    ):
        return clean_callback_time_answer(text)
    if includes_any(
        value,
        [
            "call me",
            "callback",
            "call back",
            "kal",
            "shaam",
            "evening",
            "morning",
            "tomorrow",
            "afternoon",
            "baje",
            "dopahar",
            "5",
            "6",
            "7",
        ],
    ):
        return clean_callback_time_answer(text)
    return ""


def merge_fields(existing: Dict[str, Any], extracted: Dict[str, Any]) -> Dict[str, Any]:
    merged = deepcopy(existing)
    for key, value in extracted.items():
        if isinstance(value, list):
            merged[key] = sorted(set((merged.get(key) or []) + value))
        elif key in {"business_category", "business"} and value:
            cleaned_category = clean_business_category_answer(str(value))
            normalized_category = detect_business_category(cleaned_category) or detect_business_category(str(value))
            clean_value = normalized_category or cleaned_category
            if not is_clean_business_category_value(clean_value):
                continue
            existing_value = str(merged.get("business_category") or merged.get("business") or "")
            can_overwrite = (
                not existing_value
                or is_noisy_business_category_value(existing_value)
                or word_count(existing_value) > 4
                or bool(normalized_category and includes_any(compact_text(str(value)), ["actually", "correction", "correct", "galat", "nahi", "instead"]))
            )
            if can_overwrite:
                merged["business_category"] = clean_value
                merged["business"] = clean_value
        elif value and not merged.get(key):
            merged[key] = value
            
    # Bidirectional field mappings to keep old integration fields working
    if "business_category" in merged:
        if not merged.get("business"):
            merged["business"] = merged["business_category"]
    elif "business" in merged:
        merged["business_category"] = merged["business"]

    if "city_or_area" in merged:
        merged["city"] = merged["city_or_area"]
    elif "city" in merged:
        merged["city_or_area"] = merged["city"]

    if "pain_points" in merged:
        merged["pain"] = merged["pain_points"]
    elif "pain" in merged:
        merged["pain_points"] = merged["pain"]

    if "urgency_timeline" in merged:
        merged["timeline"] = merged["urgency_timeline"]
    elif "timeline" in merged:
        merged["urgency_timeline"] = merged["timeline"]

    if "decision_maker_status" in merged:
        merged["decision_maker"] = merged["decision_maker_status"]
    elif "decision_maker" in merged:
        merged["decision_maker_status"] = merged["decision_maker"]

    return merged


def qualification_gate_complete(fields: Dict[str, Any]) -> bool:
    for field in REQUIRED_BEFORE_CALLBACK:
        value = fields.get(field)
        if isinstance(value, list):
            if not value:
                return False
        elif not value:
            return False
    return True


def closeout_gate_complete(fields: Dict[str, Any]) -> bool:
    """Only a fully qualified, decision-maker-confirmed callback may close the call."""
    return bool(
        fields.get("business_category")
        and fields.get("city_or_area")
        and fields.get("service_interest")
        and fields.get("current_lead_process")
        and fields.get("pain_points")
        and fields.get("monthly_lead_volume")
        and fields.get("urgency_timeline")
        and fields.get("decision_maker_status") == "decision_maker"
        and fields.get("callback_time")
    )


def _as_list(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item]
    if value:
        return [str(value)]
    return []


def build_bot1_handoff(fields: Dict[str, Any], current_state: str = "") -> Dict[str, Any]:
    cleaned_fields = deepcopy(fields)
    scrub_fragment_fields(cleaned_fields)
    gate_complete = qualification_gate_complete(cleaned_fields)
    callback_time = str(cleaned_fields.get("callback_time") or "")
    completed = current_state in {"call_summary", "completed"} or bool(
        cleaned_fields.get("conversation_completed")
    )
    call_outcome = ""
    lead_temperature = ""
    next_action = ""

    if cleaned_fields.get("disposition") == "do_not_contact":
        call_outcome = "do_not_contact"
        lead_temperature = "cold"
        next_action = "mark_dnc"
    elif cleaned_fields.get("disposition") == "not_interested":
        call_outcome = "not_interested"
        lead_temperature = "cold"
        next_action = "close"
    elif cleaned_fields.get("busy_callback_requested") and callback_time:
        call_outcome = "callback_requested"
        lead_temperature = "warm"
        next_action = "human_callback"
    elif completed and callback_time:
        call_outcome = "qualified_callback_scheduled"
        lead_temperature = "warm"
        next_action = "human_callback"
    elif gate_complete:
        call_outcome = "qualified_lead"
        lead_temperature = "warm"
        next_action = "continue_qualification"

    return {
        "source_bot": "bot1_lead_qualification",
        "handoff_version": "v1",
        "lead_profile": {
            "business_category": str(cleaned_fields.get("business_category") or ""),
            "city": str(cleaned_fields.get("city_or_area") or ""),
            "lead_source": str(cleaned_fields.get("current_lead_process") or ""),
            "pain": _as_list(cleaned_fields.get("pain_points")),
            "service_interest": _as_list(cleaned_fields.get("service_interest")),
            "timeline": str(cleaned_fields.get("urgency_timeline") or ""),
            "decision_maker": str(cleaned_fields.get("decision_maker_status") or ""),
            "callback_time": callback_time,
        },
        "qualification": {
            "call_outcome": call_outcome,
            "lead_temperature": lead_temperature,
            "next_action": next_action,
            "do_not_contact": bool(cleaned_fields.get("do_not_contact")),
        },
        "bot2_ready": bool(
            gate_complete
            and completed
            and cleaned_fields.get("disposition") not in {"not_interested", "do_not_contact"}
        ),
    }


def earliest_missing_state(fields: Dict[str, Any]) -> str:
    if fields.get("conversation_completed"):
        return "completed"
    if fields.get("disposition") == "not_interested":
        return "completed"
    if fields.get("busy_callback_requested"):
        return "completed"
    # Once a demo/callback time is agreed the conversation is DONE. Never drag
    # the lead backwards to an earlier unanswered question after booking — live
    # calls showed "What's troubling you..." re-asked after "Tomorrow 5 PM",
    # and the lead protesting "you already asked me that".
    if fields.get("callback_time"):
        return "completed"

    # 1. business_understanding: complete when both business_category and city_or_area are captured
    if not fields.get("business_category") or not fields.get("city_or_area"):
        return "business_understanding"

    # 2. need_discovery: complete when service_interest is captured
    if not fields.get("service_interest"):
        return "need_discovery"

    # 3. current_process: complete when at least one useful current-process field is captured
    if not fields.get("current_lead_process") and not fields.get("already_running_ads") and not fields.get("salesperson_present"):
        return "current_process"

    # 4. pain_points: complete when at least one pain point is captured. But if
    # volume AND timeline are already in hand, the flow has demonstrably moved
    # past this stage — never drag the lead back to "what's troubling you"
    # while closing (live calls did exactly that when a garbled pain answer
    # went uncaptured, and the lead protested the repetition).
    if not fields.get("pain_points") and not (
        fields.get("monthly_lead_volume") and fields.get("urgency_timeline")
    ):
        return "pain_points"

    # 5. volume_urgency: complete when BOTH monthly lead volume AND start timeline are captured
    if not fields.get("monthly_lead_volume") or not fields.get("urgency_timeline"):
        return "volume_urgency"

    # 6. A callback may only close once a decision maker is confirmed.
    if fields.get("decision_maker_status") != "decision_maker":
        return "decision_readiness"

    # 7. scheduling: complete when demo/consultation interest or callback/demo time is captured
    if not fields.get("demo_consultation_interest") and not fields.get("callback_time"):
        return "scheduling"

    return "completed"


def flow_index(state: str) -> int:
    try:
        return FLOW.index(state)
    except ValueError:
        return -1


def current_state_capture_satisfied(state: str, fields: Dict[str, Any]) -> bool:
    if state == "business_understanding":
        return bool(fields.get("business_category") or fields.get("city_or_area"))
    if state == "need_discovery":
        return bool(fields.get("service_interest"))
    if state in {"current_process", "current_lead_process"}:
        return bool(
            fields.get("current_lead_process")
            or fields.get("already_running_ads")
            or fields.get("salesperson_present")
        )
    if state == "pain_points":
        return bool(fields.get("pain_points"))
    if state == "volume_urgency":
        return bool(fields.get("monthly_lead_volume") or fields.get("urgency_timeline"))
    if state == "decision_readiness":
        return bool(fields.get("decision_maker_status") or fields.get("include_other_person"))
    if state == "scheduling":
        return bool(fields.get("demo_consultation_interest") or fields.get("callback_time"))
    return False


def next_logical_state_after_capture(state: str, fields: Dict[str, Any]) -> str:
    start = flow_index("current_process" if state == "current_lead_process" else state)
    if start < 0:
        return earliest_missing_state(fields)
    for candidate in FLOW[start + 1:]:
        if candidate == "completed":
            return "completed"
        field = FIELD_BY_STATE.get(candidate)
        value = fields.get(field) if field else None
        if isinstance(value, list):
            if not value:
                return candidate
        elif not value:
            return candidate
    return "completed"


def missing_required_field(fields: Dict[str, Any]) -> str:
    for field in REQUIRED_BEFORE_CALLBACK:
        value = fields.get(field)
        if isinstance(value, list):
            if not value:
                return field
        elif not value:
            return field
    return ""


def has_pending_field_capture(extracted: Dict[str, Any], current_state: str) -> bool:
    if current_state == "business_understanding":
        return bool(extracted.get("business_category") or extracted.get("city_or_area"))
    if current_state == "need_discovery":
        return bool(extracted.get("service_interest"))
    if current_state == "current_process":
        return bool(extracted.get("current_lead_process") or extracted.get("already_running_ads") or extracted.get("salesperson_present"))
    if current_state == "pain_points":
        return bool(extracted.get("pain_points"))
    if current_state == "volume_urgency":
        return bool(extracted.get("monthly_lead_volume") or extracted.get("urgency_timeline"))
    if current_state == "decision_readiness":
        return bool(extracted.get("decision_maker_status") or extracted.get("include_other_person"))
    if current_state == "scheduling":
        return bool(extracted.get("demo_consultation_interest") or extracted.get("callback_time"))
    return False


def is_compound_answer_question(text: str) -> bool:
    value = compact_text(text)
    if "?" in str(text or ""):
        return True
    if not re.search(r"[,;]", str(text or "")):
        return False
    return includes_any(
        value,
        [
            "what",
            "which",
            "how",
            "why",
            "can you",
            "do you",
            "kya",
            "kaise",
            "kyu",
            "kyun",
        ],
    )


def service_interest_question(fields: Dict[str, Any]) -> str:
    questions = questions_for_language(str(fields.get("lead_language") or "english"))
    return questions["service_interest"]


def callback_question(fields: Dict[str, Any]) -> str:
    questions = questions_for_language(str(fields.get("lead_language") or "english"))
    return questions["callback_or_demo"]


def clean_city_for_reply(city: Any) -> str:
    raw = sanitize_user_text(str(city or ""))
    if not raw or is_non_answer_noise(raw):
        return ""
    detected = detect_city(raw)
    if detected:
        return detected
    value = compact_text(raw)
    if not value or word_count(value) > 3:
        return ""
    if includes_any(
        value,
        [
            "business",
            "lead",
            "leads",
            "follow-up",
            "ads",
            "automation",
            "not sure",
            "unclear",
            "maybe",
            "pata nahi",
        ],
    ):
        return ""
    if not re.fullmatch(r"[a-zA-Z][a-zA-Z ]{1,39}", raw):
        return ""
    return " ".join(part.capitalize() for part in raw.split())


def get_bridge_prefix(prev_state: str, next_state: str, fields: Dict[str, Any], user_text: str) -> str:
    """A warm, human acknowledgement of what the lead just said, before the next
    question. Echoes their actual business/city/volume where we have it, and
    varies naturally step to step so RIVA never sounds like a form."""
    if prev_state == next_state or next_state in {"call_summary", "completed"}:
        return ""
    english = str(fields.get("lead_language") or "english") == "english"
    if fields.get("busy_callback_requested"):
        return "Sure. " if english else "Theek hai. "

    def _clean(key, junk):
        v = str(fields.get(key) or "").strip()
        return "" if v.lower() in junk else v

    biz = _clean("business_category", {"", "general business", "unknown"})
    city = _clean("city_or_area", {"", "not specified", "unknown"})
    vol = _clean("monthly_lead_volume", {"", "not specified"})

    if prev_state == "business_understanding":
        if english:
            if biz and city:
                return f"Oh, {biz} in {city} — that's lovely! "
            if biz:
                return f"Oh, {biz} — that's lovely! "
            return "Lovely! "
        if biz and city:
            return f"Achha, {city} me {biz}! "
        if biz:
            return f"Achha, {biz}! "
        return "Achha. "
    if prev_state == "need_discovery":
        return "That's really helpful, thank you. " if english else "Bahut achha, shukriya. "
    if prev_state == "current_process":
        return "Got it. " if english else "Samajh gayi. "
    if prev_state == "pain_points":
        return "I hear you. " if english else "Samajh sakti hoon. "
    if prev_state == "volume_urgency":
        # Echo the volume only when THIS turn supplied it; if the lead just
        # answered the timeline half, the volume was already acknowledged in
        # the half-question — repeating it sounds robotic.
        if vol and re.search(r"\d", str(user_text or "")):
            return f"Okay, around {vol}. " if english else f"Theek hai, lagbhag {vol}. "
        return "Perfect. " if english else "Bahut badhiya. "
    if prev_state == "decision_readiness":
        return "Wonderful. " if english else "Sahi hai. "
    return ""


def combine_prefix_and_question(prefix: str, question: str) -> str:
    if not prefix:
        return question
    stripped = prefix.strip()
    if stripped and stripped[-1] in {'.', '!', '?', '।', '\u0964'}:
        return prefix + question[0].upper() + question[1:]
    else:
        return prefix + question


def combine_answer_and_question(answer: str, question: str) -> str:
    answer = str(answer or "").strip()
    question = str(question or "").strip()
    if answer and question:
        return f"{answer} {question}"
    return answer or question


def question_for(state: str, fields: Dict[str, Any], _history: List[Dict[str, Any]]) -> str:
    if state in {"opening_permission", "confirm_enquiry"}:
        language = str(fields.get("lead_language") or "english")
        if language == "english":
            return ENGLISH_OPENING_PERMISSION
        return OPENING_PERMISSION
    language = str(fields.get("lead_language") or "english")
    questions = questions_for_language(language)
    if state == "completed":
        disp = fields.get("disposition")
        if disp == "do_not_contact":
            if language == "english":
                return "Understood. We won't call you again. Thank you."
            return "Samjhi. Hum aapko dobara call nahi karenge. Thank you."
        if disp == "angry_lead":
            if language == "english":
                return "I am sorry for the inconvenience. We will remove your number. Thank you."
            return "I am sorry for the inconvenience. Main team ko bolkar aapka number remove karwa deti hoon. Thank you."
        if disp == "wrong_number":
            if language == "english":
                return "Oh, sorry! It seems we dialed the wrong number. Thank you."
            return "Oh, sorry! Lagta hai galat number dial ho gaya. Thank you."
        if disp == "not_interested":
            if language == "english":
                return "Understood. No problem. Thank you for your time."
            return "Samjhi, koi issue nahi. Aapka time dene ke liye thank you."
        return questions["completed"]
        
    if state == "business_understanding":
        if fields.get("business_category") and not fields.get("city_or_area"):
            if language == "english":
                return "Which city are you targeting for {}?".format(fields["business_category"])
            return "{} ke liye aap kis city ko target karte hain?".format(fields["business_category"])
        city_val = str(fields.get("city_or_area") or "").strip()
        city_is_place = bool(city_val) and word_count(city_val) <= 3 and (
            bool(detect_city(city_val)) or word_count(city_val) <= 2
        )
        if city_val and city_is_place and not fields.get("business_category"):
            if language == "english":
                return "What business are you running in {}?".format(city_val)
            return "{} me aapka business kya hai?".format(city_val)

    if state == "volume_urgency":
        # The lead often answers one half at a time. Never re-ask the half they
        # already gave — acknowledge it and ask only the missing piece.
        volume = str(fields.get("monthly_lead_volume") or "").strip()
        timeline = str(fields.get("urgency_timeline") or "").strip()
        if volume and not timeline:
            if language == "english":
                return f"Okay, around {volume}. And when would you like to get started?"
            return f"Theek hai, lagbhag {volume}. Aur aap kab se shuru karna chahenge?"
        if timeline and not volume:
            if language == "english":
                return "And roughly how many leads come in a month?"
            return "Aur mahine me lagbhag kitni leads aati hain?"

    question = questions.get(state, "")
    if fields.get("early_callback_time") and not qualification_gate_complete(fields):
        if language == "english":
            return f"Sure, just one thing first. {question}"
        return f"Sure, pehle ek cheez, {question}"
    return question


def repeat_question_for(state: str, fields: Dict[str, Any], history: List[Dict[str, Any]]) -> str:
    language = str(fields.get("lead_language") or "english")
    if state in {"opening_permission", "confirm_enquiry"}:
        return "Is this a good time to talk?" if language == "english" else "Kya abhi baat kar sakte hain?"
    questions = questions_for_language(language)
    return questions.get(state) or question_for(state, fields, history)


def continuation_question_for(state: str, fields: Dict[str, Any]) -> str:
    language = str(fields.get("lead_language") or "english")
    questions = (
        ENGLISH_CONTINUATION_QUESTIONS
        if language == "english"
        else CONTINUATION_QUESTIONS
    )
    return questions.get(state) or question_for(state, fields, [])


def extract_fields(user_text: str, current_state: str) -> Dict[str, Any]:
    clean_text = repair_devanagari_mojibake(user_text)
    extracted: Dict[str, Any] = {"lead_language": detect_language(clean_text)}
    if (
        is_live_fragment(clean_text, current_state)
        or is_repeat_intent(clean_text)
        or has_unsupported_script(clean_text)
        or (
            current_state == "volume_urgency"
            and is_invalid_volume_urgency_input(clean_text)
        )
    ):
        return extracted
    value = normalize(clean_text)
    pending_answer = is_answer_to_pending_question(clean_text, current_state)
    answer_text = (
        pending_answer_segment(clean_text, current_state)
        if pending_answer
        else clean_text
    )
    pure_state_question = (
        is_real_question_or_interruption(clean_text, current_state)
        and not pending_answer
    )

    if is_busy_lead(clean_text):
        extracted["busy_callback_requested"] = True

    if is_do_not_contact(clean_text):
        extracted["disposition"] = "do_not_contact"
        extracted["do_not_contact"] = True
        extracted["conversation_completed"] = True
    elif is_not_interested(clean_text):
        extracted["disposition"] = "not_interested"
        extracted["conversation_completed"] = True

    callback_source = "" if current_state == "scheduling" and pure_state_question else answer_text
    callback_time = detect_callback_time(callback_source, current_state)
    explicit_early_callback = includes_any(
        value,
        ["call", "callback", "call back", "connect"],
    ) or bool(extracted.get("busy_callback_requested"))
    
    if (
        callback_time
        and current_state != "scheduling"
        and explicit_early_callback
    ):
        extracted["early_callback_time"] = callback_time

    # Extraction for business_understanding
    business_source = "" if current_state == "business_understanding" and pure_state_question else answer_text
    business_cat = detect_business_category(business_source)
    if business_cat:
        extracted["business_category"] = business_cat
        extracted["business"] = business_cat

    city = detect_city(business_source)
    if city:
        extracted["city_or_area"] = city

    # A caller can provide business and city, then ask a basic identity
    # question in the same turn. Preserve the deterministic capture.
    if current_state == "business_understanding" and pure_state_question:
        direct_business = detect_business_category(clean_text)
        direct_city = detect_city(clean_text)
        if direct_business:
            extracted["business_category"] = direct_business
            extracted["business"] = direct_business
        if direct_city:
            extracted["city_or_area"] = direct_city

    # Fallbacks for business_understanding
    if current_state == "business_understanding" and not callback_time and not pure_state_question:
        current_process_fields = detect_current_process_fields(answer_text)
        business_fallback = clean_business_category_answer(answer_text)
        if (
            not current_process_fields
            and not extracted.get("business_category")
            and meaningful_text(business_fallback)
            and not is_weak_business_fallback(business_fallback)
            and is_clean_business_category_value(business_fallback)
            and not should_block_fallback_capture(answer_text)
        ):
            is_just_city = False
            city_in_fallback = detect_city(business_fallback)
            if city_in_fallback:
                normalized_fallback = normalize(business_fallback)
                remaining = re.sub(r'\b' + re.escape(city_in_fallback.lower()) + r'\b', '', normalized_fallback).strip()
                remaining_clean = re.sub(r'\b(?:in|se|me|mein|at|from)\b', '', remaining).strip()
                if not remaining_clean or is_weak_business_fallback(remaining_clean):
                    is_just_city = True
            if not is_just_city:
                extracted["business_category"] = business_fallback
                extracted["business"] = business_fallback
            
        city_fallback = clean_city_answer(answer_text)
        if not extracted.get("city_or_area") and is_plausible_city_fallback(city_fallback) and not should_block_fallback_capture(answer_text):
            normalized_city = detect_city(city_fallback)
            if normalized_city:
                extracted["city_or_area"] = normalized_city
            elif (
                word_count(city_fallback) == 1
                and re.fullmatch(r"[A-Za-z][A-Za-z'-]{2,20}", str(city_fallback).strip())
                and normalize(city_fallback) not in NON_CITY_FALLBACK_WORDS
                and not is_non_answer_noise(city_fallback)
                and not re.fullmatch(r"(?:u+h+|h+m+|u+m+|e+r+|a+h+|o+h+|mm+|hu+h)", normalize(city_fallback))
            ):
                # Only a single clean proper-noun-like token may be a free-text
                # city. Never an arbitrary sentence or a time/quantity word (which
                # produced broken questions and wrong captures like "Is Mahine").
                extracted["city_or_area"] = str(city_fallback).strip().title()

    # Extraction for need_discovery
    service_text = (
        answer_text
        if current_state == "need_discovery" and not pure_state_question
        else ""
    )
    service_interest = detect_service_interest(service_text, current_state)
    if service_interest:
        extracted["service_interest"] = service_interest

    if current_state == "need_discovery" and not callback_time:
        if (
            not extracted.get("service_interest")
            and is_answer_to_pending_question(clean_text, current_state)
            and not is_incomplete_pending_answer(clean_text, current_state)
            and not should_block_fallback_capture(clean_text)
        ):
            if not includes_any(value, ["issue", "problem", "dikkat", "pareshani"]):
                extracted["service_interest"] = [answer_text]

    # Extraction for current_process
    process_text = (
        ""
        if current_state in {"current_process", "current_lead_process"}
        and pure_state_question
        else answer_text
    )
    proc_fields = detect_current_process_fields(process_text)
    if proc_fields:
        extracted.update(proc_fields)
        
    if current_state in {"current_process", "current_lead_process"}:
        lead_process = detect_lead_process(process_text, current_state)
        if lead_process:
            extracted["current_lead_process"] = lead_process

    if current_state == "current_process" and not callback_time:
        process_markers = [
            "ads", "manual", "manually", "follow-up", "follow up", "crm",
            "sales", "telecaller", "team", "system", "handle", "khud",
        ]
        if (
            not extracted.get("current_lead_process")
            and meaningful_text(process_text)
            and not pure_state_question
            and not is_incomplete_pending_answer(process_text, current_state)
            and not should_block_fallback_capture(process_text)
            and includes_token_or_phrase(normalize(process_text), process_markers)
        ):
            extracted["current_lead_process"] = process_text
        if (
            meaningful_text(process_text)
            and not pure_state_question
            and not is_incomplete_pending_answer(process_text, current_state)
            and not should_block_fallback_capture(process_text)
            and includes_token_or_phrase(normalize(process_text), process_markers)
        ):
            if "already_running_ads" not in extracted:
                extracted["already_running_ads"] = "unknown"
            if "salesperson_present" not in extracted:
                extracted["salesperson_present"] = "unknown"

    # Extraction for pain_points
    pain_text = "" if current_state == "pain_points" and pure_state_question else answer_text
    pain_points = detect_pain_points(pain_text, current_state)
    if pain_points:
        extracted["pain_points"] = pain_points

    if current_state == "pain_points" and not callback_time:
        if not extracted.get("pain_points") and meaningful_text(pain_text) and not pure_state_question and not should_block_fallback_capture(pain_text):
            extracted["pain_points"] = ["other stated pain"]

    # Extraction for volume_urgency
    volume_text = "" if current_state == "volume_urgency" and pure_state_question else answer_text
    volume = detect_monthly_lead_volume(volume_text, current_state)
    if volume:
        extracted["monthly_lead_volume"] = volume

    urgency = detect_urgency(volume_text, current_state)
    if urgency:
        extracted["urgency_timeline"] = urgency

    if current_state == "volume_urgency" and not callback_time:
        if (
            meaningful_text(volume_text)
            and not pure_state_question
            and not is_incomplete_pending_answer(volume_text, current_state)
            and not should_block_fallback_capture(volume_text)
        ):
            if "monthly_lead_volume" not in extracted:
                if volume and (has_lead_volume_context(volume_text) or current_state == "volume_urgency"):
                    extracted["monthly_lead_volume"] = volume
            if "urgency_timeline" not in extracted:
                if not includes_any(normalize(volume_text), ["ads", "advertisement", "marketing", "campaign", "lead generation", "follow up"]):
                    if urgency:
                        extracted["urgency_timeline"] = urgency

    # Extraction for decision_readiness
    decision_text = "" if current_state == "decision_readiness" and pure_state_question else answer_text
    if current_state == "decision_readiness" and detect_decision_not_ready(decision_text):
        return extracted

    explicit_dr = current_state == "decision_readiness" or includes_any(
        value,
        ["decision", "owner", "boss", "partner", "manager", "director", "decide", "myself", "i make", "me only", "owner hoon", "partner decides", "boss decides"]
    )
    if explicit_dr:
        dr_fields = detect_decision_readiness_fields(decision_text)
        if dr_fields:
            extracted.update(dr_fields)

    # Extraction for scheduling
    if callback_time and (
        current_state == "scheduling"
        or qualification_gate_complete(merge_fields(empty_fields(), extracted))
    ):
        extracted["callback_time"] = callback_time

    if current_state == "scheduling":
        if callback_time:
            extracted["demo_consultation_interest"] = "yes"
        elif includes_any(value, ["call", "callback", "call back", "connect"]):
            fallback_time = clean_callback_time_answer(answer_text)
            if is_plausible_callback_time_fallback(fallback_time):
                extracted["callback_time"] = fallback_time
                extracted["demo_consultation_interest"] = "yes"

    return extracted


def _local_nlu_intent_from_existing_routes(text: str, current_state: str) -> str:
    if is_do_not_contact(text):
        return "do_not_call"
    if is_wrong_number(text):
        return "wrong_number"
    if is_not_interested(text):
        return "not_interested"
    if is_busy_lead(text):
        return "busy"
    if is_hold_intent(text):
        return "hold"
    if is_correction_or_challenge(text):
        return "correction"
    if detect_decision_not_ready(text):
        return "decision_not_ready"
    if current_state == "scheduling" and detect_callback_time(text, current_state):
        return "answer_scheduling"
    if is_answer_to_pending_question(text, current_state):
        state_map = {
            "business_understanding": "answer_business_city",
            "need_discovery": "answer_need_discovery",
            "current_process": "answer_current_process",
            "current_lead_process": "answer_current_process",
            "pain_points": "answer_pain_points",
            "volume_urgency": "answer_volume_urgency",
            "decision_readiness": "answer_decision_readiness",
            "scheduling": "answer_scheduling",
        }
        pending_answer_intent = state_map.get(current_state)
        if pending_answer_intent:
            return pending_answer_intent
    if is_resume_intent(text):
        return "continue"
    question_intent = detect_question_only_intent(text)
    if question_intent:
        return question_intent
    faq_intent = detect_faq_intent(text)
    faq_map = {
        "timeline_setup_question": "timeline_question",
        "human_callback_faq": "human_callback",
        "data_privacy": "privacy",
        "whatsapp_details": "services",
    }
    if faq_intent:
        return faq_map.get(faq_intent, faq_intent if faq_intent in ALLOWED_NLU_INTENTS else "")
    off_flow = detect_off_flow_question_intent(text, current_state)
    off_flow_map = {
        "existing_agency": "existing_agency",
        "budget_issue": "budget_issue",
        "trust_scam": "trust_scam",
        "wrong_number": "wrong_number",
        "angry_lead": "angry_lead",
        "human_callback": "human_callback",
        "content_support": "content_support",
        "full_marketing_management": "full_marketing_management",
        "ads_management": "ads_management",
        "lead_generation_explanation": "lead_generation_explanation",
        "crm_followup_explanation": "crm_followup_explanation",
        "ai_calling_explanation": "ai_calling_explanation",
        "whatsapp_automation_explanation": "whatsapp_automation_explanation",
        "website_chatbot_explanation": "website_chatbot_explanation",
        "seo_explanation": "seo_explanation",
        "reporting_explanation": "reporting_explanation",
        "creative_content_explanation": "creative_content_explanation",
        "marketing_strategy_explanation": "marketing_strategy_explanation",
        "results_tracking_explanation": "results_tracking_explanation",
        "ads_explanation": "services",
        "google_ads_explanation": "services",
        "meta_ads_explanation": "services",
        "website_explanation": "services",
        "automation_explanation": "services",
        "social_media_explanation": "services",
        "service_process": "process_question",
        "delivery_timeline": "timeline_question",
        "results_expectation": "services",
        "proposal_question": "services",
        "commercial_terms": "services",
        "ai_voice_concern": "services",
        "related_unknown": "services",
        "unrelated_redirect": "services",
    }
    if off_flow in off_flow_map:
        return off_flow_map[off_flow]
    if is_unclear_speech(text, current_state) or is_time_only_or_noise(text):
        return "unclear"
    state_map = {
        "business_understanding": "answer_business_city",
        "need_discovery": "answer_need_discovery",
        "current_process": "answer_current_process",
        "current_lead_process": "answer_current_process",
        "pain_points": "answer_pain_points",
        "volume_urgency": "answer_volume_urgency",
        "decision_readiness": "answer_decision_readiness",
        "scheduling": "answer_scheduling",
    }
    return state_map.get(current_state, "")


def _local_nlu_fields(text: str, current_state: str) -> Dict[str, Any]:
    extracted = extract_fields(text, current_state)
    fields = nlu_blank_fields()
    pending_answer = is_answer_to_pending_question(text, current_state)
    # A bare affirmative at the decision gate ("yes", "haan", "me", "correct") is
    # a valid "yes, I'm the decision maker" -- capture it even though it also
    # looks like a resume token, so the last gate before booking never stalls.
    if current_state == "decision_readiness" and not extracted.get("decision_maker_status"):
        dm = detect_decision_readiness_fields(text)
        if dm.get("decision_maker_status"):
            extracted.update(dm)
    for key in NLU_FIELD_KEYS:
        if key in extracted:
            fields[key] = extracted[key]
    if "city" in extracted and not fields["city_or_area"]:
        fields["city_or_area"] = extracted["city"]
    off_flow = detect_off_flow_question_intent(text, current_state)
    preserve_compound_business_context = bool(
        off_flow in BUSINESS_FAQ_INTENTS
        and (fields.get("business_category") or fields.get("city_or_area"))
    )
    if off_flow in {
        "existing_agency",
        "already_using",
        "budget_issue",
        "trust_scam",
        "competitor_comparison",
        "proposal_question",
        "commercial_terms",
        "ai_voice_concern",
        "content_support",
        "full_marketing_management",
        "ads_management",
        "lead_generation_explanation",
        "crm_followup_explanation",
        "ai_calling_explanation",
        "whatsapp_automation_explanation",
        "website_chatbot_explanation",
        "seo_explanation",
        "reporting_explanation",
        "creative_content_explanation",
        "marketing_strategy_explanation",
        "results_tracking_explanation",
    } and not pending_answer:
        for key in [
            "business",
            "business_category",
            "city_or_area",
            "service_interest",
            "current_lead_process",
            "already_running_ads",
            "salesperson_present",
            "pain_points",
            "monthly_lead_volume",
            "urgency_timeline",
            "decision_maker_status",
            "include_other_person",
            "demo_consultation_interest",
            "callback_time",
            "early_callback_time",
        ]:
            if preserve_compound_business_context and key in {"business", "business_category", "city_or_area"}:
                continue
            fields[key] = [] if isinstance(fields.get(key), list) else ""
    return sanitize_nlu_fields(fields, text, current_state)


def classify_with_local_nlu(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    started = time.perf_counter()
    text = repair_devanagari_mojibake(transcript)
    intent = _local_nlu_intent_from_existing_routes(text, current_state)
    fields = _local_nlu_fields(text, current_state)
    q_intent = detect_question_only_intent(text)
    off_flow_intent = detect_off_flow_question_intent(text, current_state)
    if current_state == "business_understanding" and (
        fields.get("business_category") or fields.get("city_or_area")
    ) and not is_resume_intent(text) and not q_intent and off_flow_intent in {"", "related_unknown", "unrelated_redirect"}:
        intent = "answer_business_city"
    is_question = bool(detect_question_only_intent(text) or is_lead_question(text, current_state) or "?" in text)
    is_answer = nlu_fields_have_value(fields) or intent == "continue"

    if intent in QUESTION_ONLY_INTENTS and not nlu_fields_have_value(fields):
        should_advance = False
    else:
        should_advance = nlu_fields_have_value(fields)

    if not intent and not nlu_fields_have_value(fields):
        intent = "unclear"

    if intent == "unclear":
        confidence = 0.92
        needs_clarification = True
        should_advance = False
    elif intent in {"answer_business_city", "answer_need_discovery", "answer_current_process", "answer_pain_points", "answer_volume_urgency", "answer_decision_readiness", "answer_scheduling"} and not nlu_fields_have_value(fields):
        confidence = 0.65
        needs_clarification = True
        should_advance = False
    else:
        confidence = 0.92
        needs_clarification = False

    result = validate_nlu_result(
        {
            "intent": intent,
            "is_question": is_question,
            "is_answer": is_answer,
            "fields": fields,
            "confidence": confidence,
            "should_advance": should_advance,
            "needs_clarification": needs_clarification,
            "clarification_reason": "local_unclear" if needs_clarification else "",
        },
        text,
        current_state,
        "local_stub",
        int((time.perf_counter() - started) * 1000),
    )
    legacy_faq_intent = detect_faq_intent(text)
    legacy_off_flow_intent = detect_off_flow_question_intent(text, current_state)
    if legacy_faq_intent:
        result["_legacy_faq_intent"] = legacy_faq_intent
    if legacy_off_flow_intent:
        result["_legacy_off_flow_intent"] = legacy_off_flow_intent
    return result


def nlu_schema_instruction() -> Dict[str, Any]:
    return {
        "allowed_intents": sorted(EXTERNAL_NLU_ALLOWED_INTENTS),
        "output_schema": {
            "intent": "",
            "confidence": 0.0,
            "transcript_interpretation": "",
            "is_correction": False,
            "is_user_question": False,
            "is_answer_to_pending_question": False,
            "should_answer_now": False,
            "suggested_short_answer": "",
            "should_resume_pending_question": True,
            "local_router_should_not_faq_match": False,
            "suspicious_transcript_reason": "",
        },
        "rules": [
            "Return one JSON object only.",
            "Classify and interpret only; do not extract fields.",
            "You may suggest a short factual answer, but never choose the final spoken reply, next question, state, or action.",
            "Use suggested_short_answer only for a genuine business-side question; otherwise leave it empty.",
            "Keep suggested_short_answer to one or two short sentences. Do not repeat the pending question.",
            "Do not invent pricing, guarantees, outcomes, or commitments.",
            "The deterministic controller owns all fields and state transitions.",
            "Never include final bot reply text.",
            "Never include keys outside the schema.",
            "Use only allowed_intents.",
            "Pure questions are question intents, not flow answers or captures.",
            "Time-only or noise must not become business, city, or lead volume.",
        ],
    }


def openai_nlu_response_schema() -> Dict[str, Any]:
    """The only data OpenAI may return to the deterministic controller."""
    return {
        "name": "bot1_intent_router",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "intent": {
                    "type": "string",
                    "enum": sorted(EXTERNAL_NLU_ALLOWED_INTENTS),
                },
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "transcript_interpretation": {"type": "string", "maxLength": 240},
                "is_correction": {"type": "boolean"},
                "is_user_question": {"type": "boolean"},
                "is_answer_to_pending_question": {"type": "boolean"},
                "should_answer_now": {"type": "boolean"},
                "suggested_short_answer": {"type": "string", "maxLength": 220},
                "should_resume_pending_question": {"type": "boolean"},
                "local_router_should_not_faq_match": {"type": "boolean"},
                "suspicious_transcript_reason": {"type": "string", "maxLength": 120},
            },
            "required": [
                "intent",
                "confidence",
                "transcript_interpretation",
                "is_correction",
                "is_user_question",
                "is_answer_to_pending_question",
                "should_answer_now",
                "suggested_short_answer",
                "should_resume_pending_question",
                "local_router_should_not_faq_match",
                "suspicious_transcript_reason",
            ],
        },
    }


def nlu_request_context(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    current_language = str(captured_fields.get("lead_language") or "english")
    reply_language = requested_language(transcript) or current_language
    pending_question = question_for(current_state, captured_fields, [])
    return {
        "schema": nlu_schema_instruction(),
        "transcript": transcript,
        "current_state": current_state,
        "captured_fields": captured_fields,
        "pending_priority": pending_priority,
        "pending_question": pending_question,
        "lead_language": current_language,
        "transcript_language": reply_language,
        "suggested_short_answer_rule": (
            "Use the same language style as the user. If transcript_language is hinglish "
            "or the user uses Hindi/Devanagari, suggested_short_answer must be short Hinglish "
            "with Hindi sentence structure, never a full English paragraph."
        ),
    }


def parse_gemini_json_response(body: Dict[str, Any]) -> Dict[str, Any]:
    text_parts: List[str] = []
    for candidate in body.get("candidates") or []:
        content = candidate.get("content") or {}
        for part in content.get("parts") or []:
            text = part.get("text")
            if text:
                text_parts.append(str(text))
    if not text_parts:
        raise ValueError("empty_gemini_response")
    return json.loads("".join(text_parts).strip())


def classify_with_openai_nlu(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    started = time.perf_counter()
    provider = "openai"
    try:
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        model = nlu_model_name(provider)
        if not api_key or not model:
            raise RuntimeError("missing_nlu_config")

        payload = {
            "model": model,
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a strict JSON intent router for a deterministic SDR bot. "
                        "Return only the supplied JSON schema. You cannot write fields, "
                        "advance state, choose a next question, or write a spoken reply. "
                        "Only help with a genuine business-side question about services, pricing, "
                        "marketing, leads, automation, ads, website, CRM, or a custom package. "
                        "For basic identity questions or unrelated questions, classify only and leave "
                        "suggested_short_answer empty. "
                        "If a suggested_short_answer is requested for Hindi, Hinglish, or Devanagari "
                        "input, write it in short Hinglish with Hindi sentence structure, never English-only."
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        nlu_request_context(transcript, current_state, captured_fields, pending_priority),
                        ensure_ascii=False,
                    ),
                },
            ],
            "temperature": 0,
            "response_format": {
                "type": "json_schema",
                "json_schema": openai_nlu_response_schema(),
            },
        }
        request = urllib.request.Request(
            "https://api.openai.com/v1/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        timeout = nlu_timeout_ms() / 1000.0
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        raw = json.loads(content)
        return validate_external_nlu_result(
            raw,
            transcript,
            current_state,
            int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        return nlu_result_template(
            intent="unclear",
            confidence=0.0,
            needs_clarification=True,
            clarification_reason="nlu_api_error",
            provider=provider,
            latency_ms=int((time.perf_counter() - started) * 1000),
            timeout_or_error=exc.__class__.__name__,
        )


def classify_with_gemini_nlu(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    started = time.perf_counter()
    provider = "gemini"
    try:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        model = nlu_model_name(provider)
        if not api_key or not model:
            raise RuntimeError("missing_nlu_config")

        context = nlu_request_context(transcript, current_state, captured_fields, pending_priority)
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [
                        {
                            "text": (
                                "You are a strict JSON NLU classifier for a deterministic SDR bot. "
                                "Return one JSON object only. Do not write a spoken reply.\n"
                                + json.dumps(context, ensure_ascii=False)
                            )
                        }
                    ],
                }
            ],
            "generationConfig": {
                "temperature": 0,
                "responseMimeType": "application/json",
            },
        }
        request = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
            method="POST",
        )
        timeout = nlu_timeout_ms() / 1000.0
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
        raw = parse_gemini_json_response(body)
        return validate_nlu_result(
            raw,
            transcript,
            current_state,
            provider,
            int((time.perf_counter() - started) * 1000),
        )
    except Exception as exc:
        return nlu_result_template(
            intent="unclear",
            confidence=0.0,
            needs_clarification=True,
            clarification_reason="nlu_api_error",
            provider=provider,
            latency_ms=int((time.perf_counter() - started) * 1000),
            timeout_or_error=exc.__class__.__name__,
        )


def classify_with_external_nlu(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    return classify_with_openai_nlu(
        transcript, current_state, captured_fields, pending_priority
    )


def classify_with_nlu(
    transcript: str,
    current_state: str,
    captured_fields: Dict[str, Any],
    pending_priority: str,
) -> Dict[str, Any]:
    def with_external_metadata(result: Dict[str, Any], candidate: bool, reason: str) -> Dict[str, Any]:
        result["_external_nlu_candidate"] = bool(candidate)
        result["_external_nlu_skip_reason"] = reason
        result["_local_router_confidence"] = float(
            local_result.get("confidence") or 0.0
        )
        return result

    unit_test_run = any("unittest" in str(arg).lower() for arg in sys.argv)
    allow_external_in_tests = str(
        os.getenv("BOT1_ALLOW_EXTERNAL_NLU_IN_TESTS", "false")
    ).strip().lower() in {"1", "true", "yes", "on"}
    force_local = str(os.getenv("BOT1_FORCE_LOCAL_NLU", "false")).strip().lower() in {"1", "true", "yes", "on"}
    local_result = classify_with_local_nlu(transcript, current_state, captured_fields, pending_priority)
    local_intent = str(local_result.get("intent") or "")
    local_fields = local_result.get("fields") or {}
    if captured_fields.get("busy_callback_requested"):
        callback_time = detect_callback_time(transcript, "scheduling")
        if callback_time:
            fields = nlu_blank_fields()
            fields["callback_time"] = callback_time
            return with_external_metadata(nlu_result_template(
                intent="answer_scheduling",
                is_question=False,
                is_answer=True,
                fields=fields,
                confidence=0.95,
                should_advance=True,
                needs_clarification=False,
                provider="local_guard",
                latency_ms=int(local_result.get("_latency_ms") or 0),
            ), False, "clear_field_capture")
    deterministic_guard_intents = {
        "continue",
        "who_are_you",
        "where_from",
        "why_call",
        "lead_source",
        "services",
        "pricing",
        "process_question",
        "demo_question",
        "timeline_question",
        "human_callback",
        "privacy",
        "local_market",
        "existing_agency",
        "budget_issue",
        "trust_scam",
        "do_not_call",
        "not_interested",
        "wrong_number",
        "busy",
        "hold",
        "decision_not_ready",
    }
    deterministic_answer_intents = {
        "answer_business_city",
        "answer_need_discovery",
        "answer_current_process",
        "answer_pain_points",
        "answer_volume_urgency",
        "answer_decision_readiness",
        "answer_scheduling",
    }
    candidate, reason = external_nlu_candidate_decision(
        transcript, current_state, captured_fields, local_result
    )
    if force_local:
        candidate, reason = False, "force_local"
    elif candidate and unit_test_run and not allow_external_in_tests:
        candidate, reason = False, "test_external_disabled"
    if candidate:
        external_result = classify_with_external_nlu(
            transcript, current_state, captured_fields, pending_priority
        )
        if str(external_result.get("intent") or "") not in EXTERNAL_NLU_ALLOWED_INTENTS:
            external_result = nlu_result_template(
                intent="unclear",
                confidence=0.0,
                needs_clarification=True,
                clarification_reason="external_intent_not_allowed",
                provider="openai",
                latency_ms=int(external_result.get("_latency_ms") or 0),
                timeout_or_error=str(external_result.get("_timeout_or_error") or "external_intent_not_allowed"),
            )
        # The API is a bounded intent tie-breaker only. It never supplies
        # capture data, controller actions, or a response to speak.
        # Preserve only independently extracted local capture data for a mixed
        # "answer plus business question" turn. The API never provides it.
        if nlu_fields_have_value(local_fields):
            external_result["_local_capture_fields"] = deepcopy(local_fields)
        external_result["fields"] = nlu_blank_fields()
        external_result["should_advance"] = False
        external_result["is_answer"] = False
        if nlu_request_timed_out(str(external_result.get("_timeout_or_error") or "")):
            reason = "external_nlu_timeout"
        return with_external_metadata(external_result, True, reason)
    if (
        local_intent in deterministic_guard_intents
        or local_intent in QUESTION_ONLY_INTENTS
        or (local_intent == "unclear" and (is_time_only_or_noise(transcript) or is_unclear_speech(transcript, current_state)))
        or (
            local_intent in deterministic_answer_intents
            and nlu_fields_have_value(local_fields)
        )
        ):
        local_result["_provider"] = "local_guard"
        return with_external_metadata(local_result, False, reason)
    local_result["_provider"] = "local_guard"
    return with_external_metadata(local_result, False, reason)


def is_resume_intent(text: str) -> bool:
    raw = repair_devanagari_mojibake(text).lower()
    value = compact_text(raw)
    resume_terms = [
        "okay", "ok", "continue", "haan bolo", "haan boliye", "ji boliye", "bolo", "boliye",
        "theek hai", "thik hai", "yes", "go ahead", "aage bolo", "aage batao", "haan", "ha",
        "sure", "go on", "proceed", "tell me", "ji", "yes please", "please go ahead",
        "aap bolo", "toh bolo", "to bolo", "yeah", "yep", "yup", "alright", "fine",
        "carry on", "ji haan", "yeah sure", "ok yes", "yes sure",
    ]
    words = value.split()
    if len(words) <= 4:
        for term in resume_terms:
            if value == term or re.search(r"\b" + re.escape(term) + r"\b", value):
                return True
    # Whole words avoid mistaking an ordinary Hindi question for a resume.
    devanagari_words = re.findall(r"[\u0900-\u097f]+", raw)
    if any(word in {"\u091c\u0940", "\u0939\u093e\u0901", "\u0939\u093e\u0902", "\u092c\u094b\u0932\u094b", "\u092c\u094b\u0932\u093f\u090f"} for word in devanagari_words):
        return True
    return any(phrase in raw for phrase in ("\u0906\u0917\u0947 \u092c\u094b\u0932\u094b", "\u0906\u0917\u0947 \u092c\u094b\u0932 \u0928\u093e"))


def has_qualification_capture(extracted: Dict[str, Any], current_fields: Dict[str, Any]) -> bool:
    qual_fields = [
        "business_category", "city_or_area", "current_lead_process", "pain_points",
        "service_interest", "urgency_timeline", "decision_maker_status", "callback_time",
        "early_callback_time", "busy_callback_requested",
        "already_running_ads", "salesperson_present", "monthly_lead_volume",
        "include_other_person", "demo_consultation_interest"
    ]
    for k in qual_fields:
        if k in extracted and extracted[k]:
            if isinstance(extracted[k], list):
                if not extracted[k]:
                    continue
                if set(extracted[k]) != set(current_fields.get(k) or []):
                    return True
            else:
                if extracted[k] != current_fields.get(k):
                    return True
    return False


def is_wrong_number(text: str) -> bool:
    value = compact_text(text)
    return includes_any(
        value,
        [
            "wrong number",
            "wrong call",
            "galat number",
            "galat call",
            "not for me",
            "wrong person",
            "galat number hai",
            "galat call hai",
        ]
    )


class Bot1StateController:
    def __init__(
        self,
        lead_id: str = "",
        agency_id: str = "",
        client_id: str = "",
        conversation_id: str = "",
        lead_name: str = "",
    ):
        self.lead_id = lead_id
        self.agency_id = agency_id
        self.client_id = client_id
        self.conversation_id = conversation_id
        self.lead_name = clean_lead_name(lead_name)
        self.brain = load_bot1_brain(client_id)
        self.fields = empty_fields()

        self.current_state = "opening_permission"
        self.history: List[Dict[str, Any]] = []
        self.exact_next_question = opening_permission_for(self.lead_name, english=True)
        self._stuck_state: Optional[str] = None
        self._stuck_count = 0
            
        self.answer_metadata: Dict[str, Any] = {}
        self._reset_answer_metadata()

    def _reset_answer_metadata(self) -> None:
        self.answer_metadata = {
            "answer": "",
            "answer_source": "",
            "resume_question": "",
            "faq_intent": "",
            "nlu_intent": "",
            "nlu_confidence": 0.0,
            "nlu_result": {},
            "nlu_provider": nlu_provider_name() if use_nlu_api() else "local_stub",
            "use_nlu_api": use_nlu_api(),
            "nlu_latency_ms": 0,
            "nlu_timeout_or_error": "",
            "used_openai_api": False,
            "external_nlu_model": "",
            "external_nlu_timeout": False,
            "external_nlu_candidate": False,
            "external_nlu_skip_reason": "",
            "external_nlu_latency_ms": 0,
            "local_router_confidence": 0.0,
            "pending_state": "",
            "speech_renderer_applied": True,
            "tts_pronunciation_cleanup_applied": True,
            "raw_user_transcript": "",
            "current_state_before": "",
            "current_state_after": "",
            "captured_fields_before": {},
            "captured_fields_after": {},
            "awaiting_continue_after_interruption": False,
            "spoken_reply": "",
            "call_id": self.conversation_id or self.lead_id,
            "faq_route_ms": 0,
            "llm_elapsed_ms": 0,
            "llm_timeout": False,
            "llm_eligible": False,
        }

    def _set_answer_metadata(
        self,
        *,
        answer: str,
        answer_source: str,
        resume_question: str,
        faq_intent: str,
        route_started_at: float,
        llm_eligible: bool = False,
    ) -> None:
        self.answer_metadata = {
            **self.answer_metadata,
            "answer": answer,
            "answer_source": answer_source,
            "resume_question": resume_question,
            "faq_intent": faq_intent,
            "faq_route_ms": max(
                0, int((time.perf_counter() - route_started_at) * 1000)
            ),
            "llm_elapsed_ms": 0,
            "llm_timeout": False,
            "llm_eligible": llm_eligible,
        }

    def _set_nlu_metadata(
        self,
        *,
        nlu_result: Dict[str, Any],
        raw_user_transcript: str,
        state_before: str,
        fields_before: Dict[str, Any],
    ) -> None:
        intent = str(nlu_result.get("intent") or "")
        skip_reason = str(nlu_result.get("_external_nlu_skip_reason") or "")
        if not skip_reason:
            if intent in {"do_not_call", "not_interested", "wrong_number", "busy", "hold"}:
                skip_reason = "clear_safety_control"
            elif intent in {"repeat", "continue"}:
                skip_reason = "repeat_request"
            elif nlu_fields_have_value(nlu_result.get("fields") or {}):
                skip_reason = "high_confidence_field_capture"
            else:
                skip_reason = external_nlu_env_skip_reason() or "no_api_needed"
        public_nlu = {
            key: deepcopy(value)
            for key, value in nlu_result.items()
            if not str(key).startswith("_")
        }
        self.answer_metadata.update(
            {
                "call_id": self.conversation_id or self.lead_id,
                "client_id": self.client_id,
                "use_nlu_api": use_nlu_api(),
                "nlu_provider": nlu_result.get("_provider") or (nlu_provider_name() if use_nlu_api() else "local_stub"),
                "nlu_latency_ms": int(nlu_result.get("_latency_ms") or 0),
                "external_nlu_latency_ms": int(nlu_result.get("_latency_ms") or 0),
                "nlu_timeout_or_error": str(nlu_result.get("_timeout_or_error") or ""),
                "used_openai_api": str(nlu_result.get("_provider") or "").lower() == "openai",
                "external_nlu_model": (
                    nlu_model_name("openai")
                    if str(nlu_result.get("_provider") or "").lower() == "openai"
                    else ""
                ),
                "external_nlu_timeout": nlu_request_timed_out(
                    str(nlu_result.get("_timeout_or_error") or "")
                ),
                "external_nlu_candidate": bool(
                    nlu_result.get("_external_nlu_candidate", False)
                ),
                "external_nlu_skip_reason": str(
                    skip_reason
                ),
                "local_router_confidence": float(
                    nlu_result.get("_local_router_confidence")
                    or nlu_result.get("confidence")
                    or 0.0
                ),
                "pending_state": str(
                    self.fields.get("pending_state_before_brain")
                    or state_before
                    or self.current_state
                ),
                "raw_user_transcript": raw_user_transcript,
                "nlu_result": public_nlu,
                "nlu_intent": intent,
                "nlu_confidence": float(nlu_result.get("confidence") or 0.0),
                "current_state_before": state_before,
                "captured_fields_before": deepcopy(fields_before),
            }
        )

    def _build_response(self) -> Dict[str, Any]:
        # This is the controller's sole response boundary. It also covers
        # response() calls with no new transcript, such as the opening line.
        self.exact_next_question = build_natural_response(self.exact_next_question)
        scheduling_allowed = qualification_gate_complete(self.fields)
        conversation_completed = bool(self.fields.get("conversation_completed"))
        should_end_call = conversation_completed or self.current_state in {
            "call_summary",
            "completed",
        }
        response = {
            "lead_id": self.lead_id,
            "agency_id": self.agency_id,
            "client_id": self.client_id,
            "conversation_id": self.conversation_id,
            "current_state": self.current_state,
            "captured_fields": deepcopy(self.fields),
            "missing_required_field": missing_required_field(self.fields),
            "exact_next_question": self.exact_next_question,
            "scheduling_allowed": scheduling_allowed,
            "conversation_completed": conversation_completed,
            "should_end_call": should_end_call,
            "end_call": should_end_call,
            "bot1_handoff": build_bot1_handoff(self.fields, self.current_state),
            "history": deepcopy(self.history),
        }
        self.answer_metadata.update(
            {
                "current_state_after": self.current_state,
                "captured_fields_after": deepcopy(self.fields),
                "awaiting_continue_after_interruption": bool(
                    self.fields.get("awaiting_continue_after_interruption")
                ),
                "spoken_reply": self.exact_next_question,
                "speech_renderer_applied": True,
                "tts_pronunciation_cleanup_applied": True,
            }
        )
        response.update(deepcopy(self.answer_metadata))
        return response

    def response(self) -> Dict[str, Any]:
        return self._build_response()

    def _record_and_return(self, user_text: str, bot_text: str, intent: str = "") -> Dict[str, Any]:
        bot_text = build_natural_response(bot_text, speech_intent=intent)
        if not self.answer_metadata.get("answer_source"):
            provider = str(self.answer_metadata.get("nlu_provider") or "")
            if provider == "openai":
                source = "openai_nlu_classified"
            elif intent in QUESTION_ONLY_INTENTS or intent in {
                "busy",
                "hold",
                "wrong_number",
                "do_not_call",
                "not_interested",
                "decision_not_ready",
                "unclear",
                "safe_fallback",
                "continue",
                "repeat",
                "partial",
                "language_switch",
            }:
                source = "local_guard"
            else:
                source = "fixed_controller"
            self.answer_metadata["answer_source"] = source
        self.history.extend(
            [
                {"speaker": "user", "text": user_text},
                {
                    "speaker": "bot",
                    "text": bot_text,
                    "state": self.current_state,
                    "intent": intent,
                },
            ]
        )
        self.exact_next_question = bot_text
        response = self._build_response()
        logger.info(
            "BOT1_EXTERNAL_NLU candidate=%s skip_reason=%s used_openai_api=%s answer_source=%s timeout=%s external_nlu_latency_ms=%s local_router_confidence=%s pending_state=%s speech_renderer_applied=%s tts_pronunciation_cleanup_applied=%s",
            bool(response.get("external_nlu_candidate", False)),
            response.get("external_nlu_skip_reason", ""),
            bool(response.get("used_openai_api", False)),
            response.get("answer_source", ""),
            bool(response.get("external_nlu_timeout", False)),
            int(response.get("external_nlu_latency_ms", 0) or 0),
            float(response.get("local_router_confidence", 0.0) or 0.0),
            response.get("pending_state", ""),
            bool(response.get("speech_renderer_applied", False)),
            bool(response.get("tts_pronunciation_cleanup_applied", False)),
        )
        return response

    def _resolve_language(self, text: str) -> str:
        """Single gate for the call's spoken language. An EXPLICIT request
        ("talk in Hindi" / "English please") always switches and locks it.
        Otherwise the established language is held, so noisy per-turn STT can
        never flip the call mid-conversation. The language is established
        (locked) on the first turn that carries a confident language signal;
        until then the opening language (english) is kept. Idempotent within a
        turn, so it is safe to call at every language-decision site."""
        current = str(self.fields.get("lead_language") or "english")
        requested = requested_language(text)
        if requested:
            self.fields["lead_language"] = requested
            self.fields["language_locked"] = True
            return requested
        if self.fields.get("language_locked"):
            return current
        established = confident_language(text)
        if established:
            self.fields["lead_language"] = established
            self.fields["language_locked"] = True
            return established
        return current

    def _advance_with_nlu(self, user_text: str) -> Dict[str, Any]:
        self._reset_answer_metadata()
        route_started_at = time.perf_counter()
        turn = normalize_bot1_turn(user_text, self.current_state)
        text = str(turn["text"])
        if self.current_state == "confirm_enquiry":
            self.current_state = "opening_permission"
        if self.current_state in {"callback_time", "callback_or_demo"}:
            self.current_state = "scheduling"
        if self.current_state == "call_summary":
            self.current_state = "completed"

        scrub_fragment_fields(self.fields)
        if (
            flow_index(self.current_state) > flow_index("current_process")
            and not self.fields.get("current_lead_process")
            # Reopen ONLY when the process stage is genuinely unanswered.
            # "Mostly by myself" is captured as salesperson_present, leaving
            # current_lead_process empty — reopening then hijacks the lead's
            # NEXT answer (their pain) as a late process answer.
            and not self.fields.get("already_running_ads")
            and not self.fields.get("salesperson_present")
            and is_answer_to_pending_question(text, "current_process")
        ):
            self.current_state = "current_process"
        state_before = self.current_state
        fields_before = deepcopy(self.fields)

        if self.current_state == "completed":
            self.fields["conversation_completed"] = True
            self.fields["awaiting_continue_after_interruption"] = False
            # Honour a late language-switch request ("Can we talk in Hindi?"
            # after the callback is set) so the closing line is spoken in the
            # lead's language instead of ignoring them at the very end.
            late_language_request = requested_language(text)
            if late_language_request:
                self.fields["lead_language"] = late_language_request
                self.fields["language_locked"] = True
                self.exact_next_question = combine_answer_and_question(
                    language_switch_ack(late_language_request),
                    question_for("completed", self.fields, self.history),
                )
            else:
                self.exact_next_question = question_for("completed", self.fields, self.history)
            self._set_nlu_metadata(
                nlu_result=nlu_result_template(intent="unclear", needs_clarification=False),
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            return self._record_and_return(text, self.exact_next_question, "completed")

        # The first caller turn is often a telephony announcement or a short
        # permission signal. Handle both synchronously before language, repeat,
        # low-signal, or optional external-NLU routing can misclassify them.
        if self.current_state in {"opening_permission", "confirm_enquiry"}:
            if is_system_recording_announcement(text):
                nlu_result = nlu_result_template(
                    intent="system_announcement",
                    confidence=1.0,
                    provider="local_guard",
                )
                nlu_result["_external_nlu_candidate"] = False
                nlu_result["_external_nlu_skip_reason"] = "system_announcement"
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text,
                    repeat_question_for("opening_permission", self.fields, self.history),
                    "system_announcement",
                )
            if is_opening_permission_continue(text):
                self.fields["enquiry_confirmed"] = True
                self.fields["lead_language"] = self._resolve_language(text)
                self.fields["awaiting_continue_after_interruption"] = False
                self.fields["awaiting_resume_after_brain"] = False
                self.fields["pending_state_before_brain"] = ""
                self.fields["last_brain_intent"] = ""
                self.current_state = "business_understanding"
                nlu_result = nlu_result_template(
                    intent="continue",
                    confidence=1.0,
                    provider="local_guard",
                )
                nlu_result["_external_nlu_candidate"] = False
                nlu_result["_external_nlu_skip_reason"] = "opening_permission_continue"
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                reply = (
                    question_for("business_understanding", self.fields, self.history)
                    if self.fields.get("lead_language") == "english"
                    else OPENING_PERMISSION_CONFIRMED_REPLY
                )
                return self._record_and_return(text, reply, "continue")
            if is_repeat_intent(text):
                nlu_result = nlu_result_template(
                    intent="repeat",
                    is_question=True,
                    confidence=1.0,
                    provider="local_guard",
                )
                nlu_result["_external_nlu_candidate"] = False
                nlu_result["_external_nlu_skip_reason"] = "repeat_request"
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text,
                    ENGLISH_OPENING_PERMISSION
                    if self.fields.get("lead_language") == "english"
                    else OPENING_PERMISSION,
                    "repeat",
                )
            if is_opening_greeting_or_connection_check(text):
                self._set_nlu_metadata(
                    nlu_result=nlu_result_template(
                        intent="greeting", confidence=1.0, provider="local_guard"
                    ),
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                reply = (
                    "Namaste, main Riva bol rahi hoon Next In Wave se. Aap meri "
                    "awaaz sun pa rahe hain? Kya abhi do minute baat kar sakte hain?"
                    if self.fields.get("lead_language") == "hinglish"
                    else "Hi, this is Riva from Next In Wave. Can you hear me okay? "
                    "Is now a good time to talk?"
                )
                return self._record_and_return(text, reply, "greeting")

        # Caller identity, call-purpose, and lead-source questions must never
        # take the optional external-NLU route. They can arrive at any point
        # in the flow, including alongside a valid answer to the current
        # preset question. Capture only those local fields, answer locally,
        # and immediately resume the appropriate preset question.
        basic_caller_intent = detect_question_only_intent(text)
        if (
            basic_caller_intent in BASIC_CALLER_INTENTS
            and not is_do_not_contact(text)
            and not is_wrong_number(text)
            and not is_not_interested(text)
            and not is_busy_lead(text)
            and not is_hold_intent(text)
        ):
            local_fields = _local_nlu_fields(text, self.current_state)
            has_local_fields = nlu_fields_have_value(local_fields)
            language = self._resolve_language(text)
            self.fields["lead_language"] = language

            if self.current_state in {"opening_permission", "confirm_enquiry"}:
                # A caller question at the permission opening is an invitation
                # to explain the call, then proceed with the first preset
                # business question in the very same turn.
                self.fields["enquiry_confirmed"] = True
                self.current_state = "business_understanding"

            if has_local_fields:
                self.fields = merge_fields(self.fields, local_fields)
                next_state = earliest_missing_state(self.fields)
                if (
                    flow_index(next_state) >= 0
                    and flow_index(state_before) >= 0
                    and flow_index(next_state) < flow_index(state_before)
                    and current_state_capture_satisfied(state_before, self.fields)
                ):
                    next_state = next_logical_state_after_capture(
                        state_before, self.fields
                    )
                self.current_state = next_state

            self.fields["awaiting_continue_after_interruption"] = False
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            resume_question = question_for(
                self.current_state, self.fields, self.history
            )
            answer = fixed_answer(basic_caller_intent, language)
            nlu_result = nlu_result_template(
                intent=basic_caller_intent,
                is_question=True,
                is_answer=has_local_fields,
                fields=local_fields,
                confidence=1.0,
                should_advance=has_local_fields,
                provider="local_guard",
            )
            nlu_result["_external_nlu_candidate"] = False
            nlu_result["_external_nlu_skip_reason"] = "basic_caller_question"
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_guard",
                resume_question=resume_question,
                faq_intent=basic_caller_intent,
                route_started_at=route_started_at,
                llm_eligible=False,
            )
            return self._record_and_return(
                text,
                combine_answer_and_question(answer, resume_question),
                basic_caller_intent,
            )

        if (
            self.fields.get("awaiting_continue_after_interruption")
            and is_resume_intent(text)
            and not requested_language(text)
        ):
            resume_state = (
                self.fields.get("pending_state_before_brain")
                or self.current_state
            )
            self.current_state = resume_state
            self.fields["awaiting_continue_after_interruption"] = False
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            nlu_result = nlu_result_template(
                intent="continue",
                confidence=1.0,
                provider="local_guard",
            )
            nlu_result["_external_nlu_candidate"] = False
            nlu_result["_external_nlu_skip_reason"] = "interruption_resume"
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            return self._record_and_return(
                text,
                resume_question_after_faq(
                    self.current_state, self.fields, self.history
                ),
                "continue",
            )

        language_request = requested_language(text)
        if language_request:
            self.fields["lead_language"] = language_request
            self.fields["language_locked"] = True
            if self.current_state in {"opening_permission", "confirm_enquiry"}:
                self.current_state = earliest_missing_state(self.fields)
            next_question = combine_answer_and_question(
                language_switch_ack(language_request),
                question_for(self.current_state, self.fields, self.history),
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result_template(
                    intent="continue" if self.current_state == "business_understanding" else "unclear",
                    confidence=0.92,
                    provider="local_stub",
                ),
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            return self._record_and_return(text, next_question, "language_switch")

        if is_already_asked_complaint(text) and self.current_state not in {
            "opening_permission", "confirm_enquiry",
        }:
            # The lead is telling us we repeated ourselves. Own it briefly and
            # continue with the SHORT form of the pending question — never a
            # services answer, never the full scripted question again.
            english = self.fields.get("lead_language") == "english"
            apology = (
                "You're right — sorry about that. "
                if english
                else "Aap sahi keh rahe hain — maaf kijiye. "
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result_template(
                    intent="repeat", confidence=1.0, provider="local_guard"
                ),
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            return self._record_and_return(
                text,
                apology + continuation_question_for(self.current_state, self.fields),
                "already_asked",
            )

        # Compound "answer + how-question": the lead answers AND asks to
        # understand the service in the same breath ("Leads are cold — and how
        # do you solve that?" / "we handle full marketing, how do you do it?").
        # Answer briefly, capture the answer, then continue — never drop the
        # question. need_discovery has its own service-selection branch below.
        if self.current_state in {
            "current_process", "pain_points", "volume_urgency", "decision_readiness",
        }:
            compound_faq = detect_off_flow_question_intent(text, self.current_state)
            if compound_faq not in SERVICE_EXPLANATION_INTENTS and anaphoric_service_question(text):
                # "usme aap kya karte ho?" right after picking a service —
                # resolve the pronoun to the service they just selected.
                picked = [s for s in (self.fields.get("service_interest") or [])]
                if picked:
                    compound_faq = SERVICE_TO_EXPLANATION_INTENT.get(
                        picked[-1], "service_process"
                    )
            if compound_faq in SERVICE_EXPLANATION_INTENTS:
                language = str(self.fields.get("lead_language") or "english")
                compound_fields = _local_nlu_fields(text, self.current_state)
                answer = off_flow_question_reply(compound_faq, language) or fixed_or_brain_answer(
                    answer_intent=compound_faq,
                    intent=compound_faq,
                    text=text,
                    brain=self.brain,
                    language=language,
                    as_off_flow=True,
                )
                if nlu_fields_have_value(compound_fields):
                    # Compound: answer their question AND capture their answer,
                    # then move on to the next question.
                    self.fields = merge_fields(self.fields, compound_fields)
                    next_state = earliest_missing_state(self.fields)
                else:
                    # Pure question: answer it, then re-ask the SAME question so
                    # the flow doesn't stall or advance without their answer.
                    next_state = self.current_state
                self.fields["awaiting_continue_after_interruption"] = False
                self.current_state = next_state
                self._set_nlu_metadata(
                    nlu_result=nlu_result_template(
                        intent="answer_with_faq",
                        is_question=True,
                        is_answer=nlu_fields_have_value(compound_fields),
                        confidence=1.0,
                        provider="local_guard",
                    ),
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text,
                    combine_answer_and_question(
                        answer,
                        question_for(next_state, self.fields, self.history),
                    ),
                    "answer_with_faq",
                )

        if (
            is_low_signal_transcript(text)
            and not has_unsupported_script(text)
            and not (
                self.fields.get("awaiting_continue_after_interruption")
                and is_resume_intent(text)
                and external_nlu_enabled()
            )
        ):
            self.fields["pending_partial_prompted"] = False
            if is_resume_intent(text):
                nlu_result = nlu_result_template(
                    intent="continue",
                    confidence=1.0,
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                if self.current_state in {"opening_permission", "confirm_enquiry"}:
                    self.current_state = earliest_missing_state(self.fields)
                    reply = question_for(self.current_state, self.fields, self.history)
                else:
                    reply = continuation_question_for(self.current_state, self.fields)
                return self._record_and_return(text, reply, "continue")
            nlu_result = nlu_result_template(
                intent="repeat",
                is_question=True,
                is_answer=False,
                fields=nlu_blank_fields(),
                confidence=1.0,
                should_advance=False,
                needs_clarification=False,
                provider="local_guard",
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            if is_repeat_intent(text):
                # A bare "What?" / "Kya?" asks us to SAY IT AGAIN — re-deliver
                # the pending question instead of apologising that we didn't
                # catch them (we heard them fine; they didn't hear us).
                return self._record_and_return(
                    text,
                    repeat_question_for(self.current_state, self.fields, self.history),
                    "repeat",
                )
            return self._record_and_return(
                text,
                ENGLISH_UNCLEAR_REPLY
                if self.fields.get("lead_language") == "english"
                else UNCLEAR_REPLY,
                "repeat",
            )

        if is_incomplete_speech_turn(text) and not nlu_fields_have_value(
            _local_nlu_fields(text, self.current_state)
        ):
            # Only treat a turn as "unfinished" when it carries NO usable
            # answer — "All of them are problem for us" sounds trailing but IS
            # the pain answer; asking them to finish loses the capture.
            prompted = bool(self.fields.get("pending_partial_prompted"))
            self.fields["pending_partial_prompted"] = True
            nlu_result = nlu_result_template(
                intent="partial",
                is_question=False,
                is_answer=False,
                fields=nlu_blank_fields(),
                confidence=1.0,
                should_advance=False,
                needs_clarification=False,
                provider="local_guard",
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            # Never reply with silence — a second fragment still gets a short
            # "I'm listening" so the line never goes dead on the caller.
            partial_reply = (
                ("I'm listening — take your time."
                 if self.fields.get("lead_language") == "english"
                 else "Ji, main sun rahi hoon — aap aaram se boliye.")
                if prompted
                else (
                    ENGLISH_PARTIAL_CONTINUATION_REPLY
                    if self.fields.get("lead_language") == "english"
                    else PARTIAL_CONTINUATION_REPLY
                )
            )
            return self._record_and_return(
                text, partial_reply, "partial"
            )

        self.fields["pending_partial_prompted"] = False

        if self.current_state == "volume_urgency":
            pending_partial = str(
                self.fields.get("pending_volume_urgency_partial") or ""
            )
            suspicious_volume = suspicious_monthly_lead_volume(text)
            if not suspicious_volume:
                # Phone STT garbles "40 to 60" into "4K to 6K" / "5 PM" into
                # "5K". A thousands-scale lead volume from a small business is
                # almost always that garble — confirm ONCE before capturing.
                attempts = self.fields.setdefault("clarification_attempts", {})
                scaled = re.search(
                    r"\b(\d+(?:\.\d+)?)\s*(?:k|thousand|hazar|hazaar)\b", normalize(text)
                )
                if scaled and not attempts.get("volume_scale"):
                    attempts["volume_scale"] = 1
                    suspicious_volume = f"{scaled.group(1)}k"
            if suspicious_volume:
                nlu_result = nlu_result_template(
                    intent="repeat",
                    is_question=True,
                    is_answer=False,
                    fields=nlu_blank_fields(),
                    confidence=1.0,
                    should_advance=False,
                    needs_clarification=False,
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text,
                    volume_scale_confirmation_reply(
                        suspicious_volume,
                        english=self.fields.get("lead_language") == "english",
                    ),
                    "repeat",
                )
            if is_volume_partial_fragment(text):
                self.fields["pending_volume_urgency_partial"] = volume_partial_with_context(
                    pending_partial, text
                )
                prompted = bool(self.fields.get("pending_volume_urgency_prompted"))
                self.fields["pending_volume_urgency_prompted"] = True
                nlu_result = nlu_result_template(
                    intent="partial",
                    is_question=False,
                    is_answer=False,
                    fields=nlu_blank_fields(),
                    confidence=1.0,
                    should_advance=False,
                    needs_clarification=False,
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                reply = (
                    ("I'm listening — take your time."
                     if self.fields.get("lead_language") == "english"
                     else "Ji, main sun rahi hoon — aap aaram se boliye.")
                    if prompted
                    else (
                        ENGLISH_VOLUME_PARTIAL_CONTINUATION_REPLY
                        if self.fields.get("lead_language") == "english"
                        else VOLUME_PARTIAL_CONTINUATION_REPLY
                    )
                )
                return self._record_and_return(text, reply, "partial")

            if has_unsupported_script(text) or is_invalid_volume_urgency_input(text):
                updated_partial = volume_partial_with_context(pending_partial, text)
                if updated_partial:
                    self.fields["pending_volume_urgency_partial"] = updated_partial
                if volume_partial_has_range(updated_partial):
                    _nums = re.findall(r"\d+", str(updated_partial or ""))
                    _rng = (
                        f"{_nums[0]}-{_nums[1]}" if len(_nums) >= 2
                        else (_nums[0] if _nums else "")
                    )
                    if self.fields.get("lead_language") == "english":
                        reply = (
                            f"Did you mean around {_rng} leads, or starting in {_rng} days?"
                            if _rng
                            else ENGLISH_VOLUME_RANGE_CONFIRMATION_REPLY
                        )
                    else:
                        reply = (
                            f"Aap {_rng} leads bol rahe hain ya {_rng} din me start karna chahte hain?"
                            if _rng
                            else VOLUME_RANGE_CONFIRMATION_REPLY
                        )
                else:
                    reply = (
                        ENGLISH_VOLUME_SIMPLIFIED_QUESTION
                        if self.fields.get("lead_language") == "english"
                        else VOLUME_SIMPLIFIED_QUESTION
                    )
                nlu_result = nlu_result_template(
                    intent="repeat",
                    is_question=True,
                    is_answer=False,
                    fields=nlu_blank_fields(),
                    confidence=1.0,
                    should_advance=False,
                    needs_clarification=False,
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(text, reply, "repeat")

        # A service selection is a deterministic field answer. Only an
        # explicit follow-up such as "isme kya milega" earns a short answer;
        # otherwise move directly to the next preset question.
        selected_services = detect_service_interest(text, self.current_state)
        explicit_service_intent = hinglish_business_answer_intent(text)
        if (
            self.current_state == "need_discovery"
            and selected_services
            and is_explicit_service_selection(text, explicit_service_intent)
        ):
            language = self._resolve_language(text)
            self.fields["service_interest"] = selected_services
            self.fields["lead_language"] = language
            self.fields["awaiting_continue_after_interruption"] = False
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            self.current_state = "current_process"
            next_question = question_for(
                self.current_state, self.fields, self.history
            )
            asks_for_explanation = is_explicit_service_explanation_request(text)
            answer_intent = explicit_service_intent or "services"
            answer = (
                fixed_answer(answer_intent, language)
                if asks_for_explanation
                else ""
            )
            nlu_result = nlu_result_template(
                intent="answer_need_discovery",
                is_question=asks_for_explanation,
                is_answer=True,
                fields={
                    **nlu_blank_fields(),
                    "service_interest": selected_services,
                },
                confidence=1.0,
                should_advance=True,
                provider="local_guard",
            )
            nlu_result["_external_nlu_candidate"] = False
            nlu_result["_external_nlu_skip_reason"] = "service_selection"
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_guard",
                resume_question=next_question,
                faq_intent=answer_intent if asks_for_explanation else "",
                route_started_at=route_started_at,
                llm_eligible=False,
            )
            return self._record_and_return(
                text,
                combine_answer_and_question(answer, next_question),
                "answer_need_discovery",
            )

        is_hindi_script_turn = bool(re.search(r"[\u0900-\u097f]", text))

        service_question_intent = ""
        if is_hindi_script_turn and self._resolve_language(text) != "english":
            service_question_intent = deterministic_hinglish_service_question(
                text, self.current_state
            )
        if service_question_intent:
            answer = HINGLISH_SAFE_ANSWER_BANK[service_question_intent]
            resume_question = continuation_question_for(
                self.current_state, self.fields
            )
            nlu_result = nlu_result_template(
                intent=service_question_intent,
                is_question=True,
                confidence=1.0,
                provider="local_guard",
            )
            nlu_result["_external_nlu_candidate"] = False
            nlu_result["_external_nlu_skip_reason"] = "deterministic_service_question"
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            self.fields["lead_language"] = self._resolve_language(text)
            self.fields["awaiting_continue_after_interruption"] = True
            self.fields["pending_state_before_brain"] = self.current_state
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_guard",
                resume_question=resume_question,
                faq_intent=service_question_intent,
                route_started_at=route_started_at,
                llm_eligible=False,
            )
            return self._record_and_return(
                text,
                combine_answer_and_question(answer, resume_question),
                service_question_intent,
            )

        if (
            is_repeat_intent(text)
            or is_live_fragment(text, self.current_state)
            or has_unsupported_script(text)
            or (
                self.current_state not in {"opening_permission", "confirm_enquiry"}
                and (
                    is_acknowledgement_without_answer(text)
                    or is_non_flow_chitchat(text)
                )
            )
            or (
                self.current_state == "volume_urgency"
                and is_invalid_volume_urgency_input(text)
            )
        ):
            next_question = repeat_question_for(
                self.current_state, self.fields, self.history
            )
            nlu_result = nlu_result_template(
                intent="repeat",
                is_question=True,
                is_answer=False,
                fields=nlu_blank_fields(),
                confidence=1.0,
                should_advance=False,
                needs_clarification=False,
                provider="local_guard",
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            return self._record_and_return(text, next_question, "repeat")

        if self.current_state in {"decision_readiness", "scheduling"}:
            if decision_response_is_ambiguous(text):
                nlu_result = nlu_result_template(
                    intent="unclear",
                    is_question=True,
                    is_answer=False,
                    fields=nlu_blank_fields(),
                    confidence=1.0,
                    should_advance=False,
                    needs_clarification=True,
                    clarification_reason="ambiguous_decision_maker",
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text,
                    ENGLISH_DECISION_CLARIFICATION_REPLY
                    if self.fields.get("lead_language") == "english"
                    else DECISION_CLARIFICATION_REPLY,
                    "unclear",
                )
            if (
                self.current_state == "scheduling"
                and decision_status_from_response(text) == "decision_maker_unavailable"
            ):
                self.fields["decision_maker_status"] = "decision_maker_unavailable"
                self.fields["include_other_person"] = "yes"
                self.fields["conversation_completed"] = False
                nlu_result = nlu_result_template(
                    intent="answer_decision_readiness",
                    is_question=False,
                    is_answer=True,
                    fields=nlu_blank_fields(),
                    confidence=1.0,
                    should_advance=False,
                    needs_clarification=False,
                    provider="local_guard",
                )
                self._set_nlu_metadata(
                    nlu_result=nlu_result,
                    raw_user_transcript=text,
                    state_before=state_before,
                    fields_before=fields_before,
                )
                return self._record_and_return(
                    text, DECISION_MAKER_CALLBACK_REPLY, "answer_decision_readiness"
                )

        if detect_decision_not_ready(text):
            self.fields["decision_maker_status"] = ""
            self.fields["include_other_person"] = ""
            self.fields["awaiting_continue_after_interruption"] = False
            nlu_result = nlu_result_template(
                intent="decision_not_ready",
                is_question=False,
                is_answer=True,
                fields=nlu_blank_fields(),
                confidence=1.0,
                should_advance=False,
                needs_clarification=False,
                provider="local_guard",
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            decision_reply = combine_answer_and_question(
                ENGLISH_DECISION_NOT_READY_REPLY
                if self.fields.get("lead_language") == "english"
                else DECISION_NOT_READY_REPLY,
                continuation_question_for(self.current_state, self.fields),
            )
            return self._record_and_return(text, decision_reply, "decision_not_ready")

        pending_priority = self.fields.get("pending_state_before_brain") or self.current_state
        nlu_result = classify_with_nlu(
            text,
            self.current_state,
            deepcopy(self.fields),
            pending_priority,
        )
        self._set_nlu_metadata(
            nlu_result=nlu_result,
            raw_user_transcript=text,
            state_before=state_before,
            fields_before=fields_before,
        )

        intent = str(nlu_result.get("intent") or "")
        legacy_faq_intent = str(nlu_result.get("_legacy_faq_intent") or "")
        legacy_off_flow_intent = str(nlu_result.get("_legacy_off_flow_intent") or "")
        nlu_fields = deepcopy(nlu_result.get("fields") or nlu_blank_fields())
        local_capture_fields = deepcopy(
            nlu_result.get("_local_capture_fields") or nlu_blank_fields()
        )
        if (
            str(nlu_result.get("_provider") or "").lower() == "openai"
            and nlu_fields_have_value(local_capture_fields)
        ):
            nlu_fields = local_capture_fields
        has_fields = nlu_fields_have_value(nlu_fields)
        question_language = self._resolve_language(text)
        pure_question = intent in QUESTION_ONLY_INTENTS and not has_fields
        nlu_answer_source = (
            "openai_nlu_classified"
            if str(nlu_result.get("_provider") or "").lower() == "openai"
            else "local_guard"
        )
        if not pure_question and not (
            str(nlu_result.get("_provider") or "").lower() == "openai"
            and not has_fields
        ):
            self.fields["lead_language"] = question_language

        if intent == "busy" and not is_busy_lead(text):
            nlu_result = nlu_result_template(
                intent="repeat",
                is_question=True,
                is_answer=False,
                fields=nlu_blank_fields(),
                confidence=1.0,
                should_advance=False,
                needs_clarification=False,
                provider="local_guard",
            )
            self._set_nlu_metadata(
                nlu_result=nlu_result,
                raw_user_transcript=text,
                state_before=state_before,
                fields_before=fields_before,
            )
            if is_repeat_intent(text):
                # A bare "What?" / "Kya?" asks us to SAY IT AGAIN — re-deliver
                # the pending question instead of apologising that we didn't
                # catch them (we heard them fine; they didn't hear us).
                return self._record_and_return(
                    text,
                    repeat_question_for(self.current_state, self.fields, self.history),
                    "repeat",
                )
            return self._record_and_return(
                text,
                ENGLISH_UNCLEAR_REPLY
                if self.fields.get("lead_language") == "english"
                else UNCLEAR_REPLY,
                "repeat",
            )

        external_answer = language_safe_short_answer(
            str(nlu_result.get("suggested_short_answer") or ""),
            intent,
            text,
            question_language,
        )
        is_correction = (
            is_correction_or_challenge(text)
            or bool(nlu_result.get("is_correction"))
            or intent == "correction"
        )
        if is_correction:
            resume_question = continuation_question_for(self.current_state, self.fields)
            answer = external_answer or "Haan, samajh gayi. Maine woh point galat pick kiya."
            self.fields["awaiting_continue_after_interruption"] = False
            self._set_answer_metadata(
                answer=answer,
                answer_source=nlu_answer_source,
                resume_question=resume_question,
                faq_intent="correction",
                route_started_at=route_started_at,
                llm_eligible=bool(nlu_result.get("_external_nlu_candidate")),
            )
            return self._record_and_return(
                text,
                combine_answer_and_question(answer, resume_question),
                "correction",
            )

        if (
            str(nlu_result.get("_provider") or "").lower() == "openai"
            and external_answer
            and bool(nlu_result.get("should_answer_now"))
            and (
                bool(nlu_result.get("is_user_question"))
                or intent in {"contextual_question", "ambiguous"}
            )
        ):
            if has_fields:
                # Merge only the controller's local capture before responding
                # to the API-classified business question.
                self.fields["lead_language"] = question_language
                self.fields = merge_fields(self.fields, nlu_fields)
                next_state = earliest_missing_state(self.fields)
                if (
                    flow_index(next_state) >= 0
                    and flow_index(state_before) >= 0
                    and flow_index(next_state) < flow_index(state_before)
                    and current_state_capture_satisfied(state_before, self.fields)
                ):
                    next_state = next_logical_state_after_capture(
                        state_before, self.fields
                    )
                self.current_state = next_state
                self.fields["awaiting_continue_after_interruption"] = False
                self.fields["pending_state_before_brain"] = ""
                resume_question = question_for(
                    self.current_state, self.fields, self.history
                )
            else:
                resume_question = continuation_question_for(
                    self.current_state, self.fields
                )
                self.fields["awaiting_continue_after_interruption"] = True
                self.fields["pending_state_before_brain"] = self.current_state
            self._set_answer_metadata(
                answer=external_answer,
                answer_source="openai_nlu_classified",
                resume_question=resume_question,
                faq_intent=intent,
                route_started_at=route_started_at,
                llm_eligible=True,
            )
            return self._record_and_return(
                text,
                combine_answer_and_question(external_answer, resume_question),
                intent,
            )

        # A meaningful Hindi/Hinglish service question must not degrade to the
        # unclear fallback merely because the optional API route timed out.
        if (
            nlu_request_timed_out(str(nlu_result.get("_timeout_or_error") or ""))
            and question_language != "english"
        ):
            fallback_intent = hinglish_business_answer_intent(text, intent)
            if fallback_intent:
                answer = HINGLISH_SAFE_ANSWER_BANK[fallback_intent]
                resume_question = continuation_question_for(
                    self.current_state, self.fields
                )
                self.fields["awaiting_continue_after_interruption"] = True
                self.fields["pending_state_before_brain"] = self.current_state
                self._set_answer_metadata(
                    answer=answer,
                    answer_source="local_timeout_fallback",
                    resume_question=resume_question,
                    faq_intent=fallback_intent,
                    route_started_at=route_started_at,
                    llm_eligible=True,
                )
                return self._record_and_return(
                    text,
                    combine_answer_and_question(answer, resume_question),
                    fallback_intent,
                )

        if nlu_result.get("needs_clarification") and intent not in {
            "busy",
            "hold",
            "wrong_number",
            "do_not_call",
            "not_interested",
            "decision_not_ready",
        }:
            reply = clarification_reply_for(self.current_state, self.fields.get("lead_language") or "english")
            return self._record_and_return(text, reply, "unclear")

        if intent == "do_not_call":
            self.fields["disposition"] = "do_not_contact"
            self.fields["do_not_contact"] = True
            self.fields["conversation_completed"] = True
            self.fields["awaiting_continue_after_interruption"] = False
            self.current_state = "completed"
            return self._record_and_return(text, question_for("completed", self.fields, self.history), intent)

        if intent == "wrong_number":
            self.fields["disposition"] = "wrong_number"
            self.fields["do_not_contact"] = True
            self.fields["conversation_completed"] = True
            self.fields["awaiting_continue_after_interruption"] = False
            self.current_state = "completed"
            return self._record_and_return(text, question_for("completed", self.fields, self.history), intent)

        if intent == "not_interested":
            self.fields["disposition"] = "not_interested"
            self.fields["conversation_completed"] = True
            self.fields["awaiting_continue_after_interruption"] = False
            self.current_state = "completed"
            return self._record_and_return(text, question_for("completed", self.fields, self.history), intent)

        if intent == "busy":
            self.fields["busy_callback_requested"] = True
            callback_time = nlu_fields.get("callback_time") or detect_callback_time(text, self.current_state)
            if callback_time:
                self.fields["callback_time"] = callback_time
                self.fields["conversation_completed"] = True
                self.fields["awaiting_continue_after_interruption"] = False
                self.current_state = "completed"
                if self.fields.get("lead_language") == "english":
                    return self._record_and_return(text, "Sure, callback time noted. Our team will connect with you. Thank you.", intent)
                return self._record_and_return(text, "Bilkul, usi time par hamari team aapko call karegi. Aapka time dene ke liye shukriya.", intent)
            self.fields["pending_state_before_brain"] = self.current_state
            question = ENGLISH_BUSY_CALLBACK_QUESTION if self.fields.get("lead_language") == "english" else BUSY_CALLBACK_QUESTION
            return self._record_and_return(text, question, intent)

        if intent == "hold":
            reply = ENGLISH_HOLD_REPLY if self.fields.get("lead_language") == "english" else HOLD_REPLY
            return self._record_and_return(text, reply, intent)

        if intent == "decision_not_ready":
            self.fields["awaiting_continue_after_interruption"] = False
            decision_reply = combine_answer_and_question(
                ENGLISH_DECISION_NOT_READY_REPLY
                if self.fields.get("lead_language") == "english"
                else DECISION_NOT_READY_REPLY,
                continuation_question_for(self.current_state, self.fields),
            )
            return self._record_and_return(text, decision_reply, intent)

        if self.fields.get("awaiting_continue_after_interruption") and intent == "continue":
            resume_state = self.fields.get("pending_state_before_brain") or self.current_state
            self.fields["awaiting_continue_after_interruption"] = False
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            if resume_state in {"opening_permission", "confirm_enquiry"}:
                self.current_state = earliest_missing_state(self.fields)
                next_question = question_for(self.current_state, self.fields, self.history)
                return self._record_and_return(text, next_question, "continue")
            self.current_state = resume_state
            next_question = resume_question_after_faq(
                self.current_state, self.fields, self.history
            )
            return self._record_and_return(text, next_question, "continue")

        if intent == "continue" and self.current_state in {"opening_permission", "confirm_enquiry"}:
            self.fields["lead_language"] = self._resolve_language(text)
            next_state = earliest_missing_state(self.fields)
            self.current_state = next_state
            next_question = question_for(next_state, self.fields, self.history)
            return self._record_and_return(text, next_question, intent)

        if intent == "continue" and not has_fields:
            next_question = continuation_question_for(self.current_state, self.fields)
            return self._record_and_return(text, next_question, intent)

        if pure_question:
            language = question_language
            if intent in BUSINESS_FAQ_INTENTS:
                answer_intent = intent
                answer = fixed_or_brain_answer(
                    answer_intent=answer_intent,
                    intent=intent,
                    text=text,
                    brain=self.brain,
                    language=language,
                )
            elif legacy_faq_intent and legacy_faq_intent not in {
                "who_are_you",
                "where_from",
                "why_call",
                "lead_source",
                "services",
                "pricing",
            }:
                answer_intent = legacy_faq_intent
                answer = fixed_or_brain_answer(
                    answer_intent=answer_intent,
                    intent=intent,
                    text=text,
                    brain=self.brain,
                    language=language,
                )
            elif (
                legacy_off_flow_intent == "related_unknown"
                and not legacy_faq_intent
                and intent == "services"
            ):
                answer_intent = legacy_off_flow_intent
                answer = fixed_or_brain_answer(
                    answer_intent=answer_intent,
                    intent=intent,
                    text=text,
                    brain=self.brain,
                    language=language,
                    as_off_flow=True,
                )
            elif (
                legacy_off_flow_intent
                and intent != "pricing"
                and legacy_faq_intent not in {"services", "pricing"}
                and intent not in {"who_are_you", "where_from", "why_call", "lead_source"}
            ):
                answer_intent = legacy_off_flow_intent
                answer = fixed_or_brain_answer(
                    answer_intent=answer_intent,
                    intent=intent,
                    text=text,
                    brain=self.brain,
                    language=language,
                    as_off_flow=True,
                )
            else:
                answer_intent = intent
                answer = fixed_or_brain_answer(
                    answer_intent=answer_intent,
                    intent=intent,
                    text=text,
                    brain=self.brain,
                    language=language,
                )
            if answer_intent == "human_callback":
                self._set_answer_metadata(
                    answer=answer,
                    answer_source=nlu_answer_source,
                    resume_question="",
                    faq_intent=answer_intent,
                    route_started_at=route_started_at,
                    llm_eligible=False,
                )
                return self._record_and_return(text, answer, answer_intent)

            if answer_intent == "pricing" and state_before == "scheduling":
                reply = (
                    ENGLISH_PRICING_SCHEDULING_REPLY
                    if language == "english"
                    else PRICING_SCHEDULING_REPLY
                )
                self._set_answer_metadata(
                    answer=answer,
                    answer_source=nlu_answer_source,
                    resume_question=question_for(self.current_state, self.fields, self.history),
                    faq_intent=answer_intent,
                    route_started_at=route_started_at,
                    llm_eligible=False,
                )
                return self._record_and_return(text, reply, answer_intent)

            self.fields["lead_language"] = language
            resume_fields = deepcopy(self.fields)
            resume_fields["lead_language"] = language
            resume_question = resume_question_after_faq(
                self.current_state,
                resume_fields,
                self.history,
            )
            # Answer the caller's question briefly and return to the pending
            # preset question in the SAME turn, the way basic caller questions
            # already do, so the bot never stalls waiting for an extra turn.
            # Opening permission keeps its two-turn flow (its resume line is the
            # permission ask, not a qualification question).
            if self.current_state in {"opening_permission", "confirm_enquiry"}:
                self.fields["awaiting_continue_after_interruption"] = True
                self.fields["pending_state_before_brain"] = self.current_state
                spoken = answer
            else:
                self.fields["awaiting_continue_after_interruption"] = False
                self.fields["pending_state_before_brain"] = ""
                spoken = answer
                if resume_question and resume_question not in answer:
                    # Drop a leading acknowledgement from the re-asked question so
                    # we don't double up (e.g. "...help karte hain. Samajh gayi.
                    # Aapko...") when the answer already serves as the response.
                    trimmed = resume_question
                    for _ack in (
                        "Thik hai, samajh gayi.",
                        "Samajh gayi.",
                        "Thik hai.",
                        "Accha.",
                        "Samjhi.",
                    ):
                        if trimmed.startswith(_ack):
                            trimmed = trimmed[len(_ack):].strip()
                            break
                    spoken = f"{answer} {trimmed}".strip()
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["last_brain_intent"] = answer_intent
            self._set_answer_metadata(
                answer=answer,
                answer_source=nlu_answer_source,
                resume_question=resume_question,
                faq_intent=answer_intent,
                route_started_at=route_started_at,
                llm_eligible=False,
            )
            return self._record_and_return(text, spoken, answer_intent)

        if has_fields and nlu_result.get("should_advance"):
            self.fields["lead_language"] = self._resolve_language(text)
            self.fields = merge_fields(self.fields, nlu_fields)
            if state_before == "volume_urgency":
                self.fields["pending_volume_urgency_partial"] = ""
                self.fields["pending_volume_urgency_prompted"] = False
            self.fields["awaiting_continue_after_interruption"] = False
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            if (
                state_before == "scheduling"
                and closeout_gate_complete(self.fields)
            ):
                self.fields["conversation_completed"] = True
                next_state = "completed"
            else:
                next_state = earliest_missing_state(self.fields)
                if (
                    flow_index(next_state) >= 0
                    and flow_index(state_before) >= 0
                    and flow_index(next_state) < flow_index(state_before)
                    and state_before != "scheduling"
                    and current_state_capture_satisfied(state_before, self.fields)
                ):
                    next_state = next_logical_state_after_capture(state_before, self.fields)
            if next_state == "completed":
                self.fields["conversation_completed"] = True
            self.current_state = next_state
            next_question = question_for(next_state, self.fields, self.history)
            if next_state != state_before and not (
                self.fields.get("early_callback_time")
                and not qualification_gate_complete(self.fields)
            ):
                prefix = get_bridge_prefix(state_before, next_state, self.fields, text)
                next_question = combine_prefix_and_question(prefix, next_question)

            compound_question_intent = detect_question_only_intent(text)
            if (
                not compound_question_intent
                and is_real_question_or_interruption(text, state_before)
            ):
                compound_question_intent = (
                    legacy_faq_intent or legacy_off_flow_intent
                )
            if intent in QUESTION_ONLY_INTENTS or compound_question_intent:
                language = str(self.fields.get("lead_language") or "english")
                if compound_question_intent:
                    answer_intent = compound_question_intent
                    answer = fixed_or_brain_answer(
                        answer_intent=answer_intent,
                        intent=intent,
                        text=text,
                        brain=self.brain,
                        language=language,
                    )
                elif intent in BUSINESS_FAQ_INTENTS:
                    answer_intent = intent
                    answer = fixed_or_brain_answer(
                        answer_intent=answer_intent,
                        intent=intent,
                        text=text,
                        brain=self.brain,
                        language=language,
                    )
                elif legacy_faq_intent and legacy_faq_intent not in {
                    "who_are_you",
                    "where_from",
                    "why_call",
                    "lead_source",
                    "services",
                    "pricing",
                }:
                    answer_intent = legacy_faq_intent
                    answer = fixed_or_brain_answer(
                        answer_intent=answer_intent,
                        intent=intent,
                        text=text,
                        brain=self.brain,
                        language=language,
                    )
                elif (
                    legacy_off_flow_intent
                    and legacy_off_flow_intent not in {"related_unknown"}
                    and intent != "pricing"
                    and legacy_faq_intent not in {"services", "pricing"}
                    and intent not in {"who_are_you", "where_from", "why_call", "lead_source"}
                ):
                    answer_intent = legacy_off_flow_intent
                    answer = fixed_or_brain_answer(
                        answer_intent=answer_intent,
                        intent=intent,
                        text=text,
                        brain=self.brain,
                        language=language,
                        as_off_flow=True,
                    )
                else:
                    answer_intent = intent
                    answer = fixed_or_brain_answer(
                        answer_intent=answer_intent,
                        intent=intent,
                        text=text,
                        brain=self.brain,
                        language=language,
                    )
                spoken_reply = combine_answer_and_question(answer, next_question)
                self._set_answer_metadata(
                    answer=answer,
                    answer_source="local_guard",
                    resume_question=next_question,
                    faq_intent=answer_intent,
                    route_started_at=route_started_at,
                    llm_eligible=False,
                )
                return self._record_and_return(text, spoken_reply, answer_intent)

            return self._record_and_return(text, next_question, intent)

        if intent == "unclear":
            reply = clarification_reply_for(self.current_state, self.fields.get("lead_language") or "english")
            return self._record_and_return(text, reply, intent)

        reply = clarification_reply_for(self.current_state, self.fields.get("lead_language") or "english")
        return self._record_and_return(text, reply, "safe_fallback")

    def advance(self, user_text: str) -> Dict[str, Any]:
        state_before = self.current_state
        prev_question = self.exact_next_question
        result = self._advance_with_nlu(user_text)
        result = self._guard_against_stuck_loop(user_text, state_before, result)
        return self._guard_against_verbatim_repeat(user_text, prev_question, result)

    def _guard_against_verbatim_repeat(self, user_text, prev_question, result):
        """Never repeat essentially the same line three times. Compares NORMALISED
        text (whitespace/punctuation/case-insensitive) over a short history, so
        production TTS rendering jitter cannot defeat the guard. After three
        near-identical replies, break the loop: move the flow on, or treat
        repeated filler at the opening as permission to proceed."""
        def _norm(s):
            return re.sub(r"[^a-z0-9ऀ-ॿ]+", " ", str(s or "").lower()).strip()
        new_norm = _norm(self.exact_next_question)
        history = getattr(self, "_recent_replies", [])
        if new_norm:
            history = (history + [new_norm])[-6:]
        self._recent_replies = history
        if not new_norm or sum(1 for h in history if h == new_norm) < 3:
            return result
        self._recent_replies = []
        if self.fields.get("conversation_completed"):
            return result
        state = self.current_state
        text = sanitize_user_text(user_text)
        if is_repeat_intent(text):
            # The lead keeps signalling they can't hear/catch us -- it's an audio
            # or line problem, not a qualification answer. Close warmly with a
            # callback instead of capturing junk and ploughing ahead.
            self.fields["conversation_completed"] = True
            self.current_state = "completed"
            if self.fields.get("lead_language") == "hinglish":
                msg = (
                    "Lagta hai line thodi clear nahi hai. Koi baat nahi — main team "
                    "se bolti hoon ki aapko thodi der me dobara call karein. Apna "
                    "khayal rakhiye!"
                )
            else:
                msg = (
                    "It seems the line isn't very clear right now. No problem — I'll "
                    "have my team call you back shortly. You take care!"
                )
            return self._record_and_return(text, msg, "completed")
        if state in FIELD_BY_STATE:
            self._force_capture_field(state, "")
            nxt = earliest_missing_state(self.fields)
            self.current_state = nxt
            if nxt == "completed":
                self.fields["conversation_completed"] = True
            return self._record_and_return(
                text, question_for(nxt, self.fields, self.history), "continue"
            )
        if state in {"opening_permission", "confirm_enquiry"}:
            self.fields["enquiry_confirmed"] = True
            self.current_state = "business_understanding"
            return self._record_and_return(
                text, question_for("business_understanding", self.fields, self.history),
                "continue",
            )
        return result

    def _force_capture_field(self, state: str, text: str) -> None:
        """Accept the lead's own words for a field so the flow can move on."""
        clean = sanitize_user_text(text).strip(" .,!?")
        if state == "business_understanding":
            if not self.fields.get("business_category"):
                self.fields["business_category"] = clean[:40] or "general business"
            elif not self.fields.get("city_or_area"):
                self.fields["city_or_area"] = clean[:30] or "not specified"
        elif state == "need_discovery":
            self.fields["service_interest"] = ["lead_generation"]
        elif state == "current_process":
            self.fields["current_lead_process"] = clean[:60] or "not specified"
        elif state == "pain_points":
            self.fields["pain_points"] = ["other stated pain"]
        elif state == "volume_urgency":
            if not self.fields.get("monthly_lead_volume"):
                # Prefer the parsed volume ("40-60 leads") over raw transcript
                # text, which live calls showed can be a whole garbled sentence.
                detected = detect_monthly_lead_volume(text, "volume_urgency")
                self.fields["monthly_lead_volume"] = (
                    detected
                    or (clean[:40] if re.search(r"\d", clean) else "not specified")
                )
            if not self.fields.get("urgency_timeline"):
                self.fields["urgency_timeline"] = "flexible"
        elif state == "decision_readiness":
            self.fields["decision_maker_status"] = "decision_maker"
        elif state == "scheduling":
            self.fields["callback_time"] = clean[:40] or "flexible"

    def _guard_against_stuck_loop(self, user_text, state_before, result):
        """Never loop the same qualification question forever. After the lead has
        given two genuine answer attempts that we failed to parse, accept their
        words for that field and advance instead of re-asking a third time."""
        field_before = FIELD_BY_STATE.get(state_before)
        if (
            not field_before
            or result.get("current_state") != state_before
            or self.fields.get("conversation_completed")
        ):
            self._stuck_state = result.get("current_state")
            self._stuck_count = 0
            return result
        text = sanitize_user_text(user_text)
        genuine = (
            meaningful_text(text)
            and not is_real_question_or_interruption(text, state_before)
            and not detect_faq_intent(text)
            and not detect_off_flow_question_intent(text)
            and not is_busy_lead(text)
            and not is_hold_intent(text)
            and not is_not_interested(text)
            and not is_do_not_contact(text)
            and not is_wrong_number(text)
            # "Huh?" / "already asked" are requests to us, not answer attempts —
            # they must not burn the two-strike budget and force junk capture.
            and not is_repeat_intent(text)
            and not is_already_asked_complaint(text)
        )
        still_missing = earliest_missing_state(self.fields) == state_before
        if not (genuine and still_missing):
            self._stuck_state = state_before
            self._stuck_count = 0
            return result
        if getattr(self, "_stuck_state", None) == state_before:
            self._stuck_count = getattr(self, "_stuck_count", 0) + 1
        else:
            self._stuck_state = state_before
            self._stuck_count = 1
        if self._stuck_count < 2:
            return result
        self._stuck_count = 0
        self._force_capture_field(state_before, text)
        next_state = earliest_missing_state(self.fields)
        self.current_state = next_state
        if next_state == "completed":
            self.fields["conversation_completed"] = True
        bot_text = question_for(next_state, self.fields, self.history)
        return self._record_and_return(text, bot_text, "continue")

    def trace_advance(self, user_text: str) -> Dict[str, Any]:
        """Return local routing evidence for tests and dry-runs without secrets."""
        state_before = self.current_state
        fields_before = deepcopy(self.fields)
        response = self.advance(user_text)
        return {
            "input_utterance": sanitize_user_text(user_text),
            "current_state_before": state_before,
            "detected_route": response.get("nlu_intent", ""),
            "intent": response.get("nlu_intent", ""),
            "captured_fields_before": fields_before,
            "captured_fields_after": deepcopy(response.get("captured_fields") or {}),
            "current_state_after": response.get("current_state", ""),
            "final_spoken_reply": response.get("spoken_reply", ""),
        }
        self._reset_answer_metadata()
        route_started_at = time.perf_counter()
        text = sanitize_user_text(user_text)
        prev_state = self.current_state

        if self.current_state == "confirm_enquiry":
            self.current_state = "opening_permission"
            prev_state = self.current_state
        if self.current_state in {"callback_time", "callback_or_demo"}:
            self.current_state = "scheduling"
        if self.current_state == "call_summary":
            self.current_state = "completed"

        # End of call check
        if self.current_state == "completed":
            self.fields["conversation_completed"] = True
            self.exact_next_question = question_for("completed", self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": self.exact_next_question,
                        "state": self.current_state,
                    },
                ]
            )
            return self._build_response()

        # Language switch preference switch (without advancing)
        language_request = requested_language(text)
        if language_request and self.current_state == "opening_permission":
            self.fields["lead_language"] = language_request
            self.fields["language_locked"] = True
            next_state = earliest_missing_state(self.fields)
            next_question = combine_answer_and_question(
                language_switch_ack(language_request),
                question_for(next_state, self.fields, self.history),
            )
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": next_state},
                ]
            )
            self.current_state = next_state
            self.exact_next_question = next_question
            return self._build_response()

        if language_request:
            self.fields["lead_language"] = language_request
            self.fields["language_locked"] = True
            next_question = combine_answer_and_question(
                language_switch_ack(language_request),
                question_for(self.current_state, self.fields, self.history),
            )
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": self.current_state},
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        # Repeat request handling
        if is_repeat_intent(text) and self.current_state != "opening_permission":
            next_question = repeat_question_for(self.current_state, self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": self.current_state, "intent": "repeat"},
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        is_confused = is_confusion_only(text, self.current_state)
        faq_intent = detect_faq_intent(text) if not is_confused else ""
        if faq_intent == "demo_question" and self.current_state in {"scheduling", "callback_time", "callback_or_demo"}:
            faq_intent = ""
        off_flow_intent = detect_off_flow_question_intent(text, self.current_state) if not is_confused else ""

        # Set default/detected language only for non-FAQ, non-off-flow inputs
        # (FAQ questions from user should not change the bot's response language)
        if not faq_intent and not off_flow_intent:
            self.fields["lead_language"] = self._resolve_language(text)

        # --- PRIORITY 1: Hard Stop / Wrong Number / Do Not Call / Not Interested ---
        is_dnc = is_do_not_contact(text)
        is_wrong = is_wrong_number(text)
        is_not_int = is_not_interested(text)

        # Only an explicit opt-out ends the call. Mere frustration / a sharp word
        # ("time waste", "you idiot") must de-escalate and continue, not drop an
        # otherwise-engaged lead.
        if is_dnc:
            self.fields["disposition"] = "do_not_contact"
            self.fields["do_not_contact"] = True
            self.fields["conversation_completed"] = True
            self.current_state = "completed"
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""

            next_question = question_for("completed", self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": "completed",
                        "intent": "dnc",
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        if is_wrong or off_flow_intent == "wrong_number":
            self.fields["disposition"] = "wrong_number"
            self.fields["do_not_contact"] = True
            self.fields["conversation_completed"] = True
            self.current_state = "completed"
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""

            next_question = question_for("completed", self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": "completed",
                        "intent": "wrong_number",
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        if is_not_int:
            if not self.fields.get("soft_save_attempted") and self.current_state not in {"completed", "call_summary"}:
                self.fields["soft_save_attempted"] = True
                language = str(self.fields.get("lead_language") or "english")
                if language == "english":
                    answer = "I understand. Bas website aur basic campaign details WhatsApp par share kar sakte hain, free comparison ke liye. Kya basic requirement confirm kar sakte hain?"
                else:
                    answer = "Samjhi. Bas aakhri cheez, hamari team details aur work portfolio WhatsApp par share kar degi, free comparison ke liye. Kya basic requirement confirm kar sakte hain?"

                self.fields["awaiting_resume_after_brain"] = True
                self.fields["pending_state_before_brain"] = self.current_state
                self.fields["last_brain_intent"] = "not_interested_soft_save"

                self.history.extend(
                    [
                        {"speaker": "user", "text": text},
                        {
                            "speaker": "bot",
                            "text": answer,
                            "state": self.current_state,
                            "intent": "not_interested_soft_save",
                        },
                    ]
                )
                self.exact_next_question = answer
                return self._build_response()
            else:
                self.fields["disposition"] = "not_interested"
                self.fields["conversation_completed"] = True
                self.current_state = "completed"
                self.fields["awaiting_resume_after_brain"] = False
                self.fields["pending_state_before_brain"] = ""
                self.fields["last_brain_intent"] = ""

                next_question = question_for("completed", self.fields, self.history)
                self.history.extend(
                    [
                        {"speaker": "user", "text": text},
                        {
                            "speaker": "bot",
                            "text": next_question,
                            "state": "completed",
                            "intent": "not_interested",
                        },
                    ]
                )
                self.exact_next_question = next_question
                return self._build_response()

        # --- PRIORITY 2: Busy / Call Later ---
        if is_busy_lead(text):
            busy_extracted = extract_fields(text, self.current_state)
            self.fields = merge_fields(self.fields, busy_extracted)
            self.fields["busy_callback_requested"] = True
            callback_time = (
                self.fields.get("callback_time")
                or self.fields.get("early_callback_time")
                or busy_extracted.get("callback_time")
                or busy_extracted.get("early_callback_time")
            )
            if callback_time:
                self.fields["callback_time"] = callback_time
                self.fields["conversation_completed"] = True
                self.current_state = "completed"
                next_question = "Sure, callback time note kar liya. Hamari team aapse connect karegi. Thank you."
            else:
                self.current_state = "scheduling"
                next_question = BUSY_CALLBACK_QUESTION

            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": self.current_state,
                        "intent": "busy_callback",
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        # --- PRIORITY 3: Hold / Pause ---
        if is_hold_intent(text):
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": HOLD_REPLY,
                        "state": self.current_state,
                        "intent": "hold",
                    },
                ]
            )
            self.exact_next_question = HOLD_REPLY
            return self._build_response()

        # --- PRIORITY 4: Unclear Speech ---
        if is_unclear_speech(text, self.current_state):
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": UNCLEAR_REPLY,
                        "state": self.current_state,
                        "intent": "unclear",
                    },
                ]
            )
            self.exact_next_question = UNCLEAR_REPLY
            return self._build_response()

        # --- PRIORITY 2: Resume Intent after Brain Answer ---
        if self.fields.get("awaiting_resume_after_brain") and is_resume_intent(text):
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""

            if self.current_state in {"confirm_enquiry", "opening_permission"}:
                prev_state = self.current_state
                next_state = earliest_missing_state(self.fields)
                next_question = question_for(next_state, self.fields, self.history)
                prefix = get_bridge_prefix(prev_state, next_state, self.fields, text)
                next_question = combine_prefix_and_question(prefix, next_question)
                self.history.extend(
                    [
                        {"speaker": "user", "text": text},
                        {"speaker": "bot", "text": next_question, "state": next_state, "intent": "resume"},
                    ]
                )
                self.current_state = next_state
                self.exact_next_question = next_question
                return self._build_response()

            next_question = question_for(self.current_state, self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": self.current_state,
                        "intent": "resume",
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        # --- PRIORITY 3: Qualification Answer Capture ---
        extracted = extract_fields(text, self.current_state)
        extracted["lead_language"] = self.fields["lead_language"]
        has_new_capture = has_qualification_capture(extracted, self.fields)

        if has_new_capture and not faq_intent and not off_flow_intent:
            self.fields = merge_fields(self.fields, extracted)

            # Clarification logic for business_understanding
            if self.current_state == "business_understanding" and not self.fields.get("busy_callback_requested"):
                if not self.fields.get("business_category") or not self.fields.get("city_or_area"):
                    attempts = self.fields.get("clarification_attempts", {}).get("business_understanding", 0)
                    if attempts == 0:
                        if "clarification_attempts" not in self.fields:
                            self.fields["clarification_attempts"] = {}
                        self.fields["clarification_attempts"]["business_understanding"] = 1
                        
                        next_question = question_for("business_understanding", self.fields, self.history)
                        self.history.extend(
                            [
                                {"speaker": "user", "text": text},
                                {
                                    "speaker": "bot",
                                    "text": next_question,
                                    "state": "business_understanding",
                                    "intent": "clarification",
                                },
                            ]
                        )
                        self.exact_next_question = next_question
                        return self._build_response()
                    else:
                        if not self.fields.get("business_category"):
                            self.fields["business_category"] = "unknown"
                            self.fields["business"] = "unknown"
                        if not self.fields.get("city_or_area"):
                            self.fields["city_or_area"] = "unknown"
                            self.fields["city"] = "unknown"

            if (
                self.fields.get("early_callback_time")
                and qualification_gate_complete(self.fields)
                and not self.fields.get("callback_time")
            ):
                self.fields["callback_time"] = self.fields["early_callback_time"]

            next_state = earliest_missing_state(self.fields)
            if next_state == "completed":
                self.fields["conversation_completed"] = True

            next_question = question_for(next_state, self.fields, self.history)
            if next_state != prev_state and not (
                self.fields.get("early_callback_time")
                and not qualification_gate_complete(self.fields)
            ):
                prefix = get_bridge_prefix(prev_state, next_state, self.fields, text)
                next_question = combine_prefix_and_question(prefix, next_question)

            # Clear brain wait state since we are resuming/advancing normally
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""

            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": next_state},
                ]
            )
            self.current_state = next_state
            self.exact_next_question = next_question
            return self._build_response()



        # --- PRIORITY 4/5/6: FAQ / Objection / Fallback ---
        if faq_intent or off_flow_intent:
            # We first capture any fields in compound user text
            if has_new_capture:
                self.fields = merge_fields(self.fields, extracted)
                if (
                    self.fields.get("early_callback_time")
                    and qualification_gate_complete(self.fields)
                    and not self.fields.get("callback_time")
                ):
                    self.fields["callback_time"] = self.fields["early_callback_time"]

                next_state = earliest_missing_state(self.fields)
                if next_state == "completed":
                    self.fields["conversation_completed"] = True
                self.current_state = next_state

            next_state = earliest_missing_state(self.fields)
            if next_state == "completed":
                self.fields["conversation_completed"] = True
            self.current_state = next_state

            answer = bot1_brain_reply(
                faq_intent=faq_intent,
                off_flow_intent=off_flow_intent,
                text=text,
                brain=self.brain,
                language=str(self.fields.get("lead_language") or "english"),
            )
            resume_question = ""
            if not self.fields.get("conversation_completed"):
                resume_question = question_for(next_state, self.fields, self.history)
            spoken_reply = combine_answer_and_question(answer, resume_question)

            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = faq_intent or off_flow_intent

            self._reset_answer_metadata()
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_brain",
                resume_question=resume_question,
                faq_intent=faq_intent or off_flow_intent,
                route_started_at=route_started_at,
                llm_eligible=False,
            )

            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": spoken_reply,
                        "state": self.current_state,
                        "intent": faq_intent or off_flow_intent,
                    },
                ]
            )
            self.exact_next_question = spoken_reply
            return self._build_response()

        # --- PRIORITY 7: Repeat/Resume Current Question Fallback ---
        if self.fields.get("awaiting_resume_after_brain"):
            self.fields["awaiting_resume_after_brain"] = False
            self.fields["pending_state_before_brain"] = ""
            self.fields["last_brain_intent"] = ""

            next_question = repeat_question_for(self.current_state, self.fields, self.history) or question_for(self.current_state, self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": self.current_state,
                        "intent": "resume_fallback",
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        if is_confusion_only(text, self.current_state):
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": UNCLEAR_REPLY, "state": self.current_state},
                ]
            )
            self.exact_next_question = UNCLEAR_REPLY
            return self._build_response()

        # Default fallback extraction capture
        self.fields = merge_fields(self.fields, extracted)
        
        # Clarification logic for business_understanding in default fallback
        if self.current_state == "business_understanding" and not self.fields.get("busy_callback_requested"):
            if not self.fields.get("business_category") or not self.fields.get("city_or_area"):
                attempts = self.fields.get("clarification_attempts", {}).get("business_understanding", 0)
                if attempts == 0:
                    if len(self.history) > 0:
                        if "clarification_attempts" not in self.fields:
                            self.fields["clarification_attempts"] = {}
                        self.fields["clarification_attempts"]["business_understanding"] = 1
                        
                        next_question = question_for("business_understanding", self.fields, self.history)
                        self.history.extend(
                            [
                                {"speaker": "user", "text": text},
                                {
                                    "speaker": "bot",
                                    "text": next_question,
                                    "state": "business_understanding",
                                    "intent": "clarification",
                                },
                            ]
                        )
                        self.exact_next_question = next_question
                        return self._build_response()
                else:
                    if not self.fields.get("business_category"):
                        self.fields["business_category"] = "unknown"
                        self.fields["business"] = "unknown"
                    if not self.fields.get("city_or_area"):
                        self.fields["city_or_area"] = "unknown"
                        self.fields["city"] = "unknown"

        if (
            self.fields.get("early_callback_time")
            and qualification_gate_complete(self.fields)
            and not self.fields.get("callback_time")
        ):
            self.fields["callback_time"] = self.fields["early_callback_time"]

        next_state = earliest_missing_state(self.fields)
        if next_state == "completed":
            self.fields["conversation_completed"] = True

        next_question = question_for(next_state, self.fields, self.history)
        if next_state != prev_state and not (
            self.fields.get("early_callback_time")
            and not qualification_gate_complete(self.fields)
        ):
            prefix = get_bridge_prefix(prev_state, next_state, self.fields, text)
            next_question = combine_prefix_and_question(prefix, next_question)

        self.history.extend(
            [
                {"speaker": "user", "text": text},
                {"speaker": "bot", "text": next_question, "state": next_state},
            ]
        )
        self.current_state = next_state
        self.exact_next_question = next_question
        return self._build_response()

import json
import os
import re
import time
from copy import deepcopy
from typing import Any, Dict, List


REQUIRED_BEFORE_CALLBACK = [
    "business_category",
    "current_lead_process",
    "pain_points",
    "service_interest",
]

FLOW = [
    "confirm_enquiry",
    "business_category",
    "city_or_area",
    "current_lead_process",
    "pain_point",
    "service_interest",
    "urgency_timeline",
    "decision_maker",
    "callback_or_demo",
    "call_summary",
    "completed",
]

FIELD_BY_STATE = {
    "business_category": "business_category",
    "city_or_area": "city_or_area",
    "current_lead_process": "current_lead_process",
    "pain_point": "pain_points",
    "service_interest": "service_interest",
    "urgency_timeline": "urgency_timeline",
    "decision_maker": "decision_maker_status",
    "callback_or_demo": "callback_time",
}

QUESTIONS = {
    "confirm_enquiry": "Hello, Your Local Online team से बोल रहा हूँ। Marketing enquiry के regarding call किया था। क्या अभी बात कर सकते हैं?",
    "business_category": "Aapka business kis type ka hai?",
    "city_or_area": "और आपका business किस शहर में है?",
    "current_lead_process": "अभी leads कहाँ से आ रही हैं आपको?",
    "pain_point": "सबसे बड़ी परेशानी क्या है, leads की quality, follow-up, या दोनों?",
    "service_interest": "तो mainly किसमें help चाहिए, ads, automation, या दोनों?",
    "urgency_timeline": "और कब से start करना चाहेंगे?",
    "decision_maker": "यह decision आप ही लेते हैं, या कोई और भी involved है?",
    "callback_or_demo": "Hamari Team aapse kab connect kare toh sahi rahega?",
    "call_summary": "परफेक्ट। सारी डिटेल्स नोट कर ली हैं। हमारी टीम आपसे कनेक्ट करेगी। थैंक यू।",
    "completed": "ठीक है।",
}

ENGLISH_QUESTIONS = {
    "confirm_enquiry": (
        "Hello, I am calling from the Your Local Online team regarding your "
        "marketing enquiry. Is this a good time to talk?"
    ),
    "business_category": "Aapka business kis type ka hai?",
    "city_or_area": "Which city is your business based in?",
    "current_lead_process": "Where are your leads currently coming from?",
    "pain_point": "What is the biggest challenge, lead quality, follow-up, or both?",
    "service_interest": "What do you mainly need help with, ads, automation, or both?",
    "urgency_timeline": "When would you like to get started?",
    "decision_maker": "Do you make the final decision, or is someone else involved?",
    "callback_or_demo": "When should our team contact you?",
    "call_summary": "Perfect. I have noted all the details. Our team will contact you. Thank you.",
    "completed": "Thank you.",
}

REPEAT_QUESTIONS = {
    "business_category": "Aapka business kis type ka hai?",
    "city_or_area": "आपका business किस शहर में है?",
    "current_lead_process": "अभी leads कहाँ से आ रही हैं आपको?",
    "pain_point": "सबसे बड़ी परेशानी क्या है, leads की quality, follow-up, या दोनों?",
    "service_interest": "mainly किसमें help चाहिए, ads, automation, या दोनों?",
    "urgency_timeline": "कब से start करना चाहेंगे?",
    "decision_maker": "यह decision आप ही लेते हैं, या कोई और भी involved है?",
    "callback_or_demo": "Hamari Team aapse kab connect kare toh sahi rahega?",
}

ENGLISH_REPEAT_QUESTIONS = {
    "business_category": "Aapka business kis type ka hai?",
    "city_or_area": "Which city is your business based in?",
    "current_lead_process": "Where are your leads currently coming from?",
    "pain_point": "What is the biggest challenge, lead quality, follow-up, or both?",
    "service_interest": "What do you mainly need help with, ads, automation, or both?",
    "urgency_timeline": "When would you like to get started?",
    "decision_maker": "Do you make the final decision, or is someone else involved?",
    "callback_or_demo": "When should our team contact you?",
}

BOT1_BRAIN_DEFAULT_CONFIG: Dict[str, Any] = {
    "brand_name": "Your Local Online",
    "company_intro": (
        "We are from {brand_name}. We help businesses with leads, ads, "
        "automation and follow-up systems."
    ),
    "call_purpose": (
        "You had enquired for marketing services, so this is a quick follow-up call. "
        "I'll keep it short and confirm a few details so the team can guide you properly."
    ),
    "location_or_identity_answer": "I'm calling from the {brand_name} team.",
    "services_summary": (
        "We help businesses with digital ads, lead generation, CRM follow-up, AI calling, "
        "WhatsApp automation, websites and landing pages."
    ),
    "pricing_policy": (
        "Pricing depends on your business requirement, required services and setup. "
        "Team short consultation mein exact scope guide kar degi."
    ),
    "guarantee_policy": (
        "Fixed leads or sales guarantee commit karna correct nahi hoga. Results business, "
        "offer, targeting, market and follow-up process par depend karte hain."
    ),
    "callback_policy": "Team aapko callback par properly guide kar degi.",
    "whatsapp_policy": (
        "Team relevant details WhatsApp par share kar sakti hai after confirming your requirement."
    ),
    "unknown_business_fallback": (
        "Iska exact answer aapke business setup ke according depend karega. "
        "Team aapko callback par properly guide kar degi. Main bas aapki requirement confirm kar leta hoon."
    ),
    "unrelated_redirect": (
        "Main aapki marketing enquiry aur related services mein help kar sakta hoon."
    ),
    "service_categories": {
        "paid_ads": {
            "answer": (
                "Paid ads sahi audience tak pahunch kar relevant enquiries generate karne mein help karte hain."
            ),
            "aliases": ["ads", "paid ads", "advertising", "google ads", "meta ads"],
        },
        "lead_generation": {
            "answer": (
                "Lead generation relevant prospects ko attract karke unke interest ko business enquiries mein convert karne mein help karta hai."
            ),
            "aliases": ["lead generation", "generate leads", "more leads", "leads"],
        },
        "crm_followup": {
            "answer": (
                "CRM leads ko organize karne, status track karne aur timely follow-up maintain karne mein help karta hai."
            ),
            "aliases": ["crm", "follow-up", "follow up", "lead followup"],
        },
        "ai_calling": {
            "answer": (
                "AI calling leads ko contact, qualify aur follow-up kar sakti hai, aur team ko update rakhti hai."
            ),
            "aliases": ["ai calling", "voice bot", "calling bot", "ai call"],
        },
        "whatsapp_automation": {
            "answer": (
                "WhatsApp automation details sharing, demo confirmation, reminders aur missed-call follow-up mein help karta hai."
            ),
            "aliases": ["whatsapp automation", "whatsapp", "whatsapp follow-up"],
        },
        "website_landing_page": {
            "answer": (
                "Website ya landing page customer ko business clearly samjhata hai aur enquiry capture karne mein help karta hai."
            ),
            "aliases": ["website", "landing page", "web page"],
        },
        "website_chatbot": {
            "answer": (
                "Website chatbot common questions answer karke visitor details capture karne mein help karta hai."
            ),
            "aliases": ["website chatbot", "chatbot", "site chatbot"],
        },
        "social_media_content": {
            "answer": (
                "Social media, branding aur content online visibility, engagement aur customer trust improve karne mein help karte hain."
            ),
            "aliases": ["social media", "branding", "content", "instagram"],
        },
        "online_reputation": {
            "answer": (
                "Reviews aur online reputation customer trust build karne aur business ki online image improve karne mein help karte hain."
            ),
            "aliases": ["reviews", "google reviews", "online reputation", "reputation"],
        },
        "seo": {
            "answer": (
                "SEO website ki search visibility improve karke relevant organic enquiries laane mein help karta hai."
            ),
            "aliases": ["seo", "search engine optimization", "seo strategy"],
        },
        "local_seo_gbp": {
            "answer": (
                "Local SEO aur Google Business Profile nearby customers ko aapka business discover karne mein help karte hain."
            ),
            "aliases": ["local seo", "google business profile", "gbp", "google listing"],
        },
        "performance_marketing": {
            "answer": (
                "Performance marketing mein campaigns ko measurable leads, cost and conversion data ke basis par optimize kiya jata hai."
            ),
            "aliases": ["performance marketing", "performance campaign"],
        },
        "retargeting": {
            "answer": (
                "Retargeting interested visitors ko dobara reach karke conversion chance improve karne mein help karta hai."
            ),
            "aliases": ["retargeting", "remarketing"],
        },
        "ad_creatives": {
            "answer": (
                "Ad creatives offer ko clearly present karke audience ka attention aur enquiry quality improve karne mein help karte hain."
            ),
            "aliases": ["ad creatives", "creative", "creatives", "ad design"],
        },
        "landing_page_optimization": {
            "answer": (
                "Landing page optimization form, copy and layout ko improve karke more enquiries capture karne mein help karta hai."
            ),
            "aliases": ["landing page optimization", "page optimization", "conversion page"],
        },
        "analytics_tracking": {
            "answer": (
                "Analytics aur tracking se pata chalta hai ki leads kahan se aa rahi hain aur campaigns ka performance kaisa hai."
            ),
            "aliases": ["analytics", "tracking", "pixel", "conversion tracking"],
        },
        "marketing_funnel": {
            "answer": (
                "Marketing funnel awareness se enquiry aur follow-up tak ka process organize karta hai."
            ),
            "aliases": ["marketing funnel", "funnel", "sales funnel"],
        },
        "lead_quality": {
            "answer": (
                "Lead quality improvement targeting, offer, forms and follow-up process ko better karke serious enquiries badhane mein help karta hai."
            ),
            "aliases": ["lead quality", "quality leads", "better leads"],
        },
        "conversion_improvement": {
            "answer": (
                "Conversion improvement mein page, message and follow-up ko tune karke enquiries ko customers mein convert karne par focus hota hai."
            ),
            "aliases": ["conversion improvement", "conversion", "convert leads"],
        },
        "branding": {
            "answer": (
                "Branding business ko professional, memorable aur trustworthy dikhane mein help karti hai."
            ),
            "aliases": ["branding", "brand", "brand awareness"],
        },
        "email_sms_automation": {
            "answer": (
                "Email/SMS automation timely reminders, updates and follow-ups bhejne mein help karti hai."
            ),
            "aliases": ["email automation", "sms automation", "email sms", "sms"],
        },
    },
}

BOT1_BRAIN_INTENT_SERVICE_MAP = {
    "lead_generation_explanation": "lead_generation",
    "ads_explanation": "paid_ads",
    "website_explanation": "website_landing_page",
    "website_chatbot_explanation": "website_chatbot",
    "whatsapp_automation_explanation": "whatsapp_automation",
    "crm_followup_explanation": "crm_followup",
    "automation_explanation": "whatsapp_automation",
    "ai_calling_explanation": "ai_calling",
    "social_media_explanation": "social_media_content",
    "reputation_explanation": "online_reputation",
    "service_process": "marketing_funnel",
}

_BOT1_BRAIN_CACHE: Dict[str, Dict[str, Any]] = {}

ACKNOWLEDGEMENTS = [
    "Achha.",
    "Samajh gaya.",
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
}

CONFUSION_UTTERANCES = {
    "kya",
    "kya?",
    "what",
    "what?",
    "hello",
    "hello?",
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
        "lead_language": "hinglish",
    }


def sanitize_user_text(text: str) -> str:
    cleaned = str(text or "").strip()
    cleaned = cleaned.replace("\\\"", "\"").replace("\\'", "'")
    while len(cleaned) >= 2 and cleaned[0] == cleaned[-1] and cleaned[0] in {'"', "'"}:
        cleaned = cleaned[1:-1].strip()
    return cleaned


def normalize(text: str) -> str:
    value = sanitize_user_text(text).lower()
    substitutions = [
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
        (r"\u091c\u0940\s+\u0939\u093e\u0901", "ji haan"),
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


def is_ack_only(text: str) -> bool:
    value = re.sub(r"[.,!?]", "", normalize(text)).strip()
    return value in UNCLEAR_ACKS


def compact_text(text: str) -> str:
    value = normalize(text)
    value = re.sub(r"[.,!?;:\-â€“â€”]+", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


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


def meaningful_text(text: str) -> bool:
    value = compact_text(text)
    return len(value) >= 3 and not is_ack_only(value) and not is_non_answer_noise(text)


def is_confusion_only(text: str, current_state: str) -> bool:
    if current_state == "confirm_enquiry":
        return False
    value = compact_text(text)
    if current_state == "decision_maker":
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
    if includes_any(value, ["hai", "haan", "nahi", "chahiye", "kaise", "karna"]):
        return "hinglish"
    return "english"


def requested_language(text: str) -> str:
    value = normalize(text)
    if includes_any(
        value,
        [
            "can we speak in english",
            "can you speak in english",
            "could we speak in english",
            "can we continue in english",
            "please speak in english",
            "speak in english",
            "speak english",
            "english please",
            "english only",
            "talk in english",
            "talk to me in english",
            "reply in english",
            "continue in english",
            "switch to english",
            "i prefer english",
            "english would be better",
            "let us speak in english",
            "lets speak in english",
            "english mein baat",
            "english me baat",
            "english mein continue",
            "english me continue",
        ],
    ):
        return "english"
    if includes_any(
        value,
        [
            "can we speak in hindi",
            "can you speak in hindi",
            "can we continue in hindi",
            "please speak in hindi",
            "speak in hindi",
            "speak hindi",
            "hindi please",
            "hindi only",
            "talk in hindi",
            "talk to me in hindi",
            "reply in hindi",
            "continue in hindi",
            "switch to hindi",
            "i prefer hindi",
            "hindi would be better",
            "let us speak in hindi",
            "lets speak in hindi",
            "hindi mein baat",
            "hindi me baat",
            "hindi mein continue",
            "hindi me continue",
        ],
    ):
        return "hinglish"
    return ""


def response_language(text: str, current_language: str) -> str:
    requested = requested_language(text)
    if requested:
        return requested
    raw = sanitize_user_text(text)
    value = normalize(raw)
    if not value:
        return current_language or "hinglish"
    if re.search(r"[\u0900-\u097f]", raw):
        return "hinglish"
    if includes_any(
        value,
        [
            "haan",
            "han",
            "nahi",
            "nahin",
            "ji",
            "bolo",
            "boliye",
            "chahiye",
            "karna",
            "karenge",
            "mera",
            "meri",
            "mujhe",
            "hum",
            "aap",
            "kahan",
            "kaise",
            "dono",
            "abhi",
            "kal",
            "parso",
            "baje",
            "mein",
            "main hi",
            "mai hi",
            "inke",
            "iske",
            "bare",
            "baare",
            "jana hai",
            "jaanna hai",
        ],
    ):
        return "hinglish"
    if value in {"yes please", "sure please", "go ahead"}:
        return "english"
    english_markers = [
        "i ",
        "i'm ",
        "i am ",
        "my ",
        "we ",
        "our ",
        "it is ",
        "this is ",
        "they are ",
        "please ",
        "currently ",
        "based in ",
        "coming from ",
        "both are ",
        "leads are ",
        "we get ",
        "want ",
        "need ",
        "would like ",
        "final decision",
        "i decide",
        "i handle",
        "call me",
        "contact me",
        "why ",
        "where ",
        "what ",
        "which ",
        "who ",
        "how much",
        "can you ",
    ]
    if word_count(value) >= 2 and includes_any(value, english_markers):
        return "english"
    return current_language or "hinglish"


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
            "busy hun",
            "meeting mein hoon",
            "meeting me hoon",
            "abhi baat nahi kar sakta",
            "abhi baat nahi kar sakti",
            "abhi baat nahi ho payegi",
            "call later",
            "later call",
        ],
    )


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
        ],
    ):
        return "company"
    if includes_any(
        value,
        [
            "where are you calling from",
            "where calling from",
            "where are you from",
            "calling from where",
            "kahan se call",
            "kahaan se call",
            "aap kahan se",
            "aap kaha se",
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
        ],
    ):
        return "pricing"
    return ""


def is_lead_question(text: str) -> bool:
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not value or is_non_answer_noise(raw):
        return False
    if detect_faq_intent(raw):
        return True

    words = value.split()
    if len(words) < 2:
        return False

    question_terms = [
        "why",
        "what",
        "where",
        "which",
        "who",
        "whose",
        "how",
        "can you",
        "could you",
        "do you",
        "does it",
        "is there",
        "are there",
        "will you",
        "kya",
        "kyu",
        "kyun",
        "kaise",
        "kahan",
        "kahaan",
        "kitna",
        "kitne",
        "kaun",
        "kon",
        "bata sakte",
        "bataoge",
        "samjhao",
        "explain",
        "tell me",
    ]
    devanagari_question = re.search(
        r"[\u0915]\u094d?[\u092f]\u093e|"
        r"[\u0915]\u0948[\u0938]\u0947|"
        r"[\u0915]\u0939\u093e\u0901|"
        r"[\u0915]\u093f\u0924\u0928|"
        r"[\u0915]\u094c\u0928|"
        r"[\u0915]\u094d?\u092f\u094b\u0902",
        raw,
    )
    return (
        includes_any(value, question_terms)
        or bool(devanagari_question)
        or (raw.rstrip().endswith("?") and len(words) >= 3)
    )


def detect_off_flow_question_intent(text: str) -> str:
    if not is_lead_question(text):
        return ""

    value = compact_text(text)
    if includes_any(
        value,
        [
            "lead generation",
            "generate leads",
            "get more leads",
            "more leads",
            "leads kaise",
            "leads kaise mil",
        ],
    ) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain", "milenge"],
    ):
        return "lead_generation_explanation"
    if includes_any(
        value,
        [
            "ads kaise",
            "ads kya",
            "ads se",
            "advertising kaise",
            "how do ads",
            "how will ads",
            "what are ads",
        ],
    ):
        return "ads_explanation"
    if includes_any(
        value,
        ["website chatbot", "web chatbot", "site chatbot", "chatbot"],
    ) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain"],
    ):
        return "website_chatbot_explanation"
    if "website" in value and includes_any(
        value,
        ["kya", "kaise", "help", "need", "why", "what", "how", "banate", "banaoge"],
    ):
        return "website_explanation"
    if "whatsapp" in value and includes_any(
        value,
        ["automation", "follow-up", "follow up", "reminder", "details", "demo"],
    ) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain", "use"],
    ):
        return "whatsapp_automation_explanation"
    if includes_any(value, ["crm", "follow-up", "follow up"]) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain", "use"],
    ):
        return "crm_followup_explanation"
    if "automation" in value and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain"],
    ):
        return "automation_explanation"
    if includes_any(value, ["ai calling", "voice bot", "calling bot"]) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "explain"],
    ):
        return "ai_calling_explanation"
    if includes_any(
        value,
        ["social media", "content", "instagram", "branding", "brand awareness"],
    ) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "manage"],
    ):
        return "social_media_explanation"
    if includes_any(
        value,
        [
            "online reviews",
            "customer reviews",
            "google reviews",
            "online reputation",
            "reputation management",
            "reviews kaise",
        ],
    ) and includes_any(
        value,
        ["kya", "kaise", "help", "work", "what", "how", "manage", "improve"],
    ):
        return "reputation_explanation"
    if includes_any(
        value,
        [
            "guarantee",
            "guaranteed",
            "result milega",
            "results milenge",
            "kitni leads",
            "how many leads",
            "sales guarantee",
        ],
    ):
        return "results_expectation"
    if includes_any(
        value,
        [
            "process kya",
            "kaise kaam",
            "kaise work",
            "how does it work",
            "how do you work",
            "what is the process",
        ],
    ):
        return "service_process"
    if includes_any(
        value,
        [
            "kitna time",
            "kitne din",
            "how long",
            "how much time",
            "kab tak",
        ],
    ):
        return "delivery_timeline"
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
        ],
    ):
        return "human_callback"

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
    return "related_unknown" if includes_any(value, marketing_terms) else "out_of_scope"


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
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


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


def bot1_brain_reply(
    *,
    faq_intent: str = "",
    off_flow_intent: str = "",
    text: str = "",
    brain: Dict[str, Any],
) -> str:
    brand = _brain_text(brain, "brand_name")
    if faq_intent == "why_call":
        return _brain_text(brain, "call_purpose")
    if faq_intent == "where_from":
        return _brain_text(brain, "location_or_identity_answer")
    if faq_intent == "company":
        intro = _brain_text(brain, "company_intro")
        return intro if brand in intro else f"This is {brand}. {intro}".strip()
    if faq_intent == "services":
        return _brain_text(brain, "services_summary")
    if faq_intent == "pricing":
        return _brain_text(brain, "pricing_policy")
    if faq_intent == "whatsapp_details":
        return _brain_text(brain, "whatsapp_policy")

    if off_flow_intent == "results_expectation":
        return _brain_text(brain, "guarantee_policy")
    if off_flow_intent in {"human_callback", "delivery_timeline"}:
        return _brain_text(brain, "callback_policy")
    if off_flow_intent == "out_of_scope":
        return _brain_text(brain, "unrelated_redirect")

    service_key = detect_bot1_brain_service_key(text, brain, off_flow_intent)
    if service_key:
        answer = bot1_brain_service_answer(brain, service_key)
        if answer:
            return answer
    if off_flow_intent:
        return _brain_text(brain, "unknown_business_fallback")
    return ""


def faq_reply(intent: str, language: str = "hinglish") -> str:
    english_replies = {
        "why_call": (
            "You had enquired for marketing services, so this is a quick follow-up call. "
            "I'll keep it short and just confirm a few details so the team can guide you properly."
        ),
        "where_from": (
            "I'm calling from the Your Local Online team. "
            "We help businesses with leads, ads, automation and follow-up systems."
        ),
        "company": (
            "This is Your Local Online. "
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
            "Main short rakhunga aur bas kuch details confirm karunga, taaki team aapko properly guide kar sake."
        ),
        "where_from": (
            "Main Your Local Online team se call kar raha hoon. "
            "Hum leads, ads, automation aur follow-up systems mein help karte hain."
        ),
        "company": (
            "Yeh Your Local Online hai. "
            "Aapne marketing ya lead generation services mein interest dikhaya tha."
        ),
        "services": (
            "Hum digital ads, lead generation, CRM follow-up, AI calling, WhatsApp automation "
            "aur websites mein help karte hain. Sahi service aapki business requirement par depend karti hai."
        ),
        "whatsapp_details": (
            "Haan, team relevant details WhatsApp par share kar sakti hai. "
            "Main pehle aapki requirement confirm kar leta hoon, taaki sahi information bheji ja sake."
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
            "Main pehle unke liye basic requirement confirm kar leta hoon."
        ),
        "related_unknown": (
            "Iski exact information hamari team aapko callback par confirm karegi."
        ),
        "out_of_scope": (
            "Main aapki marketing enquiry aur related services mein help kar sakta hoon."
        ),
    }
    replies = english_replies if language == "english" else hinglish_replies
    return replies.get(intent, "")


def resume_question_after_faq(
    state: str,
    fields: Dict[str, Any],
    history: List[Dict[str, Any]],
) -> str:
    language = str(fields.get("lead_language") or "hinglish")
    if state == "confirm_enquiry":
        if language == "english":
            return "Is this a good time to talk?"
        return "Kya abhi baat kar sakte hain?"
    return question_for(state, fields, history)


def should_block_fallback_capture(text: str) -> bool:
    return (
        is_busy_lead(text)
        or is_not_interested(text)
        or is_do_not_contact(text)
        or bool(detect_faq_intent(text))
        or bool(detect_off_flow_question_intent(text))
    )


def detect_business_category(text: str) -> str:
    value = normalize(text)
    category_aliases = [
        (
            "interior",
            [
                r"\binteri(?:or|er|ar)\b",
                r"\binterior\s+design(?:ing|er)?\b",
                r"\binter(?:ior)?\s*design(?:ing|er)?\b",
                r"\bin\s+terior\b",
            ],
        ),
        (
            "digital marketing",
            [
                r"\bdigital\s+market(?:ing|er)?\b",
                r"\bdigital\s+marketing\s+agency\b",
                r"\bonline\s+marketing\b",
                r"\bsocial\s+media\s+marketing\b",
                r"\bperformance\s+marketing\b",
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
    ]
    for category, patterns in category_aliases:
        if any(re.search(pattern, value) for pattern in patterns):
            return category

    categories = [
        "decor",
        "clinic",
        "restaurant",
        "real estate",
        "education",
        "coaching",
        "gym",
        "jewellery",
        "fashion",
        "travel",
        "hotel",
        "agency",
        "designing",
        "designer",
        "architect",
        "architecture",
        "furniture",
        "shop",
        "store",
    ]
    for category in categories:
        if category in value:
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


def clean_business_category_answer(text: str) -> str:
    value = sanitize_user_text(text).strip(" .,!?:;-")
    prefix_patterns = [
        r"^(?:my|our)\s+business\s+(?:is|is\s+in|is\s+an?|is\s+into)\s+",
        r"^(?:i|we)\s+(?:run|own|have|operate|do)\s+(?:an?\s+)?",
        r"^(?:mera|meri|hamara|hamari|humara|humari)\s+business\s+",
    ]
    suffix_patterns = [
        r"\s+(?:ka|ki)\s+business\s+(?:hai|hain|h)$",
        r"\s+business\s+(?:hai|hain|h)$",
        r"\s+(?:ka|ki)\s+kaam\s+(?:hai|hain|karte hain|karta hoon|karti hoon)$",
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
        r"^(?:please\s+)?(?:call|contact)\s+me\s+",
        r"^(?:you|your team|the team)\s+can\s+(?:call|contact|connect)\s+(?:me\s+)?",
        r"^(?:aap|team|aapki team|apki team)\s+(?:mujhe\s+)?(?:call|contact|connect)\s+(?:kar lena|kar sakti hai|kar sakte hain|kare)\s+",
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
    cities = {
        "ranchi": "Ranchi",
        "pune": "Pune",
        "mumbai": "Mumbai",
        "delhi": "Delhi",
        "bangalore": "Bangalore",
        "bengaluru": "Bengaluru",
        "hyderabad": "Hyderabad",
        "patna": "Patna",
        "kolkata": "Kolkata",
        "jaipur": "Jaipur",
        "lucknow": "Lucknow",
        "nagpur": "Nagpur",
    }
    for city, normalized_city in cities.items():
        if city in value:
            return normalized_city
    return ""


def detect_lead_process(text: str, current_state: str) -> str:
    value = normalize(text)
    if current_state == "current_lead_process" and includes_any(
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
            "ads",
            "referral",
            "walk",
            "organic",
            "website",
            "whatsapp",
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
    return ""


def detect_pain_points(text: str, current_state: str) -> List[str]:
    value = normalize(text)
    points: List[str] = []
    explicit_pain = current_state == "pain_point" or includes_any(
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
    elif current_state == "pain_point" and includes_any(value, both_terms):
        points.extend(["leads", "follow_up"])
    else:
        if has_lead:
            points.append("leads")
        if has_follow:
            points.append("follow_up")
    if includes_any(value, ["slow", "late", "cold"]):
        points.append("follow_up")
    if includes_any(value, ["quality", "fake", "bad"]):
        points.append("leads")
    if includes_any(value, both_terms) and has_lead:
        points.extend(["leads", "follow_up"])
    return sorted(set(points))


def detect_service_interest(text: str, current_state: str) -> List[str]:
    value = normalize(text)
    services: List[str] = []
    explicit_need = current_state == "service_interest" or includes_any(
        value, ["chahiye", "need", "help", "karwana", "start", "looking for"]
    )
    if explicit_need and includes_any(value, ["ads", "advertising", "meta", "google"]):
        services.append("ads")
    if explicit_need and includes_any(value, ["dono", "dono mein", "both"]):
        services.extend(["ads", "automation"])
    if explicit_need and includes_any(
        value, ["lead generation", "more leads", "zyada leads", "leads"]
    ):
        services.append("lead_generation")
    if explicit_need and includes_any(value, ["follow-up", "calling", "telecaller"]):
        services.append("follow_up")
    if "website" in value:
        services.append("website")
    if includes_any(value, ["social", "content", "reels", "post"]):
        services.append("social_media_content")
    if includes_any(value, ["automation", "crm", "ai calling"]):
        services.append("automation")
    return sorted(set(services))


def detect_urgency(text: str, current_state: str) -> str:
    value = normalize(text)
    explicit_start = current_state == "urgency_timeline" or includes_any(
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
    if includes_any(value, ["next month", "agle mahine", "agle month"]):
        return "later"
    if includes_any(value, ["month", "mahine"]):
        return "this_month"
    if includes_any(value, ["later", "baad"]):
        return "later"
    # If we're explicitly in urgency_timeline state and text is meaningful,
    # capture it as best-effort so the conversation can advance
    if current_state == "urgency_timeline" and meaningful_text(text):
        if includes_any(value, ["ads", "advertisement", "marketing", "campaign", "lead generation", "follow up"]):
            return ""
        if includes_any(value, ["start", "shuru"]):
            return "this_week"
        if includes_any(value, ["planning", "soch", "decide"]):
            return "planning_stage"
        return clean_timeline_answer(text)
    return ""


def detect_decision_maker(text: str, current_state: str) -> str:
    value = normalize(text)
    explicit_decision = current_state == "decision_maker" or includes_any(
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


def detect_callback_time(text: str, current_state: str) -> str:
    value = normalize(text)
    if current_state == "callback_time":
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
        elif value and not merged.get(key):
            merged[key] = value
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


def _as_list(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item]
    if value:
        return [str(value)]
    return []


def build_bot1_handoff(fields: Dict[str, Any], current_state: str = "") -> Dict[str, Any]:
    gate_complete = qualification_gate_complete(fields)
    callback_time = str(fields.get("callback_time") or "")
    completed = current_state in {"call_summary", "completed"} or bool(
        fields.get("conversation_completed")
    )
    call_outcome = ""
    lead_temperature = ""
    next_action = ""

    if fields.get("disposition") == "do_not_contact":
        call_outcome = "do_not_contact"
        lead_temperature = "cold"
        next_action = "mark_dnc"
    elif fields.get("disposition") == "not_interested":
        call_outcome = "not_interested"
        lead_temperature = "cold"
        next_action = "close"
    elif fields.get("busy_callback_requested") and callback_time:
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
            "business_category": str(fields.get("business_category") or ""),
            "city": str(fields.get("city_or_area") or ""),
            "lead_source": str(fields.get("current_lead_process") or ""),
            "pain": _as_list(fields.get("pain_points")),
            "service_interest": _as_list(fields.get("service_interest")),
            "timeline": str(fields.get("urgency_timeline") or ""),
            "decision_maker": str(fields.get("decision_maker_status") or ""),
            "callback_time": callback_time,
        },
        "qualification": {
            "call_outcome": call_outcome,
            "lead_temperature": lead_temperature,
            "next_action": next_action,
            "do_not_contact": bool(fields.get("do_not_contact")),
        },
        "bot2_ready": bool(
            gate_complete
            and completed
            and fields.get("disposition") not in {"not_interested", "do_not_contact"}
        ),
    }


def earliest_missing_state(fields: Dict[str, Any]) -> str:
    if fields.get("conversation_completed"):
        return "completed"
    if fields.get("disposition") == "not_interested":
        return "completed"
    if fields.get("busy_callback_requested"):
        if fields.get("callback_time"):
            return "call_summary"
        return "callback_or_demo"
    if not fields.get("enquiry_confirmed"):
        return "confirm_enquiry"
    for state in FLOW:
        field = FIELD_BY_STATE.get(state)
        if not field:
            continue
        if state == "callback_or_demo" and not qualification_gate_complete(fields):
            continue
        value = fields.get(field)
        if isinstance(value, list):
            if not value:
                return state
        elif not value:
            return state
    return "call_summary"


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
    field = FIELD_BY_STATE.get(current_state)
    if not field:
        return False
    value = extracted.get(field)
    if isinstance(value, list):
        return bool(value)
    return bool(value)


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
    questions = questions_for_language(str(fields.get("lead_language") or "hinglish"))
    return questions["service_interest"]


def callback_question(fields: Dict[str, Any]) -> str:
    questions = questions_for_language(str(fields.get("lead_language") or "hinglish"))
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
    if prev_state == next_state:
        return ""
    if next_state in {"call_summary", "completed"}:
        return ""
    language = str(fields.get("lead_language") or "hinglish")
    if language == "english":
        if fields.get("busy_callback_requested"):
            return "Sure. "
        if prev_state == "confirm_enquiry":
            return "Sure. "
        if prev_state == "business_category":
            return "Got it. "
        if prev_state == "city_or_area":
            return "Got it. "
        if prev_state == "current_lead_process":
            return "Alright. "
        if prev_state == "pain_point":
            pain_points = fields.get("pain_points") or []
            if "leads" in pain_points and "follow_up" in pain_points:
                return "Yes, both are common challenges. "
            if "leads" in pain_points:
                return "Understood, increasing leads is the priority. "
            if "follow_up" in pain_points:
                return "Understood, consistent follow-up improves conversions. "
            return "Understood. "
        if prev_state == "service_interest":
            return "Alright. "
        if prev_state == "urgency_timeline":
            return "Noted. "
        if prev_state == "decision_maker":
            return "Alright. "
        return ""
    if fields.get("busy_callback_requested"):
        return "बिल्कुल। "

    if prev_state == "confirm_enquiry":
        return "हाँ जी। तो "

    elif prev_state == "business_category":
        return "ठीक है। "

    elif prev_state == "city_or_area":
        return "ठीक है। "

    elif prev_state == "current_lead_process":
        return "ठीक है। "

    elif prev_state == "pain_point":
        pain_points = fields.get("pain_points") or []
        if "leads" in pain_points and "follow_up" in pain_points:
            return "हाँ, यह दोनों ही common problem है। "
        elif "leads" in pain_points:
            return "हाँ, leads बढ़ाना ही priority है। "
        elif "follow_up" in pain_points:
            return "हाँ, follow up सही नहीं हो तो conversion नहीं होता। "
        return "समझ गया। "

    elif prev_state == "service_interest":
        return "ठीक है। "

    elif prev_state == "urgency_timeline":
        return "Noted. "

    elif prev_state == "decision_maker":
        return ""

    return ""


def combine_prefix_and_question(prefix: str, question: str) -> str:
    if not prefix:
        return question
    stripped = prefix.strip()
    if stripped and stripped[-1] in {'.', '!', '?', '।', '\u0964'}:
        return prefix + question[0].upper() + question[1:]
    else:
        return prefix + question


def question_for(state: str, fields: Dict[str, Any], _history: List[Dict[str, Any]]) -> str:
    language = str(fields.get("lead_language") or "hinglish")
    questions = questions_for_language(language)
    if state == "completed":
        if fields.get("disposition") == "do_not_contact":
            if language == "english":
                return "Understood. We will not contact you again. Thank you."
            return "Samajh gaya. Hum aapko dobara contact nahi karenge. Thank you."
        if fields.get("disposition") == "not_interested":
            if language == "english":
                return "No problem. Our team is available whenever you need us. Thank you."
            return "ठीक है जी, कोई बात नहीं। कभी भी ज़रूरत हो तो हमारी team available है। Thank you."
        return questions["completed"]
    if state == "current_lead_process":
        question = questions["current_lead_process"]
    elif state == "callback_or_demo":
        question = callback_question(fields)
    else:
        question = service_interest_question(fields) if state == "service_interest" else questions[state]
    if fields.get("early_callback_time") and not qualification_gate_complete(fields):
        if language == "english":
            return f"Sure, just one thing first. {question}"
        return f"Sure, pehle ek cheez, {question}"
    return question


def repeat_question_for(state: str, fields: Dict[str, Any], history: List[Dict[str, Any]]) -> str:
    language = str(fields.get("lead_language") or "hinglish")
    questions = questions_for_language(language)
    repeat_questions = repeat_questions_for_language(language)
    value = compact_text(history[-1]["text"]) if history else ""
    if state == "business_category" and includes_any(
        value, ["kya bol", "repeat", "dobara", "samajh nahi"]
    ):
        return repeat_questions["business_category"]
    if state == "current_lead_process" and fields.get("city_or_area"):
        return questions["current_lead_process"]
    return repeat_questions.get(state) or question_for(state, fields, history)


def extract_fields(user_text: str, current_state: str) -> Dict[str, Any]:
    clean_text = sanitize_user_text(user_text)
    extracted: Dict[str, Any] = {"lead_language": detect_language(clean_text)}
    value = normalize(clean_text)

    if is_busy_lead(clean_text):
        extracted["busy_callback_requested"] = True

    if is_do_not_contact(clean_text):
        extracted["disposition"] = "do_not_contact"
        extracted["do_not_contact"] = True
        extracted["conversation_completed"] = True
    elif is_not_interested(clean_text):
        extracted["disposition"] = "not_interested"
        extracted["conversation_completed"] = True

    if current_state == "confirm_enquiry" or includes_any(
        value, ["yes", "haan", "ji", "boliye", "bolo", "right", "ki thi"]
    ):
        extracted["enquiry_confirmed"] = True

    callback_time = detect_callback_time(clean_text, current_state)
    explicit_early_callback = includes_any(
        value,
        ["call", "callback", "call back", "connect"],
    ) or bool(extracted.get("busy_callback_requested"))
    if (
        callback_time
        and current_state != "callback_or_demo"
        and explicit_early_callback
    ):
        extracted["early_callback_time"] = callback_time

    business = detect_business_category(clean_text)
    if business:
        extracted["business_category"] = business

    city = detect_city(clean_text)
    if city and current_state != "city_or_area":
        extracted["city_or_area"] = city

    lead_process = detect_lead_process(clean_text, current_state)
    if lead_process:
        extracted["current_lead_process"] = lead_process

    pain_points = detect_pain_points(clean_text, current_state)
    if pain_points:
        extracted["pain_points"] = pain_points
        if "leads" in pain_points and "follow_up" in pain_points:
            extracted["pain_point_status"] = "both"
        elif "leads" in pain_points:
            extracted["pain_point_status"] = "leads"
        elif "follow_up" in pain_points:
            extracted["pain_point_status"] = "follow_up"
    elif current_state == "pain_point" and meaningful_text(clean_text):
        extracted["pain_points"] = ["leads"]
        extracted["pain_point_status"] = "best_effort"

    service_interest = detect_service_interest(clean_text, current_state)
    if service_interest:
        extracted["service_interest"] = service_interest

    urgency = detect_urgency(clean_text, current_state)
    if urgency:
        extracted["urgency_timeline"] = urgency

    decision_maker = detect_decision_maker(clean_text, current_state)
    if decision_maker:
        extracted["decision_maker_status"] = decision_maker

    business_fallback = clean_business_category_answer(clean_text)
    if (
        current_state == "business_category"
        and not callback_time
        and not extracted.get("business_category")
        and meaningful_text(business_fallback)
        and not is_weak_business_fallback(business_fallback)
        and not should_block_fallback_capture(clean_text)
    ):
        extracted["business_category"] = business_fallback
    city_fallback = clean_city_answer(clean_text)
    if (
        current_state == "city_or_area"
        and not callback_time
        and not extracted.get("city_or_area")
        and is_plausible_city_fallback(city_fallback)
        and not should_block_fallback_capture(clean_text)
    ):
        normalized_city = detect_city(city_fallback)
        if normalized_city and (
            word_count(city_fallback) == 1
            or bool(re.search(r"[\u0900-\u097f]", city_fallback))
        ):
            extracted["city_or_area"] = normalized_city
        else:
            extracted["city_or_area"] = city_fallback
    if (
        current_state == "current_lead_process"
        and not callback_time
        and not extracted.get("current_lead_process")
        and meaningful_text(clean_text)
        and not should_block_fallback_capture(clean_text)
    ):
        extracted["current_lead_process"] = clean_text
    if (
        current_state == "service_interest"
        and not callback_time
        and not extracted.get("service_interest")
        and meaningful_text(clean_text)
        and not should_block_fallback_capture(clean_text)
    ):
        extracted["service_interest"] = [clean_text]
    timeline_fallback = clean_timeline_answer(clean_text)
    if (
        current_state == "urgency_timeline"
        and not callback_time
        and not extracted.get("urgency_timeline")
        and is_plausible_timeline_fallback(timeline_fallback)
        and not should_block_fallback_capture(clean_text)
    ):
        extracted["urgency_timeline"] = timeline_fallback

    if (
        current_state == "decision_maker"
        and not extracted.get("decision_maker_status")
        and not is_confusion_only(clean_text, current_state)
    ):
        if includes_any(normalize(clean_text), ["nahi", "nahin", "no", "not me", "partner se", "boss"]):
            extracted["decision_maker_status"] = "decision_maker_unavailable"
        else:
            extracted["decision_maker_status"] = "decision_maker"

    callback_fallback = clean_callback_time_answer(clean_text)
    if (
        current_state in {"callback_or_demo", "callback_time"}
        and not extracted.get("callback_time")
        and is_plausible_callback_time_fallback(callback_fallback)
        and not should_block_fallback_capture(clean_text)
    ):
        extracted["callback_time"] = callback_fallback

    if callback_time and (
        current_state in {"callback_or_demo", "callback_time"}
        or qualification_gate_complete(merge_fields(empty_fields(), extracted))
    ):
        extracted["callback_time"] = callback_time

    return extracted


class Bot1StateController:
    def __init__(
        self,
        lead_id: str = "",
        agency_id: str = "",
        client_id: str = "",
        conversation_id: str = "",
    ):
        self.lead_id = lead_id
        self.agency_id = agency_id
        self.client_id = client_id
        self.conversation_id = conversation_id
        self.fields = empty_fields()
        self.current_state = "confirm_enquiry"
        self.history: List[Dict[str, Any]] = []
        self.exact_next_question = QUESTIONS["confirm_enquiry"]
        self.brain = load_bot1_brain(client_id)
        self.answer_metadata: Dict[str, Any] = {}
        self._reset_answer_metadata()

    def _reset_answer_metadata(self) -> None:
        self.answer_metadata = {
            "answer": "",
            "answer_source": "",
            "resume_question": "",
            "faq_intent": "",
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

    def _build_response(self) -> Dict[str, Any]:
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
        response.update(deepcopy(self.answer_metadata))
        return response

    def response(self) -> Dict[str, Any]:
        return self._build_response()

    def advance(self, user_text: str) -> Dict[str, Any]:
        self._reset_answer_metadata()
        route_started_at = time.perf_counter()
        text = sanitize_user_text(user_text)
        prev_state = self.current_state
        if self.current_state == "callback_time":
            self.current_state = "callback_or_demo"

        if self.current_state in {"call_summary", "completed"}:
            self.fields["conversation_completed"] = True
            self.current_state = "completed"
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

        language_request = requested_language(text)
        if language_request:
            self.fields["lead_language"] = language_request
            next_question = question_for(self.current_state, self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": self.current_state},
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        self.fields["lead_language"] = response_language(
            text,
            str(self.fields.get("lead_language") or "hinglish"),
        )

        faq_intent = detect_faq_intent(text)
        off_flow_intent = detect_off_flow_question_intent(text)
        can_answer_off_flow = (
            not is_busy_lead(text)
            and not is_not_interested(text)
            and not is_do_not_contact(text)
        )
        if (
            (faq_intent or off_flow_intent)
            and can_answer_off_flow
            and is_compound_answer_question(text)
        ):
            compound_extracted = extract_fields(text, self.current_state)
            compound_extracted["lead_language"] = self.fields["lead_language"]
            if has_pending_field_capture(compound_extracted, self.current_state):
                self.fields = merge_fields(self.fields, compound_extracted)
                if (
                    self.fields.get("early_callback_time")
                    and qualification_gate_complete(self.fields)
                    and not self.fields.get("callback_time")
                ):
                    self.fields["callback_time"] = self.fields["early_callback_time"]

                next_state = earliest_missing_state(self.fields)
                if next_state == "call_summary":
                    self.fields["conversation_completed"] = True

                current_question = question_for(next_state, self.fields, self.history)
                if next_state != prev_state and not (
                    self.fields.get("early_callback_time")
                    and not qualification_gate_complete(self.fields)
                ):
                    prefix = get_bridge_prefix(
                        prev_state, next_state, self.fields, text
                    )
                    current_question = combine_prefix_and_question(
                        prefix, current_question
                    )

                if faq_intent:
                    answer = bot1_brain_reply(
                        faq_intent=faq_intent,
                        text=text,
                        brain=self.brain,
                    )
                    answer_source = "local_brain"
                    metadata_intent = faq_intent
                    llm_eligible = False
                else:
                    answer = bot1_brain_reply(
                        off_flow_intent=off_flow_intent,
                        text=text,
                        brain=self.brain,
                    )
                    answer_source = "local_brain"
                    metadata_intent = off_flow_intent
                    llm_eligible = False

                self._set_answer_metadata(
                    answer=answer,
                    answer_source=answer_source,
                    resume_question=current_question,
                    faq_intent=metadata_intent,
                    route_started_at=route_started_at,
                    llm_eligible=llm_eligible,
                )
                next_question = f"{answer} {current_question}".strip()
                self.history.extend(
                    [
                        {"speaker": "user", "text": text},
                        {
                            "speaker": "bot",
                            "text": next_question,
                            "state": next_state,
                            "intent": metadata_intent,
                        },
                    ]
                )
                self.current_state = next_state
                self.exact_next_question = next_question
                return self._build_response()

        if (
            faq_intent
            and can_answer_off_flow
        ):
            answer = bot1_brain_reply(
                faq_intent=faq_intent,
                text=text,
                brain=self.brain,
            )
            current_question = resume_question_after_faq(
                self.current_state,
                self.fields,
                self.history,
            )
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_brain",
                resume_question=current_question,
                faq_intent=faq_intent,
                route_started_at=route_started_at,
            )
            next_question = f"{answer} {current_question}".strip()
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": self.current_state,
                        "intent": faq_intent,
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        if (
            off_flow_intent
            and can_answer_off_flow
        ):
            answer = bot1_brain_reply(
                off_flow_intent=off_flow_intent,
                text=text,
                brain=self.brain,
            )
            current_question = resume_question_after_faq(
                self.current_state,
                self.fields,
                self.history,
            )
            self._set_answer_metadata(
                answer=answer,
                answer_source="local_brain",
                resume_question=current_question,
                faq_intent=off_flow_intent,
                route_started_at=route_started_at,
                llm_eligible=False,
            )
            next_question = f"{answer} {current_question}".strip()
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {
                        "speaker": "bot",
                        "text": next_question,
                        "state": self.current_state,
                        "intent": off_flow_intent,
                    },
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        if is_confusion_only(text, self.current_state):
            next_question = repeat_question_for(self.current_state, self.fields, self.history)
            self.history.extend(
                [
                    {"speaker": "user", "text": text},
                    {"speaker": "bot", "text": next_question, "state": self.current_state},
                ]
            )
            self.exact_next_question = next_question
            return self._build_response()

        extracted = extract_fields(text, self.current_state)
        extracted["lead_language"] = self.fields["lead_language"]
        self.fields = merge_fields(self.fields, extracted)

        if (
            self.fields.get("early_callback_time")
            and qualification_gate_complete(self.fields)
            and not self.fields.get("callback_time")
        ):
            self.fields["callback_time"] = self.fields["early_callback_time"]

        next_state = earliest_missing_state(self.fields)
        if next_state == "call_summary":
            self.fields["conversation_completed"] = True

        next_question = question_for(next_state, self.fields, self.history)
        if next_state != prev_state and not (self.fields.get("early_callback_time") and not qualification_gate_complete(self.fields)):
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

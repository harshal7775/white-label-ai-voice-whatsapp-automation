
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
    "Hello, Your Local Online team here. You had enquired for marketing services. "
    "Is this a good time to talk?"
)

HOLD_REPLY = "Sure, boliye."
UNCLEAR_REPLY = "Sorry, clear nahi hua. Aap ek baar dobara bolenge?"
BUSY_CALLBACK_QUESTION = "Sure, kaunsa callback time best rahega?"

QUESTIONS = {
    "opening_permission": OPENING_PERMISSION,
    "confirm_enquiry": OPENING_PERMISSION,
    "business_understanding": "Aap kaunsa business chala rahe hain? Aur aap kis city ya market ko serve karte hain?",
    "need_discovery": "Aapko zyada leads chahiye, appointment booking chahiye, better follow up chahiye, content support chahiye, ya full marketing management?",
    "current_process": "Aaj aap leads ka follow up kaise handle kar rahe hain? Kya aap ads run karte hain? Aur kya sales person ya telecaller already hai?",
    "pain_points": "Kya leads cold ho jaati hain? Follow up slow hota hai? Ya enquiries convert nahi ho rahi hain?",
    "volume_urgency": "Ek month mein roughly kitni leads aati hain? Aur aap kitni jaldi start karna chahte hain?",
    "decision_readiness": "Kya aap decision maker hain? Ya next call mein kisi aur ko bhi include karna chahiye?",
    "scheduling": "Kya aap quick demo ya consultation lena chahenge? Kaunsa time best rahega?",
    "completed": "Perfect. Saari details note kar li hain. Hamari team aapse connect karegi. Thank you.",
}

ENGLISH_QUESTIONS = {
    "opening_permission": OPENING_PERMISSION,
    "confirm_enquiry": "Hello, Your Local Online team here. You had enquired for marketing services. Is this a good time to talk?",
    "business_understanding": "What business are you running? Which city or market do you serve?",
    "need_discovery": "Are you looking for more leads, appointment booking, better follow-up, content support, or full marketing management?",
    "current_process": "How are you handling leads today? Do you already run ads? Is there a salesperson or telecaller in place?",
    "pain_points": "Are leads going cold? Is follow-up slow? Are your enquiries not converting?",
    "volume_urgency": "How many leads do you get in a month? How soon do you want to start?",
    "decision_readiness": "Are you the decision-maker? Should we include anyone else on the next call?",
    "scheduling": "Would you like a quick demo or consultation? What time works best?",
    "completed": "Perfect. I have noted all the details. Our team will contact you. Thank you.",
}

REPEAT_QUESTIONS = QUESTIONS
ENGLISH_REPEAT_QUESTIONS = ENGLISH_QUESTIONS

BOT1_BRAIN_DEFAULT_CONFIG: Dict[str, Any] = {
    "brand_name": "Your Local Online",
    "start_state": "opening_permission",
    "intro_permission_message": OPENING_PERMISSION,
    "company_intro": (
        "We are from {brand_name}. We help businesses with leads, ads, "
        "automation and follow-up systems."
    ),
    "call_purpose": (
        "Aapne marketing services ke liye inquiry ki thi, isi follow up ke liye call kiya hai."
    ),
    "location_or_identity_answer": "Main {brand_name} team se bol raha hu. Ye marketing inquiry follow up call hai.",
    "who_are_you_answer": "Main {brand_name} team se bol raha hu. Hum marketing, leads aur automation setup me help karte hain.",
    "services_summary": (
        "Hum ads, lead generation, website, CRM follow up, WhatsApp automation aur AI calling setup me help karte hain."
    ),
    "pricing_policy": "Pricing services aur requirement ke scope par depend karti hai. Exact pricing team short consultation mein guide kar degi.",
    "guarantee_policy": (
        "Guaranteed numbers promise karna sahi nahi hoga, kyunki result budget, offer, market aur follow-up setup par depend karta hai. Team realistic plan consultation mein guide kar degi."
    ),
    "callback_policy": "Team aapko callback par properly guide kar degi.",
    "whatsapp_policy": (
        "Team relevant details WhatsApp par share kar sakti hai after confirming your requirement."
    ),
    "unknown_business_fallback": (
        "Ye exact setup aapke business aur current process ke according depend karega. Team callback par properly guide kar degi."
    ),
    "unrelated_redirect": (
        "Main is call mein mainly aapki marketing requirement confirm kar raha hoon."
    ),
    "greeting_policy": "Hello, haan ji. Main {brand_name} team se bol raha hu.",
    "lead_source_policy": "Aapka contact marketing inquiry ke through mila tha. Main sirf requirement confirm kar raha hu.",
    "competitor_policy": "Hum custom targeting, automation aur proper CRM setup par focus karte hain taaki lead waste na ho. Team consultation mein work showcase kar degi.",
    "existing_agency_policy": "Acha, great! Hum aapke existing setup ko analyze karke gap find karne mein aur optimization mein help kar sakte hain. Team is par callback par properly guide kar degi.",
    "talk_to_manager_policy": "Main team ko inform kar deta hoon, custom requirement ke liye senior manager hi connect karenge callback par.",
    "wrong_number_policy": "Oh, sorry! Lagta hai galat number dial ho gaya.",
    "already_using_policy": "Samjha. Agar aap already run kar rahe hain, toh campaign audit ya optimization ke regarding team guide kar sakti hai consultation mein.",
    "budget_issue_policy": "Samjha. Budget and plans customizable hote hain scope ke according. Team consultation mein aapke budget ke best options discuss kar legi.",
    "trust_scam_policy": "Hum registered marketing team hain aur transparency se kaam karte hain. Humare customer reviews aur work details team share kar degi.",
    "angry_lead_policy": "I am sorry for the inconvenience. Main team ko bolkar aapka number remove karwa deta hoon.",
    "process_question": "Pehle requirement samajhte hain, phir team aapke business ke hisaab se ads, follow-up ya automation ka plan suggest karti hai.",
    "demo_question": "Haan, quick demo ya consultation schedule ho sakta hai. Team call par exact setup explain kar degi.",
    "timeline_setup_question": "Timeline requirement aur setup ke scope par depend karti hai. Basic setup consultation ke baad plan hota hai.",
    "human_callback_faq": "Sure, main note kar raha hoon. Team aapko callback par properly guide karegi.",
    "data_privacy": "Aapka contact enquiry ke through mila hai. Hum sirf requirement follow-up ke liye call kar rahe hain, koi data share nahi hoga.",
    "agency_experience": "Team different local businesses ke liye leads, ads, website aur follow-up systems par kaam karti hai. Exact fit consultation mein guide hoga.",
    "local_market": "Haan, city aur market ke according plan ban sakta hai. Team aapke location ke hisaab se guide karegi.",
    "do_not_call_policy": "Understood. Main do-not-contact note kar raha hoon.",
    "service_categories": {
        "paid_ads": {
            "answer": (
                "Paid ads sahi audience tak pahunch kar relevant enquiries generate karne mein help karte hain."
            ),
            "aliases": ["ads", "paid ads", "advertising"],
        },
        "google_ads": {
            "answer": (
                "Google Ads local search aur Google Search par customers ko connect karne mein help karte hain."
            ),
            "aliases": ["google ads", "google ad", "google adwords"],
        },
        "meta_ads": {
            "answer": (
                "Meta ads target audience ko Facebook aur Instagram par lead forms ke through connect karne mein help karte hain."
            ),
            "aliases": ["meta ads", "facebook ads", "instagram ads", "fb ads", "insta ads"],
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
        "lead_language": "hinglish",
        "awaiting_resume_after_brain": False,
        "pending_state_before_brain": "",
        "last_brain_intent": "",
        "soft_save_attempted": False,
        "already_running_ads": "",
        "salesperson_present": "",
        "monthly_lead_volume": "",
        "include_other_person": "",
        "demo_consultation_interest": "",
        "clarification_attempts": {},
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
    return includes_any(
        value,
        [
            "ek minute",
            "one minute",
            "ruko",
            "ruk jao",
            "hold on",
            "wait",
            "pehle suno",
            "pahle suno",
            "thoda ruko",
        ],
    )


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
    raw = sanitize_user_text(text)
    value = compact_text(raw)
    if not value or is_non_answer_noise(raw):
        return False
    faq = detect_faq_intent(raw)
    if faq:
        if faq == "demo_question" and current_state in {"scheduling", "callback_time", "callback_or_demo"}:
            pass
        else:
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


def detect_off_flow_question_intent(text: str, current_state: str = "") -> str:
    value = compact_text(text)
    
    # 1. Hard Stops & Objections (matched always, no question check needed)
    if is_wrong_number(text):
        return "wrong_number"
        
    if includes_any(value, ["irritate", "badtameez", "abuse", "time waste", "dont waste time", "gussa", "angry", "chutiya", "bakwas", "bakwaas"]):
        return "angry_lead"
        
    if includes_any(value, ["already have an agency", "already working with", "existing agency", "meri agency hai", "dusri agency", "agency kaam kar rahi", "agency hai"]):
        return "existing_agency"
        
    if includes_any(value, ["talk to owner", "talk to manager", "owner se baat", "manager se baat", "boss se baat", "senior se baat", "director se baat"]):
        return "talk_to_manager"
        
    if includes_any(value, ["already doing marketing", "already running ads", "ads chal rahe", "already using", "already run", "khud karte hain", "hum khud", "khud hi karte"]):
        return "already_using"
        
    if includes_any(value, ["no budget", "costly", "expensive", "budget nahi", "budget nhi", "paisa nahi", "paise nahi", "mehenga", "bohot mehenga", "budget issue", "charges jyada"]):
        return "budget_issue"
        
    if includes_any(value, ["scam", "fake", "fraud", "fake call", "spam"]):
        return "trust_scam"

    if includes_any(value, ["competitor", "competitors", "how are you different", "baaki agency", "dusri agency se alag", "different from others", "why choose you", "why you", "dusri company"]):
        return "competitor_comparison"

    # 2. Service Explanations (require question context to avoid false matches during qualification responses)
    is_q = is_lead_question(text, current_state) or "?" in text or includes_any(value, ["kya", "kaise", "help", "work", "what", "how", "explain", "details", "batao", "bataiye"])
    
    if is_q:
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
        if includes_any(value, ["process kya", "kaise kaam", "kaise work", "how does it work", "how do you work", "what is the process"]):
            return "service_process"
        if includes_any(value, ["kitna time", "kitne din", "how long", "how much time", "kab tak"]):
            return "delivery_timeline"
        if includes_any(value, ["human se", "person se", "team se", "manager se", "expert se", "speak to someone", "talk to someone", "talk to your team"]):
            return "human_callback"
        if includes_any(value, ["guarantee", "guaranteed", "result milega", "results milenge", "kitni leads", "how many leads", "sales guarantee"]):
            return "results_expectation"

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
    cities = {
        "ranchi": "Ranchi",
        "pune": "Pune",
        "navi mumbai": "Navi Mumbai",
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
    if explicit_need and includes_any(value, ["ads", "advertising", "meta", "google"]):
        services.append("ads")
    # "dono" = both ads + automation, but only when NOT used in a problem/issue context
    if explicit_need and includes_any(value, ["dono", "dono mein", "both"]) and not includes_any(value, ["issue", "problem", "dikkat", "pareshani"]):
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
    is_wa_details_request = "whatsapp" in value and includes_any(value, ["send", "share", "details", "detail", "message", "bhej", "bata do", "information"])
    if not is_wa_details_request:
        if includes_any(value, ["automation", "crm", "ai calling", "whatsapp", "whatsapp automation", "whatsapp follow-up"]):
            services.append("automation")
    return sorted(set(services))


def detect_urgency(text: str, current_state: str) -> str:
    value = normalize(text)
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
    # If we're explicitly in volume_urgency state and text is meaningful,
    # capture it as best-effort so the conversation can advance
    if current_state == "volume_urgency" and meaningful_text(text):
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


def detect_monthly_lead_volume(text: str) -> str:
    value = normalize(text)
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
    
    dm_yes = ["yes", "haan", "han", "ha", "ji", "owner", "boss", "myself", "i make", "me only", "decide", "owner hoon"]
    dm_no = ["no", "nahi", "nahin", "partner", "manager", "director", "boss decides", "not me", "partner decides"]
    
    is_negated = includes_any(value, ["nahi", "nahin", "nhi", "not ", "nope"])
    if not is_negated and includes_any(value, dm_yes):
        res["decision_maker_status"] = "decision_maker"
    elif includes_any(value, dm_no):
        res["decision_maker_status"] = "decision_maker_unavailable"
        
    inc_yes = ["include", "partner", "wife", "husband", "manager", "boss", "other person", "someone else", "co-owner", "director", "unko bhi", "unhe bhi", "unko", "unhe"]
    inc_no = ["no", "only me", "no one", "single", "kisi aur ko nahi", "nahi chahiye", "kisi aur"]
    
    if includes_any(value, inc_yes):
        res["include_other_person"] = "yes"
    elif includes_any(value, inc_no):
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
    norm = normalize(text)
    repeat_terms = [
        "repeat", "didn't hear", "please repeat", "kya bola", "dobara bolo",
        "samajh nahi aaya", "samajh nahi aya", "dobara", "ek baar fir", "ek baar phir",
        "say again", "pardon"
    ]
    return includes_any(norm, repeat_terms)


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

    # 4. pain_points: complete when at least one pain point is captured
    if not fields.get("pain_points"):
        return "pain_points"

    # 5. volume_urgency: complete when BOTH monthly lead volume AND start timeline are captured
    if not fields.get("monthly_lead_volume") or not fields.get("urgency_timeline"):
        return "volume_urgency"

    # 6. decision_readiness: complete when decision-maker status or include-other-person info is captured
    if not fields.get("decision_maker_status") and not fields.get("include_other_person"):
        return "decision_readiness"

    # 7. scheduling: complete when demo/consultation interest or callback/demo time is captured
    if not fields.get("demo_consultation_interest") and not fields.get("callback_time"):
        return "scheduling"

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
        if prev_state == "business_understanding":
            return "Got it. "
        if prev_state == "need_discovery":
            return "Alright. "
        if prev_state == "current_process":
            return "Alright. "
        if prev_state == "pain_points":
            pain_points = fields.get("pain_points") or []
            if "leads" in pain_points and "follow_up" in pain_points:
                return "Yes, both are common challenges. "
            if "leads" in pain_points:
                return "Understood, increasing leads is the priority. "
            if "follow_up" in pain_points:
                return "Understood, consistent follow-up improves conversions. "
            return "Understood. "
        if prev_state == "volume_urgency":
            return "Noted. "
        if prev_state == "decision_readiness":
            return "Alright. "
        return ""
    if fields.get("busy_callback_requested"):
        return "Bilkul. "

    if prev_state == "confirm_enquiry":
        return "Haan ji. Toh "

    elif prev_state == "business_understanding":
        return "Thik hai. "

    elif prev_state == "need_discovery":
        return "Thik hai. "

    elif prev_state == "current_process":
        return "Thik hai. "

    elif prev_state == "pain_points":
        pain_points = fields.get("pain_points") or []
        if "leads" in pain_points and "follow_up" in pain_points:
            return "Haan, yeh dono hi common problem hain. "
        elif "leads" in pain_points:
            return "Haan, leads badhana hi priority hai. "
        elif "follow_up" in pain_points:
            return "Haan, follow up sahi nahi ho toh conversion nahi hota. "
        return "Samajh gaya. "

    elif prev_state == "volume_urgency":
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


def combine_answer_and_question(answer: str, question: str) -> str:
    answer = str(answer or "").strip()
    question = str(question or "").strip()
    if answer and question:
        return f"{answer} {question}"
    return answer or question


def question_for(state: str, fields: Dict[str, Any], _history: List[Dict[str, Any]]) -> str:
    if state in {"opening_permission", "confirm_enquiry"}:
        return OPENING_PERMISSION
    language = str(fields.get("lead_language") or "hinglish")
    questions = questions_for_language(language)
    if state == "completed":
        disp = fields.get("disposition")
        if disp == "do_not_contact":
            if language == "english":
                return "Understood. We will not contact you again. Thank you."
            return "Samajh gaya. Hum aapko dobara contact nahi karenge. Thank you."
        if disp == "angry_lead":
            if language == "english":
                return "I am sorry for the inconvenience. We will remove your number. Thank you."
            return "I am sorry for the inconvenience. Main team ko bolkar aapka number remove karwa deta hoon. Thank you."
        if disp == "wrong_number":
            if language == "english":
                return "Oh, sorry! It seems we dialed the wrong number. Thank you."
            return "Oh, sorry! Lagta hai galat number dial ho gaya. Thank you."
        if disp == "not_interested":
            if language == "english":
                return "No problem. Our team is available whenever you need us. Thank you."
            return "Thik hai ji, koi baat nahi. Kabhi bhi zaroorat ho toh humari team available hai. Thank you."
        return questions["completed"]
        
    if state == "business_understanding":
        if fields.get("business_category") and not fields.get("city_or_area"):
            if language == "english":
                return "Got it, {}. Which city or market do you serve?".format(fields["business_category"])
            return "Samajh gaya, {}. Aap kis city ya market ko serve karte hain?".format(fields["business_category"])
        if fields.get("city_or_area") and not fields.get("business_category"):
            if language == "english":
                return "Got it, {}. What business are you running?".format(fields["city_or_area"])
            return "Samajh gaya, {}. Aap kaunsa business chala rahe hain?".format(fields["city_or_area"])
            
    question = questions.get(state, "")
    if fields.get("early_callback_time") and not qualification_gate_complete(fields):
        if language == "english":
            return f"Sure, just one thing first. {question}"
        return f"Sure, pehle ek cheez, {question}"
    return question


def repeat_question_for(state: str, fields: Dict[str, Any], history: List[Dict[str, Any]]) -> str:
    language = str(fields.get("lead_language") or "hinglish")
    questions = questions_for_language(language)
    return questions.get(state) or question_for(state, fields, history)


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

    callback_time = detect_callback_time(clean_text, current_state)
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
    business_cat = detect_business_category(clean_text)
    if business_cat:
        extracted["business_category"] = business_cat
        # Find the raw match in clean_text to preserve the meaningful phrase in business
        raw_match = ""
        category_aliases = [
            (
                "interior",
                [
                    r"\binterior\s+design(?:ing|er)?\b",
                    r"\binter(?:ior)?\s*design(?:ing|er)?\b",
                    r"\binteri(?:or|er|ar)\b",
                    r"\bin\s+terior\b",
                ],
            ),
            (
                "digital marketing",
                [
                    r"\bdigital\s+marketing\s+agency\b",
                    r"\bdigital\s+market(?:ing|er)?\b",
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
        for cat, patterns in category_aliases:
            if cat == business_cat:
                for pattern in patterns:
                    m = re.search(pattern, clean_text, re.IGNORECASE)
                    if m:
                        raw_match = m.group(0)
                        break
                if raw_match:
                    break
        if not raw_match:
            simple_categories = [
                "decor", "clinic", "restaurant", "real estate", "education", "coaching",
                "gym", "jewellery", "fashion", "travel", "hotel", "agency", "designing",
                "designer", "architect", "architecture", "furniture", "shop", "store"
            ]
            for cat in simple_categories:
                if cat in business_cat:
                    m = re.search(r'\b' + re.escape(cat) + r'\b', clean_text, re.IGNORECASE)
                    if m:
                        raw_match = m.group(0)
                        break
        if raw_match:
            extracted["business"] = raw_match[0].upper() + raw_match[1:] if len(raw_match) > 1 else raw_match.upper()
        else:
            extracted["business"] = business_cat

    city = detect_city(clean_text)
    if city:
        extracted["city_or_area"] = city

    # Fallbacks for business_understanding
    if current_state == "business_understanding" and not callback_time:
        current_process_fields = detect_current_process_fields(clean_text)
        business_fallback = clean_business_category_answer(clean_text)
        if not current_process_fields and not extracted.get("business_category") and meaningful_text(business_fallback) and not is_weak_business_fallback(business_fallback) and not should_block_fallback_capture(clean_text):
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
            
        city_fallback = clean_city_answer(clean_text)
        if not extracted.get("city_or_area") and is_plausible_city_fallback(city_fallback) and not should_block_fallback_capture(clean_text):
            normalized_city = detect_city(city_fallback)
            if normalized_city and (word_count(city_fallback) == 1 or bool(re.search(r"[\u0900-\u097f]", city_fallback))):
                extracted["city_or_area"] = normalized_city
            else:
                extracted["city_or_area"] = city_fallback

    # Extraction for need_discovery
    service_interest = detect_service_interest(clean_text, current_state)
    if service_interest:
        extracted["service_interest"] = service_interest

    if current_state == "need_discovery" and not callback_time:
        if not extracted.get("service_interest") and meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            if not includes_any(value, ["issue", "problem", "dikkat", "pareshani"]):
                extracted["service_interest"] = [clean_text]

    # Extraction for current_process
    proc_fields = detect_current_process_fields(clean_text)
    if proc_fields:
        extracted.update(proc_fields)
        
    if current_state in {"current_process", "current_lead_process"}:
        lead_process = detect_lead_process(clean_text, current_state)
        if lead_process:
            extracted["current_lead_process"] = lead_process

    if current_state == "current_process" and not callback_time:
        if not extracted.get("current_lead_process") and meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            extracted["current_lead_process"] = clean_text
        if meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            if "already_running_ads" not in extracted:
                extracted["already_running_ads"] = "unknown"
            if "salesperson_present" not in extracted:
                extracted["salesperson_present"] = "unknown"

    # Extraction for pain_points
    pain_points = detect_pain_points(clean_text, current_state)
    if pain_points:
        extracted["pain_points"] = pain_points

    if current_state == "pain_points" and not callback_time:
        if not extracted.get("pain_points") and meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            extracted["pain_points"] = ["other stated pain"]

    # Extraction for volume_urgency
    volume = detect_monthly_lead_volume(clean_text)
    if volume:
        extracted["monthly_lead_volume"] = volume
        
    urgency = detect_urgency(clean_text, current_state)
    if urgency:
        extracted["urgency_timeline"] = urgency

    if current_state == "volume_urgency" and not callback_time:
        if meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            if "monthly_lead_volume" not in extracted:
                extracted["monthly_lead_volume"] = volume or clean_text
            if "urgency_timeline" not in extracted:
                if not includes_any(value, ["ads", "advertisement", "marketing", "campaign", "lead generation", "follow up"]):
                    extracted["urgency_timeline"] = urgency or clean_text

    # Extraction for decision_readiness
    explicit_dr = current_state == "decision_readiness" or includes_any(
        value,
        ["decision", "owner", "boss", "partner", "manager", "director", "decide", "myself", "i make", "me only", "owner hoon", "partner decides", "boss decides"]
    )
    if explicit_dr:
        dr_fields = detect_decision_readiness_fields(clean_text)
        if dr_fields:
            extracted.update(dr_fields)

    if current_state == "decision_readiness":
        if meaningful_text(clean_text) and not is_confusion_only(clean_text, current_state):
            if "decision_maker_status" not in extracted:
                extracted["decision_maker_status"] = "decision_maker"
            if "include_other_person" not in extracted:
                extracted["include_other_person"] = "no"

    # Extraction for scheduling
    explicit_demo = current_state == "scheduling" or includes_any(
        value,
        ["demo", "consultation", "quick demo", "no demo", "no consultation", "interested"]
    )
    if explicit_demo:
        demo_interest = detect_demo_consultation_interest(clean_text)
        if demo_interest:
            extracted["demo_consultation_interest"] = demo_interest

    if callback_time and (
        current_state == "scheduling"
        or qualification_gate_complete(merge_fields(empty_fields(), extracted))
    ):
        extracted["callback_time"] = callback_time

    if current_state == "scheduling":
        if meaningful_text(clean_text) and not should_block_fallback_capture(clean_text):
            if "demo_consultation_interest" not in extracted:
                extracted["demo_consultation_interest"] = (
                    extracted.get("demo_consultation_interest") or "yes"
                )
            if "callback_time" not in extracted:
                fallback_time = clean_callback_time_answer(clean_text) or "tomorrow"
                if is_plausible_callback_time_fallback(fallback_time):
                    extracted["callback_time"] = fallback_time

    return extracted


def is_resume_intent(text: str) -> bool:
    value = compact_text(text)
    resume_terms = [
        "okay", "ok", "continue", "haan bolo", "haan boliye", "ji boliye", "bolo", "boliye",
        "theek hai", "thik hai", "yes", "go ahead", "aage bolo", "aage batao", "haan", "ha",
        "sure", "go on", "proceed", "tell me", "ji", "yes please", "please go ahead"
    ]
    words = value.split()
    if len(words) <= 4 and includes_any(value, resume_terms):
        return True
    return False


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
    ):
        self.lead_id = lead_id
        self.agency_id = agency_id
        self.client_id = client_id
        self.conversation_id = conversation_id
        self.brain = load_bot1_brain(client_id)
        self.fields = empty_fields()
        
        self.current_state = "opening_permission"
        self.history: List[Dict[str, Any]] = []
        self.exact_next_question = OPENING_PERMISSION
            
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
            next_state = earliest_missing_state(self.fields)
            next_question = question_for(next_state, self.fields, self.history)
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
            next_question = question_for(self.current_state, self.fields, self.history)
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
            self.fields["lead_language"] = response_language(
                text,
                str(self.fields.get("lead_language") or "hinglish"),
            )

        # --- PRIORITY 1: Hard Stop / Wrong Number / Do Not Call / Not Interested ---
        is_dnc = is_do_not_contact(text)
        is_wrong = is_wrong_number(text)
        is_not_int = is_not_interested(text)

        if is_dnc or off_flow_intent == "angry_lead":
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
                        "intent": "angry_lead" if off_flow_intent == "angry_lead" else "dnc",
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
                language = str(self.fields.get("lead_language") or "hinglish")
                if language == "english":
                    answer = "I understand. Bas website aur basic campaign details WhatsApp par share kar sakte hain, free comparison ke liye. Kya basic requirement confirm kar sakte hain?"
                else:
                    answer = "Samjha. Bas aakhri cheez, hamari team details aur work portfolio WhatsApp par share kar degi, free comparison ke liye. Kya basic requirement confirm kar sakte hain?"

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

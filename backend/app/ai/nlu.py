"""Deterministic language understanding: intents, profile extraction, persona and sentiment.

Rule-based on purpose: it runs on every turn in well under a millisecond, works when no LLM is
reachable, and is measured against labelled datasets in backend/evals/. Precision is favoured over
recall — a wrong fact in a lead profile costs more than a missing one, and the LLM extractor
(engine.py) fills gaps with schema-validated output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from typing import Any

from app.ai.kb import load_kb

# ── Intents ─────────────────────────────────────────────────────────────
# Base triggers come from the KB's own routing table (_agent_routing.intents); these extend them
# with Hinglish and phrasing seen in student conversations.
_EXTRA_TRIGGERS: dict[str, list[str]] = {
    "cost_inquiry": [
        "kitna",
        "kitne",
        "paisa",
        "paise",
        "kharcha",
        "expense",
        "expenses",
        "living cost",
        "cost of living",
        "rent",
        "tuition",
        "total cost",
        "how much",
        "fees",
        "fee",
    ],
    "university_inquiry": [
        "universities",
        "university",
        "best uni",
        "ranking",
        "rankings",
        "russell group",
        "qs",
        "colleges",
        "shortlist",
        "which uni",
    ],
    "visa_inquiry": [
        "visa",
        "cas",
        "bank balance",
        "28 day",
        "28-day",
        "funds",
        "biometric",
        "ihs",
        "health surcharge",
        "gnib",
        "irp",
        "refusal",
        "rejected",
        "maintenance funds",
    ],
    "ielts_pte_inquiry": [
        "ielts",
        "pte",
        "toefl",
        "duolingo",
        "band",
        "bands",
        "moi",
        "waiver",
        "english test",
        "english requirement",
    ],
    "scholarship_inquiry": [
        "scholarship",
        "scholarships",
        "chevening",
        "great scholarship",
        "commonwealth",
        "funding",
        "stipend",
        "financial aid",
        "saltire",
        "fully funded",
    ],
    "post_study_work": [
        "graduate route",
        "psw",
        "stay back",
        "stay-back",
        "post study",
        "post-study",
        "work permit",
        "job",
        "jobs",
        "salary",
        "part time",
        "part-time",
        "settle",
        "skilled worker",
        "stamp 1g",
        "work after",
        "work while",
    ],
    "course_inquiry": [
        "msc",
        "mba",
        "masters",
        "master's",
        "course",
        "courses",
        "program",
        "programme",
        "modules",
        "specialisation",
        "specialization",
    ],
    "ireland_inquiry": ["ireland", "dublin", "cork", "galway", "limerick", "trinity", "ucd", "tcd", "dcu"],
    "document_inquiry": [
        "documents",
        "document",
        "sop",
        "statement of purpose",
        "lor",
        "recommendation",
        "transcript",
        "transcripts",
        "resume",
        "cv",
        "checklist",
        "apostille",
        "wes",
    ],
    "loan_inquiry": [
        "loan",
        "loans",
        "sbi",
        "hdfc credila",
        "credila",
        "avanse",
        "prodigy",
        "collateral",
        "emi",
        "borrow",
        "interest rate",
    ],
    "accommodation_inquiry": ["accommodation", "hostel", "halls", "housing", "flat", "room", "rent a"],
    "booking": [
        "book",
        "appointment",
        "session",
        "counsellor",
        "counselor",
        "call back",
        "callback",
        "talk to someone",
        "speak to",
        "human",
        "meeting",
        "schedule",
    ],
}
INTENTS = [*_EXTRA_TRIGGERS, "greeting", "other"]

# Retrieval boost: an intent prefers chunks whose id contains one of these markers.
INTENT_MARKERS: dict[str, tuple[str, ...]] = {
    "cost_inquiry": ("cost", "expenses", "financial", "calculator", "course:"),
    "university_inquiry": ("uni:", "kbuni:", "finder"),
    "visa_inquiry": ("visa", "genuine", "financial_requirements"),
    "ielts_pte_inquiry": ("ielts", "english"),
    "scholarship_inquiry": ("scholarship",),
    "post_study_work": ("post_study", "work", "graduate"),
    "course_inquiry": ("course", "comparison", "finder"),
    "ireland_inquiry": ("ireland",),
    "document_inquiry": ("document", "sop"),
    "loan_inquiry": ("loan",),
    "accommodation_inquiry": ("accommodation",),
}

_MODIFIER_INTENTS = {"ireland_inquiry"}


@lru_cache(maxsize=1)
def _triggers() -> dict[str, list[re.Pattern]]:
    routing = load_kb().comprehensive.get("_agent_routing", {}).get("intents", {})
    out: dict[str, list[re.Pattern]] = {}
    for intent, extra in _EXTRA_TRIGGERS.items():
        words = {w.lower() for w in extra} | {w.lower() for w in routing.get(intent, {}).get("triggers", [])}
        out[intent] = [re.compile(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])") for w in sorted(words)]
    return out


_GREETING = re.compile(r"\s*(hi+|hello|hey|namaste|namaskar|good (morning|afternoon|evening))[\s!.,]*")


def classify_intent(text: str) -> tuple[str, float]:
    """Return (intent, confidence). 'greeting' for a bare greeting, 'other' when nothing matches."""
    lower = text.lower()
    if _GREETING.fullmatch(lower):
        return "greeting", 1.0
    scores = {intent: sum(1 for p in pats if p.search(lower)) for intent, pats in _triggers().items()}
    # A country is a modifier: prefer the substantive intent when one is present.
    best = max(scores, key=lambda k: scores[k] - (0.5 if k in _MODIFIER_INTENTS else 0))
    if scores[best] == 0:
        return "other", 0.0
    return best, round(scores[best] / sum(scores.values()), 2)


# ── Extraction ──────────────────────────────────────────────────────────
@dataclass
class Extraction:
    value: Any
    confidence: str  # confirmed | inferred | parent_reported


@dataclass
class TurnFacts:
    fields: dict[str, Extraction] = field(default_factory=dict)
    flags: dict[str, bool] = field(default_factory=dict)
    proxy_caller: bool = False

    def put(self, name: str, value: Any, confirmed: bool) -> None:
        if value in (None, "", []):
            return
        self.fields[name] = Extraction(value, "confirmed" if confirmed else "inferred")

    def values(self) -> dict[str, Any]:
        return {k: v.value for k, v in self.fields.items()}


INDIAN_CITIES = [
    "mumbai",
    "navi mumbai",
    "thane",
    "pune",
    "delhi",
    "new delhi",
    "noida",
    "gurgaon",
    "gurugram",
    "faridabad",
    "ghaziabad",
    "bangalore",
    "bengaluru",
    "hyderabad",
    "secunderabad",
    "chennai",
    "kolkata",
    "ahmedabad",
    "surat",
    "vadodara",
    "rajkot",
    "jaipur",
    "lucknow",
    "kanpur",
    "nagpur",
    "nashik",
    "aurangabad",
    "indore",
    "bhopal",
    "chandigarh",
    "ludhiana",
    "amritsar",
    "jalandhar",
    "patna",
    "ranchi",
    "bhubaneswar",
    "guwahati",
    "kochi",
    "cochin",
    "trivandrum",
    "thiruvananthapuram",
    "coimbatore",
    "madurai",
    "mysore",
    "mysuru",
    "mangalore",
    "visakhapatnam",
    "vizag",
    "vijayawada",
    "dehradun",
    "goa",
    "kolhapur",
    "solapur",
    "raipur",
    "jammu",
    "srinagar",
    "varanasi",
    "agra",
    "meerut",
    "prayagraj",
    "udaipur",
    "jodhpur",
]
_CITY_RE = re.compile(
    r"(?<![a-z])(" + "|".join(re.escape(c) for c in sorted(INDIAN_CITIES, key=len, reverse=True)) + r")(?![a-z])"
)
_CITY_CANON = {
    "bengaluru": "Bangalore",
    "gurugram": "Gurgaon",
    "mysuru": "Mysore",
    "cochin": "Kochi",
    "vizag": "Visakhapatnam",
    "new delhi": "Delhi",
}

_NOT_NAMES = {
    "from",
    "interested",
    "looking",
    "planning",
    "a",
    "an",
    "the",
    "currently",
    "studying",
    "working",
    "doing",
    "not",
    "very",
    "so",
    "just",
    "also",
    "here",
    "calling",
    "fine",
    "good",
    "okay",
    "ok",
    "yes",
    "no",
    "sure",
    "thinking",
    "confused",
    "worried",
    "in",
    "at",
    "done",
    "graduating",
    "final",
    "pursuing",
    "student",
    "going",
    "trying",
    "hoping",
    "applying",
    "keen",
    "ready",
    "unsure",
    "new",
    "really",
    "quite",
    "still",
    "bit",
    "little",
    "thankful",
    "happy",
    "glad",
    "great",
    "well",
    "fresher",
    "employed",
    "unemployed",
    "free",
    "available",
    "busy",
    "aware",
    "asking",
    "wondering",
    "searching",
    "considering",
    "parent",
    "father",
    "mother",
    "his",
    "her",
    "my",
    "we",
    "our",
    "and",
    "is",
    "are",
    "was",
    "to",
    "for",
    "with",
    "about",
    "into",
    "of",
    "on",
    "bachelor",
    "masters",
    "engineer",
    "graduate",
    "undergraduate",
    "hindi",
    "english",
    "marathi",
    "indian",
    "india",
    "uk",
    "ireland",
    "dubai",
    "london",
    "mba",
    "msc",
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank",
    "please",
    "want",
    "need",
    "would",
    "like",
    "can",
    "will",
}

FIELD_KEYWORDS: list[tuple[str, list[str]]] = [
    (
        "Data Science",
        [
            "data science",
            "data analytics",
            "machine learning",
            "artificial intelligence",
            "ai",
            "business analytics",
            "big data",
            "data scientist",
            "data analyst",
        ],
    ),
    (
        "Computer Science",
        [
            "computer science",
            "computer engineering",
            "software",
            "cse",
            "information technology",
            "cyber security",
            "cybersecurity",
            "bca",
            "mca",
            "computing",
            "software engineer",
        ],
    ),
    (
        "Business",
        [
            "business",
            "management",
            "mba",
            "marketing",
            "bba",
            "commerce",
            "bcom",
            "b.com",
            "human resources",
            "supply chain",
            "international business",
        ],
    ),
    (
        "Finance",
        [
            "finance",
            "accounting",
            "accountancy",
            "economics",
            "banking",
            "fintech",
            "investment",
            "chartered accountant",
        ],
    ),
    (
        "Engineering",
        [
            "mechanical",
            "civil engineering",
            "electrical",
            "electronics",
            "chemical engineering",
            "aerospace",
            "ece",
            "eee",
            "robotics",
            "engineering",
        ],
    ),
    (
        "Medicine & Health",
        [
            "medicine",
            "medical",
            "mbbs",
            "nursing",
            "pharmacy",
            "public health",
            "healthcare",
            "biotech",
            "biotechnology",
            "dentistry",
            "bds",
        ],
    ),
    ("Law", ["law", "llb", "llm", "legal"]),
    (
        "Psychology & Social Sciences",
        [
            "psychology",
            "sociology",
            "social science",
            "social sciences",
            "international relations",
            "political science",
            "humanities",
        ],
    ),
    (
        "Arts & Design",
        ["design", "architecture", "fashion", "fine arts", "media", "journalism", "film", "english literature"],
    ),
]
_FIELD_RES = [
    (label, [re.compile(rf"(?<![a-z.]){re.escape(k)}(?![a-z])") for k in keys]) for label, keys in FIELD_KEYWORDS
]

_TERMINATORS = (
    r"(?=$|[.,!?;]| at | from | in | and | because| since| for | or | with | but | next | this | is | after | so | to "
    r"| karna| karni| krna| padhna| hai\b| mein )"
)
_COURSE_IN = re.compile(
    r"\b(msc|m\.sc|ms|m\.s|masters?|master's|mba|ma|meng|m\.tech|mtech|llm|mres|phd|bsc|ba|bba|beng|btech|b\.tech)"
    r"\s+(?:degree\s+)?(?:in|of)\s+([a-z][a-z &/-]{2,50}?)" + _TERMINATORS,
    re.I,
)
_COURSE_BARE = re.compile(r"\b(msc|m\.sc|mba|meng|mres|llm)\s+([a-z][a-z &-]{2,40}?)" + _TERMINATORS, re.I)
_COURSE_PREFIX = {
    "msc": "MSc",
    "m.sc": "MSc",
    "ms": "MSc",
    "m.s": "MSc",
    "master": "MSc",
    "masters": "MSc",
    "master's": "MSc",
    "mba": "MBA",
    "ma": "MA",
    "meng": "MEng",
    "mtech": "MEng",
    "m.tech": "MEng",
    "llm": "LLM",
    "mres": "MRes",
    "phd": "PhD",
    "bsc": "BSc",
    "ba": "BA",
    "bba": "BBA",
    "beng": "BEng",
    "btech": "BEng",
    "b.tech": "BEng",
}
_COURSE_STOP = {
    "it",
    "this",
    "that",
    "uk",
    "ireland",
    "dubai",
    "abroad",
    "the",
    "a",
    "an",
    "future",
    "next",
    "same",
    "from",
    "at",
    "in",
    "for",
    "with",
    "and",
    "or",
    "degree",
    "course",
    "program",
    "programme",
    "is",
    "will",
    "would",
    "but",
    "india",
    "my",
    "some",
    "any",
    "which",
    "what",
    "london",
    "dublin",
    "cork",
    "galway",
    "manchester",
    "edinburgh",
    "birmingham",
    "glasgow",
    "leeds",
    "england",
    "scotland",
    "uae",
    "britain",
    "europe",
    "top",
    "good",
    "best",
    "a good",
    "karna",
    "karni",
    "krna",
    "padhna",
    "hai",
    "chahiye",
    "mein",
    "me",
    "ke",
    "ka",
    "ki",
}
_BACHELOR_PREFIX = {"bsc", "ba", "bba", "beng", "btech", "b.tech"}
_PAST_DEGREE = re.compile(
    r"(did|done|completed|finished|studied|graduated|have|hold|holding|pursuing|doing|my|in)\s+"
    r"(?:my\s+|a\s+|an\s+)?$"
)

_MONTHS = {
    "jan": "January",
    "january": "January",
    "feb": "February",
    "february": "February",
    "may": "May",
    "sep": "September",
    "sept": "September",
    "september": "September",
    "oct": "October",
    "october": "October",
}
_MONTH_ORDER = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

COMPETITORS = [
    "leverage edu",
    "leverageedu",
    "idp",
    "yocket",
    "edvoy",
    "upgrad abroad",
    "gradright",
    "aecc",
    "si-uk",
    "si uk",
    "global opportunities",
    "collegedunia",
    "shiksha",
]

_NAME_PATTERNS: list[tuple[str, int]] = [
    (r"\bmy name(?: is|'s)\s+([A-Za-z][A-Za-z .'-]{1,40})", re.I),
    (r"\bmera naam\s+([A-Za-z][A-Za-z .'-]{1,40}?)\s+(?:hai|he)\b", re.I),
    (r"\bmaz[ae] naav\s+([A-Za-z][A-Za-z .'-]{1,40}?)\s+(?:aahe|ahe)\b", re.I),
    (r"\bnaam\s+([A-Za-z][A-Za-z .'-]{1,40}?)\s+(?:hai|he)\b", re.I),
    (
        r"(?:^|[.!?,]\s*)(?i:(?:hi|hello|hey)[,! ]*)?(?i:this is|myself|i am|i'm|im)\s+"
        r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})",
        0,
    ),
    (r"\bcall me\s+([A-Za-z]+)", re.I),
]
_GREETING_START = re.compile(r"\s*(hi|hello|hey|thanks|thank you)\b", re.I)
_NAME_REPLY_PREFIX = re.compile(
    r"^(it'?s|it is|i am|i'm|this is|myself|sure,?|yes,?|ok,?|okay,?|hi,?|hello,?)\s+", re.I
)


def _clean_name(raw: str) -> str | None:
    words: list[str] = []
    for w in raw.strip().split():
        w2 = w.strip(".,!?;:'\"")
        if not w2 or not w2.isalpha() or w2.lower() in _NOT_NAMES:
            break
        words.append(w2)
        if len(words) == 3:
            break
    if not words or len(words[0]) < 2:
        return None
    return " ".join(w.capitalize() for w in words)


def _extract_name(text: str, asked_name: bool) -> str | None:
    for pattern, flags in _NAME_PATTERNS:
        m = re.search(pattern, text, flags)
        if m and (name := _clean_name(m.group(1))):
            return name
    if asked_name and not _GREETING_START.match(text):  # a short reply right after "may I know your name?"
        candidate = _NAME_REPLY_PREFIX.sub("", text.strip().strip(".!"))
        if 1 <= len(candidate.split()) <= 3 and re.fullmatch(r"[A-Za-z][A-Za-z .'-]*", candidate):
            return _clean_name(candidate)
    return None


def _extract_course(text: str) -> str | None:
    for regex in (_COURSE_IN, _COURSE_BARE):
        for m in regex.finditer(text):
            subject = re.sub(r"\s+", " ", m.group(2)).strip(" -/&")
            if len(subject) < 3 or subject.split(" ")[0].lower() in _COURSE_STOP:
                continue
            before = text[max(0, m.start() - 25) : m.start()].lower()
            if m.group(1).lower() in _BACHELOR_PREFIX and _PAST_DEGREE.search(before):
                continue  # their current/previous degree, not what they want to study
            prefix = _COURSE_PREFIX.get(m.group(1).lower(), m.group(1).upper())
            title = " ".join(w if w in {"and", "of", "&"} else w.capitalize() for w in subject.lower().split())
            return f"{prefix} {title}"
    if re.search(r"\bmba\b", text, re.I):
        return "MBA"
    return None


def _next_occurrence(month: str, today: date | None = None) -> str:
    today = today or date.today()
    idx = _MONTH_ORDER.index(month) + 1
    return f"{month} {today.year if idx > today.month else today.year + 1}"


_NEGATED_TEST = re.compile(
    r"\b(not|haven'?t|have not|yet to|didn'?t|never)\b[^.]{0,25}\b(taken|given|appeared|written|done|take|give)\b"
    r"|\b(planning|plan) to (take|give|write)\b|\bwill (take|give|write)\b"
)


def extract_facts(text: str, last_assistant: str = "") -> TurnFacts:
    """Extract profile facts from one user utterance. `last_assistant` is the preceding agent turn,
    used to interpret short answers (e.g. a bare name after a name question)."""
    facts = TurnFacts()
    lower = " " + text.lower() + " "
    first_person = bool(re.search(r"\b(i|i'm|i am|my|me|mera|meri|main|mi|maza|majha)\b", lower))

    if re.search(r"\b(my|meri|mera)\s+(son|daughter|child|kid|ward|beta|beti|nephew|niece)\b", lower):
        facts.proxy_caller = True

    if not facts.proxy_caller:
        facts.put(
            "name", _extract_name(text, asked_name=bool(re.search(r"\bname\b|call you", last_assistant.lower()))), True
        )

    if email := re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", text):
        facts.put("email", email.group(0).lower(), True)

    if city := _CITY_RE.search(lower):
        c = city.group(1)
        explicit = re.search(
            r"\b(from|in|based in|live in|living in|staying in|located in)\s+" + re.escape(c), lower
        ) or re.search(re.escape(c) + r"\s+(se|mein|madhe|la|cha|chi)\b", lower)
        if not re.search(re.escape(c) + r"\s+(university|univ)\b", lower):  # "Mumbai University" is a school
            facts.put("location", _CITY_CANON.get(c, c.title()), bool(explicit))

    # Target level of study
    if re.search(
        r"\b(12th|class 12|hsc|after school|plus two|bachelor'?s? abroad|undergrad(uate)? (degree|course|program))\b",
        lower,
    ):
        facts.put("education_level", "Undergraduate", first_person)
    elif re.search(
        r"\b(masters?|master's|msc|m\.sc|ms in|mba|postgrad|post ?graduate|meng|llm|mres|b\.?tech|"
        r"bcom|b\.com|bsc|b\.sc|bba|bca|graduated|my degree|engineering degree|final year)\b",
        lower,
    ):
        facts.put("education_level", "Postgraduate", first_person)

    for label, regs in _FIELD_RES:
        if any(r.search(lower) for r in regs):
            facts.put("field", label, first_person)
            break

    inst = re.search(
        r"\b(?:study(?:ing)?|studied|graduated|graduating|pursuing \w+|doing \w+|final year)\s+(?:at|from|in)\s+"
        r"((?:[A-Z][\w.&'-]*\s?){1,6}?(?:University|College|Institute|Vidyapeeth|Polytechnic|School)(?: of [A-Z]\w+)*)",
        text,
    ) or re.search(
        r"\b((?:IIT|NIT|IIIT|IIM|BITS)\s?[A-Z][a-z]+|VIT|SRM|Manipal(?: University)?|Amity(?: University)?|"
        r"Symbiosis(?: [A-Z][a-z]+)*|COEP|VJTI|DTU|NSUT|Christ University|Mumbai University|Pune University|"
        r"Delhi University|Anna University|Jadavpur University|NMIMS)\b",
        text,
    )
    if inst:
        facts.put("institution", inst.group(1).strip(), first_person)

    countries = []
    if re.search(
        r"\b(uk|u\.k\.|united kingdom|england|britain|scotland|wales|london|manchester|edinburgh|"
        r"birmingham|glasgow|leeds|russell group)\b",
        lower,
    ):
        countries.append("UK")
    if re.search(r"\b(ireland|dublin|cork|galway|limerick|trinity college|ucd|tcd)\b", lower):
        countries.append("Ireland")
    if re.search(r"\b(dubai|uae|emirates|abu dhabi)\b", lower):
        countries.append("UAE")
    if countries:
        intent = re.search(
            r"\b(study|studying|go|going|move|plan|planning|want|prefer|target|interested|"
            r"considering|apply|applying)\b",
            lower,
        )
        facts.put("target_countries", countries, bool(intent and first_person))

    facts.put("course_interest", _extract_course(text), first_person)

    if m := re.search(
        r"\b(jan|january|feb|february|may|sep|sept|september|oct|october)(?:\s+intake)?\s*(?:of\s+)?"
        r"'?(20\d\d|\d\d)\b",
        lower,
    ):
        year = m.group(2) if len(m.group(2)) == 4 else f"20{m.group(2)}"
        facts.put("intake", f"{_MONTHS[m.group(1)]} {year}", True)
    elif m := re.search(r"\b(?:next|this|coming)\s+(jan|january|may|sep|sept|september)\b", lower) or re.search(
        r"\b(jan|january|may|sep|sept|september)\s+intake\b", lower
    ):
        facts.put("intake", _next_occurrence(_MONTHS[m.group(1)]), True)

    _extract_test(lower, facts)
    _extract_money_and_grades(lower, facts, first_person)

    if re.search(
        r"\b(call me back|call back|callback|(talk|speak) (to|with) (a|your|the) (counsellor|counselor|human|"
        r"person|expert|advisor)|book (a |an )?(session|appointment|call|consultation))\b",
        lower,
    ):
        facts.flags["callback_requested"] = True
    if any(re.search(rf"(?<![a-z]){re.escape(c)}(?![a-z])", lower) for c in COMPETITORS):
        facts.flags["competitor_mentioned"] = True
    if re.search(r"\b(education loan|loan|loans)\b", lower):
        facts.flags["loan_interest"] = True

    if facts.proxy_caller:
        for ex in facts.fields.values():
            ex.confidence = "parent_reported"
    return facts


_THIRD_PARTY = re.compile(r"\b(my|his|her)\s+(friend|friends|brother|sister|cousin|classmate|colleague|senior)\b")


def _extract_test(lower: str, facts: TurnFacts) -> None:
    if _THIRD_PARTY.search(lower):
        return  # "my friend scored 8" says nothing about this student
    negated = _NEGATED_TEST.search(lower)
    ielts = re.search(
        r"\bielts\D{0,20}?(\d(?:\.[05])?)\b|\b(\d(?:\.[05])?)\s*(?:bands?|overall|(?:in|on)\s+(?:the\s+)?ielts)\b",
        lower,
    )
    pte = re.search(r"\bpte\D{0,20}?(\d{2})\b", lower)
    toefl = re.search(r"\btoefl\D{0,20}?(\d{2,3})\b", lower)
    found: tuple[str, float] | None = None
    if ielts and 4.0 <= float(ielts.group(1) or ielts.group(2)) <= 9.0:
        found = ("IELTS", float(ielts.group(1) or ielts.group(2)))
    elif pte and 10 <= int(pte.group(1)) <= 90:
        found = ("PTE", float(pte.group(1)))
    elif toefl and 0 < int(toefl.group(1)) <= 120:
        found = ("TOEFL", float(toefl.group(1)))
    if found and not negated:
        facts.put("test_type", found[0], True)
        facts.put("test_score", found[1], True)
        facts.put("test_stage", "completed", True)
        return
    test = re.search(r"\b(ielts|pte|toefl)\b", lower)
    if test and re.search(r"\b(preparing|prep|coaching|studying for|practising|practicing|preparation)\b", lower):
        facts.put("test_type", test.group(1).upper(), True)
        facts.put("test_stage", "preparing", True)
    elif test and negated:
        facts.put("test_type", test.group(1).upper(), True)
        facts.put("test_stage", "not_started", True)


def _extract_money_and_grades(lower: str, facts: TurnFacts, first_person: bool) -> None:
    budget_words = bool(
        re.search(r"\b(budget|afford|spend|arrange|arranged|have|around|upto|up to|max|maximum)\b", lower)
    )
    if crore := re.search(r"(\d+(?:\.\d+)?)\s*(?:crore|cr)\b", lower):
        facts.put("budget_lakh", float(crore.group(1)) * 100, budget_words)
    elif lakh := re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to)?\s*(\d+(?:\.\d+)?)?\s*(?:lakhs?|lacs?|l)\b", lower):
        hi = float(lakh.group(2) or lakh.group(1))
        if 1 <= hi <= 500:
            facts.put("budget_lakh", hi, budget_words)

    if re.search(r"\b(scholarships?|funding|financial aid|chevening|fully funded|stipend|fee waiver)\b", lower):
        facts.put(
            "scholarship_interest",
            True,
            bool(re.search(r"\b(need|want|looking for|interested in|apply for|eligible|any)\b", lower)),
        )

    pct = re.search(r"(\d{2}(?:\.\d{1,2})?)\s*(?:%|percent|percentage)", lower)
    cgpa = re.search(
        r"\b(?:cgpa|cpi|gpa|pointer|sgpa)\D{0,12}?(\d{1,2}(?:\.\d{1,2})?)\b"
        r"|\b(\d(?:\.\d{1,2})?)\s*(?:cgpa|cpi|pointer|gpa)\b",
        lower,
    )
    if (
        pct
        and 35 <= float(pct.group(1)) <= 100
        and not re.search(r"(scholarship|discount|waiver|off|acceptance|chance)", lower[pct.end() : pct.end() + 25])
    ):
        facts.put("gpa_percent", float(pct.group(1)), True)
    elif cgpa:
        val = float(cgpa.group(1) or cgpa.group(2))
        if 4 < val <= 10:
            facts.put("gpa_percent", round(val * 9.5, 1), False)  # common Indian 10-point conversion
        elif 1 <= val <= 4:
            facts.put("gpa_percent", round(val * 25, 1), False)

    exp = re.search(
        r"(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:work(?:ing)?\s+)?(?:experience|exp\b|working)",
        lower,
    ) or re.search(r"\bworking\s+(?:for|since)\s+(\d{1,2})\s*(?:years?|yrs?)", lower)
    if exp:
        facts.put("work_experience_years", float(exp.group(1)), True)
    elif re.search(r"\b(i am|i'm) a fresher\b|\bno work experience\b", lower):
        facts.put("work_experience_years", 0.0, True)


# ── Persona & sentiment ─────────────────────────────────────────────────
PERSONAS = {
    "researched_scholar": "Highly researched: names specific universities or courses. Skip basics, talk strategy.",
    "anxious_first_timer": "First-timer, unsure of the process. Slower pace, plain language, reassurance.",
    "proxy_parent": "Parent or guardian calling. Blend ROI and safety; verify facts with the student.",
    "budget_constrained": "Cost is the primary filter. Lead with scholarships, loans and affordable options.",
    "returning_dropout": "Previous attempt or visa refusal. Acknowledge once, focus on what is different now.",
    "explorer": "Early-stage explorer. Build interest, collect basics gently.",
}

_ANXIOUS = (
    r"\b(confused|confusing|don'?t know|no idea|not sure|scared|worried|nervous|anxious|overwhelm\w*|"
    r"first time|what is (an? )?(sop|lor|cas|ielts|pte)|help me understand|samajh nahi|pata nahi)\b"
)
_BUDGET = (
    r"\b(afford|expensive|costly|cheap|cheapest|low budget|tight budget|limited budget|too much money|"
    r"can'?t pay|loan|scholarship)\b"
)
_DROPOUT = r"\b(rejected|refused|refusal|denied|tried last year|applied last year|failed (my )?visa|visa got)\b"
_POSITIVE = r"\b(great|thanks|thank you|helpful|perfect|awesome|excited|sounds good|amazing|nice|dhanyavaad|shukriya)\b"
_NEGATIVE = r"\b(useless|not helpful|frustrat\w*|annoy\w*|waste|angry|terrible|already told|not listening)\b"


@lru_cache(maxsize=1)
def _uni_name_re() -> re.Pattern:
    names = set()
    for u in load_kb().universities:
        names.add(u["name"].lower())
        if len(u.get("short_name") or "") >= 3:
            names.add(u["short_name"].lower())
    return re.compile(
        r"(?<![a-z])(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")(?![a-z])"
    )


def detect_persona(user_texts: list[str], profile: dict) -> str:
    joined = " ".join(user_texts).lower()
    if re.search(r"\b(my|meri|mera)\s+(son|daughter|child|ward|beta|beti)\b", joined):
        return "proxy_parent"
    if re.search(_DROPOUT, joined):
        return "returning_dropout"
    named = len(set(_uni_name_re().findall(joined)))
    if named >= 2 or (named and re.search(r"\b(intake|deadline|cas|ranking|module|conditional offer)\b", joined)):
        return "researched_scholar"
    budget = profile.get("budget_lakh")
    if len(re.findall(_BUDGET, joined)) >= 2 or (budget is not None and budget < 25):
        return "budget_constrained"
    if re.search(_ANXIOUS, joined):
        return "anxious_first_timer"
    return "explorer"


def detect_sentiment(text: str) -> str:
    lower = text.lower()
    if re.search(_NEGATIVE, lower):
        return "frustrated"
    if re.search(_ANXIOUS, lower):
        return "anxious"
    if re.search(_POSITIVE, lower):
        return "positive"
    return "neutral"

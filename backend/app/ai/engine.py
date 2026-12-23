"""Conversation engine shared by the web chat and the phone agent.

Each turn: understand (intent + rule extraction) → update the lead profile with provenance →
retrieve KB passages → reply (LLM grounded on the passages, or a deterministic grounded fallback) →
log unanswered questions as KB gaps → rescore → persist → publish a live event.
Ending a conversation produces a counsellor brief (LLM JSON validated field by field, or rules).
"""

from __future__ import annotations

import json
import re
from typing import Any

from loguru import logger
from pymongo.errors import DuplicateKeyError

from app import live
from app.ai import llm
from app.ai.kb import public_sources
from app.ai.matching import first_year_costs_lakh, recommend_universities, uk_typical_lakh
from app.ai.nlu import PERSONAS, TurnFacts, classify_intent, detect_persona, detect_sentiment, extract_facts
from app.ai.retrieval import Hit, best_lines, is_grounded, most_relevant, passages_for, search
from app.ai.scoring import ALL_FIELDS, PROFILE_FIELDS, budget_fit, completeness, empty_profile, months_until, score_lead
from app.config import settings
from app.core import iso, now
from app.integrations import fx_rates, send_whatsapp

LANG_NAMES = {"en-IN": "English", "hi-IN": "Hindi", "mr-IN": "Marathi"}

GREETINGS = {
    "en-IN": "Hi, I'm Priya, the study-abroad advisor at Pravas. I can help with universities, costs, visas "
    "and scholarships for the UK, Ireland and Dubai. What should I call you?",
    "hi-IN": "Namaste! Main Priya hoon, Pravas ki study-abroad advisor. UK, Ireland aur Dubai ki "
    "universities, kharche, visa aur scholarships mein main aapki madad kar sakti hoon. Aapka naam kya hai?",
    "mr-IN": "Namaskar! Mi Priya, Pravas chi study-abroad advisor. UK, Ireland ani Dubai madhil "
    "universities, kharcha, visa ani scholarships baddal mi madat karu shakte. Tumcha naav kay?",
}

ASK: list[tuple[str, str]] = [
    ("name", "What should I call you?"),
    ("course_interest", "Which course or subject are you thinking of studying?"),
    ("target_countries", "Are you leaning towards the UK, Ireland or Dubai?"),
    ("intake", "Which intake are you aiming for, for example September 2027?"),
    ("gpa_percent", "What percentage or CGPA did you get in your most recent degree?"),
    ("test_stage", "Have you taken IELTS or PTE yet?"),
    ("budget_lakh", "Roughly what total budget are you planning for, in lakhs?"),
    ("location", "Which city are you based in?"),
]

_QUESTION_START = re.compile(
    r"^\s*(what|how|which|when|where|why|who|can|could|is|are|do|does|did|will|would|should|tell me|explain|"
    r"kya|kitna|kitne|kaise|kab|kaun|kahan|konsa|kuthe|kiti|kasa)\b",
    re.I,
)
_NO_GAP_INTENTS = {"greeting", "booking", "profile_collection"}


# ── Leads ────────────────────────────────────────────────────────────────
def new_lead(user: dict | None = None, phone: str | None = None) -> dict:
    lead = {
        **empty_profile(),
        "user_id": user["_id"] if user else None,
        "phone": phone or ((user or {}).get("phone") if (user or {}).get("phone_verified") else None),
        "flags": {
            "callback_requested": False,
            "competitor_mentioned": False,
            "loan_interest": False,
            "ielts_upsell": False,
        },
        "persona": "explorer",
        "status": "new",
        "assigned_to": None,
        "notes": [],
        "memory_summary": None,
        "created_at": now(),
        "last_contact_at": now(),
    }
    if user:
        lead["name"], lead["email"] = user.get("name"), user.get("email")
        for f in ("name", "email"):
            lead["field_meta"][f] = {"source": "self", "confidence": "confirmed", "updated_at": now()}
    if lead["phone"]:
        lead["field_meta"]["phone"] = {
            "source": "phone" if phone else "self",
            "confidence": "confirmed",
            "updated_at": now(),
        }
    lead["score"] = score_lead(lead)
    return lead


async def least_loaded_counsellor(db) -> dict | None:
    counsellors = await db.users.find({"role": "counsellor", "active": {"$ne": False}}, {"name": 1}).to_list(100)
    if not counsellors:
        return None
    loads = {c["_id"]: 0 for c in counsellors}
    async for row in await db.leads.aggregate(
        [{"$match": {"assigned_to.id": {"$in": list(loads)}}}, {"$group": {"_id": "$assigned_to.id", "n": {"$sum": 1}}}]
    ):
        loads[row["_id"]] = row["n"]
    best = min(counsellors, key=lambda c: loads[c["_id"]])
    return {"id": best["_id"], "name": best["name"]}


async def get_or_create_lead_for_user(db, user: dict) -> dict:
    lead = await db.leads.find_one({"user_id": user["_id"]})
    if lead:
        return lead
    lead = new_lead(user=user)
    lead["assigned_to"] = await least_loaded_counsellor(db)
    try:
        lead["_id"] = (await db.leads.insert_one(lead)).inserted_id
    except DuplicateKeyError:  # a parallel request (e.g. the dashboard's first load) created it first
        return await db.leads.find_one({"user_id": user["_id"]})
    return lead


async def get_or_create_lead_for_phone(db, phone: str) -> dict:
    lead = await db.leads.find_one({"phone": phone}, sort=[("last_contact_at", -1)])
    if lead:
        return lead
    lead = new_lead(phone=phone)
    lead["assigned_to"] = await least_loaded_counsellor(db)
    try:
        lead["_id"] = (await db.leads.insert_one(lead)).inserted_id
    except DuplicateKeyError:  # a concurrent webhook for the same caller created it first
        return await db.leads.find_one({"phone": phone}, sort=[("last_contact_at", -1)])
    return lead


async def has_booked_appointment(db, lead: dict) -> bool:
    if not lead.get("user_id"):
        return False
    return (
        await db.appointments.count_documents(
            {"student_id": lead["user_id"], "status": "booked", "starts_at": {"$gte": now()}}, limit=1
        )
        > 0
    )


def merge_fields(lead: dict, values: dict[str, Any], confidence: dict[str, str] | str, source: str) -> list[str]:
    """Apply field values to the lead in place. Inferred values never overwrite confirmed ones.
    Returns the names of fields whose value changed."""
    changed = []
    meta = lead.setdefault("field_meta", {})
    for field, value in values.items():
        if field not in ALL_FIELDS or value in (None, "", []):
            continue
        conf = confidence if isinstance(confidence, str) else confidence.get(field, "inferred")
        current = lead.get(field)
        if (
            current not in (None, "", [])
            and meta.get(field, {}).get("confidence") == "confirmed"
            and conf != "confirmed"
        ):
            continue
        if field == "target_countries" and conf != "confirmed":
            value = sorted(set(current or []) | set(value))
        if value != current:
            lead[field] = value
            changed.append(field)
        meta[field] = {"source": source, "confidence": conf, "updated_at": now()}
    return changed


def apply_turn_facts(lead: dict, facts: TurnFacts, source: str) -> list[str]:
    return merge_fields(lead, facts.values(), {k: v.confidence for k, v in facts.fields.items()}, source)


# ── Figures computed from the knowledge base at today's exchange rates ────
def budget_verdict(lead: dict) -> str | None:
    if not lead.get("budget_lakh"):
        return None
    return budget_fit(lead["budget_lakh"], lead.get("target_countries") or [])[1].replace(" L)", " lakh)")


def first_year_line(countries: list[str]) -> str:
    costs = first_year_costs_lakh(fx_rates())
    names = {"UK": "the UK", "UAE": "Dubai"}
    parts = [f"{names.get(c, c)} about ₹{costs[c][1]:.0f} lakh" for c in countries if c in costs]
    return f"Typical first year at today's exchange rates, all in: {', '.join(parts)}." if parts else ""


_STUDY_COST = re.compile(r"\b(study\w*|degree|masters?|msc|mba|course|total|overall|(one|a|first) year)\b", re.I)


_COST_TERMS = "total cost first year"  # how the sources phrase it


def _uk_split_line() -> str:
    london, outside = uk_typical_lakh(fx_rates())
    return f"Within the UK: London about ₹{london:.0f} lakh, outside London about ₹{outside:.0f} lakh."


_RUPEES = re.compile(
    r"(₹|\brs\.?|\binr)?\s*(\d[\d,]*(?:\.\d+)?)(?:\s*(?:-|\u2010|\u2011|–|—|to)\s*₹?\s*(\d[\d,]*(?:\.\d+)?))?"
    r"\s*(lakhs?|lacs?|crores?|L\b)?",
    re.I,
)


def _rupee_amounts(text: str) -> list[float]:
    """Every rupee amount in the text, in rupees: '₹4–5 lakh' gives 400000 and 500000."""
    out = []
    for symbol, first, second, unit in _RUPEES.findall(text):
        if not (symbol or unit):
            continue
        scale = 1e7 if unit.lower().startswith("cr") else 1e5 if unit else 1
        out += [float(n.replace(",", "")) * scale for n in (first, second) if n]
    return out


def unsupported_rupees(reply: str, given: str) -> list[float]:
    """Rupee amounts in a reply that appear nowhere in what the model was given, allowing for rounding.
    Models convert currencies badly, and a wrong total here can cost a family lakhs."""
    known = _rupee_amounts(given)
    return [
        x
        for x in _rupee_amounts(reply)
        if not any(abs(x - k) <= max(0.02 * k, 50_000 if k >= 1e6 else 0) for k in known)
    ]


async def _grounded_completion(
    system: str, history: list[dict], max_tokens: int, tries: int = 2
) -> llm.LLMResult | None:
    """The model's reply, if its rupee figures check out. One retry, then None: the caller quotes a source instead."""
    given = system + "\n" + "\n".join(m["content"] for m in history)
    for attempt in range(tries):
        result = await llm.complete(system, history, max_tokens=max_tokens)
        if result is None:
            return None
        result.text = re.sub(r"\*\*(.+?)\*\*", r"\1", result.text)  # replies are shown as plain text
        wrong = unsupported_rupees(result.text, given)
        if not wrong:
            return result
        logger.warning("{} gave rupee figures it was never given (attempt {}): {}", result.provider, attempt + 1, wrong)
        if attempt == 0:
            system += "\n\nLeave out every rupee amount that isn't written above, word for word. Do no conversions."
    return None


def is_study_cost(text: str, intent: str) -> bool:
    """'What does a master's in Ireland cost?', not 'How much money must I show for the visa?'"""
    return intent == "cost_inquiry" and bool(_STUDY_COST.search(text)) and not re.search(r"\bvisa\b", text, re.I)


def cost_query(text: str) -> str:
    """The search for a study-cost question: 'cost of studying in Bristol' is about Bristol, not about 'studying'."""
    return re.sub(r"\bstud(?:y|ying|ies)\b", "", text, flags=re.I) + f" {_COST_TERMS}"


def matched_options(lead: dict, limit: int = 3) -> str:
    """Universities that teach the student's subject and that they qualify for, cheapest first year first."""
    if not (lead.get("target_countries") and (lead.get("course_interest") or lead.get("field"))):
        return ""
    picks = [
        m
        for m in recommend_universities(lead, fx_rates())
        if m["course"] and m["fit"] != "reach" and any(r.startswith("Offers ") for r in m["reasons"])
    ]
    picks.sort(key=lambda m: m["estimate"]["total_inr"])
    return "; ".join(
        f"{m['name']} ({m['course']['name']}, about ₹{m['estimate']['total_inr'] / 1e5:.0f} lakh)"
        for m in picks[:limit]
    )


# ── Prompting ────────────────────────────────────────────────────────────
def _profile_brief(lead: dict) -> dict:
    return {f: lead.get(f) for f in ALL_FIELDS if lead.get(f) not in (None, "", [])}


def pick_next_question(lead: dict, conv: dict) -> tuple[str, str] | None:
    recently_asked = conv.get("asked", [])[-2:]
    for field, question in ASK:
        if lead.get(field) in (None, "", []) and field not in recently_asked:
            return field, question
    return None


def _language_rule(language: str) -> str:
    if language == "hi-IN":
        return "Reply in natural Hinglish (Hindi in Latin script, English for technical terms)."
    if language == "mr-IN":
        return "Reply in natural Marathi written in Latin script, English for technical terms."
    return "Reply in clear Indian English; if the student writes in Hinglish, reply in Hinglish."


def build_system_prompt(lead: dict, conv: dict, passages: list[Hit], next_q: tuple[str, str] | None) -> str:
    phone = conv["channel"] == "phone"
    style = (
        "1 to 3 short spoken sentences. No lists, markdown, URLs or symbols; say numbers the way people speak."
        if phone
        else "2 to 4 sentences, plain text. Use a short list only when comparing options."
    )
    human = (
        "confirm that a Pravas counsellor will call them back"
        if phone
        else "suggest booking a free session with a Pravas counsellor on the Sessions page"
    )
    ask = (
        f'If it fits naturally, end by asking: "{next_q[1]}"'
        if next_q
        else "End with a helpful question about their plans when it fits."
    )
    knowledge = (
        "\n\n".join(f"[{i + 1}] {h.chunk.title}\n{h.chunk.text[:1200]}" for i, h in enumerate(passages))
        or "(no relevant passages found)"
    )
    memory = f"\nSummary of earlier conversations: {lead['memory_summary']}" if lead.get("memory_summary") else ""
    known = _profile_brief(lead)
    # The model can't do FX maths reliably, so it gets the scorer's verdict and ready-made rupee totals.
    budget = ""
    if verdict := budget_verdict(lead):
        budget = f"\nBudget check (from current first-year costs, trust it): {verdict}"
    if options := matched_options(lead):
        budget += f"\nMatched options, first-year cost all in at today's rates: {options}"
    privacy = ""
    if phone:  # caller ID is unverifiable: use stored facts to avoid re-asking, never to disclose them
        # An account's web-entered profile never reaches a phone prompt; phone-only leads keep their call facts.
        known = {} if lead.get("user_id") else {k: v for k, v in known.items() if k != "email"}
        budget = "" if lead.get("user_id") else budget
        memory = ""
        privacy = (
            "\n- The caller's identity is not verified. Never read back stored personal details (name, budget, "
            "grades, test scores, earlier conversations); only use them to avoid asking again."
        )
    return f"""You are Priya, a warm and knowledgeable study-abroad counsellor at Pravas,
helping Indian students plan studies in the UK, Ireland and Dubai.

Rules:
- Base every factual claim (fees, visa rules, deadlines, rankings, scholarship amounts, salaries) on the
  KNOWLEDGE passages, the budget check, matched options and first-year costs given here. If they don't cover
  the question, say so and offer a Pravas counsellor to confirm. Never invent numbers,
  and never say you'll look something up or get back to them.
- Rupee amounts: only repeat ones written in this prompt. Never convert pounds, euros or dirhams to rupees
  yourself; give the foreign amount as it is.
- A year's cost is tuition plus living costs. If the passages have no tuition for that place, say tuition is extra
  and give the matching first-year total below. Never call a sum without tuition a total or a full cost.
- Length: {style}
- Ask at most one question per reply. {ask}
- {_language_rule(conv.get("language", "en-IN"))}
- Never promise admission, visas or scholarships. Never ask for passwords, card or bank details.
- If they want to talk to a person, {human}.
- Don't repeat questions about things already known.{privacy}

Student persona: {PERSONAS.get(lead.get("persona", "explorer"))}
Known about the student: {json.dumps(known, ensure_ascii=False, default=str)}{budget}{memory}
First-year costs: {first_year_line(["UK", "Ireland", "UAE"])} {_uk_split_line()}

KNOWLEDGE:
{knowledge}"""


def _history(conv: dict, limit: int = 12) -> list[dict]:
    msgs = [{"role": t["role"], "content": t["text"]} for t in conv.get("turns", [])[-limit:]]
    while msgs and msgs[0]["role"] != "user":
        msgs.pop(0)
    return msgs


_ACK_FIELDS = [
    ("course_interest", "{}"),
    ("target_countries", "{}"),
    ("intake", "{}"),
    ("gpa_percent", "{:g}%"),
    ("test_score", "{test_type} {:g}"),
    ("budget_lakh", "a budget of ₹{:g} lakh"),
    ("location", "based in {}"),
    ("work_experience_years", "{:g} years' experience"),
]


def _ack(updated: list[str], lead: dict) -> str:
    """'Got it: MSc Data Science, UK, September 2027.' for the fields this turn captured."""
    parts = []
    for field, fmt in _ACK_FIELDS:
        if field in updated and lead.get(field) not in (None, "", []):
            value = lead[field]
            value = " and ".join(value) if isinstance(value, list) else value
            parts.append(fmt.format(value, test_type=lead.get("test_type") or "score"))
    return f"Got it: {', '.join(parts[:4])}." if parts else ""


def fallback_reply(
    intent: str,
    text: str,
    lead: dict,
    conv: dict,
    passages: list[Hit],
    informational: bool,
    updated: list[str],
    next_q: tuple[str, str] | None,
) -> str:
    """Deterministic reply used when no LLM is configured or reachable. Facts only come from KB passages."""
    phone = conv["channel"] == "phone"
    follow = f" {next_q[1]}" if next_q else ""
    # Caller ID is spoofable, so the phone never says the stored name.
    name = f", {lead['name'].split()[0]}" if lead.get("name") and not phone else ""
    if intent == "booking" or re.search(r"\b(counsell?or|call me|human|person)\b", text, re.I):
        if phone:
            return "Of course. I've noted that, and a Pravas counsellor will call you back shortly."
        return (
            "I'd be glad to set that up. You can pick a free 30-minute slot with a Pravas counsellor on the "
            "Sessions page, and they'll have this conversation's notes ready."
        )
    personal = not (phone and lead.get("user_id"))  # a caller never hears figures drawn from an account's profile
    if personal and {"budget_lakh", "gpa_percent"} & set(updated) and (options := matched_options(lead)):
        verdict = budget_verdict(lead)
        lead_in = f"Your {verdict}. " if verdict else ""
        return f"{lead_in}Worth looking at for your marks and subject: {options}.{follow}"
    if informational and passages:
        best = most_relevant(passages, text)
        targets = lead.get("target_countries") or []
        if personal and is_study_cost(text, intent) and (costs := first_year_line(targets)):
            # Lead with the rupee total, and only quote a cost passage about that country next to it.
            best = most_relevant(passages, f"{text} {_COST_TERMS}")
            title = best.chunk.title
            if "cost" not in title.lower() or not any(c in title for c in targets):
                return f"{costs}{follow}"
            return f"{costs} {best_lines(best, text, 360)}{follow}"
        snippet = best_lines(best, text, 200 if phone else 360)
        title = best.chunk.title.split(" › ")[0]
        if title.endswith("?"):  # an FAQ: its answer reads on its own, the source chip shows where it's from
            return f"{snippet}{follow}"
        return f"Here's what we have on {title}: {snippet}{follow}"
    if informational:
        return (
            "That's a good question, and I don't want to guess. I've passed it to our counsellors so they can "
            f"get back to you with a verified answer.{follow}"
        )
    if intent == "greeting":
        return f"Hi{name}!{follow or ' How can I help with your study-abroad plans today?'}"
    if updated:
        ack = _ack(updated, lead) or f"Thanks{name}, noted."
        if updated == ["name"]:
            ack = f"Nice to meet you{name}!"
        return f"{ack}{follow or ' What would you like to know about universities, costs, visas or scholarships?'}"
    return follow.strip() or "Is there anything about universities, costs, visas or scholarships I can help with?"


async def _log_gap(db, question: str, lead: dict, conv: dict) -> None:
    normalized = re.sub(r"[^a-z0-9 ]", "", question.lower()).strip()[:300]
    if len(normalized) < 6:
        return
    await db.kb_gaps.update_one(
        {"normalized": normalized, "status": "open"},
        {
            "$inc": {"occurrences": 1},
            "$set": {"last_seen_at": now(), "lead_id": lead["_id"], "conversation_id": conv["_id"]},
            "$setOnInsert": {"question": question.strip()[:500], "created_at": now(), "answer": None},
        },
        upsert=True,
    )


# ── Conversation lifecycle ──────────────────────────────────────────────
def greeting_for(lead: dict, language: str, channel: str = "web", returning: bool = False) -> str:
    # Caller ID can be spoofed, so a phone greeting never reveals who we think is calling.
    if lead.get("name") and language == "en-IN" and channel != "phone":
        first = lead["name"].split()[0]
        if not returning:
            return f"Hi {first}, I'm Priya. Ask me about universities, costs, visas or scholarships."
        topic = f" Last time we talked about {lead['course_interest']}." if lead.get("course_interest") else ""
        return f"Welcome back, {first}!{topic} What would you like to look at today?"
    return GREETINGS.get(language, GREETINGS["en-IN"])


async def start_conversation(
    db, lead: dict, channel: str, language: str = "en-IN", external_id: str | None = None
) -> dict:
    language = language if language in LANG_NAMES else "en-IN"
    returning = bool(await db.conversations.find_one({"lead_id": lead["_id"]}, {"_id": 1}))
    conv = {
        "lead_id": lead["_id"],
        "user_id": lead.get("user_id"),
        "channel": channel,
        "language": language,
        "status": "active",
        "started_at": now(),
        "ended_at": None,
        "turns": [
            {
                "role": "assistant",
                "text": greeting_for(lead, language, channel, returning),
                "at": now(),
                "intent": "greeting",
            }
        ],
        "asked": [] if lead.get("name") else ["name"],
        "brief": None,
    }
    if external_id:
        conv["external_id"] = external_id
    conv["_id"] = (await db.conversations.insert_one(conv)).inserted_id
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": {"last_contact_at": now()}})
    live.publish(
        {
            "type": "conversation.started",
            "conversation_id": str(conv["_id"]),
            "lead_id": str(lead["_id"]),
            "channel": channel,
            "lead_name": lead.get("name"),
            "at": iso(now()),
        }
    )
    return conv


def _is_question(text: str) -> bool:
    return "?" in text or bool(_QUESTION_START.match(text))


async def handle_turn(db, conv: dict, text: str) -> dict:
    lead = await db.leads.find_one({"_id": conv["lead_id"]})
    if lead is None:
        raise RuntimeError("conversation without lead")
    source = "phone" if conv["channel"] == "phone" else "web_chat"
    last_assistant = next((t["text"] for t in reversed(conv["turns"]) if t["role"] == "assistant"), "")
    intent, _ = classify_intent(text)
    facts = extract_facts(text, last_assistant)
    if source == "phone" and lead.get("user_id"):
        # An unverified caller can't overwrite what the account holder confirmed: their facts stay "inferred".
        for ex in facts.fields.values():
            ex.confidence = "inferred"
    updated = apply_turn_facts(lead, facts, source)
    for flag, value in facts.flags.items():
        lead["flags"][flag] = lead["flags"].get(flag) or value
    if intent == "ielts_pte_inquiry" and lead.get("test_stage") in (None, "not_started"):
        lead["flags"]["ielts_upsell"] = True
    if facts.proxy_caller:
        lead["flags"]["proxy_caller"] = True

    user_turn = {"role": "user", "text": text, "at": now(), "intent": intent}
    user_texts = [t["text"] for t in conv["turns"] if t["role"] == "user"] + [text]
    lead["persona"] = detect_persona(user_texts, lead)

    informational = _is_question(text) and intent not in _NO_GAP_INTENTS
    query = text
    if informational and len(text.split()) <= 4 and len(user_texts) > 1:
        query = f"{user_texts[-2]} {text}"  # short follow-ups ("and in Dublin?") inherit the previous topic
    if is_study_cost(text, intent):
        query = cost_query(query)
    hits = search(query, k=4, intent=intent, countries=lead.get("target_countries"))
    grounded = is_grounded(hits, settings.RETRIEVAL_MIN_SCORE)
    passages = passages_for(hits, settings.RETRIEVAL_MIN_SCORE) if grounded else []
    if informational and not grounded:
        await _log_gap(db, text, lead, conv)

    next_q = pick_next_question(lead, conv)
    working = {**conv, "turns": [*conv["turns"], user_turn]}
    # The gate runs before the model: an uncovered question never reaches it. The sources are in English, so
    # Hindi and Marathi chats, which match them less reliably, still go to the model with the no-guessing rules.
    result = None
    if grounded or not informational or conv.get("language", "en-IN") != "en-IN":
        result = await _grounded_completion(
            build_system_prompt(lead, working, passages, next_q),
            _history(working),
            max_tokens=400 if conv["channel"] == "phone" else 700,
            tries=1 if conv["channel"] == "phone" else 2,  # Twilio drops a call after 15 silent seconds
        )
    if result:
        reply, provider = result.text, result.provider
    else:
        reply, provider = fallback_reply(intent, text, lead, conv, passages, informational, updated, next_q), "rules"

    assistant_turn: dict = {"role": "assistant", "text": reply, "at": now(), "intent": intent, "provider": provider}
    if informational:
        assistant_turn["grounded"] = grounded
        assistant_turn["sources"] = public_sources([h.chunk for h in passages])

    lead["engagement_turns"] = max(len(user_texts), int(lead.get("engagement_turns") or 0))
    lead["score"] = score_lead(lead, lead["flags"], len(user_texts), await has_booked_appointment(db, lead))
    lead["last_contact_at"] = now()
    lead_set = {
        k: lead.get(k)
        for k in (*ALL_FIELDS, "field_meta", "flags", "persona", "score", "last_contact_at", "engagement_turns")
    }
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": lead_set})
    asked = (conv.get("asked", []) + ([next_q[0]] if next_q and next_q[1] in reply else []))[-10:]
    await db.conversations.update_one(
        {"_id": conv["_id"]}, {"$push": {"turns": {"$each": [user_turn, assistant_turn]}}, "$set": {"asked": asked}}
    )
    conv["turns"] += [user_turn, assistant_turn]
    conv["asked"] = asked

    for turn in (user_turn, assistant_turn):
        live.publish(
            {
                "type": "conversation.turn",
                "conversation_id": str(conv["_id"]),
                "lead_id": str(lead["_id"]),
                "channel": conv["channel"],
                "lead_name": lead.get("name"),
                "turn": {
                    "role": turn["role"],
                    "text": turn["text"],
                    "at": iso(turn["at"]),
                    "intent": turn.get("intent"),
                },
                "score": lead["score"],
            }
        )
    return {"user_turn": user_turn, "turn": assistant_turn, "lead": lead, "updated_fields": updated}


async def guest_answer(question: str) -> dict:
    """One answer for a visitor without an account: same extraction, gate and sources, and nothing is stored."""
    lead = new_lead()
    apply_turn_facts(lead, extract_facts(question, ""), "web_chat")
    intent, _ = classify_intent(question)
    informational = _is_question(question) and intent not in _NO_GAP_INTENTS
    query = cost_query(question) if is_study_cost(question, intent) else question
    hits = search(query, k=4, intent=intent, countries=lead.get("target_countries"))
    grounded = is_grounded(hits, settings.RETRIEVAL_MIN_SCORE)
    passages = passages_for(hits, settings.RETRIEVAL_MIN_SCORE) if grounded else []
    conv = {
        "channel": "web",
        "language": "en-IN",
        "turns": [{"role": "user", "text": question}],
        "asked": ["name"],  # a visitor isn't asked who they are
    }
    noted = _profile_brief(lead)
    if informational and not grounded:
        reply = (
            "I don't have a verified source for that, so I won't guess. With a free account I can pass it to a "
            "counsellor. I can answer now on courses, fees, visas, living costs, IELTS and scholarships."
        )
    else:
        # Answers stand alone here, so only someone who described themselves gets a follow-up question.
        next_q = None if informational else pick_next_question(lead, conv)
        result = await _grounded_completion(build_system_prompt(lead, conv, passages, next_q), _history(conv), 700)
        reply = (
            result.text
            if result
            else fallback_reply(intent, question, lead, conv, passages, informational, list(noted), next_q)
        )
    return {
        "answer": reply,
        "grounded": grounded if informational else None,
        "sources": public_sources([h.chunk for h in passages]) if informational else [],
        "profile": noted,
        "budget_check": budget_verdict(lead),
    }


# ── Briefs ───────────────────────────────────────────────────────────────
_OBJECTIONS = [
    (
        r"\b(expensive|afford\w*|costly|too much|cheap\w*|can'?t pay|tight budget|limited budget)\b",
        "Cost and affordability",
    ),
    (r"\b(refus\w*|reject\w*|denied)\b|\bvisa\b.{0,40}\b(worr\w*|scared|difficult|fail\w*)\b", "Visa concerns"),
    (r"\b(job|jobs|salary|roi|return on investment|placement)\b", "Job prospects and ROI"),
    (r"\b(safe|safety|racism|alone|homesick)\b", "Safety and living abroad"),
    (r"\b(parents?|father|mother|family)\b", "Family involved in the decision"),
    (r"\b(ielts|pte|english)\b.*\b(difficult|hard|scared|worried|low)\b", "Worried about the English test"),
]

_UPDATE_RULES: dict[str, Any] = {
    "name": str,
    "location": str,
    "field": str,
    "institution": str,
    "course_interest": str,
    "education_level": {"Undergraduate", "Postgraduate"},
    "test_type": {"IELTS", "PTE", "TOEFL"},
    "test_stage": {"not_started", "preparing", "completed"},
    "test_score": (0.0, 120.0),
    "budget_lakh": (1.0, 500.0),
    "gpa_percent": (35.0, 100.0),
    "work_experience_years": (0.0, 40.0),
}


def validate_profile_updates(raw: Any) -> dict[str, Any]:
    """Keep only well-typed, in-range values from LLM output."""
    if not isinstance(raw, dict):
        return {}
    out: dict[str, Any] = {}
    for field, value in raw.items():
        if value in (None, "", []):
            continue
        rule = _UPDATE_RULES.get(field)
        if field == "target_countries":
            vals = [v for v in (value if isinstance(value, list) else [value]) if v in ("UK", "Ireland", "UAE")]
            if vals:
                out[field] = vals
        elif field == "intake":
            if isinstance(value, str) and months_until(value) is not None:
                out[field] = value.strip().title()
        elif field == "scholarship_interest":
            if isinstance(value, bool):
                out[field] = value
        elif rule is str:
            if isinstance(value, str) and 1 < len(value.strip()) <= 80:
                out[field] = value.strip()
        elif isinstance(rule, set):
            if value in rule:
                out[field] = value
        elif isinstance(rule, tuple):
            try:
                num = float(value)
            except (TypeError, ValueError):
                continue
            if rule[0] <= num <= rule[1]:
                out[field] = num
    return out


_UNITS = {"budget_lakh": "₹{} lakh", "gpa_percent": "{}%", "work_experience_years": "{} years"}


def _fmt(value: Any, key: str = "") -> str:
    if key in _UNITS and isinstance(value, (int, float)) and not isinstance(value, bool):
        return _UNITS[key].format(f"{value:g}")
    if isinstance(value, list):
        return ", ".join(map(str, value))
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def rules_brief(lead: dict, conv: dict, shortlist: list[str]) -> dict:
    user_text = " ".join(t["text"] for t in conv["turns"] if t["role"] == "user").lower()
    score = lead["score"]
    name = lead.get("name") or (
        "Parent/guardian caller" if lead.get("flags", {}).get("proxy_caller") else "Unnamed lead"
    )
    course = lead.get("course_interest") or lead.get("field")
    where = ", ".join(lead.get("target_countries") or [])
    headline = (
        f"{name}: {score['classification']} lead ({score['total']}/100)"
        + (f", {course}" if course else "")
        + (f" in {where}" if where else "")
    )
    bits = []
    if course:
        bits.append(f"interested in {course}" + (f" in {where}" if where else ""))
    if lead.get("intake"):
        bits.append(f"aiming for {lead['intake']}")
    if lead.get("budget_lakh"):
        bits.append(f"budget around ₹{lead['budget_lakh']:g} lakh")
    stage = lead.get("test_stage")
    if stage == "completed":
        bits.append(
            f"{lead.get('test_type') or 'English test'} done"
            + (f" ({lead['test_score']:g})" if lead.get("test_score") else "")
        )
    elif stage == "preparing":
        bits.append("preparing for the English test")
    elif stage == "not_started":
        bits.append("no English test yet")
    user_turns = sum(1 for t in conv["turns"] if t["role"] == "user")
    summary = (
        f"{name} spoke with Priya over {'phone' if conv['channel'] == 'phone' else 'web chat'} "
        f"({user_turns} message{'' if user_turns == 1 else 's'} sent)" + (": " + "; ".join(bits) if bits else "") + "."
    )
    objections = [label for pattern, label in _OBJECTIONS if re.search(pattern, user_text)]
    flags = lead.get("flags", {})
    actions = [
        {
            "Hot": "Call within 24 hours",
            "Warm": "Follow up within 3 days with a tailored shortlist",
            "Cold": "Add to the nurture list for monthly updates",
        }[score["classification"]]
    ]
    if flags.get("callback_requested"):
        actions.insert(0, "Student asked for a counsellor callback")
    if stage in (None, "not_started"):
        actions.append("Recommend IELTS/PTE preparation and a test date")
    if lead.get("scholarship_interest"):
        actions.append("Send matching scholarships and their deadlines")
    if flags.get("loan_interest"):
        actions.append("Introduce education-loan partners")
    if flags.get("competitor_mentioned"):
        actions.append("They are comparing consultancies; explain how Pravas supports them end to end")
    key_facts = [
        {
            "label": PROFILE_FIELDS.get(f, f.replace("_", " ").capitalize()),
            "value": _fmt(lead[f], f),
            "confidence": lead.get("field_meta", {}).get(f, {}).get("confidence", "confirmed"),
        }
        for f in ALL_FIELDS
        if lead.get(f) not in (None, "", [])
    ]
    sentiments = [detect_sentiment(t["text"]) for t in conv["turns"] if t["role"] == "user"]
    sentiment = max(set(sentiments), key=sentiments.count) if sentiments else "neutral"
    return {
        "headline": headline,
        "summary": summary,
        "persona": lead.get("persona", "explorer"),
        "sentiment": sentiment,
        "key_facts": key_facts,
        "objections": objections,
        "recommended_actions": actions,
        "shortlist": shortlist,
        "open_questions": [m["label"] for m in completeness(lead)["missing"]],
        "generated_by": "rules",
        "generated_at": now(),
    }


BRIEF_PROMPT = """You write counsellor briefs for Pravas, a study-abroad counselling service (UK, Ireland, Dubai).
Read the conversation between the student and Priya (the AI advisor) and return ONLY a JSON object:
{"summary": "2-3 sentences: who the student is, what they want, where they stand",
 "sentiment": "positive" | "neutral" | "anxious" | "frustrated",
 "objections": ["concerns or blockers the student raised"],
 "recommended_actions": ["2-4 concrete next actions for the counsellor"],
 "open_questions": ["important things still unknown"],
 "profile_updates": {only facts the STUDENT clearly stated that are missing from the known profile; allowed keys:
   name, location, education_level (Undergraduate|Postgraduate = the level they want to study), field, institution,
   gpa_percent, target_countries (UK|Ireland|UAE), course_interest, intake ("Month YYYY"),
   test_type (IELTS|PTE|TOEFL), test_score, test_stage (not_started|preparing|completed),
   budget_lakh (number, INR lakh),
   scholarship_interest (true/false), work_experience_years}}
Do not invent anything that isn't in the conversation. Refer to the student by name or as "the student";
never assume their gender."""


async def build_brief(db, conv: dict, lead: dict) -> dict:
    shortlist = [f"{m['name']} ({m['fit']})" for m in recommend_universities(lead, fx_rates(), limit=4)]
    brief = rules_brief(lead, conv, shortlist)
    user_turns = sum(1 for t in conv["turns"] if t["role"] == "user")
    if user_turns == 0:
        return brief
    transcript = "\n".join(f"{'Student' if t['role'] == 'user' else 'Priya'}: {t['text']}" for t in conv["turns"][-40:])
    result = await llm.complete(
        BRIEF_PROMPT,
        [
            {
                "role": "user",
                "content": f"Known profile: {json.dumps(_profile_brief(lead), default=str)}\n\n"
                f"Conversation:\n{transcript}",
            }
        ],
        max_tokens=900,
        json_mode=True,
    )
    data = llm.parse_json(result.text) if result else None
    if not data:
        return brief
    updates = validate_profile_updates(data.get("profile_updates"))
    if merge_fields(lead, updates, "inferred", "phone" if conv["channel"] == "phone" else "web_chat"):
        lead["score"] = score_lead(lead, lead.get("flags"), user_turns, await has_booked_appointment(db, lead))
        brief = rules_brief(lead, conv, shortlist)  # refresh facts and headline with the new fields

    def str_list(key: str) -> list[str]:
        val = data.get(key)
        return [str(x)[:200] for x in val if isinstance(x, (str, int, float))][:6] if isinstance(val, list) else []

    if isinstance(data.get("summary"), str) and data["summary"].strip():
        brief["summary"] = data["summary"].strip()[:800]
    if data.get("sentiment") in {"positive", "neutral", "anxious", "frustrated"}:
        brief["sentiment"] = data["sentiment"]
    for key in ("objections", "recommended_actions", "open_questions"):
        if items := str_list(key):
            brief[key] = items
    brief["generated_by"] = "llm"
    brief["llm_provider"] = result.provider
    return brief


FOLLOW_UP = (
    "Hi {name}, thanks for chatting with Priya from Pravas! {line}"
    "A counsellor will be in touch soon. Reply here anytime with questions."
)


async def end_conversation(db, conv: dict) -> dict:
    if conv["status"] == "completed":
        return conv
    lead = await db.leads.find_one({"_id": conv["lead_id"]})
    brief = await build_brief(db, conv, lead)
    ended = now()
    await db.conversations.update_one(
        {"_id": conv["_id"]}, {"$set": {"status": "completed", "ended_at": ended, "brief": brief}}
    )
    lead_set = {k: lead.get(k) for k in (*ALL_FIELDS, "field_meta", "score")}
    lead_set["last_contact_at"] = ended
    if not (conv["channel"] == "phone" and lead.get("user_id")):
        # An unverified caller must not rewrite the account's memory, which feeds later web-chat prompts.
        lead_set.update(persona=brief["persona"], memory_summary=brief["summary"])
    await db.leads.update_one({"_id": lead["_id"]}, {"$set": lead_set})
    conv.update(status="completed", ended_at=ended, brief=brief)

    if lead.get("phone") and sum(1 for t in conv["turns"] if t["role"] == "user") >= 2:
        await send_follow_up(db, lead, conv)
    live.publish(
        {
            "type": "conversation.ended",
            "conversation_id": str(conv["_id"]),
            "lead_id": str(lead["_id"]),
            "channel": conv["channel"],
            "lead_name": lead.get("name"),
            "score": lead.get("score"),
            "at": iso(ended),
        }
    )
    return conv


async def send_follow_up(db, lead: dict, conv: dict) -> None:
    course = lead.get("course_interest")
    line = f"Here's a quick recap: you're exploring {course}. " if course else ""
    body = FOLLOW_UP.format(name=(lead.get("name") or "there").split()[0], line=line)
    status, error = await send_whatsapp(lead["phone"], body)
    await db.outbound_messages.insert_one(
        {
            "lead_id": lead["_id"],
            "lead_name": lead.get("name"),
            "conversation_id": conv["_id"],
            "channel": "whatsapp",
            "kind": "conversation_follow_up",
            "body": body,
            "status": status,
            "error": error,
            "created_at": now(),
        }
    )
    if status == "failed":
        logger.warning("WhatsApp follow-up failed for lead {}: {}", lead["_id"], error)

"""Unit tests for the AI layer: understanding, scoring, matching, retrieval and the LLM provider chain."""

from __future__ import annotations

import asyncio
import json
import re
from datetime import date

import httpx
import pytest
import respx

from app.ai import engine, llm
from app.ai.kb import load_kb, public_sources
from app.ai.matching import estimate, next_steps, recommend_scholarships, recommend_universities
from app.ai.nlu import classify_intent, detect_persona, detect_sentiment, extract_facts
from app.ai.retrieval import best_lines, is_grounded, search
from app.ai.scoring import completeness, months_until, score_lead
from app.config import settings
from app.core import normalize_phone

TODAY = date(2026, 12, 20)
FX = {"GBP": 110.0, "EUR": 95.0, "AED": 24.0}


# ── NLU ─────────────────────────────────────────────────────────────────
def test_extracts_core_profile_from_one_message():
    f = extract_facts(
        "Hi, I'm Rahul Sharma from Pune. I want to do an MSc in Data Science in the UK for September 2027"
    )
    v = f.values()
    assert v["name"] == "Rahul Sharma"
    assert v["location"] == "Pune"
    assert v["course_interest"] == "MSc Data Science"
    assert v["target_countries"] == ["UK"]
    assert v["intake"] == "September 2027"
    assert f.fields["name"].confidence == "confirmed"


def test_test_scores_budget_and_grades_are_range_checked():
    v = extract_facts("My IELTS score is 7.5, budget around 25-30 lakhs and I have 8.2 CGPA").values()
    assert (v["test_type"], v["test_score"], v["test_stage"]) == ("IELTS", 7.5, "completed")
    assert v["budget_lakh"] == 30.0  # ranges take the upper bound
    assert v["gpa_percent"] == pytest.approx(77.9)
    assert "test_score" not in extract_facts("IELTS 12 is my goal").values()  # out of range


def test_negated_test_is_not_started_not_completed():
    v = extract_facts("I haven't taken IELTS yet, planning to give it next month").values()
    assert v["test_stage"] == "not_started" and "test_score" not in v


def test_previous_degree_is_not_course_interest():
    v = extract_facts("I did my BTech in Computer Science from COEP").values()
    assert "course_interest" not in v
    assert v["institution"] == "COEP" and v["education_level"] == "Postgraduate"


def test_parent_caller_marks_facts_parent_reported_and_skips_name():
    f = extract_facts("My daughter wants to study MBA in Dublin, our budget is 40 lakh")
    assert f.proxy_caller
    assert "name" not in f.fields
    assert {e.confidence for e in f.fields.values()} == {"parent_reported"}


def test_short_answer_to_name_question():
    assert extract_facts("Priya", last_assistant="What should I call you?").values()["name"] == "Priya"
    assert "name" not in extract_facts("hi there", last_assistant="What should I call you?").values()


def test_hinglish_name_and_city():
    v = extract_facts("mera naam Aisha hai aur main Mumbai se hoon").values()
    assert v["name"] == "Aisha" and v["location"] == "Mumbai"


def test_intents_and_flags():
    assert classify_intent("kitna kharcha hoga London mein?")[0] == "cost_inquiry"
    assert classify_intent("What bank balance do I need for the visa?")[0] == "visa_inquiry"
    assert classify_intent("hello!")[0] == "greeting"
    assert classify_intent("asdf qwerty")[0] == "other"
    flags = extract_facts("Can I talk to a counsellor? I was also checking Leverage Edu").flags
    assert flags == {"callback_requested": True, "competitor_mentioned": True}


def test_persona_and_sentiment():
    assert detect_persona(["My son wants to study in the UK"], {}) == "proxy_parent"
    assert detect_persona(["My visa was refused last year"], {}) == "returning_dropout"
    assert detect_persona(["Comparing UCL and University of Edinburgh"], {}) == "researched_scholar"
    assert detect_persona(["I'm so confused, first time doing this"], {}) == "anxious_first_timer"
    assert detect_sentiment("this is useless") == "frustrated"
    assert detect_sentiment("thanks, very helpful") == "positive"


def test_normalize_phone():
    assert normalize_phone("98765 43210") == "+919876543210"
    assert normalize_phone("+44 7700 900123") == "+447700900123"
    assert normalize_phone("12") is None


# ── Scoring ─────────────────────────────────────────────────────────────
def test_hot_lead_scores_hot_with_reasons():
    profile = {
        "course_interest": "MSc Data Science",
        "target_countries": ["UK"],
        "education_level": "Postgraduate",
        "field": "Data Science",
        "test_stage": "completed",
        "budget_lakh": 35,
        "intake": "May 2027",
    }
    s = score_lead(profile, {"callback_requested": True}, today=TODAY)
    assert s["classification"] == "Hot" and s["total"] >= 70
    assert s["intent"] <= 40 and s["financial"] <= 30 and s["timeline"] <= 30
    assert any("intake within 6 months" in r for r in s["reasons"])


def test_empty_and_partial_profiles():
    assert score_lead({}, today=TODAY)["total"] == 0
    assert score_lead({"budget_lakh": 10, "intake": "September 2030"}, today=TODAY)["classification"] == "Cold"
    assert months_until("September 2027", TODAY) == 9
    assert months_until("someday") is None
    assert completeness({"name": "A", "email": "a@b.c"})["percent"] == 14


def test_inferred_never_overwrites_confirmed():
    lead = {"field_meta": {}, "target_countries": []}
    engine.merge_fields(lead, {"budget_lakh": 30}, "confirmed", "self")
    changed = engine.merge_fields(lead, {"budget_lakh": 10, "location": "Pune"}, "inferred", "web_chat")
    assert lead["budget_lakh"] == 30 and changed == ["location"]
    engine.merge_fields(lead, {"target_countries": ["UK"]}, "inferred", "web_chat")
    engine.merge_fields(lead, {"target_countries": ["Ireland"]}, "inferred", "web_chat")
    assert lead["target_countries"] == ["Ireland", "UK"]  # inferred countries accumulate


def test_llm_profile_updates_are_validated():
    clean = engine.validate_profile_updates(
        {
            "budget_lakh": "35",
            "gpa_percent": 300,
            "target_countries": ["UK", "Mars"],
            "intake": "Sept next year",
            "test_stage": "done",
            "education_level": "Postgraduate",
            "name": "x" * 200,
            "unknown": 1,
        }
    )
    assert clean == {"budget_lakh": 35.0, "target_countries": ["UK"], "education_level": "Postgraduate"}


# ── Matching ────────────────────────────────────────────────────────────
def test_estimate_adds_up_and_converts():
    uni = load_kb().university("ucl")
    course = next(c for c in uni["courses"] if c["name"] == "MSc Data Science")
    e = estimate(uni, course, "realistic", FX)
    assert e["total"] == e["tuition"] + e["living"] + e["visa_and_health"]
    assert e["total_inr"] == round(e["total"] * 110.0)
    assert e["months_living"] == 12 and e["currency"] == "GBP"


def test_shortlist_is_balanced_and_explained():
    profile = {
        "education_level": "Postgraduate",
        "field": "Data Science",
        "course_interest": "MSc Data Science",
        "target_countries": ["UK", "Ireland"],
        "gpa_percent": 78,
        "test_type": "IELTS",
        "test_score": 7.5,
        "budget_lakh": 35,
    }
    unis = recommend_universities(profile, FX)
    assert len(unis) == 8
    assert {u["country"] for u in unis} == {"UK", "Ireland"}
    assert {"reach", "match", "safe"} <= {u["fit"] for u in unis}
    assert all(u["reasons"] for u in unis)
    sch = recommend_scholarships(profile)
    assert sch and all(s["country"] in ("UK", "Ireland") for s in sch)


def test_below_requirement_is_reach():
    uni = load_kb().university("ucl")
    from app.ai.matching import match_university

    m = match_university(
        uni, {"course_interest": "MSc Data Science", "gpa_percent": 60, "education_level": "Postgraduate"}, FX
    )
    assert m["fit"] == "reach" and any("Needs 70%" in r for r in m["reasons"])


def test_next_steps_prioritise_booking_and_test():
    steps = next_steps({"intake": "September 2027", "test_stage": None}, has_appointment=False)
    ids = [s["id"] for s in steps]
    assert "book" in ids and "test" in ids
    assert steps[0]["priority"] == "high"
    assert "book" not in [s["id"] for s in next_steps({}, has_appointment=True)]


# ── Retrieval ───────────────────────────────────────────────────────────
def test_retrieval_finds_specific_course_and_refuses_off_topic():
    q = "What is the tuition for MSc Data Science at UCL?"
    hits = search(q)
    assert hits[0].chunk.id == "course:ucl:msc-data-science"
    assert is_grounded(hits, settings.RETRIEVAL_MIN_SCORE)
    both = "I'm comparing UCL and the University of Edinburgh for an MSc Computer Science, what are the deadlines?"
    assert is_grounded(search(both, intent="course_inquiry", countries=["UK"]), settings.RETRIEVAL_MIN_SCORE)
    dog = "Can I take my pet dog with me to Ireland?"
    assert not is_grounded(search(dog), settings.RETRIEVAL_MIN_SCORE)


@pytest.mark.parametrize(
    "question,answerable",
    [
        ("What does a year in London cost in rupees?", True),
        ("Is UCL good?", True),
        ("Do I need IELTS for Ireland?", True),
        ("How many rupees is an iPhone in Dubai?", False),
        ("What is the price of gold in INR?", False),
        ("What's the weather in Dublin?", False),
    ],
)
def test_short_and_rupee_questions_are_answered_without_letting_off_topic_ones_in(question, answerable):
    assert is_grounded(search(question), settings.RETRIEVAL_MIN_SCORE) is answerable


def test_yearly_cost_questions_work_for_every_city_we_cover():
    cities = {u["city"] for u in load_kb().universities}
    asks = ["How much does one year in {} cost?", "How expensive is {}?", "What is the total cost of studying in {}?"]

    def answerable(question):
        intent = classify_intent(question)[0]
        query = engine.cost_query(question) if engine.is_study_cost(question, intent) else question
        return is_grounded(search(query, k=4, intent=intent), settings.RETRIEVAL_MIN_SCORE)

    assert [q for c in cities for a in asks if not answerable(q := a.format(c))] == []
    assert [q for c in ("Berlin", "Germany", "Australia") for a in asks if answerable(q := a.format(c))] == []


def test_best_lines_returns_readable_relevant_text():
    hit = search("Can I work part time while studying in the UK?")[0]
    text = best_lines(hit, "work part time hours", 300)
    assert "20 hours" in text and not text.endswith(":.")


def test_retrieval_eval_meets_targets():
    from evals.retrieval_eval import CASES, HOLDOUT, run

    tuned, held = run(CASES), run(HOLDOUT)
    assert tuned.recall_at_5 >= 0.95 and tuned.unanswerable_refused == 1.0
    assert held.recall_at_5 >= 0.85 and held.unanswerable_refused >= 0.8


def test_extraction_eval_meets_targets():
    from evals.extraction_eval import CASES, HOLDOUT, run

    for cases in (CASES, HOLDOUT):
        r = run(cases)
        assert r.precision >= 0.95, r.errors
        assert r.recall >= 0.9, r.errors


# ── LLM provider chain ──────────────────────────────────────────────────
@pytest.fixture
def providers(monkeypatch):
    llm._cooldown.clear()
    llm._anthropic_client = None
    llm._http = None

    def configure(names: str, **keys):
        monkeypatch.setattr(settings, "LLM_PROVIDERS", names)
        for k, v in keys.items():
            monkeypatch.setattr(settings, k, v)

    yield configure
    llm._cooldown.clear()
    llm._anthropic_client = None


def _openai_reply(text: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


@respx.mock
async def test_falls_back_to_next_provider_and_cools_down(providers):
    providers("groq,gemini", GROQ_API_KEY="k1", GEMINI_API_KEY="k2")
    groq = respx.post("https://api.groq.com/openai/v1/chat/completions").mock(return_value=httpx.Response(503))
    gemini = respx.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions").mock(
        return_value=_openai_reply("Namaste!")
    )
    r = await llm.complete("sys", [{"role": "user", "content": "hi"}])
    assert (r.text, r.provider) == ("Namaste!", "gemini")
    await llm.complete("sys", [{"role": "user", "content": "hi again"}])
    assert groq.call_count == 1 and gemini.call_count == 2  # groq skipped while cooling down


@respx.mock
async def test_reasoning_models_get_low_effort_others_untouched(providers):
    providers("groq,gemini", GROQ_API_KEY="k1", GEMINI_API_KEY="k2", GROQ_MODEL="openai/gpt-oss-120b")
    groq = respx.post("https://api.groq.com/openai/v1/chat/completions").mock(return_value=httpx.Response(503))
    gemini = respx.post("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions").mock(
        return_value=_openai_reply("ok")
    )
    await llm.complete("sys", [{"role": "user", "content": "hi"}])
    assert json.loads(groq.calls[0].request.content)["reasoning_effort"] == "low"
    assert "reasoning_effort" not in json.loads(gemini.calls[0].request.content)


@respx.mock
async def test_timeout_and_empty_responses_fall_through_to_none(providers):
    providers("groq,ollama", GROQ_API_KEY="k1", OLLAMA_BASE_URL="http://127.0.0.1:11434")
    respx.post("https://api.groq.com/openai/v1/chat/completions").mock(side_effect=httpx.ReadTimeout("slow"))
    respx.post("http://127.0.0.1:11434/v1/chat/completions").mock(return_value=_openai_reply("   "))
    assert await llm.complete("sys", [{"role": "user", "content": "hi"}]) is None


async def test_unconfigured_providers_are_skipped(providers):
    providers("anthropic,groq,ollama", ANTHROPIC_API_KEY="", GROQ_API_KEY="", OLLAMA_BASE_URL="")
    assert llm.configured_providers() == []
    assert await llm.complete("sys", [{"role": "user", "content": "hi"}]) is None


class _FakeMessages:
    """Stands in for client.beta.messages: the SDK uses its own HTTP stack, so respx can't see it."""

    def __init__(self, stop_reason: str = "end_turn", text: str = "Hello from Claude"):
        self.calls: list[dict] = []
        self.stop_reason, self.text = stop_reason, text

    async def create(self, **kwargs):
        from types import SimpleNamespace

        self.calls.append(kwargs)
        content = [SimpleNamespace(type="text", text=self.text)] if self.text else []
        return SimpleNamespace(stop_reason=self.stop_reason, content=content, model=kwargs["model"])


@respx.mock
async def test_anthropic_request_shape_and_refusal_handling(providers, monkeypatch):
    from types import SimpleNamespace

    providers("anthropic,groq", ANTHROPIC_API_KEY="sk-test", GROQ_API_KEY="k")
    fake = _FakeMessages()
    monkeypatch.setattr(llm, "_anthropic_client", SimpleNamespace(beta=SimpleNamespace(messages=fake)))
    r = await llm.complete("sys", [{"role": "user", "content": "hi"}])
    assert (r.text, r.provider) == ("Hello from Claude", "anthropic")
    sent = fake.calls[0]
    assert sent["model"] == "claude-opus-5-5"
    assert sent["thinking"] == {"type": "adaptive"}
    assert sent["output_config"] == {"effort": settings.ANTHROPIC_EFFORT}
    assert sent["fallbacks"] == "default" and "server-side-fallback-2026-07-01" in sent["betas"]
    assert "temperature" not in sent and "budget_tokens" not in str(sent)

    fake.stop_reason, fake.text = "refusal", ""
    respx.post("https://api.groq.com/openai/v1/chat/completions").mock(return_value=_openai_reply("fallback ok"))
    r = await llm.complete("sys", [{"role": "user", "content": "hi"}])
    assert r.provider == "groq"  # a refusal that survives server-side fallback moves down the chain


def test_parse_json_tolerates_fences_and_prose():
    assert llm.parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert llm.parse_json('Sure! Here it is: {"b": [1, 2]} hope that helps') == {"b": [1, 2]}
    assert llm.parse_json("not json") is None


def test_ist_midnight_uses_the_india_calendar_day(monkeypatch):
    from datetime import UTC, datetime

    from app.routes import console

    # 01:48 IST on 21 Dec is still 20 Dec in UTC: "today" must start at 21 Dec 00:00 IST.
    monkeypatch.setattr(console, "now", lambda: datetime(2026, 12, 20, 20, 18, tzinfo=UTC))
    assert console.ist_midnight() == datetime(2026, 12, 20, 18, 30, tzinfo=UTC)
    assert console.ist_midnight(6) == datetime(2026, 12, 14, 18, 30, tzinfo=UTC)


def test_client_key_ignores_forged_forwarded_entries(monkeypatch):
    from starlette.requests import Request

    from app.config import settings
    from app.core import client_key

    def req(xff: str) -> Request:
        headers = [(b"x-forwarded-for", xff.encode())] if xff else []
        return Request({"type": "http", "headers": headers, "client": ("10.0.0.9", 1)})

    assert client_key(req("1.1.1.1")) == "10.0.0.9"  # no trusted proxies: the socket peer
    monkeypatch.setattr(settings, "TRUSTED_PROXY_HOPS", 1)
    assert client_key(req("6.6.6.6, 203.0.113.7")) == "203.0.113.7"  # forged left entry ignored
    assert client_key(req("")) == "10.0.0.9"


def test_rules_mode_quotes_the_passage_about_the_question():
    from app.ai.retrieval import most_relevant, search

    hits = search("How much does it cost to live in Manchester for a year?")
    assert (
        "Manchester" in most_relevant(hits[:3], "How much does it cost to live in Manchester for a year?").chunk.title
    )


def test_prompt_carries_the_budget_verdict_and_no_get_back_promise():
    lead = {"budget_lakh": 25, "target_countries": ["UK"]}
    conv = {"channel": "web", "language": "en-IN", "turns": []}
    prompt = engine.build_system_prompt(lead, conv, [], None)
    assert "Budget check" in prompt and "below the cheapest UK options" in prompt
    assert "never say you'll look something up" in prompt
    assert "Budget check" not in engine.build_system_prompt({}, conv, [], None)
    phone = {"channel": "phone", "language": "en-IN", "turns": []}
    assert "Budget check" not in engine.build_system_prompt({**lead, "user_id": "u1"}, phone, [], None)


def test_prerendered_catalogue_is_up_to_date():
    from scripts.export_catalog import OUT, snapshot

    assert json.loads(OUT.read_text(encoding="utf-8")) == json.loads(snapshot()), "run python -m scripts.export_catalog"


def test_sources_shown_to_students_are_readable():
    chunks = [c for c in load_kb().chunks if c.id.startswith("guide:financial_calculator")]
    assert [s["title"] for s in public_sources(chunks)] == ["First-year cost guide"]
    titles = [s["title"] for s in public_sources(load_kb().chunks, limit=1000)]
    assert not any(" › " in t or "voice agent" in t.lower() for t in titles)


def test_answers_start_from_the_students_own_numbers(monkeypatch):
    async def no_llm(*_, **__):
        return None

    monkeypatch.setattr(engine.llm, "complete", no_llm)
    reply = asyncio.run(engine.guest_answer("I have 72% and ₹30 lakh. MSc Data Science in Ireland?"))["answer"]
    assert reply.startswith("Your budget ") and "about ₹" in reply and "University" in reply


def test_kb_has_no_rupee_totals_frozen_at_an_old_rate():
    """Pound and euro totals are converted at answer time, so an answer can't contradict the calculator."""
    faqs = [c.text for c in load_kb().chunks if "total cost for the first year" in c.title]
    assert len(faqs) >= 3 and not any(re.search(r"≈ ₹|approximately ₹", t) for t in faqs)


def test_rupee_figures_the_model_made_up_are_caught():
    given = "Within the UK: London about ₹74 lakh. Pre-departure ₹2–3 lakh. TCS above ₹7,00,000."
    assert not engine.unsupported_rupees("London is about ₹74 lakh, plus ₹2-3 lakh; £62,441 in all.", given)
    assert not engine.unsupported_rupees("Above ₹7 lakh you pay TCS.", given)
    assert engine.unsupported_rupees("£62,441 converts to about ₹53 lakh.", given) == [5_300_000]


def test_a_reply_with_bad_conversions_is_retried_then_replaced(monkeypatch):
    calls = []

    async def bad_maths(system, history, **_):
        calls.append(system)
        return llm.LLMResult(text="It is about **₹153 lakh**.", provider="fake", model="fake")

    monkeypatch.setattr(engine.llm, "complete", bad_maths)
    reply = asyncio.run(engine.guest_answer("What does a master's in the UK cost in total?"))["answer"]
    assert len(calls) == 2 and "Do no conversions" in calls[1]
    assert "153" not in reply and reply.startswith("Typical first year")

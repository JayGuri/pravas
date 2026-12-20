"""Real-model test of the LLM path (chat reply + JSON brief) using a local Ollama model.

    OLLAMA_BASE_URL=http://127.0.0.1:11434 pytest -m llm

Skipped unless OLLAMA_BASE_URL is set. A 3B model is used deliberately: if the prompts and JSON
parsing work with a small local model, they work with the hosted ones.
"""

from __future__ import annotations

import os

import pytest

from app.ai import llm
from app.config import settings

pytestmark = [
    pytest.mark.llm,
    pytest.mark.skipif(not os.environ.get("OLLAMA_BASE_URL"), reason="set OLLAMA_BASE_URL to run"),
]


@pytest.fixture(autouse=True)
def ollama(monkeypatch):
    monkeypatch.setattr(settings, "LLM_PROVIDERS", "ollama")
    monkeypatch.setattr(settings, "OLLAMA_BASE_URL", os.environ["OLLAMA_BASE_URL"])
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SEC", 120.0)
    llm._cooldown.clear()
    llm._http = None
    yield
    llm._http = None


async def test_llm_chat_reply_is_grounded_and_brief_is_structured(client, student, db):
    conv = (await client.post("/api/chat/conversations")).json()
    url = f"/api/chat/conversations/{conv['id']}/messages"
    r = (
        await client.post(
            url,
            json={
                "text": "Hi, I'm Aarav from Pune. I want an MSc in Data Science in the UK "
                "for September 2027, budget 35 lakhs."
            },
        )
    ).json()
    assert r["turn"]["provider"] == "ollama" and len(r["turn"]["text"]) > 20
    assert r["profile"]["course_interest"] == "MSc Data Science"  # rules extraction still runs alongside the LLM

    r = (await client.post(url, json={"text": "How many hours can I work part time while studying in the UK?"})).json()
    assert r["turn"]["provider"] == "ollama" and r["turn"]["grounded"] is True
    assert "20" in r["turn"]["text"]  # the KB fact made it into the model's answer

    ended = (await client.post(f"/api/chat/conversations/{conv['id']}/end")).json()
    brief = ended["brief"]
    assert brief["generated_by"] == "llm", "the model's JSON brief should parse"
    assert brief["summary"] and isinstance(brief["recommended_actions"], list)

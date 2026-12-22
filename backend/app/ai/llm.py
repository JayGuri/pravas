"""LLM provider chain.

Providers are tried in LLM_PROVIDERS order; only configured ones are used. A provider that errors is
cooled down for 60 s so one outage doesn't add latency to every turn. When no provider answers, callers
get `None` and fall back to deterministic behaviour — the product keeps working, honestly degraded.

Anthropic goes through the official SDK (adaptive thinking, effort via output_config, server-side
refusal fallbacks). Groq, Gemini, Featherless and Ollama all expose OpenAI-compatible
/chat/completions endpoints, so one small httpx client covers them.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx
from loguru import logger

from app.config import settings

COOLDOWN_SEC = 60.0

_OPENAI_COMPAT = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "GROQ_MODEL"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", "GEMINI_MODEL"),
    "featherless": ("https://api.featherless.ai/v1", "FEATHERLESS_API_KEY", "FEATHERLESS_MODEL"),
}


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str


class ProviderError(Exception):
    pass


_cooldown: dict[str, float] = {}
_anthropic_client: Any | None = None
_http: httpx.AsyncClient | None = None


def configured_providers() -> list[str]:
    out = []
    for name in (p.strip() for p in settings.LLM_PROVIDERS.split(",")):
        if name == "anthropic" and settings.ANTHROPIC_API_KEY:
            out.append(name)
        elif name in _OPENAI_COMPAT and getattr(settings, _OPENAI_COMPAT[name][1]):
            out.append(name)
        elif name == "ollama" and settings.OLLAMA_BASE_URL:
            out.append(name)
    return out


def _http_client() -> httpx.AsyncClient:
    global _http
    if _http is None:
        _http = httpx.AsyncClient(timeout=settings.LLM_TIMEOUT_SEC)
    return _http


async def aclose() -> None:
    global _http, _anthropic_client
    if _http is not None:
        await _http.aclose()
        _http = None
    if _anthropic_client is not None:
        await _anthropic_client.close()
        _anthropic_client = None


async def _call_anthropic(system: str, messages: list[dict], max_tokens: int) -> LLMResult:
    import anthropic  # here, not at the top: the SDK is hundreds of modules and most installs start without a key

    global _anthropic_client
    if _anthropic_client is None:
        _anthropic_client = anthropic.AsyncAnthropic(
            api_key=settings.ANTHROPIC_API_KEY, timeout=settings.LLM_TIMEOUT_SEC, max_retries=1
        )
    try:
        resp = await _anthropic_client.beta.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": settings.ANTHROPIC_EFFORT},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.APIStatusError as e:
        raise ProviderError(f"anthropic {e.status_code}: {e.message}") from e
    except anthropic.APIConnectionError as e:
        raise ProviderError(f"anthropic connection: {e}") from e
    if resp.stop_reason == "refusal":
        raise ProviderError("anthropic refusal")
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    if not text:
        raise ProviderError(f"anthropic empty response (stop_reason={resp.stop_reason})")
    return LLMResult(text, "anthropic", resp.model)


async def _call_openai_compat(
    name: str, system: str, messages: list[dict], max_tokens: int, json_mode: bool
) -> LLMResult:
    if name == "ollama":
        base, key, model = settings.OLLAMA_BASE_URL.rstrip("/") + "/v1", "ollama", settings.OLLAMA_MODEL
    else:
        base, key_attr, model_attr = _OPENAI_COMPAT[name]
        key, model = getattr(settings, key_attr), getattr(settings, model_attr)
    body: dict = {
        "model": model,
        "max_tokens": max_tokens,
        "temperature": 0.4,
        "messages": [{"role": "system", "content": system}, *messages],
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if "gpt-oss" in model:  # reasoning model: its thinking counts against max_tokens, keep it short
        body["reasoning_effort"] = "low"
    try:
        r = await _http_client().post(f"{base}/chat/completions", json=body, headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as e:
        raise ProviderError(f"{name} connection: {e!r}") from e
    if r.status_code != 200:
        raise ProviderError(f"{name} {r.status_code}: {r.text[:200]}")
    try:
        text = (r.json()["choices"][0]["message"]["content"] or "").strip()
    except (KeyError, IndexError, ValueError) as e:
        raise ProviderError(f"{name} malformed response") from e
    if not text:
        raise ProviderError(f"{name} empty response")
    return LLMResult(text, name, model)


async def complete(
    system: str, messages: list[dict], *, max_tokens: int = 700, json_mode: bool = False
) -> LLMResult | None:
    """Run the provider chain. `messages` are [{role: user|assistant, content: str}], starting with user."""
    for name in configured_providers():
        if _cooldown.get(name, 0) > time.monotonic():
            continue
        started = time.perf_counter()
        try:
            if name == "anthropic":
                result = await _call_anthropic(system, messages, max_tokens)
            else:
                result = await _call_openai_compat(name, system, messages, max_tokens, json_mode)
        except ProviderError as e:
            _cooldown[name] = time.monotonic() + COOLDOWN_SEC
            logger.warning("LLM provider {} failed: {}", name, e)
            continue
        logger.info("LLM {} answered in {:.0f} ms", name, (time.perf_counter() - started) * 1000)
        return result
    return None


def parse_json(text: str) -> dict | None:
    """Parse a JSON object from model output, tolerating code fences and surrounding prose."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        val = json.loads(text)
        return val if isinstance(val, dict) else None
    except ValueError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            val = json.loads(m.group(0))
            return val if isinstance(val, dict) else None
        except ValueError:
            return None
    return None

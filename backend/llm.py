"""Thin async client (httpx) for Groq (OpenAI-compatible) — all three LLMs use it — plus
robust JSON extraction. Every failure degrades to a low-confidence result, never a crash."""
from __future__ import annotations

import asyncio
import json
import re
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

import httpx

from .config import settings

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class LLMError(RuntimeError):
    pass


def extract_json(text: str) -> dict[str, Any] | None:
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                esc = (ch == "\\") and not esc
                if ch == '"' and not esc:
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except json.JSONDecodeError:
                        break
        start = text.find("{", start + 1)
    return None


async def _post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    last: Exception | None = None
    for _ in range(2):  # 1 retry
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout_s) as c:
                r = await c.post(url, headers=headers, json=body)
            if r.status_code == 429:
                # Groq free tier is token-per-minute limited; honour a short "try again in Xs" once
                m = re.search(r"try again in ([\d.]+)s", r.text)
                wait = float(r.headers.get("retry-after") or (m.group(1) if m else 0) or 0)
                if 0 < wait <= 6:
                    await asyncio.sleep(wait + 0.2)
                    last = LLMError("HTTP 429 (rate limited, retried)")
                    continue
            if r.status_code >= 400:
                raise LLMError(f"HTTP {r.status_code}: {r.text[:200]}")
            return r.json()
        except (httpx.HTTPError, LLMError) as e:
            last = e
    raise LLMError(str(last))


THINK_RE = re.compile(r"<think>.*?</think>", re.S)

# Per-request token ledger (contextvar so concurrent requests don't mix).
USAGE: ContextVar[list[dict[str, Any]] | None] = ContextVar("USAGE", default=None)


def est_tokens(text: str) -> int:
    """~4 characters per token: the usual rough estimate for English text."""
    return max(1, len(text) // 4)


def record_usage(model: str, prompt: int, completion: int, *, measured: bool) -> None:
    ledger = USAGE.get()
    if ledger is not None:
        ledger.append({"model": model, "prompt": prompt, "completion": completion, "measured": measured})


async def groq_chat(model: str, system: str, messages: list[dict[str, str]], *, json_mode: bool = True,
                    temperature: float = 0.2, max_tokens: int = 700, reasoning_effort: str = "low") -> str:
    body: dict[str, Any] = {"model": model, "temperature": temperature, "max_tokens": max_tokens,
                            "messages": [{"role": "system", "content": system}, *messages]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    if model.startswith("openai/gpt-oss"):
        # reasoning models: hidden reasoning shares max_tokens; without a cap the answer gets truncated
        body["reasoning_effort"] = reasoning_effort
    data = await _post(GROQ_URL, {"Authorization": f"Bearer {settings.groq_api_key}"}, body)
    u = data.get("usage") or {}
    record_usage(model, int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0)), measured=True)
    choice = data["choices"][0]
    content = THINK_RE.sub("", choice["message"].get("content") or "").strip()
    if not content:
        raise LLMError(f"empty completion (finish_reason={choice.get('finish_reason')})")
    return content


@dataclass
class Draft:
    reply: str
    cited_ids: list[str] = field(default_factory=list)
    self_confidence: float = 0.0
    needs_human: bool = False
    reason: str = ""
    model: str = ""
    error: str | None = None


def parse_draft(raw: str, model: str) -> Draft:
    obj = extract_json(raw)
    if not obj or not isinstance(obj.get("reply"), str):
        return Draft(reply=raw.strip()[:1200], self_confidence=0.0, needs_human=True,
                     reason="unparseable model output", model=model, error="parse")
    try:
        conf = float(obj.get("self_confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    cited = [str(c).strip("[] ") for c in obj.get("cited_ids", []) if isinstance(c, (str, int))]
    return Draft(reply=obj["reply"].strip(), cited_ids=cited, self_confidence=max(0.0, min(1.0, conf)),
                 needs_human=bool(obj.get("needs_human", False)), reason=str(obj.get("reason", "")), model=model)


async def call_model(which: str, system: str, messages: list[dict[str, str]]) -> Draft:
    """which = 'llm1' (Groq, fast) or 'llm2' (Groq, frontier-size model)."""
    if which == "llm1":
        model = settings.llm1_model
        try:
            return parse_draft(await groq_chat(model, system, messages, max_tokens=1200, reasoning_effort="low"), model)
        except Exception as e:  # noqa: BLE001
            return Draft("", model=model, needs_human=True, reason="llm1 call failed", error=str(e)[:200])
    model = settings.frontier_model
    try:
        raw = await groq_chat(model, system, messages, max_tokens=3000, reasoning_effort="medium")
        return parse_draft(raw, model)
    except Exception as e:  # noqa: BLE001
        return Draft("", model=model, needs_human=True, reason="llm2 call failed", error=str(e)[:200])

"""Session memory + LLM 3 summariser.

When a chat grows past SUMMARY_TRIGGER_TURNS messages, everything except the last 2
messages is folded INCREMENTALLY into a structured rolling summary (only the newly
aged-out messages are sent with the previous summary, never the whole history).
The routed model then sees: summary + last 2 messages verbatim + the new message.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .config import settings
from .llm import groq_chat

SUMMARY_SYSTEM = """You maintain a compact running summary of a customer-support chat for Shopzilla.
Fold the NEW MESSAGES into the PREVIOUS SUMMARY. Output plain text with exactly these lines:
Goal: ...
Order IDs: ...
Facts established: ...
Promises/actions already made by the assistant: ...
Open issues: ...
Customer sentiment: ...
Keep it under 120 words. Never invent facts. Keep ticket ids, amounts and dates exactly."""


@dataclass
class Session:
    id: str
    messages: list[dict[str, str]] = field(default_factory=list)   # role/content (redacted)
    summary: str | None = None
    summarised_upto: int = 0          # messages[:summarised_upto] are folded into summary
    order_id: str | None = None
    prior_labels: list[str] = field(default_factory=list)
    tickets: list[str] = field(default_factory=list)
    help_offered: bool = False      # last reply said: reply here if you still need help
    awaiting: dict | None = None    # e.g. {'order_id': '2', 'what': 'photo'} after the bot asked for something
    scenario_state: dict = field(default_factory=dict)   # per demo order: refs already issued, etc.
    order_overrides: dict = field(default_factory=dict)   # order_id -> status changed by an action in THIS chat

    @property
    def turns(self) -> int:
        return sum(1 for m in self.messages if m["role"] == "user")


SESSIONS: dict[str, Session] = {}


def get_session(sid: str) -> Session:
    if sid not in SESSIONS:
        SESSIONS[sid] = Session(sid)
    return SESSIONS[sid]


def reset_session(sid: str) -> None:
    SESSIONS.pop(sid, None)


def _offline_summary(prev: str | None, new: list[dict[str, str]]) -> str:
    """Deterministic fallback summariser (no API key)."""
    ids = set(re.findall(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", " ".join(m["content"] for m in new), re.I))
    prev_ids = set(re.findall(r"Order IDs: (.*)", prev or ""))
    user_bits = [m["content"][:90] for m in new if m["role"] == "user"]
    bot_bits = [m["content"][:90] for m in new if m["role"] == "assistant"]
    tickets = re.findall(r"SZ-\d{6}", " ".join(m["content"] for m in new) + (prev or ""))
    goal = re.search(r"Goal: (.*)", prev or "")
    return "\n".join([
        f"Goal: {goal.group(1) if goal else (user_bits[0] if user_bits else 'unknown')}",
        f"Order IDs: {', '.join(sorted(ids | prev_ids)) or 'none'}",
        f"Facts established: {' | '.join(bot_bits[-2:]) or 'none'}",
        f"Promises/actions already made by the assistant: {', '.join(sorted(set(tickets))) or 'none'}",
        f"Open issues: {user_bits[-1] if user_bits else 'none'}",
        "Customer sentiment: see recent messages",
    ])


async def maybe_summarise(s: Session) -> tuple[bool, str]:
    """Fold aged-out messages into the summary. Returns (summarised_now, model_used)."""
    # messages already holds the NEW user message, so keep the previous 2 messages + the new one verbatim
    keep_from = len(s.messages) - 3
    if len(s.messages) <= settings.summary_trigger_turns or keep_from <= s.summarised_upto:
        return False, ""
    new = s.messages[s.summarised_upto:keep_from]
    model = "offline-summariser"
    if settings.groq_enabled:
        convo = "\n".join(f"{m['role'].upper()}: {m['content']}" for m in new)
        try:
            text = await groq_chat(settings.llm3_model, SUMMARY_SYSTEM,
                                   [{"role": "user", "content": f"PREVIOUS SUMMARY:\n{s.summary or '(none)'}\n\n"
                                                                f"NEW MESSAGES:\n{convo}"}],
                                   json_mode=False, max_tokens=300)
            s.summary = text.strip()
            model = settings.llm3_model
        except Exception:  # noqa: BLE001
            s.summary = _offline_summary(s.summary, new)
    else:
        s.summary = _offline_summary(s.summary, new)
    s.summarised_upto = keep_from
    return True, model


def context_messages(s: Session) -> list[dict[str, str]]:
    """Summary (if any) + the messages not yet summarised (≤ last 2 once summarising kicks in)."""
    out: list[dict[str, str]] = []
    if s.summary:
        out.append({"role": "user", "content": f"[CONVERSATION SUMMARY so far]\n{s.summary}"})
        out.append({"role": "assistant", "content": "Understood, I have the earlier context."})
    out.extend(s.messages[s.summarised_upto:])
    return out


def public(s: Session, summarised_now: bool) -> dict[str, Any]:
    return {"summarised": bool(s.summary), "summary": s.summary, "turns": s.turns,
            "new_summary_this_turn": summarised_now}

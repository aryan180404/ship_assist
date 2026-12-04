"""Runtime configuration loaded from .env / environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None  # type: ignore[assignment]

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / ".cache"


def _writable_cache(preferred: Path) -> Path:
    """Serverless hosts (Vercel) mount the code read-only; /tmp is the only writable place."""
    for d in (preferred, Path(os.getenv("TMPDIR", "/tmp")) / "ship-assist-cache"):
        try:
            d.mkdir(parents=True, exist_ok=True)
            probe = d / ".w"
            probe.write_text("ok")
            probe.unlink()
            return d
        except OSError:
            continue
    return preferred
FRONTEND_DIR = ROOT / "frontend"
DECK_DIR = ROOT / "deck"

if load_dotenv is not None:
    load_dotenv(ROOT / ".env", override=False)

# Fixed "today" for the demo dataset so order dates stay meaningful. Override with TODAY=YYYY-MM-DD.
TODAY: date = date.fromisoformat(os.getenv("TODAY", "2026-11-28"))


def _f(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    # One key for all three models: everything runs on Groq.
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip().strip("\"'").strip())
    llm1_model: str = field(default_factory=lambda: os.getenv("LLM1_MODEL", "openai/gpt-oss-20b"))
    llm3_model: str = field(default_factory=lambda: os.getenv("LLM3_MODEL", "qwen/qwen3.8-27b"))
    # LLM 2 = the largest reasoning model on Groq (configurable)
    frontier_model: str = field(default_factory=lambda: os.getenv("FRONTIER_MODEL", "openai/gpt-oss-120b"))
    confidence_gate: float = field(default_factory=lambda: _f("CONFIDENCE_GATE", 0.8))
    summary_trigger_turns: int = field(default_factory=lambda: int(_f("SUMMARY_TRIGGER_TURNS", 6)))
    llm_timeout_s: float = field(default_factory=lambda: _f("LLM_TIMEOUT_S", 30.0))
    force_offline: bool = field(default_factory=lambda: os.getenv("OFFLINE", "").lower() in {"1", "true", "yes"})

    def __post_init__(self) -> None:
        if self.force_offline:
            self.groq_api_key = ""

    @property
    def groq_enabled(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def frontier_enabled(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def mode(self) -> str:
        return "live" if self.groq_enabled else "offline"


settings = Settings()
CACHE_DIR = _writable_cache(CACHE_DIR)

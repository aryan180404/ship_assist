"""FastAPI app: API routes first, then the chat UI at / (the old /deck URL redirects to the architecture page)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import FRONTEND_DIR, settings
from .intent import get_classifier
from .memory import reset_session
from .orders import sample_orders
from .pipeline import handle
from .rag import get_index


@asynccontextmanager
async def lifespan(_: FastAPI):
    get_index()          # build/load hybrid policy index
    get_classifier()     # train/load intent classifier
    yield


app = FastAPI(title="Shopzilla Ship-Assist", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class ChatIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    message: str = Field(min_length=1, max_length=4000)
    explore: bool = False   # architecture-page what-if run: no ledger commits, no cache
    attachment: dict | None = None   # {'kind': 'photo', 'name': ...}; the image itself is never uploaded


class ResetIn(BaseModel):
    session_id: str


@app.post("/api/chat")
async def chat(body: ChatIn):
    return await handle(body.session_id, body.message, explore=body.explore, attachment=body.attachment)


@app.post("/api/reset")
async def reset(body: ResetIn):
    reset_session(body.session_id)
    return {"ok": True}


@app.get("/api/health")
async def health(check: int = 0):
    out = {"groq": settings.groq_enabled, "frontier": settings.frontier_enabled,
           "frontier_model": settings.frontier_model, "llm1_model": settings.llm1_model,
           "llm3_model": settings.llm3_model, "mode": settings.mode,
           "retriever": get_index().emb.kind if get_index().emb else None}
    if check:
        # Deployment diagnostics. Never returns the key itself.
        import os
        import httpx
        raw = os.getenv("GROQ_API_KEY")
        key = settings.groq_api_key
        out["key_present"] = bool(raw)
        out["key_looks_valid"] = key.startswith("gsk_") and len(key) > 40 and not any(c in key for c in "\"' ")
        out["key_has_quotes_or_spaces"] = bool(raw) and (raw != raw.strip() or raw.strip()[:1] in "\"'")
        if key:
            try:
                async with httpx.AsyncClient(timeout=8) as c:
                    r = await c.get("https://api.groq.com/openai/v1/models",
                                    headers={"Authorization": f"Bearer {key}"})
                ids = {m["id"] for m in r.json().get("data", [])} if r.status_code == 200 else set()
                out["groq_check"] = "ok" if r.status_code == 200 else f"HTTP {r.status_code}"
                out["models_available"] = {m: m in ids for m in
                                           (settings.llm1_model, settings.frontier_model, settings.llm3_model)}
            except Exception as e:  # noqa: BLE001
                out["groq_check"] = f"error: {type(e).__name__}"
        else:
            out["groq_check"] = "no key in this deployment's environment"
    return out


@app.get("/api/stats")
async def stats():
    from .pipeline import STATS
    b = STATS["baseline"]
    return {**STATS, "saved_pct": round(100 * (1 - STATS["used"] / b), 1) if b else 0.0,
            "llm1_model": settings.llm1_model, "frontier_model": settings.frontier_model,
            "llm3_model": settings.llm3_model, "mode": settings.mode}


@app.get("/api/demo-script")
async def demo_script():
    from .scenarios import DEMO_SCRIPT
    return DEMO_SCRIPT


@app.get("/api/orders/sample")
async def orders_sample():
    return sample_orders()


@app.get("/deck", include_in_schema=False)
@app.get("/deck/", include_in_schema=False)
async def deck_redirect():
    """The slide deck was merged into the architecture page; keep old links working."""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/architecture.html", status_code=301)


app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import os

    import uvicorn
    uvicorn.run("backend.app:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")))

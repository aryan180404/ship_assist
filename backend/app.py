"""FastAPI app: API routes first, then /deck, then the chat UI at /."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import DECK_DIR, FRONTEND_DIR, settings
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


class ResetIn(BaseModel):
    session_id: str


@app.post("/api/chat")
async def chat(body: ChatIn):
    return await handle(body.session_id, body.message, explore=body.explore)


@app.post("/api/reset")
async def reset(body: ResetIn):
    reset_session(body.session_id)
    return {"ok": True}


@app.get("/api/health")
async def health():
    return {"groq": settings.groq_enabled, "frontier": settings.frontier_enabled,
            "frontier_model": settings.frontier_model, "llm1_model": settings.llm1_model,
            "llm3_model": settings.llm3_model, "mode": settings.mode,
            "retriever": get_index().emb.kind if get_index().emb else None}


@app.get("/api/stats")
async def stats():
    from .pipeline import STATS
    b = STATS["baseline"]
    return {**STATS, "saved_pct": round(100 * (1 - STATS["used"] / b), 1) if b else 0.0,
            "llm1_model": settings.llm1_model, "frontier_model": settings.frontier_model,
            "llm3_model": settings.llm3_model, "mode": settings.mode}


@app.get("/api/orders/sample")
async def orders_sample():
    return sample_orders()


@app.get("/deck", include_in_schema=False)
async def deck_redirect():
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/deck/")


if DECK_DIR.exists():
    app.mount("/deck", StaticFiles(directory=DECK_DIR, html=True), name="deck")
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")


if __name__ == "__main__":
    import os

    import uvicorn
    uvicorn.run("backend.app:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")))

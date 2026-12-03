"""Vercel entrypoint: Vercel's FastAPI preset looks for `app` in a root-level app.py."""
from backend.app import app  # noqa: F401

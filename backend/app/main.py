from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .store import SQLiteStore

ROOT_DIR = Path(__file__).resolve().parents[2]
WEB_DIR = ROOT_DIR / "web"

STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "sqlite").lower()
SQLITE_PATH = os.getenv("SQLITE_PATH", str(ROOT_DIR / "data" / "bolo_hisaab.db"))

store = SQLiteStore(SQLITE_PATH)

app = FastAPI(title="Bolo Hisaab", version="0.1.0")


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "storage_backend": STORAGE_BACKEND,
        "wispr_configured": bool(os.getenv("WISPR_API_KEY", "").strip()),
        "llm_configured": bool(
            os.getenv("LLM_API_KEY", "").strip()
            or os.getenv("LLM_BASE_URL", "").strip()
        ),
    }


@app.get("/api/staff")
def list_staff() -> list[dict]:
    return [s.model_dump() for s in store.list_staff()]


@app.get("/api/ledger")
def list_ledger() -> dict:
    return store.export_snapshot().model_dump()


app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(WEB_DIR / "index.html"))


@app.get("/manifest.json")
def manifest() -> FileResponse:
    return FileResponse(str(WEB_DIR / "manifest.json"))

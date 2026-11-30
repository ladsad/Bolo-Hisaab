from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .dialog import process_turn
from .llm import is_llm_configured
from .models import LedgerRequest, LedgerSnapshot, TurnRequest, TurnResponse
from .payroll import compute_salary_breakdown
from .speech_proxy import is_wispr_configured, transcribe_via_wispr
from .store import ClientStore, SQLiteStore, Store

BASE_DIR = Path(__file__).resolve().parents[2]
WEB_DIR = BASE_DIR / "web"

app = FastAPI(
    title="Bolo Hisaab",
    description="Voice-first salary, leave, and advance tracker for Indian households and small shops.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_frontend_assets(request: Request, call_next):
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def _storage_mode() -> str:
    return os.getenv("STORAGE_BACKEND", "sqlite").strip().lower()


def _get_sqlite_store() -> SQLiteStore:
    db_path = os.getenv("SQLITE_PATH", str(BASE_DIR / "data" / "bolo_hisaab.db"))
    return SQLiteStore(db_path)


def _resolve_store(ledger_snapshot: Optional[LedgerSnapshot] = None) -> tuple[Store, bool]:
    """Return (store, is_client_mode). Supports SQLite for Docker and browser ledger for Vercel."""
    if _storage_mode() == "client" or ledger_snapshot is not None:
        return ClientStore(ledger_snapshot), True
    return _get_sqlite_store(), False


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "app": "Bolo Hisaab",
        "storage": _storage_mode(),
        "wispr_configured": is_wispr_configured(),
        "llm_configured": is_llm_configured(),
    }


@app.get("/api/staff")
def get_staff() -> dict:
    store, _ = _resolve_store()
    return {"staff": [s.model_dump() for s in store.list_staff()]}


@app.get("/api/ledger")
def get_ledger(month: Optional[str] = Query(default=None, description="YYYY-MM")) -> dict:
    store, _ = _resolve_store()
    return _ledger_payload(store, month)


@app.post("/api/ledger")
def post_ledger(payload: LedgerRequest) -> dict:
    store, is_client = _resolve_store(payload.ledger)
    result = _ledger_payload(store, payload.month)
    if is_client:
        result["ledger"] = store.export_snapshot().model_dump()
    return result


def _ledger_payload(store: Store, month: Optional[str]) -> dict:
    target_month = month or date.today().strftime("%Y-%m")
    staff = store.list_staff()
    entries = store.list_entries(include_undone=True)
    active_entries = [e for e in entries if not e.undone]
    breakdowns = [compute_salary_breakdown(s, active_entries, target_month).model_dump() for s in staff]
    return {
        "month": target_month,
        "staff": [s.model_dump() for s in staff],
        "entries": [e.model_dump() for e in reversed(entries)],
        "breakdowns": breakdowns,
    }


@app.post("/api/turn", response_model=TurnResponse)
def post_turn(req: TurnRequest) -> TurnResponse:
    store, is_client = _resolve_store(req.ledger)
    response = process_turn(req, store)
    if is_client:
        response.ledger = store.export_snapshot()
    return response


@app.post("/api/reset")
def post_reset() -> dict:
    store, is_client = _resolve_store()
    store.reset_demo()
    payload: dict = {"status": "reset", "staff": [s.model_dump() for s in store.list_staff()]}
    if is_client:
        payload["ledger"] = store.export_snapshot().model_dump()
    return payload


@app.post("/api/transcribe")
async def post_transcribe(file: UploadFile = File(...)) -> JSONResponse:
    if not is_wispr_configured():
        return JSONResponse(
            status_code=503,
            content={
                "configured": False,
                "message": "Wispr API key not set — using browser Web Speech API.",
            },
        )
    audio_bytes = await file.read()
    try:
        result = await transcribe_via_wispr(audio_bytes, file.content_type or "audio/webm")
        return JSONResponse(status_code=200, content=result)
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={"configured": True, "message": f"Wispr request failed: {exc}"},
        )


if WEB_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(str(WEB_DIR / "index.html"))

    @app.get("/manifest.json")
    def manifest() -> FileResponse:
        return FileResponse(str(WEB_DIR / "manifest.json"))

    @app.get("/sw.js")
    def service_worker() -> FileResponse:
        return FileResponse(
            str(WEB_DIR / "sw.js"),
            media_type="application/javascript",
            headers={"Cache-Control": "no-cache"},
        )

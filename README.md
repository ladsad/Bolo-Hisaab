# Bolo Hisaab

Voice-first leave and advance tracker for Indian households and small shops (Team Ek Awaaz — Scaler x Wispr Flow: Build for Bharat, Round 2).

## Quick Start (Zero Keys Required)

```bash
docker compose up --build
```

Open `http://localhost:8000` in Chrome or Safari and allow microphone access.

- No `.env` file or API keys are required to run.
- Optional integrations (`WISPR_API_KEY`, `LLM_API_KEY` / `LLM_BASE_URL`) are documented in `.env.example` and default to off.

## Local Development

```bash
pip install -r requirements.txt
uvicorn backend.app.main:app --reload --port 8000
pytest
```

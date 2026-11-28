# Bolo Hisaab (बोलो हिसाब)

Voice-first salary, leave, and advance tracker for Indian households and small shops.  
Built for **India Runs on Voice (Scaler × Wispr Flow)** — Theme: *Livelihoods and small business* (Team Ek Awaaz, solo).

## Quick Start (Zero Keys Required)

```bash
docker compose up --build
```

Open **http://localhost:8000** in Chrome or Safari.

No `.env` file or API keys are required. Out of the box, Bolo Hisaab runs end-to-end using:
- **Speech in:** Browser Web Speech API (`hi-IN` & `en-IN`) + typed input + 2-failure touch keypad + one-tap sample chips
- **Understanding:** Deterministic Python normalizer (Devanagari → Roman + Hinglish/Marathi) & rule-based parser for Indian number words, tense-aware dates, fuzzy/phonetic names, and multi-entry utterances
- **Speech out:** Browser SpeechSynthesis (`hi-IN`, `mr-IN`, `en-IN`) with always-visible text cards
- **Storage:** SQLite on a Docker volume (plus a stateless browser-ledger adapter for serverless deployments)

## Optional Keys (`.env.example`)

All external integrations are strictly optional and disabled when unset:
- `WISPR_API_KEY` / `WISPR_API_URL` — enables server-side `POST /api/transcribe` via Wispr (returns `"Wispr API key not set"` when unset)
- `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` — enables an OpenAI-compatible extraction fallback for low-confidence parses (hosted API or local Ollama/llama.cpp); arithmetic and read-back confirmation always stay deterministic in Python

## Core Voice Flows

Preloaded demo staff: **Ramesh** (Driver, ₹24,000), **Sunita** (Cook, ₹8,000), **Sunil** (Helper, ₹10,000).

- **Full-day / half-day leave:** `"Ramesh ne kal chhutti li"`, `"रमेश ने कल छुट्टी ली"`, `"Sunil aadhe din ki chhutti"`
- **Advances & Indian number idioms:** `"Sunita ko dhai hazaar advance diya"` (₹2,500), `"dedh sau"` (₹150), `"sawa do sau"` (₹225), `"paune teen sau"` (₹275)
- **Read-back & field-only correction:** Nothing saves before `"Haan"` / `"Sahi hai"`. Saying `"Nahi"` asks what changed and patches only that field.
- **Guardrails & failure recovery:**
  - Ambiguous names (`"Suni ne kal chhutti li"` → `"Sunita ya Sunil?"`)
  - Unknown staff (`"Mohan ne kal chhutti li"` → offers to add new staff)
  - Missing fields (`"Sunita ko advance diya"` → asks only `"Kitne rupaye?"`)
  - Large advances (>₹5,000 or >50% of monthly salary) require a second confirmation
  - Two silence/noise failures reveal large touch buttons + typed backup
- **Worker’s Phone Preview:** WhatsApp-style voice note generated in **Hindi, Marathi, and English** with audio playback and simulated Send.
- **Undo & spoken queries:** `"Last wala hata do"`, `"Ramesh ka hisaab bata"`, `"Kis par advance baaki hai?"`, and multi-entry commands (`"Ramesh ne kal chhutti li aur Sunita ko 1000 advance diya"`).

## Architecture

```
web/ (HTML + CSS + ES Modules — zero build step)
  └─ POST /api/turn ──► FastAPI (backend/app/main.py)
                          ├─ dialog.py      (stateless turn state machine)
                          ├─ parser/        (Devanagari→Roman, Indian numbers, tense-aware dates, phonetic names)
                          ├─ payroll.py     (pure functions: daily rate, deductions, multi-month advance carry-over)
                          ├─ messages.py    (Hindi / Marathi / English worker voice-note templates)
                          ├─ store/         (Store protocol: SQLiteStore + ClientStore parity)
                          ├─ speech_proxy.py (optional Wispr STT proxy)
                          └─ llm.py          (optional OpenAI-compatible extraction fallback)
```

## Run Tests Locally

```bash
python -m venv .venv
.venv/Scripts/activate   # or source .venv/bin/activate
pip install -r requirements.txt
pytest -v
```

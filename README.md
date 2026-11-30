# Bolo Hisaab (बोलो हिसाब)

[![CI](https://github.com/ladsad/Bolo-Hisaab/actions/workflows/ci.yml/badge.svg)](https://github.com/ladsad/Bolo-Hisaab/actions/workflows/ci.yml)
![Tests](https://img.shields.io/badge/Tests-94%2F94%20Passing%20(85%25%20cov)-0f5132)
![Zero Keys](https://img.shields.io/badge/Zero%20Keys%20Required-100%25%20Local%20Core-0f5132)
![Parser Benchmark](https://img.shields.io/badge/Parser%20Benchmark-64%2F64%20(100.0%25)-0f5132)

Voice-first salary, leave, and advance tracker for Indian households and small shops.  
Built for **India Runs on Voice (Scaler × Wispr Flow)** — Theme: *Livelihoods and small business* (**Team Ek Awaaz**, solo).

> Deep technical details: see [ARCHITECTURE.md](./ARCHITECTURE.md) and [CHANGELOG.md](./CHANGELOG.md).

---

## Quick Start (Zero Keys Required)

```bash
git clone https://github.com/ladsad/Bolo-Hisaab.git
cd Bolo-Hisaab
docker compose up --build
```

Open **http://localhost:8000** in Chrome or Safari.

No `.env` file and no secret API keys are required. The container starts directly in zero-key mode on port `8000` with SQLite persistence on a Docker volume and 3 preloaded demo staff (**Ramesh** — Driver ₹24,000, **Sunita** — Cook ₹8,000, **Sunil** — Helper ₹10,000).

---

## Zero-Key vs Optional-Key Capabilities

| Capability | Zero Keys (Default Out-of-the-Box) | Optional Key Configured (`.env`) |
| --- | --- | --- |
| **Voice Input (STT)** | Browser Web Speech API (`hi-IN` & `en-IN`) + typed input + 2-failure touch keypad + sample chips | `WISPR_API_KEY` enables server-side `POST /api/transcribe` Wispr proxy (returns HTTP `503` `"Wispr API key not set"` when unset) |
| **NLU / Parsing** | Deterministic Python Devanagari→Roman normalizer + rule-based parser (Indian number idioms, tense-aware dates, phonetic/fuzzy names, multi-entry splitting) | `LLM_API_KEY` or local `LLM_BASE_URL` (Ollama / llama.cpp) enables extraction-only fallback for unrecognized phrasing; arithmetic & read-back confirmation stay deterministic |
| **Voice Output (TTS)** | Browser `SpeechSynthesis` (`hi-IN`, `mr-IN`, `pa-IN`, `en-IN`) + always-visible text cards | Same (no external TTS key needed) |
| **Storage** | SQLite (`STORAGE_BACKEND=sqlite`) or browser-held JSON ledger (`STORAGE_BACKEND=client`) | Same |

---

## Core Voice Flows

- **Full-day & half-day leave:** `"Ramesh ne kal chhutti li"`, `"रमेश ने कल छुट्टी ली"`, `"Sunil aadhe din ki chhutti"`
- **Advances & Indian number idioms:** `"Sunita ko dhai hazaar advance diya"` (₹2,500), `"dedh sau"` (₹150), `"sawa do sau"` (₹225), `"paune teen sau"` (₹275), `"सबा दो सौ"` (₹225), `"५०००"` (₹5,000)
- **Marathi & Devanagari loanwords:** `"सुनीता ने काळ सुट्टी घेतली"`, `"सुनीता उद्या सुट्टी घेणार"`, `"रमेश का हाफ डे कल"`, `"रमेश चा पगार किती बाकी"`
- **Read-back & single-field correction:** Nothing saves before `"Haan"` / `"Sahi hai"`. Saying `"Nahi"` or `"Nahi, 1500 tha"` patches only the changed field.
- **Guardrails & failure recovery:**
  - Ambiguous names (`"Suni ne kal chhutti li"` → `"Sunita ya Sunil?"`)
  - Unknown staff (`"Mohan ne kal chhutti li"` → offers to add new staff + asks monthly salary)
  - Missing fields (`"Sunita ko advance diya"` → asks only `"Kitne rupaye?"`)
  - Large advances (>₹5,000 or >50% of monthly salary) require a second spoken confirmation
  - Duplicate same-day leave prevention refuses double-deducting the same worker on the same date until undone
  - Two silence/noise failures automatically reveal the large touch keypad
  - Mobile bottom-nav (`Bolo`, `Likho`, `Hisaab`) with a `< Month >` stepper (`Pichla Baaki` / `Agle Mahine Baaki` multi-month carry-forward view), configurable Default Screen (`Bolo` vs `Likho`), and 2-step safe demo reset inside `Demo / Developer Info`
- **Worker’s Phone Preview:** WhatsApp-style voice note generated in **Hindi, Marathi, Punjabi, and English** with audio playback and simulated Send.
- **Undo & spoken queries:** `"Last wala hata do"`, `"Ramesh ka hisaab bata"`, `"Kis par advance baaki hai?"`, and 2-in-1 commands (`"Ramesh ne kal chhutti li aur Sunita ko 1000 advance diya"`).

---

## Measured Parser Benchmark (`backend/tests/cases.yaml`)

Measured via `python scripts/eval_parser.py` (rule-based parser, zero LLM keys):

| Category | Passed | Total | Accuracy |
| --- | ---: | ---: | ---: |
| `advance_numbers` | 17 | 17 | 100.0% |
| `asr_hinglish_devanagari` | 9 | 9 | 100.0% |
| `full_leave` | 13 | 13 | 100.0% |
| `half_leave` | 3 | 3 | 100.0% |
| `marathi_mixed` | 6 | 6 | 100.0% |
| `multi_entry` | 3 | 3 | 100.0% |
| `names` | 5 | 5 | 100.0% |
| `noise` | 2 | 2 | 100.0% |
| `undo_summary` | 6 | 6 | 100.0% |
| **Total** | **64** | **64** | **100.0%** |

---

## Architecture Overview

```mermaid
flowchart LR
    Browser["Mobile Web UI (web/)<br/>Web Speech API + SpeechSynthesis + Typed/Touch Fallback"]
    API["FastAPI Service (backend/app/main.py)<br/>POST /api/turn · GET/POST /api/ledger · /api/health · /api/transcribe"]
    Dialog["Dialog State Machine (dialog.py)<br/>8 stateless turn states"]
    Parser["Rule Parser (parser/)<br/>normalize · numbers · dates · names · intents"]
    Payroll["Pure Payroll Engine (payroll.py)<br/>Daily rate & multi-month carry-forward"]
    Msgs["Worker Voice Notes (messages.py)<br/>Hindi · Marathi · Punjabi · English"]
    Store["Store Protocol (store/)<br/>SQLiteStore (Docker) · ClientStore (Stateless)"]
    Opt["Optional Zero-Key-Safe Adapters<br/>speech_proxy.py (Wispr) · llm.py (Extraction)"]

    Browser <-->|"JSON Turn / Ledger"| API
    API --> Dialog
    Dialog --> Parser
    Dialog --> Payroll
    Dialog --> Msgs
    Dialog --> Store
    Dialog -.->|"Only if configured"| Opt
    API -.->|"503 if unset"| Opt
```

---

## Run Locally & Verify

```bash
python -m venv .venv
.venv/Scripts/activate   # Windows (or: source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt

# Start live app on http://localhost:8000
uvicorn backend.app.main:app --reload --port 8000

# Run full test suite (94/94 passing, 85% backend coverage), parser benchmark (64/64 = 100.0%), and zero-key HTTP smoke test
pytest -v
python scripts/eval_parser.py
python scripts/smoke_test.py http://localhost:8000
```

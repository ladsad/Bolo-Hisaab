# Bolo Hisaab — System Architecture

> Technical reference for **Bolo Hisaab (`बोलो हिसाब`)** — Team Ek Awaaz (*India Runs on Voice*, Scaler × Wispr Flow).

---

## 1. System Diagram

```
+-------------------------------------------------------------------+
| Mobile Web Client (web/index.html, style.css, web/js/*.js)        |
| - 3-tab bottom nav (Bolo / Likho / Hisaab) + month stepper +       |
|   configurable Default Screen (Bolo / Likho) + 2-step safe reset  |
| - Web Speech API (hi-IN / en-IN, 2.8s silence auto-stop)          |
| - Typed input + 2-failure Touch Pad + Sample spoken chips         |
| - Collapsible Voice Debug drawer (Raw / Normalized / State / Src) |
| - Browser SpeechSynthesis (hi-IN / mr-IN / pa-IN / en-IN)         |
+-----------------------------+-------------------------------------+
                              | HTTPS / HTTP JSON
                              v
+-------------------------------------------------------------------+
| FastAPI Application (backend/app/main.py)                         |
| - GET / (Web UI)   - GET /api/health   - GET /api/staff           |
| - GET/POST /api/ledger   - POST /api/turn   - POST /api/reset     |
| - POST /api/transcribe (optional Wispr proxy; 503 if key unset)   |
+------+--------------------+--------------------+------------------+
       |                    |                    |
       v                    v                    v
+--------------+   +-----------------+   +--------------------------+
| dialog.py    |   | payroll.py      |   | store/                   |
| 8-state turn |   | Daily rate &    |   | Store ABC                |
| state machine|   | multi-month     |   | - SQLiteStore (Docker)   |
+------+-------+   | advance carry-  |   | - ClientStore (stateless |
       |           | forward engine  |   |   browser localStorage)  |
       v           +-----------------+   +--------------------------+
+--------------+            |
| parser/      |            v
| - normalize  |   +-----------------+   +--------------------------+
| - numbers    |   | messages.py     |   | Optional Adapters        |
| - dates      |   | Worker voice    |   | - speech_proxy.py (Wispr)|
| - names      |   | hi/mr/pa/en     |   | - llm.py (extraction-    |
| - intents    |   +-----------------+   |   only fallback, off by  |
+--------------+                         |   default)               |
                                         +--------------------------+
```

---

## 2. API Contract

### `GET /` & `GET /manifest.json`
- Serves `web/index.html` and PWA `web/manifest.json`; static assets mounted at `/static`.

### `GET /api/health`
Returns zero-key readiness and active storage backend:
```json
{
  "status": "ok",
  "app": "Bolo Hisaab",
  "storage": "sqlite",
  "wispr_configured": false,
  "llm_configured": false
}
```

### `GET /api/staff`
Returns active staff records: `{"staff": [StaffMember, ...]}`.

### `GET /api/ledger?month=YYYY-MM` & `POST /api/ledger`
- `GET /api/ledger` reads from `SQLiteStore` (or empty `ClientStore` if `STORAGE_BACKEND=client`).
- `POST /api/ledger` accepts `LedgerRequest`:
  ```json
  {
    "month": "2026-11",
    "ledger": { "staff": [...], "entries": [...] }
  }
  ```
  When `STORAGE_BACKEND=client` or `ledger` is supplied, hydrates `ClientStore` and returns `{month, staff, entries, breakdowns, ledger}` (entries ordered newest-first for display).

### `POST /api/turn`
Stateless single-turn endpoint.

**Request (`TurnRequest`):**
```json
{
  "utterance": "रमेश ने कल छुट्टी ली",
  "source": "voice",
  "today": "2026-11-28",
  "pending": null,
  "ledger": null
}
```
- `source`: `"voice" | "typed" | "chip"`
- `today`: Client local ISO date (`YYYY-MM-DD`) so date resolution matches the user's timezone and stays deterministic in tests.
- `pending`: Client-held `PendingContext` returned by the previous turn (or `null`).
- `ledger`: Optional `LedgerSnapshot` used in `client` storage mode.

**Response (`TurnResponse`):**
```json
{
  "reply_text": "Ramesh, poore din ki chhutti, kal 27 November (₹800 katenge). Sahi hai?",
  "reply_lang": "hi-IN",
  "state": "confirm",
  "pending": { "state": "confirm", "entries": [...], "active_index": 0, "noise_count": 0 },
  "card": { "type": "confirm", "items": [...] },
  "saved_entries": [],
  "worker_messages": [],
  "show_fallback_controls": false,
  "parse_source": "rules",
  "normalized_text": "ramesh ne kal chhutti li",
  "ledger": null
}
```

### `POST /api/reset`
Resets the ledger to the 3 preloaded demo staff (`Ramesh` ₹24,000, `Sunita` ₹8,000, `Sunil` ₹10,000) with zero entries. Returns `{"status": "reset", "staff": [...]}` (plus `"ledger"` in `client` mode).

### `POST /api/transcribe`
Optional Wispr Flow STT proxy (`file: UploadFile`).
- When `WISPR_API_KEY` is unset or a `your-*` placeholder: returns **HTTP `503`** with `{"configured": false, "message": "Wispr API key not set — using browser Web Speech API."}`.
- When configured: forwards audio to `WISPR_API_URL` and returns HTTP `200` `{"configured": true, "transcript": "...", "provider": "wispr"}` (or HTTP `502` if upstream fails).

---

## 3. Dialog State Machine (`backend/app/dialog.py`)

Nothing is persisted to the ledger before explicit user confirmation.

| Current State | Trigger / Input | Next State | Action & Output |
| --- | --- | --- | --- |
| `idle` | Empty / filler noise (`is_noise`) | `idle` | Increment `noise_count`; if `>= 2`, set `show_fallback_controls = true` |
| `idle` | Entry utterance (1 or more clauses) | `disambiguate_name` / `confirm_add_staff` / `ask_field` / `confirm` | `_advance_draft_pipeline` inspects drafts sequentially for missing or ambiguous fields |
| `idle` | Summary / question (`"Ramesh ka hisaab bata"`, `"Kis par advance baaki hai?"`) | `idle` | Skips confirmation; returns `summary_single` or `summary_all` card |
| `idle` | Undo (`"Last wala hata do"`) | `confirm_undo` (or `idle` if empty) | Reads back last active entry and asks confirmation |
| `idle` | Explicit add staff (`"naya staff ..."`) | `confirm_add_staff` | Prompts to confirm adding new staff member |
| `disambiguate_name` | Staff name (`"Sunita"`) | Next missing step or `confirm` | Resolves `ambiguous_candidates` on `entries[active_index]` |
| `disambiguate_name` | `"Nahi"` / `"Cancel"` | `idle` | Cancels pending draft |
| `ask_field` | Missing `staff`, `entry_type`, `amount`, or `monthly_salary` | Next missing step / `confirm` / `idle` | Patches only the requested field on `entries[active_index]` |
| `confirm` | `"Haan"` / `"Sahi hai"` (standard entry) | `idle` | Commits all drafts, recomputes breakdowns, builds `hi`/`mr`/`pa`/`en` worker voice notes |
| `confirm` | `"Haan"` (advance `> ₹5,000` or `> 50%` monthly salary) | `confirm_large_advance` | Requires second spoken confirmation before saving |
| `confirm` | `"Nahi, 1500 tha"` / `"Nahi, parso"` / `"Nahi, aadha din"` | `confirm` | Applies inline single-field correction and re-reads back |
| `confirm` | `"Nahi"` (without inline fix) | `correct_field` | Prompts `"Kya galat hai?"` |
| `confirm` | `"Cancel"` | `idle` | Discards pending drafts |
| `confirm_large_advance` | `"Haan"` / `"Nahi"` | `idle` | Commits on `"Haan"`; cancels on `"Nahi"` |
| `correct_field` | Corrected name / date / amount / leave type | `confirm` | Patches target draft (matching staff name in multi-entry batches) and re-reads back |
| `confirm_undo` | `"Haan"` / `"Nahi"` | `idle` | Soft-marks `undone = True`, updates breakdown & undo worker notice on `"Haan"` |
| `confirm_add_staff` | `"Haan"` | `ask_field` (`monthly_salary`) or `confirm` | Creates staff member (`store.add_staff`) once salary >= ₹500 is known, then resumes draft |

---

## 4. Parser Specification (`backend/app/parser/`)

1. **Normalization (`normalize.py`):**
   - NFKC Unicode normalization + Devanagari digit mapping (`०-९` → `0-9`).
   - Deterministic Devanagari→Roman transliteration with Hindi word-final schwa deletion (`रमेश` → `ramesh`, `पगार` → `pagar`).
   - Short-vowel number alignment (`तीन`/`tin`→`teen`, `बीस`/`bis`→`bees`, `छह`/`chhah`→`chhe`), ASR mishearings (`छोटी`→`chhutti`, `अडवांस`→`advance`, `सबा`→`sawa`, `पौना`→`paune`, `डेड`→`dedh`, `डाई`→`dhai`), Devanagari English loanwords (`हाफ डे`→`half day`, `फुल डे`→`full day`, `कैंसिल`→`cancel`, `कन्फर्म`→`confirm`), and Marathi terms (`काळ`→`kal`, `उद्या`→`tomorrow`, `परवा`→`parso`, `सुट्टी`→`chhutti`, `अर्धा दिवस`→`aadha din`, `पगार`→`salary`).
2. **Indian Numbers (`numbers.py`):**
   - Strips explicit calendar dates and day counts (`2 din`) before extracting currency amounts.
   - Supports shorthand (`2.5k`), digits (`₹6,000`), compound words (`ek hazaar paanch sau`), bare multipliers (`hazaar` → `1000`), and Indian fractional idioms (`dedh` = `1.5×`, `dhai` = `2.5×`, `sawa` = `+0.25`, `sadhe` = `+0.5`, `paune` = `-0.25`, e.g., `paune teen sau` = `275`).
3. **Tense-Aware Dates (`dates.py`):**
   - Resolves ISO dates, explicit `DD Month` / `DD tareekh`, English relative words, weekdays (`somvar`..`ravivar`), and tense-sensitive `kal` (`±1d`) & `parso` (`±2d`) using Hindi/Marathi/English past vs future verb cues. Defaults to `today` with `date_inferred_today = True` when no date is spoken.
4. **Phonetic & Ambiguous Name Matching (`names.py`):**
   - Exact word-boundary match scores `1.0`.
   - Otherwise scores non-stopword tokens against staff using `0.5 × SequenceMatcher(raw) + 0.5 × SequenceMatcher(phonetic_key)` (+ `0.10` prefix boost capped at `0.92` for lengths `>= 4`).
   - Match threshold `>= 0.70`; triggers `ambiguous` when runner-up is `>= 0.68`, within `0.12` of top score, and `top_score < 0.96` (e.g., `"Suni"` / `"Sunit"` → `["Sunita", "Sunil"]`).
   - Falls back to unique role (`"driver"` → `Ramesh`, confidence `0.88`) or extracts `unknown_name` from Hindi/Marathi postpositions (`ne|ko|ka|ki|ke|ji|la|cha|chi|che`).
5. **Multi-Entry & Intent Classification (`intents.py`):**
   - Splits on `aur` / `and` / `aani` / `;` / `,` only when at least 2 segments represent independent entry actions.
   - Guards summary questions (`"Ramesh ko kitna dena hai?"`, `"रमेश चा पगार किती बाकी"`) ahead of advance action verbs.

---

## 5. Payroll & Advance Carry-Forward (`backend/app/payroll.py`)

- **Daily rate:** `daily_rate = monthly_salary / days_in_month(year, month)`
- **Leave deduction:** `round(total_leave_days * daily_rate)` where `full_leave = 1.0` day and `half_leave = 0.5` day.
- **Large advance guardrail:** `amount > 5000` or `amount > (monthly_salary / 2.0)`.
- **Multi-month advance carry-forward:** Iterates month-by-month from the earliest active entry through `target_month`:
  - `total_outstanding = opening_balance + month_advances`
  - `payable_after_leave = max(0, monthly_salary - leave_deduction)`
  - `advance_recovery = min(total_outstanding, advance_recovery_monthly, payable_after_leave)`
  - `advance_carry_forward = max(0, total_outstanding - advance_recovery)`
  - `net_payable = max(0, payable_after_leave - advance_recovery)`

**Worked Examples (November 2026 — 30 days):**
1. **Ramesh** (Driver, ₹24,000/month, recovery cap ₹1,000/month):
   - Daily rate = `24,000 / 30 = ₹800`; half day = `₹400`.
   - 2 full-day leaves = `₹1,600` deduction → `₹22,400` payable after leave.
   - With `₹2,500` advance: `₹1,000` recovered in November, `₹1,500` carried forward to December → **`₹21,400` net payable**.
2. **Sunita** (Cook, ₹8,000/month, recovery cap ₹1,000/month):
   - ₹2,500 advance in November → `₹1,000` recovered, `₹1,500` carried forward → **`₹7,000` net payable** in Nov; if no new advances in Dec, `₹1,000` recovered (`₹500` carried to Jan); remaining `₹500` cleared in Jan.

---

## 6. Failure-Handling Matrix

| Failure Mode | System Behavior |
| --- | --- |
| Empty / filler / unclear audio | Returns `"Awaaz saaf nahi aayi, dobara boliye."`; after 2 consecutive failures (`noise_count >= 2`), sets `show_fallback_controls = true` to reveal large touch keypad + typed fallback |
| Missing amount / staff / entry type | Enters `ask_field` and asks only for the missing field (`"Sunita ko kitne rupaye advance diya?"`) |
| Ambiguous staff (`Sunita` vs `Sunil`) | Enters `disambiguate_name` (`"Naam saaf nahi hua — Sunita ya Sunil?"`) and accepts a one-word reply |
| Unknown staff name | Enters `confirm_add_staff` (`"Mohan staff list mein nahi hai. Naya staff jodna hai?"`) and prompts for monthly salary |
| Large advance (`> ₹5,000` or `> 50%` pay) | Enters `confirm_large_advance` requiring a second explicit `"Haan"` |
| Mistake caught at read-back | `"Nahi"` enters `correct_field`; `"Nahi, 1500 tha"` patches inline without restarting |
| Mistake after saving | `"Last wala hata do"` enters `confirm_undo`; `"Haan"` soft-undoes entry and recalculates payroll |
| Duplicate same-day leave | Detects existing active leave for the same staff + date (`_find_duplicate_leave`) and returns a `duplicate_leave` warning card without double-deducting |
| Missing `WISPR_API_KEY` / `LLM_API_KEY` | App boots normally; `/api/transcribe` returns HTTP `503` `"key not set"`; core uses Browser Web Speech + deterministic Python rules |

---

## 7. Dependencies & Fallback Strategy

| Layer | Primary (Zero-Key) | Optional Enhanced Path | Outage / Cost Fallback |
| --- | --- | --- | --- |
| **Speech-to-Text** | Browser Web Speech API (`hi-IN`, `en-IN`) | Wispr Flow API proxy (`POST /api/transcribe`) | Typed input box, sample command chips, 2-failure touch keypad |
| **NLU / Parsing** | Deterministic Python rule parser (`64/64 = 100.0%` on `cases.yaml`) | OpenAI-compatible LLM (`LLM_API_KEY` or local Ollama `LLM_BASE_URL`) | Rule parser remains primary; LLM is skipped automatically if unset or failing |
| **Text-to-Speech** | Browser `SpeechSynthesis` (`hi-IN`, `mr-IN`, `pa-IN`, `en-IN`) | Same | Always-visible confirmation, breakdown, and WhatsApp text cards |
| **Persistence** | SQLite (`SQLiteStore`, Docker volume) | Browser-held JSON ledger (`ClientStore`, stateless browser-held) | Identical `Store` protocol and turn outputs in both modes |

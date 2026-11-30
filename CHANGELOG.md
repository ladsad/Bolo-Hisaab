# Changelog

All notable milestones for **Bolo Hisaab (`बोलो हिसाब`)** are documented here.

## [v1.2.0] — 2026-11-30

### Month Switcher, Configurable Landing Tab & Punjabi Worker Voice Notes
- Added a `< Month >` stepper (`#btn-month-prev` / `#btn-month-next`) in the `Hisaab` tab tracked via `appState.selectedMonth`, auto-syncing when `/api/turn` saves an entry in another month (e.g., `"kal"` on Dec 1 logging `2026-11-30`), and displaying `Pichla Baaki` (`opening_advance_balance`) alongside `Agle Mahine Baaki` (`advance_carry_forward`) to showcase multi-month carry-forward.
- Added a **Default Screen** selector (`Bolo (Voice)` vs `Likho (Quick Action)`) in `Hisaab` persisted in `localStorage` (`bolo_hisaab_default_tab_v1`).
- Added Punjabi (`pa` / `ਪੰਜਾਬੀ`, `pa-IN`) as the 4th worker voice-note language in `backend/app/models.py` and `backend/app/messages.py`, with `pa` → `hi` voice fallback in `web/js/tts.js` (**94/94 tests passing**, **84.88% backend coverage**).

## [v1.1.0] — 2026-11-29

### Shopkeeper Mobile UX, Bottom Nav & Duplicate Leave Guard (`dca70a1`, `b3084de`, `27c3605`)
- Redesigned mobile navigation into a fixed bottom thumb-zone bar (`Bolo` / `Likho` / `Hisaab`) with shopkeeper Hinglish *khata* terminology (`Mahine ki Pagar`, `Chhutti Katauti`, `Advance Katauti`, `Pichla Baaki`, `Dena Baaki`), red/green amount coding, explicit Quick Action selection, and a 2-step safe reset inside the `Demo / Developer Info` drawer (`27c3605`).
- Added duplicate same-day leave prevention (`_find_duplicate_leave`, `_duplicate_leave_response`, and `duplicate_leave` UI warning card) so the same worker is never double-deducted on the same date (**90/90 tests passing**, **85% backend coverage**) (`b3084de`).
- Simplified mobile layout into 3 tabs with a unified input bar and `2.8s` tap-to-toggle mic auto-stop polish (`dca70a1`).

## [v1.0.0] — 2026-11-28

### Milestone 6 — Verification & Public Documentation (`8e57fab`)
- Updated [README.md](./README.md) with zero-key `docker compose up --build` quickstart, zero-key vs optional-key table, Mermaid architecture diagram, and measured `cases.yaml` benchmark (**64/64 = 100.0%**).
- Added [ARCHITECTURE.md](./ARCHITECTURE.md) documenting the system diagram, HTTP API contract, 8-state dialog machine, parser specifications, payroll carry-forward formulas, failure matrix, and fallback strategy.
- Verified zero-key end-to-end HTTP smoke test (`scripts/smoke_test.py`) locally and in Docker CI.

### Milestone 5 — CI/CD Pipeline, Lint, Coverage Gate & Smoke Test (`9f77bec`)
- Added `pyproject.toml` (Ruff `line-length=110`, `E/F/I/W` rules; Pytest config).
- Added `scripts/smoke_test.py` (stdlib-only end-to-end verifier for `/api/health`, `/`, `/api/transcribe` 503, multi-turn leave/advance/undo, and `/api/reset`).
- Added `.github/workflows/ci.yml` with `lint-and-guardrails`, `test-and-eval` (`pytest --cov` >= 80% + `$GITHUB_STEP_SUMMARY` parser table), and `docker-zero-key-smoke`.
- Resolved all 41 Ruff findings and added `backend/tests/test_adapters.py` (**88/88 tests passing**, **84.87% backend coverage**).

### Milestone 4 — Mobile Voice UX Polish & Live ASR Debug Inspector (`6a83b2c`)
- Added `normalized_text` to `TurnResponse` so every turn exposes exact server normalization.
- Added collapsed-by-default **Voice Debug** drawer and greeting replay button (`#btn-replay-greeting`) to `web/index.html`.
- Hardened `web/js/tts.js`, `web/js/speech.js`, `web/js/ui.js`, and `web/js/app.js` for iOS Safari mic/TTS collision safety and graceful `NotAllowedError` handling.
- Updated `web/style.css` for >=48px touch targets and zero horizontal overflow at `375px` width.

### Milestone 3 — Parser & Real-ASR Edge-Case Hardening + Eval Script (`06ad73e`)
- Hardened `normalize.py`, `numbers.py`, `dates.py`, `names.py`, `intents.py`, and `dialog.py` for Devanagari short-vowel numbers, ASR mishearings (`छोटी`, `अडवांस`, `सबा`, `पौना`, `डेड`, `डाई`), Devanagari English loanwords (`हाफ डे`, `फुल डे`, `कैंसिल`, `कन्फर्म`), Marathi phrases (`काळ`, `उद्या`, `परवा`, `सुट्टी`, `अर्धा दिवस`, `पगार`, `किती बाकी`, `आणि`), and summary-vs-advance disambiguation.
- Expanded `backend/tests/cases.yaml` to **64 categorized utterances** and added `scripts/eval_parser.py` (**64/64 = 100.0%**).

### Milestone 2 — Client-Mode Ledger Parity & API Hardening (`3ea5f9a`)
- Added `LedgerRequest` and client snapshot hydration to `POST /api/ledger`.
- Wired `web/js/api.js` and `web/js/app.js` for full Staff & Ledger/Transcripts tab parity in `client` mode.
- Expanded `backend/tests/test_api.py` to test full turn/ledger/undo/reset parity across both `sqlite` and `client` modes.

### Milestone 1 — Repo Hygiene & Duplicate Test Cleanup (`866b366`)
- Updated `.gitignore` (`docs/`, `.coverage`), removed obsolete `web/js/mic_spike.js`, and consolidated duplicate store tests into `backend/tests/test_store.py`.

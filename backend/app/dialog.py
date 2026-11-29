from __future__ import annotations

from datetime import date
from typing import Optional

from .llm import extract_with_llm
from .messages import build_worker_message_bundle
from .models import (
    LedgerEntry,
    PendingContext,
    PendingEntryDraft,
    StaffMember,
    TurnRequest,
    TurnResponse,
    WorkerMessageBundle,
)
from .parser import (
    ParsedClause,
    detect_yes_no,
    extract_amount,
    extract_date,
    format_date_hi,
    match_staff,
    normalize_utterance,
    parse_utterance,
)
from .payroll import (
    compute_salary_breakdown,
    is_large_advance,
    leave_entry_deduction,
)
from .store import Store


def _parse_today(today_str: Optional[str]) -> date:
    if today_str:
        try:
            return date.fromisoformat(today_str)
        except ValueError:
            pass
    return date.today()


def _fmt_inr(amount: int) -> str:
    return f"₹{amount:,}"


def _entry_summary_hi(draft: PendingEntryDraft, staff: Optional[StaffMember], today: date) -> str:
    name = draft.staff_name or "Staff"
    d = date.fromisoformat(draft.entry_date) if draft.entry_date else today
    date_lbl = format_date_hi(d, today)
    if draft.date_inferred_today:
        date_lbl = f"{date_lbl} (aaj)"

    if draft.entry_type == "full_leave":
        est = leave_entry_deduction(staff.monthly_salary, "full_leave", d) if staff else 0
        return f"{name}, poore din ki chhutti, {date_lbl} ({_fmt_inr(est)} katenge)"
    if draft.entry_type == "half_leave":
        est = leave_entry_deduction(staff.monthly_salary, "half_leave", d) if staff else 0
        return f"{name}, aadhe din ki chhutti, {date_lbl} ({_fmt_inr(est)} katenge)"
    amt = draft.amount or 0
    return f"{name}, {_fmt_inr(amt)} advance, {date_lbl}"


def _build_confirm_card(drafts: list[PendingEntryDraft], store: Store, today: date) -> dict:
    items = []
    for dr in drafts:
        staff = store.get_staff(dr.staff_id) if dr.staff_id else None
        d = date.fromisoformat(dr.entry_date) if dr.entry_date else today
        est_amount = dr.amount or 0
        if dr.entry_type in ("full_leave", "half_leave") and staff:
            est_amount = leave_entry_deduction(staff.monthly_salary, dr.entry_type, d)
        items.append(
            {
                "staff_id": dr.staff_id,
                "staff_name": dr.staff_name,
                "entry_type": dr.entry_type,
                "entry_date": dr.entry_date,
                "date_label": format_date_hi(d, today),
                "date_inferred_today": dr.date_inferred_today,
                "amount": est_amount,
                "raw_transcript": dr.raw_transcript,
            }
        )
    return {"type": "confirm", "items": items}


def _advance_draft_pipeline(
    pending: PendingContext,
    store: Store,
    today: date,
    parse_source: str = "rules",
) -> TurnResponse:
    """Inspect pending drafts in order; ask for disambiguation / missing fields, or move to confirm."""
    staff_list = store.list_staff()
    staff_names_str = ", ".join(s.name for s in staff_list)

    for idx, draft in enumerate(pending.entries):
        pending.active_index = idx

        # 1. Ambiguous staff name -> ask one-word question ("Sunita ya Sunil?")
        if draft.ambiguous_candidates and not draft.staff_id:
            names = draft.ambiguous_candidates
            prompt = " ya ".join(names) + "?"
            pending.state = "disambiguate_name"
            pending.missing_field = "staff"
            return TurnResponse(
                reply_text=f"Naam saaf nahi hua — {prompt}",
                state="disambiguate_name",
                pending=pending,
                card={"type": "disambiguate", "options": names, "raw_transcript": draft.raw_transcript},
                parse_source=parse_source,
            )

        # 2. Unknown staff name -> offer to add new staff
        if draft.unknown_staff_name and not draft.staff_id:
            pending.state = "confirm_add_staff"
            pending.missing_field = "add_staff"
            return TurnResponse(
                reply_text=f"{draft.unknown_staff_name} staff list mein nahi hai. Naya staff jodna hai?",
                state="confirm_add_staff",
                pending=pending,
                card={
                    "type": "confirm_add_staff",
                    "unknown_name": draft.unknown_staff_name,
                    "raw_transcript": draft.raw_transcript,
                },
                parse_source=parse_source,
            )

        # 3. Missing staff completely
        if not draft.staff_id:
            pending.state = "ask_field"
            pending.missing_field = "staff"
            return TurnResponse(
                reply_text=f"Kis staff ke liye likhna hai? {staff_names_str}?",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "staff", "options": [s.name for s in staff_list]},
                parse_source=parse_source,
            )

        # 4. Missing action / entry_type
        if not draft.entry_type:
            pending.state = "ask_field"
            pending.missing_field = "entry_type"
            return TurnResponse(
                reply_text=(
                    f"{draft.staff_name} ke liye kya likhna hai — "
                    "poore din ki chhutti, aadhe din ki chhutti, ya advance?"
                ),
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "entry_type", "staff_name": draft.staff_name},
                parse_source=parse_source,
            )

        # 5. Advance missing amount -> ask only for amount
        if draft.entry_type == "advance" and (draft.amount is None or draft.amount <= 0):
            pending.state = "ask_field"
            pending.missing_field = "amount"
            return TurnResponse(
                reply_text=f"{draft.staff_name} ko kitne rupaye advance diya?",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "amount", "staff_name": draft.staff_name},
                parse_source=parse_source,
            )

    # Prevent duplicate leaves for the same worker on the same date
    dup = _find_duplicate_leave(pending.entries, store, today)
    if dup:
        dup_draft, existing_type = dup
        return _duplicate_leave_response(dup_draft, existing_type, today, parse_source)

    # All drafts complete -> move to read-back confirmation
    pending.state = "confirm"
    pending.missing_field = None
    if len(pending.entries) == 1:
        dr = pending.entries[0]
        staff = store.get_staff(dr.staff_id) if dr.staff_id else None
        readback = f"{_entry_summary_hi(dr, staff, today)}. Sahi hai?"
    else:
        parts = []
        for i, dr in enumerate(pending.entries, start=1):
            staff = store.get_staff(dr.staff_id) if dr.staff_id else None
            parts.append(f"{i}) {_entry_summary_hi(dr, staff, today)}")
        readback = f"{len(parts)} entries: " + "; ".join(parts) + ". Sab sahi hai?"

    return TurnResponse(
        reply_text=readback,
        state="confirm",
        pending=pending,
        card=_build_confirm_card(pending.entries, store, today),
        parse_source=parse_source,
    )


def _find_duplicate_leave(
    drafts: list[PendingEntryDraft],
    store: Store,
    today: date,
) -> Optional[tuple[PendingEntryDraft, str]]:
    """Return (draft, existing_type) if any leave draft duplicates an active leave on the same date."""
    seen_leaves: dict[tuple[str, str], str] = {
        (e.staff_id, e.entry_date): e.entry_type
        for e in store.list_entries(include_undone=False)
        if e.entry_type in ("full_leave", "half_leave")
    }
    for dr in drafts:
        if dr.entry_type in ("full_leave", "half_leave") and dr.staff_id:
            d_str = dr.entry_date or today.isoformat()
            key = (dr.staff_id, d_str)
            if key in seen_leaves:
                return dr, seen_leaves[key]
            seen_leaves[key] = dr.entry_type
    return None


def _duplicate_leave_response(
    draft: PendingEntryDraft,
    existing_type: str,
    today: date,
    parse_source: str = "rules",
) -> TurnResponse:
    d_str = draft.entry_date or today.isoformat()
    d = date.fromisoformat(d_str)
    date_lbl = format_date_hi(d, today)
    existing_lbl = "poore din ki chhutti" if existing_type == "full_leave" else "aadhe din ki chhutti"
    name = draft.staff_name or "Staff"
    return TurnResponse(
        reply_text=(
            f"{name} ki {date_lbl} ki {existing_lbl} pehle se darj hai. "
            "Badalne ke liye 'Last wala hata do' bolein."
        ),
        state="idle",
        pending=PendingContext(state="idle"),
        card={
            "type": "duplicate_leave",
            "staff_name": name,
            "entry_date": d_str,
            "date_label": date_lbl,
            "existing_type": existing_type,
        },
        parse_source=parse_source,
    )


def _commit_entries(
    drafts: list[PendingEntryDraft],
    store: Store,
    today: date,
    parse_source: str = "rules",
) -> TurnResponse:
    dup = _find_duplicate_leave(drafts, store, today)
    if dup:
        dup_draft, existing_type = dup
        return _duplicate_leave_response(dup_draft, existing_type, today, parse_source)

    saved: list[LedgerEntry] = []
    messages: list[WorkerMessageBundle] = []
    breakdowns: list[dict] = []

    for dr in drafts:
        assert dr.staff_id is not None and dr.entry_type is not None
        staff = store.get_staff(dr.staff_id)
        if not staff:
            continue
        entry_date_str = dr.entry_date or today.isoformat()
        d = date.fromisoformat(entry_date_str)
        if dr.entry_type in ("full_leave", "half_leave"):
            amt = leave_entry_deduction(staff.monthly_salary, dr.entry_type, d)
        else:
            amt = int(dr.amount or 0)

        entry = store.add_entry(
            staff_id=staff.id,
            staff_name=staff.name,
            entry_type=dr.entry_type,
            entry_date=entry_date_str,
            amount=amt,
            raw_transcript=dr.raw_transcript,
        )
        saved.append(entry)

    all_entries = store.list_entries(include_undone=False)
    seen_staff_months: set[tuple[str, str]] = set()
    for entry in saved:
        staff = store.get_staff(entry.staff_id)
        if not staff:
            continue
        month_key = entry.entry_date[:7]
        bd = compute_salary_breakdown(staff, all_entries, month_key)
        if (staff.id, month_key) not in seen_staff_months:
            breakdowns.append(bd.model_dump())
            seen_staff_months.add((staff.id, month_key))
        messages.append(build_worker_message_bundle(staff, entry, bd, today, is_undo=False))

    if len(saved) == 1 and breakdowns:
        bd0 = breakdowns[0]
        reply = (
            f"Darj ho gaya. {bd0['staff_name']} ka is mahine ka net payable "
            f"{_fmt_inr(bd0['net_payable'])} hai. Worker ka voice note taiyaar hai."
        )
    else:
        reply = f"{len(saved)} entries darj ho gayi hain. Hisaab aur worker voice notes update ho gaye hain."

    return TurnResponse(
        reply_text=reply,
        state="idle",
        pending=PendingContext(state="idle", noise_count=0),
        card={"type": "breakdown", "breakdowns": breakdowns, "entries": [e.model_dump() for e in saved]},
        saved_entries=saved,
        worker_messages=messages,
        parse_source=parse_source,
    )


def _handle_summary(clause: ParsedClause, store: Store, today: date) -> TurnResponse:
    month_key = today.strftime("%Y-%m")
    all_entries = store.list_entries(include_undone=False)
    staff_list = store.list_staff()

    if clause.staff_match.matched:
        staff = clause.staff_match.matched
        bd = compute_salary_breakdown(staff, all_entries, month_key)
        adv_note = (
            f" Advance recovery {_fmt_inr(bd.advance_recovery)} aur "
            f"carry-forward {_fmt_inr(bd.advance_carry_forward)}."
            if bd.total_advance_outstanding > 0
            else ""
        )
        reply = (
            f"{staff.name} ka {month_key} hisaab: {bd.total_leave_days:g} din chhutti "
            f"({_fmt_inr(bd.leave_deduction)} kata).{adv_note} Net payable {_fmt_inr(bd.net_payable)} hai."
        )
        return TurnResponse(
            reply_text=reply,
            state="idle",
            pending=PendingContext(state="idle"),
            card={"type": "summary_single", "breakdown": bd.model_dump()},
        )

    breakdowns = [compute_salary_breakdown(s, all_entries, month_key) for s in staff_list]
    asking_owes = any(k in clause.normalized_text for k in ("owes", "kaun", "kis", "advance"))

    if asking_owes:
        owing = [b for b in breakdowns if b.total_advance_outstanding > 0]
        if not owing:
            reply = "Abhi kisi bhi staff par koi advance baaki nahi hai."
        else:
            parts = [
                (
                    f"{b.staff_name} par {_fmt_inr(b.total_advance_outstanding)} "
                    f"(agale mahine carry-forward {_fmt_inr(b.advance_carry_forward)})"
                )
                for b in owing
            ]
            reply = "Advance baaki: " + "; ".join(parts) + "."
    else:
        parts = [
            f"{b.staff_name}: net {_fmt_inr(b.net_payable)} ({b.total_leave_days:g} chhutti)"
            for b in breakdowns
        ]
        reply = "Is mahine ka hisaab — " + "; ".join(parts) + "."

    return TurnResponse(
        reply_text=reply,
        state="idle",
        pending=PendingContext(state="idle"),
        card={"type": "summary_all", "breakdowns": [b.model_dump() for b in breakdowns]},
    )


def _draft_from_clause(clause: ParsedClause, raw_utterance: str, today: date) -> PendingEntryDraft:
    dt = clause.parsed_date.resolved if clause.parsed_date else today
    inferred = clause.parsed_date.inferred_today if clause.parsed_date else True
    entry_type = clause.intent if clause.intent in ("full_leave", "half_leave", "advance") else None

    draft = PendingEntryDraft(
        entry_type=entry_type,
        entry_date=dt.isoformat(),
        date_inferred_today=inferred,
        amount=clause.amount if entry_type == "advance" else None,
        raw_transcript=raw_utterance,
    )
    if clause.staff_match.matched:
        draft.staff_id = clause.staff_match.matched.id
        draft.staff_name = clause.staff_match.matched.name
    elif clause.staff_match.ambiguous:
        draft.ambiguous_candidates = [m.name for m in clause.staff_match.ambiguous]
    elif clause.staff_match.unknown_name:
        draft.unknown_staff_name = clause.staff_match.unknown_name
    return draft


def _try_apply_inline_correction(
    draft: PendingEntryDraft,
    utterance: str,
    store: Store,
    today: date,
) -> bool:
    """Apply a field-level correction from an utterance; returns True if any field changed."""
    norm = normalize_utterance(utterance)
    staff_list = store.list_staff()
    changed = False

    # 1. Check staff change
    sm = match_staff(norm, staff_list)
    if sm.matched and sm.matched.id != draft.staff_id:
        draft.staff_id = sm.matched.id
        draft.staff_name = sm.matched.name
        draft.ambiguous_candidates = []
        draft.unknown_staff_name = None
        changed = True
    elif sm.ambiguous:
        draft.staff_id = None
        draft.staff_name = None
        draft.ambiguous_candidates = [m.name for m in sm.ambiguous]
        changed = True

    # 2. Check date change (only if explicit date word found)
    parsed_dt = extract_date(norm, today)
    if not parsed_dt.inferred_today:
        draft.entry_date = parsed_dt.resolved.isoformat()
        draft.date_inferred_today = False
        changed = True

    # 3. Check entry type switch
    if any(w in norm for w in ("aadha", "half")):
        draft.entry_type = "half_leave"
        draft.amount = None
        changed = True
    elif (
        any(w in norm for w in ("poora", "full", "chhutti", "leave"))
        and "aadha" not in norm
        and "half" not in norm
    ):
        if draft.entry_type != "full_leave":
            draft.entry_type = "full_leave"
            draft.amount = None
            changed = True
    elif "advance" in norm:
        draft.entry_type = "advance"
        changed = True

    # 4. Check amount change
    amt = extract_amount(norm)
    if amt is not None and amt > 0:
        draft.amount = amt
        if draft.entry_type is None:
            draft.entry_type = "advance"
        changed = True

    if changed:
        draft.raw_transcript = f"{draft.raw_transcript} | fix: {utterance}".strip(" |")
    return changed


def _handle_noise(pending: PendingContext) -> TurnResponse:
    new_count = pending.noise_count + 1
    next_pending = pending.model_copy(update={"noise_count": new_count})
    show_fallback = new_count >= 2
    if show_fallback:
        reply = "Awaaz saaf nahi aayi. Neeche type karein ya bade buttons use karein."
    else:
        reply = "Awaaz saaf nahi aayi, dobara boliye."
    return TurnResponse(
        reply_text=reply,
        state=next_pending.state,
        pending=next_pending,
        card={"type": "error", "reason": "noise", "noise_count": new_count},
        show_fallback_controls=show_fallback,
    )


def process_turn(request: TurnRequest, store: Store) -> TurnResponse:
    """Process one voice/typed turn through the stateless 8-state dialog machine.

    States: idle, disambiguate_name, ask_field, confirm, confirm_large_advance,
    correct_field, confirm_undo, confirm_add_staff.
    """
    raw = (request.utterance or "").strip()
    norm = normalize_utterance(raw)
    response = _process_turn_core(request, store, raw, norm)
    response.normalized_text = norm
    return response


def _process_turn_core(request: TurnRequest, store: Store, raw: str, norm: str) -> TurnResponse:
    today = _parse_today(request.today)
    pending = request.pending.model_copy(deep=True) if request.pending else PendingContext()
    staff_list = store.list_staff()

    if not raw or not norm:
        return _handle_noise(pending)

    state = pending.state
    yn = detect_yes_no(norm)

    # ---- STATE: confirm ----
    if state == "confirm":
        if yn == "yes":
            pending.noise_count = 0
            # Guardrail: large advance (>5000 or >50% of salary) requires a second spoken confirmation
            large_items: list[tuple[PendingEntryDraft, StaffMember]] = []
            for dr in pending.entries:
                if dr.entry_type == "advance" and dr.staff_id and dr.amount:
                    st = store.get_staff(dr.staff_id)
                    if st and is_large_advance(dr.amount, st.monthly_salary):
                        large_items.append((dr, st))
            if large_items:
                dr0, st0 = large_items[0]
                pending.state = "confirm_large_advance"
                return TurnResponse(
                    reply_text=(
                        f"Dhyan dein: {st0.name} ke liye {_fmt_inr(dr0.amount or 0)} bada advance hai "
                        "(₹5,000 ya mahine ke vetan ke aadhe se zyada). "
                        "Pakka darj karna hai? Haan ya Nahi bolein."
                    ),
                    state="confirm_large_advance",
                    pending=pending,
                    card={
                        "type": "confirm_large_advance",
                        "staff_name": st0.name,
                        "amount": dr0.amount,
                        "monthly_salary": st0.monthly_salary,
                    },
                )
            return _commit_entries(pending.entries, store, today)

        if yn == "cancel":
            return TurnResponse(
                reply_text="Theek hai, entry cancel kar di hai. Boliye, kya likhna hai?",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Entry cancelled"},
            )

        if yn == "no":
            pending.noise_count = 0
            # Check if the user already spoke the correction inline ("Nahi, 1500 tha")
            if len(pending.entries) == 1:
                if _try_apply_inline_correction(pending.entries[0], raw, store, today):
                    return _advance_draft_pipeline(pending, store, today)
            pending.state = "correct_field"
            items = _build_confirm_card(pending.entries, store, today)["items"]
            return TurnResponse(
                reply_text=(
                    "Kya galat hai? Naam, tareekh, rakam, ya chhutti ka prakar bolein "
                    "— ya cancel bolein."
                ),
                state="correct_field",
                pending=pending,
                card={"type": "correct_field", "items": items},
            )

        # User spoke a direct field correction without saying "nahi" (e.g. "2000 tha")
        if len(pending.entries) == 1 and _try_apply_inline_correction(pending.entries[0], raw, store, today):
            pending.noise_count = 0
            return _advance_draft_pipeline(pending, store, today)

        return TurnResponse(
            reply_text="Kripya 'Haan' ya 'Nahi' bolein.",
            state="confirm",
            pending=pending,
            card=_build_confirm_card(pending.entries, store, today),
        )

    # ---- STATE: confirm_large_advance ----
    if state == "confirm_large_advance":
        if yn == "yes":
            return _commit_entries(pending.entries, store, today)
        if yn in ("no", "cancel"):
            return TurnResponse(
                reply_text="Theek hai, bada advance cancel kar diya gaya.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Large advance cancelled"},
            )
        return TurnResponse(
            reply_text="Bada advance darj karne ke liye dobara 'Haan' ya 'Nahi' bolein.",
            state="confirm_large_advance",
            pending=pending,
            card={"type": "confirm_large_advance"},
        )

    # ---- STATE: correct_field ----
    if state == "correct_field":
        if yn == "cancel":
            return TurnResponse(
                reply_text="Theek hai, cancel kar diya. Boliye, kya likhna hai?",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Entry cancelled"},
            )
        if pending.entries:
            target = pending.entries[min(pending.active_index, len(pending.entries) - 1)]
            if len(pending.entries) > 1:
                sm_target = match_staff(norm, staff_list)
                if sm_target.matched:
                    for dr in pending.entries:
                        if dr.staff_id == sm_target.matched.id:
                            target = dr
                            break
            if _try_apply_inline_correction(target, raw, store, today):
                pending.noise_count = 0
                return _advance_draft_pipeline(pending, store, today)
        return TurnResponse(
            reply_text="Samajh nahi aaya. Naya naam, tareekh, ya rupaye bolein — ya 'cancel' bolein.",
            state="correct_field",
            pending=pending,
            card={"type": "correct_field"},
        )

    # ---- STATE: disambiguate_name ----
    if state == "disambiguate_name":
        if yn in ("no", "cancel"):
            return TurnResponse(
                reply_text="Theek hai, cancel kar diya.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Cancelled"},
            )
        sm = match_staff(norm, staff_list)
        if sm.matched and pending.entries:
            dr = pending.entries[pending.active_index]
            dr.staff_id = sm.matched.id
            dr.staff_name = sm.matched.name
            dr.ambiguous_candidates = []
            pending.noise_count = 0
            return _advance_draft_pipeline(pending, store, today)
        opts = pending.entries[pending.active_index].ambiguous_candidates if pending.entries else []
        return TurnResponse(
            reply_text=f"Kripya ek naam saaf bolein: {' ya '.join(opts)}?",
            state="disambiguate_name",
            pending=pending,
            card={"type": "disambiguate", "options": opts},
        )

    # ---- STATE: ask_field ----
    if state == "ask_field":
        if yn == "cancel":
            return TurnResponse(
                reply_text="Theek hai, cancel kar diya.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Cancelled"},
            )
        dr = pending.entries[pending.active_index]
        field_needed = pending.missing_field

        if field_needed == "amount":
            amt = extract_amount(norm)
            if amt is not None and amt > 0:
                dr.amount = amt
                pending.noise_count = 0
                return _advance_draft_pipeline(pending, store, today)
            return TurnResponse(
                reply_text="Rakam samajh nahi aayi. Kitne rupaye? Jaise 500 ya dedh hazaar bolein.",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "amount", "staff_name": dr.staff_name},
            )

        if field_needed == "staff":
            sm = match_staff(norm, staff_list)
            if sm.matched:
                dr.staff_id = sm.matched.id
                dr.staff_name = sm.matched.name
                dr.ambiguous_candidates = []
                dr.unknown_staff_name = None
                pending.noise_count = 0
                return _advance_draft_pipeline(pending, store, today)
            if sm.ambiguous:
                dr.ambiguous_candidates = [m.name for m in sm.ambiguous]
                return _advance_draft_pipeline(pending, store, today)
            if sm.unknown_name:
                dr.unknown_staff_name = sm.unknown_name
                return _advance_draft_pipeline(pending, store, today)
            return _handle_noise(pending)

        if field_needed == "entry_type":
            parsed = parse_utterance(raw, staff_list, today)
            c0 = parsed.clauses[0]
            if c0.intent in ("full_leave", "half_leave", "advance"):
                dr.entry_type = c0.intent
                if c0.amount:
                    dr.amount = c0.amount
                pending.noise_count = 0
                return _advance_draft_pipeline(pending, store, today)
            return TurnResponse(
                reply_text="Poore din ki chhutti, aadhe din ki chhutti, ya advance bolein.",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "entry_type", "staff_name": dr.staff_name},
            )

        if field_needed == "monthly_salary":
            sal = extract_amount(norm)
            if sal is not None and sal >= 500:
                new_name = dr.unknown_staff_name or dr.staff_name or "Staff"
                member = store.add_staff(
                    name=new_name,
                    role=dr.new_staff_role,
                    monthly_salary=sal,
                )
                dr.staff_id = member.id
                dr.staff_name = member.name
                dr.unknown_staff_name = None
                pending.noise_count = 0
                if dr.entry_type:
                    return _advance_draft_pipeline(pending, store, today)
                return TurnResponse(
                    reply_text=(
                        f"{member.name} ({_fmt_inr(member.monthly_salary)}/mahina) "
                        "staff list mein jud gaye hain."
                    ),
                    state="idle",
                    pending=PendingContext(state="idle"),
                    card={"type": "staff_added", "staff": member.model_dump()},
                )
            return TurnResponse(
                reply_text="Monthly salary kitni hai? Jaise 10,000 ya baarah hazaar bolein.",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "monthly_salary", "staff_name": dr.unknown_staff_name},
            )

    # ---- STATE: confirm_add_staff ----
    if state == "confirm_add_staff":
        dr = pending.entries[pending.active_index]
        if yn == "yes":
            if dr.new_staff_salary and dr.new_staff_salary >= 500:
                member = store.add_staff(
                    name=dr.unknown_staff_name or "Staff",
                    role=dr.new_staff_role,
                    monthly_salary=dr.new_staff_salary,
                )
                dr.staff_id = member.id
                dr.staff_name = member.name
                dr.unknown_staff_name = None
                if dr.entry_type:
                    return _advance_draft_pipeline(pending, store, today)
                return TurnResponse(
                    reply_text=f"{member.name} jud gaye hain.",
                    state="idle",
                    pending=PendingContext(state="idle"),
                    card={"type": "staff_added", "staff": member.model_dump()},
                )
            pending.state = "ask_field"
            pending.missing_field = "monthly_salary"
            return TurnResponse(
                reply_text=f"Theek hai. {dr.unknown_staff_name} ki monthly salary kitni hai?",
                state="ask_field",
                pending=pending,
                card={"type": "ask_field", "field": "monthly_salary", "staff_name": dr.unknown_staff_name},
            )
        if yn in ("no", "cancel"):
            return TurnResponse(
                reply_text="Theek hai, naya staff nahi joda. Dobara sahi naam bolein.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Staff not added"},
            )
        return TurnResponse(
            reply_text=f"Kya {dr.unknown_staff_name} ko naye staff mein jodna hai? Haan ya Nahi bolein.",
            state="confirm_add_staff",
            pending=pending,
            card={"type": "confirm_add_staff", "unknown_name": dr.unknown_staff_name},
        )

    # ---- STATE: confirm_undo ----
    if state == "confirm_undo":
        if yn == "yes" and pending.undo_entry_id:
            undone = store.mark_entry_undone(pending.undo_entry_id)
            if not undone:
                return TurnResponse(
                    reply_text="Entry nahi mili.",
                    state="idle",
                    pending=PendingContext(state="idle"),
                    card={"type": "info", "message": "Entry not found"},
                )
            staff = store.get_staff(undone.staff_id)
            all_entries = store.list_entries(include_undone=False)
            breakdowns = []
            messages = []
            if staff:
                bd = compute_salary_breakdown(staff, all_entries, undone.entry_date[:7])
                breakdowns.append(bd.model_dump())
                messages.append(build_worker_message_bundle(staff, undone, bd, today, is_undo=True))
            return TurnResponse(
                reply_text=f"Hata diya gaya. {undone.staff_name} ki aakhiri entry undo ho gayi hai.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "undo_done", "entry": undone.model_dump(), "breakdowns": breakdowns},
                worker_messages=messages,
            )
        if yn in ("no", "cancel"):
            return TurnResponse(
                reply_text="Theek hai, aakhiri entry waisi hi rakhi hai.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Undo cancelled"},
            )
        return TurnResponse(
            reply_text="Aakhiri entry hatane ke liye 'Haan' ya 'Nahi' bolein.",
            state="confirm_undo",
            pending=pending,
            card={"type": "confirm_undo"},
        )

    # ---- STATE: idle (fresh utterance) ----
    parsed = parse_utterance(raw, staff_list, today)
    first = parsed.clauses[0]
    parse_source = "rules"

    if first.intent == "noise":
        return _handle_noise(pending)

    # Optional LLM fallback ONLY if rule parser returned unknown AND an LLM is configured
    if first.intent == "unknown":
        llm_data = extract_with_llm(raw, staff_list)
        if llm_data and llm_data.get("intent") in ("full_leave", "half_leave", "advance", "undo", "summary"):
            parse_source = "hybrid_llm"
            llm_intent = llm_data["intent"]
            sm = match_staff(normalize_utterance(llm_data.get("staff_name") or ""), staff_list)
            dt = extract_date(normalize_utterance(llm_data.get("date_text") or ""), today)
            amt = llm_data.get("amount")
            first = ParsedClause(
                intent=llm_intent,
                staff_match=sm,
                parsed_date=dt,
                amount=int(amt) if isinstance(amt, (int, float)) and amt > 0 else None,
                normalized_text=norm,
                raw_clause=raw,
                confidence=0.85,
            )
            parsed.clauses = [first]

    if first.intent == "unknown":
        return _handle_noise(pending)

    # Undo request
    if first.intent == "undo":
        last = store.get_last_active_entry()
        if not last:
            return TurnResponse(
                reply_text="Hatane ke liye abhi koi entry nahi hai.",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "No active entries to undo"},
                parse_source=parse_source,
            )
        d = date.fromisoformat(last.entry_date)
        type_lbl = {
            "full_leave": "poore din ki chhutti",
            "half_leave": "aadhe din ki chhutti",
            "advance": f"{_fmt_inr(last.amount)} advance",
        }[last.entry_type]
        next_pending = PendingContext(state="confirm_undo", undo_entry_id=last.id)
        date_lbl = format_date_hi(d, today)
        return TurnResponse(
            reply_text=f"Aakhiri entry hatayein? {last.staff_name}, {type_lbl}, {date_lbl}. Sahi hai?",
            state="confirm_undo",
            pending=next_pending,
            card={"type": "confirm_undo", "entry": last.model_dump(), "date_label": date_lbl},
            parse_source=parse_source,
        )

    # Summary / spoken question
    if first.intent == "summary":
        return _handle_summary(first, store, today)

    # Explicit add-staff utterance
    if first.intent == "add_staff":
        matched_name = first.staff_match.matched.name if first.staff_match.matched else None
        cand_name = first.staff_match.unknown_name or matched_name
        if not cand_name:
            return TurnResponse(
                reply_text="Naye staff ka naam kya hai?",
                state="idle",
                pending=PendingContext(state="idle"),
                card={"type": "info", "message": "Speak new staff name"},
            )
        draft = PendingEntryDraft(
            unknown_staff_name=cand_name,
            new_staff_salary=first.amount,
            raw_transcript=raw,
        )
        next_pending = PendingContext(state="confirm_add_staff", entries=[draft])
        return _advance_draft_pipeline(next_pending, store, today, parse_source=parse_source)

    # One or more entry clauses (leave / half leave / advance)
    entry_clauses = [c for c in parsed.clauses if c.intent in ("full_leave", "half_leave", "advance")]
    if entry_clauses:
        drafts = [_draft_from_clause(c, raw, today) for c in entry_clauses]
        next_pending = PendingContext(state="idle", entries=drafts, noise_count=0)
        return _advance_draft_pipeline(next_pending, store, today, parse_source=parse_source)

    return _handle_noise(pending)

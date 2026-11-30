from backend.app.dialog import process_turn
from backend.app.models import TurnRequest
from backend.app.store import ClientStore

TODAY = "2026-11-28"


def test_happy_path_leave_confirm_and_worker_messages():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    assert r1.state == "confirm"
    assert r1.normalized_text == "ramesh ne kal chhutti li"
    assert len(store.list_entries()) == 0  # nothing saved before confirmation

    r2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert r2.state == "idle"
    assert len(r2.saved_entries) == 1
    assert r2.saved_entries[0].amount == 800
    assert r2.saved_entries[0].raw_transcript == "Ramesh ne kal chhutti li"
    assert len(r2.worker_messages) == 1
    assert set(r2.worker_messages[0].variants.keys()) == {"hi", "mr", "pa", "en"}


def test_correction_flow_fixes_only_wrong_field():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Sunita ko do hazaar advance diya", today=TODAY), store)
    assert r1.state == "confirm"

    r2 = process_turn(TurnRequest(utterance="Nahi", today=TODAY, pending=r1.pending), store)
    assert r2.state == "correct_field"

    r3 = process_turn(TurnRequest(utterance="dedh hazaar", today=TODAY, pending=r2.pending), store)
    assert r3.state == "confirm"
    assert r3.pending.entries[0].staff_name == "Sunita"
    assert r3.pending.entries[0].amount == 1500

    r4 = process_turn(TurnRequest(utterance="Sahi hai", today=TODAY, pending=r3.pending), store)
    assert r4.state == "idle"
    assert r4.saved_entries[0].amount == 1500


def test_disambiguate_sunita_ya_sunil():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Suni ne kal chhutti li", today=TODAY), store)
    assert r1.state == "disambiguate_name"
    assert "Sunita" in r1.reply_text and "Sunil" in r1.reply_text

    r2 = process_turn(TurnRequest(utterance="Sunita", today=TODAY, pending=r1.pending), store)
    assert r2.state == "confirm"
    assert r2.pending.entries[0].staff_name == "Sunita"


def test_missing_amount_asks_only_missing_piece():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Sunita ko advance diya", today=TODAY), store)
    assert r1.state == "ask_field"
    assert r1.pending.missing_field == "amount"

    r2 = process_turn(TurnRequest(utterance="sawa do sau", today=TODAY, pending=r1.pending), store)
    assert r2.state == "confirm"
    assert r2.pending.entries[0].amount == 225


def test_large_advance_requires_second_confirmation():
    store = ClientStore()
    # Sunita salary 8,000 -> 5,000 is > 50% of salary
    r1 = process_turn(TurnRequest(utterance="Sunita ko 5000 advance diya", today=TODAY), store)
    assert r1.state == "confirm"

    r2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert r2.state == "confirm_large_advance"
    assert len(store.list_entries()) == 0

    r3 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r2.pending), store)
    assert r3.state == "idle"
    assert len(r3.saved_entries) == 1
    assert r3.saved_entries[0].amount == 5000


def test_undo_with_readback_confirmation():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert len(store.list_entries()) == 1

    r3 = process_turn(TurnRequest(utterance="Last wala hata do", today=TODAY), store)
    assert r3.state == "confirm_undo"
    assert len(store.list_entries()) == 1  # not undone before confirmation

    r4 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r3.pending), store)
    assert r4.state == "idle"
    assert len(store.list_entries()) == 0


def test_two_noise_failures_trigger_fallback_controls():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="umm", today=TODAY), store)
    assert r1.show_fallback_controls is False
    assert r1.pending.noise_count == 1

    r2 = process_turn(TurnRequest(utterance=" ", today=TODAY, pending=r1.pending), store)
    assert r2.show_fallback_controls is True
    assert r2.pending.noise_count == 2


def test_add_unknown_staff_and_continue_entry():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Mohan ne kal chhutti li", today=TODAY), store)
    assert r1.state == "confirm_add_staff"

    r2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert r2.state == "ask_field"
    assert r2.pending.missing_field == "monthly_salary"

    r3 = process_turn(TurnRequest(utterance="12000", today=TODAY, pending=r2.pending), store)
    assert r3.state == "confirm"
    assert r3.pending.entries[0].staff_name == "Mohan"

    r4 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r3.pending), store)
    assert r4.state == "idle"
    assert r4.saved_entries[0].amount == 400  # 12000 / 30


def test_multi_entry_confirmed_with_one_yes():
    store = ClientStore()
    r1 = process_turn(
        TurnRequest(utterance="Ramesh ne kal chhutti li aur Sunita ko 1000 advance diya", today=TODAY),
        store,
    )
    assert r1.state == "confirm"
    assert len(r1.pending.entries) == 2

    r2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert r2.state == "idle"
    assert len(r2.saved_entries) == 2
    assert len(r2.worker_messages) == 2


def test_inline_corrections_amount_date_and_leave_type():
    store = ClientStore()
    r1 = process_turn(TurnRequest(utterance="Sunita ko do hazaar advance diya", today=TODAY), store)
    assert r1.state == "confirm"

    # Inline amount correction ("Nahi, 1500 tha")
    r2 = process_turn(TurnRequest(utterance="Nahi, 1500 tha", today=TODAY, pending=r1.pending), store)
    assert r2.state == "confirm"
    assert r2.pending.entries[0].amount == 1500
    assert r2.pending.entries[0].staff_name == "Sunita"

    # Inline date correction ("Nahi, parso")
    r3 = process_turn(TurnRequest(utterance="Nahi, parso", today=TODAY, pending=r2.pending), store)
    assert r3.state == "confirm"
    assert r3.pending.entries[0].entry_date == "2026-11-26"

    # Inline entry type correction ("Nahi, aadha din")
    r4 = process_turn(TurnRequest(utterance="Nahi, aadha din", today=TODAY, pending=r3.pending), store)
    assert r4.state == "confirm"
    assert r4.pending.entries[0].entry_type == "half_leave"
    assert r4.pending.entries[0].amount is None


def test_multi_entry_ambiguous_name_and_missing_amount():
    store = ClientStore()
    # 2 entries where second has ambiguous name "Suni"
    r1 = process_turn(
        TurnRequest(utterance="Ramesh ne kal chhutti li aur Suni ko 1000 advance diya", today=TODAY),
        store,
    )
    assert r1.state == "disambiguate_name"
    assert r1.pending.active_index == 1

    r2 = process_turn(TurnRequest(utterance="Sunita", today=TODAY, pending=r1.pending), store)
    assert r2.state == "confirm"
    assert len(r2.pending.entries) == 2
    assert r2.pending.entries[1].staff_name == "Sunita"

    # 2 entries where second has missing amount
    r3 = process_turn(
        TurnRequest(utterance="Ramesh ne kal chhutti li aur Sunita ko advance diya", today=TODAY),
        store,
    )
    assert r3.state == "ask_field"
    assert r3.pending.missing_field == "amount"
    assert r3.pending.active_index == 1

    r4 = process_turn(TurnRequest(utterance="500", today=TODAY, pending=r3.pending), store)
    assert r4.state == "confirm"
    assert r4.pending.entries[1].amount == 500


def test_prevent_duplicate_same_day_leave_and_allow_after_undo():
    store = ClientStore()
    # Log full leave for Ramesh on 2026-11-27
    r1 = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    assert r1.state == "confirm"
    r2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert r2.state == "idle"
    assert len(store.list_entries()) == 1

    # Duplicate full leave same day -> blocked immediately
    dup1 = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    assert dup1.state == "idle"
    assert dup1.card["type"] == "duplicate_leave"
    assert dup1.card["entry_date"] == "2026-11-27"
    assert len(store.list_entries()) == 1

    # Duplicate half leave same day -> also blocked
    dup2 = process_turn(TurnRequest(utterance="Ramesh aadhe din ki chhutti kal", today=TODAY), store)
    assert dup2.state == "idle"
    assert dup2.card["type"] == "duplicate_leave"
    assert len(store.list_entries()) == 1

    # Advance on the same day is still allowed
    adv1 = process_turn(TurnRequest(utterance="Ramesh ko 500 advance diya kal", today=TODAY), store)
    assert adv1.state == "confirm"
    adv2 = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=adv1.pending), store)
    assert adv2.state == "idle"
    assert len(store.list_entries()) == 2

    # Undo both (advance first, then leave) -> re-logging half leave on 2026-11-27 works
    for _ in range(2):
        u1 = process_turn(TurnRequest(utterance="Last wala hata do", today=TODAY), store)
        process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=u1.pending), store)
    assert len(store.list_entries()) == 0

    ok1 = process_turn(TurnRequest(utterance="Ramesh aadhe din ki chhutti kal", today=TODAY), store)
    assert ok1.state == "confirm"


def test_prevent_duplicate_leave_in_batch_and_stale_confirm():
    store = ClientStore()
    # Two leaves for the same worker on the same day in one compound utterance
    batch = process_turn(
        TurnRequest(utterance="Ramesh ne kal chhutti li aur Ramesh aadhe din ki chhutti kal", today=TODAY),
        store,
    )
    assert batch.state == "idle"
    assert batch.card["type"] == "duplicate_leave"
    assert len(store.list_entries()) == 0

    # Stale double-confirm replay with the same pending context cannot save twice
    r1 = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    assert r1.state == "confirm"
    first_confirm = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert len(first_confirm.saved_entries) == 1
    stale_confirm = process_turn(TurnRequest(utterance="Haan", today=TODAY, pending=r1.pending), store)
    assert stale_confirm.state == "idle"
    assert stale_confirm.card["type"] == "duplicate_leave"
    assert stale_confirm.saved_entries == []
    assert len(store.list_entries()) == 1


def test_english_mode_leave_confirm_save_summary_and_undo():
    store = ClientStore()

    # Default lang remains Hindi
    r_hi = process_turn(TurnRequest(utterance="Ramesh ne kal chhutti li", today=TODAY), store)
    assert r_hi.reply_lang == "hi-IN"
    assert "Sahi hai?" in r_hi.reply_text

    # English mode read-back
    r1 = process_turn(TurnRequest(utterance="Ramesh took leave yesterday", lang="en", today=TODAY), store)
    assert r1.state == "confirm"
    assert r1.reply_lang == "en-IN"
    assert r1.reply_text == (
        "Ramesh, full-day leave for yesterday 27 November (₹800 deduction). Is that right?"
    )

    # Confirm save in English
    r2 = process_turn(TurnRequest(utterance="Yes", lang="en", today=TODAY, pending=r1.pending), store)
    assert r2.state == "idle"
    assert r2.reply_lang == "en-IN"
    assert r2.reply_text.startswith("Saved. Ramesh's net payable")
    assert len(r2.saved_entries) == 1

    # Duplicate leave warning in English
    dup = process_turn(TurnRequest(utterance="Ramesh took leave yesterday", lang="en", today=TODAY), store)
    assert dup.state == "idle"
    assert dup.reply_lang == "en-IN"
    assert dup.card["type"] == "duplicate_leave"
    assert "already has a full-day leave recorded" in dup.reply_text

    # Single-staff and all-staff summary in English
    sum_one = process_turn(TurnRequest(utterance="Ramesh summary", lang="en", today=TODAY), store)
    assert sum_one.reply_lang == "en-IN"
    assert "Ramesh's 2026-11 summary:" in sum_one.reply_text
    assert "Net payable is" in sum_one.reply_text

    sum_all = process_turn(TurnRequest(utterance="who owes advance", lang="en", today=TODAY), store)
    assert sum_all.reply_lang == "en-IN"
    assert "No staff member has any pending advance balance" in sum_all.reply_text

    # Undo read-back and undo done in English
    u1 = process_turn(TurnRequest(utterance="Undo last", lang="en", today=TODAY), store)
    assert u1.state == "confirm_undo"
    assert u1.reply_lang == "en-IN"
    assert u1.reply_text.startswith("Undo last entry? Ramesh, full-day leave")
    assert u1.reply_text.endswith("Is that right?")

    u2 = process_turn(TurnRequest(utterance="Yes", lang="en", today=TODAY, pending=u1.pending), store)
    assert u2.state == "idle"
    assert u2.reply_lang == "en-IN"
    assert u2.reply_text == "Removed. Ramesh's last entry has been undone."


def test_english_mode_clarifications_corrections_large_advance_and_noise():
    store = ClientStore()

    # Disambiguation
    dis = process_turn(TurnRequest(utterance="Suni took leave yesterday", lang="en", today=TODAY), store)
    assert dis.state == "disambiguate_name"
    assert dis.reply_lang == "en-IN"
    assert dis.reply_text.startswith("Name unclear — ")
    assert "Sunita" in dis.reply_text and "Sunil" in dis.reply_text and " or " in dis.reply_text

    # Missing amount
    miss_amt = process_turn(TurnRequest(utterance="Sunita advance", lang="en", today=TODAY), store)
    assert miss_amt.state == "ask_field"
    assert miss_amt.reply_lang == "en-IN"
    assert miss_amt.reply_text == "How many rupees was the advance for Sunita?"

    # Missing staff
    miss_staff = process_turn(TurnRequest(utterance="took leave yesterday", lang="en", today=TODAY), store)
    assert miss_staff.state == "ask_field"
    assert miss_staff.reply_lang == "en-IN"
    assert miss_staff.reply_text.startswith("Which staff member?")

    # Single-field correction flow
    c1 = process_turn(TurnRequest(utterance="Sunita 5000 advance", lang="en", today=TODAY), store)
    assert c1.state == "confirm"
    assert c1.reply_lang == "en-IN"

    c2 = process_turn(TurnRequest(utterance="No", lang="en", today=TODAY, pending=c1.pending), store)
    assert c2.state == "correct_field"
    assert c2.reply_lang == "en-IN"
    assert c2.reply_text == "What was wrong? Say the corrected name, date, amount, or cancel."

    # Large advance 2nd confirm
    la1 = process_turn(TurnRequest(utterance="Yes", lang="en", today=TODAY, pending=c1.pending), store)
    assert la1.state == "confirm_large_advance"
    assert la1.reply_lang == "en-IN"
    assert "large advance for Sunita" in la1.reply_text

    # Unknown staff add prompt
    unk = process_turn(TurnRequest(utterance="Mohan took leave yesterday", lang="en", today=TODAY), store)
    assert unk.state == "confirm_add_staff"
    assert unk.reply_lang == "en-IN"
    assert unk.reply_text == "Mohan is not in the staff list. Add as new staff?"

    # Multi-entry confirm + save
    m1 = process_turn(
        TurnRequest(utterance="Ramesh took leave yesterday and Sunita 1000 advance", lang="en", today=TODAY),
        store,
    )
    assert m1.state == "confirm"
    assert m1.reply_lang == "en-IN"
    assert m1.reply_text.startswith("2 entries:")
    assert m1.reply_text.endswith("Is all of that right?")

    m2 = process_turn(TurnRequest(utterance="Yes", lang="en", today=TODAY, pending=m1.pending), store)
    assert m2.state == "idle"
    assert m2.reply_lang == "en-IN"
    assert m2.reply_text == "2 entries saved. Ledger and worker voice notes are updated."

    # Noise 1st and 2nd retry
    n1 = process_turn(TurnRequest(utterance="umm", lang="en", today=TODAY), store)
    assert n1.reply_lang == "en-IN"
    assert n1.reply_text == "Didn't catch that clearly, please try again."

    n2 = process_turn(TurnRequest(utterance="", lang="en", today=TODAY, pending=n1.pending), store)
    assert n2.reply_lang == "en-IN"
    assert n2.show_fallback_controls is True
    assert "Please type below or use the quick entry buttons." in n2.reply_text


def test_english_sample_chips_all_work_end_to_end():
    store = ClientStore()

    # 1. "Ramesh took leave yesterday"
    p1 = process_turn(TurnRequest(utterance="Ramesh took leave yesterday", lang="en", today=TODAY), store)
    assert p1.state == "confirm"
    assert p1.reply_lang == "en-IN"
    assert p1.pending.entries[0].staff_name == "Ramesh"
    assert p1.pending.entries[0].entry_type == "full_leave"
    assert p1.pending.entries[0].entry_date == "2026-11-27"

    # 2. "Gave Sunita 2500 advance" -> confirm save
    p2 = process_turn(TurnRequest(utterance="Gave Sunita 2500 advance", lang="en", today=TODAY), store)
    assert p2.state == "confirm"
    assert p2.reply_lang == "en-IN"
    assert p2.pending.entries[0].staff_name == "Sunita"
    assert p2.pending.entries[0].entry_type == "advance"
    assert p2.pending.entries[0].amount == 2500
    saved = process_turn(TurnRequest(utterance="Yes", lang="en", today=TODAY, pending=p2.pending), store)
    assert saved.state == "idle"
    assert len(saved.saved_entries) == 1

    # 3. "Ramesh salary summary"
    p3 = process_turn(TurnRequest(utterance="Ramesh salary summary", lang="en", today=TODAY), store)
    assert p3.state == "idle"
    assert p3.reply_lang == "en-IN"
    assert p3.card["type"] == "summary_single"
    assert "Ramesh's 2026-11 summary:" in p3.reply_text

    # 4. "Suni took leave yesterday"
    p4 = process_turn(TurnRequest(utterance="Suni took leave yesterday", lang="en", today=TODAY), store)
    assert p4.state == "disambiguate_name"
    assert p4.reply_lang == "en-IN"
    assert "Sunita" in p4.reply_text and "Sunil" in p4.reply_text

    # 5. "Undo last entry"
    p5 = process_turn(TurnRequest(utterance="Undo last entry", lang="en", today=TODAY), store)
    assert p5.state == "confirm_undo"
    assert p5.reply_lang == "en-IN"
    assert "Undo last entry? Sunita, ₹2,500 advance" in p5.reply_text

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
    assert set(r2.worker_messages[0].variants.keys()) == {"hi", "mr", "en"}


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

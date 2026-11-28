from pathlib import Path

from backend.app.dialog import process_turn
from backend.app.models import TurnRequest
from backend.app.store import ClientStore, SQLiteStore

TODAY = "2026-11-28"


def _exercise_store(store):
    staff = store.list_staff()
    assert [s.id for s in staff] == ["ramesh", "sunita", "sunil"]

    e1 = store.add_entry(
        staff_id="ramesh",
        staff_name="Ramesh",
        entry_type="full_leave",
        entry_date="2026-11-27",
        amount=800,
        raw_transcript="Ramesh ne kal chhutti li",
    )
    e2 = store.add_entry(
        staff_id="sunita",
        staff_name="Sunita",
        entry_type="advance",
        entry_date="2026-11-28",
        amount=2000,
        raw_transcript="Sunita ko do hazaar advance diya",
    )

    assert len(store.list_entries(include_undone=False)) == 2
    assert store.get_last_active_entry().id == e2.id

    undone = store.mark_entry_undone(e2.id)
    assert undone is not None and undone.undone is True
    assert len(store.list_entries(include_undone=False)) == 1
    assert len(store.list_entries(include_undone=True)) == 2
    assert store.get_last_active_entry().id == e1.id

    added = store.add_staff(
        name="Vikram",
        role="Helper",
        monthly_salary=12000,
        worker_lang="hi",
    )
    assert added.id == "vikram"
    assert store.get_staff("vikram").monthly_salary == 12000

    snap = store.export_snapshot()
    return (
        [(s.id, s.name, s.monthly_salary, s.worker_lang) for s in snap.staff],
        [
            (e.staff_id, e.entry_type, e.entry_date, e.amount, e.raw_transcript, e.undone)
            for e in snap.entries
        ],
    )


def test_sqlite_and_client_store_parity(tmp_path: Path):
    sqlite_store = SQLiteStore(str(tmp_path / "test.db"))
    client_store = ClientStore()

    assert _exercise_store(sqlite_store) == _exercise_store(client_store)

    sqlite_store.reset_demo()
    client_store.reset_demo()
    assert sqlite_store.export_snapshot() == client_store.export_snapshot()
    assert len(sqlite_store.list_entries()) == 0


def _run_dialog_sequence(store):
    outputs = []
    pending = None
    turns = [
        "Ramesh ne kal chhutti li",
        "Haan",
        "Sunita ko dhai hazaar advance diya",
        "Haan",
        "Ramesh ka hisaab bata",
        "Last wala hata do",
        "Haan",
    ]
    for utt in turns:
        res = process_turn(TurnRequest(utterance=utt, today=TODAY, pending=pending), store)
        pending = res.pending
        outputs.append((res.state, res.reply_text, res.card.get("type")))
    return outputs


def test_sqlite_and_client_dialog_turn_parity(tmp_path: Path):
    sqlite_store = SQLiteStore(str(tmp_path / "dialog_test.db"))
    client_store = ClientStore()

    out_sqlite = _run_dialog_sequence(sqlite_store)
    out_client = _run_dialog_sequence(client_store)

    assert out_sqlite == out_client
    assert len(sqlite_store.list_entries()) == len(client_store.list_entries()) == 1
    assert sqlite_store.list_entries()[0].staff_name == client_store.list_entries()[0].staff_name == "Ramesh"

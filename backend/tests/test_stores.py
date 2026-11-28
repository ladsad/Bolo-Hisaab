from pathlib import Path

from backend.app.dialog import process_turn
from backend.app.models import TurnRequest
from backend.app.store import ClientStore, SQLiteStore

TODAY = "2026-11-28"


def _run_sequence(store):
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


def test_sqlite_and_client_store_parity(tmp_path: Path):
    sqlite_store = SQLiteStore(str(tmp_path / "test.db"))
    client_store = ClientStore()

    out_sqlite = _run_sequence(sqlite_store)
    out_client = _run_sequence(client_store)

    assert out_sqlite == out_client
    assert len(sqlite_store.list_entries()) == len(client_store.list_entries()) == 1
    assert sqlite_store.list_entries()[0].staff_name == client_store.list_entries()[0].staff_name == "Ramesh"

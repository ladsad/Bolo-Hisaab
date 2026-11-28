from __future__ import annotations

import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Optional

from ..models import EntryType, LedgerEntry, LedgerSnapshot, StaffMember, WorkerLang
from .base import DEFAULT_DEMO_STAFF, Store


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return slug or f"staff_{uuid.uuid4().hex[:6]}"


class SQLiteStore(Store):
    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        if parent and not os.path.exists(parent):
            os.makedirs(parent, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS staff (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    monthly_salary INTEGER NOT NULL,
                    advance_recovery_monthly INTEGER NOT NULL DEFAULT 1000,
                    worker_lang TEXT NOT NULL DEFAULT 'hi'
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS entries (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT UNIQUE NOT NULL,
                    staff_id TEXT NOT NULL,
                    staff_name TEXT NOT NULL,
                    entry_type TEXT NOT NULL,
                    entry_date TEXT NOT NULL,
                    amount INTEGER NOT NULL DEFAULT 0,
                    raw_transcript TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    undone INTEGER NOT NULL DEFAULT 0,
                    FOREIGN KEY (staff_id) REFERENCES staff(id)
                )
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM staff").fetchone()[0]
            if count == 0:
                self._seed_demo_staff(conn)

    def _seed_demo_staff(self, conn: sqlite3.Connection) -> None:
        for s in DEFAULT_DEMO_STAFF:
            conn.execute(
                """
                INSERT INTO staff (id, name, role, monthly_salary, advance_recovery_monthly, worker_lang)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    s.id,
                    s.name,
                    s.role,
                    s.monthly_salary,
                    s.advance_recovery_monthly,
                    s.worker_lang,
                ),
            )

    def list_staff(self) -> list[StaffMember]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, role, monthly_salary, advance_recovery_monthly, worker_lang "
                "FROM staff ORDER BY rowid ASC"
            ).fetchall()
        return [StaffMember(**dict(r)) for r in rows]

    def get_staff(self, staff_id: str) -> Optional[StaffMember]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, role, monthly_salary, advance_recovery_monthly, worker_lang "
                "FROM staff WHERE id = ?",
                (staff_id,),
            ).fetchone()
        return StaffMember(**dict(row)) if row else None

    def add_staff(
        self,
        name: str,
        role: str,
        monthly_salary: int,
        advance_recovery_monthly: int = 1000,
        worker_lang: WorkerLang = "hi",
    ) -> StaffMember:
        base_id = _slugify(name)
        staff_id = base_id
        with self._connect() as conn:
            suffix = 2
            while conn.execute("SELECT 1 FROM staff WHERE id = ?", (staff_id,)).fetchone():
                staff_id = f"{base_id}_{suffix}"
                suffix += 1
            conn.execute(
                """
                INSERT INTO staff (id, name, role, monthly_salary, advance_recovery_monthly, worker_lang)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    staff_id,
                    name.strip().title(),
                    role.strip() or "Staff",
                    int(monthly_salary),
                    int(advance_recovery_monthly),
                    worker_lang,
                ),
            )
        return StaffMember(
            id=staff_id,
            name=name.strip().title(),
            role=role.strip() or "Staff",
            monthly_salary=int(monthly_salary),
            advance_recovery_monthly=int(advance_recovery_monthly),
            worker_lang=worker_lang,
        )

    def list_entries(self, include_undone: bool = False) -> list[LedgerEntry]:
        query = (
            "SELECT id, staff_id, staff_name, entry_type, entry_date, amount, "
            "raw_transcript, created_at, undone FROM entries "
        )
        if not include_undone:
            query += "WHERE undone = 0 "
        query += "ORDER BY seq ASC"
        with self._connect() as conn:
            rows = conn.execute(query).fetchall()
        return [
            LedgerEntry(
                id=r["id"],
                staff_id=r["staff_id"],
                staff_name=r["staff_name"],
                entry_type=r["entry_type"],
                entry_date=r["entry_date"],
                amount=r["amount"],
                raw_transcript=r["raw_transcript"],
                created_at=r["created_at"],
                undone=bool(r["undone"]),
            )
            for r in rows
        ]

    def get_entry(self, entry_id: str) -> Optional[LedgerEntry]:
        with self._connect() as conn:
            r = conn.execute(
                "SELECT id, staff_id, staff_name, entry_type, entry_date, amount, "
                "raw_transcript, created_at, undone FROM entries WHERE id = ?",
                (entry_id,),
            ).fetchone()
        if not r:
            return None
        return LedgerEntry(
            id=r["id"],
            staff_id=r["staff_id"],
            staff_name=r["staff_name"],
            entry_type=r["entry_type"],
            entry_date=r["entry_date"],
            amount=r["amount"],
            raw_transcript=r["raw_transcript"],
            created_at=r["created_at"],
            undone=bool(r["undone"]),
        )

    def add_entry(
        self,
        staff_id: str,
        staff_name: str,
        entry_type: EntryType,
        entry_date: str,
        amount: int,
        raw_transcript: str,
    ) -> LedgerEntry:
        entry_id = f"ent_{uuid.uuid4().hex[:10]}"
        created_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO entries (
                    id, staff_id, staff_name, entry_type, entry_date,
                    amount, raw_transcript, created_at, undone
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    entry_id,
                    staff_id,
                    staff_name,
                    entry_type,
                    entry_date,
                    int(amount),
                    raw_transcript,
                    created_at,
                ),
            )
        return LedgerEntry(
            id=entry_id,
            staff_id=staff_id,
            staff_name=staff_name,
            entry_type=entry_type,
            entry_date=entry_date,
            amount=int(amount),
            raw_transcript=raw_transcript,
            created_at=created_at,
            undone=False,
        )

    def get_last_active_entry(self) -> Optional[LedgerEntry]:
        with self._connect() as conn:
            r = conn.execute(
                "SELECT id, staff_id, staff_name, entry_type, entry_date, amount, "
                "raw_transcript, created_at, undone "
                "FROM entries WHERE undone = 0 ORDER BY seq DESC LIMIT 1"
            ).fetchone()
        if not r:
            return None
        return LedgerEntry(
            id=r["id"],
            staff_id=r["staff_id"],
            staff_name=r["staff_name"],
            entry_type=r["entry_type"],
            entry_date=r["entry_date"],
            amount=r["amount"],
            raw_transcript=r["raw_transcript"],
            created_at=r["created_at"],
            undone=bool(r["undone"]),
        )

    def mark_entry_undone(self, entry_id: str) -> Optional[LedgerEntry]:
        with self._connect() as conn:
            conn.execute("UPDATE entries SET undone = 1 WHERE id = ?", (entry_id,))
        return self.get_entry(entry_id)

    def reset_demo(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM entries")
            conn.execute("DELETE FROM staff")
            self._seed_demo_staff(conn)

    def export_snapshot(self) -> LedgerSnapshot:
        return LedgerSnapshot(
            staff=self.list_staff(),
            entries=self.list_entries(include_undone=True),
        )

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Optional

from ..models import EntryType, LedgerEntry, LedgerSnapshot, StaffMember, WorkerLang
from .base import DEFAULT_DEMO_STAFF, Store


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
    return slug or f"staff_{uuid.uuid4().hex[:6]}"


class ClientStore(Store):
    """In-memory store hydrated from a browser-held JSON ledger (for stateless/Vercel runs)."""

    def __init__(self, snapshot: Optional[LedgerSnapshot] = None) -> None:
        if snapshot and snapshot.staff:
            self._staff: list[StaffMember] = [s.model_copy() for s in snapshot.staff]
            self._entries: list[LedgerEntry] = [e.model_copy() for e in snapshot.entries]
        else:
            self._staff = [s.model_copy() for s in DEFAULT_DEMO_STAFF]
            self._entries = []

    def list_staff(self) -> list[StaffMember]:
        return [s.model_copy() for s in self._staff]

    def get_staff(self, staff_id: str) -> Optional[StaffMember]:
        for s in self._staff:
            if s.id == staff_id:
                return s.model_copy()
        return None

    def add_staff(
        self,
        name: str,
        role: str,
        monthly_salary: int,
        advance_recovery_monthly: int = 1000,
        worker_lang: WorkerLang = "hi",
    ) -> StaffMember:
        existing_ids = {s.id for s in self._staff}
        base_id = _slugify(name)
        staff_id = base_id
        suffix = 2
        while staff_id in existing_ids:
            staff_id = f"{base_id}_{suffix}"
            suffix += 1
        member = StaffMember(
            id=staff_id,
            name=name.strip().title(),
            role=role.strip() or "Staff",
            monthly_salary=int(monthly_salary),
            advance_recovery_monthly=int(advance_recovery_monthly),
            worker_lang=worker_lang,
        )
        self._staff.append(member)
        return member.model_copy()

    def list_entries(self, include_undone: bool = False) -> list[LedgerEntry]:
        if include_undone:
            return [e.model_copy() for e in self._entries]
        return [e.model_copy() for e in self._entries if not e.undone]

    def get_entry(self, entry_id: str) -> Optional[LedgerEntry]:
        for e in self._entries:
            if e.id == entry_id:
                return e.model_copy()
        return None

    def add_entry(
        self,
        staff_id: str,
        staff_name: str,
        entry_type: EntryType,
        entry_date: str,
        amount: int,
        raw_transcript: str,
    ) -> LedgerEntry:
        entry = LedgerEntry(
            id=f"ent_{uuid.uuid4().hex[:10]}",
            staff_id=staff_id,
            staff_name=staff_name,
            entry_type=entry_type,
            entry_date=entry_date,
            amount=int(amount),
            raw_transcript=raw_transcript,
            created_at=datetime.now(timezone.utc).isoformat(),
            undone=False,
        )
        self._entries.append(entry)
        return entry.model_copy()

    def get_last_active_entry(self) -> Optional[LedgerEntry]:
        for e in reversed(self._entries):
            if not e.undone:
                return e.model_copy()
        return None

    def mark_entry_undone(self, entry_id: str) -> Optional[LedgerEntry]:
        for idx, e in enumerate(self._entries):
            if e.id == entry_id:
                updated = e.model_copy(update={"undone": True})
                self._entries[idx] = updated
                return updated.model_copy()
        return None

    def reset_demo(self) -> None:
        self._staff = [s.model_copy() for s in DEFAULT_DEMO_STAFF]
        self._entries = []

    def export_snapshot(self) -> LedgerSnapshot:
        return LedgerSnapshot(
            staff=self.list_staff(),
            entries=self.list_entries(include_undone=True),
        )

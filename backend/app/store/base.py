from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..models import EntryType, LedgerEntry, LedgerSnapshot, StaffMember, WorkerLang


DEFAULT_DEMO_STAFF: list[StaffMember] = [
    StaffMember(
        id="ramesh",
        name="Ramesh",
        role="Driver",
        monthly_salary=24000,
        advance_recovery_monthly=1000,
        worker_lang="hi",
    ),
    StaffMember(
        id="sunita",
        name="Sunita",
        role="Cook",
        monthly_salary=8000,
        advance_recovery_monthly=1000,
        worker_lang="mr",
    ),
    StaffMember(
        id="sunil",
        name="Sunil",
        role="Helper",
        monthly_salary=10000,
        advance_recovery_monthly=1000,
        worker_lang="hi",
    ),
]


class Store(ABC):
    @abstractmethod
    def list_staff(self) -> list[StaffMember]:
        ...

    @abstractmethod
    def get_staff(self, staff_id: str) -> Optional[StaffMember]:
        ...

    @abstractmethod
    def add_staff(
        self,
        name: str,
        role: str,
        monthly_salary: int,
        advance_recovery_monthly: int = 1000,
        worker_lang: WorkerLang = "hi",
    ) -> StaffMember:
        ...

    @abstractmethod
    def list_entries(self, include_undone: bool = False) -> list[LedgerEntry]:
        ...

    @abstractmethod
    def get_entry(self, entry_id: str) -> Optional[LedgerEntry]:
        ...

    @abstractmethod
    def add_entry(
        self,
        staff_id: str,
        staff_name: str,
        entry_type: EntryType,
        entry_date: str,
        amount: int,
        raw_transcript: str,
    ) -> LedgerEntry:
        ...

    @abstractmethod
    def get_last_active_entry(self) -> Optional[LedgerEntry]:
        ...

    @abstractmethod
    def mark_entry_undone(self, entry_id: str) -> Optional[LedgerEntry]:
        ...

    @abstractmethod
    def reset_demo(self) -> None:
        ...

    @abstractmethod
    def export_snapshot(self) -> LedgerSnapshot:
        ...

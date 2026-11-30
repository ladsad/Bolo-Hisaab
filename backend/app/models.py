from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

EntryType = Literal["full_leave", "half_leave", "advance"]
WorkerLang = Literal["hi", "mr", "pa", "en"]
DialogLang = Literal["hi", "en"]
DialogState = Literal[
    "idle",
    "disambiguate_name",
    "ask_field",
    "confirm",
    "confirm_large_advance",
    "correct_field",
    "confirm_undo",
    "confirm_add_staff",
]


class StaffMember(BaseModel):
    id: str
    name: str
    role: str
    monthly_salary: int
    advance_recovery_monthly: int = 1000
    worker_lang: WorkerLang = "hi"


class LedgerEntry(BaseModel):
    id: str
    staff_id: str
    staff_name: str
    entry_type: EntryType
    entry_date: str  # YYYY-MM-DD
    amount: int = 0  # deduction for leave, principal for advance
    raw_transcript: str = ""
    created_at: str = ""
    undone: bool = False


class SalaryBreakdown(BaseModel):
    staff_id: str
    staff_name: str
    role: str
    month: str  # YYYY-MM
    days_in_month: int
    monthly_salary: int
    daily_rate: float
    full_leaves: int
    half_leaves: int
    total_leave_days: float
    leave_deduction: int
    opening_advance_balance: int
    month_advances_taken: int
    total_advance_outstanding: int
    advance_recovery: int
    advance_carry_forward: int
    net_payable: int


class PendingEntryDraft(BaseModel):
    staff_id: Optional[str] = None
    staff_name: Optional[str] = None
    entry_type: Optional[EntryType] = None
    entry_date: Optional[str] = None  # YYYY-MM-DD
    date_inferred_today: bool = False
    amount: Optional[int] = None
    raw_transcript: str = ""
    ambiguous_candidates: list[str] = Field(default_factory=list)
    unknown_staff_name: Optional[str] = None
    new_staff_role: str = "Staff"
    new_staff_salary: Optional[int] = None


class PendingContext(BaseModel):
    state: DialogState = "idle"
    entries: list[PendingEntryDraft] = Field(default_factory=list)
    active_index: int = 0
    missing_field: Optional[str] = None
    undo_entry_id: Optional[str] = None
    noise_count: int = 0


class LedgerSnapshot(BaseModel):
    staff: list[StaffMember] = Field(default_factory=list)
    entries: list[LedgerEntry] = Field(default_factory=list)


class LedgerRequest(BaseModel):
    month: Optional[str] = None
    ledger: Optional[LedgerSnapshot] = None


class TurnRequest(BaseModel):
    utterance: str = ""
    source: Literal["voice", "typed", "chip"] = "voice"
    lang: DialogLang = "hi"
    today: Optional[str] = None  # YYYY-MM-DD from client for deterministic dates
    pending: Optional[PendingContext] = None
    ledger: Optional[LedgerSnapshot] = None


class WorkerMessageVariant(BaseModel):
    lang: WorkerLang
    tts_lang: str
    label: str
    text: str


class WorkerMessageBundle(BaseModel):
    staff_id: str
    staff_name: str
    default_lang: WorkerLang
    variants: dict[WorkerLang, WorkerMessageVariant]


class TurnResponse(BaseModel):
    reply_text: str
    reply_lang: str = "hi-IN"
    state: DialogState
    pending: PendingContext
    card: dict[str, Any] = Field(default_factory=dict)
    saved_entries: list[LedgerEntry] = Field(default_factory=list)
    worker_messages: list[WorkerMessageBundle] = Field(default_factory=list)
    show_fallback_controls: bool = False
    parse_source: str = "rules"
    normalized_text: str = ""
    ledger: Optional[LedgerSnapshot] = None

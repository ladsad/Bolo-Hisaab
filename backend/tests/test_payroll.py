from datetime import date

from backend.app.models import LedgerEntry, StaffMember
from backend.app.payroll import (
    compute_salary_breakdown,
    is_large_advance,
    leave_entry_deduction,
)


def _ramesh() -> StaffMember:
    return StaffMember(
        id="ramesh",
        name="Ramesh",
        role="Driver",
        monthly_salary=24000,
        advance_recovery_monthly=1000,
        worker_lang="hi",
    )


def test_worked_example_from_plan():
    """Ramesh, Rs 24,000 in 30d: daily 800, half 400, 2 leaves -> 1600 cut, 1000 adv -> 21400 net."""
    staff = _ramesh()
    assert leave_entry_deduction(24000, "full_leave", date(2026, 11, 27)) == 800
    assert leave_entry_deduction(24000, "half_leave", date(2026, 11, 27)) == 400

    entries = [
        LedgerEntry(
            id="1", staff_id="ramesh", staff_name="Ramesh",
            entry_type="full_leave", entry_date="2026-11-10", amount=800,
        ),
        LedgerEntry(
            id="2", staff_id="ramesh", staff_name="Ramesh",
            entry_type="full_leave", entry_date="2026-11-14", amount=800,
        ),
        LedgerEntry(
            id="3", staff_id="ramesh", staff_name="Ramesh",
            entry_type="advance", entry_date="2026-11-15", amount=2500,
        ),
    ]
    bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert bd.days_in_month == 30
    assert bd.daily_rate == 800.0
    assert bd.total_leave_days == 2.0
    assert bd.leave_deduction == 1600
    assert bd.advance_recovery == 1000
    assert bd.advance_carry_forward == 1500
    assert bd.net_payable == 21400


def test_advance_carry_forward_across_months():
    staff = _ramesh()
    entries = [
        LedgerEntry(
            id="1", staff_id="ramesh", staff_name="Ramesh",
            entry_type="advance", entry_date="2026-10-05", amount=2500,
        ),
    ]
    oct_bd = compute_salary_breakdown(staff, entries, "2026-10")
    assert oct_bd.advance_recovery == 1000
    assert oct_bd.advance_carry_forward == 1500

    nov_bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert nov_bd.opening_advance_balance == 1500
    assert nov_bd.advance_recovery == 1000
    assert nov_bd.advance_carry_forward == 500

    dec_bd = compute_salary_breakdown(staff, entries, "2026-12")
    assert dec_bd.opening_advance_balance == 500
    assert dec_bd.advance_recovery == 500
    assert dec_bd.advance_carry_forward == 0
    assert dec_bd.net_payable == 23500


def test_undone_entries_excluded():
    staff = _ramesh()
    entries = [
        LedgerEntry(
            id="1", staff_id="ramesh", staff_name="Ramesh",
            entry_type="full_leave", entry_date="2026-11-27", amount=800, undone=True,
        ),
    ]
    bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert bd.total_leave_days == 0.0
    assert bd.leave_deduction == 0
    assert bd.net_payable == 24000


def test_large_advance_guardrail():
    assert is_large_advance(5001, 24000) is True
    assert is_large_advance(5000, 24000) is False
    # For Sunita (salary 8,000), > half (4,000) triggers even if <= 5,000
    assert is_large_advance(4500, 8000) is True
    assert is_large_advance(4000, 8000) is False

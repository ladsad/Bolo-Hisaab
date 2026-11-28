from datetime import date

from backend.app.models import LedgerEntry, StaffMember
from backend.app.payroll import (
    compute_salary_breakdown,
    daily_rate,
    format_rupees,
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


def _entry(
    eid: str,
    entry_type: str,
    entry_date: str,
    amount: int = 0,
    undone: bool = False,
) -> LedgerEntry:
    return LedgerEntry(
        id=eid,
        staff_id="ramesh",
        staff_name="Ramesh",
        entry_type=entry_type,
        entry_date=entry_date,
        amount=amount,
        raw_transcript="test",
        created_at="2026-11-28T10:00:00Z",
        undone=undone,
    )


def test_worked_example_november_30_days():
    """Ramesh: 24,000/mo in 30-day month -> 800/day, 400 half-day; 2 leaves + 2,500 advance -> 21,400 net, 1,500 carry."""
    staff = _ramesh()
    entries = [
        _entry("1", "full_leave", "2026-11-10"),
        _entry("2", "full_leave", "2026-11-14"),
        _entry("3", "advance", "2026-11-15", amount=2500),
    ]
    bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert bd.days_in_month == 30
    assert bd.daily_rate == 800.0
    assert bd.total_leave_days == 2.0
    assert bd.leave_deduction == 1600
    assert bd.month_advances_taken == 2500
    assert bd.advance_recovery == 1000
    assert bd.advance_carry_forward == 1500
    assert bd.net_payable == 21400


def test_half_leave_and_undone_ignored():
    staff = _ramesh()
    entries = [
        _entry("1", "half_leave", "2026-11-20"),
        _entry("2", "full_leave", "2026-11-21", undone=True),
    ]
    bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert bd.total_leave_days == 0.5
    assert bd.leave_deduction == 400
    assert bd.net_payable == 23600


def test_advance_carry_forward_across_months():
    staff = _ramesh()
    entries = [
        _entry("1", "advance", "2026-10-05", amount=2500),
    ]
    oct_bd = compute_salary_breakdown(staff, entries, "2026-10")
    assert oct_bd.advance_recovery == 1000
    assert oct_bd.advance_carry_forward == 1500

    nov_bd = compute_salary_breakdown(staff, entries, "2026-11")
    assert nov_bd.opening_advance_balance == 1500
    assert nov_bd.advance_recovery == 1000
    assert nov_bd.advance_carry_forward == 500
    assert nov_bd.net_payable == 23000

    dec_bd = compute_salary_breakdown(staff, entries, "2026-12")
    assert dec_bd.opening_advance_balance == 500
    assert dec_bd.advance_recovery == 500
    assert dec_bd.advance_carry_forward == 0
    assert dec_bd.net_payable == 23500


def test_large_advance_thresholds():
    # > 5000 triggers even if <= half salary
    assert is_large_advance(5500, 24000) is True
    assert is_large_advance(5000, 24000) is False
    # > half salary triggers even if <= 5000 (Sunita salary 8000 -> half is 4000)
    assert is_large_advance(4500, 8000) is True
    assert is_large_advance(4000, 8000) is False


def test_leave_entry_deduction_and_rupee_formatting():
    assert daily_rate(24000, 2026, 11) == 800.0
    assert leave_entry_deduction(24000, "full_leave", date(2026, 11, 27)) == 800
    assert leave_entry_deduction(24000, "half_leave", date(2026, 11, 27)) == 400
    assert leave_entry_deduction(8000, "full_leave", date(2026, 11, 27)) == 267
    assert format_rupees(22400) == "22,400"
    assert format_rupees(125000) == "1,25,000"
    assert format_rupees(266.67) == "266.67"

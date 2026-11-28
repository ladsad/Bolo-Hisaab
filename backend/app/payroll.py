from __future__ import annotations

import calendar
from datetime import date
from typing import Iterable

from .models import LedgerEntry, SalaryBreakdown, StaffMember

LARGE_ADVANCE_THRESHOLD = 5000


def days_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def daily_rate(monthly_salary: int, year: int, month: int) -> float:
    return monthly_salary / days_in_month(year, month)


def leave_entry_deduction(
    monthly_salary: int,
    entry_type: str,
    entry_date: date,
) -> int:
    rate = daily_rate(monthly_salary, entry_date.year, entry_date.month)
    if entry_type == "full_leave":
        return int(round(rate))
    if entry_type == "half_leave":
        return int(round(rate / 2.0))
    return 0


def is_large_advance(amount: int, monthly_salary: int) -> bool:
    return amount > LARGE_ADVANCE_THRESHOLD or amount > (monthly_salary / 2.0)


def format_rupees(amount: int | float) -> str:
    """Format integer/float rupees using Indian digit grouping (e.g. 1,25,000)."""
    neg = amount < 0
    val = abs(amount)
    if float(val).is_integer():
        whole = str(int(round(val)))
        frac = ""
    else:
        whole, frac_part = f"{val:.2f}".split(".")
        frac = f".{frac_part}"
    if len(whole) > 3:
        last3 = whole[-3:]
        rest = whole[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        whole = ",".join(groups) + "," + last3
    return f"{'-' if neg else ''}{whole}{frac}"


def _month_key(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _parse_month(month_str: str) -> tuple[int, int]:
    parts = month_str.split("-")
    return int(parts[0]), int(parts[1])


def _next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def compute_salary_breakdown(
    staff: StaffMember,
    entries: Iterable[LedgerEntry],
    target_month: str,  # YYYY-MM
) -> SalaryBreakdown:
    """Compute salary breakdown and month-by-month advance carry-forward.

    Iterates chronologically from the earliest active entry month through target_month,
    capping each month's recovery at min(outstanding, advance_recovery_monthly, payable_after_leave)
    and carrying any remaining advance balance into the next month.
    """
    target_year, target_mon = _parse_month(target_month)
    staff_entries = [
        e for e in entries if e.staff_id == staff.id and not e.undone
    ]

    # Group active entries by YYYY-MM up through target_month
    by_month: dict[str, list[LedgerEntry]] = {}
    earliest_month: tuple[int, int] = (target_year, target_mon)
    for entry in staff_entries:
        ym = entry.entry_date[:7]
        ey, em = _parse_month(ym)
        if (ey, em) > (target_year, target_mon):
            continue
        by_month.setdefault(ym, []).append(entry)
        if (ey, em) < earliest_month:
            earliest_month = (ey, em)

    # Simulate carry-forward month-by-month from earliest active entry to target_month
    cur_y, cur_m = earliest_month
    carry_balance = 0

    final_breakdown: SalaryBreakdown | None = None
    while (cur_y, cur_m) <= (target_year, target_mon):
        ym_key = f"{cur_y:04d}-{cur_m:02d}"
        month_list = by_month.get(ym_key, [])
        dim = days_in_month(cur_y, cur_m)
        rate = staff.monthly_salary / dim

        full_leaves = sum(1 for e in month_list if e.entry_type == "full_leave")
        half_leaves = sum(1 for e in month_list if e.entry_type == "half_leave")
        total_leave_days = full_leaves + 0.5 * half_leaves
        leave_deduction = int(round(total_leave_days * rate))

        month_advances = sum(e.amount for e in month_list if e.entry_type == "advance")
        opening_balance = carry_balance
        total_outstanding = opening_balance + month_advances

        payable_after_leave = max(0, staff.monthly_salary - leave_deduction)
        recovery_cap = max(0, staff.advance_recovery_monthly)
        advance_recovery = min(total_outstanding, recovery_cap, payable_after_leave)
        advance_carry_forward = max(0, total_outstanding - advance_recovery)
        net_payable = max(0, payable_after_leave - advance_recovery)

        if (cur_y, cur_m) == (target_year, target_mon):
            final_breakdown = SalaryBreakdown(
                staff_id=staff.id,
                staff_name=staff.name,
                role=staff.role,
                month=ym_key,
                days_in_month=dim,
                monthly_salary=staff.monthly_salary,
                daily_rate=round(rate, 2),
                full_leaves=full_leaves,
                half_leaves=half_leaves,
                total_leave_days=total_leave_days,
                leave_deduction=leave_deduction,
                opening_advance_balance=opening_balance,
                month_advances_taken=month_advances,
                total_advance_outstanding=total_outstanding,
                advance_recovery=advance_recovery,
                advance_carry_forward=advance_carry_forward,
                net_payable=net_payable,
            )

        carry_balance = advance_carry_forward
        cur_y, cur_m = _next_month(cur_y, cur_m)

    assert final_breakdown is not None
    return final_breakdown

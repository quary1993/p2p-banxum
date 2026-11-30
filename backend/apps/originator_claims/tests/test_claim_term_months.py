"""IP of Webby-Soft SRL. QA 2026-11-30: a claim with 18 monthly payments showed "Duration
19 months". The duration is the period the remaining payments cover, in calendar months."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from backend.apps.originator_claims.services import _covered_term_months


def _monthly_rows(first_due: date, count: int) -> list[SimpleNamespace]:
    rows = []
    start = (
        date(first_due.year, first_due.month - 1, first_due.day)
        if first_due.month > 1
        else date(first_due.year - 1, 12, first_due.day)
    )
    due = first_due
    for _ in range(count):
        rows.append(SimpleNamespace(accrual_start_date=start, due_date=due))
        start = due
        month = due.month % 12 + 1
        due = date(due.year + (due.month == 12), month, due.day)
    return rows


# The QA schedule: 18 payments, 20 Dec 2026 to 20 May 2028.
ROWS = _monthly_rows(date(2026, 12, 20), 18)
MATURITY = date(2028, 5, 20)


def test_the_qa_schedule_has_18_payments() -> None:
    assert ROWS[0].accrual_start_date == date(2026, 11, 20)
    assert ROWS[-1].due_date == MATURITY


@pytest.mark.parametrize(
    "as_of", [date(2026, 11, 1), date(2026, 11, 15), date(2026, 11, 30), date(2026, 12, 19)]
)
def test_18_monthly_payments_are_18_months_on_any_day_before_the_first(as_of: date) -> None:
    # Remaining days / 30 rounded up gave 19 for 1 and 15 November (565 and 552 days).
    assert _covered_term_months(ROWS, maturity_date=MATURITY, as_of_date=as_of) == 18


def test_a_paid_installment_shortens_the_duration_by_one_month() -> None:
    assert _covered_term_months(ROWS, maturity_date=MATURITY, as_of_date=date(2026, 12, 20)) == 17
    assert _covered_term_months(ROWS, maturity_date=MATURITY, as_of_date=date(2028, 5, 1)) == 1


def test_month_ends_and_a_started_month() -> None:
    end_of_month = [
        SimpleNamespace(accrual_start_date=date(2027, 1, 31), due_date=date(2027, 2, 28))
    ]
    assert (
        _covered_term_months(
            end_of_month, maturity_date=date(2027, 2, 28), as_of_date=date(2027, 2, 1)
        )
        == 1
    )
    started = [SimpleNamespace(accrual_start_date=date(2027, 1, 10), due_date=date(2027, 4, 20))]
    assert (
        _covered_term_months(started, maturity_date=date(2027, 4, 20), as_of_date=date(2027, 2, 1))
        == 4
    )


def test_a_matured_claim_reports_one_month() -> None:
    assert _covered_term_months(ROWS, maturity_date=MATURITY, as_of_date=date(2028, 6, 1)) == 1

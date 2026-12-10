"""IP of Webby-Soft SRL. Register 04.17 and 06.4 (owner, 10 December 2026).

A campaign expires at 23:59 Europe/Zurich on its funding deadline. The Closing deadline, also
the final disbursement deadline, is the funding deadline plus the
payout margin in settlement days of the loan's currency (setting
``funding.payout_margin_business_days``, default 5). The loan API returns both.
"""

from __future__ import annotations

from datetime import date
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest
from django.db.models import Model
from django.test import Client

from backend.apps.marketplace_primary.tests.test_primary_marketplace import (  # noqa: F401
    _approve_financial_access,
    _create_published_loan,
    admin_user,
    investor,
)
from backend.apps.platform_core.domain.funding import campaign_expires_at, closing_deadline
from backend.apps.platform_core.domain.settlement_calendar import SettlementDays
from backend.apps.platform_core.models import PlatformSetting
from backend.apps.platform_core.services.settlement_calendar import loan_closing_deadline


def test_the_campaign_expires_at_23_59_zurich_time_on_the_funding_deadline() -> None:
    expiry = campaign_expires_at(date(2026, 12, 18))
    assert expiry.tzinfo == ZoneInfo("Europe/Zurich")
    assert (expiry.year, expiry.month, expiry.day, expiry.hour, expiry.minute) == (
        2026,
        12,
        18,
        23,
        59,
    )
    # In winter Zurich is UTC+1.
    assert expiry.isoformat() == "2026-12-18T23:59:00+01:00"


def test_the_closing_deadline_counts_settlement_days_after_the_close() -> None:
    weekdays = SettlementDays.from_dates([])
    # Funding deadline Friday 18 December; the close is Saturday 19; three settlement days
    # after it: Monday 21, Tuesday 22, Wednesday 23.
    assert closing_deadline(
        funding_deadline=date(2026, 12, 18),
        calendar=weekdays,
        payout_margin_business_days=3,
    ) == date(2026, 12, 23)
    # A holiday in between moves it one day later.
    with_holiday = SettlementDays.from_dates([date(2026, 12, 22)])
    assert closing_deadline(
        funding_deadline=date(2026, 12, 18),
        calendar=with_holiday,
        payout_margin_business_days=3,
    ) == date(2026, 12, 24)


@pytest.mark.django_db
def test_the_closing_deadline_follows_the_payout_margin_setting() -> None:
    # CHF calendar: 25 and 26 December are closed days.
    assert loan_closing_deadline(date(2026, 12, 7), "EUR") == date(2026, 12, 14)
    assert loan_closing_deadline(date(2026, 12, 18), "CHF") == date(2026, 12, 28)
    PlatformSetting.objects.update_or_create(
        key="funding.payout_margin_business_days",
        defaults={"value": 3, "description": "Payout margin"},
    )
    assert loan_closing_deadline(date(2026, 12, 18), "CHF") == date(2026, 12, 23)
    assert loan_closing_deadline(None, "CHF") is None


@pytest.mark.django_db
def test_the_loan_api_returns_the_campaign_expiry_and_the_closing_deadline(
    admin_user: Model,  # noqa: F811
    investor: Model,  # noqa: F811
) -> None:
    _approve_financial_access(investor)
    loan = _create_published_loan(admin_user, funding_deadline=date(2026, 12, 18))
    client = Client()
    client.force_login(cast(Any, investor))
    detail = client.get(f"/api/v1/marketplace/primary/loans/{loan.pk}/")
    assert detail.status_code == 200, detail.content
    body = detail.json()
    assert body["funding_deadline"] == "2026-12-18"
    assert body["campaign_expires_at"] == "2026-12-18T23:59:00+01:00"
    assert body["closing_deadline"] == "2026-12-28"

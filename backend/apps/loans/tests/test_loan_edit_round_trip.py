"""IP of Webby-Soft SRL. QA 2026-12-04: what an admin saves in the loan "Edit" form is stored
and comes back.

The test sends every stored field of the loan edit request for a draft and reads the loan
again from the admin list (the list gives the record to the "Edit" form). A new field of the
request must get a value in ``EDIT_VALUES`` (or a place in ``NOT_STORED``).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any, cast

import pytest
from django.db.models import Model
from django.test import Client
from django.utils import timezone
from freezegun import freeze_time

from backend.apps.loans.api.serializers import LoanUpdateRequestSerializer
from backend.apps.loans.models import (
    CollateralType,
    Loan,
    LoanPurpose,
    PaymentFrequency,
    RepaymentType,
    RiskRating,
)
from backend.apps.loans.tests.test_loans import _borrower, admin_user  # noqa: F401

LOANS_URL = "/api/v1/loans/admin/loans/"


def _edit_values() -> dict[str, Any]:
    today = timezone.localdate()
    return {
        "title": "Edited loan",
        "investor_summary": "Edited summary.",
        "purpose": LoanPurpose.BRIDGE_FINANCING,
        "purpose_description": "Bridge until the sale of a property.",
        "principal_minor": 2400_00,
        "interest_rate_bps": 1150,
        "term_months": 9,
        "repayment_type": RepaymentType.INTEREST_ONLY_THEN_AMORTIZING,
        "interest_only_months": 3,
        "loan_start_date": (today + timedelta(days=30)).isoformat(),
        "funding_deadline": (today + timedelta(days=25)).isoformat(),
        "collateral_type": CollateralType.REAL_ESTATE,
        "collateral_value_minor": 5000_00,
        "collateral_description": "Apartment building in Zug.",
        "risk_rating": RiskRating.BBB,
        "borrower_success_fee_bps": 250,
        "lender_payment_fee_minor": 0,
        "default_penalty_interest_bps": 0,
        "recovery_fee_bps": 0,
        "minimum_subscription_bps": 6500,
        # Investor GTC v3.37 clause 22.2 (2026-12-07).
        "swiss_tax_residents_only": True,
        "payment_frequency": PaymentFrequency.QUARTERLY,
        "grace_business_days": 2,
        "penalty_daily_rate_percent": "0.0700",
        "penalty_investor_share_bps": 8000,
    }


# Instructions, event text and the fields of refinancing (new refinancing loans are disabled).
NOT_STORED = {
    "is_refinancing",
    "original_principal_minor",
    "original_interest_rate_bps",
    "original_term_months",
    "original_repayment_type",
    "original_interest_only_months",
    "original_loan_start_date",
    "manual_schedule_rows",
    "investor_message",
    "note",
}


def _create_draft(client: Client, admin: Model) -> str:
    borrower = _borrower(admin)
    response = client.post(
        LOANS_URL,
        data={
            "borrower_id": str(borrower.pk),
            "title": "New loan",
            "investor_summary": "New summary.",
            "purpose": LoanPurpose.WORKING_CAPITAL,
            "principal_minor": 1500_00,
            "currency": "CHF",
            "interest_rate_bps": 1000,
            "term_months": 6,
            "repayment_type": RepaymentType.EQUAL_INSTALLMENTS,
            "collateral_type": CollateralType.REAL_ESTATE,
            "collateral_value_minor": 3000_00,
            "risk_rating": RiskRating.A,
        },
        content_type="application/json",
    )
    assert response.status_code == 201, response.content
    return str(response.json()["id"])


def _listed_loan(client: Client, loan_id: str) -> dict[str, Any]:
    response = client.get(LOANS_URL)
    assert response.status_code == 200, response.content
    return next(row for row in response.json() if row["id"] == loan_id)


@pytest.mark.django_db
def test_non_schedule_edit_preserves_the_installments_and_historical_deadline(
    client: Client,
    admin_user: Model,  # noqa: F811
) -> None:
    with freeze_time("2026-12-01 10:00:00"):
        client.force_login(cast(Any, admin_user))
        loan_id = _create_draft(client, admin_user)
        url = f"{LOANS_URL}{loan_id}/"
        changed = client.patch(
            url, {"payment_frequency": "quarterly"}, content_type="application/json"
        )
        assert changed.status_code == 200, changed.content
        loan = Loan.objects.get(pk=loan_id)
        version, first_due = loan.schedule_version, loan.first_payment_date
        rows = list(loan.installments.order_by("pk").values())
        payload = {
            field: changed.json()[field]
            for field in (
                "principal_minor",
                "interest_rate_bps",
                "term_months",
                "repayment_type",
                "loan_start_date",
                "funding_deadline",
                "payment_frequency",
                "grace_business_days",
            )
        }
    with freeze_time("2027-03-01 10:00:00"):
        client.force_login(cast(Any, admin_user))
        updated = client.patch(
            url, {**payload, "penalty_investor_share_bps": 8001}, content_type="application/json"
        )
    assert updated.status_code == 200, updated.content
    loan.refresh_from_db()
    assert loan.penalty_investor_share_bps == 8001
    assert (loan.schedule_version, loan.first_payment_date) == (version, first_due)
    assert list(loan.installments.order_by("pk").values()) == rows


@pytest.mark.django_db
def test_every_field_of_the_loan_edit_request_is_stored(
    client: Client,
    admin_user: Model,  # noqa: F811
) -> None:
    values = _edit_values()
    request_fields = set(LoanUpdateRequestSerializer().fields)
    assert request_fields == set(values) | NOT_STORED, (
        "The loan edit request changed. Give each new stored field a value in _edit_values() "
        "so that this test proves it is saved."
    )
    client.force_login(cast(Any, admin_user))
    loan_id = _create_draft(client, admin_user)

    response = client.patch(f"{LOANS_URL}{loan_id}/", data=values, content_type="application/json")

    assert response.status_code == 200, response.content
    stored = Loan.objects.get(id=loan_id)
    listed = _listed_loan(client, loan_id)
    for field, value in values.items():
        stored_value = getattr(stored, field)
        if field in {"loan_start_date", "funding_deadline"}:
            stored_value = stored_value.isoformat()
        if field == "penalty_daily_rate_percent":
            stored_value = f"{stored_value:.4f}"
        assert stored_value == value, f"{field} is not stored"
        assert str(listed[field]) == str(value), f"{field} does not come back to the admin list"

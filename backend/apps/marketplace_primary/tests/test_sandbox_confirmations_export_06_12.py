"""IP of Webby-Soft SRL. Register 06.12 (owner, 10 December 2026): the admin export of the
sandbox notice confirmations of one loan."""

from __future__ import annotations

import csv
import io
from typing import Any, cast

import pytest
from django.db.models import Model
from django.test import Client

from backend.apps.marketplace_primary.services import (
    CreatePrimaryInvestmentOrderCommand,
    create_primary_investment_order,
)
from backend.apps.marketplace_primary.tests.test_primary_marketplace import (  # noqa: F401
    _approve_financial_access,
    _create_and_allocate_order,
    _create_published_loan,
    _declare_deposit,
    admin_user,
    investor,
)


@pytest.mark.django_db
def test_the_admin_exports_the_sandbox_confirmations_of_a_loan(
    admin_user: Model,  # noqa: F811
    investor: Model,  # noqa: F811
) -> None:
    _approve_financial_access(investor)
    # A name that looks like a spreadsheet formula is exported as text.
    cast(Any, type(investor)).objects.filter(pk=investor.pk).update(full_name="=HYPERLINK(1)")
    loan = _create_published_loan(admin_user)
    investor.refresh_from_db()
    _declare_deposit(admin_user, investor)
    confirmed = _create_and_allocate_order(
        investor=investor,
        loan=loan,
        amount_minor=10_000_00,
        idempotency_prefix="sandbox-export-confirmed",
    )
    cast(Any, type(investor)).objects.filter(pk=investor.pk).update(full_name="New name")
    create_primary_investment_order(
        CreatePrimaryInvestmentOrderCommand(
            actor=investor,
            loan_id=str(loan.pk),
            amount_minor=5_000_00,
            idempotency_key="sandbox-export-other",
        )
    )
    url = f"/api/v1/marketplace/primary/admin/loans/{loan.pk}/sandbox-confirmations.csv"
    client = Client()
    client.force_login(cast(Any, admin_user))
    response = client.get(url)
    assert response.status_code == 200, response.content
    rows = list(csv.DictReader(io.StringIO(response.content.decode())))
    assert [row["order_id"] for row in rows] == [str(confirmed.id)]
    assert rows[0]["sandbox_notice_version"] == confirmed.metadata["sandbox_notice_version"]
    assert (
        rows[0]["sandbox_notice_confirmed_at"] == confirmed.metadata["sandbox_notice_confirmed_at"]
    )
    assert rows[0]["sandbox_notice_text"]
    assert rows[0]["evidence_source"] == "confirmed at allocation"
    assert rows[0]["investor_account_id"] == str(cast(Any, investor).investor_reference)
    assert rows[0]["investor_name"] == "'=HYPERLINK(1)"

    client.force_login(cast(Any, investor))
    assert client.get(url).status_code == 400

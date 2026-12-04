# IP of Webby-Soft SRL.
"""One identity across entity edits, loan publication, originator offers and creditor records."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
from django.db import connection, connections, transaction
from django.test import Client

from backend.apps.entities.models import BorrowerEntity, BorrowerEntityEvent
from backend.apps.entities.services import UpdateBorrowerEntityCommand, update_borrower_entity
from backend.apps.loans.services import (
    LoanValidationError,
    PublishLoanCommand,
    create_loan,
    publish_loan,
)
from backend.apps.loans.tests.test_loans import _borrower, _loan_command
from backend.apps.marketplace_primary import creditor_regime as regimes
from backend.apps.marketplace_primary.investor_limit import REGIME_LOAN_STATUSES
from backend.apps.marketplace_primary.tests.test_primary_marketplace import _create_published_loan
from backend.apps.marketplace_primary.tests.test_swiss_creditor_audit_s6 import (
    _debt,
    _entities_regimes,
)
from backend.apps.marketplace_primary.tests.test_swiss_creditor_modes_18_9 import admin_user
from backend.apps.originator_claims.tests.test_originator_accrued_price_18_7 import (
    _create as make_claim,
)
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.services.currencies import seed_launch_currencies
from backend.apps.platform_core.tests.swiss_uid import next_test_uid

__all__ = ["admin_user"]


@pytest.mark.django_db
@pytest.mark.parametrize("status", REGIME_LOAN_STATUSES)
def test_uid_and_swiss_status_cannot_be_removed_on_live_financing(
    admin_user: Any, client: Client, status: str
) -> None:
    client.force_login(admin_user)
    loan: Any = _create_published_loan(admin_user, principal_minor=120_000_00)
    loan.status = status
    loan.save(update_fields=["status"])
    uid = loan.borrower.uid
    _debt(admin_user, uid)
    today = business_date(now_utc())
    other_uid = next_test_uid()
    url = f"/api/v1/entities/admin/borrowers/{loan.borrower_id}/"
    count = BorrowerEntityEvent.objects.filter(borrower_id=loan.borrower_id).count()
    for rejected in [
        {"uid": other_uid},
        {"uid": ""},
        {"country": "DE"},
        {"country": "", "uid": "", "city": "Wrong"},
    ]:
        response = client.patch(url, rejected, content_type="application/json")
        assert response.status_code == 400
        assert "financing or an external debt is open" in response.json()["detail"]
    loan.borrower.refresh_from_db()
    assert (loan.borrower.uid, loan.borrower.country, loan.borrower.city) == (uid, "CH", "")
    assert BorrowerEntityEvent.objects.filter(borrower_id=loan.borrower_id).count() == count
    assert regimes.borrower_total_chf_minor(uid, on=today) == 170_000_00
    assert regimes.borrower_total_chf_minor(other_uid, on=today) == 0
    assert (
        client.patch(
            url, {"country": "Suisse", "city": "Zug"}, content_type="application/json"
        ).status_code
        == 200
    )


@pytest.mark.django_db
def test_missing_uid_can_be_repaired_but_swiss_status_cannot_be_cleared(
    admin_user: Any, client: Client
) -> None:
    client.force_login(admin_user)
    loan: Any = _create_published_loan(admin_user)
    BorrowerEntity.objects.filter(pk=loan.borrower_id).update(uid="")
    url = f"/api/v1/entities/admin/borrowers/{loan.borrower_id}/"
    assert client.patch(url, {"country": ""}, content_type="application/json").status_code == 400
    uid = next_test_uid()
    assert client.patch(url, {"uid": uid}, content_type="application/json").status_code == 200
    assert regimes.require_valid_uid(loan) == uid
    assert (
        regimes.borrower_total_chf_minor(uid, on=business_date(now_utc())) == loan.principal_minor
    )


@pytest.mark.django_db
def test_draft_waits_for_outstanding_debt_and_other_financings_of_same_uid(
    admin_user: Any, client: Client
) -> None:
    client.force_login(admin_user)
    borrower: Any = _borrower(admin_user)
    create_loan(_loan_command(admin_user, borrower))
    today = business_date(now_utc())
    uid = borrower.uid
    other = {"uid": next_test_uid()}
    url = f"/api/v1/entities/admin/borrowers/{borrower.pk}/"
    debt = _debt(admin_user, uid, creditor_is_bank=True)
    assert client.patch(url, other, content_type="application/json").status_code == 400
    _entities_regimes.end_external_debt(actor=admin_user, debt_id=str(debt.pk), ended_on=today)
    claim = make_claim(
        admin_user,
        today=today,
        suffix="identity",
        snapshot={
            "country": "CH",
            "uid": uid,
            "underlying_financing_id": "identity-claim",
        },
    )
    assert claim.profile.borrower_uid == uid
    assert client.patch(url, other, content_type="application/json").status_code == 400
    claim.loan.status = "repaid"
    claim.loan.save(update_fields=["status"])
    assert client.patch(url, other, content_type="application/json").status_code == 200


@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks.")
@pytest.mark.django_db(transaction=True)
def test_publication_reads_the_identity_after_a_concurrent_draft_edit(admin_user: Any) -> None:
    seed_launch_currencies()
    borrower: Any = _borrower(admin_user)
    loan = create_loan(_loan_command(admin_user, borrower))
    reading_borrower = Event()

    def publish() -> None:
        def watch(execute: Any, sql: str, params: Any, many: bool, context: Any) -> Any:
            if "entities_borrowerentity" in sql and "FOR NO KEY UPDATE" in sql:
                reading_borrower.set()
            return execute(sql, params, many, context)

        try:
            with connection.execute_wrapper(watch):
                publish_loan(PublishLoanCommand(actor=admin_user, loan_id=str(loan.pk)))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            update_borrower_entity(
                UpdateBorrowerEntityCommand(actor=admin_user, borrower_id=str(borrower.pk), uid="")
            )
            pending = pool.submit(publish)
            assert reading_borrower.wait(10), "Publication did not lock the borrower."
        with pytest.raises(LoanValidationError, match="needs its UID"):
            pending.result(timeout=10)
    loan.refresh_from_db()
    assert loan.status == "draft"

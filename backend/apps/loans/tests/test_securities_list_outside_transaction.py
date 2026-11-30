"""IP of Webby-Soft SRL. Regression S09 (2026-11-27): the Securities list of a loan runs outside
a transaction (no ATOMIC_REQUESTS). PostgreSQL refuses SELECT ... FOR UPDATE there, so the
list failed and the admin saw "No security is recorded yet". transaction=True runs the request
without the test's wrapping transaction, like production."""

from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest
from django.db import connection
from django.test import Client

from backend.apps.loans.models import LoanDocument
from backend.apps.loans.services import create_loan
from backend.apps.loans.tests.test_loans import _borrower, _loan_command, admin_user
from backend.apps.platform_core.models import StoredFile
from backend.apps.platform_core.services.currencies import seed_launch_currencies

__all__ = ["admin_user"]

pytestmark = pytest.mark.django_db(transaction=True)


def test_the_securities_list_loads_outside_a_transaction_with_the_loan_documents(
    admin_user: Any,
) -> None:
    if connection.vendor != "postgresql":
        pytest.skip("Only PostgreSQL enforces row locks; SQLite cannot flush append-only rows.")
    seed_launch_currencies()
    loan = create_loan(_loan_command(admin_user, _borrower(admin_user)))
    content = b"%PDF-1.4 land register"
    stored = StoredFile.objects.create(
        storage_key=f"loans/{loan.pk}/land.pdf",
        original_filename="land.pdf",
        content_type="application/pdf",
        size_bytes=len(content),
        checksum_sha256=hashlib.sha256(content).hexdigest(),
        scan_status="clean",
        owner_type="loan",
        owner_id=str(loan.pk),
    )
    document = LoanDocument.objects.create(
        loan=loan,
        stored_file=stored,
        display_name="Land register extract",
        document_type="land_register_extract",
        created_by_admin_id=admin_user.pk,
    )
    client = Client()
    client.force_login(admin_user)

    response = client.get(f"/api/v1/loans/admin/loans/{loan.id}/securities/")

    assert response.status_code == 200, response.content
    body = response.json()
    assert [item["security_type"] for item in body["securities"]] == ["real_estate"]
    assert body["borrower_documents"] == [
        {
            "id": str(document.id),
            "display_name": "Land register extract",
            "source": "loan",
            "checked": True,
        }
    ]
    proofs = client.get(f"/api/v1/loans/admin/loans/{loan.id}/security-proofs/").json()
    assert proofs[0]["security_type_label"] == "Real estate"
    assert proofs[0]["is_main"] is True
    assert proofs[0]["value_minor"] == 240000
    assert json.dumps(proofs)

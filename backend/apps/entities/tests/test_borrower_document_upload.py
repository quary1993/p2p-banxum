"""IP of Webby-Soft SRL. QA 2026-12-07: upload a file to the credit file of a borrower.

Credit file > Documents had no upload control. An admin now uploads a file with its library
details; the file waits for its check (security review G-1) and only then is shown to investors.
Financial years and facilities link it as their source document.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, cast

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import Model
from django.test import Client

from backend.apps.entities.credit_file import investor_credit_file
from backend.apps.entities.models import BorrowerDocument, BorrowerEntity
from backend.apps.entities.services import (
    CreateBorrowerEntityCommand,
    borrower_investor_disclosure,
    create_borrower_entity,
)
from backend.apps.entities.tests.test_borrowers import admin_user, investor
from backend.apps.platform_core.models import AuditEvent

__all__ = ["admin_user", "investor"]

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.4 synthetic annual financial statements"


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = str(tmp_path)


def _client(user: Model) -> Client:
    client = Client()
    client.force_login(cast(Any, user))
    return client


def _borrower(admin_user: Model) -> BorrowerEntity:
    return create_borrower_entity(
        CreateBorrowerEntityCommand(
            actor=admin_user, legal_name="Upload Works AG", year_founded=2010, country="CH"
        )
    )


def _upload(user: Model, borrower: BorrowerEntity, content: bytes = PDF, **extra: Any) -> Any:
    data: dict[str, Any] = {
        "file": SimpleUploadedFile("Annual statements 2025.pdf", content),
        "display_name": "Annual financial statements 2025",
        "document_type": "financials",
        "investor_visible": "true",
        "category": "Financial statements",
        "document_date": "2026-03-31",
        "period_label": "FY 2025",
        "issuer": "Audit Partners AG",
        "version": "1.0",
        "document_status": "Signed",
        **extra,
    }
    return _client(user).post(
        f"/api/v1/entities/admin/borrowers/{borrower.pk}/documents/upload/", data=data
    )


def test_an_uploaded_document_keeps_its_details_and_waits_for_its_check(
    admin_user: Model,
) -> None:
    borrower = _borrower(admin_user)

    response = _upload(admin_user, borrower)

    assert response.status_code == 201, response.content
    body = response.json()
    assert body["display_name"] == "Annual financial statements 2025"
    assert body["document_type"] == "financials"
    assert body["investor_visible"] is True
    assert (body["category"], body["document_date"], body["period_label"]) == (
        "Financial statements",
        "2026-03-31",
        "FY 2025",
    )
    assert (body["issuer"], body["version"], body["document_status"]) == (
        "Audit Partners AG",
        "1.0",
        "Signed",
    )
    assert body["checked"] is False
    assert body["checksum_sha256"] == hashlib.sha256(PDF).hexdigest()
    assert body["size_bytes"] == len(PDF)
    document = BorrowerDocument.objects.select_related("stored_file").get(id=body["id"])
    assert document.stored_file.owner_type == "borrower"
    assert document.stored_file.owner_id == str(borrower.pk)
    assert AuditEvent.objects.filter(action="borrower.document_added").exists()
    # The list of the credit file shows it (with its details) at once.
    listed = _client(admin_user).get(f"/api/v1/entities/admin/borrowers/{borrower.pk}/documents/")
    assert [row["id"] for row in listed.json()] == [body["id"]]
    assert listed.json()[0]["period_label"] == "FY 2025"
    # Not shown to investors before its check.
    assert "documents" not in borrower_investor_disclosure(borrower)


def test_the_check_needs_the_sha256_of_the_uploaded_file(admin_user: Model) -> None:
    borrower = _borrower(admin_user)
    document_id = _upload(admin_user, borrower).json()["id"]
    url = f"/api/v1/entities/admin/borrowers/{borrower.pk}/documents/{document_id}/check/"
    client = _client(admin_user)

    wrong = client.post(
        url,
        data={"note": "Scanned with the office scanner.", "checksum_sha256": "0" * 64},
        content_type="application/json",
    )
    short_note = client.post(
        url,
        data={"note": "ok", "checksum_sha256": hashlib.sha256(PDF).hexdigest()},
        content_type="application/json",
    )
    checked = client.post(
        url,
        data={
            "note": "Scanned with the office scanner.",
            "checksum_sha256": hashlib.sha256(PDF).hexdigest().upper(),
        },
        content_type="application/json",
    )

    assert wrong.status_code == 400
    assert "SHA-256" in wrong.json()["detail"]
    assert short_note.status_code == 400
    assert checked.status_code == 200, checked.content
    assert checked.json()["checked"] is True
    assert AuditEvent.objects.filter(action="borrower.document_check_confirmed").count() == 1
    assert [row["display_name"] for row in borrower_investor_disclosure(borrower)["documents"]] == [
        "Annual financial statements 2025"
    ]


def test_a_financial_year_and_a_facility_name_the_uploaded_document(admin_user: Model) -> None:
    borrower = _borrower(admin_user)
    document_id = _upload(admin_user, borrower).json()["id"]
    client = _client(admin_user)

    year = client.post(
        f"/api/v1/entities/admin/borrowers/{borrower.pk}/financial-years/",
        data={
            "year": 2025,
            "period_end": "2025-12-31",
            "currency": "CHF",
            "source_document_id": document_id,
            "amounts": {"revenue_minor": 1_000_000_00},
        },
        content_type="application/json",
    )
    facility = client.post(
        f"/api/v1/entities/admin/borrowers/{borrower.pk}/debt-facilities/",
        data={
            "facility_type": "Property loan",
            "currency": "CHF",
            "balance_minor": 500_000_00,
            "as_at": "2025-12-31",
            "source_document_id": document_id,
        },
        content_type="application/json",
    )

    assert year.status_code == 201, year.content
    assert year.json()["source_document"]["id"] == document_id
    assert facility.status_code == 201, facility.content
    assert facility.json()["source_document"]["id"] == document_id
    document = BorrowerDocument.objects.select_related("stored_file").get(pk=document_id)
    check_url = f"/api/v1/entities/admin/borrowers/{borrower.pk}/documents/{document_id}/check/"
    check = {"note": "Original file scanned.", "checksum_sha256": hashlib.sha256(PDF).hexdigest()}

    def sources() -> list[Any]:
        data = investor_credit_file(borrower)
        return [data[name][0]["source_document"] for name in ("financial_years", "debt_facilities")]

    assert sources() == [None, None]
    assert client.post(check_url, check, content_type="application/json").status_code == 200
    assert [row["id"] for row in sources()] == [document_id, document_id]
    assert (
        client.post(
            check_url, {**check, "checksum_sha256": "0" * 64}, content_type="application/json"
        ).status_code
        == 400
    )
    document.investor_visible = False
    document.save(update_fields=["investor_visible"])
    assert sources() == [None, None]
    document.investor_visible = True
    document.save(update_fields=["investor_visible"])
    document.stored_file.scan_status = "infected"
    document.stored_file.save(update_fields=["scan_status"])
    assert client.post(check_url, check, content_type="application/json").status_code == 400
    assert sources() == [None, None]


@pytest.mark.parametrize(
    ("content", "extra", "message"),
    [
        (b"MZ not a document", {}, "PDF, PNG or JPEG"),
        (b"", {}, "empty"),
        (PDF, {"display_name": "   "}, "name"),
    ],
)
def test_wrong_uploads_are_refused(
    admin_user: Model, content: bytes, extra: dict[str, Any], message: str
) -> None:
    borrower = _borrower(admin_user)

    response = _upload(admin_user, borrower, content, **extra)

    assert response.status_code == 400
    assert message in str(response.content, "utf-8")
    assert not BorrowerDocument.objects.filter(borrower=borrower).exists()


def test_only_an_admin_uploads_or_checks(admin_user: Model, investor: Model) -> None:
    borrower = _borrower(admin_user)

    response = _upload(investor, borrower)

    assert response.status_code == 403
    assert not BorrowerDocument.objects.filter(borrower=borrower).exists()

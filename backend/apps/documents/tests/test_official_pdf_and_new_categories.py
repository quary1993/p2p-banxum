"""IP of Webby-Soft SRL. 2026-12-07 (owner decisions on the Platform Terms of Use v2.4).

The website terms and the Fee Schedule are their own document types, and a document version can
carry the official PDF made from the lawyers' document. The public download is then that PDF.
"""

from __future__ import annotations

import base64
import dataclasses
import hashlib
import io
from pathlib import Path
from typing import Any, cast

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db.models import Model
from django.test import Client

from backend.apps.documents.models import DocumentCategory, DocumentTemplateVersion
from backend.apps.documents.services import (
    AcceptDocumentTermsCommand,
    CreateDocumentTemplateVersionCommand,
    DocumentAuthorizationError,
    DocumentValidationError,
    PublishDocumentTemplateVersionCommand,
    accept_document_terms,
    create_document_template_version,
    publish_document_template_version,
    render_current_template_preview,
    upload_document_template_pdf,
)
from backend.apps.platform_core.models.files import FileScanStatus

pytestmark = pytest.mark.django_db

PDF = b"%PDF-1.7\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture
def superadmin() -> Model:
    user_model: Any = get_user_model()
    return cast(
        Model,
        user_model.objects.create_superuser(
            email="legal-docs-superadmin@example.test",
            password="AdminPass123!",
            full_name="Legal Docs Superadmin",
        ),
    )


def _terms_command(superadmin: Model, **overrides: Any) -> CreateDocumentTemplateVersionCommand:
    values: dict[str, Any] = {
        "actor": superadmin,
        "category": DocumentCategory.PLATFORM_TERMS_OF_USE,
        "name": "Platform Terms of Use",
        "title": "BANXUM Platform - Terms of Use",
        "body": "# 1. Operator and purpose\n\n1.1 These Terms of Use govern the Platform.",
        "checkbox_labels": ["I have read and accept the Platform Terms of Use."],
    }
    values.update(overrides)
    return CreateDocumentTemplateVersionCommand(**values)


def test_the_official_pdf_is_the_public_download_and_counts_in_the_hash(superadmin: Model) -> None:
    stored = upload_document_template_pdf(actor=superadmin, filename="Terms v2.4.pdf", content=PDF)
    assert stored.scan_status == FileScanStatus.QUARANTINED
    assert stored.checksum_sha256 == hashlib.sha256(PDF).hexdigest()
    without_pdf = create_document_template_version(_terms_command(superadmin))

    draft = create_document_template_version(
        _terms_command(superadmin, document_pdf_file_id=str(stored.pk))
    )
    assert draft.document_file_id == stored.pk
    assert draft.content_hash != without_pdf.content_hash
    stored.refresh_from_db()
    assert stored.scan_status == FileScanStatus.QUARANTINED

    published = publish_document_template_version(
        PublishDocumentTemplateVersionCommand(actor=superadmin, template_version_id=str(draft.id))
    )
    assert published.id != draft.id
    assert published.document_file_id == stored.pk
    assert published.content_hash == draft.content_hash
    stored.refresh_from_db()
    assert stored.scan_status == FileScanStatus.CLEAN

    payload = render_current_template_preview(category=DocumentCategory.PLATFORM_TERMS_OF_USE)
    assert base64.b64decode(payload["content"]) == PDF
    assert payload["filename"] == "banxum-platform---terms-of-use.pdf"

    response = Client().get(
        "/api/v1/documents/templates/current/",
        {"category": DocumentCategory.PLATFORM_TERMS_OF_USE},
    )
    assert response.status_code == 200
    assert response.json()["has_official_pdf"] is True
    assert response.json()["title"] == "BANXUM Platform - Terms of Use"


def test_a_changed_pdf_file_is_not_served(superadmin: Model, settings: Any) -> None:
    stored = upload_document_template_pdf(actor=superadmin, filename="terms.pdf", content=PDF)
    create_document_template_version(
        _terms_command(superadmin, document_pdf_file_id=str(stored.pk), publish_now=True)
    )
    (Path(settings.MEDIA_ROOT) / stored.storage_key).write_bytes(PDF + b"changed")

    with pytest.raises(DocumentValidationError, match="cannot be read"):
        render_current_template_preview(category=DocumentCategory.PLATFORM_TERMS_OF_USE)

    (Path(settings.MEDIA_ROOT) / stored.storage_key).unlink()
    with pytest.raises(DocumentValidationError, match="cannot be read"):
        render_current_template_preview(category=DocumentCategory.PLATFORM_TERMS_OF_USE)


@pytest.mark.parametrize("state", [FileScanStatus.INFECTED, FileScanStatus.QUARANTINED])
def test_withdrawn_pdf_cannot_be_downloaded_or_reapproved(superadmin: Model, state: str) -> None:
    stored = upload_document_template_pdf(actor=superadmin, filename="terms.pdf", content=PDF)
    command = _terms_command(superadmin, document_pdf_file_id=str(stored.pk))
    draft = create_document_template_version(command)
    published = create_document_template_version(dataclasses.replace(command, publish_now=True))
    stored.scan_status = state
    stored.save(update_fields=["scan_status"])
    url = "/api/v1/documents/templates/current/artifact/"
    assert Client().get(url, {"category": "platform_terms_of_use"}).status_code == 404
    for version in (draft, published):
        with pytest.raises(DocumentValidationError, match="not cleared"):
            publish_document_template_version(
                PublishDocumentTemplateVersionCommand(
                    actor=superadmin, template_version_id=str(version.id)
                )
            )
    with pytest.raises(DocumentValidationError, match="not cleared"):
        create_document_template_version(dataclasses.replace(command, publish_now=True))
    stored.refresh_from_db()
    assert stored.scan_status == state


def test_wrong_pdf_uploads_and_reuse_are_refused(superadmin: Model) -> None:
    with pytest.raises(DocumentValidationError, match="must be a PDF"):
        upload_document_template_pdf(actor=superadmin, filename="terms.docx", content=b"PK\x03\x04")
    with pytest.raises(DocumentValidationError, match="empty"):
        upload_document_template_pdf(actor=superadmin, filename="terms.pdf", content=b"")
    admin_model: Any = get_user_model()
    admin = admin_model.objects.create_user(
        email="legal-docs-admin@example.test",
        password="AdminPass123!",
        full_name="Legal Docs Admin",
        account_type="admin",
        status="active",
        is_staff=True,
    )
    with pytest.raises(DocumentAuthorizationError):
        upload_document_template_pdf(actor=admin, filename="terms.pdf", content=PDF)

    stored = upload_document_template_pdf(actor=superadmin, filename="terms.pdf", content=PDF)
    create_document_template_version(
        _terms_command(superadmin, document_pdf_file_id=str(stored.pk), publish_now=True)
    )
    with pytest.raises(DocumentValidationError, match="another document"):
        create_document_template_version(
            CreateDocumentTemplateVersionCommand(
                actor=superadmin,
                category=DocumentCategory.FEE_SCHEDULE,
                name="Fee Schedule",
                title="Fee Schedule",
                body="# Fees\n\nNo fee to invest.",
                checkbox_labels=[],
                document_pdf_file_id=str(stored.pk),
            )
        )
    with pytest.raises(DocumentValidationError, match="not found"):
        create_document_template_version(_terms_command(superadmin, document_pdf_file_id="999999"))


def test_the_fee_schedule_is_published_for_reading_only(superadmin: Model) -> None:
    fee_command = CreateDocumentTemplateVersionCommand(
        actor=superadmin,
        category=DocumentCategory.FEE_SCHEDULE,
        name="Fee Schedule",
        title="Fee Schedule for Investors",
        body="# Fees\n\nNo fee to open an account or to invest.",
        checkbox_labels=[],
        publish_now=True,
    )
    version = create_document_template_version(fee_command)
    assert version.checkbox_labels == []
    with pytest.raises(DocumentValidationError, match="no checkbox"):
        create_document_template_version(
            dataclasses.replace(fee_command, checkbox_labels=["I accept the fees."])
        )
    with pytest.raises(DocumentValidationError, match="reading only"):
        accept_document_terms(
            AcceptDocumentTermsCommand(
                actor=superadmin,
                category=DocumentCategory.FEE_SCHEDULE,
                accepted_checkbox_labels=["I accept the fees."],
                context_type="registration",
                context_id="x",
                idempotency_key="fee-schedule-acceptance",
            )
        )
    # Other categories still need a checkbox.
    with pytest.raises(DocumentValidationError, match="At least one checkbox"):
        create_document_template_version(_terms_command(superadmin, checkbox_labels=[]))


def test_the_pdf_upload_api_is_for_superadmins(client: Client, superadmin: Model) -> None:
    client.force_login(cast(Any, superadmin))
    response = client.post(
        "/api/v1/documents/admin/templates/pdf/",
        {"file": SimpleUploadedFile("Terms of Use v2.4.pdf", PDF, content_type="application/pdf")},
    )
    assert response.status_code == 201, response.content
    body = response.json()
    assert body["checksum_sha256"] == hashlib.sha256(PDF).hexdigest()
    assert body["original_filename"] == "Terms-of-Use-v2.4.pdf"

    created = client.post(
        "/api/v1/documents/admin/templates/versions/",
        data={
            "category": DocumentCategory.PLATFORM_TERMS_OF_USE,
            "name": "Platform Terms of Use",
            "title": "BANXUM Platform - Terms of Use",
            "body": "# 1. Operator and purpose\n\nText.",
            "checkbox_labels": ["I have read and accept the Platform Terms of Use."],
            "publish_now": True,
            "document_pdf_file_id": body["id"],
        },
        content_type="application/json",
    )
    assert created.status_code == 201, created.content
    assert created.json()["document_pdf"]["checksum_sha256"] == body["checksum_sha256"]
    version = DocumentTemplateVersion.objects.get(id=created.json()["id"])
    assert version.document_file_id == body["id"]

    client.logout()
    anonymous = client.post(
        "/api/v1/documents/admin/templates/pdf/",
        {"file": SimpleUploadedFile("x.pdf", PDF, content_type="application/pdf")},
    )
    assert anonymous.status_code in {401, 403}


def test_the_terms_of_use_folder_publishes_once(superadmin: Model) -> None:
    """docs/legal/platform-terms-of-use: the page text and the official PDF of v2.4."""
    folder = Path(__file__).resolve().parents[4] / "docs" / "legal" / "platform-terms-of-use"
    email = "legal-docs-superadmin@example.test"
    out = io.StringIO()
    call_command("publish_legal_document", str(folder), superadmin_email=email, stdout=out)
    assert "Published platform_terms_of_use version 1" in out.getvalue()
    version = DocumentTemplateVersion.objects.get(template__category="platform_terms_of_use")
    assert version.title == "BANXUM Platform — Terms of Use"
    assert version.body.startswith("# 1. Operator and purpose\n\n1.1 These Terms of Use")
    assert "hq@banxum.com" in version.body
    assert "support@banxum.com" not in version.body
    assert version.checkbox_labels == ["I have read and accept the Platform Terms of Use."]
    pdf = (folder / "Platform_Terms_of_Use_v2.4.pdf").read_bytes()
    payload = render_current_template_preview(category=DocumentCategory.PLATFORM_TERMS_OF_USE)
    assert base64.b64decode(payload["content"]) == pdf

    again = io.StringIO()
    call_command("publish_legal_document", str(folder), superadmin_email=email, stdout=again)
    assert "Already current" in again.getvalue()
    assert (
        DocumentTemplateVersion.objects.filter(template__category="platform_terms_of_use").count()
        == 1
    )


def test_the_privacy_notice_folder_publishes_for_reading_only(superadmin: Model) -> None:
    """docs/legal/privacy-and-cookie-notice: v1.5 with the blanks filled; no checkbox."""
    folder = Path(__file__).resolve().parents[4] / "docs" / "legal" / "privacy-and-cookie-notice"
    out = io.StringIO()
    call_command(
        "publish_legal_document",
        str(folder),
        superadmin_email="legal-docs-superadmin@example.test",
        stdout=out,
    )
    assert "Published privacy_notice version 1" in out.getvalue()
    version = DocumentTemplateVersion.objects.get(template__category="privacy_notice")
    assert version.title == "BANXUM Platform — Privacy & Cookie Notice"
    assert version.checkbox_labels == []
    headings = [line for line in version.body.splitlines() if line.startswith("# ")]
    assert headings[6] == "# 7. Cookies and similar technologies"
    for text in ("hq@banxum.com", "Smart Invest", "Amazon Web Services, European Union (Ireland)"):
        assert text in version.body
    for text in ("support@banxum.com", "Smart Filter", "[COOKIE SETTINGS LINK]", "[NOTICE URL]"):
        assert text not in version.body
    with pytest.raises(DocumentValidationError, match="reading only"):
        accept_document_terms(
            AcceptDocumentTermsCommand(
                actor=superadmin,
                category=DocumentCategory.PRIVACY_NOTICE,
                accepted_checkbox_labels=["I accept."],
                context_type="registration",
                context_id="x",
                idempotency_key="privacy-notice-acceptance",
            )
        )

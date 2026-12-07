"""IP of Webby-Soft SRL. Investor GTC v3.37 (owner decisions of 2026-12-07).

The GTC is the account agreement accepted at registration (two checkboxes). The Agreement takes
effect at the later of that acceptance and Garanta's admission of the account (the KYC
approval): both events, the Contract Effective Time, the verified party particulars and a
reference are recorded, and the investor's copy in Documents is individualised with them.
"""

from __future__ import annotations

import base64
import hashlib
import io
from datetime import date
from importlib import import_module
from pathlib import Path
from typing import Any, cast

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db.models import Model
from pypdf import PdfReader

from backend.apps.documents import formation
from backend.apps.documents.models import (
    ContractFormationRecord,
    DocumentCategory,
    DocumentTemplateVersion,
)
from backend.apps.documents.services import (
    AcceptDocumentTermsCommand,
    RenderDocumentAcceptanceArtifactCommand,
    accept_document_terms,
    render_current_template_preview,
    render_document_acceptance_artifact,
)
from backend.apps.platform_core.domain.actors import ActorRef

pytestmark = pytest.mark.django_db

# The KYC approval (Garanta's admission) is a peer app: reached as at run time.
kyc_services: Any = import_module("backend.apps.kyc_compliance.services")
KycVerificationCase: Any = apps.get_model("kyc_compliance", "KycVerificationCase")

FOLDER = Path(__file__).resolve().parents[4] / "docs" / "legal" / "investor-gtc"
SUPERADMIN_EMAIL = "gtc-superadmin@example.test"


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> None:
    settings.MEDIA_ROOT = str(tmp_path)


@pytest.fixture
def gtc() -> DocumentTemplateVersion:
    user_model: Any = get_user_model()
    user_model.objects.create_superuser(
        email=SUPERADMIN_EMAIL, password="AdminPass123!", full_name="GTC Superadmin"
    )
    call_command(
        "publish_legal_document",
        str(FOLDER),
        superadmin_email=SUPERADMIN_EMAIL,
        stdout=io.StringIO(),
    )
    return cast(
        DocumentTemplateVersion,
        DocumentTemplateVersion.objects.get(
            template__category=DocumentCategory.REGISTRATION, status="published"
        ),
    )


def _investor(email: str = "gtc-investor@example.test") -> Model:
    user_model: Any = get_user_model()
    return cast(
        Model,
        user_model.objects.create_user(
            email=email,
            password="InvestorPass123!",
            full_name="Anna Muster",
            account_type="natural_person_lender",
            status="pending_kyc",
        ),
    )


def _accept(user: Model, version: DocumentTemplateVersion) -> Any:
    return accept_document_terms(
        AcceptDocumentTermsCommand(
            actor=user,
            category=DocumentCategory.REGISTRATION,
            expected_template_version_id=str(version.id),
            accepted_checkbox_labels=list(version.checkbox_labels),
            context_type="registration",
            context_id=str(user.pk),
            idempotency_key=f"gtc-registration:{user.pk}",
        )
    )


def _copy_text(user: Model, acceptance: Any) -> str:
    rendered = render_document_acceptance_artifact(
        RenderDocumentAcceptanceArtifactCommand(
            actor=user, acceptance_id=str(acceptance.id), output_format="csv"
        )
    )
    return str(rendered.content)


def test_the_gtc_folder_is_the_registration_agreement_without_review_marks(
    gtc: DocumentTemplateVersion,
) -> None:
    assert gtc.title == "BANXUM Platform — General Terms & Conditions for Investors"
    assert len(gtc.checkbox_labels) == 2
    assert "Clause 26.1" in gtc.checkbox_labels[1]
    assert gtc.body.startswith("THIS AGREEMENT is entered into")
    for text in ("{{investor.full_name}}", "{{formation.effective_at}}", "# 28. Existing Claim"):
        assert text in gtc.body
    for text in ("Walder Wyss", "REVIEW MARKINGS", "REVIEW NOTE", "WW REVIEW", "**"):
        assert text not in gtc.body
    pdf = (FOLDER / "Investor_GTC_v3.37.pdf").read_bytes()
    payload = render_current_template_preview(category=DocumentCategory.REGISTRATION)
    assert base64.b64decode(payload["content"]) == pdf


def test_admission_records_the_formation_and_the_copy_is_individualised(
    gtc: DocumentTemplateVersion,
) -> None:
    investor = _investor()
    acceptance = _accept(investor, gtc)

    # Before admission: the Garanta events and the verified particulars are pending.
    pending = _copy_text(investor, acceptance)
    assert formation.PENDING_ADMISSION in pending
    assert (
        formation.formation_render_context(acceptance)["investor"]["full_name"]
        == formation.PENDING_PARTY
    )
    assert "verified e-mail address and mobile number" not in pending

    case = KycVerificationCase.objects.create(
        user_id=investor.pk,
        subject_reference=f"user:{investor.pk}",
        provider_environment="test",
        workflow_id="wf",
        vendor_data=f"user:{investor.pk}",
        status="approved",
        verified_full_name="Anna Maria Muster",
        verified_address="Bahnhofstrasse 1, 8001 Zürich, Switzerland",
        verified_birth_date=date(1985, 4, 2),
    )
    kyc_services._activate_user_after_kyc_approval(case, ActorRef.system())

    record = ContractFormationRecord.objects.get(user_id=investor.pk)
    assert record.acceptance_id == acceptance.id
    assert record.accepted_at == acceptance.accepted_at
    assert record.contract_effective_at == max(record.accepted_at, record.admitted_at)
    assert record.admission_actor_type == "system"
    assert record.admission_reference == f"KYC case {case.id}"
    reference = str(investor.investor_reference)  # type: ignore[attr-defined]
    assert record.reference.startswith(f"GTC/{reference}/v3.37/")
    assert record.party_snapshot["full_name"] == "Anna Maria Muster"
    assert record.party_snapshot["country"] == "Switzerland"
    assert record.party_snapshot["birth_date_or_registration"] == "02.04.1985"

    copy = _copy_text(investor, acceptance)
    for text in (
        "Anna Maria Muster",
        "Bahnhofstrasse 1, 8001 Zürich, Switzerland",
        record.reference,
        formation.zurich_time(record.contract_effective_at),
        "Delegated approval process",
    ):
        assert text in copy
    assert formation.PENDING_ADMISSION not in copy
    pdf = render_document_acceptance_artifact(
        RenderDocumentAcceptanceArtifactCommand(actor=investor, acceptance_id=str(acceptance.id))
    )
    assert base64.b64decode(pdf.content).startswith(b"%PDF")
    assert bytes(record.issued_pdf) == base64.b64decode(pdf.content)
    assert hashlib.sha256(bytes(record.issued_pdf)).hexdigest() == record.issued_pdf_sha256
    pages = PdfReader(io.BytesIO(bytes(record.issued_pdf))).pages
    for number, page in enumerate(pages, start=1):
        page_text = page.extract_text()
        assert page_text.count("BANXUM accepted-document artifact") == 1
        assert f"Page {number} of {len(pages)}" in page_text
    investor.full_name = "Different profile name"  # type: ignore[attr-defined]
    investor.save(update_fields=["full_name"])
    assert (
        render_document_acceptance_artifact(
            RenderDocumentAcceptanceArtifactCommand(
                actor=investor, acceptance_id=str(acceptance.id)
            )
        ).content
        == pdf.content
    )
    import os

    if os.environ.get("GTC_COPY_PATH"):
        Path(os.environ["GTC_COPY_PATH"]).write_bytes(base64.b64decode(pdf.content))

    # A second approval does not record the formation again (one record per accepted version).
    investor.status = "pending_kyc"  # type: ignore[attr-defined]
    investor.save(update_fields=["status"])
    kyc_services._activate_user_after_kyc_approval(case, ActorRef.system())
    assert ContractFormationRecord.objects.filter(user_id=investor.pk).count() == 1


def test_an_account_without_a_gtc_acceptance_records_no_formation(
    gtc: DocumentTemplateVersion,
) -> None:
    investor = _investor("no-gtc@example.test")
    case = KycVerificationCase.objects.create(
        user_id=investor.pk,
        subject_reference=f"user:{investor.pk}",
        provider_environment="test",
        workflow_id="wf",
        vendor_data=f"user:{investor.pk}",
        status="approved",
    )
    kyc_services._activate_user_after_kyc_approval(case, ActorRef.system())
    investor.refresh_from_db()
    assert investor.status == "active"  # type: ignore[attr-defined]
    assert not ContractFormationRecord.objects.filter(user_id=investor.pk).exists()


def test_archived_pdf_prints_the_verified_name_without_substitution(
    gtc: DocumentTemplateVersion,
) -> None:
    investor = _investor()
    acceptance = _accept(investor, gtc)
    verified = "Ștefan Țepeș"
    case = KycVerificationCase.objects.create(
        user_id=investor.pk,
        subject_reference=f"user:{investor.pk}",
        workflow_id="wf",
        vendor_data=f"user:{investor.pk}",
        provider_environment="test",
        status="approved",
        verified_full_name=verified,
        verified_address="Strada Școlii, București, Romania",
        verified_birth_date=date(1980, 3, 5),
    )
    kyc_services._activate_user_after_kyc_approval(case, ActorRef.system())
    record = ContractFormationRecord.objects.get(user_id=investor.pk)
    pages = PdfReader(io.BytesIO(bytes(record.issued_pdf))).pages
    printed = "\n".join(page.extract_text() for page in pages)
    for expected in [
        verified,
        "Strada Școlii",
        "28.5",
        record.reference,
        "Contract Effective Time",
        acceptance.template_hash,
    ]:
        assert expected in printed
    assert "?tefan" not in printed
    downloaded = render_document_acceptance_artifact(
        RenderDocumentAcceptanceArtifactCommand(actor=investor, acceptance_id=str(acceptance.id))
    )
    assert base64.b64decode(downloaded.content) == bytes(record.issued_pdf)


def test_missing_residence_or_legal_name_is_not_inferred(gtc: DocumentTemplateVersion) -> None:
    investor = _investor()
    acceptance = _accept(investor, gtc)
    case = KycVerificationCase.objects.create(
        user_id=investor.pk,
        subject_reference=f"user:{investor.pk}",
        workflow_id="wf",
        vendor_data=f"user:{investor.pk}",
        provider_environment="test",
        status="approved",
        verified_nationality="CH",
        verified_address="12 High Street",
    )
    kyc_services._activate_user_after_kyc_approval(case, ActorRef.system())
    context = formation.formation_render_context(acceptance)["investor"]
    assert context["country"] == context["full_name"] == formation.MISSING_PARTY
    assert context["address"] == "12 High Street"


def test_the_zurich_time_has_the_record_format() -> None:
    from datetime import UTC, datetime

    assert (
        formation.zurich_time(datetime(2026, 12, 7, 13, 5, 9, tzinfo=UTC))
        == "7 December 2026, 14:05:09 (UTC+01:00)"
    )
    assert (
        formation.zurich_time(datetime(2026, 7, 1, 8, 0, 0, tzinfo=UTC))
        == "1 July 2026, 10:00:00 (UTC+02:00)"
    )

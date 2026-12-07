"""IP of Webby-Soft SRL.

Investor GTC v3.37 clauses 1.3 and 23.3 (owner decision 2026-12-07): the Electronic Acceptance
and Contract Formation Record.

The Agreement takes effect at the later of the investor's acceptance of the identified GTC
version (at registration) and Garanta's admission of the account (the KYC approval). The record
keeps both events, the Contract Effective Time, the verified party particulars and a reference.
The individualised PDF in the investor's Documents is the accepted version rendered with the
``investor`` and ``formation`` variables below; the public download stays the blank official PDF.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Any, cast
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from backend.apps.documents.models import (
    ContractFormationRecord,
    DocumentAcceptanceEvidence,
    DocumentCategory,
)
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event

ZURICH = ZoneInfo("Europe/Zurich")
REGISTRATION_CONTEXT_TYPE = "registration"
LEGAL_ENTITY_ACCOUNT_TYPE = "legal_entity_lender_representative"
PENDING_ADMISSION = "Pending: recorded when Garanta admits the account"
PENDING_PARTY = "Pending: taken from the verified identity at admission"
MISSING_PARTY = "Not recorded in the verified details"
ACCEPTANCE_METHOD = "electronic checkbox acceptance during platform registration"


def zurich_time(value: datetime | None) -> str:
    """DD Month YYYY, HH:MM:SS and the offset, in Europe/Zurich (the GTC record format)."""
    if value is None:
        return ""
    local = value.astimezone(ZURICH)
    offset = local.strftime("%z")
    return f"{local.day} {local:%B %Y, %H:%M:%S} (UTC{offset[:3]}:{offset[3:]})"


def version_label(acceptance: DocumentAcceptanceEvidence) -> str:
    version = acceptance.template_version
    metadata = dict(getattr(version, "metadata", None) or {})
    label = str(metadata.get("source_version_label") or "").strip()
    return f"v{label}" if label else f"version {acceptance.template_version_number}"


def account_id(user: Any) -> str:
    return str(getattr(user, "investor_reference", "") or "").strip() or str(user.pk)[:8].upper()


def registration_acceptance(user_id: Any) -> DocumentAcceptanceEvidence | None:
    """The last acceptance of the account agreement (the GTC) at registration."""
    return cast(
        DocumentAcceptanceEvidence | None,
        DocumentAcceptanceEvidence.objects.select_related("template_version")
        .filter(
            user_id=user_id,
            category=DocumentCategory.REGISTRATION,
            context_type=REGISTRATION_CONTEXT_TYPE,
        )
        .order_by("-accepted_at", "-id")
        .first(),
    )


def _reference(user: Any, acceptance: DocumentAcceptanceEvidence) -> str:
    return f"GTC/{account_id(user)}/{version_label(acceptance)}/{str(acceptance.pk)[:8].upper()}"


def record_contract_formation(
    *,
    user: Any,
    admitted_at: datetime,
    admission_actor: ActorRef,
    admission_reference: str,
    party: dict[str, str],
) -> ContractFormationRecord | None:
    """Records the formation at admission. Once for each accepted version (a repeated admission
    returns the first record). None when the account accepted no GTC at registration."""
    with transaction.atomic():
        acceptance = registration_acceptance(user.pk)
        if acceptance is None or "{{formation." not in acceptance.template_version.body:
            return None
        # Serialize admission for this specific acceptance without locking a nullable join.
        DocumentAcceptanceEvidence.objects.select_for_update().only("id").get(pk=acceptance.pk)
        existing = (
            ContractFormationRecord.objects.defer("issued_pdf")
            .filter(acceptance=acceptance)
            .first()
        )
        if existing is not None:
            return cast(ContractFormationRecord, existing)
        effective_at = max(acceptance.accepted_at, admitted_at)
        record = ContractFormationRecord(
            user_id=user.pk,
            acceptance=acceptance,
            template_version=acceptance.template_version,
            reference=_reference(user, acceptance),
            accepted_at=acceptance.accepted_at,
            admitted_at=admitted_at,
            contract_effective_at=effective_at,
            admission_actor_type=admission_actor.actor_type,
            admission_actor_id=admission_actor.actor_id,
            admission_reference=admission_reference,
            party_snapshot={**party, "account_id": account_id(user)},
        )
        from backend.apps.documents.services import render_formation_pdf

        issued = render_formation_pdf(acceptance, record)
        record.issued_pdf = issued
        record.issued_pdf_sha256 = hashlib.sha256(issued).hexdigest()
        record.save(force_insert=True)
        record_audit_event(
            AuditCommand(
                actor=admission_actor,
                action="documents.contract_formed",
                target_type="ContractFormationRecord",
                target_id=str(record.pk),
                metadata={
                    "user_id": str(user.pk),
                    "acceptance_id": str(acceptance.pk),
                    "reference": record.reference,
                    "contract_effective_at": effective_at.isoformat(),
                    "admission_reference": admission_reference,
                },
            )
        )
        return record


def _approval_authority(record: ContractFormationRecord) -> str:
    if record.admission_actor_type == "system":
        method = "Delegated approval process (automatic identity verification approved)"
    else:
        method = f"Authorised staff ({record.admission_actor_type} {record.admission_actor_id})"
    return f"{method} / {record.admission_reference}"


def formation_render_context(
    acceptance: DocumentAcceptanceEvidence, record: ContractFormationRecord | None = None
) -> dict[str, Any]:
    """The ``investor`` and ``formation`` variables of an accepted GTC version.

    Before admission the Garanta events say "pending"; the party particulars come from the
    verified identity, so they are pending too until admission.
    """
    if record is None:
        record = (
            ContractFormationRecord.objects.defer("issued_pdf")
            .filter(acceptance_id=acceptance.pk)
            .first()
        )
    user = get_user_model().objects.filter(pk=acceptance.user_id).first()
    party = dict(record.party_snapshot or {}) if record is not None else {}
    company = (
        party.get("category") == "Legal entity"
        if record
        else str(getattr(user, "account_type", "")) == LEGAL_ENTITY_ACCOUNT_TYPE
    )
    missing = MISSING_PARTY if record else PENDING_PARTY
    account = party.get("account_id") or (
        account_id(user) if user is not None else str(acceptance.user_id)[:8].upper()
    )
    version = version_label(acceptance)
    source = acceptance.template_version
    labels = [str(label) for label in acceptance.accepted_checkbox_labels or []]
    investor = {
        "category": party.get("category") or ("Legal entity" if company else "Natural person"),
        "full_name": party.get("full_name") or missing,
        "birth_date_or_registration": party.get("birth_date_or_registration") or missing,
        "address": party.get("address") or missing,
        "country": party.get("country") or missing,
        "representative": party.get("representative") or (missing if company else "Not applicable"),
        "accepting_person": party.get("accepting_person")
        or (missing if company else "The investor personally"),
        "account_id": account,
    }
    formation = {
        "accepted_source": (
            f"{source.title}, {version} (source version {source.pk}, "
            f"content hash {acceptance.template_hash[:16]})"
        ),
        "accepted_at": zurich_time(acceptance.accepted_at),
        "acceptance_event": f"Event {acceptance.pk}, {ACCEPTANCE_METHOD}",
        "risk_acknowledgement": (
            f"Event {acceptance.pk}, checkbox {len(labels)} of {len(labels)} ({version})"
            if len(labels) > 1
            else f"Event {acceptance.pk} ({version})"
        ),
        "approval_authority": _approval_authority(record) if record else PENDING_ADMISSION,
        "approved_at": zurich_time(record.admitted_at) if record else PENDING_ADMISSION,
        "effective_at": zurich_time(record.contract_effective_at) if record else PENDING_ADMISSION,
        "reference": record.reference if record else PENDING_ADMISSION,
        "pdf_generated_at": zurich_time(record.admitted_at if record else timezone.now()),
        "pdf_evidence": (
            f"Archive {record.pk}, source version {source.pk}. "
            "The archive retains the PDF and its SHA-256."
            if record else PENDING_ADMISSION
        ),
    }
    return {"investor": investor, "formation": formation}

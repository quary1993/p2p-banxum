from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, cast

from django.core.exceptions import SuspiciousFileOperation
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Model

from backend.apps.entities.models import (
    BorrowerDocument,
    BorrowerDocumentType,
    BorrowerEntity,
    BorrowerEntityEvent,
    BorrowerEntityEventType,
    BorrowerEntityType,
    BorrowerKybStatus,
)
from backend.apps.platform_core.domain import creditor_regime
from backend.apps.platform_core.domain.access import actor_ref_for_user, is_admin_actor
from backend.apps.platform_core.domain.story import StoryValidationError, validate_story
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.models import StoredFile
from backend.apps.platform_core.models.files import FileScanStatus
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import DomainEventCommand, record_domain_event
from backend.apps.platform_core.services.story_images import story_image_exists


class EntitiesError(ValueError):
    pass


class BorrowerAuthorizationError(EntitiesError):
    pass


class BorrowerValidationError(EntitiesError):
    pass


NONNEGATIVE_FINANCIAL_FIELDS = frozenset(
    {
        "assets_minor",
        "liabilities_minor",
        "revenue_last_year_minor",
    }
)
FINANCIAL_FIELDS = frozenset(
    {
        "assets_minor",
        "liabilities_minor",
        "revenue_last_year_minor",
        "profit_last_year_minor",
    }
)


def _clean_story(value: Any) -> dict[str, Any]:
    try:
        return validate_story(value, image_exists=story_image_exists)
    except StoryValidationError as exc:
        raise BorrowerValidationError(str(exc)) from exc


def _actor_account_type(actor: Model) -> str:
    return str(getattr(actor, "account_type", ""))


def _require_admin_actor(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise BorrowerAuthorizationError("Only an active admin can manage borrower entities.")


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise BorrowerValidationError(f"{label} is required.")
    return cleaned


def _optional_clean(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip()


def _clean_uid(value: str | None) -> str:
    """18.9: the Swiss UID in its stored form (CHE-123.456.789); blank stays blank."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        return creditor_regime.normalize_uid(raw)
    except creditor_regime.CreditorRegimeError as exc:
        raise BorrowerValidationError(str(exc)) from exc


def _entity_type(value: str) -> BorrowerEntityType:
    try:
        return BorrowerEntityType(value)
    except ValueError as exc:
        raise BorrowerValidationError(f"Invalid borrower entity type: {value}") from exc


def _kyb_status(value: str) -> BorrowerKybStatus:
    try:
        return BorrowerKybStatus(value)
    except ValueError as exc:
        raise BorrowerValidationError(f"Invalid borrower KYB status: {value}") from exc


def _document_type(value: str) -> BorrowerDocumentType:
    try:
        return BorrowerDocumentType(value)
    except ValueError as exc:
        raise BorrowerValidationError(f"Invalid borrower document type: {value}") from exc


def _validate_year_founded(year_founded: int) -> int:
    current_year = business_date(now_utc()).year
    if year_founded < 1800 or year_founded > current_year:
        raise BorrowerValidationError("Year founded must be between 1800 and the current year.")
    return year_founded


def _validate_employees(employees: int | None, employees_year: int | None) -> None:
    """U33-DEC-23: a head count always carries the year it refers to."""
    if employees is None and employees_year is None:
        return
    if employees is None or employees_year is None:
        raise BorrowerValidationError("Give the number of employees together with its year.")
    if employees < 0:
        raise BorrowerValidationError("The number of employees cannot be negative.")
    current_year = business_date(now_utc()).year
    if employees_year < 1800 or employees_year > current_year:
        raise BorrowerValidationError(
            "The employees year must be between 1800 and the current year."
        )


def _clean_currency(currency: str) -> str:
    cleaned = currency.strip().upper()
    if cleaned and (len(cleaned) != 3 or not cleaned.isalpha()):
        raise BorrowerValidationError("Financials currency must be a 3-letter ISO code.")
    return cleaned


def _validate_financials(data: dict[str, Any]) -> None:
    has_financial_amount = False
    for field in FINANCIAL_FIELDS:
        amount = data.get(field)
        if amount is None:
            continue
        has_financial_amount = True
        if not isinstance(amount, int):
            raise BorrowerValidationError(f"{field} must be stored as integer minor units.")
        if field in NONNEGATIVE_FINANCIAL_FIELDS and amount < 0:
            raise BorrowerValidationError(f"{field} cannot be negative.")
    if has_financial_amount and not data.get("financials_currency"):
        raise BorrowerValidationError(
            "Financials currency is required when financial amounts are set."
        )


def _validate_borrower_owned_file(
    *,
    stored_file: StoredFile,
    borrower: BorrowerEntity,
) -> None:
    if stored_file.owner_type != "borrower" or stored_file.owner_id != str(borrower.id):
        raise BorrowerValidationError(
            "Stored file must be owned by the borrower entity before it can be linked."
        )


def _event_metadata_for_borrower(borrower: BorrowerEntity) -> dict[str, Any]:
    return {
        "legal_name": borrower.legal_name,
        "year_founded": borrower.year_founded,
        "entity_type": borrower.entity_type,
        "kyb_status": borrower.kyb_status,
        "compliance_hold": borrower.compliance_hold,
        "country": borrower.country,
        "city": borrower.city,
        "employees": borrower.employees,
        "employees_year": borrower.employees_year,
        "business_classification_public": borrower.business_classification_public,
        "registered_address_public": borrower.registered_address_public,
        "contact_info_public": borrower.contact_info_public,
    }


def _record_borrower_event(
    *,
    borrower: BorrowerEntity,
    actor: Model,
    event_type: BorrowerEntityEventType,
    previous_kyb_status: str = "",
    new_kyb_status: str = "",
    note: str = "",
    evidence_summary: str = "",
    metadata: dict[str, Any] | None = None,
) -> BorrowerEntityEvent:
    return cast(
        BorrowerEntityEvent,
        BorrowerEntityEvent.objects.create(
            borrower=borrower,
            event_type=event_type,
            actor_user_id=actor.pk,
            actor_account_type=_actor_account_type(actor),
            previous_kyb_status=previous_kyb_status,
            new_kyb_status=new_kyb_status,
            note=note.strip(),
            evidence_summary=evidence_summary.strip(),
            metadata=metadata or {},
        ),
    )


@dataclass(frozen=True, slots=True)
class CreateBorrowerEntityCommand:
    actor: Model
    legal_name: str
    year_founded: int
    entity_type: str = BorrowerEntityType.SWISS_COMPANY
    kyb_status: str = BorrowerKybStatus.PENDING
    compliance_hold: bool = False
    country: str = ""
    city: str = ""
    employees: int | None = None
    employees_year: int | None = None
    registration_number: str = ""
    uid: str = ""
    business_classification: str = ""
    business_classification_public: bool = False
    registered_address: str = ""
    registered_address_public: bool = False
    operating_address: str = ""
    contact_info: str = ""
    contact_info_public: bool = False
    industry_activity: str = ""
    ownership_structure: str = ""
    beneficial_owners: list[dict[str, Any]] | None = None
    directors_officers: list[dict[str, Any]] | None = None
    authorized_signatories: list[dict[str, Any]] | None = None
    bank_account_details: dict[str, Any] | None = None
    kyb_aml_observations: str = ""
    financial_risk: str = ""
    financials_currency: str = ""
    assets_minor: int | None = None
    liabilities_minor: int | None = None
    revenue_last_year_minor: int | None = None
    profit_last_year_minor: int | None = None
    investor_story: dict[str, Any] | None = None
    note: str = ""
    evidence_summary: str = ""


@dataclass(frozen=True, slots=True)
class UpdateBorrowerEntityCommand:
    actor: Model
    borrower_id: str
    legal_name: str | None = None
    year_founded: int | None = None
    entity_type: str | None = None
    kyb_status: str | None = None
    compliance_hold: bool | None = None
    country: str | None = None
    city: str | None = None
    employees: int | None = None
    employees_year: int | None = None
    clear_employees: bool = False
    registration_number: str | None = None
    uid: str | None = None
    business_classification: str | None = None
    business_classification_public: bool | None = None
    registered_address: str | None = None
    registered_address_public: bool | None = None
    operating_address: str | None = None
    contact_info: str | None = None
    contact_info_public: bool | None = None
    industry_activity: str | None = None
    ownership_structure: str | None = None
    beneficial_owners: list[dict[str, Any]] | None = None
    directors_officers: list[dict[str, Any]] | None = None
    authorized_signatories: list[dict[str, Any]] | None = None
    bank_account_details: dict[str, Any] | None = None
    kyb_aml_observations: str | None = None
    financial_risk: str | None = None
    financials_currency: str | None = None
    assets_minor: int | None = None
    liabilities_minor: int | None = None
    revenue_last_year_minor: int | None = None
    profit_last_year_minor: int | None = None
    clear_assets: bool = False
    clear_liabilities: bool = False
    clear_revenue_last_year: bool = False
    clear_profit_last_year: bool = False
    investor_story: dict[str, Any] | None = None
    note: str = ""
    evidence_summary: str = ""


@dataclass(frozen=True, slots=True)
class AddBorrowerDocumentCommand:
    actor: Model
    borrower_id: str
    stored_file_id: str
    document_type: str
    display_name: str
    description: str = ""
    investor_visible: bool = False
    note: str = ""


@transaction.atomic
def create_borrower_entity(command: CreateBorrowerEntityCommand) -> BorrowerEntity:
    _require_admin_actor(command.actor)
    financials_currency = _clean_currency(command.financials_currency)
    financial_data: dict[str, Any] = {
        "financials_currency": financials_currency,
        "assets_minor": command.assets_minor,
        "liabilities_minor": command.liabilities_minor,
        "revenue_last_year_minor": command.revenue_last_year_minor,
        "profit_last_year_minor": command.profit_last_year_minor,
    }
    _validate_financials(financial_data)
    _validate_employees(command.employees, command.employees_year)
    borrower = BorrowerEntity.objects.create(
        legal_name=_clean_required(command.legal_name, "Legal name"),
        year_founded=_validate_year_founded(command.year_founded),
        entity_type=_entity_type(command.entity_type),
        kyb_status=_kyb_status(command.kyb_status),
        compliance_hold=command.compliance_hold,
        country=command.country.strip(),
        city=command.city.strip(),
        employees=command.employees,
        employees_year=command.employees_year,
        registration_number=command.registration_number.strip(),
        uid=_clean_uid(command.uid),
        business_classification=command.business_classification.strip(),
        business_classification_public=command.business_classification_public,
        registered_address=command.registered_address.strip(),
        registered_address_public=command.registered_address_public,
        operating_address=command.operating_address.strip(),
        contact_info=command.contact_info.strip(),
        contact_info_public=command.contact_info_public,
        industry_activity=command.industry_activity.strip(),
        ownership_structure=command.ownership_structure.strip(),
        beneficial_owners=command.beneficial_owners or [],
        directors_officers=command.directors_officers or [],
        authorized_signatories=command.authorized_signatories or [],
        bank_account_details=command.bank_account_details or {},
        kyb_aml_observations=command.kyb_aml_observations.strip(),
        financial_risk=command.financial_risk.strip(),
        financials_currency=financials_currency,
        assets_minor=command.assets_minor,
        liabilities_minor=command.liabilities_minor,
        revenue_last_year_minor=command.revenue_last_year_minor,
        profit_last_year_minor=command.profit_last_year_minor,
        investor_story=_clean_story(command.investor_story),
        created_by_admin_id=command.actor.pk,
    )
    metadata = _event_metadata_for_borrower(borrower)
    _record_borrower_event(
        borrower=borrower,
        actor=command.actor,
        event_type=BorrowerEntityEventType.CREATED,
        new_kyb_status=borrower.kyb_status,
        note=command.note,
        evidence_summary=command.evidence_summary,
        metadata=metadata,
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="borrower.created",
            target_type="BorrowerEntity",
            target_id=str(borrower.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerEntityCreated",
            aggregate_type="BorrowerEntity",
            aggregate_id=str(borrower.id),
            payload=metadata,
            idempotency_key=f"borrower:{borrower.id}:created",
        )
    )
    return borrower


def _set_if_changed(
    *,
    borrower: BorrowerEntity,
    field: str,
    value: Any,
    changes: dict[str, dict[str, str]],
) -> None:
    previous = getattr(borrower, field)
    if previous != value:
        changes[field] = {"previous": str(previous or ""), "new": str(value or "")}
        setattr(borrower, field, value)


@transaction.atomic
def update_borrower_entity(command: UpdateBorrowerEntityCommand) -> BorrowerEntity:
    _require_admin_actor(command.actor)
    borrower = BorrowerEntity.objects.select_for_update().filter(id=command.borrower_id).first()
    if borrower is None:
        raise BorrowerValidationError("Borrower entity does not exist.")

    changes: dict[str, dict[str, str]] = {}
    previous_kyb_status = borrower.kyb_status
    if command.legal_name is not None:
        _set_if_changed(
            borrower=borrower,
            field="legal_name",
            value=_clean_required(command.legal_name, "Legal name"),
            changes=changes,
        )
    if command.year_founded is not None:
        _set_if_changed(
            borrower=borrower,
            field="year_founded",
            value=_validate_year_founded(command.year_founded),
            changes=changes,
        )
    if command.entity_type is not None:
        _set_if_changed(
            borrower=borrower,
            field="entity_type",
            value=_entity_type(command.entity_type),
            changes=changes,
        )
    if command.kyb_status is not None:
        _set_if_changed(
            borrower=borrower,
            field="kyb_status",
            value=_kyb_status(command.kyb_status),
            changes=changes,
        )
    if command.compliance_hold is not None:
        _set_if_changed(
            borrower=borrower,
            field="compliance_hold",
            value=command.compliance_hold,
            changes=changes,
        )
    for field_name in (
        "country",
        "city",
        "registration_number",
        "business_classification",
        "registered_address",
        "operating_address",
        "contact_info",
        "industry_activity",
        "ownership_structure",
        "kyb_aml_observations",
        "financial_risk",
    ):
        command_value = _optional_clean(cast(str | None, getattr(command, field_name)))
        if command_value is not None:
            _set_if_changed(
                borrower=borrower,
                field=field_name,
                value=command_value,
                changes=changes,
            )
    if command.uid is not None:
        _set_if_changed(
            borrower=borrower,
            field="uid",
            value=_clean_uid(command.uid),
            changes=changes,
        )
    for field_name in (
        "business_classification_public",
        "registered_address_public",
        "contact_info_public",
    ):
        command_value = getattr(command, field_name)
        if command_value is not None:
            _set_if_changed(
                borrower=borrower,
                field=field_name,
                value=bool(command_value),
                changes=changes,
            )
    for field_name in (
        "beneficial_owners",
        "directors_officers",
        "authorized_signatories",
        "bank_account_details",
    ):
        command_value = getattr(command, field_name)
        if command_value is not None:
            _set_if_changed(
                borrower=borrower,
                field=field_name,
                value=command_value,
                changes=changes,
            )
    if command.financials_currency is not None:
        _set_if_changed(
            borrower=borrower,
            field="financials_currency",
            value=_clean_currency(command.financials_currency),
            changes=changes,
        )
    financial_clear_map = {
        "assets_minor": command.clear_assets,
        "liabilities_minor": command.clear_liabilities,
        "revenue_last_year_minor": command.clear_revenue_last_year,
        "profit_last_year_minor": command.clear_profit_last_year,
    }
    for field_name, should_clear in financial_clear_map.items():
        if should_clear:
            _set_if_changed(borrower=borrower, field=field_name, value=None, changes=changes)
        else:
            command_value = getattr(command, field_name)
            if command_value is not None:
                _set_if_changed(
                    borrower=borrower,
                    field=field_name,
                    value=command_value,
                    changes=changes,
                )

    if command.clear_employees:
        _set_if_changed(borrower=borrower, field="employees", value=None, changes=changes)
        _set_if_changed(borrower=borrower, field="employees_year", value=None, changes=changes)
    else:
        for field_name in ("employees", "employees_year"):
            command_value = getattr(command, field_name)
            if command_value is not None:
                _set_if_changed(
                    borrower=borrower, field=field_name, value=command_value, changes=changes
                )
    _validate_employees(borrower.employees, borrower.employees_year)

    if command.investor_story is not None:
        new_story = _clean_story(command.investor_story)
        if new_story != (borrower.investor_story or {}):
            # Event log keeps a shape summary, not the full prose.
            changes["investor_story"] = {
                "previous": f"{len((borrower.investor_story or {}).get('blocks', []))} blocks",
                "new": f"{len(new_story['blocks'])} blocks",
            }
            borrower.investor_story = new_story

    _validate_financials(
        {
            "financials_currency": borrower.financials_currency,
            "assets_minor": borrower.assets_minor,
            "liabilities_minor": borrower.liabilities_minor,
            "revenue_last_year_minor": borrower.revenue_last_year_minor,
            "profit_last_year_minor": borrower.profit_last_year_minor,
        }
    )
    if not changes:
        raise BorrowerValidationError("No borrower changes were provided.")
    if (
        "kyb_status" in changes
        and not command.note.strip()
        and not command.evidence_summary.strip()
    ):
        raise BorrowerValidationError("A note or evidence summary is required for KYB changes.")

    borrower.updated_by_admin_id = command.actor.pk
    borrower.save(
        update_fields=[
            "legal_name",
            "year_founded",
            "entity_type",
            "kyb_status",
            "compliance_hold",
            "country",
            "city",
            "employees",
            "employees_year",
            "registration_number",
            "business_classification",
            "business_classification_public",
            "registered_address",
            "registered_address_public",
            "operating_address",
            "contact_info",
            "contact_info_public",
            "industry_activity",
            "ownership_structure",
            "beneficial_owners",
            "directors_officers",
            "authorized_signatories",
            "bank_account_details",
            "kyb_aml_observations",
            "financial_risk",
            "financials_currency",
            "assets_minor",
            "liabilities_minor",
            "revenue_last_year_minor",
            "profit_last_year_minor",
            "investor_story",
            "updated_by_admin_id",
            "updated_at",
        ]
    )
    event_type = (
        BorrowerEntityEventType.KYB_STATUS_CHANGED
        if "kyb_status" in changes
        else BorrowerEntityEventType.UPDATED
    )
    metadata = {"changes": changes}
    event = _record_borrower_event(
        borrower=borrower,
        actor=command.actor,
        event_type=event_type,
        previous_kyb_status=previous_kyb_status,
        new_kyb_status=borrower.kyb_status,
        note=command.note,
        evidence_summary=command.evidence_summary,
        metadata=metadata,
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="borrower.updated",
            target_type="BorrowerEntity",
            target_id=str(borrower.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerEntityUpdated",
            aggregate_type="BorrowerEntity",
            aggregate_id=str(borrower.id),
            payload=metadata,
            idempotency_key=f"borrower:{borrower.id}:event:{event.id}",
        )
    )
    return borrower


@transaction.atomic
def add_borrower_document(command: AddBorrowerDocumentCommand) -> BorrowerDocument:
    _require_admin_actor(command.actor)
    borrower = BorrowerEntity.objects.filter(id=command.borrower_id).first()
    if borrower is None:
        raise BorrowerValidationError("Borrower entity does not exist.")
    stored_file = StoredFile.objects.filter(id=command.stored_file_id).first()
    if stored_file is None:
        raise BorrowerValidationError("Stored file does not exist.")
    _validate_borrower_owned_file(stored_file=stored_file, borrower=borrower)
    document_type = _document_type(command.document_type)
    display_name = _clean_required(command.display_name, "Display name")
    document = BorrowerDocument.objects.create(
        borrower=borrower,
        stored_file=stored_file,
        document_type=document_type,
        display_name=display_name,
        description=command.description.strip(),
        investor_visible=command.investor_visible,
        created_by_admin_id=command.actor.pk,
        created_by_account_type=_actor_account_type(command.actor),
    )
    metadata = {
        "document_id": str(document.id),
        "stored_file_id": str(stored_file.id),
        "document_type": document.document_type,
        "investor_visible": document.investor_visible,
    }
    event = _record_borrower_event(
        borrower=borrower,
        actor=command.actor,
        event_type=BorrowerEntityEventType.DOCUMENT_ADDED,
        new_kyb_status=borrower.kyb_status,
        note=command.note,
        metadata=metadata,
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="borrower.document_added",
            target_type="BorrowerEntity",
            target_id=str(borrower.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerDocumentAdded",
            aggregate_type="BorrowerEntity",
            aggregate_id=str(borrower.id),
            payload=metadata,
            idempotency_key=f"borrower:{borrower.id}:document:{event.id}",
        )
    )
    return document


def borrower_can_transact(borrower: BorrowerEntity) -> bool:
    return borrower.can_transact


@dataclass(frozen=True, slots=True)
class InvestorBorrowerDocumentFile:
    document_id: str
    display_name: str
    filename: str
    content_type: str
    content: bytes
    checksum_sha256: str


def read_investor_visible_borrower_document(
    *, borrower_id: str, document_id: str
) -> InvestorBorrowerDocumentFile:
    """File of a borrower document that the investor disclosure lists (visible and scanned)."""
    return _read_borrower_document(
        BorrowerDocument.objects.select_related("stored_file")
        .filter(id=document_id, borrower__id=borrower_id, investor_visible=True)
        .first()
    )


def read_borrower_document_for_staff(
    *, borrower_id: str | None, document_id: str
) -> InvestorBorrowerDocumentFile:
    """Audit S7-8: the file of a borrower document for an admin check (scanned files only).
    The caller checks the admin permission and why the admin may open it."""
    queryset = BorrowerDocument.objects.select_related("stored_file").filter(id=document_id)
    if borrower_id:
        queryset = queryset.filter(borrower__id=borrower_id)
    return _read_borrower_document(queryset.first())


def _read_borrower_document(document: BorrowerDocument | None) -> InvestorBorrowerDocumentFile:
    if document is None or document.stored_file.scan_status != FileScanStatus.CLEAN:
        raise BorrowerValidationError("Document not found.")
    stored_file = document.stored_file
    try:
        with default_storage.open(stored_file.storage_key, "rb") as handle:
            content = handle.read()
    except (OSError, SuspiciousFileOperation) as exc:
        raise BorrowerValidationError(
            "This document is not available at the moment. Please contact support."
        ) from exc
    checksum = hashlib.sha256(content).hexdigest()
    if stored_file.checksum_sha256 and checksum != stored_file.checksum_sha256:
        raise BorrowerValidationError(
            "This document is not available at the moment. Please contact support."
        )
    return InvestorBorrowerDocumentFile(
        document_id=str(document.id),
        display_name=str(document.display_name),
        filename=str(stored_file.original_filename or f"{document.display_name}.pdf"),
        content_type=str(stored_file.content_type or "application/octet-stream"),
        content=content,
        checksum_sha256=checksum,
    )


def borrower_investor_preview(borrower: BorrowerEntity) -> dict[str, Any]:
    """What investors see of a borrower, for the admin preview (QA 2026-12-04).

    The disclosure of the marketplace (public fields and investor-visible documents) and the
    story of "Meet the borrower". Never the ownership, the bank notes, the KYB/AML observations
    or the financial risk notes: those are not in the disclosure.
    """
    story = borrower.investor_story if isinstance(borrower.investor_story, dict) else {}
    blocks = story.get("blocks")
    return {
        **borrower_investor_disclosure(borrower),
        "story": {"version": 1, "blocks": list(blocks) if isinstance(blocks, list) else []},
    }


def borrower_investor_disclosure(borrower: BorrowerEntity) -> dict[str, Any]:
    disclosure: dict[str, Any] = {
        "legal_name": borrower.legal_name,
        "year_founded": borrower.year_founded,
    }
    selected_public_fields = (
        ("business_classification", borrower.business_classification_public),
        ("registered_address", borrower.registered_address_public),
        ("contact_info", borrower.contact_info_public),
    )
    for field, is_public in selected_public_fields:
        value = getattr(borrower, field)
        if is_public and value not in {"", None}:
            disclosure[field] = value
    for field in (
        "country",
        "city",
        "employees",
        "employees_year",
        "financials_currency",
        "assets_minor",
        "liabilities_minor",
        "revenue_last_year_minor",
        "profit_last_year_minor",
    ):
        value = getattr(borrower, field)
        if value not in {"", None}:
            disclosure[field] = value
    documents = []
    for document in borrower.documents.select_related("stored_file").filter(investor_visible=True):
        if document.stored_file.scan_status != FileScanStatus.CLEAN:
            continue
        documents.append(
            {
                "id": str(document.id),
                "document_type": document.document_type,
                "display_name": document.display_name,
                "description": document.description,
                "stored_file_id": str(document.stored_file_id),
                # U33-DEC-20: library metadata.
                "category": document.category,
                "document_date": document.document_date,
                "period_label": document.period_label,
                "issuer": document.issuer,
                "version": document.version,
                "document_status": document.document_status,
            }
        )
    if documents:
        disclosure["documents"] = documents
    return disclosure

"""IP of Webby-Soft SRL. Files uploaded to the credit file of a borrower (QA 2026-12-07).

An admin uploads a file to Loans > Borrowers > Credit file > Documents, with its library details
(category, date, period, issuer, version, status). Financial years and facilities can then name
it as their source document, and a security can use it as proof.

Like the documents of a loan (security review G-1, no malware scanner yet), the file is stored as
"waiting for check": it opens, counts as proof and is shown to investors only after an admin
scanned the original file outside the platform and confirmed its SHA-256 (the check is audited).
Only PDF, PNG and JPEG files up to 20 MB are accepted, recognised by their content.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.db.models import Model

from backend.apps.entities.models import BorrowerDocument, BorrowerDocumentType, BorrowerEntity
from backend.apps.entities.services import (
    AddBorrowerDocumentCommand,
    BorrowerAuthorizationError,
    BorrowerValidationError,
    add_borrower_document,
)
from backend.apps.platform_core.domain.access import actor_ref_for_user, is_admin_actor
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.models.files import FileAccessScope, FileScanStatus
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.files import (
    RegisterStoredFileCommand,
    mark_file_scan_clean,
    register_stored_file,
)

MAX_DOCUMENT_BYTES = 20 * 1024 * 1024
MAX_METADATA_LENGTHS = {
    "category": 64,
    "period_label": 64,
    "issuer": 255,
    "version": 32,
    "document_status": 64,
}
_SIGNATURES: tuple[tuple[bytes, str, str], ...] = (
    (b"%PDF-", "application/pdf", ".pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png", ".png"),
    (b"\xff\xd8\xff", "image/jpeg", ".jpg"),
)


def _require_admin(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise BorrowerAuthorizationError("Only an active admin can manage borrower documents.")


def _file_kind(content: bytes) -> tuple[str, str]:
    for signature, content_type, extension in _SIGNATURES:
        if content.startswith(signature):
            return content_type, extension
    raise BorrowerValidationError("Upload a PDF, PNG or JPEG file.")


def _metadata_text(name: str, value: str) -> str:
    cleaned = " ".join(str(value or "").split())
    limit = MAX_METADATA_LENGTHS[name]
    if len(cleaned) > limit:
        label = name.replace("_", " ").replace("document status", "status").capitalize()
        raise BorrowerValidationError(f"{label} can have at most {limit} characters.")
    return cleaned


@dataclass(frozen=True, slots=True)
class UploadBorrowerDocumentCommand:
    actor: Model
    borrower_id: str
    filename: str
    content: bytes
    display_name: str
    document_type: str = BorrowerDocumentType.GENERIC
    investor_visible: bool = False
    category: str = ""
    document_date: date | None = None
    period_label: str = ""
    issuer: str = ""
    version: str = ""
    document_status: str = ""
    note: str = ""


@transaction.atomic
def upload_borrower_document(command: UploadBorrowerDocumentCommand) -> BorrowerDocument:
    """Store the file (waiting for its check) and add it to the borrower's documents."""
    _require_admin(command.actor)
    borrower = BorrowerEntity.objects.select_for_update().filter(id=command.borrower_id).first()
    if borrower is None:
        raise BorrowerValidationError("Borrower entity does not exist.")
    if not command.content:
        raise BorrowerValidationError("The file is empty.")
    if len(command.content) > MAX_DOCUMENT_BYTES:
        raise BorrowerValidationError("A document can have at most 20 MB.")
    content_type, extension = _file_kind(command.content)
    display_name = " ".join(command.display_name.split())[:200]
    if not display_name:
        raise BorrowerValidationError("Give the document a name.")
    if command.document_type not in BorrowerDocumentType.values:
        raise BorrowerValidationError("Unknown document type.")
    metadata = {name: _metadata_text(name, getattr(command, name)) for name in MAX_METADATA_LENGTHS}
    original = re.sub(r"[^A-Za-z0-9._-]+", "-", command.filename).strip("-")[:120]
    key = default_storage.save(
        f"borrowers/{borrower.pk}/documents/{uuid.uuid4().hex}{extension}",
        ContentFile(command.content),
    )
    stored = register_stored_file(
        RegisterStoredFileCommand(
            storage_key=key,
            original_filename=original or f"document{extension}",
            content_type=content_type,
            size_bytes=len(command.content),
            checksum_sha256=hashlib.sha256(command.content).hexdigest(),
            created_by=actor_ref_for_user(command.actor),
            owner=ActorRef(actor_type="borrower", actor_id=str(borrower.pk)),
            access_scope=FileAccessScope.INTERNAL,
        )
    )
    document = add_borrower_document(
        AddBorrowerDocumentCommand(
            actor=command.actor,
            borrower_id=str(borrower.pk),
            stored_file_id=str(stored.pk),
            document_type=command.document_type,
            display_name=display_name,
            investor_visible=command.investor_visible,
            note=command.note,
        )
    )
    document.category = metadata["category"]
    document.document_date = command.document_date
    document.period_label = metadata["period_label"]
    document.issuer = metadata["issuer"]
    document.version = metadata["version"]
    document.document_status = metadata["document_status"]
    document.save(
        update_fields=[
            "category",
            "document_date",
            "period_label",
            "issuer",
            "version",
            "document_status",
            "updated_at",
        ]
    )
    return document


@transaction.atomic
def confirm_borrower_document_check(
    *, actor: Model, borrower_id: str, document_id: str, note: str, checksum_sha256: str
) -> BorrowerDocument:
    """G-1: the admin confirms that the file was checked (scanned) before it can be used.

    The platform does not serve a file before its check, so the admin scans the original file
    outside the platform and gives its SHA-256. The check counts only when that value matches the
    stored copy. Repeating it for a checked file changes nothing.
    """
    _require_admin(actor)
    document = (
        BorrowerDocument.objects.select_for_update()
        .select_related("stored_file")
        .filter(id=document_id, borrower__id=borrower_id)
        .first()
    )
    if document is None:
        raise BorrowerValidationError("This document does not exist for the borrower.")
    note = note.strip()[:500]
    if len(note) < 5:
        raise BorrowerValidationError("Say how the file was checked (at least 5 characters).")
    given = "".join(str(checksum_sha256 or "").split()).lower()
    if not given or given != str(document.stored_file.checksum_sha256).lower():
        raise BorrowerValidationError(
            "The SHA-256 does not match the uploaded file. Scan the file that you uploaded and "
            "enter its SHA-256."
        )
    if is_checked(document):
        return document
    if document.stored_file.scan_status == FileScanStatus.INFECTED:
        raise BorrowerValidationError(
            "This file was flagged as infected. Upload a clean replacement."
        )
    mark_file_scan_clean(document.stored_file)
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(actor),
            action="borrower.document_check_confirmed",
            target_type="BorrowerDocument",
            target_id=str(document.id),
            metadata={
                "borrower_id": str(document.borrower_id),
                "note": note,
                "content_sha256": str(document.stored_file.checksum_sha256),
            },
        )
    )
    return document


def is_checked(document: BorrowerDocument) -> bool:
    return str(document.stored_file.scan_status) == FileScanStatus.CLEAN


def document_file_details(document: BorrowerDocument) -> dict[str, Any]:
    """The check state and the file facts that the admin needs for the check."""
    stored = document.stored_file
    return {
        "checked": is_checked(document),
        "size_bytes": int(stored.size_bytes),
        "checksum_sha256": str(stored.checksum_sha256),
        "original_filename": str(stored.original_filename),
    }

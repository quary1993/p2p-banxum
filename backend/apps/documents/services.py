# IP of Webby-Soft SRL.
# build-origin: ATEW5bUMtfGj80bXzkGFbtEIwTx0cb6Qig3qkx90kV_Srfdc012ga6e8Ddq5v4qj1nbItbZAfx4ZDA==
from __future__ import annotations

import base64
import copy
import csv
import hashlib
import io
import json
import re
import textwrap
import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from importlib import import_module
from typing import Any, cast

from django.apps import apps
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
from django.db.models import Max, Model
from django.utils import timezone

from backend.apps.documents.markdown import (
    InlineRun,
    MarkdownBlock,
    parse_markdown_blocks,
)
from backend.apps.documents.models import (
    READ_ONLY_DOCUMENT_CATEGORIES,
    ContractFormationRecord,
    DocumentAcceptanceEvidence,
    DocumentArtifactOutputFormat,
    DocumentArtifactPurpose,
    DocumentCategory,
    DocumentEvent,
    DocumentEventType,
    DocumentRenderedArtifact,
    DocumentTemplate,
    DocumentTemplateVersion,
    DocumentTemplateVersionStatus,
)
from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    is_admin_actor,
    is_lender_actor,
    is_superadmin_actor,
    user_can_access_financial_features,
)
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.domain.pdf_text import (
    PDF_STANDARD_FONT_OBJECTS,
    pdf_literal,
    pdf_text_width,
)
from backend.apps.platform_core.domain.time import business_timezone
from backend.apps.platform_core.models import StoredFile
from backend.apps.platform_core.models.files import FileAccessScope, FileScanStatus
from backend.apps.platform_core.selectors.settings import get_platform_setting_value
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    record_domain_event,
)
from backend.apps.platform_core.services.files import (
    RegisterStoredFileCommand,
    mark_file_scan_clean,
    register_stored_file,
)


class DocumentsError(ValueError):
    pass


class DocumentAuthorizationError(DocumentsError):
    pass


class DocumentValidationError(DocumentsError):
    pass


class DocumentConflictError(DocumentValidationError):
    """The referenced transaction changed since the investor reviewed it (HTTP 409)."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


DEFAULT_TEMPLATE_KEY = "default"
SUPPORTED_LANGUAGES = frozenset({"en"})
MAX_IDEMPOTENCY_KEY_LENGTH = 160
MAX_CHECKBOX_LABELS = 20
MAX_CHECKBOX_LABEL_LENGTH = 500
MAX_ACCEPTANCE_JSON_BYTES = 65_536
ACCEPTANCE_FINGERPRINT_METADATA_KEY = "request_fingerprint"
PLACEHOLDER_PATTERN = re.compile(r"{{\s*([a-zA-Z_][\w]*(?:\.[a-zA-Z_][\w]*)*)\s*}}")
UNAPPROVED_LEGAL_TEXT_PATTERN = re.compile(
    r"advisor-approved body will be inserted here|"
    r"TODO",
    flags=re.I,
)
TEMPLATE_KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_.:-]{0,127}$")
CSV_CONTENT_TYPE = "text/csv; charset=utf-8"
PDF_CONTENT_TYPE = "application/pdf"
TEXT_CONTENT_ENCODING = "text"
BASE64_CONTENT_ENCODING = "base64"
DOCUMENT_ARTIFACT_RENDERER_VERSION = "document-artifact-renderer-v4"
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@")
CSV_FORMULA_LEADING_CHARS = ("\t", "\r", "\n")
SYSTEM_SEED_ACTOR_ID = uuid.UUID("00000000-0000-0000-0000-000000000000")
# The official PDF of a template version (2026-12-07): stored under this prefix, at most 20 MB.
TEMPLATE_PDF_STORAGE_PREFIX = "documents/templates/"
MAX_TEMPLATE_PDF_BYTES = 20 * 1024 * 1024
# Documents accepted at registration (the account agreement, the website terms, the risks).
REGISTRATION_CONTEXT_CATEGORIES = frozenset(
    {
        DocumentCategory.REGISTRATION,
        DocumentCategory.PLATFORM_TERMS_OF_USE,
        DocumentCategory.RISK_DISCLOSURE,
    }
)


DEFAULT_VARIABLE_SCOPES: dict[str, dict[str, Any]] = {
    DocumentCategory.REGISTRATION: {
        "user": {"description": "Registering user/account fields."},
        "platform": {"description": "Platform brand and configuration fields."},
        "operator": {"description": "Legal operator fields."},
        "balance": {"description": "Balance ageing, withdrawal, penalty, and FX rules."},
        "support": {"description": "Support contact fields."},
        # Investor GTC v3.37 clauses 1.3 and 23.3 (2026-12-07): the individualised Agreement.
        "investor": {"description": "Verified party particulars of the investor (Party 2)."},
        "formation": {"description": "Acceptance, admission and Contract Effective Time."},
        "acceptance": {"description": "The acceptance evidence of this copy."},
    },
    DocumentCategory.PRIMARY_MARKET_INVESTMENT: {
        "user": {"description": "Authenticated investor fields."},
        "lender": {"description": "Lender account fields."},
        "loan": {"description": "Loan/project fields."},
        "borrower": {"description": "Borrower disclosure fields."},
        "order": {"description": "Primary investment order fields."},
        "holding": {
            "description": "Holding fields when the primary order has closed into a holding."
        },
        "assignment": {"description": "Claim assignment and assignor fields."},
        "documents": {"description": "Generated document package fields."},
        "payment": {"description": "Balance/deposit/payment instruction fields."},
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
        "risk": {"description": "Risk acknowledgement/disclosure fields."},
    },
    DocumentCategory.SECONDARY_MARKET_PURCHASE: {
        "user": {"description": "Authenticated buyer fields."},
        "buyer": {"description": "Secondary-market buyer fields."},
        "seller": {"description": "Secondary-market seller fields."},
        "loan": {"description": "Loan/project fields."},
        "holding": {"description": "Transferred holding fields."},
        "listing": {"description": "Secondary-market listing fields."},
        "fees": {"description": "Maker/taker fee fields."},
        "documents": {"description": "Generated document package fields."},
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
    },
    DocumentCategory.SECONDARY_MARKET_LISTING: {
        "user": {"description": "Authenticated seller fields."},
        "seller": {"description": "Secondary-market seller fields."},
        "loan": {"description": "Loan/project fields."},
        "holding": {"description": "Listed holding fields."},
        "listing": {"description": "Secondary-market listing fields."},
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
        "risk": {"description": "Non-standard listing disclosure fields."},
    },
    DocumentCategory.RISK_DISCLOSURE: {
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
    },
    DocumentCategory.PLATFORM_TERMS_OF_USE: {
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
    },
    DocumentCategory.FEE_SCHEDULE: {
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
    },
    DocumentCategory.PRIVACY_NOTICE: {
        "platform": {"description": "Platform brand fields."},
        "operator": {"description": "Legal operator fields."},
    },
}

PLACEHOLDER_LEGAL_TEMPLATES: dict[str, dict[str, Any]] = {
    DocumentCategory.RISK_DISCLOSURE: {
        "name": "Generic P2P lending risk disclosure",
        "title": "Generic P2P Lending Risk Disclosure",
        "description": (
            "Generic launch risk disclosure referenced by every investment "
            "acknowledgement. Replace with advisor-approved legal content before "
            "production use."
        ),
        "body": (
            "# Generic P2P Lending Risk Disclosure\n\n"
            "Investing through {{platform.name}}, operated by {{operator.name}}, involves "
            "lending-related risks. You may lose some or all of the amount invested.\n\n"
            "## Credit and repayment risk\n\n"
            "Borrowers may pay late, pay only part of the expected amount, or default. "
            "Late payment and default reduce or delay the interest and principal you "
            "receive, and can result in partial or total loss of the invested amount.\n\n"
            "## Collateral and enforcement risk\n\n"
            "Collateral, guarantees or other security may not fully cover losses. "
            "Enforcement and recovery can take significant time, involve external legal "
            "and recovery costs, and may recover less than the outstanding claim.\n\n"
            "## Return and performance risk\n\n"
            "Expected returns are targets, not guarantees. Past performance does not "
            "guarantee future results.\n\n"
            "## Liquidity risk\n\n"
            "Loan-claim participations are not listed securities. A secondary-market "
            "sale may be unavailable, may require approval for non-performing claims, or "
            "may only be possible at a lower price than the outstanding principal.\n\n"
            "## Platform balances\n\n"
            "Platform balances are non-interest-bearing operational funds, not bank "
            "deposits, and are subject to a 60-day holding deadline that cannot be extended. "
            "Investment eligibility depends on each source's remaining holding time covering "
            "the loan's remaining funding period.\n\n"
            "Final advisor-approved risk disclosure wording remains pending; this "
            "generic disclosure applies until it is replaced."
        ),
        "checkbox_labels": [
            "I acknowledge the risk disclosure and possible capital loss.",
        ],
    },
    DocumentCategory.SECONDARY_MARKET_LISTING: {
        "name": "Temporary secondary-market seller terms",
        "title": "Temporary Secondary-Market Seller Listing Terms",
        "description": (
            "Temporary placeholder seller/listing terms for QA and private testing. "
            "Replace with advisor-approved legal content before production use."
        ),
        "body": (
            "# Temporary Secondary-Market Seller Listing Terms\n\n"
            "These temporary terms allow {{platform.name}} private testing of the "
            "secondary-market listing workflow. They are not final legal terms and must be "
            "replaced with advisor-approved content before production use with real investors.\n\n"
            "By listing a holding, the seller confirms that the listing covers the full holding "
            "shown in the platform, that the displayed price, fee estimate, net proceeds, loan "
            "status, and risk information have been reviewed, and that the seller authorizes "
            "{{operator.name}} to publish or route the listing according to platform rules.\n\n"
            "The seller understands that secondary-market listings are not guaranteed to be "
            "purchased, that non-performing or non-standard loans may require additional "
            "approval and disclosure, and that a listing may be cancelled, rejected, removed, "
            "or made unavailable if platform controls require it.\n\n"
            "Final legal terms, assignment wording, risk disclosures, and fee language remain "
            "pending Garanta/legal approval."
        ),
        "checkbox_labels": [
            "I accept the temporary secondary-market seller/listing terms.",
            (
                "I confirm I am listing the full holding shown and understand final "
                "legal terms are pending."
            ),
        ],
    },
    DocumentCategory.SECONDARY_MARKET_PURCHASE: {
        "name": "Temporary secondary-market buyer terms",
        "title": "Temporary Secondary-Market Buyer Purchase Terms",
        "description": (
            "Temporary placeholder buyer/purchase terms for QA and private testing. "
            "Replace with advisor-approved legal content before production use."
        ),
        "body": (
            "# Temporary Secondary-Market Buyer Purchase Terms\n\n"
            "These temporary terms allow {{platform.name}} private testing of the "
            "secondary-market purchase workflow. They are not final legal terms and must be "
            "replaced with advisor-approved content before production use with real investors.\n\n"
            "By purchasing a listed holding, the buyer confirms that the displayed claim, loan "
            "status, purchase price, accrued-interest treatment, taker fee, and total cost have "
            "been reviewed before confirming the transaction.\n\n"
            "The buyer understands that P2P lending involves credit risk, delayed repayment "
            "risk, partial recovery risk, and possible total loss. Non-performing or "
            "non-standard listings may carry heightened risk and require an additional "
            "acknowledgement in the platform before purchase.\n\n"
            "Final legal terms, reassignment wording, risk disclosures, and fee language "
            "remain pending Garanta/legal approval."
        ),
        "checkbox_labels": [
            "I accept the temporary secondary-market buyer/purchase terms.",
            (
                "I understand the purchased claim may involve delayed repayment, "
                "partial loss, or total loss."
            ),
        ],
    },
}


@dataclass(frozen=True, slots=True)
class CreateDocumentTemplateVersionCommand:
    actor: Model
    category: str
    name: str
    title: str
    body: str
    checkbox_labels: list[str]
    template_key: str = DEFAULT_TEMPLATE_KEY
    language: str = "en"
    description: str = ""
    variable_schema: dict[str, Any] | None = None
    publish_now: bool = False
    legal_review_reference: str = ""
    metadata: dict[str, Any] | None = None
    note: str = ""
    # The official PDF uploaded with upload_document_template_pdf (optional).
    document_pdf_file_id: str | None = None


@dataclass(frozen=True, slots=True)
class PublishDocumentTemplateVersionCommand:
    actor: Model
    template_version_id: str
    legal_review_reference: str = ""
    metadata: dict[str, Any] | None = None
    note: str = ""


@dataclass(frozen=True, slots=True)
class AcceptDocumentTermsCommand:
    actor: Model
    category: str
    accepted_checkbox_labels: list[str]
    context_type: str
    context_id: str
    template_key: str = DEFAULT_TEMPLATE_KEY
    language: str = "en"
    expected_template_version_id: str | None = None
    data_snapshot: dict[str, Any] | None = None
    ip_address: str | None = None
    user_agent: str = ""
    idempotency_key: str | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class RenderDocumentAcceptanceArtifactCommand:
    actor: Model
    acceptance_id: str
    output_format: str = DocumentArtifactOutputFormat.PDF
    purpose: str = DocumentArtifactPurpose.INVESTOR_DOWNLOAD
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class RenderedDocumentArtifact:
    rendered_artifact: DocumentRenderedArtifact
    content_type: str
    filename: str
    content: str
    content_encoding: str
    content_sha256: str
    manifest: dict[str, Any]


def _actor_account_type(actor: Model) -> str:
    return str(getattr(actor, "account_type", ""))


def _require_superadmin_actor(actor: Model) -> None:
    if not is_superadmin_actor(actor):
        raise DocumentAuthorizationError("Only an active superadmin can manage templates.")


def _require_lender_acceptance_actor(
    actor: Model,
    category: DocumentCategory,
    *,
    context_type: str,
) -> None:
    if category in READ_ONLY_DOCUMENT_CATEGORIES:
        raise DocumentValidationError("This document is published for reading only.")
    if category == DocumentCategory.REGISTRATION or (
        category in REGISTRATION_CONTEXT_CATEGORIES and context_type == "registration"
    ):
        if not is_lender_actor(actor):
            raise DocumentAuthorizationError("Only an active lender can accept this document.")
        return
    if not user_can_access_financial_features(actor):
        raise DocumentAuthorizationError(
            "Investor must pass account, phone, and KYC/KYB gates before accepting this document."
        )


def _category(value: str) -> DocumentCategory:
    try:
        return DocumentCategory(value)
    except ValueError as exc:
        raise DocumentValidationError(f"Invalid document category: {value}") from exc


def _language(value: str) -> str:
    language = value.strip().lower()
    if language not in SUPPORTED_LANGUAGES:
        raise DocumentValidationError("Only English document templates are supported at launch.")
    return language


def _template_key(value: str) -> str:
    key = value.strip().lower()
    if not TEMPLATE_KEY_PATTERN.fullmatch(key):
        raise DocumentValidationError(
            "Template key must start with a lowercase letter or digit and contain only "
            "lowercase letters, digits, underscore, dot, colon, or hyphen."
        )
    return key


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise DocumentValidationError(f"{label} is required.")
    return cleaned


def _clean_context(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise DocumentValidationError(f"{label} is required.")
    if len(cleaned) > 128:
        raise DocumentValidationError(f"{label} must be at most 128 characters.")
    return cleaned


def _clean_checkbox_labels(labels: list[str], *, allow_empty: bool = False) -> list[str]:
    if allow_empty and isinstance(labels, list) and not labels:
        return []
    if not isinstance(labels, list) or not labels:
        raise DocumentValidationError("At least one checkbox label is required.")
    if len(labels) > MAX_CHECKBOX_LABELS:
        raise DocumentValidationError(f"At most {MAX_CHECKBOX_LABELS} checkbox labels are allowed.")
    cleaned: list[str] = []
    seen: set[str] = set()
    for label in labels:
        if not isinstance(label, str):
            raise DocumentValidationError("Checkbox labels must be strings.")
        cleaned_label = _clean_required(label, "Checkbox label")
        if len(cleaned_label) > MAX_CHECKBOX_LABEL_LENGTH:
            raise DocumentValidationError(
                f"Checkbox labels must be at most {MAX_CHECKBOX_LABEL_LENGTH} characters."
            )
        if cleaned_label in seen:
            raise DocumentValidationError("Checkbox labels must be unique.")
        seen.add(cleaned_label)
        cleaned.append(cleaned_label)
    return cleaned


def _assert_json_payload_size(value: dict[str, Any], label: str) -> None:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    if len(encoded) > MAX_ACCEPTANCE_JSON_BYTES:
        raise DocumentValidationError(
            f"{label} must not exceed {MAX_ACCEPTANCE_JSON_BYTES} bytes when serialized."
        )


def _deep_merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left)
    for key, value in right.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = _deep_merge(existing, value)
        else:
            merged[key] = value
    return merged


def _format_minor_units_for_document(amount_minor: int, currency: str) -> str:
    sign = "-" if amount_minor < 0 else ""
    absolute = abs(amount_minor)
    major, minor = divmod(absolute, 100)
    return f"{sign}{major:,}.{minor:02d}".replace(",", "'")


def _document_money_label(amount_minor: Any, currency: Any) -> str:
    try:
        normalized_amount = int(amount_minor)
    except (TypeError, ValueError):
        return ""
    normalized_currency = str(currency or "").upper().strip()
    if not normalized_currency:
        return _format_minor_units_for_document(normalized_amount, "")
    formatted = _format_minor_units_for_document(normalized_amount, normalized_currency)
    return f"{normalized_currency} {formatted}"


def _snapshot_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _snapshot_get(snapshot: dict[str, Any], *path: str) -> Any:
    current: Any = snapshot
    for key in path:
        if not isinstance(current, dict):
            return None
        current = current.get(key)
    return current


def _short_identifier(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    return raw[:8].upper()


def _document_type_for_category(category: str) -> str:
    if category == DocumentCategory.REGISTRATION:
        return "Agreement"
    if category == DocumentCategory.PRIMARY_MARKET_INVESTMENT:
        return "Investment agreement"
    if category == DocumentCategory.SECONDARY_MARKET_PURCHASE:
        return "Transfer agreement"
    if category == DocumentCategory.SECONDARY_MARKET_LISTING:
        return "Listing agreement"
    return "Agreement"


def _loan_title_from_snapshot(snapshot: dict[str, Any]) -> str:
    loan_title = str(_snapshot_get(snapshot, "loan", "title") or "").strip()
    if loan_title:
        return loan_title
    loan_id = _snapshot_get(snapshot, "loan", "id") or snapshot.get("loan_id")
    short = _short_identifier(loan_id)
    return f"Loan {short}" if short else "Loan"


def _primary_acceptance_label(acceptance: DocumentAcceptanceEvidence) -> tuple[str, str]:
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    title = _loan_title_from_snapshot(snapshot)
    order_snapshot = _snapshot_dict(snapshot.get("order"))
    amount_minor = (
        order_snapshot.get("allocated_amount_minor")
        or order_snapshot.get("requested_amount_minor")
        or snapshot.get("amount_minor")
    )
    currency = (
        order_snapshot.get("currency")
        or _snapshot_get(snapshot, "loan", "currency")
        or snapshot.get("currency")
    )
    money = _document_money_label(amount_minor, currency)
    title_fragment = title if title.lower().startswith("loan ") else f"Loan {title}"
    label = f"{title_fragment} {money} agreement" if money else f"{title_fragment} agreement"
    if acceptance.context_type == "originator_claim_quote":
        context = f"Originator claim quote {_short_identifier(acceptance.context_id)}"
    else:
        context = f"Primary order {_short_identifier(acceptance.context_id)}"
    return label, context


def _secondary_listing_label(acceptance: DocumentAcceptanceEvidence) -> tuple[str, str]:
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    amount_minor = snapshot.get("current_principal_minor")
    currency = snapshot.get("currency")
    loan_title = ""
    if acceptance.context_id:
        try:
            holding_id = uuid.UUID(str(acceptance.context_id))
        except ValueError:
            holding_id = None
        if holding_id is not None:
            holding_model = apps.get_model("holdings", "InvestorLoanHolding")
            holding = (
                holding_model.objects.select_related("loan", "currency")
                .filter(id=holding_id)
                .first()
            )
            if holding is not None:
                holding_ref = cast(Any, holding)
                loan_title = str(getattr(holding_ref.loan, "title", "") or "").strip()
                amount_minor = amount_minor or int(holding_ref.current_principal_minor)
                currency = currency or str(holding_ref.currency_id)
    title = loan_title or "Loan"
    money = _document_money_label(amount_minor, currency)
    label = (
        f"Secondary listing {title} {money} agreement"
        if money
        else f"Secondary listing {title} agreement"
    )
    context = f"Holding {_short_identifier(acceptance.context_id)}"
    return label, context


def _secondary_purchase_label(acceptance: DocumentAcceptanceEvidence) -> tuple[str, str]:
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    amount_minor = snapshot.get("buyer_total_cost_minor")
    currency = snapshot.get("currency")
    loan_title = ""
    if acceptance.context_id:
        try:
            listing_id = uuid.UUID(str(acceptance.context_id))
        except ValueError:
            listing_id = None
        if listing_id is not None:
            listing_model = apps.get_model("secondary_market", "SecondaryMarketListing")
            listing = (
                listing_model.objects.select_related("loan", "currency")
                .filter(id=listing_id)
                .first()
            )
            if listing is not None:
                listing_ref = cast(Any, listing)
                loan_title = str(getattr(listing_ref.loan, "title", "") or "").strip()
                amount_minor = amount_minor or int(listing_ref.buyer_total_cost_minor)
                currency = currency or str(listing_ref.currency_id)
    title = loan_title or "Loan"
    money = _document_money_label(amount_minor, currency)
    label = (
        f"Secondary purchase {title} {money} agreement"
        if money
        else f"Secondary purchase {title} agreement"
    )
    context = f"Listing {_short_identifier(acceptance.context_id)}"
    return label, context


def acceptance_history_item(acceptance: DocumentAcceptanceEvidence) -> dict[str, Any]:
    category = str(acceptance.category)
    if category in REGISTRATION_CONTEXT_CATEGORIES and acceptance.context_type == "registration":
        # The title of the accepted version (2026-12-07: the account agreement, the website
        # terms and the risk disclosure each keep their own name).
        title = str(acceptance.template_version.title)
        context_label = "Registration"
    elif category == DocumentCategory.PRIMARY_MARKET_INVESTMENT:
        title, context_label = _primary_acceptance_label(acceptance)
    elif category == DocumentCategory.SECONDARY_MARKET_LISTING:
        title, context_label = _secondary_listing_label(acceptance)
    elif category == DocumentCategory.SECONDARY_MARKET_PURCHASE:
        title, context_label = _secondary_purchase_label(acceptance)
    else:
        title = str(acceptance.template_version.title)
        context_name = str(acceptance.context_type).replace("_", " ").title()
        context_label = f"{context_name} {acceptance.context_id}"
    return {
        "id": str(acceptance.pk),
        "document_kind": "acceptance_evidence",
        "title": title,
        "template_title": str(acceptance.template_version.title),
        "document_type": (
            "Loan Originator claim agreement"
            if category == DocumentCategory.PRIMARY_MARKET_INVESTMENT
            and _is_originator_claim_investment(acceptance)
            else _document_type_for_category(category)
        ),
        "category": category,
        "version": f"v{acceptance.template_version_number}",
        "date": acceptance.accepted_at,
        "context_label": context_label,
        "context_type": str(acceptance.context_type),
        "context_id": str(acceptance.context_id),
        "output_formats": ["pdf", "csv"],
        "generated_on_request": True,
        "content_hash": acceptance.template_hash,
    }


def _format_bps_percent_for_document(bps: int) -> str:
    whole, fractional = divmod(int(bps), 100)
    return f"{whole}.{fractional:02d}"


def _display_choice(instance: Model, field_name: str) -> str:
    display = getattr(instance, f"get_{field_name}_display", None)
    if callable(display):
        return str(display())
    return str(getattr(instance, field_name, ""))


def _late_payment_interest_snapshot(loan: Any) -> dict[str, str]:
    """Penalty X of a loan of the interest engine and the investors' share of it, or nothing."""
    try:
        rate = Decimal(str(getattr(loan, "penalty_daily_rate_percent", "") or "0"))
    except ArithmeticError:
        return {}
    if rate <= 0:
        return {}
    share_bps = int(getattr(loan, "penalty_investor_share_bps", 0) or 0)
    return {
        "penalty_daily_rate_percent": format(rate.normalize(), "f"),
        "penalty_investor_share_percent": _format_bps_percent_for_document(share_bps),
    }


def _primary_order_context_snapshot(*, context_type: str, context_id: str) -> dict[str, Any]:
    if context_type != "primary_order":
        return {}
    try:
        order_id = uuid.UUID(str(context_id))
    except ValueError:
        return {}
    order_model = apps.get_model("marketplace_primary", "PrimaryInvestmentOrder")
    installment_model = apps.get_model("loans", "LoanInstallment")
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    order = (
        order_model.objects.select_related("loan", "loan__borrower", "currency")
        .filter(id=order_id)
        .first()
    )
    if order is None:
        return {}
    order_ref = cast(Any, order)
    loan = cast(Model, order_ref.loan)
    loan_ref = cast(Any, loan)
    borrower_ref = cast(Any, loan_ref.borrower)
    originator_profile = None
    originator_ref = None
    if str(loan_ref.product_type) == "originator_claim":
        profile_model = apps.get_model("originator_claims", "OriginatorLoanProfile")
        originator_profile = (
            profile_model.objects.select_related("originator", "current_import")
            .filter(loan_id=loan_ref.id)
            .first()
        )
        if originator_profile is not None:
            originator_ref = cast(Any, cast(Any, originator_profile).originator)
    currency = str(order_ref.currency_id)
    effective_amount_minor = int(
        order_ref.allocated_amount_minor or order_ref.requested_amount_minor
    )
    maturity_installment = (
        installment_model.objects.filter(
            loan_id=loan_ref.id,
            schedule_version=loan_ref.schedule_version,
        )
        .order_by("-due_date")
        .first()
    )
    holding = (
        holding_model.objects.filter(source_primary_order_id=order_ref.id)
        .order_by("created_at", "id")
        .first()
    )
    holding_id = str(cast(Any, holding).id) if holding is not None else "Assigned at funding close"
    collateral_description = str(getattr(loan, "collateral_description", "") or "").strip()
    collateral_security = collateral_description or _display_choice(loan, "collateral_type")
    if not collateral_security:
        collateral_security = "As described in the Project Summary"
    confirmation_datetime = order_ref.allocated_at or order_ref.created_at
    subscription_snapshot: dict[str, Any] = {}
    if originator_profile is not None and originator_ref is not None:
        profile_ref = cast(Any, originator_profile)
        borrower_snapshot = {
            "id": f"ANON-{str(loan_ref.id)[:8].upper()}",
            "legal_name": str(
                profile_ref.borrower_legal_name
                if profile_ref.borrower_legal_name_public
                else profile_ref.borrower_display_name
            ),
            "display_name": str(profile_ref.borrower_display_name),
            "legal_name_published": bool(profile_ref.borrower_legal_name_public),
        }
        originator_snapshot = {
            "id": str(originator_ref.id),
            "legal_name": str(originator_ref.legal_name),
            "public_name": str(originator_ref.public_name),
            "registration_number": str(originator_ref.registration_number),
            "jurisdiction": str(originator_ref.jurisdiction),
        }
        assignment_snapshot = {
            "assignor_name": str(originator_ref.legal_name),
            "servicer_name": str(settings.LEGAL_OPERATOR_NAME),
            "recourse_or_buyback": "None",
            "accrual_starts_at": (
                profile_ref.entitlement_start_date.isoformat()
                if profile_ref.entitlement_start_date is not None
                else ""
            ),
        }
        if profile_ref.distribution_model == "par_component_v2":
            loan_import = profile_ref.current_import
            if loan_import is None:
                raise DocumentValidationError("The subscribed loan has no schedule evidence.")
            subscription_snapshot = {
                "distribution_model": "par_component_v2",
                "funding_deadline": profile_ref.funding_deadline.isoformat(),
                "boundary_installment_date": profile_ref.entitlement_start_date.isoformat(),
                "post_boundary_principal_minor": int(
                    profile_ref.activation_outstanding_principal_minor
                ),
                "investor_interest_participation_bps": int(
                    profile_ref.investor_interest_participation_bps
                ),
                "investor_penalty_participation_bps": int(
                    profile_ref.investor_penalty_participation_bps
                ),
                "underlying_coupon_bps": int(loan_ref.interest_rate_bps),
                "skin_in_the_game_bps": int(loan_ref.skin_in_the_game_bps),
                "minimum_investment_minor": int(profile_ref.minimum_investment_minor),
                "currency": currency,
                "purchase_price_bps": 10_000,
                "primary_purchase_fee_minor": 0,
                "activation": "automatic_at_funding_close",
                "funding_period_investor_interest_minor": 0,
                "boundary_installment_beneficiary": "loan_originator",
                "rights": (
                    "One currency unit buys one unit of post-boundary principal. "
                    "Holdings activate when funding closes. No investor interest accrues "
                    "during funding; the boundary installment belongs entirely to the "
                    "Loan Originator. Subsequent principal follows ownership; interest and "
                    "penalty participation apply to the investor's proportional share. "
                    "Returns are not guaranteed and there is no originator buyback."
                ),
                "schedule_revision": int(profile_ref.schedule_revision),
                "loan_import_id": str(loan_import.pk),
                "schedule_source_sha256": str(loan_import.source_sha256),
                "schedule": [
                    {
                        "installment_number": int(row.installment_number),
                        "accrual_start_date": row.accrual_start_date.isoformat(),
                        "due_date": row.due_date.isoformat(),
                        "opening_principal_minor": int(row.opening_principal_minor),
                        "principal_minor": int(row.principal_minor),
                        "interest_minor": int(row.interest_minor),
                        "penalty_minor": int(row.penalty_minor),
                        "fee_minor": int(row.fee_minor),
                        "total_minor": int(row.total_minor),
                        "closing_principal_minor": int(row.closing_principal_minor),
                    }
                    for row in loan_import.schedule_rows.order_by("installment_number", "id")
                ],
            }
    else:
        if borrower_ref is None:
            raise DocumentValidationError(
                "Primary-order document evidence cannot resolve its borrower."
            )
        borrower_snapshot = {
            "id": str(borrower_ref.id),
            "legal_name": str(borrower_ref.legal_name),
        }
        originator_snapshot = {}
        assignment_snapshot = {
            "assignor_name": str(settings.LEGAL_OPERATOR_NAME),
        }
    return {
        "lender": {
            "id": str(order_ref.investor_user_id),
        },
        "order": {
            "id": str(order_ref.id),
            "agreement_no": f"PIO-{str(order_ref.id)[:8].upper()}",
            "confirmation_datetime": confirmation_datetime.isoformat(),
            "amount": _format_minor_units_for_document(effective_amount_minor, currency),
            "claim_price": _format_minor_units_for_document(effective_amount_minor, currency),
            "currency": currency,
            "requested_amount_minor": int(order_ref.requested_amount_minor),
            "allocated_amount_minor": int(order_ref.allocated_amount_minor),
            "status": str(order_ref.status),
        },
        "loan": {
            "id": str(loan_ref.id),
            "title": str(loan_ref.title),
            "product_type": str(loan_ref.product_type),
            "agreement_no": f"LOAN-{str(loan_ref.id)[:8].upper()}",
            "interest_rate_percent": _format_bps_percent_for_document(
                int(loan_ref.interest_rate_bps)
            ),
            "maturity_date": (
                cast(Any, originator_profile).maturity_date.isoformat()
                if originator_profile is not None
                else (
                    cast(Any, maturity_installment).due_date.isoformat()
                    if maturity_installment is not None
                    else ""
                )
            ),
            "repayment_type": _display_choice(loan, "repayment_type"),
            "term_months": int(loan_ref.term_months),
            "minimum_subscription_bps": int(loan_ref.minimum_subscription_bps),
            "minimum_subscription_percent": _format_bps_percent_for_document(
                int(loan_ref.minimum_subscription_bps)
            ),
            "collateral_security": collateral_security,
            "buyback_obligation": "No",
            "currency": currency,
            # Investor GTC v3.37 clause 23.2 (owner decision 2026-12-07): the late-payment
            # interest is shown in the investment documents (not on the public platform).
            **_late_payment_interest_snapshot(loan_ref),
        },
        "borrower": borrower_snapshot,
        "originator": originator_snapshot,
        "holding": {
            "id": holding_id,
        },
        "assignment": assignment_snapshot,
        **({"originator_subscription": subscription_snapshot} if subscription_snapshot else {}),
    }


def _originator_claim_context_snapshot(
    *,
    context_type: str,
    context_id: str,
) -> dict[str, Any]:
    if context_type != "originator_claim_quote":
        return {}
    try:
        quote_id = uuid.UUID(str(context_id))
    except ValueError:
        return {}
    quote_model = apps.get_model("originator_claims", "OriginatorClaimQuote")
    quote = (
        quote_model.objects.select_related(
            "loan_profile__loan",
            "loan_profile__originator",
            "currency",
        )
        .filter(id=quote_id)
        .first()
    )
    if quote is None:
        return {}
    quote_ref = cast(Any, quote)
    profile = cast(Any, quote_ref.loan_profile)
    loan = cast(Any, profile.loan)
    originator = cast(Any, profile.originator)
    currency = str(quote_ref.currency_id)
    return {
        "lender": {"id": str(quote_ref.investor_user_id)},
        "order": {
            "id": str(quote_ref.id),
            "agreement_no": f"LOQ-{str(quote_ref.id)[:8].upper()}",
            "confirmation_datetime": quote_ref.created_at.isoformat(),
            "amount": _format_minor_units_for_document(
                int(quote_ref.executable_cash_minor),
                currency,
            ),
            "claim_price": _format_minor_units_for_document(
                int(quote_ref.executable_cash_minor),
                currency,
            ),
            "currency": currency,
            "requested_amount_minor": int(quote_ref.requested_cash_minor),
            "allocated_amount_minor": int(quote_ref.executable_cash_minor),
            "assigned_principal_minor": int(quote_ref.assigned_principal_minor),
            "outstanding_principal_at_pricing_minor": int(
                quote_ref.outstanding_principal_at_pricing_minor
            ),
            "share_ppm": int(quote_ref.share_ppm),
            "target_yield_percent": _format_bps_percent_for_document(
                int(quote_ref.target_yield_bps)
            ),
            "premium_discount_minor": int(quote_ref.premium_discount_minor),
            "entitlement_start_at": quote_ref.entitlement_start_at.isoformat(),
            "schedule_revision": int(quote_ref.schedule_revision),
            "cash_flows": list(quote_ref.cash_flows),
            "status": "quoted",
        },
        "loan": {
            "id": str(loan.id),
            "title": str(loan.title),
            "agreement_no": f"LOAN-{str(loan.id)[:8].upper()}",
            "interest_rate_percent": _format_bps_percent_for_document(int(loan.interest_rate_bps)),
            "target_yield_percent": _format_bps_percent_for_document(
                int(quote_ref.target_yield_bps)
            ),
            "maturity_date": profile.maturity_date.isoformat(),
            "repayment_type": _display_choice(loan, "repayment_type"),
            "term_months": int(loan.term_months),
            "collateral_security": (
                str(loan.collateral_description).strip() or _display_choice(loan, "collateral_type")
            ),
            "buyback_obligation": "No",
            "currency": currency,
            "schedule_revision": int(quote_ref.schedule_revision),
        },
        "borrower": {
            "id": f"ANON-{str(loan.id)[:8].upper()}",
            "legal_name": str(
                profile.borrower_legal_name
                if profile.borrower_legal_name_public
                else profile.borrower_display_name
            ),
            "display_name": str(profile.borrower_display_name),
            "legal_name_published": bool(profile.borrower_legal_name_public),
        },
        "originator": {
            "id": str(originator.id),
            "legal_name": str(originator.legal_name),
            "public_name": str(originator.public_name),
            "registration_number": str(originator.registration_number),
            "jurisdiction": str(originator.jurisdiction),
        },
        "holding": {"id": "Assigned immediately after successful purchase"},
        "assignment": {
            "assignor_name": str(originator.legal_name),
            "servicer_name": str(settings.LEGAL_OPERATOR_NAME),
            "recourse_or_buyback": "None",
            "accrual_starts_at": quote_ref.entitlement_start_at.isoformat(),
        },
        "risk": {
            "yield_basis": "Effective annual ACT/365 before credit losses and investor taxes",
            "yield_guaranteed": False,
            "early_repayment_changes_realized_yield": True,
            "originator_recourse_or_buyback": False,
        },
    }


SECONDARY_LISTING_CONTEXT_TYPE = "secondary_market_listing"
SECONDARY_PURCHASE_CONTEXT_TYPE = "secondary_market_purchase"
ORIGINATOR_CLAIM_QUOTE_CONTEXT_TYPE = "originator_claim_quote"


def _secondary_market_services() -> Any:
    return import_module("backend.apps.secondary_market.services")


def _require_own_originator_claim_quote(actor: Model, context_id: str) -> None:
    try:
        quote_id = uuid.UUID(str(context_id))
    except ValueError:
        quote_id = None
    quote_model = apps.get_model("originator_claims", "OriginatorClaimQuote")
    if (
        quote_id is None
        or not quote_model.objects.filter(id=quote_id, investor_user_id=actor.pk).exists()
    ):
        raise DocumentValidationError("Originator claim quote does not exist.")


def _server_built_transaction_snapshot(
    actor: Model,
    raw_snapshot: dict[str, Any],
    *,
    category: DocumentCategory,
    context_type: str,
    context_id: str,
) -> dict[str, Any] | None:
    """Transaction terms the platform builds itself from the referenced record.

    Secondary listing/purchase and Loan Originator claim acceptances must not carry
    money terms written by the investor (SECCODE-11). The referenced holding, listing
    or quote must exist and belong to (or be open to) the investor. Returns ``None``
    for contexts that keep the client snapshot.
    """
    if category == DocumentCategory.SECONDARY_MARKET_LISTING:
        if context_type != SECONDARY_LISTING_CONTEXT_TYPE:
            raise DocumentValidationError(
                "Secondary-market listing terms must reference the holding to list."
            )
        secondary = _secondary_market_services()
        try:
            return cast(
                dict[str, Any],
                secondary.listing_terms_acceptance_snapshot(
                    actor=actor,
                    holding_id=context_id,
                    price_bps=raw_snapshot.get("price_bps"),
                    listing_id=str(raw_snapshot.get("listing_id") or ""),
                ),
            )
        except secondary.SecondaryMarketError as exc:
            raise DocumentValidationError(str(exc)) from exc
    if category == DocumentCategory.SECONDARY_MARKET_PURCHASE:
        if context_type != SECONDARY_PURCHASE_CONTEXT_TYPE:
            raise DocumentValidationError(
                "Secondary-market purchase terms must reference the listing to buy."
            )
        secondary = _secondary_market_services()
        try:
            return cast(
                dict[str, Any],
                secondary.purchase_terms_acceptance_snapshot(
                    actor=actor,
                    listing_id=context_id,
                    reviewed=raw_snapshot,
                ),
            )
        except secondary.SecondaryMarketPriceChangedError as exc:
            raise DocumentConflictError(str(exc), code=exc.code) from exc
        except secondary.SecondaryMarketError as exc:
            raise DocumentValidationError(str(exc)) from exc
    if (
        category == DocumentCategory.PRIMARY_MARKET_INVESTMENT
        and context_type == ORIGINATOR_CLAIM_QUOTE_CONTEXT_TYPE
    ):
        _require_own_originator_claim_quote(actor, context_id)
        return _originator_claim_context_snapshot(context_type=context_type, context_id=context_id)
    return None


def _acceptance_data_snapshot(
    actor: Model,
    raw_snapshot: dict[str, Any],
    *,
    category: DocumentCategory,
    context_type: str,
    context_id: str,
) -> dict[str, Any]:
    server_built = _server_built_transaction_snapshot(
        actor,
        raw_snapshot,
        category=category,
        context_type=context_type,
        context_id=context_id,
    )
    # Server-built transaction terms replace the client snapshot entirely.
    snapshot = dict(raw_snapshot) if server_built is None else server_built
    # These economics are always reconstructed from the immutable loan import.
    snapshot.pop("originator_subscription", None)
    authoritative = {
        "user": {
            "id": str(actor.pk),
            "email": str(getattr(actor, "email", "")),
            "full_name": str(getattr(actor, "full_name", "")),
            "account_type": _actor_account_type(actor),
        },
        "platform": {
            "name": settings.PLATFORM_BRAND_NAME,
            "base_url": settings.PUBLIC_APP_BASE_URL,
        },
        "operator": {
            "name": settings.LEGAL_OPERATOR_NAME,
        },
    }
    if category == DocumentCategory.PRIMARY_MARKET_INVESTMENT:
        authoritative = _deep_merge(
            authoritative,
            _primary_order_context_snapshot(context_type=context_type, context_id=context_id),
        )
        authoritative = _deep_merge(
            authoritative,
            _originator_claim_context_snapshot(
                context_type=context_type,
                context_id=context_id,
            ),
        )
    # Authoritative user/platform/operator values are set server-side so generated documents
    # cannot be made to evidence a forged brand, operator, accepting party, or transaction
    # details when the context is a primary-market order, a Loan Originator claim quote, or
    # a secondary-market listing or purchase known to the platform.
    return _deep_merge(snapshot, authoritative)


def default_variable_schema(category: str) -> dict[str, Any]:
    document_category = _category(category)
    return dict(DEFAULT_VARIABLE_SCOPES[document_category])


def _variable_schema(category: DocumentCategory, value: dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return default_variable_schema(category)
    if not isinstance(value, dict) or not value:
        raise DocumentValidationError("Variable schema must be a non-empty object.")
    for key in value:
        if not isinstance(key, str) or not key.strip():
            raise DocumentValidationError("Variable scope names must be non-empty strings.")
    return value


def _validate_template_placeholders(body: str, variable_schema: dict[str, Any]) -> None:
    allowed_roots = set(variable_schema)
    unknown: set[str] = set()
    for match in PLACEHOLDER_PATTERN.finditer(body):
        root = match.group(1).split(".", 1)[0]
        if root not in allowed_roots:
            unknown.add(root)
    if unknown:
        unknown_text = ", ".join(sorted(unknown))
        raise DocumentValidationError(
            f"Template contains unsupported variable scope(s): {unknown_text}."
        )


def _validate_publishable_legal_body(body: str) -> None:
    match = UNAPPROVED_LEGAL_TEXT_PATTERN.search(body)
    if match is None:
        return
    marker = " ".join(match.group(0).split())
    raise DocumentValidationError(
        "Document template contains unresolved placeholder legal text and cannot be "
        f"published or accepted: {marker}"
    )


def _stable_json_fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    ).hexdigest()


def _stable_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _content_hash(
    *,
    category: str,
    template_key: str,
    language: str,
    title: str,
    body: str,
    checkbox_labels: list[str],
    variable_schema: dict[str, Any],
    document_pdf_sha256: str = "",
) -> str:
    payload: dict[str, Any] = {
        "category": category,
        "template_key": template_key,
        "language": language,
        "title": title,
        "body": body,
        "checkbox_labels": checkbox_labels,
        "variable_schema": variable_schema,
    }
    # Only versions with an official PDF add the key, so older hashes stay the same.
    if document_pdf_sha256:
        payload["document_pdf_sha256"] = document_pdf_sha256
    return _stable_json_fingerprint(payload)


@transaction.atomic
def upload_document_template_pdf(*, actor: Model, filename: str, content: bytes) -> StoredFile:
    """Store the official PDF of a document version before the version is created.

    The file stays internal and unchecked until a superadmin publishes a version with it
    (publication, after the confirmation that shows its SHA-256, is the check).
    """
    _require_superadmin_actor(actor)
    if not content:
        raise DocumentValidationError("The file is empty.")
    if len(content) > MAX_TEMPLATE_PDF_BYTES:
        raise DocumentValidationError("The PDF can have at most 20 MB.")
    if not content.startswith(b"%PDF-"):
        raise DocumentValidationError("The file must be a PDF.")
    original = re.sub(r"[^A-Za-z0-9._-]+", "-", filename).strip("-")[:120] or "document.pdf"
    if not original.lower().endswith(".pdf"):
        original = f"{original}.pdf"
    key = default_storage.save(
        f"{TEMPLATE_PDF_STORAGE_PREFIX}{uuid.uuid4().hex}.pdf", ContentFile(content)
    )
    actor_ref = actor_ref_for_user(actor)
    return register_stored_file(
        RegisterStoredFileCommand(
            storage_key=key,
            original_filename=original,
            content_type=PDF_CONTENT_TYPE,
            size_bytes=len(content),
            checksum_sha256=hashlib.sha256(content).hexdigest(),
            created_by=actor_ref,
            owner=actor_ref,
            access_scope=FileAccessScope.INTERNAL,
        )
    )


def _template_pdf_file(
    file_id: str | None, *, template: DocumentTemplate | None
) -> StoredFile | None:
    """The uploaded PDF for a new version, or None. It must be a template PDF that no other
    document uses."""
    if not file_id:
        return None
    if not str(file_id).isdigit():
        raise DocumentValidationError("The PDF was not found. Upload it again.")
    stored = StoredFile.objects.select_for_update().filter(id=int(file_id)).first()
    if (
        stored is None
        or not str(stored.storage_key).startswith(TEMPLATE_PDF_STORAGE_PREFIX)
        or stored.content_type != PDF_CONTENT_TYPE
    ):
        raise DocumentValidationError("The PDF was not found. Upload it again.")
    used_elsewhere = DocumentTemplateVersion.objects.filter(document_file=stored)
    if template is not None:
        used_elsewhere = used_elsewhere.exclude(template=template)
    if used_elsewhere.exists():
        raise DocumentValidationError("This PDF belongs to another document.")
    return stored


def _verified_pdf_bytes(stored: StoredFile) -> bytes:
    try:
        with default_storage.open(str(stored.storage_key), "rb") as handle:
            content = cast(bytes, handle.read(MAX_TEMPLATE_PDF_BYTES + 1))
    except OSError as exc:
        raise DocumentValidationError(
            "The PDF of this document cannot be read. Contact support."
        ) from exc
    if hashlib.sha256(content).hexdigest() != stored.checksum_sha256:
        raise DocumentValidationError("The PDF of this document cannot be read. Contact support.")
    return content


def _approve_template_pdf(stored: StoredFile) -> None:
    if stored.scan_status != FileScanStatus.CLEAN:
        previously_published = DocumentTemplateVersion.objects.filter(
            document_file=stored, status=DocumentTemplateVersionStatus.PUBLISHED
        ).exists()
        if previously_published or stored.scan_status != FileScanStatus.QUARANTINED:
            raise DocumentValidationError("This PDF is not cleared for publication.")
    _verified_pdf_bytes(stored)
    if stored.scan_status == FileScanStatus.QUARANTINED:
        mark_file_scan_clean(stored)


def template_pdf_bytes(version: DocumentTemplateVersion) -> bytes:
    stored = cast(StoredFile, version.document_file)
    if stored.scan_status != FileScanStatus.CLEAN:
        raise DocumentValidationError("This PDF is not available for download.")
    return _verified_pdf_bytes(stored)


def _next_version_number(template: DocumentTemplate) -> int:
    aggregate = template.versions.aggregate(max_version=Max("version_number"))
    max_version = aggregate["max_version"] or 0
    return int(max_version) + 1


def _record_document_event(
    *,
    template: DocumentTemplate | None,
    template_version: DocumentTemplateVersion | None,
    category: str,
    actor: Model,
    event_type: DocumentEventType,
    note: str = "",
    metadata: dict[str, Any] | None = None,
) -> DocumentEvent:
    return cast(
        DocumentEvent,
        DocumentEvent.objects.create(
            template=template,
            template_version=template_version,
            category=category,
            event_type=event_type,
            actor_user_id=actor.pk,
            actor_account_type=_actor_account_type(actor),
            note=note.strip(),
            metadata=metadata or {},
        ),
    )


def _record_seed_document_event(
    *,
    template: DocumentTemplate,
    template_version: DocumentTemplateVersion,
    category: str,
    event_type: DocumentEventType,
    metadata: dict[str, Any],
) -> DocumentEvent:
    return cast(
        DocumentEvent,
        DocumentEvent.objects.create(
            template=template,
            template_version=template_version,
            category=category,
            event_type=event_type,
            actor_user_id=SYSTEM_SEED_ACTOR_ID,
            actor_account_type="system",
            note="Temporary seed placeholder. Replace with approved legal content before launch.",
            metadata=metadata,
        ),
    )


@transaction.atomic
def seed_placeholder_legal_templates() -> list[DocumentTemplateVersion]:
    """Publish temporary placeholder legal templates only when none are current."""
    created_versions: list[DocumentTemplateVersion] = []
    now = timezone.now()
    for category, definition in PLACEHOLDER_LEGAL_TEMPLATES.items():
        category_value = _category(category)
        template, created_template = DocumentTemplate.objects.select_for_update().get_or_create(
            category=category_value,
            template_key=DEFAULT_TEMPLATE_KEY,
            language="en",
            defaults={
                "name": str(definition["name"]),
                "description": str(definition["description"]),
                "created_by_superadmin_id": SYSTEM_SEED_ACTOR_ID,
                "updated_by_superadmin_id": SYSTEM_SEED_ACTOR_ID,
            },
        )
        if template.current_published_version_id is not None:
            continue

        checkbox_labels = _clean_checkbox_labels(cast(list[str], definition["checkbox_labels"]))
        variable_schema = default_variable_schema(category_value)
        body = _clean_required(str(definition["body"]), "Body")
        title = _clean_required(str(definition["title"]), "Title")
        _validate_template_placeholders(body, variable_schema)
        if not created_template:
            template.name = str(definition["name"])
            template.description = str(definition["description"])
            template.updated_by_superadmin_id = SYSTEM_SEED_ACTOR_ID
            template.save(update_fields=["name", "description", "updated_by_superadmin_id"])

        version = cast(
            DocumentTemplateVersion,
            DocumentTemplateVersion.objects.create(
                template=template,
                version_number=_next_version_number(template),
                status=DocumentTemplateVersionStatus.PUBLISHED,
                title=title,
                body=body,
                checkbox_labels=checkbox_labels,
                variable_schema=variable_schema,
                content_hash=_content_hash(
                    category=category_value,
                    template_key=DEFAULT_TEMPLATE_KEY,
                    language="en",
                    title=title,
                    body=body,
                    checkbox_labels=checkbox_labels,
                    variable_schema=variable_schema,
                ),
                created_by_superadmin_id=SYSTEM_SEED_ACTOR_ID,
                published_at=now,
                legal_review_reference="temporary-placeholder-private-testing",
                metadata={
                    "seeded_by": "seed_demo",
                    "temporary_placeholder": True,
                    "launch_blocker": "Replace with advisor-approved secondary-market terms.",
                },
            ),
        )
        template.current_published_version = version
        template.updated_by_superadmin_id = SYSTEM_SEED_ACTOR_ID
        template.save(
            update_fields=[
                "current_published_version",
                "updated_by_superadmin_id",
                "updated_at",
            ]
        )
        event_metadata = {
            "category": category_value,
            "template_id": str(template.id),
            "template_version_id": str(version.id),
            "template_key": DEFAULT_TEMPLATE_KEY,
            "language": "en",
            "version_number": version.version_number,
            "content_hash": version.content_hash,
            "temporary_placeholder": True,
        }
        if created_template:
            _record_seed_document_event(
                template=template,
                template_version=version,
                category=category_value,
                event_type=DocumentEventType.TEMPLATE_CREATED,
                metadata=event_metadata,
            )
        _record_seed_document_event(
            template=template,
            template_version=version,
            category=category_value,
            event_type=DocumentEventType.VERSION_PUBLISHED,
            metadata=event_metadata,
        )
        record_audit_event(
            AuditCommand(
                actor=ActorRef.system(),
                action="document.secondary_market_placeholder_terms_seeded",
                target_type="DocumentTemplateVersion",
                target_id=str(version.id),
                metadata=event_metadata,
            )
        )
        record_domain_event(
            DomainEventCommand(
                event_type="DocumentTemplateVersionPublished",
                aggregate_type="DocumentTemplateVersion",
                aggregate_id=str(version.id),
                payload=event_metadata,
                idempotency_key=f"document-template-version:{version.id}:seed-placeholder",
            )
        )
        created_versions.append(version)
    return created_versions


def _artifact_output_format(value: str) -> DocumentArtifactOutputFormat:
    try:
        return DocumentArtifactOutputFormat(value.strip().lower())
    except ValueError as exc:
        raise DocumentValidationError("Document artifacts can be rendered as pdf or csv.") from exc


def _artifact_purpose(value: str) -> DocumentArtifactPurpose:
    try:
        return DocumentArtifactPurpose(value.strip().lower())
    except ValueError as exc:
        raise DocumentValidationError("Unsupported document artifact purpose.") from exc


def _document_access_allowed(actor: Model, acceptance: DocumentAcceptanceEvidence) -> bool:
    if is_admin_actor(actor):
        return True
    return str(actor.pk) == str(acceptance.user_id) and is_lender_actor(actor)


def _resolve_path(context: dict[str, Any], path: str) -> Any:
    value: Any = context
    for segment in path.split("."):
        if isinstance(value, dict) and segment in value:
            value = value[segment]
            continue
        raise DocumentValidationError(f"Document template variable is missing: {path}")
    return value


def _render_template_text(*, body: str, context: dict[str, Any]) -> str:
    def replace(match: re.Match[str]) -> str:
        value = _resolve_path(context, match.group(1))
        if value is None:
            return ""
        if isinstance(value, dict | list):
            return _stable_json(value)
        return str(value)

    return PLACEHOLDER_PATTERN.sub(replace, body)


def _csv_cell(value: Any) -> str | int:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return value
    if isinstance(value, dict | list):
        value = _stable_json(value)
    text = str(value)
    stripped = text.lstrip(" \t\r\n")
    if (
        text.startswith(CSV_FORMULA_LEADING_CHARS)
        or text.startswith(CSV_FORMULA_PREFIXES)
        or stripped.startswith(CSV_FORMULA_PREFIXES)
    ):
        return f"'{text}"
    return text


def _rows_to_csv(*, columns: list[str], rows: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({column: _csv_cell(row.get(column)) for column in columns})
    return buffer.getvalue()


def _content_sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _pdf_escape(text: str) -> str:
    return pdf_literal(text)


PDF_PAGE_WIDTH = 612.0
PDF_PAGE_HEIGHT = 842.0
PDF_MARGIN_X = 42.0
PDF_MARGIN_TOP = 38.0
PDF_MARGIN_BOTTOM = 44.0
PDF_CONTENT_WIDTH = PDF_PAGE_WIDTH - (PDF_MARGIN_X * 2)
PDF_PRIMARY = (47, 107, 79)
PDF_PRIMARY_DARK = (27, 33, 29)
PDF_MUTED = (112, 122, 112)
PDF_RULE = (218, 211, 198)
PDF_TABLE_HEADER_FILL = (233, 229, 217)
PDF_TABLE_ALT_FILL = (252, 251, 247)
PDF_NOTE_FILL = (246, 236, 210)
PDF_INFO_FILL = (227, 237, 244)
PDF_BODY_BOTTOM = PDF_MARGIN_BOTTOM + 28


def _pdf_number(value: float) -> str:
    formatted = f"{value:.3f}".rstrip("0").rstrip(".")
    return formatted or "0"


def _pdf_color(color: tuple[int, int, int]) -> str:
    return " ".join(_pdf_number(channel / 255) for channel in color)


class _PdfDocumentCanvas:
    def __init__(self, *, page: list[str] | None = None) -> None:
        self.pages: list[list[str]] = [page if page is not None else []]

    @property
    def current(self) -> list[str]:
        return self.pages[-1]

    def new_page(self) -> None:
        self.pages.append([])

    def text(
        self,
        *,
        x: float,
        y: float,
        text: str,
        size: float = 8.3,
        font: str = "F1",
        color: tuple[int, int, int] = PDF_PRIMARY_DARK,
    ) -> None:
        self.current.append(
            "BT "
            f"/{font} {_pdf_number(size)} Tf "
            f"{_pdf_color(color)} rg "
            f"{_pdf_number(x)} {_pdf_number(y)} Td "
            f"({_pdf_escape(text)}) Tj ET"
        )

    def text_runs(
        self,
        *,
        x: float,
        y: float,
        parts: list[tuple[str, str]],
        size: float = 8.3,
        color: tuple[int, int, int] = PDF_PRIMARY_DARK,
    ) -> None:
        """One line of text whose parts change font (bold, italic) in place."""
        commands = [
            "BT",
            f"{_pdf_color(color)} rg",
            f"{_pdf_number(x)} {_pdf_number(y)} Td",
        ]
        for text, font in parts:
            commands.append(f"/{font} {_pdf_number(size)} Tf ({_pdf_escape(text)}) Tj")
        commands.append("ET")
        self.current.append(" ".join(commands))

    def rect(
        self,
        *,
        x: float,
        y: float,
        width: float,
        height: float,
        fill: tuple[int, int, int] | None = None,
        stroke: tuple[int, int, int] | None = None,
        line_width: float = 0.6,
    ) -> None:
        commands = ["q"]
        if fill:
            commands.append(f"{_pdf_color(fill)} rg")
        if stroke:
            commands.append(f"{_pdf_color(stroke)} RG {_pdf_number(line_width)} w")
        commands.append(
            f"{_pdf_number(x)} {_pdf_number(y)} {_pdf_number(width)} {_pdf_number(height)} re"
        )
        if fill and stroke:
            commands.append("B")
        elif fill:
            commands.append("f")
        else:
            commands.append("S")
        commands.append("Q")
        self.current.append(" ".join(commands))

    def line(
        self,
        *,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        color: tuple[int, int, int] = PDF_RULE,
        line_width: float = 0.45,
    ) -> None:
        self.current.append(
            "q "
            f"{_pdf_color(color)} RG {_pdf_number(line_width)} w "
            f"{_pdf_number(x1)} {_pdf_number(y1)} m "
            f"{_pdf_number(x2)} {_pdf_number(y2)} l S Q"
        )


@dataclass(frozen=True, slots=True)
class _DocumentTocEntry:
    title: str
    page_number: int
    level: int


def _pdf_wrap_text(
    text: str,
    *,
    width: float = PDF_CONTENT_WIDTH,
    font_size: float = 8.3,
    max_lines: int | None = None,
) -> list[str]:
    capacity = max(12, int(width / (font_size * 0.49)))
    lines = textwrap.wrap(
        " ".join(str(text).split()),
        width=capacity,
        break_long_words=True,
        replace_whitespace=True,
    ) or [""]
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        lines[-1] = last[: max(1, capacity - 3)].rstrip() + "..."
    return lines


def _pdf_page_header(
    canvas: _PdfDocumentCanvas,
    *,
    document_title: str,
    compact: bool = False,
) -> float:
    y = PDF_PAGE_HEIGHT - PDF_MARGIN_TOP
    canvas.rect(x=PDF_MARGIN_X, y=y - 23, width=23, height=23, fill=PDF_PRIMARY)
    canvas.text(
        x=PDF_MARGIN_X + 7.1,
        y=y - 16.1,
        text="B",
        size=13.2,
        font="F2",
        color=(255, 255, 255),
    )
    canvas.text(
        x=PDF_MARGIN_X + 32,
        y=y - 7.5,
        text=str(settings.PLATFORM_BRAND_NAME),
        size=11.8,
        font="F2",
    )
    canvas.text(
        x=PDF_MARGIN_X + 32,
        y=y - 20.5,
        text=f"by {settings.LEGAL_OPERATOR_NAME}",
        size=6.8,
        color=PDF_MUTED,
    )
    heading = document_title if len(document_title) <= 64 else f"{document_title[:61]}..."
    canvas.text(
        x=PDF_PAGE_WIDTH - PDF_MARGIN_X - 254,
        y=y - 8.5,
        text=heading,
        size=7.2 if compact else 8.2,
        font="F2",
        color=PDF_PRIMARY,
    )
    canvas.line(x1=PDF_MARGIN_X, y1=y - 32, x2=PDF_PAGE_WIDTH - PDF_MARGIN_X, y2=y - 32)
    return y - (49 if compact else 56)


def _pdf_footer(
    canvas: _PdfDocumentCanvas,
    *,
    page_number: int,
    page_count: int,
    acceptance_id: str = "",
    label: str = "",
) -> None:
    canvas = _PdfDocumentCanvas(page=canvas.pages[page_number - 1])
    footer_y = 23.0
    canvas.line(
        x1=PDF_MARGIN_X,
        y1=footer_y + 14,
        x2=PDF_PAGE_WIDTH - PDF_MARGIN_X,
        y2=footer_y + 14,
    )
    canvas.text(
        x=PDF_MARGIN_X,
        y=footer_y,
        text=label or f"BANXUM accepted-document artifact. Acceptance {acceptance_id}.",
        size=6.3,
        color=PDF_MUTED,
    )
    canvas.text(
        x=PDF_PAGE_WIDTH - PDF_MARGIN_X - 66,
        y=footer_y,
        text=f"Page {page_number} of {page_count}",
        size=6.3,
        color=PDF_MUTED,
    )


def _pdf_ensure_space(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    required_height: float,
    document_title: str,
) -> float:
    if y - required_height >= PDF_BODY_BOTTOM:
        return y
    canvas.new_page()
    return _pdf_page_header(canvas, document_title=document_title, compact=True)


def _pdf_draw_wrapped_text(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    text: str,
    document_title: str,
    x: float = PDF_MARGIN_X,
    width: float = PDF_CONTENT_WIDTH,
    size: float = 8.3,
    line_height: float = 11.1,
    font: str = "F1",
    color: tuple[int, int, int] = PDF_PRIMARY_DARK,
    before: float = 0,
    after: float = 7.0,
) -> float:
    lines = _pdf_wrap_text(text, width=width, font_size=size)
    y = _pdf_ensure_space(
        canvas,
        y=y - before,
        required_height=(len(lines) * line_height) + after,
        document_title=document_title,
    )
    current_y = y
    for line in lines:
        canvas.text(x=x, y=current_y, text=line, size=size, font=font, color=color)
        current_y -= line_height
    return current_y - after


def _table_rows_from_block(block: str) -> list[list[str]]:
    lines = [line.strip() for line in block.splitlines() if line.strip()]
    if not lines or lines[0].lower() != "table:":
        return []
    rows: list[list[str]] = []
    for line in lines[1:]:
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) > 1 and any(cells):
            rows.append(cells)
    if not rows:
        return []
    width = max(len(row) for row in rows)
    return [row + [""] * (width - len(row)) for row in rows]


def _pdf_table_widths(column_count: int) -> list[float]:
    if column_count == 2:
        return [PDF_CONTENT_WIDTH * 0.23, PDF_CONTENT_WIDTH * 0.77]
    if column_count == 3:
        return [PDF_CONTENT_WIDTH * 0.23, PDF_CONTENT_WIDTH * 0.32, PDF_CONTENT_WIDTH * 0.45]
    if column_count == 4:
        return [
            PDF_CONTENT_WIDTH * 0.22,
            PDF_CONTENT_WIDTH * 0.20,
            PDF_CONTENT_WIDTH * 0.28,
            PDF_CONTENT_WIDTH * 0.30,
        ]
    if column_count == 5:
        return [
            PDF_CONTENT_WIDTH * 0.21,
            PDF_CONTENT_WIDTH * 0.15,
            PDF_CONTENT_WIDTH * 0.20,
            PDF_CONTENT_WIDTH * 0.25,
            PDF_CONTENT_WIDTH * 0.19,
        ]
    return [PDF_CONTENT_WIDTH / max(1, column_count)] * column_count


def _pdf_cell_lines(
    *,
    text: str,
    width: float,
    font_size: float,
) -> list[str]:
    return _pdf_wrap_text(text, width=max(10.0, width - 9.0), font_size=font_size)


def _pdf_draw_table_row(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    row: list[str],
    widths: list[float],
    row_height: float,
    cell_lines: list[list[str]],
    header: bool,
    alternate: bool,
    font_size: float,
    line_height: float,
) -> None:
    fill = (
        PDF_TABLE_HEADER_FILL if header else (PDF_TABLE_ALT_FILL if alternate else (255, 255, 255))
    )
    canvas.rect(
        x=PDF_MARGIN_X,
        y=y - row_height,
        width=PDF_CONTENT_WIDTH,
        height=row_height,
        fill=fill,
        stroke=PDF_RULE,
        line_width=0.35,
    )
    current_x = PDF_MARGIN_X
    for index, (_cell, width, lines) in enumerate(zip(row, widths, cell_lines, strict=True)):
        if index > 0:
            canvas.line(
                x1=current_x,
                y1=y,
                x2=current_x,
                y2=y - row_height,
                color=PDF_RULE,
                line_width=0.3,
            )
        text_y = y - 11.0
        font = "F2" if header else "F1"
        color = PDF_PRIMARY if header else PDF_PRIMARY_DARK
        for line in lines:
            canvas.text(
                x=current_x + 4.5,
                y=text_y,
                text=line,
                size=font_size,
                font=font,
                color=color,
            )
            text_y -= line_height
        current_x += width


def _pdf_draw_table(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    rows: list[list[str]],
    document_title: str,
) -> float:
    if not rows:
        return y
    column_count = max(len(row) for row in rows)
    rows = [row + [""] * (column_count - len(row)) for row in rows]
    widths = _pdf_table_widths(column_count)
    font_size = 6.6 if column_count >= 4 else 7.1
    line_height = 8.7 if column_count >= 4 else 9.4
    header_row = rows[0]

    y = _pdf_ensure_space(canvas, y=y - 2, required_height=42, document_title=document_title)
    for row_index, row in enumerate(rows):
        header = row_index == 0
        if row_index > 0 and y - 28 < PDF_BODY_BOTTOM:
            canvas.new_page()
            y = _pdf_page_header(canvas, document_title=document_title, compact=True)
            header_lines = [
                _pdf_cell_lines(text=cell, width=width, font_size=font_size)
                for cell, width in zip(header_row, widths, strict=True)
            ]
            header_height = max(21.0, max(len(lines) for lines in header_lines) * line_height + 9.0)
            _pdf_draw_table_row(
                canvas,
                y=y,
                row=header_row,
                widths=widths,
                row_height=header_height,
                cell_lines=header_lines,
                header=True,
                alternate=False,
                font_size=font_size,
                line_height=line_height,
            )
            y -= header_height
            header = False
        cell_lines = [
            _pdf_cell_lines(text=cell, width=width, font_size=font_size)
            for cell, width in zip(row, widths, strict=True)
        ]
        row_height = max(21.0, max(len(lines) for lines in cell_lines) * line_height + 9.0)
        y = _pdf_ensure_space(
            canvas,
            y=y,
            required_height=row_height,
            document_title=document_title,
        )
        _pdf_draw_table_row(
            canvas,
            y=y,
            row=row,
            widths=widths,
            row_height=row_height,
            cell_lines=cell_lines,
            header=header,
            alternate=row_index % 2 == 0,
            font_size=font_size,
            line_height=line_height,
        )
        y -= row_height
    return y - 12


def _document_heading_level(text: str) -> int | None:
    cleaned = " ".join(text.strip().split())
    if cleaned in {"Main Agreement", "Document Structure and One-Click Acceptance"}:
        return 1
    if re.match(r"^Annex\s+\d+\b", cleaned, flags=re.I):
        return 1
    if re.match(r"^\d{1,2}\.\s+\S", cleaned):
        return 2
    return None


PDF_BODY_FONT_SIZE = 8.3
PDF_BODY_LINE_HEIGHT = 11.1
PDF_HEADING_STYLES = {
    # level: (font size, space needed, space after)
    1: (12.3, 35.0, 23.0),
    2: (10.2, 25.0, 17.0),
    3: (9.0, 22.0, 15.0),
}


def _run_font(run: InlineRun) -> str:
    if run.bold and run.italic:
        return "F5"
    if run.bold:
        return "F2"
    if run.italic:
        return "F4"
    return "F1"


def _layout_runs(
    runs: tuple[InlineRun, ...] | list[InlineRun],
    *,
    width: float,
    size: float,
) -> list[list[tuple[str, str]]]:
    """Break styled runs into lines that fit ``width`` (measured with Helvetica metrics)."""
    lines: list[list[tuple[str, str]]] = []
    current: list[tuple[str, str]] = []
    current_width = 0.0

    def finish_line() -> None:
        nonlocal current, current_width
        while current and current[-1][0] == " ":
            current.pop()
        if current:
            lines.append(current)
        current = []
        current_width = 0.0

    for run in runs:
        font = _run_font(run)
        for token in re.findall(r"\S+|\s+", run.text):
            if token.isspace():
                if current and current[-1][0] != " ":
                    current.append((" ", font))
                    current_width += pdf_text_width(" ", size=size, font=font)
                continue
            token_width = pdf_text_width(token, size=size, font=font)
            if current and current_width + token_width > width:
                finish_line()
            while token_width > width and len(token) > 1:
                # A single word wider than the line: split it.
                cut = len(token)
                while cut > 1 and pdf_text_width(token[:cut], size=size, font=font) > width:
                    cut -= 1
                current.append((token[:cut], font))
                finish_line()
                token = token[cut:]
                token_width = pdf_text_width(token, size=size, font=font)
            current.append((token, font))
            current_width += token_width
    finish_line()
    merged_lines: list[list[tuple[str, str]]] = []
    for line in lines:
        merged: list[tuple[str, str]] = []
        for text, font in line:
            if merged and merged[-1][1] == font:
                merged[-1] = (merged[-1][0] + text, font)
            else:
                merged.append((text, font))
        merged_lines.append(merged)
    return merged_lines or [[("", "F1")]]


def _pdf_draw_runs(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    runs: tuple[InlineRun, ...] | list[InlineRun],
    document_title: str,
    x: float = PDF_MARGIN_X,
    width: float = PDF_CONTENT_WIDTH,
    size: float = PDF_BODY_FONT_SIZE,
    line_height: float = PDF_BODY_LINE_HEIGHT,
    color: tuple[int, int, int] = PDF_PRIMARY_DARK,
    after: float = 7.0,
    first_line_marker: tuple[float, str] | None = None,
) -> float:
    lines = _layout_runs(runs, width=width, size=size)
    page_body_height = PDF_PAGE_HEIGHT - PDF_MARGIN_TOP - 49 - PDF_BODY_BOTTOM
    total_height = len(lines) * line_height + after
    if total_height <= page_body_height:
        # Keep a paragraph on one page when it fits on one.
        y = _pdf_ensure_space(
            canvas, y=y, required_height=total_height, document_title=document_title
        )
    for index, parts in enumerate(lines):
        y = _pdf_ensure_space(
            canvas, y=y, required_height=line_height, document_title=document_title
        )
        if index == 0 and first_line_marker is not None:
            marker_x, marker = first_line_marker
            canvas.text(x=marker_x, y=y, text=marker, size=size, color=color)
        canvas.text_runs(x=x, y=y, parts=parts, size=size, color=color)
        y -= line_height
    return y - after


def _pdf_draw_heading(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    title: str,
    level: int,
    document_title: str,
    toc_entries: list[_DocumentTocEntry] | None,
    page_offset: int,
) -> float:
    level = max(1, min(3, level))
    size, required, after = PDF_HEADING_STYLES[level]
    lines = _pdf_wrap_text(title, width=PDF_CONTENT_WIDTH, font_size=size * 1.08)
    y = _pdf_ensure_space(
        canvas,
        y=y - (4 if level == 1 else 3),
        required_height=required + (len(lines) - 1) * (size + 3),
        document_title=document_title,
    )
    if toc_entries is not None:
        toc_entries.append(
            _DocumentTocEntry(title=title, page_number=len(canvas.pages) + page_offset, level=level)
        )
    color = PDF_PRIMARY if level == 1 else PDF_PRIMARY_DARK
    for index, line in enumerate(lines):
        if index:
            y -= size + 3
        canvas.text(x=PDF_MARGIN_X, y=y, text=line, size=size, font="F2", color=color)
    if level == 1:
        canvas.line(x1=PDF_MARGIN_X, y1=y - 7, x2=PDF_PAGE_WIDTH - PDF_MARGIN_X, y2=y - 7)
    return y - after


def _pdf_draw_markdown_block(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    block: MarkdownBlock,
    document_title: str,
    toc_entries: list[_DocumentTocEntry] | None,
    page_offset: int,
) -> float:
    if block.kind == "heading":
        title = " ".join("".join(run.text for run in block.runs).split())
        if not title:
            return y
        return _pdf_draw_heading(
            canvas,
            y=y,
            title=title,
            level=block.level,
            document_title=document_title,
            toc_entries=toc_entries,
            page_offset=page_offset,
        )
    if block.kind == "table":
        return _pdf_draw_table(
            canvas, y=y, rows=[list(row) for row in block.rows], document_title=document_title
        )
    if block.kind == "rule":
        y = _pdf_ensure_space(canvas, y=y, required_height=14, document_title=document_title)
        canvas.line(x1=PDF_MARGIN_X, y1=y + 3, x2=PDF_PAGE_WIDTH - PDF_MARGIN_X, y2=y + 3)
        return y - 11
    if block.kind == "quote":
        start_page = len(canvas.pages)
        top = y + PDF_BODY_FONT_SIZE
        end_y = _pdf_draw_runs(
            canvas,
            y=y,
            runs=block.runs,
            document_title=document_title,
            x=PDF_MARGIN_X + 12,
            width=PDF_CONTENT_WIDTH - 12,
            color=PDF_MUTED,
        )
        if len(canvas.pages) == start_page:
            canvas.line(
                x1=PDF_MARGIN_X + 3,
                y1=top,
                x2=PDF_MARGIN_X + 3,
                y2=end_y + 7,
                color=PDF_RULE,
                line_width=1.6,
            )
        return end_y
    if block.kind in {"bullet_list", "ordered_list"}:
        for item in block.items:
            indent = 10.0 + (item.depth * 14.0)
            marker = item.marker or "\u2022"
            marker_width = max(
                9.0, pdf_text_width(marker, size=PDF_BODY_FONT_SIZE, font="F1") + 4.0
            )
            y = _pdf_draw_runs(
                canvas,
                y=y,
                runs=item.runs,
                document_title=document_title,
                x=PDF_MARGIN_X + indent + marker_width,
                width=PDF_CONTENT_WIDTH - indent - marker_width,
                after=2.5,
                first_line_marker=(PDF_MARGIN_X + indent, marker),
            )
        return y - 4.5
    return _pdf_draw_runs(canvas, y=y, runs=block.runs, document_title=document_title)


def _pdf_draw_body_block(
    canvas: _PdfDocumentCanvas,
    *,
    y: float,
    block: str,
    document_title: str,
    toc_entries: list[_DocumentTocEntry] | None = None,
    page_offset: int = 0,
) -> float:
    cleaned = block.strip()
    rows = _table_rows_from_block(cleaned)
    if rows:
        return _pdf_draw_table(canvas, y=y, rows=rows, document_title=document_title)

    # Headings of imported Word templates ("Main Agreement", "Annex 1", "1. Purpose").
    heading_level = _document_heading_level(cleaned) if "\n" not in cleaned else None
    if heading_level is not None:
        return _pdf_draw_heading(
            canvas,
            y=y,
            title=" ".join(cleaned.split()),
            level=heading_level,
            document_title=document_title,
            toc_entries=toc_entries,
            page_offset=page_offset,
        )
    if cleaned == str(settings.LEGAL_OPERATOR_NAME).upper():
        return _pdf_draw_wrapped_text(
            canvas,
            y=y,
            text=cleaned,
            document_title=document_title,
            size=7.4,
            line_height=9.5,
            font="F2",
            color=PDF_PRIMARY,
            after=5,
        )
    if cleaned == document_title:
        return _pdf_draw_wrapped_text(
            canvas,
            y=y,
            text=cleaned,
            document_title=document_title,
            size=14.2,
            line_height=16.0,
            font="F2",
            color=PDF_PRIMARY_DARK,
            after=8,
        )
    # Template bodies are Markdown, the same text the web legal page shows.
    for markdown_block in parse_markdown_blocks(cleaned):
        y = _pdf_draw_markdown_block(
            canvas,
            y=y,
            block=markdown_block,
            document_title=document_title,
            toc_entries=toc_entries,
            page_offset=page_offset,
        )
    return y


def _pdf_key_value_box(
    canvas: _PdfDocumentCanvas,
    *,
    x: float,
    y: float,
    width: float,
    title: str,
    items: list[tuple[str, str]],
) -> float:
    line_height = 12.0
    height = 28 + (len(items) * line_height)
    canvas.rect(
        x=x,
        y=y - height,
        width=width,
        height=height,
        fill=PDF_TABLE_ALT_FILL,
        stroke=PDF_RULE,
    )
    canvas.text(x=x + 10, y=y - 15, text=title, size=7.8, font="F2", color=PDF_PRIMARY)
    current_y = y - 31
    for label, value in items:
        canvas.text(x=x + 10, y=current_y, text=label, size=6.7, color=PDF_MUTED)
        for line_index, line in enumerate(
            _pdf_wrap_text(value, width=width - 116, font_size=6.8, max_lines=1)
        ):
            canvas.text(
                x=x + 96,
                y=current_y - (line_index * 8.5),
                text=line,
                size=6.8,
                font="F2",
                color=PDF_PRIMARY_DARK,
            )
        current_y -= line_height
    return y - height


DIRECT_INVESTMENT_TRANSACTION_LABEL = "Direct loan investment"
ORIGINATOR_CLAIM_TRANSACTION_LABEL = "Loan Originator claim purchase"


def _percent_label(value: Any, suffix: str = "% p.a.") -> str:
    text = str(value or "").strip()
    return f"{text}{suffix}" if text else ""


def _is_originator_claim_investment(acceptance: DocumentAcceptanceEvidence) -> bool:
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    return (
        acceptance.context_type == "originator_claim_quote"
        or _snapshot_get(snapshot, "loan", "product_type") == "originator_claim"
        or bool(_snapshot_dict(snapshot.get("originator")))
    )


def _investment_summary(
    acceptance: DocumentAcceptanceEvidence,
) -> tuple[str, list[tuple[str, str]]] | None:
    """Transaction details an investment agreement evidences, from its acceptance snapshot."""
    if str(acceptance.category) != DocumentCategory.PRIMARY_MARKET_INVESTMENT:
        return None
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    loan = _snapshot_dict(snapshot.get("loan"))
    order = _snapshot_dict(snapshot.get("order"))
    originator = _snapshot_dict(snapshot.get("originator"))
    borrower = _snapshot_dict(snapshot.get("borrower"))
    is_originator_claim = _is_originator_claim_investment(acceptance)
    transaction = (
        ORIGINATOR_CLAIM_TRANSACTION_LABEL
        if is_originator_claim
        else DIRECT_INVESTMENT_TRANSACTION_LABEL
    )
    title = _loan_title_from_snapshot(snapshot)
    loan_reference = str(loan.get("agreement_no") or "").strip()
    currency = order.get("currency") or loan.get("currency") or snapshot.get("currency")
    amount_minor = (
        order.get("allocated_amount_minor")
        or order.get("requested_amount_minor")
        or snapshot.get("amount_minor")
    )
    items: list[tuple[str, str]] = [
        ("Transaction", transaction),
        ("Loan", f"{title} ({loan_reference})" if loan_reference else title),
        ("Amount invested", _document_money_label(amount_minor, currency)),
    ]
    assigned_principal_minor = order.get("assigned_principal_minor")
    if assigned_principal_minor and assigned_principal_minor != amount_minor:
        items.append(("Claim principal", _document_money_label(assigned_principal_minor, currency)))
    subscription = _snapshot_dict(snapshot.get("originator_subscription"))
    if subscription:
        coupon_bps = int(subscription.get("underlying_coupon_bps") or 0)
        participation_bps = int(subscription.get("investor_interest_participation_bps") or 0)
        investor_yield_bps = int(
            (Decimal(coupon_bps) * Decimal(participation_bps) / Decimal(10_000)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        items.append(
            (
                "Investor yield",
                f"{_format_bps_percent_for_document(investor_yield_bps)}% p.a. "
                f"({_format_bps_percent_for_document(coupon_bps)}% borrower rate, "
                f"{_format_bps_percent_for_document(participation_bps)}% interest share)",
            )
        )
    elif is_originator_claim:
        target_yield = order.get("target_yield_percent") or loan.get("target_yield_percent")
        items.append(("Target yield", _percent_label(target_yield)))
        items.append(("Borrower rate", _percent_label(loan.get("interest_rate_percent"))))
    else:
        items.append(("Interest rate", _percent_label(loan.get("interest_rate_percent"))))
        if loan.get("penalty_daily_rate_percent"):
            items.append(
                (
                    "Late-payment interest",
                    f"{loan['penalty_daily_rate_percent']}% per day on overdue amounts; "
                    f"investors receive {loan.get('penalty_investor_share_percent') or '0'}% of it",
                )
            )
    term_months = loan.get("term_months")
    maturity_date = str(loan.get("maturity_date") or "").strip()
    term_parts = [f"{term_months} months" if term_months else "", maturity_date]
    if maturity_date:
        term_parts[1] = f"maturity {maturity_date}"
    items.append(("Term", ", ".join(part for part in term_parts if part)))
    items.append(("Repayment", str(loan.get("repayment_type") or "")))
    borrower_name = str(borrower.get("legal_name") or borrower.get("display_name") or "")
    items.append(("Borrower", borrower_name))
    if is_originator_claim:
        items.append(
            (
                "Loan Originator",
                str(originator.get("legal_name") or originator.get("public_name") or ""),
            )
        )
    items.append(("Agreement no.", str(order.get("agreement_no") or "")))
    return transaction, [(label, value or "Not recorded") for label, value in items]


RESALE_LISTING_TRANSACTION_LABEL = "Resale-market listing"
RESALE_PURCHASE_TRANSACTION_LABEL = "Resale-market purchase"


def _secondary_market_summary(
    acceptance: DocumentAcceptanceEvidence,
) -> tuple[str, list[tuple[str, str]]] | None:
    """Transaction details that resale listing or purchase terms evidence (QA 2026-12-04).

    From the acceptance snapshot, which the platform built itself from the holding or the
    listing (SECCODE-11): the loan, the currency, the price and its parts, and the time of the
    acceptance, as the investment agreements show them.
    """
    category = str(acceptance.category)
    if category not in {
        DocumentCategory.SECONDARY_MARKET_LISTING,
        DocumentCategory.SECONDARY_MARKET_PURCHASE,
    }:
        return None
    snapshot = _snapshot_dict(acceptance.data_snapshot)
    terms = _snapshot_dict(snapshot.get("listing"))
    if not terms:
        # Evidence from before the server-built snapshot: no transaction terms to show.
        return None
    currency = terms.get("currency") or snapshot.get("currency")
    selling = category == DocumentCategory.SECONDARY_MARKET_LISTING
    transaction = RESALE_LISTING_TRANSACTION_LABEL if selling else RESALE_PURCHASE_TRANSACTION_LABEL
    if selling and str(snapshot.get("action") or "") == "edit":
        transaction = f"{transaction} (price change)"

    def money(key: str) -> str:
        value = terms.get(key)
        return _document_money_label(value, currency) if type(value) is int else ""

    price_bps = terms.get("price_bps")
    price = money("transfer_price_minor")
    if price and type(price_bps) is int:
        price = f"{price} ({_format_bps_percent_for_document(price_bps)}% of the principal)"
    items: list[tuple[str, str]] = [
        ("Transaction", transaction),
        ("Loan", _loan_title_from_snapshot(snapshot)),
        ("Currency", str(currency or "")),
        ("Outstanding principal", money("current_principal_minor")),
        ("Price", price),
        ("Accrued interest", money("accrued_interest_minor")),
    ]
    if selling:
        items.append(("Seller fee", money("maker_fee_minor")))
        items.append(("Net amount to the seller", money("seller_net_proceeds_minor")))
    else:
        items.append(("Buyer fee", money("taker_fee_minor")))
        items.append(("Total to pay", money("buyer_total_cost_minor")))
    items.append(("Price date", str(terms.get("pricing_date") or "")))
    items.append(
        (
            "Accepted",
            acceptance.accepted_at.astimezone(business_timezone()).strftime("%Y-%m-%d %H:%M %Z"),
        )
    )
    return transaction, [(label, value or "Not recorded") for label, value in items]


def _render_acceptance_cover_page(
    canvas: _PdfDocumentCanvas,
    *,
    acceptance: DocumentAcceptanceEvidence,
    document_title: str,
) -> None:
    y = _pdf_page_header(canvas, document_title=document_title, compact=False)
    title_lines = _pdf_wrap_text(document_title, width=PDF_CONTENT_WIDTH, font_size=17.2)
    title_y = y
    for line in title_lines:
        canvas.text(x=PDF_MARGIN_X, y=title_y, text=line, size=17.2, font="F2")
        title_y -= 19.0
    investment = _investment_summary(acceptance)
    resale = _secondary_market_summary(acceptance) if investment is None else None
    if investment is not None:
        subtitle = f"{investment[0]} agreement - accepted document evidence package"
    elif resale is not None:
        subtitle = f"{resale[0]} terms - accepted document evidence package"
    else:
        subtitle = "Accepted document evidence package"
    canvas.text(x=PDF_MARGIN_X, y=title_y - 2, text=subtitle, size=10.5, color=PDF_MUTED)
    y = title_y - 35
    summary_box = (
        ("Investment", investment[1])
        if investment is not None
        else ("Resale", resale[1])
        if resale is not None
        else None
    )
    if summary_box is not None:
        y = (
            _pdf_key_value_box(
                canvas,
                x=PDF_MARGIN_X,
                y=y,
                width=PDF_CONTENT_WIDTH,
                title=summary_box[0],
                items=summary_box[1],
            )
            - 14
        )
    snapshot = acceptance.data_snapshot if isinstance(acceptance.data_snapshot, dict) else {}
    raw_user_snapshot = snapshot.get("user")
    user_snapshot: dict[str, Any] = raw_user_snapshot if isinstance(raw_user_snapshot, dict) else {}
    left_y = _pdf_key_value_box(
        canvas,
        x=PDF_MARGIN_X,
        y=y,
        width=(PDF_CONTENT_WIDTH - 14) / 2,
        title="Accepted by",
        items=[
            ("Name", str(user_snapshot.get("full_name") or "Unavailable")),
            ("Email", str(user_snapshot.get("email") or "Unavailable")),
            ("Account", str(user_snapshot.get("account_type") or "Unavailable")),
            ("Accepted", acceptance.accepted_at.isoformat()),
        ],
    )
    right_y = _pdf_key_value_box(
        canvas,
        x=PDF_MARGIN_X + ((PDF_CONTENT_WIDTH - 14) / 2) + 14,
        y=y,
        width=(PDF_CONTENT_WIDTH - 14) / 2,
        title="Evidence",
        items=[
            ("Acceptance", str(acceptance.id)),
            ("Category", acceptance.category),
            ("Version", str(acceptance.template_version_number)),
            ("Hash", acceptance.template_hash[:28] + "..."),
        ],
    )
    y = min(left_y, right_y) - 20
    canvas.rect(
        x=PDF_MARGIN_X,
        y=y - 86,
        width=PDF_CONTENT_WIDTH,
        height=86,
        fill=PDF_INFO_FILL,
        stroke=PDF_RULE,
    )
    canvas.text(x=PDF_MARGIN_X + 12, y=y - 17, text="Source of truth", size=8.4, font="F2")
    note = (
        "This PDF is generated from immutable BANXUM clickwrap evidence: the accepted template "
        "version, content hash, server-owned user/operator snapshot, accepted checkbox labels, "
        "context and timestamp. It is a presentation artifact; the recorded evidence remains "
        "authoritative."
    )
    text_y = y - 33
    for line in _pdf_wrap_text(note, width=PDF_CONTENT_WIDTH - 24, font_size=7.4):
        canvas.text(x=PDF_MARGIN_X + 12, y=text_y, text=line, size=7.4)
        text_y -= 9.8
    y -= 112
    canvas.text(
        x=PDF_MARGIN_X,
        y=y,
        text="Accepted checkboxes",
        size=9.0,
        font="F2",
        color=PDF_PRIMARY,
    )
    y -= 15
    for label in acceptance.accepted_checkbox_labels:
        y = _pdf_draw_wrapped_text(
            canvas,
            y=y,
            text=f"- {label}",
            document_title=document_title,
            x=PDF_MARGIN_X + 8,
            width=PDF_CONTENT_WIDTH - 8,
            size=7.6,
            line_height=10.0,
            after=4,
        )


def _render_acceptance_toc_page(
    canvas: _PdfDocumentCanvas,
    *,
    document_title: str,
    toc_entries: list[_DocumentTocEntry],
) -> None:
    canvas.new_page()
    y = _pdf_page_header(canvas, document_title=document_title, compact=False)
    canvas.text(x=PDF_MARGIN_X, y=y, text="Table of contents", size=17, font="F2")
    y -= 29
    if not toc_entries:
        canvas.text(
            x=PDF_MARGIN_X,
            y=y,
            text="This document has no section headings. The full text follows.",
            size=8.2,
            color=PDF_MUTED,
        )
        return
    for entry in toc_entries[:42]:
        indent = 13.0 if entry.level > 1 else 0.0
        size = 7.6 if entry.level > 1 else 8.1
        font = "F1" if entry.level > 1 else "F2"
        title_lines = _pdf_wrap_text(
            entry.title,
            width=PDF_CONTENT_WIDTH - indent - 42,
            font_size=size,
            max_lines=1,
        )
        canvas.text(x=PDF_MARGIN_X + indent, y=y, text=title_lines[0], size=size, font=font)
        canvas.text(
            x=PDF_PAGE_WIDTH - PDF_MARGIN_X - 18,
            y=y,
            text=str(entry.page_number),
            size=size,
            font=font,
            color=PDF_MUTED,
        )
        y -= 13.0
        if y < PDF_BODY_BOTTOM + 15:
            canvas.text(
                x=PDF_MARGIN_X,
                y=y,
                text="Additional sub-sections continue in the document body.",
                size=7.1,
                color=PDF_MUTED,
            )
            break


def _render_document_body_canvas(
    *,
    rendered_body: str,
    document_title: str,
    page_offset: int,
) -> tuple[_PdfDocumentCanvas, float, list[_DocumentTocEntry]]:
    body_canvas = _PdfDocumentCanvas()
    y = _pdf_page_header(body_canvas, document_title=document_title, compact=True)
    toc_entries: list[_DocumentTocEntry] = []
    for raw_block in re.split(r"\n[ \t]*\n", rendered_body):
        block = raw_block.strip()
        if not block:
            continue
        y = _pdf_draw_body_block(
            body_canvas,
            y=y,
            block=block,
            document_title=document_title,
            toc_entries=toc_entries,
            page_offset=page_offset,
        )
    return body_canvas, y, toc_entries


def _render_acceptance_body_pages(
    *,
    acceptance: DocumentAcceptanceEvidence,
    rendered_body: str,
    document_title: str,
    page_offset: int,
) -> tuple[list[list[str]], list[_DocumentTocEntry]]:
    subscription = acceptance.data_snapshot.get("originator_subscription")
    if (
        isinstance(subscription, dict)
        and subscription.get("distribution_model") == "par_component_v2"
    ):
        currency = str(subscription["currency"])
        appendix = [
            "LO subscription economics recorded at acceptance",
            str(subscription["rights"]),
            f"Funding deadline: {subscription['funding_deadline']}\n"
            f"LO boundary installment: {subscription['boundary_installment_date']}\n"
            "Post-boundary loan principal: "
            + _format_minor_units_for_document(
                int(subscription["post_boundary_principal_minor"]), currency
            )
            + "\nInvestor interest participation: "
            + _format_bps_percent_for_document(
                int(subscription["investor_interest_participation_bps"])
            )
            + "% of proportional contractual interest\nInvestor penalty participation: "
            + _format_bps_percent_for_document(
                int(subscription["investor_penalty_participation_bps"])
            )
            + "% of proportional penalty\nUnderlying borrower coupon: "
            + _format_bps_percent_for_document(int(subscription["underlying_coupon_bps"]))
            + "% annually\nSkin in the game: "
            + _format_bps_percent_for_document(int(subscription["skin_in_the_game_bps"]))
            + "%\nPurchase price: par. Primary purchase fee: zero.",
            f"Schedule revision: {subscription['schedule_revision']}\n"
            f"Import reference: {subscription['loan_import_id']}\n"
            f"Source SHA-256: {subscription['schedule_source_sha256']}",
        ]
        for row in subscription["schedule"]:
            appendix.append(
                f"Installment {row['installment_number']} due {row['due_date']}\n"
                + " / ".join(
                    f"{label}: {_format_minor_units_for_document(int(row[key]), currency)}"
                    for label, key in (
                        ("Principal", "principal_minor"),
                        ("Interest", "interest_minor"),
                        ("Penalty", "penalty_minor"),
                        ("Legal/recovery costs", "fee_minor"),
                    )
                )
            )
        rendered_body += "\n\n" + "\n\n".join(appendix)
    body_canvas, y, toc_entries = _render_document_body_canvas(
        rendered_body=rendered_body,
        document_title=document_title,
        page_offset=page_offset,
    )
    y = _pdf_ensure_space(body_canvas, y=y, required_height=150, document_title=document_title)
    canvas = body_canvas
    canvas.text(
        x=PDF_MARGIN_X,
        y=y,
        text="Acceptance evidence",
        size=12.0,
        font="F2",
        color=PDF_PRIMARY,
    )
    y -= 18
    evidence_rows = [
        ["Field", "Value"],
        ["Platform", str(settings.PLATFORM_BRAND_NAME)],
        ["Operator", str(settings.LEGAL_OPERATOR_NAME)],
        ["Acceptance ID", str(acceptance.id)],
        ["User ID", str(acceptance.user_id)],
        ["Context", f"{acceptance.context_type}:{acceptance.context_id}"],
        ["Accepted at", acceptance.accepted_at.isoformat()],
        ["Template version ID", str(acceptance.template_version_id)],
        ["Template hash", acceptance.template_hash],
        ["Renderer", DOCUMENT_ARTIFACT_RENDERER_VERSION],
    ]
    _pdf_draw_table(canvas, y=y, rows=evidence_rows, document_title=document_title)
    return body_canvas.pages, toc_entries


def _pdf_canvas_bytes(canvas: _PdfDocumentCanvas) -> bytes:
    objects: dict[int, bytes] = {}
    page_object_ids: list[int] = []
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    font_ids: dict[str, int] = {}
    for offset, (font_name, font_object) in enumerate(PDF_STANDARD_FONT_OBJECTS.items()):
        font_ids[font_name] = 3 + offset
        objects[3 + offset] = font_object
    font_resources = " ".join(f"/{name} {object_id} 0 R" for name, object_id in font_ids.items())

    next_id = 3 + len(font_ids)
    for page_commands in canvas.pages:
        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_object_ids.append(page_id)
        content = "\n".join(page_commands).encode("latin-1", errors="replace")
        objects[content_id] = (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream"
        )
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {int(PDF_PAGE_WIDTH)} {int(PDF_PAGE_HEIGHT)}] "
        ).encode("ascii") + (
            f"/Resources << /Font << {font_resources} >> >> /Contents {content_id} 0 R >>"
        ).encode("ascii")

    kids = " ".join(f"{page_id} 0 R" for page_id in page_object_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_object_ids)} >>".encode("ascii")

    ordered_ids = sorted(objects)
    buffer = io.BytesIO()
    buffer.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {0: 0}
    for object_id in ordered_ids:
        offsets[object_id] = buffer.tell()
        buffer.write(f"{object_id} 0 obj\n".encode("ascii"))
        buffer.write(objects[object_id])
        buffer.write(b"\nendobj\n")
    xref_offset = buffer.tell()
    max_id = max(ordered_ids)
    buffer.write(f"xref\n0 {max_id + 1}\n".encode("ascii"))
    buffer.write(b"0000000000 65535 f \n")
    for object_id in range(1, max_id + 1):
        offset = offsets.get(object_id, 0)
        status = "n" if object_id in offsets else "f"
        generation = "00000" if object_id in offsets else "65535"
        buffer.write(f"{offset:010d} {generation} {status} \n".encode("ascii"))
    buffer.write(
        f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buffer.getvalue()


def _acceptance_pdf_bytes(
    *,
    acceptance: DocumentAcceptanceEvidence,
    rendered_body: str,
) -> bytes:
    document_title = acceptance.template_version.title
    if (
        acceptance.category == DocumentCategory.REGISTRATION
        and "{{formation." in acceptance.template_version.body
    ):
        # Standard PDF fonts cannot print every verified name. Never substitute a question mark.
        try:
            (document_title + rendered_body).encode("cp1252")
        except UnicodeEncodeError:
            from backend.apps.documents.formation_pdf import render_unicode_agreement

            try:
                return render_unicode_agreement(
                    title=document_title,
                    body=rendered_body,
                    reference=str(acceptance.pk),
                    source_hash=acceptance.template_hash,
                    labels=list(acceptance.accepted_checkbox_labels),
                )
            except ValueError as exc:
                raise DocumentValidationError(
                    "The individual contract could not be printed with the verified characters."
                ) from exc
    body_pages, toc_entries = _render_acceptance_body_pages(
        acceptance=acceptance,
        rendered_body=rendered_body,
        document_title=document_title,
        page_offset=2,
    )
    canvas = _PdfDocumentCanvas()
    _render_acceptance_cover_page(canvas, acceptance=acceptance, document_title=document_title)
    _render_acceptance_toc_page(canvas, document_title=document_title, toc_entries=toc_entries)
    canvas.pages.extend(body_pages)
    page_count = len(canvas.pages)
    for page_number in range(1, page_count + 1):
        _pdf_footer(
            canvas,
            page_number=page_number,
            page_count=page_count,
            acceptance_id=str(acceptance.id),
        )
    return _pdf_canvas_bytes(canvas)


def _simple_pdf_bytes(lines: list[str]) -> bytes:
    wrapped_lines: list[str] = []
    for line in lines:
        wrapped_lines.extend(textwrap.wrap(line, width=112) or [""])
    page_lines = [wrapped_lines[index : index + 62] for index in range(0, len(wrapped_lines), 62)]
    if not page_lines:
        page_lines = [["No document content."]]

    objects: dict[int, bytes] = {}
    page_object_ids: list[int] = []
    objects[1] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[3] = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"

    next_id = 4
    for page_number, lines_for_page in enumerate(page_lines, start=1):
        content_id = next_id
        page_id = next_id + 1
        next_id += 2
        page_object_ids.append(page_id)
        text_commands = ["BT", "/F1 8 Tf", "10 TL", "36 800 Td"]
        for line in lines_for_page:
            text_commands.append(f"({_pdf_escape(line)}) Tj")
            text_commands.append("T*")
        text_commands.extend(["T*", f"(Page {page_number} of {len(page_lines)}) Tj", "ET"])
        content = "\n".join(text_commands).encode("latin-1", errors="replace")
        objects[content_id] = (
            f"<< /Length {len(content)} >>\nstream\n".encode("ascii") + content + b"\nendstream"
        )
        objects[page_id] = (
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
            + f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>".encode(
                "ascii"
            )
        )

    kids = " ".join(f"{page_id} 0 R" for page_id in page_object_ids)
    objects[2] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_object_ids)} >>".encode("ascii")
    ordered_ids = sorted(objects)
    buffer = io.BytesIO()
    buffer.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = {0: 0}
    for object_id in ordered_ids:
        offsets[object_id] = buffer.tell()
        buffer.write(f"{object_id} 0 obj\n".encode("ascii"))
        buffer.write(objects[object_id])
        buffer.write(b"\nendobj\n")
    xref_offset = buffer.tell()
    max_id = max(ordered_ids)
    buffer.write(f"xref\n0 {max_id + 1}\n".encode("ascii"))
    buffer.write(b"0000000000 65535 f \n")
    for object_id in range(1, max_id + 1):
        offset = offsets.get(object_id, 0)
        status = "n" if object_id in offsets else "f"
        generation = "00000" if object_id in offsets else "65535"
        buffer.write(f"{offset:010d} {generation} {status} \n".encode("ascii"))
    buffer.write(
        f"trailer\n<< /Size {max_id + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return buffer.getvalue()


def _safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_.-]+", "-", value.strip().lower()).strip("-")
    return (cleaned or "document")[:80]


def _artifact_manifest(
    *,
    acceptance: DocumentAcceptanceEvidence,
    rendered_body: str,
    output_format: str,
    content_type: str,
    filename: str,
    content_sha256: str,
    purpose: str,
) -> dict[str, Any]:
    return {
        "document_kind": "acceptance_evidence",
        "acceptance_id": str(acceptance.id),
        "user_id": str(acceptance.user_id),
        "category": acceptance.category,
        "template_id": str(acceptance.template_id),
        "template_version_id": str(acceptance.template_version_id),
        "template_version_number": acceptance.template_version_number,
        "template_hash": acceptance.template_hash,
        "context_type": acceptance.context_type,
        "context_id": acceptance.context_id,
        "accepted_at": acceptance.accepted_at.isoformat(),
        "output_format": output_format,
        "content_type": content_type,
        "filename": filename,
        "content_sha256": content_sha256,
        "purpose": purpose,
        "renderer_version": DOCUMENT_ARTIFACT_RENDERER_VERSION,
        "rendered_body_sha256": hashlib.sha256(rendered_body.encode("utf-8")).hexdigest(),
        "source_of_truth": "template_version_and_acceptance_snapshot",
        "disclosure_redacted": bool(acceptance.data_snapshot.get("disclosure_note")),
        "disclosure_note": acceptance.data_snapshot.get("disclosure_note", ""),
        "legal_content_status": "template_content_must_be_approved_before_production_use",
    }


def acceptance_disclosure_snapshot(acceptance: DocumentAcceptanceEvidence) -> dict[str, Any]:
    """Keep legacy private LO identities out of downloadable/public evidence copies."""
    snapshot = copy.deepcopy(acceptance.data_snapshot or {})
    borrower = snapshot.get("borrower")
    if (
        snapshot.get("originator")
        and isinstance(borrower, dict)
        and borrower.get("legal_name_published") is not True
        and borrower.get("legal_name") != borrower.get("display_name")
    ):
        borrower["legal_name"] = borrower.get("display_name") or "Undisclosed borrower"
        snapshot["disclosure_note"] = (
            "An internal borrower identity is withheld from this copy. "
            "The original acceptance evidence remains unchanged in the restricted audit record."
        )
    return snapshot


def _acceptance_render_context(
    acceptance: DocumentAcceptanceEvidence,
    *,
    formation_record: ContractFormationRecord | None = None,
) -> dict[str, Any]:
    snapshot = dict(acceptance.data_snapshot or {})
    evidence = {
        "id": str(acceptance.id),
        "category": acceptance.category,
        "template_hash": acceptance.template_hash,
        "template_version_number": acceptance.template_version_number,
        "context_type": acceptance.context_type,
        "context_id": acceptance.context_id,
        "accepted_at": acceptance.accepted_at.isoformat(),
        "checkbox_labels": list(acceptance.accepted_checkbox_labels),
    }
    document = {
        "title": acceptance.template_version.title,
        "template_key": acceptance.template.template_key,
        "language": acceptance.template.language,
        "version_number": acceptance.template_version_number,
        "content_hash": acceptance.template_hash,
    }
    merged = _deep_merge(snapshot, {"acceptance": evidence, "document": document})
    if acceptance.category == DocumentCategory.REGISTRATION:
        # Investor GTC v3.37 clause 23.3: the individualised copy (party and formation record).
        merged = _deep_merge(
            merged,
            import_module("backend.apps.documents.formation").formation_render_context(
                acceptance, formation_record
            ),
        )
    return merged


def render_formation_pdf(
    acceptance: DocumentAcceptanceEvidence, formation: ContractFormationRecord
) -> bytes:
    context = _acceptance_render_context(acceptance, formation_record=formation)
    body = _render_template_text(body=acceptance.template_version.body, context=context)
    return _acceptance_pdf_bytes(acceptance=acceptance, rendered_body=body)


def _acceptance_rows(
    *,
    acceptance: DocumentAcceptanceEvidence,
    rendered_body: str,
) -> list[dict[str, Any]]:
    return [
        {"field": "document_title", "value": acceptance.template_version.title},
        {"field": "category", "value": acceptance.category},
        {"field": "template_key", "value": acceptance.template.template_key},
        {"field": "template_version_id", "value": str(acceptance.template_version_id)},
        {"field": "template_version_number", "value": acceptance.template_version_number},
        {"field": "template_hash", "value": acceptance.template_hash},
        {"field": "accepted_at", "value": acceptance.accepted_at.isoformat()},
        {"field": "context_type", "value": acceptance.context_type},
        {"field": "context_id", "value": acceptance.context_id},
        {
            "field": "accepted_checkbox_labels",
            "value": "; ".join(str(label) for label in acceptance.accepted_checkbox_labels),
        },
        {"field": "rendered_body", "value": rendered_body},
        {"field": "data_snapshot_json", "value": acceptance.data_snapshot},
    ]


def _acceptance_pdf_lines(
    *,
    acceptance: DocumentAcceptanceEvidence,
    rendered_body: str,
) -> list[str]:
    snapshot = acceptance.data_snapshot if isinstance(acceptance.data_snapshot, dict) else {}
    raw_user_snapshot = snapshot.get("user")
    user_snapshot: dict[str, Any] = raw_user_snapshot if isinstance(raw_user_snapshot, dict) else {}
    accepted_by = str(user_snapshot.get("full_name") or "").strip()
    accepted_email = str(user_snapshot.get("email") or "").strip()
    accepted_account_type = str(user_snapshot.get("account_type") or "").strip()
    return [
        acceptance.template_version.title,
        "",
        *rendered_body.splitlines(),
        "",
        "Acceptance Evidence",
        f"Platform: {settings.PLATFORM_BRAND_NAME}",
        f"Operator: {settings.LEGAL_OPERATOR_NAME}",
        f"Acceptance ID: {acceptance.id}",
        f"User ID: {acceptance.user_id}",
        f"Accepted by: {accepted_by or 'Unavailable'}",
        f"Accepted email: {accepted_email or 'Unavailable'}",
        f"Accepted account type: {accepted_account_type or 'Unavailable'}",
        f"Category: {acceptance.category}",
        f"Context: {acceptance.context_type}:{acceptance.context_id}",
        f"Accepted at: {acceptance.accepted_at.isoformat()}",
        f"Template version ID: {acceptance.template_version_id}",
        f"Template version number: {acceptance.template_version_number}",
        f"Template hash: {acceptance.template_hash}",
        "Accepted checkboxes:",
        *[f"- {label}" for label in acceptance.accepted_checkbox_labels],
        "",
        "This artifact is regenerated from immutable BANXUM clickwrap evidence. "
        "The accepted template version, content hash, data snapshot, context, timestamp, "
        "IP/user-agent where available, and checkbox labels remain the source of truth.",
    ]


@transaction.atomic
def create_document_template_version(
    command: CreateDocumentTemplateVersionCommand,
) -> DocumentTemplateVersion:
    _require_superadmin_actor(command.actor)
    category = _category(command.category)
    template_key = _template_key(command.template_key)
    language = _language(command.language)
    name = _clean_required(command.name, "Name")
    title = _clean_required(command.title, "Title")
    body = _clean_required(command.body, "Body")
    checkbox_labels = _clean_checkbox_labels(
        command.checkbox_labels, allow_empty=category in READ_ONLY_DOCUMENT_CATEGORIES
    )
    if category in READ_ONLY_DOCUMENT_CATEGORIES and checkbox_labels:
        raise DocumentValidationError("This document is published for reading only: no checkbox.")
    variable_schema = _variable_schema(category, command.variable_schema)
    _validate_template_placeholders(body, variable_schema)
    if command.publish_now:
        _validate_publishable_legal_body(body)

    template, created = DocumentTemplate.objects.select_for_update().get_or_create(
        category=category,
        template_key=template_key,
        language=language,
        defaults={
            "name": name,
            "description": command.description.strip(),
            "created_by_superadmin_id": command.actor.pk,
            "updated_by_superadmin_id": command.actor.pk,
        },
    )
    if not created:
        template.name = name
        template.description = command.description.strip()
        template.updated_by_superadmin_id = command.actor.pk
        template.save(
            update_fields=["name", "description", "updated_by_superadmin_id", "updated_at"]
        )
    document_file = _template_pdf_file(command.document_pdf_file_id, template=template)
    if command.publish_now and document_file is not None:
        _approve_template_pdf(document_file)
    version_number = _next_version_number(template)
    status = (
        DocumentTemplateVersionStatus.PUBLISHED
        if command.publish_now
        else DocumentTemplateVersionStatus.DRAFT
    )
    published_at = timezone.now() if command.publish_now else None
    content_hash = _content_hash(
        category=category,
        template_key=template_key,
        language=language,
        title=title,
        body=body,
        checkbox_labels=checkbox_labels,
        variable_schema=variable_schema,
        document_pdf_sha256=str(document_file.checksum_sha256) if document_file else "",
    )
    version = cast(
        DocumentTemplateVersion,
        DocumentTemplateVersion.objects.create(
            template=template,
            version_number=version_number,
            status=status,
            title=title,
            body=body,
            checkbox_labels=checkbox_labels,
            variable_schema=variable_schema,
            content_hash=content_hash,
            created_by_superadmin_id=command.actor.pk,
            published_at=published_at,
            legal_review_reference=command.legal_review_reference.strip(),
            metadata=command.metadata or {},
            document_file=document_file,
        ),
    )
    if command.publish_now:
        template.current_published_version = version
        template.updated_by_superadmin_id = command.actor.pk
        template.save(
            update_fields=[
                "current_published_version",
                "updated_by_superadmin_id",
                "updated_at",
            ]
        )

    actor_ref = actor_ref_for_user(command.actor)
    event_metadata = {
        "category": category,
        "template_id": str(template.id),
        "template_version_id": str(version.id),
        "template_key": template_key,
        "language": language,
        "version_number": version.version_number,
        "status": version.status,
        "content_hash": version.content_hash,
        "created_template": created,
        "document_pdf_sha256": str(document_file.checksum_sha256) if document_file else "",
    }
    event_type = (
        DocumentEventType.TEMPLATE_CREATED if created else DocumentEventType.VERSION_CREATED
    )
    _record_document_event(
        template=template,
        template_version=version,
        category=category,
        actor=command.actor,
        event_type=event_type,
        note=command.note,
        metadata=event_metadata,
    )
    if command.publish_now:
        _record_document_event(
            template=template,
            template_version=version,
            category=category,
            actor=command.actor,
            event_type=DocumentEventType.VERSION_PUBLISHED,
            note=command.note,
            metadata=event_metadata,
        )
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="document.template_version_created",
            target_type="DocumentTemplateVersion",
            target_id=str(version.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="DocumentTemplateVersionCreated",
            aggregate_type="DocumentTemplateVersion",
            aggregate_id=str(version.id),
            payload=event_metadata,
            idempotency_key=f"document-template-version:{version.id}:created",
        )
    )
    if command.publish_now:
        record_audit_event(
            AuditCommand(
                actor=actor_ref,
                action="document.template_version_published",
                target_type="DocumentTemplateVersion",
                target_id=str(version.id),
                metadata=event_metadata,
            )
        )
        record_domain_event(
            DomainEventCommand(
                event_type="DocumentTemplateVersionPublished",
                aggregate_type="DocumentTemplateVersion",
                aggregate_id=str(version.id),
                payload=event_metadata,
                idempotency_key=f"document-template-version:{version.id}:published",
            )
        )
    return version


@transaction.atomic
def publish_document_template_version(
    command: PublishDocumentTemplateVersionCommand,
) -> DocumentTemplateVersion:
    _require_superadmin_actor(command.actor)
    source_version = cast(
        DocumentTemplateVersion | None,
        DocumentTemplateVersion.objects.select_related("template")
        .filter(id=command.template_version_id)
        .first(),
    )
    if source_version is None:
        raise DocumentValidationError("Template version does not exist.")
    template = source_version.template
    template = DocumentTemplate.objects.select_for_update().get(id=template.id)
    _validate_publishable_legal_body(source_version.body)
    if source_version.document_file_id is not None:
        stored = StoredFile.objects.select_for_update().get(id=source_version.document_file_id)
        _approve_template_pdf(stored)

    if (
        source_version.status == DocumentTemplateVersionStatus.PUBLISHED
        and template.current_published_version_id == source_version.id
    ):
        return source_version

    if source_version.status == DocumentTemplateVersionStatus.PUBLISHED:
        published_version = source_version
    else:
        current_version = cast(
            DocumentTemplateVersion | None,
            (
                DocumentTemplateVersion.objects.filter(
                    id=template.current_published_version_id
                ).first()
                if template.current_published_version_id
                else None
            ),
        )
        if (
            current_version is not None
            and current_version.status == DocumentTemplateVersionStatus.PUBLISHED
            and current_version.source_version_id == source_version.id
        ):
            return current_version
        published_version = cast(
            DocumentTemplateVersion,
            DocumentTemplateVersion.objects.create(
                template=template,
                version_number=_next_version_number(template),
                status=DocumentTemplateVersionStatus.PUBLISHED,
                title=source_version.title,
                body=source_version.body,
                checkbox_labels=source_version.checkbox_labels,
                variable_schema=source_version.variable_schema,
                content_hash=source_version.content_hash,
                created_by_superadmin_id=command.actor.pk,
                source_version_id=source_version.id,
                published_at=timezone.now(),
                legal_review_reference=(
                    command.legal_review_reference.strip() or source_version.legal_review_reference
                ),
                metadata={**source_version.metadata, **(command.metadata or {})},
                document_file=source_version.document_file,
            ),
        )

    template.current_published_version = published_version
    template.updated_by_superadmin_id = command.actor.pk
    template.save(
        update_fields=[
            "current_published_version",
            "updated_by_superadmin_id",
            "updated_at",
        ]
    )
    event_metadata = {
        "category": template.category,
        "template_id": str(template.id),
        "template_version_id": str(published_version.id),
        "source_version_id": str(source_version.id),
        "template_key": template.template_key,
        "language": template.language,
        "version_number": published_version.version_number,
        "content_hash": published_version.content_hash,
    }
    _record_document_event(
        template=template,
        template_version=published_version,
        category=template.category,
        actor=command.actor,
        event_type=DocumentEventType.VERSION_PUBLISHED,
        note=command.note,
        metadata=event_metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="document.template_version_published",
            target_type="DocumentTemplateVersion",
            target_id=str(published_version.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="DocumentTemplateVersionPublished",
            aggregate_type="DocumentTemplateVersion",
            aggregate_id=str(published_version.id),
            payload=event_metadata,
            idempotency_key=f"document-template-version:{published_version.id}:published",
        )
    )
    return published_version


def get_current_document_template(
    *,
    category: str,
    template_key: str = DEFAULT_TEMPLATE_KEY,
    language: str = "en",
) -> DocumentTemplateVersion:
    document_category = _category(category)
    key = _template_key(template_key)
    lang = _language(language)
    template = (
        DocumentTemplate.objects.select_related("current_published_version")
        .filter(category=document_category, template_key=key, language=lang)
        .first()
    )
    if template is None or template.current_published_version is None:
        raise DocumentValidationError("No published template exists for this category.")
    return template.current_published_version


def _acceptance_fingerprint(
    *,
    actor: Model,
    template_version: DocumentTemplateVersion,
    category: str,
    context_type: str,
    context_id: str,
    accepted_checkbox_labels: list[str],
    data_snapshot: dict[str, Any],
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "actor_id": str(actor.pk),
            "template_version_id": str(template_version.id),
            "template_hash": template_version.content_hash,
            "category": category,
            "context_type": context_type,
            "context_id": context_id,
            "accepted_checkbox_labels": accepted_checkbox_labels,
            "data_snapshot": data_snapshot,
            "idempotency_key": idempotency_key,
        }
    )


def _existing_acceptance_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> DocumentAcceptanceEvidence | None:
    existing = cast(
        DocumentAcceptanceEvidence | None,
        DocumentAcceptanceEvidence.objects.filter(idempotency_key=idempotency_key).first(),
    )
    if existing is None:
        return None
    if existing.metadata.get(ACCEPTANCE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise DocumentValidationError(
            "Idempotency key was already used for a different acceptance."
        )
    return existing


@transaction.atomic
def accept_document_terms(command: AcceptDocumentTermsCommand) -> DocumentAcceptanceEvidence:
    category = _category(command.category)
    context_type = _clean_context(command.context_type, "Context type")
    _require_lender_acceptance_actor(
        command.actor,
        category,
        context_type=context_type,
    )
    template_version = get_current_document_template(
        category=category,
        template_key=command.template_key,
        language=command.language,
    )
    _validate_publishable_legal_body(template_version.body)
    if (
        command.expected_template_version_id is not None
        and str(template_version.id) != command.expected_template_version_id
    ):
        raise DocumentValidationError("Accepted template version is not current.")
    accepted_labels = _clean_checkbox_labels(command.accepted_checkbox_labels)
    required_labels = list(cast(list[str], template_version.checkbox_labels))
    missing = [label for label in required_labels if label not in accepted_labels]
    if missing:
        raise DocumentValidationError("All required checkbox labels must be accepted.")
    context_id = _clean_context(command.context_id, "Context id")
    raw_data_snapshot = command.data_snapshot or {}
    if not isinstance(raw_data_snapshot, dict):
        raise DocumentValidationError("Data snapshot must be an object.")
    _assert_json_payload_size(raw_data_snapshot, "Data snapshot")
    data_snapshot = _acceptance_data_snapshot(
        command.actor,
        raw_data_snapshot,
        category=category,
        context_type=context_type,
        context_id=context_id,
    )
    _assert_json_payload_size(data_snapshot, "Data snapshot")
    if command.metadata is not None and not isinstance(command.metadata, dict):
        raise DocumentValidationError("Metadata must be an object.")
    _assert_json_payload_size(command.metadata or {}, "Metadata")
    idempotency_key = (command.idempotency_key or "").strip()
    if not idempotency_key:
        raise DocumentValidationError("Idempotency key is required.")
    if len(idempotency_key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise DocumentValidationError("Idempotency key is too long.")
    fingerprint = _acceptance_fingerprint(
        actor=command.actor,
        template_version=template_version,
        category=category,
        context_type=context_type,
        context_id=context_id,
        accepted_checkbox_labels=accepted_labels,
        data_snapshot=data_snapshot,
        idempotency_key=idempotency_key,
    )
    existing = _existing_acceptance_for_idempotency(
        idempotency_key,
        expected_fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    metadata = {**(command.metadata or {}), ACCEPTANCE_FINGERPRINT_METADATA_KEY: fingerprint}
    try:
        acceptance = cast(
            DocumentAcceptanceEvidence,
            DocumentAcceptanceEvidence.objects.create(
                user_id=command.actor.pk,
                category=category,
                template=template_version.template,
                template_version=template_version,
                template_version_number=template_version.version_number,
                template_hash=template_version.content_hash,
                context_type=context_type,
                context_id=context_id,
                accepted_checkbox_labels=accepted_labels,
                data_snapshot=data_snapshot,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                idempotency_key=idempotency_key,
                metadata=metadata,
            ),
        )
    except IntegrityError:
        existing_after_race = _existing_acceptance_for_idempotency(
            idempotency_key,
            expected_fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    event_metadata = {
        "user_id": str(command.actor.pk),
        "category": category,
        "template_id": str(template_version.template_id),
        "template_version_id": str(template_version.id),
        "template_version_number": template_version.version_number,
        "template_hash": template_version.content_hash,
        "context_type": context_type,
        "context_id": context_id,
        "accepted_checkbox_count": len(accepted_labels),
    }
    _record_document_event(
        template=template_version.template,
        template_version=template_version,
        category=category,
        actor=command.actor,
        event_type=DocumentEventType.ACCEPTED,
        metadata=event_metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="document.accepted",
            target_type="DocumentAcceptanceEvidence",
            target_id=str(acceptance.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="DocumentAccepted",
            aggregate_type="DocumentAcceptanceEvidence",
            aggregate_id=str(acceptance.id),
            payload=event_metadata,
            idempotency_key=f"document-acceptance:{acceptance.id}:accepted",
        )
    )
    return acceptance


@transaction.atomic
def _render_template_preview_text(*, body: str, context: dict[str, Any]) -> str:
    """Render a template for pre-acceptance reading.

    Server-known scopes (platform/operator) resolve; transaction-specific
    variables stay visible as readable [bracketed] placeholders instead of
    failing, because no acceptance snapshot exists yet.
    """

    def replace(match: re.Match[str]) -> str:
        path = match.group(1)
        try:
            value = _resolve_path(context, path)
        except DocumentValidationError:
            return f"[{path}]"
        if value is None:
            return ""
        if isinstance(value, dict | list):
            return _stable_json(value)
        return str(value)

    return PLACEHOLDER_PATTERN.sub(replace, body)


def _render_template_preview_cover_page(
    canvas: _PdfDocumentCanvas,
    *,
    version: DocumentTemplateVersion,
    document_title: str,
) -> None:
    y = _pdf_page_header(canvas, document_title=document_title, compact=False)
    title_lines = _pdf_wrap_text(document_title, width=PDF_CONTENT_WIDTH, font_size=17.2)
    title_y = y
    for line in title_lines:
        canvas.text(x=PDF_MARGIN_X, y=title_y, text=line, size=17.2, font="F2")
        title_y -= 19.0
    canvas.text(
        x=PDF_MARGIN_X,
        y=title_y - 2,
        text="Current published document - preview for reading before acceptance",
        size=10.5,
        color=PDF_MUTED,
    )
    y = title_y - 35
    template = version.template
    left_y = _pdf_key_value_box(
        canvas,
        x=PDF_MARGIN_X,
        y=y,
        width=(PDF_CONTENT_WIDTH - 14) / 2,
        title="Document",
        items=[
            ("Category", str(template.category)),
            ("Version", str(version.version_number)),
            ("Language", str(template.language)),
            ("Published", version.published_at.isoformat() if version.published_at else ""),
        ],
    )
    right_y = _pdf_key_value_box(
        canvas,
        x=PDF_MARGIN_X + ((PDF_CONTENT_WIDTH - 14) / 2) + 14,
        y=y,
        width=(PDF_CONTENT_WIDTH - 14) / 2,
        title="Integrity",
        items=[
            ("Template", str(template.id)),
            ("Version ID", str(version.id)),
            ("Hash", version.content_hash[:28] + "..."),
            ("Operator", str(settings.LEGAL_OPERATOR_NAME)),
        ],
    )
    y = min(left_y, right_y) - 20
    canvas.rect(
        x=PDF_MARGIN_X,
        y=y - 74,
        width=PDF_CONTENT_WIDTH,
        height=74,
        fill=PDF_INFO_FILL,
        stroke=PDF_RULE,
    )
    canvas.text(
        x=PDF_MARGIN_X + 12, y=y - 17, text="How to read this document", size=8.4, font="F2"
    )
    note = (
        "This is the exact server-published document version you accept in the platform. "
        "Values shown in [brackets] are transaction-specific and are filled with your real "
        "order, account and loan data at acceptance time; the accepted evidence PDF with "
        "those values is available from Documents after acceptance."
    )
    text_y = y - 33
    for line in _pdf_wrap_text(note, width=PDF_CONTENT_WIDTH - 24, font_size=7.4):
        canvas.text(x=PDF_MARGIN_X + 12, y=text_y, text=line, size=7.4)
        text_y -= 9.8


def _template_preview_pdf_bytes(
    *,
    version: DocumentTemplateVersion,
    rendered_body: str,
) -> bytes:
    document_title = version.title
    body_canvas, _y, toc_entries = _render_document_body_canvas(
        rendered_body=rendered_body,
        document_title=document_title,
        page_offset=2,
    )
    canvas = _PdfDocumentCanvas()
    _render_template_preview_cover_page(canvas, version=version, document_title=document_title)
    _render_acceptance_toc_page(canvas, document_title=document_title, toc_entries=toc_entries)
    canvas.pages.extend(body_canvas.pages)
    page_count = len(canvas.pages)
    for page_number in range(1, page_count + 1):
        _pdf_footer(
            canvas,
            page_number=page_number,
            page_count=page_count,
            label=(
                f"{settings.PLATFORM_BRAND_NAME} published document preview. Version {version.id}."
            ),
        )
    return _pdf_canvas_bytes(canvas)


def render_current_template_preview(
    *,
    category: str,
    template_key: str = DEFAULT_TEMPLATE_KEY,
    language: str = "en",
) -> dict[str, Any]:
    """PDF of the current published template for pre-acceptance download."""
    version = get_current_document_template(
        category=category,
        template_key=template_key,
        language=language,
    )
    if version.document_file_id is not None:
        # 2026-12-07: the official PDF of the version is the download (the lawyers' layout).
        pdf_content = template_pdf_bytes(version)
        return {
            "template_version_id": str(version.id),
            "category": str(version.template.category),
            "title": version.title,
            "version_number": version.version_number,
            "content_hash": version.content_hash,
            "content_type": PDF_CONTENT_TYPE,
            "content_encoding": BASE64_CONTENT_ENCODING,
            "filename": f"{_safe_filename(version.title)}.pdf",
            "content": base64.b64encode(pdf_content).decode("ascii"),
        }
    support_email = ""
    try:
        support_email = str(get_platform_setting_value("platform.support_email") or "")
    except Exception:  # noqa: BLE001 - preview must render even if settings are unseeded
        support_email = ""
    context = {
        "platform": {
            "name": str(settings.PLATFORM_BRAND_NAME),
            "support_email": support_email,
        },
        "operator": {"name": str(settings.LEGAL_OPERATOR_NAME)},
    }
    rendered_body = _render_template_preview_text(body=version.body, context=context)
    pdf_bytes = _template_preview_pdf_bytes(version=version, rendered_body=rendered_body)
    filename = f"{_safe_filename(version.title)}.pdf"
    return {
        "template_version_id": str(version.id),
        "category": str(version.template.category),
        "title": version.title,
        "version_number": version.version_number,
        "content_hash": version.content_hash,
        "content_type": PDF_CONTENT_TYPE,
        "content_encoding": BASE64_CONTENT_ENCODING,
        "filename": filename,
        "content": base64.b64encode(pdf_bytes).decode("ascii"),
    }


def render_document_acceptance_artifact(
    command: RenderDocumentAcceptanceArtifactCommand,
) -> RenderedDocumentArtifact:
    output_format = _artifact_output_format(command.output_format)
    purpose = _artifact_purpose(command.purpose)
    if command.metadata is not None and not isinstance(command.metadata, dict):
        raise DocumentValidationError("Metadata must be an object.")
    acceptance = cast(
        DocumentAcceptanceEvidence | None,
        DocumentAcceptanceEvidence.objects.select_related("template", "template_version")
        .filter(id=command.acceptance_id)
        .first(),
    )
    if acceptance is None:
        raise DocumentValidationError("Document evidence was not found.")
    if not _document_access_allowed(command.actor, acceptance):
        raise DocumentAuthorizationError("Document evidence is not available to this account.")
    if acceptance.context_type == "primary_order_batch":
        raise DocumentValidationError(
            "Batch authorization evidence is represented by the individual investment "
            "agreements created for each order."
        )

    acceptance = copy.copy(acceptance)
    acceptance.data_snapshot = acceptance_disclosure_snapshot(acceptance)
    context = _acceptance_render_context(acceptance)
    rendered_body = _render_template_text(
        body=acceptance.template_version.body,
        context=context,
    )
    if acceptance.data_snapshot.get("disclosure_note"):
        rendered_body += "\n\n" + str(acceptance.data_snapshot["disclosure_note"])
    filename_base = _safe_filename(
        f"{acceptance.template_version.title}-{acceptance.context_type}-{acceptance.context_id}"
    )
    if output_format == DocumentArtifactOutputFormat.CSV:
        content = _rows_to_csv(
            columns=["field", "value"],
            rows=_acceptance_rows(acceptance=acceptance, rendered_body=rendered_body),
        )
        content_bytes = content.encode("utf-8")
        content_type = CSV_CONTENT_TYPE
        content_encoding = TEXT_CONTENT_ENCODING
        filename = f"{filename_base}.csv"
        encoded_content = content
    else:
        issued = (
            ContractFormationRecord.objects.filter(acceptance_id=acceptance.pk)
            .values_list("issued_pdf", "issued_pdf_sha256")
            .first()
            if acceptance.category == DocumentCategory.REGISTRATION
            else None
        )
        if issued is not None:
            pdf_bytes = bytes(issued[0])
            if _content_sha256_bytes(pdf_bytes) != issued[1]:
                raise DocumentValidationError("The archived agreement could not be verified.")
        else:
            pdf_bytes = _acceptance_pdf_bytes(acceptance=acceptance, rendered_body=rendered_body)
        content_bytes = pdf_bytes
        content_type = PDF_CONTENT_TYPE
        content_encoding = BASE64_CONTENT_ENCODING
        filename = f"{filename_base}.pdf"
        encoded_content = base64.b64encode(pdf_bytes).decode("ascii")

    content_sha256 = _content_sha256_bytes(content_bytes)
    manifest = _artifact_manifest(
        acceptance=acceptance,
        rendered_body=rendered_body,
        output_format=output_format,
        content_type=content_type,
        filename=filename,
        content_sha256=content_sha256,
        purpose=purpose,
    )
    artifact = cast(
        DocumentRenderedArtifact,
        DocumentRenderedArtifact.objects.create(
            acceptance=acceptance,
            template=acceptance.template,
            template_version=acceptance.template_version,
            user_id=acceptance.user_id,
            actor_user_id=command.actor.pk,
            actor_account_type=_actor_account_type(command.actor),
            output_format=output_format,
            purpose=purpose,
            content_type=content_type,
            content_encoding=content_encoding,
            filename=filename,
            content_sha256=content_sha256,
            manifest=manifest,
            metadata=command.metadata or {},
        ),
    )
    event_metadata = {
        "acceptance_id": str(acceptance.id),
        "rendered_artifact_id": str(artifact.id),
        "user_id": str(acceptance.user_id),
        "category": acceptance.category,
        "template_version_id": str(acceptance.template_version_id),
        "context_type": acceptance.context_type,
        "context_id": acceptance.context_id,
        "output_format": output_format,
        "purpose": purpose,
        "content_sha256": content_sha256,
        "renderer_version": DOCUMENT_ARTIFACT_RENDERER_VERSION,
    }
    _record_document_event(
        template=acceptance.template,
        template_version=acceptance.template_version,
        category=acceptance.category,
        actor=command.actor,
        event_type=DocumentEventType.ARTIFACT_RENDERED,
        metadata=event_metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="document.artifact_rendered",
            target_type="DocumentRenderedArtifact",
            target_id=str(artifact.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="DocumentArtifactRendered",
            aggregate_type="DocumentRenderedArtifact",
            aggregate_id=str(artifact.id),
            payload=event_metadata,
        )
    )
    return RenderedDocumentArtifact(
        rendered_artifact=artifact,
        content_type=content_type,
        filename=filename,
        content=encoded_content,
        content_encoding=content_encoding,
        content_sha256=content_sha256,
        manifest=manifest,
    )


# Backwards-compatible alias (pre-2026-07 name).
seed_secondary_market_placeholder_terms = seed_placeholder_legal_templates

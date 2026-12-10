from __future__ import annotations

import calendar
import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from importlib import import_module
from typing import Any, NoReturn, cast

from django.apps import apps
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Model, Q

from backend.apps.originator_claims.domain.imports import (
    OriginatorImportValidationError,
    ParsedOriginatorImport,
    parse_originator_import_csv,
)
from backend.apps.originator_claims.domain.pricing import (
    PricingValidationError,
    price_assigned_principal,
    quote_cash_consideration,
)
from backend.apps.originator_claims.models import (
    InvestorOriginatorRepaymentDistributionLine,
    LoanOriginator,
    LoanOriginatorStatus,
    OriginatorBorrowerRepayment,
    OriginatorClaimEntitlement,
    OriginatorClaimEvent,
    OriginatorClaimEventType,
    OriginatorClaimPurchase,
    OriginatorClaimQuote,
    OriginatorDistributionModel,
    OriginatorFundingRoundClose,
    OriginatorImportPaymentType,
    OriginatorLoanImport,
    OriginatorLoanPaymentRow,
    OriginatorLoanProfile,
    OriginatorLoanScheduleRow,
    OriginatorOpportunityStatus,
    OriginatorPricingRule,
    OriginatorSettlement,
    OriginatorSettlementPurchase,
    OriginatorSettlementRepayment,
    OriginatorSubscriptionActivation,
    OriginatorSubscriptionCancellation,
)
from backend.apps.platform_core.domain import day_count
from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    is_admin_actor,
    user_can_access_financial_features,
)
from backend.apps.platform_core.domain.funding import latest_funding_deadline
from backend.apps.platform_core.domain.iban import IbanValidationError, normalize_and_validate_iban
from backend.apps.platform_core.domain.investor_limit import (
    SWISS_INVESTOR_LIMIT_CODE,
    InvestorLimit,
    swiss_investor_limit_message,
)
from backend.apps.platform_core.domain.loan_status import servicing_status_for_days_past_due
from backend.apps.platform_core.domain.money import (
    Money,
    allocate_by_weights,
    format_amount_minor,
)
from backend.apps.platform_core.domain.payment_waterfall import (
    PAYMENT_WATERFALL_ORDER,
    PAYMENT_WATERFALL_VERSION,
    PaymentWaterfallAllocation,
    PaymentWaterfallError,
    PaymentWaterfallObligations,
    allocate_payment_waterfall,
)
from backend.apps.platform_core.domain.security_types import closed_type_message
from backend.apps.platform_core.domain.story import StoryValidationError, validate_story
from backend.apps.platform_core.domain.time import business_date, business_timezone, now_utc
from backend.apps.platform_core.selectors.settings import loan_status_thresholds
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    OutboxCommand,
    enqueue_outbox_message,
    record_domain_event,
)
from backend.apps.platform_core.services.investor_notices import (
    notify_loan_holders_of_status_change,
)
from backend.apps.platform_core.services.sensitive_actions import (
    PRIMARY_INVESTMENT_ACTION,
    SensitiveActionPinError,
    SensitiveActionVerificationCommand,
    SensitiveActionVerificationError,
    verify_sensitive_action_code,
)
from backend.apps.platform_core.services.story_images import story_image_exists


class OriginatorClaimsError(ValueError):
    pass


class OriginatorClaimsAuthorizationError(OriginatorClaimsError):
    pass


class OriginatorClaimsValidationError(OriginatorClaimsError):
    pass


class OriginatorClaimsSwissInvestorLimitError(OriginatorClaimsValidationError):
    """A new investor needs a place on a Swiss-borrower claim that has none left (409)."""

    code = SWISS_INVESTOR_LIMIT_CODE


@dataclass(frozen=True, slots=True)
class CreateLoanOriginatorCommand:
    actor: Model
    legal_name: str
    public_name: str
    registration_number: str
    jurisdiction: str
    registered_address: str
    settlement_account_name: str
    settlement_iban: str
    founded_year: int | None = None
    about: str = ""
    city: str = ""
    sector: str = ""
    kyb_evidence_reference: str = ""
    contact_info: str = ""
    settlement_bic: str = ""
    kyb_aml_observations: str = ""
    risk_observations: str = ""
    status: str = LoanOriginatorStatus.INACTIVE
    default_premium_fee_bps: int = 5000
    investor_story: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class UpdateLoanOriginatorCommand:
    actor: Model
    originator_id: str
    changes: dict[str, Any]


@dataclass(frozen=True, slots=True)
class CreateOriginatorLoanCommand:
    actor: Model
    originator_id: str
    title: str
    investor_summary: str
    purpose: str
    purpose_description: str
    currency: str
    original_principal_minor: int
    interest_rate_bps: int
    minimum_investment_minor: int
    repayment_type: str
    interest_only_months: int
    collateral_type: str
    collateral_value_minor: int
    collateral_description: str
    risk_rating: str
    csv_content: str
    source_filename: str
    as_of_date: date
    borrower_snapshot: dict[str, Any]
    premium_fee_bps: int | None = None
    skin_in_the_game_bps: int = 0
    target_yield_bps: int | None = None
    funding_deadline: date | None = None
    entitlement_start_date: date | None = None
    activation_outstanding_principal_minor: int | None = None
    investor_interest_participation_bps: int | None = None
    investor_penalty_participation_bps: int | None = None
    distribution_model: str = OriginatorDistributionModel.PAR_COMPONENT_V2
    # 18.7: the price rule of a subscription offer and the claim contract's convention (F03).
    # Audit S6-4: a new offer is priced with accrued interest (None = that rule). The boundary
    # rule was removed by 18.7; it stays readable for the offers created before, and a new one
    # needs ``historical_boundary_offer`` (a controlled import of such an older offer).
    pricing_rule: str | None = None
    interest_convention: str = ""
    historical_boundary_offer: bool = False
    # Register 07.6 (owner, 10 December 2026): the legacy yield-priced claim is removed for new
    # offers. It stays readable for the offers created before; a new one needs
    # ``historical_legacy_offer`` (a controlled import of such an older offer).
    historical_legacy_offer: bool = False
    # Register 07.18: the two creditor solidarity choices of the claim, "No" by default.
    solidarity_originator_garanta: bool = False
    solidarity_originator_investors: bool = False


LEGACY_YIELD_OFFER_REMOVED_MESSAGE = (
    "New Loan Originator offers are subscriptions at par with component participation; the "
    "legacy yield-priced claim is only kept for offers created before 10 December 2026."
)


def _resolve_pricing_rule(
    command: CreateOriginatorLoanCommand, *, existing_rule: str | None = None
) -> OriginatorPricingRule:
    """Audit S6-4: accrued interest for new offers; the removed boundary rule only for a draft
    that already uses it or an explicit historical import."""
    if not command.pricing_rule:
        return OriginatorPricingRule.ACCRUED_INTEREST
    try:
        rule = OriginatorPricingRule(command.pricing_rule)
    except ValueError as exc:
        raise OriginatorClaimsValidationError("Unsupported originator price rule.") from exc
    if (
        rule == OriginatorPricingRule.BOUNDARY_INSTALLMENT
        and not command.historical_boundary_offer
        and existing_rule != OriginatorPricingRule.BOUNDARY_INSTALLMENT
    ):
        raise OriginatorClaimsValidationError(
            "New Loan Originator offers are priced as principal plus accrued interest; the "
            "boundary-installment rule is only kept for offers created before 18.7."
        )
    return rule


@dataclass(frozen=True, slots=True)
class PublishOriginatorLoanCommand:
    actor: Model
    loan_id: str
    as_of_date: date


@dataclass(frozen=True, slots=True)
class HoldOriginatorLoanCommand:
    actor: Model
    loan_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class ResumeOriginatorSubscriptionCommand:
    actor: Model
    loan_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class CloseOriginatorSubscriptionRoundCommand:
    actor: Model
    loan_id: str
    as_of_date: date
    close_reason: str
    idempotency_key: str
    # Explicit admin decision from the admin console. Only such a close may end a
    # paused round, and only on or after its funding deadline. The daily job
    # never closes a paused round.
    admin_decision: bool = False


@dataclass(frozen=True, slots=True)
class ActivateOriginatorSubscriptionCommand:
    actor: Model
    loan_id: str
    csv_content: str
    source_filename: str
    as_of_date: date
    boundary_payment_reference: str
    boundary_payment_date: date
    notes: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class CancelOriginatorSubscriptionCommand:
    actor: Model
    loan_id: str
    reason: str
    investor_message: str
    idempotency_key: str
    # 18.7 (F04): the offer failed because of a borrower payment or a due date before the
    # settlement; the "condition met" guard does not apply and the round never reopens.
    offer_failed: bool = False
    # Audit step 6 (D3): the evidence of a borrower payment that failed the offer.
    failure_evidence: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class CreateOriginatorClaimQuoteCommand:
    actor: Model
    loan_id: str
    requested_cash_minor: int


@dataclass(frozen=True, slots=True)
class PurchaseOriginatorClaimCommand:
    actor: Model
    quote_id: str
    document_acceptance_id: str
    sensitive_action_code_id: str
    sensitive_action_code: str
    idempotency_key: str
    pin: str = dataclass_field(default="", repr=False)
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class PurchaseOriginatorClaimInVerifiedBatchCommand:
    """Internal service-boundary command for a batch that already consumed MFA."""

    actor: Model
    quote_id: str
    document_acceptance_id: str
    idempotency_key: str
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class FinalizeOriginatorSettlementCommand:
    actor: Model
    originator_id: str
    currency: str
    purchase_ids: list[str]
    repayment_ids: list[str]
    booking_date: date
    value_date: date
    collection_account_identifier: str
    bank_reference: str
    payment_reference: str
    evidence_reference: str
    notes: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class RecordOriginatorBorrowerRepaymentCommand:
    actor: Model
    loan_id: str
    csv_content: str
    source_filename: str
    as_of_date: date
    payment_reference: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    payer_account_identifier: str = ""
    bank_reference: str = ""
    bank_payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class OriginatorRepaymentPlanLine:
    holding: Any
    investor_user_id: str
    principal_minor: int
    interest_minor: int
    penalty_minor: int
    amount_minor: int
    principal_before_minor: int
    principal_after_minor: int


@dataclass(frozen=True, slots=True)
class OriginatorLoanCreationResult:
    loan: Any
    profile: OriginatorLoanProfile
    loan_import: OriginatorLoanImport


ORIGINATOR_MUTABLE_FIELDS = frozenset(
    {
        "legal_name",
        "public_name",
        "registration_number",
        "jurisdiction",
        "registered_address",
        "founded_year",
        "about",
        "city",
        "sector",
        "contact_info",
        "settlement_account_name",
        "settlement_iban",
        "settlement_bic",
        "kyb_evidence_reference",
        "kyb_aml_observations",
        "risk_observations",
        "status",
        "default_premium_fee_bps",
        "investor_story",
    }
)


# C03 (Vlad, 2026-11-17): the offer leaves the opportunities list while an installment is due.
DUE_INSTALLMENT_UNAVAILABLE_MESSAGE = (
    "This opportunity is closed while an installment of the loan is due and not yet paid."
)


def _schedule_row_status(
    *, due_date: date, as_of_date: date, is_outstanding: bool, late_days: int
) -> str:
    """Investor-facing row status: "due" before the loan's late threshold, "overdue" once Late.

    U33-DEC-09: the threshold is the loan's own or the platform's (default day 15).
    """
    if not is_outstanding:
        return "due" if due_date == as_of_date else "historical"
    if (as_of_date - due_date).days >= late_days:
        return "overdue"
    if due_date <= as_of_date:
        return "due"
    return "upcoming"


def _require_admin(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise OriginatorClaimsAuthorizationError(
            "Only an active admin can manage Loan Originators."
        )


def _investor_email_for_user_id(investor_user_id: str) -> str:
    user_model = apps.get_model("accounts_auth", "User")
    user = user_model.objects.filter(id=investor_user_id).only("email").first()
    return str(getattr(user, "email", "")).strip().lower() if user is not None else ""


def _enqueue_investor_email(
    *,
    investor_user_id: str,
    topic: str,
    subject: str,
    body_text: str,
    template_key: str,
    idempotency_key: str,
    metadata: dict[str, Any],
) -> None:
    email = _investor_email_for_user_id(investor_user_id)
    if not email:
        return
    enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=idempotency_key,
            topic=topic,
            payload={
                "user_id": investor_user_id,
                "email": email,
                "subject": subject,
                "body_text": body_text,
                "template_key": template_key,
                "metadata": metadata,
            },
        )
    )


def _enqueue_operations_email(
    *,
    topic: str,
    subject: str,
    body_text: str,
    template_key: str,
    idempotency_key: str,
    metadata: dict[str, Any],
) -> None:
    email = str(getattr(settings, "OPERATIONS_ALERT_EMAIL", "") or "hq@banxum.com").strip()
    enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=idempotency_key,
            topic=topic,
            payload={
                "email": email,
                "subject": subject,
                "body_text": body_text,
                "template_key": template_key,
                "metadata": metadata,
            },
        )
    )


def _operations_admin_actor(triggering_actor: Model) -> Model:
    if is_admin_actor(triggering_actor):
        return triggering_actor
    user_app, user_model_name = str(settings.AUTH_USER_MODEL).split(".", 1)
    user_model = apps.get_model(user_app, user_model_name)
    queryset = user_model.objects.filter(is_active=True, is_staff=True).order_by(
        "-is_superuser",
        "email",
    )
    configured_email = str(getattr(settings, "SCHEDULED_JOBS_ACTOR_EMAIL", "")).strip()
    if configured_email:
        configured_actor = queryset.filter(email__iexact=configured_email).first()
        if configured_actor is not None and is_admin_actor(configured_actor):
            return cast(Model, configured_actor)
    if str(getattr(settings, "ENVIRONMENT", "local")) in {"local", "test"}:
        fallback = next((candidate for candidate in queryset if is_admin_actor(candidate)), None)
        if fallback is not None:
            return cast(Model, fallback)
    raise OriginatorClaimsValidationError(
        "An active SCHEDULED_JOBS_ACTOR_EMAIL admin is required to record this close failure."
    )


def _required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise OriginatorClaimsValidationError(f"{label} is required.")
    return cleaned


def _fee_bps(value: Any, label: str) -> int:
    if type(value) is not int or value < 0 or value > 10_000:
        raise OriginatorClaimsValidationError(f"{label} must be between 0 and 10000 bps.")
    return value


def _locked_originator(originator_id: str) -> LoanOriginator:
    originator = LoanOriginator.objects.select_for_update().filter(id=originator_id).first()
    if originator is None:
        raise OriginatorClaimsValidationError("Loan Originator does not exist.")
    return originator


def _enabled_currency(currency_code: str) -> Any:
    currency_model = apps.get_model("platform_core", "Currency")
    currency = currency_model.objects.filter(
        code=currency_code.strip().upper(),
        is_enabled=True,
    ).first()
    if currency is None:
        raise OriginatorClaimsValidationError("Currency is not enabled.")
    return currency


def _locked_profile_for_loan(
    loan_id: str,
    *related_fields: str,
) -> OriginatorLoanProfile:
    queryset = OriginatorLoanProfile.objects.select_for_update(of=("self",))
    if related_fields:
        queryset = queryset.select_related(*related_fields)
    profile = queryset.filter(loan_id=loan_id).first()
    if profile is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    return profile


def _investor_limit_selectors() -> Any:
    return import_module("backend.apps.marketplace_primary.investor_limit")


def _profile_investor_limit(profile: OriginatorLoanProfile) -> InvestorLimit:
    """Swiss-borrower investor limit of the claim (plan/09 MKT-DEC-028)."""
    return cast(
        InvestorLimit,
        _investor_limit_selectors().investor_limit(
            loan_id=str(profile.loan_id),
            borrower_country=profile.borrower_country,
        ),
    )


def _raise_swiss_investor_limit(limit: InvestorLimit) -> NoReturn:
    raise OriginatorClaimsSwissInvestorLimitError(
        swiss_investor_limit_message(int(limit.max_investors or 0))
    )


def _swiss_new_investor_minimum_message(
    limit: InvestorLimit,
    *,
    minimum_minor: int,
    currency: str,
) -> str:
    amount = format_amount_minor(minimum_minor, currency)
    return (
        f"This loan to a Swiss company can have at most {limit.max_investors} investors, "
        f"so the minimum for a new investor is now {amount}. Invest at least {amount}."
    )


def _legacy_claim_cash_capacity_minor(
    profile: OriginatorLoanProfile,
    *,
    schedule_rows: list[OriginatorLoanScheduleRow],
    pricing_date: date,
) -> int:
    """Cash that buys every sellable principal of a quoted (legacy) claim today."""
    sellable = originator_sellable_principal_minor(profile)
    if sellable <= 0:
        return 0
    try:
        price_minor, _flows = price_assigned_principal(
            schedule_rows=schedule_rows,
            current_outstanding_principal_minor=profile.current_outstanding_principal_minor,
            assigned_principal_minor=sellable,
            target_yield_bps=profile.target_yield_bps,
            pricing_date=pricing_date,
            currency=profile.loan.currency_id,
        )
    except PricingValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    return int(price_minor)


def _quoted_claim_minimum_minor(
    profile: OriginatorLoanProfile,
    *,
    investor_user_id: str,
    schedule_rows: list[OriginatorLoanScheduleRow],
    pricing_date: date,
) -> int:
    """Cash minimum of a quoted (legacy) claim for this investor now.

    On a Swiss-borrower claim a new investor is refused when no place is left, and must
    invest the minimum that lets the places left fill the claim (MKT-DEC-028).
    """
    minimum = int(profile.minimum_investment_minor)
    limit = _profile_investor_limit(profile)
    if not limit.applies:
        return minimum
    cash_capacity = _legacy_claim_cash_capacity_minor(
        profile,
        schedule_rows=schedule_rows,
        pricing_date=pricing_date,
    )
    if cash_capacity <= 0:
        return minimum
    if limit.refuses_new_investor(investor_user_id):
        _raise_swiss_investor_limit(limit)
    return limit.investor_minimum_minor(
        investor_user_id=investor_user_id,
        minimum_minor=minimum,
        remaining_minor=cash_capacity,
    )


def _operation_uuid(scope: str, idempotency_key: str) -> uuid.UUID:
    return uuid.uuid5(
        uuid.NAMESPACE_URL,
        f"https://banxum.com/idempotency/{scope}/{idempotency_key}",
    )


def _request_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _skin_bps(value: Any) -> int:
    if type(value) is not int:
        raise OriginatorClaimsValidationError(
            "Skin in the game must be a whole number of basis points."
        )
    parsed = value
    if parsed < 0 or parsed >= 10_000:
        raise OriginatorClaimsValidationError("Skin in the game must be between 0% and 99.99%.")
    return parsed


def _participation_bps(value: Any, label: str) -> int:
    if type(value) is not int or value < 0 or value > 10_000:
        raise OriginatorClaimsValidationError(
            f"{label} must be a whole number between 0 and 10,000 basis points."
        )
    return value


def _is_par_subscription(profile: OriginatorLoanProfile) -> bool:
    return profile.distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2


def _display_yield_bps(*, coupon_bps: int, interest_participation_bps: int) -> int:
    return int(
        (Decimal(coupon_bps) * Decimal(interest_participation_bps) / Decimal(10_000)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def _subscription_principal_minor(profile: OriginatorLoanProfile) -> int:
    if _is_par_subscription(profile):
        value = profile.activation_outstanding_principal_minor
        if value is None or value <= 0:
            raise OriginatorClaimsValidationError(
                "Originator subscription starting principal is unavailable."
            )
        return int(value)
    return int(profile.current_outstanding_principal_minor)


def _future_entitlement_rows(profile: OriginatorLoanProfile) -> list[OriginatorLoanScheduleRow]:
    loan_import = profile.current_import
    if loan_import is None:
        return []
    cutoff = (
        profile.entitlement_start_date if _is_par_subscription(profile) else loan_import.as_of_date
    )
    if cutoff is None:
        cutoff = loan_import.as_of_date
    return list(
        loan_import.schedule_rows.filter(due_date__gt=cutoff).order_by(
            "due_date", "installment_number", "id"
        )
    )


def uses_accrued_interest_price(profile: OriginatorLoanProfile) -> bool:
    """18.7: a subscription offer priced as principal + accrued interest (no boundary row)."""
    return (
        _is_par_subscription(profile)
        and str(profile.pricing_rule) == OriginatorPricingRule.ACCRUED_INTEREST
    )


def _price_period_row(profile: OriginatorLoanProfile) -> OriginatorLoanScheduleRow:
    loan_import = profile.current_import
    if loan_import is None or profile.price_next_due_date is None:
        raise OriginatorClaimsValidationError("The price of this offer is not set.")
    row = (
        loan_import.schedule_rows.filter(due_date=profile.price_next_due_date)
        .order_by("installment_number", "id")
        .first()
    )
    if row is None:
        raise OriginatorClaimsValidationError(
            "The installment that sets the price is missing from the schedule."
        )
    return row


def accrued_interest_for_principal(profile: OriginatorLoanProfile, principal_minor: int) -> int:
    """18.7 (Q09, F02): the accrued interest of the rights bought with ``principal_minor``.

    Interest of the running period from its start to the planned settlement day (excluded), by
    the claim contract's convention, times the investor interest participation. 0 under the
    boundary rule. The same function prices orders, reservations and the activation.
    """
    if not uses_accrued_interest_price(profile) or principal_minor <= 0:
        return 0
    row = _price_period_row(profile)
    try:
        return day_count.accrued_interest_minor(
            period_interest_minor=int(row.interest_minor),
            period_principal_minor=int(row.opening_principal_minor),
            principal_minor=int(principal_minor),
            accrual_start=cast(date, profile.price_accrual_start_date),
            due_date=row.due_date,
            reference_date=cast(date, profile.price_reference_date),
            participation_bps=int(profile.investor_interest_participation_bps),
            convention=str(profile.interest_convention),
        )
    except day_count.DayCountError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


def originator_offer_price_payload(
    profile: OriginatorLoanProfile, principal_minor: int | None = None
) -> dict[str, Any] | None:
    """The price facts shown before confirmation (18.7), or None under the boundary rule."""
    if not uses_accrued_interest_price(profile):
        return None
    row = _price_period_row(profile)
    convention = str(profile.interest_convention)
    accrual_start = cast(date, profile.price_accrual_start_date)
    reference_date = cast(date, profile.price_reference_date)
    payload: dict[str, Any] = {
        "pricing_rule": str(profile.pricing_rule),
        "interest_convention": convention,
        "interest_convention_label": day_count.CONVENTIONS.get(convention, convention),
        "price_reference_date": reference_date,
        "accrual_start_date": accrual_start,
        "next_due_date": row.due_date,
        "next_installment_interest_minor": int(row.interest_minor),
        "next_installment_principal_minor": int(row.principal_minor),
        "next_installment_opening_principal_minor": int(row.opening_principal_minor),
        # The accrued part of the period in the convention's whole day units, so a screen can
        # price any amount exactly like the server: round_half_up(interest x principal /
        # opening principal x accrued_units / period_units x participation / 10000).
        "accrued_day_units": day_count.day_units(accrual_start, reference_date, convention),
        "period_day_units": day_count.day_units(accrual_start, row.due_date, convention),
        "investor_interest_participation_bps": int(profile.investor_interest_participation_bps),
        "investor_penalty_participation_bps": int(profile.investor_penalty_participation_bps),
    }
    if principal_minor is not None and principal_minor > 0:
        accrued = accrued_interest_for_principal(profile, principal_minor)
        payload.update(
            {
                "principal_minor": int(principal_minor),
                "accrued_interest_minor": accrued,
                "total_minor": int(principal_minor) + accrued,
            }
        )
    return payload


def originator_retained_principal_minor(profile: OriginatorLoanProfile) -> int:
    """Outstanding principal the originator must keep (skin in the game floor)."""
    skin_bps = _skin_bps(cast(Any, profile.loan).skin_in_the_game_bps)
    if skin_bps <= 0:
        return 0
    outstanding = int(profile.current_outstanding_principal_minor)
    return -(-outstanding * skin_bps // 10_000)


def originator_sellable_principal_minor(profile: OriginatorLoanProfile) -> int:
    """Unsold principal that may still be assigned to investors."""
    retained_principal = originator_retained_principal_minor(profile)
    unsold_principal = int(profile.unsold_principal_minor)
    if unsold_principal < retained_principal:
        raise OriginatorClaimsValidationError(
            "Originator-owned principal is below the declared skin-in-the-game floor."
        )
    return unsold_principal - retained_principal


def originator_subscription_available_minor(profile: OriginatorLoanProfile) -> int:
    available = originator_sellable_principal_minor(profile)
    if _is_par_subscription(profile):
        available -= int(cast(Any, profile.loan).committed_principal_minor)
    if available < 0:
        raise OriginatorClaimsValidationError(
            "Originator subscription commitments exceed the sellable principal."
        )
    return available


def _allocate_principal_with_retention(
    *,
    holding_principals: list[int],
    originator_principal_minor: int,
    skin_in_the_game_bps: int,
    principal_minor: int,
    currency: str,
) -> tuple[list[Money], int]:
    """Allocate principal while preserving the originator's post-payment floor."""
    parsed_skin_bps = _skin_bps(skin_in_the_game_bps)
    if any(value < 0 for value in holding_principals) or originator_principal_minor < 0:
        raise OriginatorClaimsValidationError("Principal ownership cannot be negative.")
    principal_weights = [*holding_principals, originator_principal_minor]
    principal_before_minor = sum(principal_weights)
    if principal_before_minor <= 0:
        raise OriginatorClaimsValidationError(
            "Originator loan has no principal ownership to distribute."
        )
    retained_before_minor = -(-(principal_before_minor * parsed_skin_bps) // 10_000)
    if originator_principal_minor < retained_before_minor:
        raise OriginatorClaimsValidationError(
            "Originator-owned principal is below the declared skin-in-the-game floor."
        )
    principal_after_minor = principal_before_minor - principal_minor
    if principal_minor < 0 or principal_after_minor < 0:
        raise OriginatorClaimsValidationError(
            "Repayment principal exceeds the current outstanding principal."
        )
    retained_after_minor = -(-(principal_after_minor * parsed_skin_bps) // 10_000)
    proportional_parts = allocate_by_weights(Money(principal_minor, currency), principal_weights)
    max_originator_principal_minor = originator_principal_minor - retained_after_minor
    originator_principal_part_minor = min(
        proportional_parts[-1].amount_minor,
        max_originator_principal_minor,
    )
    investor_principal_minor = principal_minor - originator_principal_part_minor
    if holding_principals:
        investor_principal_parts = allocate_by_weights(
            Money(investor_principal_minor, currency), holding_principals
        )
    elif investor_principal_minor == 0:
        investor_principal_parts = []
    else:
        raise OriginatorClaimsValidationError(
            "Repayment principal cannot be allocated without investor holdings."
        )
    if any(
        part.amount_minor > owned_minor
        for part, owned_minor in zip(investor_principal_parts, holding_principals, strict=True)
    ):
        raise OriginatorClaimsValidationError(
            "Repayment principal allocation exceeds an investor holding."
        )
    principal_parts = [
        *investor_principal_parts,
        Money(originator_principal_part_minor, currency),
    ]
    if sum(part.amount_minor for part in principal_parts) != principal_minor:
        raise OriginatorClaimsValidationError("Repayment principal allocation does not reconcile.")
    return principal_parts, retained_after_minor


def _positive_minor(value: Any, label: str) -> int:
    if type(value) is not int or value <= 0:
        raise OriginatorClaimsValidationError(
            f"{label} must be a positive integer minor-unit amount."
        )
    return value


def _record_event(
    *,
    actor: Model,
    event_type: OriginatorClaimEventType,
    originator: LoanOriginator | None = None,
    loan_id: Any = None,
    purchase_id: Any = None,
    note: str = "",
    metadata: dict[str, Any] | None = None,
) -> None:
    OriginatorClaimEvent.objects.create(
        event_type=event_type,
        originator=originator,
        loan_id=loan_id,
        purchase_id=purchase_id,
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        note=note.strip(),
        metadata=metadata or {},
    )
    aggregate_id = str(purchase_id or loan_id or (originator.id if originator else "platform"))
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(actor),
            action=f"originator_claims.{event_type.value}",
            target_type="Loan" if loan_id else "LoanOriginator",
            target_id=aggregate_id,
            metadata=metadata or {},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type=f"originator_claims.{event_type.value}",
            aggregate_type="originator_claim",
            aggregate_id=aggregate_id,
            payload=metadata or {},
        )
    )


def _founded_year(value: Any) -> int | None:
    if value is None:
        return None
    if type(value) is not int or value < 1800 or value > business_date(now_utc()).year:
        raise OriginatorClaimsValidationError(
            "The founding year must be between 1800 and the current year."
        )
    return value


def _clean_story(value: Any) -> dict[str, Any]:
    try:
        return validate_story(value, image_exists=story_image_exists)
    except StoryValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


def _story_payload(value: Any) -> dict[str, Any]:
    if isinstance(value, dict) and isinstance(value.get("blocks"), list):
        return {"version": 1, "blocks": list(value["blocks"])}
    return {"version": 1, "blocks": []}


@transaction.atomic
def create_loan_originator(command: CreateLoanOriginatorCommand) -> LoanOriginator:
    _require_admin(command.actor)
    try:
        settlement_iban = normalize_and_validate_iban(command.settlement_iban)
    except IbanValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    status_values = {choice for choice, _label in LoanOriginatorStatus.choices}
    if command.status not in status_values:
        raise OriginatorClaimsValidationError("Invalid Loan Originator status.")
    originator = LoanOriginator.objects.create(
        legal_name=_required(command.legal_name, "Legal name"),
        public_name=_required(command.public_name, "Public name"),
        registration_number=_required(command.registration_number, "Registration number"),
        jurisdiction=_required(command.jurisdiction, "Jurisdiction"),
        registered_address=_required(command.registered_address, "Registered address"),
        founded_year=_founded_year(command.founded_year),
        about=command.about.strip(),
        city=command.city.strip(),
        sector=command.sector.strip(),
        contact_info=command.contact_info.strip(),
        settlement_account_name=_required(
            command.settlement_account_name, "Settlement account name"
        ),
        settlement_iban=settlement_iban,
        settlement_bic=command.settlement_bic.strip().upper(),
        kyb_evidence_reference=command.kyb_evidence_reference.strip(),
        kyb_aml_observations=command.kyb_aml_observations.strip(),
        risk_observations=command.risk_observations.strip(),
        status=command.status,
        default_premium_fee_bps=_fee_bps(command.default_premium_fee_bps, "Default premium fee"),
        investor_story=_clean_story(command.investor_story),
        created_by_admin_id=command.actor.pk,
    )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.ORIGINATOR_CREATED,
        originator=originator,
        metadata={"status": originator.status, "public_name": originator.public_name},
    )
    return originator


@transaction.atomic
def update_loan_originator(command: UpdateLoanOriginatorCommand) -> LoanOriginator:
    _require_admin(command.actor)
    unknown = set(command.changes) - ORIGINATOR_MUTABLE_FIELDS
    if unknown:
        raise OriginatorClaimsValidationError(
            "Unsupported Loan Originator fields: " + ", ".join(sorted(unknown))
        )
    originator = _locked_originator(command.originator_id)
    changes = dict(command.changes)
    if "settlement_iban" in changes:
        try:
            changes["settlement_iban"] = normalize_and_validate_iban(
                str(changes["settlement_iban"])
            )
        except IbanValidationError as exc:
            raise OriginatorClaimsValidationError(str(exc)) from exc
    if "default_premium_fee_bps" in changes:
        changes["default_premium_fee_bps"] = _fee_bps(
            changes["default_premium_fee_bps"], "Default premium fee"
        )
    if "status" in changes and changes["status"] not in {
        choice for choice, _label in LoanOriginatorStatus.choices
    }:
        raise OriginatorClaimsValidationError("Invalid Loan Originator status.")
    if "investor_story" in changes:
        changes["investor_story"] = _clean_story(changes["investor_story"])
    if "founded_year" in changes:
        changes["founded_year"] = _founded_year(changes["founded_year"])
    # Like borrower edits, only fields whose stored value really changes are
    # written, and a save that changes nothing is rejected.
    changed: dict[str, Any] = {}
    for field_name, value in changes.items():
        if isinstance(value, str):
            value = value.strip()
        current = getattr(originator, field_name)
        if field_name == "investor_story":
            current = _story_payload(current)
        if value != current:
            changed[field_name] = value
    if not changed:
        raise OriginatorClaimsValidationError("No Loan Originator changes were provided.")
    for field_name, value in changed.items():
        setattr(originator, field_name, value)
    originator.updated_by_admin_id = command.actor.pk
    originator.save(update_fields=[*changed, "updated_by_admin_id", "updated_at"])
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.ORIGINATOR_UPDATED,
        originator=originator,
        metadata={"changed_fields": sorted(changed)},
    )
    return originator


def _parse_import(command: CreateOriginatorLoanCommand) -> ParsedOriginatorImport:
    try:
        return parse_originator_import_csv(
            csv_content=command.csv_content,
            original_principal_minor=command.original_principal_minor,
            as_of_date=command.as_of_date,
            repayment_type=command.repayment_type,
            interest_only_months=command.interest_only_months,
        )
    except OriginatorImportValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


def _snapshot_value(snapshot: dict[str, Any], key: str, default: Any = "") -> Any:
    value = snapshot.get(key, default)
    return default if value is None else value


def _private_borrower_snapshot(profile: OriginatorLoanProfile) -> dict[str, Any]:
    return {
        "borrower_legal_name": profile.borrower_legal_name,
        "borrower_legal_name_public": profile.borrower_legal_name_public,
        "borrower_display_name": profile.borrower_display_name,
        "year_founded": profile.borrower_year_founded,
        "entity_type": profile.borrower_entity_type,
        "country": profile.borrower_country,
        "city": profile.borrower_city,
        "employees": profile.borrower_employees,
        "employees_year": profile.borrower_employees_year,
        "registration_number": profile.borrower_registration_number,
        "uid": profile.borrower_uid,
        "underlying_financing_id": profile.underlying_financing_id,
        "business_classification": profile.business_classification,
        "business_classification_public": profile.business_classification_public,
        "registered_address": profile.registered_address,
        "registered_address_public": profile.registered_address_public,
        "operating_address": profile.operating_address,
        "contact_info": profile.contact_info,
        "contact_info_public": profile.contact_info_public,
        "industry_activity": profile.industry_activity,
        "ownership_structure": profile.ownership_structure,
        "beneficial_owners": profile.beneficial_owners,
        "directors_officers": profile.directors_officers,
        "authorized_signatories": profile.authorized_signatories,
        "bank_account_details": profile.bank_account_details,
        "kyb_aml_observations": profile.kyb_aml_observations,
        "financial_risk": profile.financial_risk,
        "financials_currency": profile.financials_currency,
        "assets_minor": profile.assets_minor,
        "liabilities_minor": profile.liabilities_minor,
        "revenue_last_year_minor": profile.revenue_last_year_minor,
        "profit_last_year_minor": profile.profit_last_year_minor,
    }


def _snapshot_uid(snapshot: dict[str, Any]) -> str:
    """18.9: the final borrower's Swiss UID (normalized); required before a Swiss publication."""
    raw = str(_snapshot_value(snapshot, "uid")).strip()
    if not raw:
        return ""
    regimes = import_module("backend.apps.platform_core.domain.creditor_regime")
    try:
        return str(regimes.normalize_uid(raw))
    except regimes.CreditorRegimeError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


def _snapshot_financing_id(snapshot: dict[str, Any]) -> str:
    """Audit S6-9: the originator's identifier of the underlying financing, as written."""
    value = str(_snapshot_value(snapshot, "underlying_financing_id")).strip()
    if len(value) > 128:
        raise OriginatorClaimsValidationError(
            "The underlying financing ID cannot exceed 128 characters."
        )
    return value


def _check_underlying_financing_unique(
    *, originator_id: Any, financing_id: str, exclude_profile_id: Any = None
) -> None:
    """Audit S6-9: one live offer per underlying financing of an originator (a cancelled or
    failed offer frees the identifier for a new offer of the same claim)."""
    if not financing_id:
        return
    others = OriginatorLoanProfile.objects.filter(
        originator_id=originator_id, underlying_financing_id=financing_id
    ).exclude(opportunity_status=OriginatorOpportunityStatus.CANCELLED)
    if exclude_profile_id is not None:
        others = others.exclude(pk=exclude_profile_id)
    if others.exists():
        raise OriginatorClaimsValidationError(
            f"The underlying financing {financing_id} of this Loan Originator is already on the "
            "platform; one underlying financing is offered and counted once."
        )


def _apply_borrower_snapshot(
    profile: OriginatorLoanProfile,
    snapshot: dict[str, Any],
) -> None:
    profile.borrower_legal_name = _required(
        str(_snapshot_value(snapshot, "borrower_legal_name")),
        "Borrower legal name",
    )
    profile.borrower_display_name = _required(
        str(_snapshot_value(snapshot, "borrower_display_name")),
        "Anonymized borrower display name",
    )
    profile.borrower_legal_name_public = snapshot.get("borrower_legal_name_public", False)
    profile.borrower_year_founded = _snapshot_value(snapshot, "year_founded", None)
    profile.borrower_entity_type = str(_snapshot_value(snapshot, "entity_type"))
    profile.borrower_country = str(_snapshot_value(snapshot, "country"))
    profile.borrower_city = str(_snapshot_value(snapshot, "city")).strip()
    profile.borrower_employees = _snapshot_value(snapshot, "employees", None)
    profile.borrower_employees_year = _snapshot_value(snapshot, "employees_year", None)
    profile.borrower_registration_number = str(_snapshot_value(snapshot, "registration_number"))
    profile.borrower_uid = _snapshot_uid(snapshot)
    profile.underlying_financing_id = _snapshot_financing_id(snapshot)
    profile.business_classification = str(_snapshot_value(snapshot, "business_classification"))
    profile.business_classification_public = bool(
        _snapshot_value(snapshot, "business_classification_public", False)
    )
    profile.registered_address = str(_snapshot_value(snapshot, "registered_address"))
    profile.registered_address_public = bool(
        _snapshot_value(snapshot, "registered_address_public", False)
    )
    profile.operating_address = str(_snapshot_value(snapshot, "operating_address"))
    profile.contact_info = str(_snapshot_value(snapshot, "contact_info"))
    profile.contact_info_public = bool(_snapshot_value(snapshot, "contact_info_public", False))
    profile.industry_activity = str(_snapshot_value(snapshot, "industry_activity"))
    profile.ownership_structure = str(_snapshot_value(snapshot, "ownership_structure"))
    profile.beneficial_owners = _snapshot_value(snapshot, "beneficial_owners", [])
    profile.directors_officers = _snapshot_value(snapshot, "directors_officers", [])
    profile.authorized_signatories = _snapshot_value(snapshot, "authorized_signatories", [])
    profile.bank_account_details = _snapshot_value(snapshot, "bank_account_details", {})
    profile.kyb_aml_observations = str(_snapshot_value(snapshot, "kyb_aml_observations"))
    profile.financial_risk = str(_snapshot_value(snapshot, "financial_risk"))
    profile.financials_currency = str(_snapshot_value(snapshot, "financials_currency"))
    profile.assets_minor = _snapshot_value(snapshot, "assets_minor", None)
    profile.liabilities_minor = _snapshot_value(snapshot, "liabilities_minor", None)
    profile.revenue_last_year_minor = _snapshot_value(snapshot, "revenue_last_year_minor", None)
    profile.profit_last_year_minor = _snapshot_value(snapshot, "profit_last_year_minor", None)


def _validate_borrower_snapshot(snapshot: dict[str, Any]) -> None:
    for field in (
        "borrower_legal_name_public",
        "business_classification_public",
        "registered_address_public",
        "contact_info_public",
    ):
        if field in snapshot and type(snapshot[field]) is not bool:
            raise OriginatorClaimsValidationError(f"{field} must be an explicit boolean.")
    _required(
        str(_snapshot_value(snapshot, "borrower_legal_name")),
        "Borrower legal name",
    )
    _required(
        str(_snapshot_value(snapshot, "borrower_display_name")),
        "Anonymized borrower display name",
    )
    year_founded = _snapshot_value(snapshot, "year_founded", None)
    if year_founded is not None and (
        type(year_founded) is not int
        or year_founded < 1800
        or year_founded > business_date(now_utc()).year
    ):
        raise OriginatorClaimsValidationError(
            "Borrower year founded must be between 1800 and the current year."
        )
    employees = _snapshot_value(snapshot, "employees", None)
    employees_year = _snapshot_value(snapshot, "employees_year", None)
    if (employees is None) != (employees_year is None):
        raise OriginatorClaimsValidationError(
            "Give the borrower's number of employees together with its year."
        )
    if employees is not None and (type(employees) is not int or employees < 0):
        raise OriginatorClaimsValidationError(
            "The borrower's number of employees must be a whole number of 0 or more."
        )
    if employees_year is not None and (
        type(employees_year) is not int
        or employees_year < 1800
        or employees_year > business_date(now_utc()).year
    ):
        raise OriginatorClaimsValidationError(
            "The employees year must be between 1800 and the current year."
        )
    for field_name in (
        "beneficial_owners",
        "directors_officers",
        "authorized_signatories",
    ):
        if not isinstance(_snapshot_value(snapshot, field_name, []), list):
            raise OriginatorClaimsValidationError(
                f"Borrower {field_name.replace('_', ' ')} must be a JSON list."
            )
    if not isinstance(_snapshot_value(snapshot, "bank_account_details", {}), dict):
        raise OriginatorClaimsValidationError(
            "Borrower bank account details must be a JSON object."
        )
    financials_currency = str(_snapshot_value(snapshot, "financials_currency")).strip().upper()
    if financials_currency and len(financials_currency) != 3:
        raise OriginatorClaimsValidationError(
            "Borrower financials currency must be a three-letter ISO code."
        )
    for field_name in (
        "assets_minor",
        "liabilities_minor",
        "revenue_last_year_minor",
    ):
        value = _snapshot_value(snapshot, field_name, None)
        if value is not None and (type(value) is not int or value < 0):
            raise OriginatorClaimsValidationError(
                f"Borrower {field_name.replace('_', ' ')} must be a non-negative integer."
            )
    profit = _snapshot_value(snapshot, "profit_last_year_minor", None)
    if profit is not None and type(profit) is not int:
        raise OriginatorClaimsValidationError("Borrower profit last year minor must be an integer.")


def _persist_import_revision(
    *,
    actor: Model,
    loan: Model,
    revision: int,
    parsed: ParsedOriginatorImport,
    as_of_date: date,
    source_filename: str,
    csv_content: str,
    validation_summary: dict[str, Any],
) -> OriginatorLoanImport:
    loan_import = OriginatorLoanImport.objects.create(
        loan=loan,
        revision=revision,
        as_of_date=as_of_date,
        original_principal_minor=int(cast(Any, loan).original_principal_minor),
        current_outstanding_principal_minor=(parsed.current_outstanding_principal_minor),
        currency_code=str(cast(Any, loan).currency_id),
        source_filename=_required(source_filename, "Source filename"),
        source_csv=csv_content,
        source_sha256=hashlib.sha256(csv_content.encode("utf-8")).hexdigest(),
        schedule_row_count=len(parsed.schedule_rows),
        payment_row_count=len(parsed.payment_rows),
        imported_by_admin_id=actor.pk,
        imported_at=now_utc(),
        validation_summary=validation_summary,
    )
    OriginatorLoanScheduleRow.objects.bulk_create(
        [
            OriginatorLoanScheduleRow(
                loan_import=loan_import,
                installment_number=row.installment_number,
                accrual_start_date=row.accrual_start_date,
                due_date=row.due_date,
                opening_principal_minor=row.opening_principal_minor,
                principal_minor=row.principal_minor,
                interest_minor=row.interest_minor,
                penalty_minor=row.penalty_minor,
                fee_minor=row.fee_minor,
                total_minor=row.total_minor,
                closing_principal_minor=row.closing_principal_minor,
            )
            for row in parsed.schedule_rows
        ]
    )
    OriginatorLoanPaymentRow.objects.bulk_create(
        [
            OriginatorLoanPaymentRow(
                loan_import=loan_import,
                reference=row.reference,
                value_date=row.value_date,
                payment_type=row.payment_type,
                principal_minor=row.principal_minor,
                interest_minor=row.interest_minor,
                penalty_minor=row.penalty_minor,
                fee_minor=row.fee_minor,
                total_minor=row.total_minor,
                resulting_principal_minor=row.resulting_principal_minor,
            )
            for row in parsed.payment_rows
        ]
    )
    return cast(OriginatorLoanImport, loan_import)


def _validate_par_subscription_terms(
    command: CreateOriginatorLoanCommand,
    *,
    parsed: ParsedOriginatorImport,
) -> tuple[Any, list[Any]]:
    if (
        command.funding_deadline is None
        or command.entitlement_start_date is None
        or command.activation_outstanding_principal_minor is None
        or command.investor_interest_participation_bps is None
        or command.investor_penalty_participation_bps is None
    ):
        raise OriginatorClaimsValidationError(
            "Funding deadline, boundary installment, post-boundary principal, and investor "
            "component participation are required."
        )
    if command.funding_deadline < command.as_of_date:
        raise OriginatorClaimsValidationError("Funding deadline cannot be in the past.")
    if command.funding_deadline > latest_funding_deadline(command.as_of_date):
        raise OriginatorClaimsValidationError(
            "Funding period cannot exceed 50 subscription days, including the import as-of date."
        )
    if command.funding_deadline >= command.entitlement_start_date:
        raise OriginatorClaimsValidationError(
            "Funding must close before the boundary installment payment date."
        )
    boundary_rows = [
        row for row in parsed.schedule_rows if row.due_date == command.entitlement_start_date
    ]
    if len(boundary_rows) != 1:
        raise OriginatorClaimsValidationError(
            "The entitlement start date must match exactly one imported installment due date."
        )
    boundary_row = boundary_rows[0]
    installments_after_funding = sorted(
        (row for row in parsed.schedule_rows if row.due_date > command.funding_deadline),
        key=lambda row: (row.due_date, row.installment_number),
    )
    if (
        not installments_after_funding
        or installments_after_funding[0].due_date != command.entitlement_start_date
    ):
        raise OriginatorClaimsValidationError(
            "The boundary installment must be the first installment due after the funding deadline."
        )
    activation_principal = _positive_minor(
        command.activation_outstanding_principal_minor,
        "Post-boundary outstanding principal",
    )
    if boundary_row.closing_principal_minor != activation_principal:
        raise OriginatorClaimsValidationError(
            "Post-boundary outstanding principal must equal the boundary installment's "
            "closing principal."
        )
    future_rows = [
        row for row in parsed.schedule_rows if row.due_date > command.entitlement_start_date
    ]
    if not future_rows:
        raise OriginatorClaimsValidationError(
            "At least one installment must remain after the boundary installment."
        )
    if sum(row.principal_minor for row in future_rows) != activation_principal:
        raise OriginatorClaimsValidationError(
            "Post-boundary schedule principal must equal the declared starting principal."
        )
    if parsed.maturity_date <= command.entitlement_start_date + timedelta(days=30):
        raise OriginatorClaimsValidationError(
            "At least 30 calendar days must remain after the entitlement start date."
        )
    return boundary_row, future_rows


@dataclass(frozen=True, slots=True)
class AccruedPriceTerms:
    """18.7 price terms of a subscription offer (Q09, F02, F03)."""

    next_row: Any
    future_rows: list[Any]
    reference_date: date
    convention: str


def planned_settlement_date(*, currency: str, funding_deadline: date) -> date:
    """F02 (Vlad): the planned settlement day is 1 settlement day after the funding end."""
    calendars = import_module("backend.apps.platform_core.services.settlement_calendar")
    return cast(date, calendars.settlement_calendar(currency).add(funding_deadline, 1))


def _validate_accrued_subscription_terms(
    command: CreateOriginatorLoanCommand,
    *,
    parsed: ParsedOriginatorImport,
    currency: str,
) -> AccruedPriceTerms:
    if (
        command.funding_deadline is None
        or command.investor_interest_participation_bps is None
        or command.investor_penalty_participation_bps is None
    ):
        raise OriginatorClaimsValidationError(
            "Funding deadline and investor component participation are required."
        )
    try:
        convention = day_count.require_convention(command.interest_convention)
    except day_count.DayCountError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    if command.funding_deadline < command.as_of_date:
        raise OriginatorClaimsValidationError("Funding deadline cannot be in the past.")
    if command.funding_deadline > latest_funding_deadline(command.as_of_date):
        raise OriginatorClaimsValidationError(
            "Funding period cannot exceed 50 subscription days, including the import as-of date."
        )
    future_rows = sorted(
        (row for row in parsed.schedule_rows if row.due_date > command.as_of_date),
        key=lambda row: (row.due_date, row.installment_number),
    )
    if not future_rows:
        raise OriginatorClaimsValidationError("No installment is due after the import date.")
    next_row = future_rows[0]
    reference_date = planned_settlement_date(
        currency=currency, funding_deadline=command.funding_deadline
    )
    if reference_date >= next_row.due_date:
        raise OriginatorClaimsValidationError(
            f"The planned settlement day ({reference_date.isoformat()}, 1 settlement day after "
            f"the funding deadline) must be before the next due date "
            f"({next_row.due_date.isoformat()}). Plan the offer between two due dates."
        )
    if next_row.accrual_start_date > reference_date:
        raise OriginatorClaimsValidationError(
            "The interest period of the next installment must start before the planned "
            "settlement day."
        )
    if next_row.opening_principal_minor != parsed.current_outstanding_principal_minor:
        raise OriginatorClaimsValidationError(
            "The next installment's opening principal must equal the current outstanding "
            "principal of the import."
        )
    if parsed.maturity_date <= reference_date + timedelta(days=30):
        raise OriginatorClaimsValidationError(
            "At least 30 calendar days must remain after the planned settlement day."
        )
    return AccruedPriceTerms(
        next_row=next_row,
        future_rows=future_rows,
        reference_date=reference_date,
        convention=convention,
    )


UNSECURED_LOAN_MESSAGE = (
    "Every loan needs collateral or guarantees (U33-DEC-38). Choose the collateral or "
    "guarantee of the loan; an unsecured loan cannot be offered."
)


def _require_secured(collateral_type: str, *, current: str | None = None) -> None:
    """U33-DEC-38: no unsecured exception for a new or draft originator loan. U33-DEC-21
    (2026-12-02): only the design's seven security types for a new value (a draft keeps its own)."""
    if str(collateral_type) == "unsecured_exception":
        raise OriginatorClaimsValidationError(UNSECURED_LOAN_MESSAGE)
    closed = closed_type_message(str(collateral_type), current=current)
    if closed:
        raise OriginatorClaimsValidationError(closed)


@transaction.atomic
def create_originator_loan(command: CreateOriginatorLoanCommand) -> OriginatorLoanCreationResult:
    _require_admin(command.actor)
    _require_secured(command.collateral_type)
    _validate_borrower_snapshot(command.borrower_snapshot)
    parsed = _parse_import(command)
    originator = _locked_originator(command.originator_id)
    if originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError(
            "Loan Originator must be active before a loan can be created."
        )
    loan_model = apps.get_model("loans", "Loan")
    currency = _enabled_currency(command.currency)
    try:
        distribution_model = OriginatorDistributionModel(command.distribution_model)
    except ValueError as exc:
        raise OriginatorClaimsValidationError("Unsupported originator distribution model.") from exc
    if (
        distribution_model == OriginatorDistributionModel.LEGACY_YIELD_V1
        and not command.historical_legacy_offer
    ):
        raise OriginatorClaimsValidationError(LEGACY_YIELD_OFFER_REMOVED_MESSAGE)
    pricing_rule = _resolve_pricing_rule(command)
    accrued_terms: AccruedPriceTerms | None = None
    if (
        distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
        and pricing_rule == OriginatorPricingRule.ACCRUED_INTEREST
    ):
        accrued_terms = _validate_accrued_subscription_terms(
            command, parsed=parsed, currency=currency.code
        )
        future_rows = accrued_terms.future_rows
        interest_participation_bps = _participation_bps(
            command.investor_interest_participation_bps,
            "Investor interest participation",
        )
        penalty_participation_bps = _participation_bps(
            command.investor_penalty_participation_bps,
            "Investor penalty participation",
        )
        display_yield_bps = _display_yield_bps(
            coupon_bps=command.interest_rate_bps,
            interest_participation_bps=interest_participation_bps,
        )
        profile_principal_minor = int(accrued_terms.next_row.opening_principal_minor)
        loan_principal_minor = profile_principal_minor
        loan_start_date = accrued_terms.reference_date
        funding_deadline = cast(date, command.funding_deadline)
        first_payment_date = accrued_terms.next_row.due_date
        term_months = len(future_rows)
        premium_fee_bps = 0
    elif distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2:
        _boundary_row, future_rows = _validate_par_subscription_terms(command, parsed=parsed)
        interest_participation_bps = _participation_bps(
            command.investor_interest_participation_bps,
            "Investor interest participation",
        )
        penalty_participation_bps = _participation_bps(
            command.investor_penalty_participation_bps,
            "Investor penalty participation",
        )
        display_yield_bps = _display_yield_bps(
            coupon_bps=command.interest_rate_bps,
            interest_participation_bps=interest_participation_bps,
        )
        profile_principal_minor = cast(int, command.activation_outstanding_principal_minor)
        loan_principal_minor = profile_principal_minor
        loan_start_date = cast(date, command.entitlement_start_date)
        funding_deadline = cast(date, command.funding_deadline)
        first_payment_date = future_rows[0].due_date
        term_months = len(future_rows)
        premium_fee_bps = 0
    else:
        future_rows = [row for row in parsed.schedule_rows if row.due_date > command.as_of_date]
        first_future = future_rows[0] if future_rows else parsed.schedule_rows[-1]
        if command.target_yield_bps is None:
            raise OriginatorClaimsValidationError("Legacy target yield is required.")
        display_yield_bps = _positive_minor(command.target_yield_bps, "Target yield")
        interest_participation_bps = 10_000
        penalty_participation_bps = 10_000
        profile_principal_minor = parsed.current_outstanding_principal_minor
        loan_principal_minor = _positive_minor(
            command.original_principal_minor, "Original principal"
        )
        loan_start_date = parsed.schedule_rows[0].accrual_start_date
        funding_deadline = None
        first_payment_date = first_future.due_date
        term_months = max(1, len(parsed.schedule_rows))
        premium_fee_bps = (
            originator.default_premium_fee_bps
            if command.premium_fee_bps is None
            else _fee_bps(command.premium_fee_bps, "Premium fee")
        )
    borrower_display_name = _required(
        str(_snapshot_value(command.borrower_snapshot, "borrower_display_name")),
        "Anonymized borrower display name",
    )
    borrower_legal_name = _required(
        str(_snapshot_value(command.borrower_snapshot, "borrower_legal_name")),
        "Borrower legal name",
    )
    loan = loan_model.objects.create(
        borrower=None,
        product_type="originator_claim",
        # Audit S5-7: the 18.6 engine is for direct loans; a claim keeps its source convention
        # (on the originator profile), so the loan is not an engine loan.
        interest_convention="legacy_monthly",
        status="draft",
        title=_required(command.title, "Title"),
        investor_summary=_required(command.investor_summary, "Investor summary"),
        purpose=_required(command.purpose, "Purpose"),
        purpose_description=command.purpose_description.strip(),
        is_refinancing=False,
        original_principal_minor=_positive_minor(
            command.original_principal_minor, "Original principal"
        ),
        principal_minor=loan_principal_minor,
        currency=currency,
        interest_rate_bps=_positive_minor(command.interest_rate_bps, "Interest rate"),
        term_months=term_months,
        repayment_type=command.repayment_type,
        interest_only_months=command.interest_only_months,
        loan_start_date=loan_start_date,
        funding_deadline=funding_deadline,
        first_payment_date=first_payment_date,
        pre_publication_paid_installments=[],
        collateral_type=command.collateral_type,
        collateral_value_minor=command.collateral_value_minor,
        collateral_description=command.collateral_description.strip(),
        risk_rating=command.risk_rating,
        skin_in_the_game_bps=_skin_bps(command.skin_in_the_game_bps),
        borrower_success_fee_bps=0,
        lender_payment_fee_minor=0,
        minimum_subscription_bps=0,
        schedule_version=1,
        total_scheduled_principal_minor=sum(row.principal_minor for row in future_rows),
        total_scheduled_interest_minor=sum(row.interest_minor for row in future_rows),
        committed_principal_minor=0,
        created_by_admin_id=command.actor.pk,
    )
    # U33-DEC-21: the form's collateral is the loan's first security.
    import_module("backend.apps.loans.securities").sync_first_security_from_loan(
        loan, actor=command.actor
    )
    snapshot = command.borrower_snapshot
    _check_underlying_financing_unique(
        originator_id=originator.pk, financing_id=_snapshot_financing_id(snapshot)
    )
    profile = OriginatorLoanProfile.objects.create(
        loan=loan,
        originator=originator,
        distribution_model=distribution_model,
        solidarity_originator_garanta=bool(command.solidarity_originator_garanta),
        solidarity_originator_investors=bool(command.solidarity_originator_investors),
        target_yield_bps=display_yield_bps,
        minimum_investment_minor=_positive_minor(
            command.minimum_investment_minor, "Minimum investment"
        ),
        premium_fee_bps=premium_fee_bps,
        funding_deadline=funding_deadline,
        entitlement_start_date=(
            accrued_terms.reference_date
            if accrued_terms is not None
            else command.entitlement_start_date
            if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
            else None
        ),
        pricing_rule=(
            OriginatorPricingRule.ACCRUED_INTEREST
            if accrued_terms is not None
            else OriginatorPricingRule.BOUNDARY_INSTALLMENT
        ),
        interest_convention=accrued_terms.convention if accrued_terms is not None else "",
        price_accrual_start_date=(
            accrued_terms.next_row.accrual_start_date if accrued_terms is not None else None
        ),
        price_reference_date=accrued_terms.reference_date if accrued_terms is not None else None,
        price_next_due_date=accrued_terms.next_row.due_date if accrued_terms is not None else None,
        activation_outstanding_principal_minor=(
            profile_principal_minor
            if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
            else None
        ),
        investor_interest_participation_bps=interest_participation_bps,
        investor_penalty_participation_bps=penalty_participation_bps,
        current_outstanding_principal_minor=profile_principal_minor,
        unsold_principal_minor=profile_principal_minor,
        maturity_date=parsed.maturity_date,
        borrower_legal_name=borrower_legal_name,
        borrower_legal_name_public=snapshot.get("borrower_legal_name_public", False),
        borrower_display_name=borrower_display_name,
        borrower_year_founded=_snapshot_value(snapshot, "year_founded", None),
        borrower_entity_type=str(_snapshot_value(snapshot, "entity_type")),
        borrower_country=str(_snapshot_value(snapshot, "country")),
        borrower_city=str(_snapshot_value(snapshot, "city")).strip(),
        borrower_employees=_snapshot_value(snapshot, "employees", None),
        borrower_employees_year=_snapshot_value(snapshot, "employees_year", None),
        borrower_registration_number=str(_snapshot_value(snapshot, "registration_number")),
        borrower_uid=_snapshot_uid(snapshot),
        underlying_financing_id=_snapshot_financing_id(snapshot),
        business_classification=str(_snapshot_value(snapshot, "business_classification")),
        business_classification_public=bool(
            _snapshot_value(snapshot, "business_classification_public", False)
        ),
        registered_address=str(_snapshot_value(snapshot, "registered_address")),
        registered_address_public=bool(
            _snapshot_value(snapshot, "registered_address_public", False)
        ),
        operating_address=str(_snapshot_value(snapshot, "operating_address")),
        contact_info=str(_snapshot_value(snapshot, "contact_info")),
        contact_info_public=bool(_snapshot_value(snapshot, "contact_info_public", False)),
        industry_activity=str(_snapshot_value(snapshot, "industry_activity")),
        ownership_structure=str(_snapshot_value(snapshot, "ownership_structure")),
        beneficial_owners=_snapshot_value(snapshot, "beneficial_owners", []),
        directors_officers=_snapshot_value(snapshot, "directors_officers", []),
        authorized_signatories=_snapshot_value(snapshot, "authorized_signatories", []),
        bank_account_details=_snapshot_value(snapshot, "bank_account_details", {}),
        kyb_aml_observations=str(_snapshot_value(snapshot, "kyb_aml_observations")),
        financial_risk=str(_snapshot_value(snapshot, "financial_risk")),
        financials_currency=str(_snapshot_value(snapshot, "financials_currency")),
        assets_minor=_snapshot_value(snapshot, "assets_minor", None),
        liabilities_minor=_snapshot_value(snapshot, "liabilities_minor", None),
        revenue_last_year_minor=_snapshot_value(snapshot, "revenue_last_year_minor", None),
        profit_last_year_minor=_snapshot_value(snapshot, "profit_last_year_minor", None),
    )
    loan_import = OriginatorLoanImport.objects.create(
        loan=loan,
        revision=1,
        as_of_date=command.as_of_date,
        original_principal_minor=command.original_principal_minor,
        current_outstanding_principal_minor=parsed.current_outstanding_principal_minor,
        currency_code=currency.code,
        source_filename=_required(command.source_filename, "Source filename"),
        source_csv=command.csv_content,
        source_sha256=hashlib.sha256(command.csv_content.encode("utf-8")).hexdigest(),
        schedule_row_count=len(parsed.schedule_rows),
        payment_row_count=len(parsed.payment_rows),
        imported_by_admin_id=command.actor.pk,
        imported_at=now_utc(),
        validation_summary={
            "maturity_date": parsed.maturity_date.isoformat(),
            "future_schedule_rows": len(future_rows),
            "distribution_model": distribution_model,
            "funding_deadline": funding_deadline.isoformat() if funding_deadline else None,
            "entitlement_start_date": (
                accrued_terms.reference_date.isoformat()
                if accrued_terms is not None
                else command.entitlement_start_date.isoformat()
                if command.entitlement_start_date
                else None
            ),
            "pricing_rule": (
                OriginatorPricingRule.ACCRUED_INTEREST
                if accrued_terms is not None
                else OriginatorPricingRule.BOUNDARY_INSTALLMENT
            ),
            "interest_convention": accrued_terms.convention if accrued_terms else "",
            "activation_outstanding_principal_minor": (
                profile_principal_minor
                if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
                else None
            ),
        },
    )
    OriginatorLoanScheduleRow.objects.bulk_create(
        [
            OriginatorLoanScheduleRow(
                loan_import=loan_import,
                installment_number=row.installment_number,
                accrual_start_date=row.accrual_start_date,
                due_date=row.due_date,
                opening_principal_minor=row.opening_principal_minor,
                principal_minor=row.principal_minor,
                interest_minor=row.interest_minor,
                penalty_minor=row.penalty_minor,
                fee_minor=row.fee_minor,
                total_minor=row.total_minor,
                closing_principal_minor=row.closing_principal_minor,
            )
            for row in parsed.schedule_rows
        ]
    )
    OriginatorLoanPaymentRow.objects.bulk_create(
        [
            OriginatorLoanPaymentRow(
                loan_import=loan_import,
                reference=row.reference,
                value_date=row.value_date,
                payment_type=row.payment_type,
                principal_minor=row.principal_minor,
                interest_minor=row.interest_minor,
                penalty_minor=row.penalty_minor,
                fee_minor=row.fee_minor,
                total_minor=row.total_minor,
                resulting_principal_minor=row.resulting_principal_minor,
            )
            for row in parsed.payment_rows
        ]
    )
    profile.current_import = loan_import
    profile.save(update_fields=["current_import", "updated_at"])
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.LOAN_CREATED,
        originator=originator,
        loan_id=loan.id,
        metadata={
            "current_outstanding_principal_minor": profile_principal_minor,
            "target_yield_bps": profile.target_yield_bps,
            "distribution_model": profile.distribution_model,
            "investor_interest_participation_bps": interest_participation_bps,
            "investor_penalty_participation_bps": penalty_participation_bps,
            "skin_in_the_game_bps": int(loan.skin_in_the_game_bps),
            "schedule_revision": 1,
        },
    )
    return OriginatorLoanCreationResult(loan=loan, profile=profile, loan_import=loan_import)


def get_originator_admin_loan_payload(*, actor: Model, loan_id: str) -> dict[str, Any]:
    _require_admin(actor)
    profile = (
        OriginatorLoanProfile.objects.select_related(
            "loan__currency", "originator", "current_import"
        )
        .filter(loan_id=loan_id)
        .first()
    )
    if profile is None or profile.current_import is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    loan = cast(Any, profile.loan)
    loan_import = profile.current_import
    repayments_by_reference = {
        payment.payment_reference: payment
        for payment in OriginatorBorrowerRepayment.objects.filter(loan_profile=profile)
    }
    projected_investor_totals: dict[str, int] = {}
    active_investment = profile.opportunity_status == OriginatorOpportunityStatus.ACTIVE
    if active_investment:
        holding_model = apps.get_model("holdings", "InvestorLoanHolding")
        holdings = list(
            holding_model.objects.filter(
                loan_id=loan.pk, status="active", current_principal_minor__gt=0
            )
        )
        projections = get_originator_holding_schedule_payloads(
            holdings=holdings, as_of_date=business_date(now_utc())
        )
        for projection in projections.values():
            for row in projection:
                key = str(row["loan_installment_id"])
                projected_investor_totals[key] = projected_investor_totals.get(key, 0) + int(
                    row["projected_total_minor"]
                )

    def projected_split(row: OriginatorLoanScheduleRow) -> dict[str, int | None]:
        if not active_investment or row.due_date <= loan_import.as_of_date:
            return {"projected_investor_minor": None, "projected_originator_minor": None}
        investor_total = projected_investor_totals.get(str(row.pk), 0)
        return {
            "projected_investor_minor": investor_total,
            "projected_originator_minor": int(row.total_minor)
            - int(row.fee_minor)
            - investor_total,
        }

    def payment_split(row: OriginatorLoanPaymentRow) -> dict[str, int | None]:
        repayment = repayments_by_reference.get(row.reference)
        return {
            key: int(getattr(repayment, key)) if repayment is not None else None
            for key in (
                "investor_distributed_minor",
                "originator_payable_minor",
                "platform_costs_minor",
            )
        }

    return {
        "loan_id": str(profile.loan_id),
        "originator_id": str(profile.originator_id),
        "originator_name": profile.originator.public_name,
        "title": str(loan.title),
        "investor_summary": str(loan.investor_summary),
        "purpose": str(loan.purpose),
        "purpose_description": str(loan.purpose_description),
        "status": str(loan.status),
        "opportunity_status": profile.opportunity_status,
        "currency": str(loan.currency_id),
        "original_principal_minor": int(loan.original_principal_minor),
        "current_outstanding_principal_minor": int(profile.current_outstanding_principal_minor),
        "unsold_principal_minor": int(profile.unsold_principal_minor),
        "retained_principal_minor": originator_retained_principal_minor(profile),
        "sellable_principal_minor": originator_sellable_principal_minor(profile),
        "interest_rate_bps": int(loan.interest_rate_bps),
        "target_yield_bps": int(profile.target_yield_bps),
        "distribution_model": str(profile.distribution_model),
        "minimum_investment_minor": int(profile.minimum_investment_minor),
        "premium_fee_bps": int(profile.premium_fee_bps),
        "solidarity_originator_garanta": bool(profile.solidarity_originator_garanta),
        "solidarity_originator_investors": bool(profile.solidarity_originator_investors),
        "annex_reference": str(profile.annex_reference),
        "annex_signed_on": profile.annex_signed_on,
        "annex_confirmed_at": profile.annex_confirmed_at,
        "funding_deadline": profile.funding_deadline,
        "entitlement_start_date": profile.entitlement_start_date,
        "pricing_rule": str(profile.pricing_rule),
        "interest_convention": str(profile.interest_convention),
        "price": originator_offer_price_payload(profile),
        "activation_outstanding_principal_minor": (
            int(profile.activation_outstanding_principal_minor)
            if profile.activation_outstanding_principal_minor is not None
            else None
        ),
        "investor_interest_participation_bps": int(profile.investor_interest_participation_bps),
        "investor_penalty_participation_bps": int(profile.investor_penalty_participation_bps),
        "skin_in_the_game_bps": int(loan.skin_in_the_game_bps),
        "repayment_type": str(loan.repayment_type),
        "interest_only_months": int(loan.interest_only_months),
        "collateral_type": str(loan.collateral_type),
        "collateral_value_minor": int(loan.collateral_value_minor),
        "collateral_description": str(loan.collateral_description),
        "risk_rating": str(loan.risk_rating),
        "maturity_date": profile.maturity_date,
        "schedule_revision": int(profile.schedule_revision),
        "borrower_snapshot": _private_borrower_snapshot(profile),
        "current_import_id": str(loan_import.id),
        "import_as_of_date": loan_import.as_of_date,
        "source_filename": loan_import.source_filename,
        "source_sha256": loan_import.source_sha256,
        "schedule": [
            {
                "installment_number": int(row.installment_number),
                "accrual_start_date": row.accrual_start_date,
                "due_date": row.due_date,
                "opening_principal_minor": int(row.opening_principal_minor),
                "principal_minor": int(row.principal_minor),
                "interest_minor": int(row.interest_minor),
                "penalty_minor": int(row.penalty_minor),
                "fee_minor": int(row.fee_minor),
                "total_minor": int(row.total_minor),
                "closing_principal_minor": int(row.closing_principal_minor),
                "is_originator_boundary": (
                    _is_par_subscription(profile)
                    and not uses_accrued_interest_price(profile)
                    and row.due_date == profile.entitlement_start_date
                ),
                **projected_split(row),
            }
            for row in loan_import.schedule_rows.all()
        ],
        "payment_history": [
            {
                "reference": row.reference,
                "value_date": row.value_date,
                "payment_type": row.payment_type,
                "principal_minor": int(row.principal_minor),
                "interest_minor": int(row.interest_minor),
                "penalty_minor": int(row.penalty_minor),
                "fee_minor": int(row.fee_minor),
                "total_minor": int(row.total_minor),
                "resulting_principal_minor": int(row.resulting_principal_minor),
                **payment_split(row),
            }
            for row in loan_import.payment_rows.all()
        ],
        "is_on_hold": profile.is_on_hold,
        # Paused by an admin (not an automatic close-failure hold).
        "is_subscription_paused": _is_par_subscription(profile)
        and _has_explicit_subscription_hold(profile, str(profile.loan.status)),
        "hold_reason": profile.hold_reason,
    }


@transaction.atomic
def replace_originator_loan_draft(
    *,
    loan_id: str,
    command: CreateOriginatorLoanCommand,
) -> OriginatorLoanCreationResult:
    _require_admin(command.actor)
    current_type = (
        apps.get_model("loans", "Loan")
        .objects.filter(pk=loan_id)
        .values_list("collateral_type", flat=True)
        .first()
    )
    _require_secured(command.collateral_type, current=current_type)
    _validate_borrower_snapshot(command.borrower_snapshot)
    parsed = _parse_import(command)
    profile = (
        OriginatorLoanProfile.objects.select_for_update(of=("self",))
        .select_related("loan__currency", "originator", "current_import")
        .filter(loan_id=loan_id)
        .first()
    )
    if profile is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    loan = cast(Any, profile.loan)
    if loan.status != "draft" or profile.opportunity_status != OriginatorOpportunityStatus.DRAFT:
        raise OriginatorClaimsValidationError(
            "Only an unpublished originator claim draft can be replaced."
        )
    if profile.quotes.exists() or profile.purchases.exists():
        raise OriginatorClaimsValidationError(
            "A draft with quote or purchase evidence cannot be replaced."
        )
    originator = _locked_originator(command.originator_id)
    if originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError(
            "Loan Originator must be active before a draft can be updated."
        )
    currency = _enabled_currency(command.currency)
    try:
        distribution_model = OriginatorDistributionModel(command.distribution_model)
    except ValueError as exc:
        raise OriginatorClaimsValidationError("Unsupported originator distribution model.") from exc
    if distribution_model != profile.distribution_model:
        raise OriginatorClaimsValidationError(
            "A draft cannot change its originator distribution model."
        )
    pricing_rule = _resolve_pricing_rule(command, existing_rule=str(profile.pricing_rule))
    accrued_terms: AccruedPriceTerms | None = None
    if (
        distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
        and pricing_rule == OriginatorPricingRule.ACCRUED_INTEREST
    ):
        accrued_terms = _validate_accrued_subscription_terms(
            command, parsed=parsed, currency=currency.code
        )
        future_rows = accrued_terms.future_rows
        interest_participation_bps = _participation_bps(
            command.investor_interest_participation_bps,
            "Investor interest participation",
        )
        penalty_participation_bps = _participation_bps(
            command.investor_penalty_participation_bps,
            "Investor penalty participation",
        )
        display_yield_bps = _display_yield_bps(
            coupon_bps=command.interest_rate_bps,
            interest_participation_bps=interest_participation_bps,
        )
        profile_principal_minor = int(accrued_terms.next_row.opening_principal_minor)
        loan_principal_minor = profile_principal_minor
        loan_start_date = accrued_terms.reference_date
        funding_deadline = cast(date, command.funding_deadline)
        first_payment_date = accrued_terms.next_row.due_date
        term_months = len(future_rows)
        premium_fee_bps = 0
    elif distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2:
        _boundary_row, future_rows = _validate_par_subscription_terms(command, parsed=parsed)
        interest_participation_bps = _participation_bps(
            command.investor_interest_participation_bps,
            "Investor interest participation",
        )
        penalty_participation_bps = _participation_bps(
            command.investor_penalty_participation_bps,
            "Investor penalty participation",
        )
        display_yield_bps = _display_yield_bps(
            coupon_bps=command.interest_rate_bps,
            interest_participation_bps=interest_participation_bps,
        )
        profile_principal_minor = cast(int, command.activation_outstanding_principal_minor)
        loan_principal_minor = profile_principal_minor
        loan_start_date = cast(date, command.entitlement_start_date)
        funding_deadline = cast(date, command.funding_deadline)
        first_payment_date = future_rows[0].due_date
        term_months = len(future_rows)
        premium_fee_bps = 0
    else:
        future_rows = [row for row in parsed.schedule_rows if row.due_date > command.as_of_date]
        first_future = future_rows[0] if future_rows else parsed.schedule_rows[-1]
        if command.target_yield_bps is None:
            raise OriginatorClaimsValidationError("Legacy target yield is required.")
        display_yield_bps = _positive_minor(command.target_yield_bps, "Target yield")
        interest_participation_bps = 10_000
        penalty_participation_bps = 10_000
        profile_principal_minor = parsed.current_outstanding_principal_minor
        loan_principal_minor = _positive_minor(
            command.original_principal_minor, "Original principal"
        )
        loan_start_date = parsed.schedule_rows[0].accrual_start_date
        funding_deadline = None
        first_payment_date = first_future.due_date
        term_months = max(1, len(parsed.schedule_rows))
        premium_fee_bps = (
            originator.default_premium_fee_bps
            if command.premium_fee_bps is None
            else _fee_bps(command.premium_fee_bps, "Premium fee")
        )

    loan.title = _required(command.title, "Title")
    loan.investor_summary = _required(command.investor_summary, "Investor summary")
    loan.purpose = _required(command.purpose, "Purpose")
    loan.purpose_description = command.purpose_description.strip()
    loan.original_principal_minor = _positive_minor(
        command.original_principal_minor, "Original principal"
    )
    loan.principal_minor = loan_principal_minor
    loan.currency = currency
    loan.interest_rate_bps = _positive_minor(command.interest_rate_bps, "Interest rate")
    loan.term_months = term_months
    loan.repayment_type = command.repayment_type
    loan.interest_only_months = command.interest_only_months
    loan.loan_start_date = loan_start_date
    loan.funding_deadline = funding_deadline
    loan.first_payment_date = first_payment_date
    loan.collateral_type = command.collateral_type
    loan.collateral_value_minor = command.collateral_value_minor
    loan.collateral_description = command.collateral_description.strip()
    loan.risk_rating = command.risk_rating
    loan.skin_in_the_game_bps = _skin_bps(command.skin_in_the_game_bps)
    loan.minimum_subscription_bps = 0
    loan.total_scheduled_principal_minor = sum(row.principal_minor for row in future_rows)
    loan.total_scheduled_interest_minor = sum(row.interest_minor for row in future_rows)
    revision = int(profile.schedule_revision) + 1
    loan.schedule_version = revision
    loan.updated_by_admin_id = command.actor.pk
    loan.save()
    import_module("backend.apps.loans.securities").sync_first_security_from_loan(
        loan, actor=command.actor
    )

    profile.originator = originator
    profile.distribution_model = distribution_model
    profile.solidarity_originator_garanta = bool(command.solidarity_originator_garanta)
    profile.solidarity_originator_investors = bool(command.solidarity_originator_investors)
    profile.target_yield_bps = display_yield_bps
    profile.minimum_investment_minor = _positive_minor(
        command.minimum_investment_minor, "Minimum investment"
    )
    profile.premium_fee_bps = premium_fee_bps
    profile.funding_deadline = funding_deadline
    profile.entitlement_start_date = (
        accrued_terms.reference_date
        if accrued_terms is not None
        else command.entitlement_start_date
        if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
        else None
    )
    profile.pricing_rule = (
        OriginatorPricingRule.ACCRUED_INTEREST
        if accrued_terms is not None
        else OriginatorPricingRule.BOUNDARY_INSTALLMENT
    )
    profile.interest_convention = accrued_terms.convention if accrued_terms else ""
    profile.price_accrual_start_date = (
        accrued_terms.next_row.accrual_start_date if accrued_terms else None
    )
    profile.price_reference_date = accrued_terms.reference_date if accrued_terms else None
    profile.price_next_due_date = accrued_terms.next_row.due_date if accrued_terms else None
    profile.activation_outstanding_principal_minor = (
        profile_principal_minor
        if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
        else None
    )
    profile.investor_interest_participation_bps = interest_participation_bps
    profile.investor_penalty_participation_bps = penalty_participation_bps
    profile.current_outstanding_principal_minor = profile_principal_minor
    profile.unsold_principal_minor = profile_principal_minor
    profile.maturity_date = parsed.maturity_date
    _check_underlying_financing_unique(
        originator_id=profile.originator_id,
        financing_id=_snapshot_financing_id(command.borrower_snapshot),
        exclude_profile_id=profile.pk,
    )
    _apply_borrower_snapshot(profile, command.borrower_snapshot)
    loan_import = _persist_import_revision(
        actor=command.actor,
        loan=loan,
        revision=revision,
        parsed=parsed,
        as_of_date=command.as_of_date,
        source_filename=command.source_filename,
        csv_content=command.csv_content,
        validation_summary={
            "maturity_date": parsed.maturity_date.isoformat(),
            "future_schedule_rows": len(future_rows),
            "distribution_model": distribution_model,
            "funding_deadline": funding_deadline.isoformat() if funding_deadline else None,
            "entitlement_start_date": (
                accrued_terms.reference_date.isoformat()
                if accrued_terms is not None
                else command.entitlement_start_date.isoformat()
                if command.entitlement_start_date
                else None
            ),
            "pricing_rule": str(profile.pricing_rule),
            "interest_convention": str(profile.interest_convention),
            "activation_outstanding_principal_minor": (
                profile_principal_minor
                if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2
                else None
            ),
            "action": "draft_replaced",
            "previous_revision": int(profile.schedule_revision),
        },
    )
    profile.schedule_revision = revision
    profile.current_import = loan_import
    profile.save()
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.IMPORT_VALIDATED,
        originator=originator,
        loan_id=loan.id,
        metadata={
            "action": "draft_replaced",
            "schedule_revision": revision,
            "current_outstanding_principal_minor": (parsed.current_outstanding_principal_minor),
            "skin_in_the_game_bps": int(loan.skin_in_the_game_bps),
            "source_sha256": loan_import.source_sha256,
        },
    )
    return OriginatorLoanCreationResult(
        loan=loan,
        profile=profile,
        loan_import=loan_import,
    )


@transaction.atomic
def publish_originator_loan(command: PublishOriginatorLoanCommand) -> OriginatorLoanProfile:
    _require_admin(command.actor)
    profile = _locked_profile_for_loan(
        command.loan_id,
        "loan",
        "originator",
        "current_import",
    )
    loan = profile.loan
    if loan.status != "draft" or profile.opportunity_status != OriginatorOpportunityStatus.DRAFT:
        raise OriginatorClaimsValidationError(
            "Only a draft originator opportunity can be published."
        )
    if profile.originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError("Loan Originator is not active.")
    _require_secured(loan.collateral_type, current=loan.collateral_type)
    if profile.current_import_id is None:
        raise OriginatorClaimsValidationError("A validated schedule/payment import is required.")
    if profile.current_outstanding_principal_minor <= 0:
        raise OriginatorClaimsValidationError("A repaid loan cannot be published.")
    if originator_sellable_principal_minor(profile) <= 0:
        raise OriginatorClaimsValidationError(
            "The declared skin in the game leaves no principal available to investors."
        )
    if profile.is_on_hold:
        raise OriginatorClaimsValidationError("A held originator loan cannot be published.")
    if profile.maturity_date <= command.as_of_date + timedelta(days=30):
        raise OriginatorClaimsValidationError(
            "Originator opportunities require more than 30 calendar days to maturity."
        )
    if _is_par_subscription(profile):
        publication_date = business_date(now_utc())
        if profile.funding_deadline is None or profile.entitlement_start_date is None:
            raise OriginatorClaimsValidationError(
                "Funding and entitlement dates are required for this subscription."
            )
        if profile.funding_deadline < publication_date:
            raise OriginatorClaimsValidationError("Funding deadline cannot be in the past.")
        if profile.funding_deadline > latest_funding_deadline(publication_date):
            raise OriginatorClaimsValidationError(
                "Originator subscription funding periods cannot exceed 50 subscription days, "
                "including the publication date."
            )
        if profile.maturity_date <= publication_date + timedelta(days=30):
            raise OriginatorClaimsValidationError(
                "Originator opportunities require more than 30 calendar days to maturity."
            )
        if profile.funding_deadline >= profile.entitlement_start_date:
            raise OriginatorClaimsValidationError(
                "Funding must close before the boundary installment payment date."
            )
        if uses_accrued_interest_price(profile):
            _check_accrued_offer_can_publish(profile, publication_date=publication_date)
    # Audit S1-3 (C06): one asset never counts twice in the loan-to-value.
    asset_problems = import_module("backend.apps.loans.securities").counted_asset_problems(loan)
    if asset_problems:
        raise OriginatorClaimsValidationError(" ".join(asset_problems))
    # 18.10 (Q13): every kept security has its documents and a named verification.
    proofs: Any = import_module("backend.apps.loans.security_proofs")
    try:
        proofs.assert_securities_verified(loan)
    except proofs.SecurityProofError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    regimes_module = import_module("backend.apps.marketplace_primary.creditor_regime")
    if regimes_module.is_swiss_loan(cast(Model, loan)) and not profile.underlying_financing_id:
        # Audit S6-9: the borrower total counts each underlying financing once; a Swiss claim
        # needs the originator's identifier of it.
        raise OriginatorClaimsValidationError(
            "Enter the underlying financing ID (the Loan Originator's loan or contract number) "
            "before a Swiss claim is published."
        )
    _check_underlying_financing_unique(
        originator_id=profile.originator_id,
        financing_id=str(profile.underlying_financing_id),
        exclude_profile_id=profile.pk,
    )
    _check_creditor_mode(
        lambda regimes: regimes.check_publication(
            cast(Model, loan), actor=command.actor, on=business_date(now_utc())
        )
    )
    now = now_utc()
    # New claims reserve investor money in escrow while the round is open.
    # Legacy claims remain immediately assignable for historical compatibility.
    loan.status = "published" if _is_par_subscription(profile) else "active"
    loan.published_at = now
    loan.updated_by_admin_id = command.actor.pk
    loan.save(update_fields=["status", "published_at", "updated_by_admin_id", "updated_at"])
    profile.opportunity_status = OriginatorOpportunityStatus.OPEN
    profile.published_at = now
    profile.save(update_fields=["opportunity_status", "published_at", "updated_at"])
    if _is_par_subscription(profile):
        # Q17: the opening emails go out at the real opening (publication).
        import_module("backend.apps.marketplace_primary.services").send_loan_opening_alerts(
            loan_id=str(loan.id)
        )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.OPPORTUNITY_PUBLISHED,
        originator=profile.originator,
        loan_id=loan.id,
        metadata={
            "maturity_date": profile.maturity_date.isoformat(),
            "funding_deadline": (
                profile.funding_deadline.isoformat() if profile.funding_deadline else None
            ),
            "entitlement_start_date": (
                profile.entitlement_start_date.isoformat()
                if profile.entitlement_start_date
                else None
            ),
            "distribution_model": profile.distribution_model,
            "skin_in_the_game_bps": int(loan.skin_in_the_game_bps),
            "retained_principal_minor": originator_retained_principal_minor(profile),
            "sellable_principal_minor": originator_sellable_principal_minor(profile),
        },
    )
    import_module(
        "backend.apps.smart_invest.services"
    ).notify_smart_invest_matches_for_published_loan(
        loan_id=str(loan.id),
        product_type="originator_claim",
    )
    return profile


def _primary_order_event(
    *,
    order: Any,
    actor: Model,
    event_type: str,
    previous_status: str,
    new_status: str,
    note: str,
    metadata: dict[str, Any],
) -> None:
    event_model = apps.get_model("marketplace_primary", "PrimaryInvestmentOrderEvent")
    event_model.objects.create(
        order=order,
        loan_id=order.loan_id,
        event_type=event_type,
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=new_status,
        note=note,
        metadata=metadata,
    )


def _loan_status_event(
    *,
    loan: Any,
    actor: Model,
    event_type: str,
    previous_status: str,
    new_status: str,
    note: str,
    metadata: dict[str, Any],
) -> Model:
    event_model = apps.get_model("loans", "LoanEvent")
    return cast(
        Model,
        event_model.objects.create(
            loan=loan,
            event_type=event_type,
            actor_user_id=actor.pk,
            actor_account_type=str(getattr(actor, "account_type", "")),
            previous_status=previous_status,
            new_status=new_status,
            note=note,
            metadata=metadata,
        ),
    )


def _has_explicit_subscription_hold(profile: OriginatorLoanProfile, loan_status: str) -> bool:
    if not profile.is_on_hold:
        return False
    if loan_status != "funding_close_failed":
        return True
    failure = (
        OriginatorClaimEvent.objects.filter(
            loan_id=profile.loan_id,
            event_type=OriginatorClaimEventType.FUNDING_ROUND_CLOSE_FAILED,
        )
        .order_by("-occurred_at", "-id")
        .first()
    )
    return bool(failure and failure.metadata.get("explicit_hold"))


@transaction.atomic
def mark_originator_funding_close_failed(
    *,
    triggering_actor: Model,
    loan_id: str,
    as_of_date: date,
    resolution_action: str,
    error: Exception,
) -> dict[str, str]:
    """Hide a failed v2 close while preserving every investor reservation."""

    operations_actor = _operations_admin_actor(triggering_actor)
    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().filter(id=loan_id).first()
    if loan is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    profile = _locked_profile_for_loan(loan_id, "originator")
    if not _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "Legacy originator opportunities do not use subscription close-failure handling."
        )
    if OriginatorFundingRoundClose.objects.filter(loan_profile=profile).exists():
        return {"loan_id": loan_id, "reason": "funding_round_already_closed"}
    if str(loan.status) not in {"published", "funding_close_failed"}:
        return {"loan_id": loan_id, "reason": f"loan_status_{loan.status}"}

    error_message = str(error).strip() or error.__class__.__name__
    previous_loan_status = str(loan.status)
    explicit_hold = _has_explicit_subscription_hold(profile, previous_loan_status)
    failed_at = now_utc()
    loan.status = "funding_close_failed"
    loan.updated_by_admin_id = operations_actor.pk
    loan.save(update_fields=["status", "updated_by_admin_id", "updated_at"])
    profile.is_on_hold = True
    if not explicit_hold:
        profile.hold_reason = f"Automatic funding close failed: {error_message}"[:255]
        profile.held_at = failed_at
        profile.held_by_admin_id = operations_actor.pk
    profile.save(
        update_fields=[
            "is_on_hold",
            "hold_reason",
            "held_at",
            "held_by_admin_id",
            "updated_at",
        ]
    )
    metadata = {
        "loan_id": loan_id,
        "as_of_date": as_of_date.isoformat(),
        "resolution_action": resolution_action,
        "failure_type": error.__class__.__name__,
        "failure_reason": error_message,
        "currency": str(loan.currency_id),
        "subscribed_principal_minor": int(loan.committed_principal_minor),
        "sellable_principal_minor": originator_sellable_principal_minor(profile),
        "reservations_preserved": True,
        "explicit_hold": explicit_hold,
        "triggering_user_id": str(triggering_actor.pk),
        "triggering_account_type": str(getattr(triggering_actor, "account_type", "")),
    }
    loan_event = _loan_status_event(
        loan=loan,
        actor=operations_actor,
        event_type="funding_close_failed",
        previous_status=previous_loan_status,
        new_status=str(loan.status),
        note=error_message,
        metadata=metadata,
    )
    _record_event(
        actor=operations_actor,
        event_type=OriginatorClaimEventType.FUNDING_ROUND_CLOSE_FAILED,
        originator=profile.originator,
        loan_id=loan.id,
        note=error_message,
        metadata={**metadata, "loan_event_id": str(loan_event.pk)},
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    task = admin_ops.ensure_loan_funding_close_failure_task(
        admin_ops.EnsureLoanFundingCloseFailureTaskCommand(
            actor=operations_actor,
            loan_id=loan_id,
            loan_title=str(loan.title),
            currency=str(loan.currency_id),
            committed_principal_minor=int(loan.committed_principal_minor),
            target_principal_minor=originator_sellable_principal_minor(profile),
            minimum_subscription_bps=0,
            failure_reason=error_message,
            failure_event_id=str(loan_event.pk),
        )
    )
    _enqueue_operations_email(
        topic="email.originator_funding_close_failed",
        subject=f"BANXUM Loan Originator funding close failed: {loan.title}",
        body_text=(
            f"The automatic {resolution_action} failed for {loan.title} ({loan.id}).\n\n"
            f"Reason: {error_message}\n\n"
            "The opportunity is no longer public. Investor reservations remain locked and "
            "unchanged. The system retries the funding result automatically. "
            "Repair the reported cause promptly; no admin funding decision is required."
        ),
        template_key="originator_subscription.close_failed.v1",
        idempotency_key=f"originator-round-close-failed:{loan.id}:{as_of_date.isoformat()}",
        metadata={
            **metadata,
            "loan_event_id": str(loan_event.pk),
            "admin_task_id": str(task.id),
        },
    )
    return {
        "loan_id": loan_id,
        "reason": "funding_close_failed",
        "failure_reason": error_message,
        "task_id": str(task.id),
    }


def _subscription_orders_for_update(loan_id: str) -> tuple[list[Any], list[Any]]:
    order_model = apps.get_model("marketplace_primary", "PrimaryInvestmentOrder")
    allocated = list(
        order_model.objects.select_for_update()
        .filter(
            loan_id=loan_id,
            status__in=["balance_allocated", "partially_allocated"],
        )
        .order_by("allocated_at", "created_at", "id")
    )
    pending = list(
        order_model.objects.select_for_update()
        .filter(loan_id=loan_id, status="pending")
        .order_by("created_at", "id")
    )
    return allocated, pending


def _existing_round_close(
    *,
    idempotency_key: str,
    fingerprint: str,
) -> OriginatorFundingRoundClose | None:
    existing = OriginatorFundingRoundClose.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if existing.request_fingerprint != fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different funding-round close."
        )
    return cast(OriginatorFundingRoundClose, existing)


class OriginatorOfferFailedError(OriginatorClaimsValidationError):
    """Audit S6-1: the close found the offer failed (F04); the failure is committed."""


def close_originator_subscription_round(
    command: CloseOriginatorSubscriptionRoundCommand,
) -> OriginatorFundingRoundClose:
    """Close a Loan Originator funding round on today's business date.

    Audit S6-2: the eligibility (F04 due date, deadline, Swiss creditor checks) uses the server's
    business date; an earlier date cannot be given (a replay of a recorded close is still
    answered). Audit S6-1: when a due date before the settlement is reached, the close fails the
    offer in its own committed transaction (participations cancelled, reservations released,
    investors told once) and then answers with OriginatorOfferFailedError."""
    today = business_date(now_utc())
    if command.as_of_date > today:
        raise OriginatorClaimsValidationError(
            "Funding resolution cannot run for a future date. Use the QA clock to advance time."
        )
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    existing = _existing_round_close(
        idempotency_key=idempotency_key,
        fingerprint=_round_close_fingerprint(command, idempotency_key=idempotency_key),
    )
    if existing is not None:
        return existing
    if command.as_of_date < today:
        raise OriginatorClaimsValidationError(
            f"A funding round closes on today's business date ({today.isoformat()}); an "
            "earlier date cannot be used."
        )
    profile = OriginatorLoanProfile.objects.filter(loan_id=command.loan_id).first()
    if profile is not None and _accrued_offer_due_date_reached(profile, today):
        # Re-audit R6-1: F04 is a rule, not an admin choice. When an investor's last allocation
        # triggers the close, the failure runs at once under the operations account (the
        # scheduled-job admin), so the reservations are released now, not at the next scan.
        failure_actor = _operations_admin_actor(command.actor)
        with transaction.atomic():
            cancellation = fail_originator_offer_if_needed(
                actor=failure_actor,
                loan_id=str(command.loan_id),
                cause=OFFER_FAILED_DUE_DATE,
                as_of_date=today,
            )
        if cancellation is not None:
            raise OriginatorOfferFailedError(
                "An installment fell due before the settlement: the offer failed. Every "
                "participation is cancelled and the reserved money is available again."
            )
    return _close_originator_subscription_round_locked(command)


def _round_close_fingerprint(
    command: CloseOriginatorSubscriptionRoundCommand, *, idempotency_key: str
) -> str:
    return _request_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "as_of_date": command.as_of_date.isoformat(),
            "close_reason": _required(command.close_reason, "Close reason"),
            "idempotency_key": idempotency_key,
        }
    )


@transaction.atomic
def _close_originator_subscription_round_locked(
    command: CloseOriginatorSubscriptionRoundCommand,
) -> OriginatorFundingRoundClose:
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    close_reason = _required(command.close_reason, "Close reason")
    fingerprint = _round_close_fingerprint(command, idempotency_key=idempotency_key)
    existing = _existing_round_close(
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    if existing is not None:
        return existing

    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().filter(id=command.loan_id).first()
    if loan is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    profile = _locked_profile_for_loan(
        command.loan_id,
        "originator",
        "current_import",
    )
    if not _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "Legacy originator opportunities do not use subscription rounds."
        )
    existing_for_profile = OriginatorFundingRoundClose.objects.filter(loan_profile=profile).first()
    if existing_for_profile is not None:
        if existing_for_profile.idempotency_key == idempotency_key:
            return cast(OriginatorFundingRoundClose, existing_for_profile)
        raise OriginatorClaimsValidationError("Originator funding round is already closed.")
    retrying_failed_close = str(loan.status) == "funding_close_failed"
    if profile.opportunity_status != OriginatorOpportunityStatus.OPEN or str(loan.status) not in {
        "published",
        "funding_close_failed",
    }:
        raise OriginatorClaimsValidationError("Originator funding round is not open.")
    _check_creditor_mode(
        lambda regimes: regimes.check_before_close(cast(Model, loan), on=command.as_of_date)
    )
    if _accrued_offer_due_date_reached(profile, command.as_of_date):
        # 18.7 (F04): re-checked under the lock; the caller above fails the offer first.
        raise OriginatorClaimsValidationError(
            "An installment fell due before the settlement: this offer failed and cannot close."
        )
    if retrying_failed_close and not is_admin_actor(command.actor):
        raise OriginatorClaimsAuthorizationError(
            "Only an admin can retry a failed originator funding close."
        )
    paused = _has_explicit_subscription_hold(profile, str(loan.status))
    if paused:
        if not (command.admin_decision and is_admin_actor(command.actor)):
            raise OriginatorClaimsValidationError(
                "This funding round is paused. An admin must resume the subscription, or "
                "close or cancel the round on or after its funding deadline."
            )
        if profile.funding_deadline is None or command.as_of_date < profile.funding_deadline:
            raise OriginatorClaimsValidationError(
                "A paused funding round can be closed only on or after its funding deadline "
                f"({profile.funding_deadline}). Resume the subscription to close it earlier."
            )
    if profile.originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError(
            "The Loan Originator must be active before its funding round can close."
        )
    if profile.funding_deadline is None:
        raise OriginatorClaimsValidationError("Originator funding deadline is unavailable.")

    allocated_orders, pending_orders = _subscription_orders_for_update(str(loan.id))
    subscribed_principal = sum(int(order.allocated_amount_minor) for order in allocated_orders)
    if subscribed_principal <= 0:
        raise OriginatorClaimsValidationError(
            "A funding round without subscriptions must be cancelled, not activated."
        )
    if subscribed_principal != int(loan.committed_principal_minor):
        raise OriginatorClaimsValidationError(
            "Allocated subscriptions do not match the loan committed principal."
        )
    sellable_principal = originator_sellable_principal_minor(profile)
    if subscribed_principal > sellable_principal:
        raise OriginatorClaimsValidationError(
            "Subscribed principal exceeds the Loan Originator claim available for sale."
        )
    # Register 04.11 (owner, 10 December 2026): when less than the minimum investment is left,
    # the round counts as fully subscribed and the Loan Originator keeps the rest.
    unsold_rest = sellable_principal - subscribed_principal
    fully_subscribed = unsold_rest == 0 or unsold_rest < int(profile.minimum_investment_minor)
    deadline_passed = command.as_of_date > profile.funding_deadline
    if not fully_subscribed and not deadline_passed:
        raise OriginatorClaimsValidationError(
            "A partially subscribed originator round can close only after its funding deadline."
        )
    if not is_admin_actor(command.actor) and not (
        fully_subscribed and user_can_access_financial_features(command.actor)
    ):
        raise OriginatorClaimsAuthorizationError(
            "Only an admin can close a partially subscribed originator round."
        )

    if _annex_missing(profile):
        raise OriginatorClaimsValidationError(ANNEX_NOT_CONFIRMED_MESSAGE.format(title=loan.title))
    closed_at = now_utc()
    pending_ids: list[str] = []
    for order in pending_orders:
        previous_status = str(order.status)
        order.status = "closed_not_invested"
        order.closed_at = closed_at
        order.closed_by_admin_id = command.actor.pk if is_admin_actor(command.actor) else None
        order.admin_notes = close_reason if is_admin_actor(command.actor) else ""
        order.metadata = {
            **cast(dict[str, Any], order.metadata),
            "closed_reason": "Originator subscription round closed before allocation.",
        }
        order.save(
            update_fields=[
                "status",
                "closed_at",
                "closed_by_admin_id",
                "admin_notes",
                "metadata",
                "updated_at",
            ]
        )
        pending_ids.append(str(order.id))
        _primary_order_event(
            order=order,
            actor=command.actor,
            event_type="closed_not_invested",
            previous_status=previous_status,
            new_status=str(order.status),
            note=close_reason,
            metadata={"reason": "originator_subscription_round_closed"},
        )

    metadata = {
        "loan_id": str(loan.id),
        "as_of_date": command.as_of_date.isoformat(),
        "subscribed_principal_minor": subscribed_principal,
        "sellable_principal_minor": sellable_principal,
        "fully_subscribed": fully_subscribed,
        "unsold_rest_minor": unsold_rest,
        "allocated_order_ids": [str(order.id) for order in allocated_orders],
        "pending_order_ids_closed_not_invested": pending_ids,
        "paused_round_closed_by_admin": paused,
    }
    try:
        with transaction.atomic():
            close = cast(
                OriginatorFundingRoundClose,
                OriginatorFundingRoundClose.objects.create(
                    loan_profile=profile,
                    subscribed_principal_minor=subscribed_principal,
                    allocated_order_count=len(allocated_orders),
                    funding_deadline=profile.funding_deadline,
                    close_reason=close_reason,
                    triggered_by_user_id=command.actor.pk,
                    closed_at=closed_at,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    metadata=metadata,
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_round_close(
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    previous_loan_status = str(loan.status)
    loan.status = "funded"
    loan_update_fields = ["status", "updated_at"]
    if is_admin_actor(command.actor):
        loan.updated_by_admin_id = command.actor.pk
        loan_update_fields.append("updated_by_admin_id")
    loan.save(update_fields=loan_update_fields)
    profile.closed_at = closed_at
    profile.close_reason = close_reason
    profile_update_fields = ["opportunity_status", "closed_at", "close_reason", "updated_at"]
    if retrying_failed_close or paused:
        profile.is_on_hold = False
        profile.hold_reason = ""
        profile.held_at = None
        profile.held_by_admin_id = None
        profile_update_fields.extend(["is_on_hold", "hold_reason", "held_at", "held_by_admin_id"])
    profile.save(update_fields=profile_update_fields)
    _loan_status_event(
        loan=loan,
        actor=command.actor,
        event_type="funding_closed",
        previous_status=previous_loan_status,
        new_status=str(loan.status),
        note=close_reason,
        metadata={**metadata, "originator_funding_round_close_id": str(close.id)},
    )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.FUNDING_ROUND_CLOSED,
        originator=profile.originator,
        loan_id=loan.id,
        note=close_reason,
        metadata={**metadata, "funding_round_close_id": str(close.id)},
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    operations_actor = _operations_admin_actor(command.actor)
    _activate_funded_subscription(
        actor=operations_actor, loan=loan, profile=profile, round_close=close
    )
    if retrying_failed_close:
        admin_ops.resolve_loan_funding_close_failure_task(
            actor=operations_actor,
            loan_id=str(loan.id),
            completion_note=f"Originator funding round closed successfully as {close.id}.",
        )
    if paused:
        admin_ops.resolve_paused_subscription_round_task(
            actor=operations_actor,
            loan_id=str(loan.id),
            completion_note=f"Paused funding round closed by an admin as {close.id}.",
        )
    return close


def _payment_row_evidence(row: Any) -> tuple[Any, ...]:
    return (
        str(row.reference),
        row.value_date,
        str(row.payment_type),
        int(row.principal_minor),
        int(row.interest_minor),
        int(row.penalty_minor),
        int(row.fee_minor),
        int(row.total_minor),
        int(row.resulting_principal_minor),
    )


def _component_pool_minor(
    *,
    component_minor: int,
    investor_principal_minor: int,
    total_principal_minor: int,
    participation_bps: int,
) -> int:
    if component_minor <= 0 or investor_principal_minor <= 0 or participation_bps <= 0:
        return 0
    return int(
        (
            Decimal(component_minor)
            * Decimal(investor_principal_minor)
            * Decimal(participation_bps)
            / Decimal(total_principal_minor)
            / Decimal(10_000)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )


def _subscription_entitlement_flows(
    *,
    profile: OriginatorLoanProfile,
    order_principals: list[int],
    retained_principal_minor: int,
    schedule_rows: list[OriginatorLoanScheduleRow],
) -> list[list[dict[str, Any]]]:
    currency = str(profile.loan.currency_id)
    holding_balances = list(order_principals)
    originator_balance = retained_principal_minor
    flows: list[list[dict[str, Any]]] = [[] for _item in order_principals]
    for row in schedule_rows:
        total_before = sum(holding_balances) + originator_balance
        investor_before = sum(holding_balances)
        if total_before != int(row.opening_principal_minor):
            raise OriginatorClaimsValidationError(
                "Post-boundary schedule opening principal does not match claim ownership."
            )
        interest_pool = _component_pool_minor(
            component_minor=int(row.interest_minor),
            investor_principal_minor=investor_before,
            total_principal_minor=total_before,
            participation_bps=int(profile.investor_interest_participation_bps),
        )
        penalty_pool = _component_pool_minor(
            component_minor=int(row.penalty_minor),
            investor_principal_minor=investor_before,
            total_principal_minor=total_before,
            participation_bps=int(profile.investor_penalty_participation_bps),
        )
        interest_parts = (
            allocate_by_weights(Money(interest_pool, currency), holding_balances)
            if interest_pool and investor_before
            else [Money(0, currency) for _value in holding_balances]
        )
        penalty_parts = (
            allocate_by_weights(Money(penalty_pool, currency), holding_balances)
            if penalty_pool and investor_before
            else [Money(0, currency) for _value in holding_balances]
        )
        principal_parts, _retained_after = _allocate_principal_with_retention(
            holding_principals=holding_balances,
            originator_principal_minor=originator_balance,
            skin_in_the_game_bps=int(profile.loan.skin_in_the_game_bps),
            principal_minor=int(row.principal_minor),
            currency=currency,
        )
        for index, principal_part in enumerate(principal_parts[:-1]):
            principal_minor = principal_part.amount_minor
            interest_minor = interest_parts[index].amount_minor
            penalty_minor = penalty_parts[index].amount_minor
            flows[index].append(
                {
                    "installment_number": int(row.installment_number),
                    "accrual_start_date": row.accrual_start_date.isoformat(),
                    "due_date": row.due_date.isoformat(),
                    "principal_minor": principal_minor,
                    "interest_minor": interest_minor,
                    "penalty_minor": penalty_minor,
                    "total_minor": principal_minor + interest_minor + penalty_minor,
                }
            )
            holding_balances[index] -= principal_minor
        originator_balance -= principal_parts[-1].amount_minor
    if any(holding_balances) or originator_balance:
        raise OriginatorClaimsValidationError(
            "Post-boundary entitlement schedule does not amortize ownership to zero."
        )
    return flows


def _existing_subscription_activation(
    *,
    idempotency_key: str,
    fingerprint: str,
) -> OriginatorSubscriptionActivation | None:
    existing = OriginatorSubscriptionActivation.objects.filter(
        idempotency_key=idempotency_key
    ).first()
    if existing is None:
        return None
    if existing.request_fingerprint != fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different subscription activation."
        )
    return cast(OriginatorSubscriptionActivation, existing)


def activate_originator_subscription(
    command: ActivateOriginatorSubscriptionCommand,
) -> OriginatorSubscriptionActivation:
    _require_admin(command.actor)
    raise OriginatorClaimsValidationError(
        "Subscriptions activate automatically when funding closes. Record the boundary "
        "installment through borrower repayments; it belongs entirely to the Loan Originator."
    )


def _activate_funded_subscription(
    *,
    actor: Model,
    loan: Any,
    profile: OriginatorLoanProfile,
    round_close: OriginatorFundingRoundClose,
    legacy_upgrade: bool = False,
) -> OriginatorSubscriptionActivation:
    """Create holdings and settle escrow inside the funding-close transaction."""
    idempotency_key = f"originator-auto-activate:{round_close.pk}"
    current_import = profile.current_import
    if current_import is None:
        raise OriginatorClaimsValidationError("Current schedule evidence is unavailable.")
    scheduled_boundary_date = cast(date, profile.entitlement_start_date)
    expected_starting_principal = int(profile.activation_outstanding_principal_minor or 0)
    current_principal = int(current_import.current_outstanding_principal_minor)
    future_rows = list(
        current_import.schedule_rows.filter(due_date__gt=current_import.as_of_date).order_by(
            "due_date", "installment_number", "id"
        )
    )
    boundary_row = future_rows[0] if future_rows else None
    accrued_rule = uses_accrued_interest_price(profile)
    if accrued_rule:
        # 18.7: no boundary installment; investors buy the principal at the planned settlement
        # day and receive the next payment.
        if (
            boundary_row is None
            or boundary_row.due_date != profile.price_next_due_date
            or int(boundary_row.opening_principal_minor) != current_principal
            or current_principal != expected_starting_principal
        ):
            raise OriginatorClaimsValidationError(
                "The published schedule no longer reconciles to the offered principal."
            )
    elif (
        boundary_row is None
        or boundary_row.due_date != scheduled_boundary_date
        or int(boundary_row.opening_principal_minor) != current_principal
        or int(boundary_row.closing_principal_minor) != expected_starting_principal
        or current_principal - int(boundary_row.principal_minor) != expected_starting_principal
    ):
        raise OriginatorClaimsValidationError(
            "The published boundary schedule no longer reconciles to the offered principal."
        )
    fingerprint = _request_fingerprint(
        {
            "funding_round_close_id": str(round_close.pk),
            "loan_import_id": str(current_import.pk),
            "schedule_revision": int(profile.schedule_revision),
            "activation_mode": "funding_close",
        }
    )
    existing = _existing_subscription_activation(
        idempotency_key=idempotency_key, fingerprint=fingerprint
    )
    if existing is not None:
        return existing
    if _annex_missing(profile):
        raise OriginatorClaimsValidationError(ANNEX_NOT_CONFIRMED_MESSAGE.format(title=loan.title))
    notes = "Investment activated automatically at funding close."
    allocated_orders, pending_orders = _subscription_orders_for_update(str(loan.id))
    if pending_orders:
        raise OriginatorClaimsValidationError(
            "Pending orders must be closed before activating the subscription."
        )
    assigned_principal = sum(int(order.allocated_amount_minor) for order in allocated_orders)
    if assigned_principal != int(round_close.subscribed_principal_minor):
        raise OriginatorClaimsValidationError(
            "Allocated subscriptions do not match funding-round close evidence."
        )
    if assigned_principal != int(loan.committed_principal_minor):
        raise OriginatorClaimsValidationError(
            "Allocated subscriptions do not match loan committed principal."
        )
    retained_principal = expected_starting_principal - assigned_principal
    if retained_principal < originator_retained_principal_minor(profile):
        raise OriginatorClaimsValidationError(
            "Activation would breach the Loan Originator skin-in-the-game floor."
        )

    revision = int(profile.schedule_revision)
    loan_import = current_import
    schedule_rows = list(
        loan_import.schedule_rows.filter(
            due_date__gt=cast(date, profile.entitlement_start_date)
        ).order_by("installment_number", "id")
    )
    if sum(int(row.principal_minor) for row in schedule_rows) != expected_starting_principal:
        raise OriginatorClaimsValidationError(
            "Post-boundary schedule principal does not match activation principal."
        )
    order_principals = [int(order.allocated_amount_minor) for order in allocated_orders]
    # 18.7: the accrued interest of the rights each investor buys (0 under the boundary rule).
    order_accrued = [
        accrued_interest_for_principal(profile, principal) for principal in order_principals
    ]
    entitlement_flows = _subscription_entitlement_flows(
        profile=profile,
        order_principals=order_principals,
        retained_principal_minor=retained_principal,
        schedule_rows=schedule_rows,
    )
    activated_at = now_utc()
    entitlement_start_at = datetime.combine(
        scheduled_boundary_date,
        time.min,
        tzinfo=business_timezone(),
    ).astimezone(UTC)
    activation_id = _operation_uuid("originator-subscription-activation", idempotency_key)
    ledger = import_module("backend.apps.ledger.services")
    try:
        ledger_result = ledger.activate_originator_subscription_ledger(
            ledger.ActivateOriginatorSubscriptionLedgerCommand(
                actor=actor,
                activation_id=str(activation_id),
                loan_id=str(loan.id),
                originator_id=str(profile.originator_id),
                currency=str(loan.currency_id),
                assigned_principal_minor=assigned_principal,
                accrued_interest_minor=sum(order_accrued),
                source_type="originator_subscription_activation",
                source_id=str(activation_id),
                idempotency_key=f"originator-activation-ledger:{idempotency_key}",
                as_of=activated_at,
                metadata={"funding_round_close_id": str(round_close.id)},
            )
        )
    except ledger.LedgerError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc

    holdings = import_module("backend.apps.holdings.services")
    purchases: list[OriginatorClaimPurchase] = []
    holding_ids: list[str] = []
    rows_by_number = {int(row.installment_number): row for row in schedule_rows}
    for order, flows, accrued_minor in zip(
        allocated_orders, entitlement_flows, order_accrued, strict=True
    ):
        price_minor = int(order.allocated_amount_minor) + accrued_minor
        if order.document_acceptance_id is None:
            raise OriginatorClaimsValidationError(
                "Every activated subscription must retain its document acceptance evidence."
            )
        quote_id = _operation_uuid("originator-subscription-quote", str(order.id))
        purchase_id = _operation_uuid("originator-subscription-purchase", str(order.id))
        share_ppm = min(
            1_000_000,
            max(
                1,
                int(
                    (
                        Decimal(order.allocated_amount_minor)
                        * Decimal(1_000_000)
                        / Decimal(expected_starting_principal)
                    ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                ),
            ),
        )
        quote = OriginatorClaimQuote.objects.create(
            id=quote_id,
            loan_profile=profile,
            investor_user_id=order.investor_user_id,
            currency=loan.currency,
            requested_cash_minor=price_minor,
            executable_cash_minor=price_minor,
            assigned_principal_minor=order.allocated_amount_minor,
            outstanding_principal_at_pricing_minor=expected_starting_principal,
            share_ppm=share_ppm,
            target_yield_bps=profile.target_yield_bps,
            premium_discount_minor=0,
            platform_fee_minor=0,
            originator_payable_minor=price_minor,
            rounding_remainder_minor=0,
            schedule_revision=revision,
            entitlement_start_at=entitlement_start_at,
            expires_at=activated_at,
            cash_flows=flows,
            calculation_fingerprint=_request_fingerprint(
                {
                    "order_id": str(order.id),
                    "activation_id": str(activation_id),
                    "cash_flows": flows,
                }
            ),
        )
        try:
            holding = holdings.create_originator_claim_holding(
                holdings.CreateOriginatorClaimHoldingCommand(
                    actor=actor,
                    investor_user_id=str(order.investor_user_id),
                    loan_id=str(loan.id),
                    purchase_id=str(purchase_id),
                    principal_minor=order.allocated_amount_minor,
                    current_loan_principal_minor=current_principal,
                    currency=str(loan.currency_id),
                    assignment_effective_at=activated_at,
                    economic_entitlement_start_at=entitlement_start_at,
                    idempotency_key=f"originator-activation-holding:{order.id}",
                    loan_share_ppm=share_ppm,
                    metadata={
                        "originator_subscription_activation_id": str(activation_id),
                        "primary_order_id": str(order.id),
                        "distribution_model": profile.distribution_model,
                    },
                )
            )
        except holdings.HoldingsError as exc:
            raise OriginatorClaimsValidationError(str(exc)) from exc
        purchase = OriginatorClaimPurchase.objects.create(
            id=purchase_id,
            loan_profile=profile,
            quote=quote,
            investor_user_id=order.investor_user_id,
            currency=loan.currency,
            cash_consideration_minor=price_minor,
            assigned_principal_minor=order.allocated_amount_minor,
            outstanding_principal_at_pricing_minor=expected_starting_principal,
            share_ppm=share_ppm,
            target_yield_bps=profile.target_yield_bps,
            premium_discount_minor=0,
            platform_fee_minor=0,
            originator_payable_minor=price_minor,
            schedule_revision=revision,
            entitlement_start_at=entitlement_start_at,
            document_acceptance=order.document_acceptance,
            journal_entry=ledger_result.journal_entry,
            holding=holding,
            lot_allocations=list(cast(list[dict[str, Any]], order.lot_allocations)),
            purchased_at=activated_at,
            idempotency_key=f"originator-activation-purchase:{order.id}",
            request_fingerprint=_request_fingerprint(
                {
                    "order_id": str(order.id),
                    "activation_id": str(activation_id),
                    "holding_id": str(holding.id),
                }
            ),
        )
        OriginatorClaimEntitlement.objects.bulk_create(
            [
                OriginatorClaimEntitlement(
                    purchase=purchase,
                    schedule_row=rows_by_number[int(flow["installment_number"])],
                    accrual_start_date=date.fromisoformat(str(flow["accrual_start_date"])),
                    due_date=date.fromisoformat(str(flow["due_date"])),
                    expected_principal_minor=int(flow["principal_minor"]),
                    expected_interest_minor=int(flow["interest_minor"]),
                    expected_penalty_minor=int(flow["penalty_minor"]),
                    expected_total_minor=int(flow["total_minor"]),
                )
                for flow in flows
            ]
        )
        previous_status = str(order.status)
        order.status = "closed_invested"
        order.closed_at = activated_at
        order.closed_by_admin_id = actor.pk
        order.admin_notes = notes
        order.metadata = {
            **cast(dict[str, Any], order.metadata),
            "originator_subscription_activation_id": str(activation_id),
            "originator_claim_purchase_id": str(purchase.id),
            "holding_id": str(holding.id),
        }
        order.save(
            update_fields=[
                "status",
                "closed_at",
                "closed_by_admin_id",
                "admin_notes",
                "metadata",
                "updated_at",
            ]
        )
        _primary_order_event(
            order=order,
            actor=actor,
            event_type="closed_invested",
            previous_status=previous_status,
            new_status=str(order.status),
            note=notes,
            metadata={
                "originator_subscription_activation_id": str(activation_id),
                "purchase_id": str(purchase.id),
                "holding_id": str(holding.id),
            },
        )
        purchases.append(purchase)
        holding_ids.append(str(holding.id))

    profile.current_import = loan_import
    profile.schedule_revision = revision
    profile.current_outstanding_principal_minor = current_principal
    profile.unsold_principal_minor = current_principal - assigned_principal
    profile.opportunity_status = OriginatorOpportunityStatus.ACTIVE
    profile.save(
        update_fields=[
            "current_import",
            "schedule_revision",
            "current_outstanding_principal_minor",
            "unsold_principal_minor",
            "opportunity_status",
            "updated_at",
        ]
    )
    previous_loan_status = str(loan.status)
    loan.status = "active"
    loan.schedule_version = revision
    loan.total_scheduled_principal_minor = sum(
        int(row.principal_minor) for row in loan_import.schedule_rows.all()
    )
    loan.total_scheduled_interest_minor = sum(
        int(row.interest_minor) for row in loan_import.schedule_rows.all()
    )
    loan.updated_by_admin_id = actor.pk
    loan.save(
        update_fields=[
            "status",
            "schedule_version",
            "total_scheduled_principal_minor",
            "total_scheduled_interest_minor",
            "updated_by_admin_id",
            "updated_at",
        ]
    )
    activation_metadata = {
        "loan_id": str(loan.id),
        "funding_round_close_id": str(round_close.id),
        "activation_mode": "funding_close",
        "legacy_upgrade": legacy_upgrade,
        "triggered_by_user_id": str(round_close.triggered_by_user_id),
        "boundary_installment": (
            None
            if accrued_rule
            else {
                "installment_number": int(boundary_row.installment_number),
                "due_date": scheduled_boundary_date.isoformat(),
                "principal_minor": int(boundary_row.principal_minor),
                "interest_minor": int(boundary_row.interest_minor),
                "penalty_minor": int(boundary_row.penalty_minor),
                "fee_minor": int(boundary_row.fee_minor),
            }
        ),
        "pricing_rule": str(profile.pricing_rule),
        "price_reference_date": (
            profile.price_reference_date.isoformat() if profile.price_reference_date else None
        ),
        "accrued_interest_minor": sum(order_accrued),
        "post_boundary_principal_minor": expected_starting_principal,
        "scheduled_entitlement_start_date": scheduled_boundary_date.isoformat(),
        "starting_outstanding_principal_minor": current_principal,
        "assigned_principal_minor": assigned_principal,
        "originator_retained_principal_minor": current_principal - assigned_principal,
        "purchase_ids": [str(purchase.id) for purchase in purchases],
        "holding_ids": holding_ids,
        "loan_import_id": str(loan_import.id),
        "activation_journal_entry_id": str(ledger_result.journal_entry.id),
    }
    try:
        with transaction.atomic():
            activation = cast(
                OriginatorSubscriptionActivation,
                OriginatorSubscriptionActivation.objects.create(
                    id=activation_id,
                    loan_profile=profile,
                    funding_round_close=round_close,
                    boundary_payment_reference="",
                    boundary_payment_date=None,
                    starting_outstanding_principal_minor=current_principal,
                    assigned_principal_minor=assigned_principal,
                    originator_retained_principal_minor=current_principal - assigned_principal,
                    activation_journal_entry=ledger_result.journal_entry,
                    activated_by_admin_id=actor.pk,
                    activated_at=activated_at,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    metadata=activation_metadata,
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_subscription_activation(
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    _loan_status_event(
        loan=loan,
        actor=actor,
        event_type="originator_subscription_activated",
        previous_status=previous_loan_status,
        new_status=str(loan.status),
        note=notes,
        metadata=activation_metadata,
    )
    _record_event(
        actor=actor,
        event_type=OriginatorClaimEventType.SUBSCRIPTION_ACTIVATED,
        originator=profile.originator,
        loan_id=loan.id,
        note=notes,
        metadata={**activation_metadata, "activation_id": str(activation.id)},
    )
    import_module(
        "backend.apps.admin_ops.services"
    ).resolve_originator_subscription_activation_task(
        actor=actor,
        loan_id=str(loan.id),
        completion_note=f"Subscription activated as {activation.id}.",
    )
    for order in allocated_orders:
        _enqueue_investor_email(
            investor_user_id=str(order.investor_user_id),
            topic="email.originator_subscription_activated",
            subject=f"BANXUM investment activated: {loan.title}",
            body_text=(
                "Your "
                f"{format_amount_minor(int(order.allocated_amount_minor), str(loan.currency_id))} "
                f"subscription in {loan.title} is now active. Your entitlement begins after "
                "the boundary installment dated "
                f"{cast(date, profile.entitlement_start_date).isoformat()}."
            ),
            template_key="originator_subscription.activated.v1",
            idempotency_key=f"originator-activation-email:{activation.id}:{order.investor_user_id}",
            metadata={
                "loan_id": str(loan.id),
                "activation_id": str(activation.id),
                "order_id": str(order.id),
            },
        )
    return activation


@transaction.atomic
def upgrade_closed_originator_subscription(
    *, actor: Model, loan_id: str
) -> OriginatorSubscriptionActivation:
    """Upgrade an old closed reservation without inventing a borrower payment."""
    _require_admin(actor)
    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().get(pk=loan_id)
    profile = _locked_profile_for_loan(loan_id, "originator", "current_import")
    existing = OriginatorSubscriptionActivation.objects.filter(loan_profile=profile).first()
    if existing is not None:
        return cast(OriginatorSubscriptionActivation, existing)
    if (
        not _is_par_subscription(profile)
        or loan.status != "funded"
        or profile.opportunity_status != OriginatorOpportunityStatus.AWAITING_ACTIVATION
    ):
        raise OriginatorClaimsValidationError("This is not a legacy closed subscription.")
    if profile.is_on_hold:
        raise OriginatorClaimsValidationError(
            "Resolve the explicit hold or cancel/refund before upgrading this subscription."
        )
    round_close = OriginatorFundingRoundClose.objects.get(loan_profile=profile)
    return _activate_funded_subscription(
        actor=actor, loan=loan, profile=profile, round_close=round_close, legacy_upgrade=True
    )


@transaction.atomic
def _escalate_legacy_subscription_upgrade(
    *,
    actor: Model,
    profile_id: str,
    as_of_date: date,
    failure_reason: str,
) -> dict[str, str] | None:
    profile = (
        OriginatorLoanProfile.objects.select_for_update(of=("self",))
        .select_related("loan", "originator")
        .filter(id=profile_id)
        .first()
    )
    if profile is None or not _is_par_subscription(profile):
        return None
    entitlement_start_date = profile.entitlement_start_date
    if (
        profile.opportunity_status != OriginatorOpportunityStatus.AWAITING_ACTIVATION
        or str(profile.loan.status) != "funded"
        or entitlement_start_date is None
        or OriginatorSubscriptionActivation.objects.filter(loan_profile=profile).exists()
        or OriginatorSubscriptionCancellation.objects.filter(loan_profile=profile).exists()
    ):
        return None

    event_exists = OriginatorClaimEvent.objects.filter(
        event_type=OriginatorClaimEventType.SUBSCRIPTION_ACTIVATION_OVERDUE,
        loan_id=profile.loan_id,
    ).exists()
    admin_ops = import_module("backend.apps.admin_ops.services")
    round_close = OriginatorFundingRoundClose.objects.filter(loan_profile=profile).first()
    admin_ops.ensure_originator_subscription_activation_task(
        admin_ops.EnsureOriginatorActivationTaskCommand(
            requested_by=actor,
            loan_id=str(profile.loan_id),
            loan_title=profile.loan.title,
            originator_name=profile.originator.public_name,
            currency=profile.loan.currency_id,
            subscribed_principal_minor=profile.loan.committed_principal_minor,
            funding_round_close_id=str(round_close.pk) if round_close else "missing",
            entitlement_start_date=entitlement_start_date,
        )
    )
    task_result = admin_ops.escalate_originator_subscription_activation_task(
        actor=actor,
        loan_id=str(profile.loan_id),
        entitlement_start_date=entitlement_start_date,
        failure_reason=failure_reason,
    )
    if event_exists:
        return None

    metadata = {
        "loan_id": str(profile.loan_id),
        "entitlement_start_date": entitlement_start_date.isoformat(),
        "as_of_date": as_of_date.isoformat(),
        "admin_task_id": str(task_result.task.id),
        "failure_reason": failure_reason,
    }
    _record_event(
        actor=actor,
        event_type=OriginatorClaimEventType.SUBSCRIPTION_ACTIVATION_OVERDUE,
        originator=profile.originator,
        loan_id=profile.loan_id,
        note="The legacy subscription could not be upgraded automatically.",
        metadata=metadata,
    )
    _enqueue_operations_email(
        topic="email.originator_subscription_activation_overdue",
        subject=f"URGENT: BANXUM legacy LO subscription repair: {profile.loan.title}",
        body_text=(
            f"Automatic upgrade failed for {profile.loan.title} ({profile.loan_id}). "
            f"Reason: {failure_reason}. Investor subscriptions remain reserved. "
            "Resolve the explicit hold or source inconsistency, then rerun the lifecycle scan. "
            "Do not invent a boundary payment. Cancel and refund if evidence cannot reconcile."
        ),
        template_key="originator_subscription.activation_overdue.v1",
        idempotency_key=f"originator-activation-overdue:{profile.id}:{entitlement_start_date}",
        metadata=metadata,
    )
    return {"loan_id": str(profile.loan_id), "reason": "legacy_upgrade_failed"}


def _existing_subscription_cancellation(
    *,
    idempotency_key: str,
    fingerprint: str,
) -> OriginatorSubscriptionCancellation | None:
    existing = OriginatorSubscriptionCancellation.objects.filter(
        idempotency_key=idempotency_key
    ).first()
    if existing is None:
        return None
    if existing.request_fingerprint != fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different subscription cancellation."
        )
    return cast(OriginatorSubscriptionCancellation, existing)


@transaction.atomic
def cancel_originator_subscription(
    command: CancelOriginatorSubscriptionCommand,
) -> OriginatorSubscriptionCancellation:
    _require_admin(command.actor)
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    reason = _required(command.reason, "Cancellation reason")
    investor_message = _required(command.investor_message, "Investor message")
    fingerprint = _request_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "reason": reason,
            "investor_message": investor_message,
            "idempotency_key": idempotency_key,
            "offer_failed": bool(command.offer_failed),
        }
    )
    existing = _existing_subscription_cancellation(
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().filter(id=command.loan_id).first()
    if loan is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    profile = _locked_profile_for_loan(command.loan_id, "originator")
    existing = _existing_subscription_cancellation(
        idempotency_key=idempotency_key,
        fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    if not _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "Legacy originator opportunities do not use subscription cancellation."
        )
    if profile.opportunity_status not in {
        OriginatorOpportunityStatus.OPEN,
        OriginatorOpportunityStatus.AWAITING_ACTIVATION,
    } or loan.status not in {"published", "funded", "funding_close_failed"}:
        raise OriginatorClaimsValidationError("Originator subscription cannot be cancelled now.")
    if OriginatorSubscriptionActivation.objects.filter(loan_profile=profile).exists():
        raise OriginatorClaimsValidationError("Activated subscriptions cannot be cancelled.")
    paused = _has_explicit_subscription_hold(profile, str(loan.status))
    if (
        not command.offer_failed
        and profile.opportunity_status == OriginatorOpportunityStatus.OPEN
        and int(loan.committed_principal_minor) > 0
        and not paused
        and (
            loan.status == "funding_close_failed"
            or profile.funding_deadline is None
            or profile.funding_deadline < business_date(now_utc())
        )
    ):
        # A paused round is the exception: an admin paused it to investigate, so an
        # admin may also cancel and refund it after its deadline.
        raise OriginatorClaimsValidationError(
            "The published subscription condition is met. Funding must resolve automatically; "
            "an admin cannot replace that result with cancellation."
        )
    allocated_orders, pending_orders = _subscription_orders_for_update(str(loan.id))
    marketplace = import_module("backend.apps.marketplace_primary.services")
    released_principal = 0
    released_ids: list[str] = []
    investor_ids: set[str] = set()
    for order in allocated_orders:
        investor_ids.add(str(order.investor_user_id))
        try:
            released = marketplace.release_primary_order_balance(
                marketplace.ReleasePrimaryInvestmentOrderCommand(
                    actor=command.actor,
                    order_id=str(order.id),
                    reason=reason,
                    idempotency_key=f"originator-subscription-cancel:{idempotency_key}:{order.id}",
                ),
                funding_resolution=True,
            )
        except marketplace.MarketplacePrimaryError as exc:
            raise OriginatorClaimsValidationError(str(exc)) from exc
        released_principal += int(released.allocated_amount_minor)
        released_ids.append(str(released.id))
    closed_pending_ids: list[str] = []
    cancelled_at = now_utc()
    for order in pending_orders:
        investor_ids.add(str(order.investor_user_id))
        previous_status = str(order.status)
        order.status = "closed_not_invested"
        order.closed_at = cancelled_at
        order.closed_by_admin_id = command.actor.pk
        order.admin_notes = reason
        order.metadata = {
            **cast(dict[str, Any], order.metadata),
            "closed_reason": "Originator subscription cancelled before activation.",
        }
        order.save(
            update_fields=[
                "status",
                "closed_at",
                "closed_by_admin_id",
                "admin_notes",
                "metadata",
                "updated_at",
            ]
        )
        closed_pending_ids.append(str(order.id))
        _primary_order_event(
            order=order,
            actor=command.actor,
            event_type="closed_not_invested",
            previous_status=previous_status,
            new_status=str(order.status),
            note=reason,
            metadata={"reason": "originator_subscription_cancelled"},
        )
    loan.refresh_from_db()
    if int(loan.committed_principal_minor) != 0:
        raise OriginatorClaimsValidationError(
            "Originator subscription committed principal must be zero after cancellation."
        )
    cancellation_metadata = {
        **({"failure_evidence": command.failure_evidence} if command.failure_evidence else {}),
        "loan_id": str(loan.id),
        "released_principal_minor": released_principal,
        "released_order_ids": released_ids,
        "closed_not_invested_order_ids": closed_pending_ids,
        "investor_message": investor_message,
        "previous_hold": {
            "is_on_hold": bool(profile.is_on_hold),
            "reason": str(profile.hold_reason),
            "held_at": profile.held_at.isoformat() if profile.held_at else None,
            "held_by_admin_id": (
                str(profile.held_by_admin_id) if profile.held_by_admin_id else None
            ),
        },
    }
    try:
        with transaction.atomic():
            cancellation = cast(
                OriginatorSubscriptionCancellation,
                OriginatorSubscriptionCancellation.objects.create(
                    loan_profile=profile,
                    released_principal_minor=released_principal,
                    released_order_count=len(released_ids),
                    closed_not_invested_order_count=len(closed_pending_ids),
                    reason=reason,
                    cancelled_by_admin_id=command.actor.pk,
                    cancelled_at=cancelled_at,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    metadata=cancellation_metadata,
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_subscription_cancellation(
            idempotency_key=idempotency_key,
            fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    previous_loan_status = str(loan.status)
    loan.status = "cancelled"
    loan.updated_by_admin_id = command.actor.pk
    loan.save(update_fields=["status", "updated_by_admin_id", "updated_at"])
    profile.opportunity_status = OriginatorOpportunityStatus.CANCELLED
    profile.closed_at = cancelled_at
    profile.close_reason = reason[:128]
    profile.is_on_hold = False
    profile.hold_reason = ""
    profile.held_at = None
    profile.held_by_admin_id = None
    profile.save(
        update_fields=[
            "opportunity_status",
            "closed_at",
            "close_reason",
            "is_on_hold",
            "hold_reason",
            "held_at",
            "held_by_admin_id",
            "updated_at",
        ]
    )
    _loan_status_event(
        loan=loan,
        actor=command.actor,
        event_type="funding_cancelled",
        previous_status=previous_loan_status,
        new_status=str(loan.status),
        note=reason,
        metadata={**cancellation_metadata, "cancellation_id": str(cancellation.id)},
    )
    _record_event(
        actor=command.actor,
        event_type=(
            OriginatorClaimEventType.OFFER_FAILED
            if command.offer_failed
            else OriginatorClaimEventType.SUBSCRIPTION_CANCELLED
        ),
        originator=profile.originator,
        loan_id=loan.id,
        note=reason,
        metadata={**cancellation_metadata, "cancellation_id": str(cancellation.id)},
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    admin_ops.resolve_originator_subscription_activation_task(
        actor=command.actor,
        loan_id=str(loan.id),
        completion_note=f"Subscription cancelled and reservations released as {cancellation.id}.",
    )
    admin_ops.resolve_loan_funding_close_failure_task(
        actor=command.actor,
        loan_id=str(loan.id),
        completion_note=(
            f"Failed funding round cancelled and reservations released as {cancellation.id}."
        ),
    )
    admin_ops.resolve_paused_subscription_round_task(
        actor=command.actor,
        loan_id=str(loan.id),
        completion_note=(
            f"Funding round cancelled and reservations released as {cancellation.id}."
        ),
    )
    for investor_id in investor_ids:
        _enqueue_investor_email(
            investor_user_id=investor_id,
            topic="email.originator_subscription_cancelled",
            subject=f"BANXUM subscription cancelled: {loan.title}",
            body_text=investor_message,
            template_key="originator_subscription.cancelled.v1",
            idempotency_key=f"originator-cancel-email:{cancellation.id}:{investor_id}",
            metadata={"loan_id": str(loan.id), "cancellation_id": str(cancellation.id)},
        )
    return cancellation


OFFER_FAILED_PAYMENT = "payment"
OFFER_FAILED_DUE_DATE = "due_date"


def fail_originator_offer_if_needed(
    *,
    actor: Model,
    loan_id: str,
    cause: str,
    as_of_date: date,
    evidence: dict[str, Any] | None = None,
) -> OriginatorSubscriptionCancellation | None:
    """18.7 (F04): a borrower payment on the claim or a due date before the settlement fails
    an offer priced with accrued interest. Every participation is cancelled, the reserved money
    goes back to the available balances and the offer never reopens."""
    profile = OriginatorLoanProfile.objects.select_related("loan").filter(loan_id=loan_id).first()
    if profile is None or not uses_accrued_interest_price(profile):
        return None
    if profile.opportunity_status not in {
        OriginatorOpportunityStatus.OPEN,
        OriginatorOpportunityStatus.AWAITING_ACTIVATION,
    }:
        return None
    if OriginatorSubscriptionActivation.objects.filter(loan_profile=profile).exists():
        return None
    if str(profile.loan.status) not in {"published", "funded", "funding_close_failed"}:
        return None
    if cause == OFFER_FAILED_PAYMENT and not evidence:
        # Audit step 6 (D3): a payment that fails an offer is recorded with its bank evidence.
        raise OriginatorClaimsValidationError(
            "Record the payment's reference, value date, amount and evidence reference."
        )
    if cause == OFFER_FAILED_PAYMENT:
        reason = "Offer failed: the borrower paid on the claim before the settlement."
    else:
        reason = (
            f"Offer failed: an installment fell due on {profile.price_next_due_date} "
            "before the settlement."
        )
    message = (
        f"The offer for {profile.loan.title} could not continue: "
        + (
            "the borrower made a payment on the claim before the settlement"
            if cause == OFFER_FAILED_PAYMENT
            else "an installment fell due before the settlement"
        )
        + ". Your participation is cancelled and the reserved money is available in your "
        "Banxum balance again."
    )
    return cancel_originator_subscription(
        CancelOriginatorSubscriptionCommand(
            actor=actor,
            loan_id=str(loan_id),
            reason=reason,
            investor_message=message,
            idempotency_key=f"originator-offer-failed:{loan_id}",
            offer_failed=True,
            failure_evidence=evidence,
        )
    )


def _check_accrued_offer_can_publish(
    profile: OriginatorLoanProfile, *, publication_date: date
) -> None:
    """18.7 scheduling: the offer sits between two due dates and nothing is unpaid."""
    try:
        day_count.require_convention(str(profile.interest_convention))
    except day_count.DayCountError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    if (
        profile.price_reference_date is None
        or profile.price_next_due_date is None
        or profile.price_accrual_start_date is None
        or profile.funding_deadline is None
    ):
        raise OriginatorClaimsValidationError("The price of this offer is not set.")
    planned = planned_settlement_date(
        currency=str(profile.loan.currency_id), funding_deadline=profile.funding_deadline
    )
    if planned != profile.price_reference_date:
        raise OriginatorClaimsValidationError(
            "The settlement calendar changed the planned settlement day; import the offer again."
        )
    if planned >= profile.price_next_due_date:
        raise OriginatorClaimsValidationError(
            f"The planned settlement day ({planned.isoformat()}) must be before the next due "
            f"date ({profile.price_next_due_date.isoformat()})."
        )
    if originator_installment_due_unpaid(profile, as_of_date=publication_date):
        raise OriginatorClaimsValidationError(
            "An installment of the claim is due and unpaid; an offer cannot be published."
        )
    _price_period_row(profile)


def _check_creditor_mode(check: Any) -> None:
    """18.9: run a Swiss creditor mode check; a violation is a validation error."""
    regimes = import_module("backend.apps.marketplace_primary.creditor_regime")
    try:
        check(regimes)
    except regimes.CreditorRegimeViolation as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


def _accrued_offer_due_date_reached(profile: OriginatorLoanProfile, as_of_date: date) -> bool:
    return (
        uses_accrued_interest_price(profile)
        and profile.price_next_due_date is not None
        and as_of_date >= profile.price_next_due_date
    )


@transaction.atomic
def place_originator_loan_on_hold(command: HoldOriginatorLoanCommand) -> OriginatorLoanProfile:
    _require_admin(command.actor)
    reason = _required(command.reason, "Hold reason")
    profile = _locked_profile_for_loan(
        command.loan_id,
        "loan",
        "originator",
    )
    if profile.is_on_hold:
        return profile
    now = now_utc()
    profile.is_on_hold = True
    profile.hold_reason = reason
    profile.held_at = now
    profile.held_by_admin_id = command.actor.pk
    update_fields = [
        "is_on_hold",
        "hold_reason",
        "held_at",
        "held_by_admin_id",
        "updated_at",
    ]
    is_subscription = _is_par_subscription(profile)
    if profile.opportunity_status == OriginatorOpportunityStatus.OPEN and not is_subscription:
        profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
        profile.closed_at = now
        profile.close_reason = "administrative_hold"
        update_fields.extend(["opportunity_status", "closed_at", "close_reason"])
    profile.save(update_fields=update_fields)
    _record_event(
        actor=command.actor,
        event_type=(
            OriginatorClaimEventType.OPPORTUNITY_HELD
            if is_subscription
            else OriginatorClaimEventType.OPPORTUNITY_CLOSED
        ),
        originator=profile.originator,
        loan_id=profile.loan_id,
        note=reason,
        metadata={"close_reason": "administrative_hold"},
    )
    return profile


@transaction.atomic
def resume_originator_subscription(
    command: ResumeOriginatorSubscriptionCommand,
) -> OriginatorLoanProfile:
    """Lift an admin pause from an open subscription round.

    Before the funding deadline the round is public again. After the deadline the
    round resolves at its published outcome (close, or cancel when empty) on the
    next daily run, or at once when an admin closes it.
    """

    _require_admin(command.actor)
    reason = _required(command.reason, "Resume reason")
    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().filter(id=command.loan_id).first()
    if loan is None:
        raise OriginatorClaimsValidationError("Originator claim loan does not exist.")
    profile = _locked_profile_for_loan(command.loan_id, "originator")
    if not _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "Legacy originator opportunities do not use subscription rounds."
        )
    if profile.opportunity_status != OriginatorOpportunityStatus.OPEN or str(loan.status) not in {
        "published",
        "funding_close_failed",
    }:
        raise OriginatorClaimsValidationError("Only an open subscription round can be resumed.")
    if not _has_explicit_subscription_hold(profile, str(loan.status)):
        raise OriginatorClaimsValidationError("This subscription round is not paused.")
    previous_hold = {
        "reason": str(profile.hold_reason),
        "held_at": profile.held_at.isoformat() if profile.held_at else None,
        "held_by_admin_id": str(profile.held_by_admin_id) if profile.held_by_admin_id else None,
    }
    profile.is_on_hold = False
    profile.hold_reason = ""
    profile.held_at = None
    profile.held_by_admin_id = None
    profile.save(
        update_fields=["is_on_hold", "hold_reason", "held_at", "held_by_admin_id", "updated_at"]
    )
    today = business_date(now_utc())
    deadline_passed = profile.funding_deadline is None or today > profile.funding_deadline
    metadata = {
        "loan_id": str(loan.id),
        "previous_hold": previous_hold,
        "loan_status": str(loan.status),
        "funding_deadline": (
            profile.funding_deadline.isoformat() if profile.funding_deadline else None
        ),
        "funding_deadline_passed": deadline_passed,
        "reserved_principal_minor": int(loan.committed_principal_minor),
    }
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.OPPORTUNITY_RESUMED,
        originator=profile.originator,
        loan_id=loan.id,
        note=reason,
        metadata=metadata,
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    admin_ops.resolve_paused_subscription_round_task(
        actor=command.actor,
        loan_id=str(loan.id),
        completion_note=(
            "Subscription resumed. The round resolves at its published result on the next "
            "daily run."
            if deadline_passed
            else "Subscription resumed before its funding deadline."
        ),
    )
    return profile


def list_loan_originators(*, actor: Model, query: str = "") -> Any:
    _require_admin(actor)
    queryset = LoanOriginator.objects.all()
    cleaned = query.strip()
    if cleaned:
        from django.db.models import Q

        queryset = queryset.filter(
            Q(legal_name__icontains=cleaned)
            | Q(public_name__icontains=cleaned)
            | Q(registration_number__icontains=cleaned)
        )
    return queryset


def _public_borrower_snapshot(profile: OriginatorLoanProfile) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "legal_name": (
            profile.borrower_legal_name
            if profile.borrower_legal_name_public
            else profile.borrower_display_name
        ),
        "display_name": profile.borrower_display_name,
    }
    optional = {
        "year_founded": profile.borrower_year_founded,
        "entity_type": profile.borrower_entity_type,
        "country": profile.borrower_country,
        "city": profile.borrower_city,
        "employees": profile.borrower_employees,
        "employees_year": profile.borrower_employees_year,
        "industry_activity": profile.industry_activity,
        "financials_currency": profile.financials_currency,
        "assets_minor": profile.assets_minor,
        "liabilities_minor": profile.liabilities_minor,
        "revenue_last_year_minor": profile.revenue_last_year_minor,
        "profit_last_year_minor": profile.profit_last_year_minor,
    }
    for key, value in optional.items():
        if value not in {"", None}:
            payload[key] = value
    if profile.business_classification_public and profile.business_classification:
        payload["business_classification"] = profile.business_classification
    if profile.registered_address_public and profile.registered_address:
        payload["registered_address"] = profile.registered_address
    if profile.contact_info_public and profile.contact_info:
        payload["contact_info"] = profile.contact_info
    return payload


def _originator_schedule_payload(profile: OriginatorLoanProfile) -> list[dict[str, Any]]:
    loan_import = profile.current_import
    if loan_import is None:
        return []
    return [
        {
            "installment_number": int(row.installment_number),
            "accrual_start_date": row.accrual_start_date,
            "due_date": row.due_date,
            "opening_principal_minor": int(row.opening_principal_minor),
            "principal_minor": int(row.principal_minor),
            "interest_minor": int(row.interest_minor),
            "penalty_minor": int(row.penalty_minor),
            "fee_minor": int(row.fee_minor),
            "total_minor": int(row.total_minor),
            "outstanding_after_minor": int(row.closing_principal_minor),
        }
        for row in loan_import.schedule_rows.order_by("installment_number", "id")
    ]


def _originator_payment_history_payload(
    profile: OriginatorLoanProfile,
) -> list[dict[str, Any]]:
    loan_import = profile.current_import
    if loan_import is None:
        return []
    return [
        {
            "reference": row.reference,
            "value_date": row.value_date,
            "payment_type": row.payment_type,
            "principal_minor": int(row.principal_minor),
            "interest_minor": int(row.interest_minor),
            "penalty_minor": int(row.penalty_minor),
            "fee_minor": int(row.fee_minor),
            "total_minor": int(row.total_minor),
            "resulting_principal_minor": int(row.resulting_principal_minor),
        }
        for row in loan_import.payment_rows.order_by("value_date", "reference", "id")
    ]


def originator_loan_ids_with_due_unpaid_installment(
    *, loans: list[Model], as_of_date: date
) -> set[str]:
    """Originator claims whose current schedule has an installment due by ``as_of_date``.

    C03 (Vlad, 2026-11-17): from the due date itself, the claim is closed to new buyers until
    the payment is recorded.
    """
    profiles = [
        cast(Any, loan).originator_profile
        for loan in loans
        if getattr(cast(Any, loan), "originator_profile", None) is not None
    ]
    return _due_unpaid_loan_ids(
        {
            str(profile.current_import_id): str(profile.loan_id)
            for profile in profiles
            if profile.current_import_id is not None
        },
        as_of_date=as_of_date,
    )


_DUE_COMPONENTS = ("principal_minor", "interest_minor", "penalty_minor", "fee_minor")


def _due_unpaid_loan_ids(loan_by_import_id: dict[str, str], *, as_of_date: date) -> set[str]:
    """C03 in two queries for any number of claims (audit S1-2 and S1-6).

    An installment due by ``as_of_date`` is paid only when the current import (a) has an as-of
    date on or after its due date and (b) records payments that cover, component by component
    (principal, interest, penalty, fee), everything scheduled up to the latest due installment.
    The import holds the whole payment history since the start of the loan (the import checks
    the running principal), so cumulative sums are exact; a payment made in advance counts for
    the later installments. A partial payment (for example part of an interest-only
    installment) keeps the claim closed.
    """
    if not loan_by_import_id:
        return set()
    due: dict[str, dict[str, int]] = {}
    import_as_of: dict[str, date] = {}
    latest_due: dict[str, date] = {}
    for row in OriginatorLoanScheduleRow.objects.filter(
        loan_import_id__in=loan_by_import_id, due_date__lte=as_of_date
    ).values("loan_import_id", "loan_import__as_of_date", "due_date", *_DUE_COMPONENTS):
        import_id = str(row["loan_import_id"])
        totals = due.setdefault(import_id, dict.fromkeys(_DUE_COMPONENTS, 0))
        for name in _DUE_COMPONENTS:
            totals[name] += int(row[name])
        import_as_of[import_id] = row["loan_import__as_of_date"]
        latest_due[import_id] = max(latest_due.get(import_id, row["due_date"]), row["due_date"])
    if not due:
        return set()
    paid: dict[str, dict[str, int]] = {}
    for payment in OriginatorLoanPaymentRow.objects.filter(
        loan_import_id__in=list(due), value_date__lte=as_of_date
    ).values("loan_import_id", *_DUE_COMPONENTS):
        import_id = str(payment["loan_import_id"])
        totals = paid.setdefault(import_id, dict.fromkeys(_DUE_COMPONENTS, 0))
        for name in _DUE_COMPONENTS:
            totals[name] += int(payment[name])
    return {
        loan_by_import_id[import_id]
        for import_id, scheduled in due.items()
        if not due_installments_settled(
            scheduled=scheduled,
            paid=paid.get(import_id, {}),
            latest_due_date=latest_due[import_id],
            import_as_of_date=import_as_of[import_id],
        )
    }


def due_installments_settled(
    *,
    scheduled: dict[str, int],
    paid: dict[str, int],
    latest_due_date: date,
    import_as_of_date: date,
) -> bool:
    """C03 rule for one claim: every installment due so far is paid in full.

    ``scheduled`` sums each component of the installments due so far; ``paid`` sums the same
    components of the recorded payments. An import older than the latest due date cannot show
    that payment yet.
    """
    if latest_due_date > import_as_of_date:
        return False
    return all(int(paid.get(name, 0)) >= int(scheduled.get(name, 0)) for name in _DUE_COMPONENTS)


def originator_installment_due_unpaid(profile: OriginatorLoanProfile, *, as_of_date: date) -> bool:
    """True from the due date of an unpaid installment until an import records the payment."""
    return bool(
        originator_loan_ids_with_due_unpaid_installment(
            loans=[cast(Model, profile.loan)], as_of_date=as_of_date
        )
    )


def _originator_days_past_due(
    profile: OriginatorLoanProfile,
    *,
    as_of_date: date,
) -> int:
    loan_import = profile.current_import
    if loan_import is None:
        return 0
    first_outstanding = (
        loan_import.schedule_rows.filter(due_date__gt=loan_import.as_of_date)
        .order_by("due_date", "installment_number", "id")
        .first()
    )
    if first_outstanding is None:
        return 0
    return max(0, (as_of_date - first_outstanding.due_date).days)


def originator_loan_days_past_due(loan_id: str, *, as_of_date: date) -> int:
    """18.6: days the oldest unpaid imported installment is late (for the Default declaration)."""
    profile = (
        OriginatorLoanProfile.objects.select_related("current_import")
        .filter(loan_id=loan_id)
        .first()
    )
    if profile is None:
        return 0
    return _originator_days_past_due(profile, as_of_date=as_of_date)


def originator_portfolio_schedule_payload(
    profile: OriginatorLoanProfile,
    *,
    as_of_date: date,
) -> list[dict[str, Any]]:
    """Return the imported contractual schedule plus immutable payment evidence."""
    loan_import = profile.current_import
    if loan_import is None:
        return []
    late_days = loan_status_thresholds(profile.loan).late_days
    rows: list[dict[str, Any]] = []
    for payment in loan_import.payment_rows.order_by("value_date", "reference", "id"):
        rows.append(
            {
                "id": str(payment.id),
                "schedule_version": int(profile.schedule_revision),
                "installment_number": 0,
                "due_date": payment.value_date,
                "principal_minor": int(payment.principal_minor),
                "interest_minor": int(payment.interest_minor),
                "penalty_minor": int(payment.penalty_minor),
                "fee_minor": int(payment.fee_minor),
                "total_minor": int(payment.total_minor),
                "paid_principal_minor": int(payment.principal_minor),
                "paid_interest_minor": int(payment.interest_minor),
                "outstanding_principal_minor": 0,
                "outstanding_interest_minor": 0,
                "outstanding_total_minor": 0,
                "is_paid": True,
                "days_past_due": 0,
                "status": (
                    "paid_in_advance" if payment.payment_type == "repayment_in_advance" else "paid"
                ),
                "row_type": "repayment_event",
                "label": (
                    "Repayment in advance"
                    if payment.payment_type == "repayment_in_advance"
                    else "Recorded borrower payment"
                ),
                "payment_date": payment.value_date,
                "payment_reference": payment.reference,
            }
        )
    for schedule_row in loan_import.schedule_rows.order_by("due_date", "installment_number", "id"):
        # The import's as-of date, not the viewer's current date, separates
        # immutable historical rows from the still-outstanding schedule. This
        # preserves overdue rows when the portfolio is viewed after their due date.
        is_outstanding = schedule_row.due_date > loan_import.as_of_date
        days_past_due = max(0, (as_of_date - schedule_row.due_date).days) if is_outstanding else 0
        rows.append(
            {
                "id": str(schedule_row.id),
                "schedule_version": int(profile.schedule_revision),
                "installment_number": int(schedule_row.installment_number),
                "due_date": schedule_row.due_date,
                "principal_minor": int(schedule_row.principal_minor),
                "interest_minor": int(schedule_row.interest_minor),
                "penalty_minor": int(schedule_row.penalty_minor),
                "fee_minor": int(schedule_row.fee_minor),
                "total_minor": int(schedule_row.total_minor),
                "paid_principal_minor": 0,
                "paid_interest_minor": 0,
                "outstanding_principal_minor": (
                    int(schedule_row.principal_minor) if is_outstanding else 0
                ),
                "outstanding_interest_minor": (
                    int(schedule_row.interest_minor) if is_outstanding else 0
                ),
                "outstanding_total_minor": (int(schedule_row.total_minor) if is_outstanding else 0),
                "is_paid": not is_outstanding,
                "days_past_due": days_past_due,
                "status": _schedule_row_status(
                    due_date=schedule_row.due_date,
                    as_of_date=as_of_date,
                    is_outstanding=is_outstanding,
                    late_days=late_days,
                ),
                "row_type": "originator_schedule",
                "label": (
                    f"Installment {schedule_row.installment_number} - LO boundary"
                    if _is_par_subscription(profile)
                    and schedule_row.due_date == profile.entitlement_start_date
                    else f"Installment {schedule_row.installment_number}"
                ),
                "payment_date": None,
                "accrual_start_date": schedule_row.accrual_start_date,
                "opening_principal_minor": int(schedule_row.opening_principal_minor),
                "closing_principal_minor": int(schedule_row.closing_principal_minor),
            }
        )
    rows.sort(
        key=lambda row: (
            row["payment_date"] or row["due_date"],
            0 if row["row_type"] == "repayment_event" else 1,
            row["installment_number"],
            row["id"],
        )
    )
    return rows


def get_originator_holding_schedule_payloads(
    *,
    holdings: list[Model],
    as_of_date: date,
) -> dict[str, list[dict[str, Any]]]:
    """Project exact current investor cash flows from the latest LO schedule."""
    target_ids = {str(cast(Any, holding).pk) for holding in holdings}
    payloads: dict[str, list[dict[str, Any]]] = {holding_id: [] for holding_id in target_ids}
    loan_ids = {str(cast(Any, holding).loan_id) for holding in holdings}
    if not loan_ids:
        return payloads
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    all_holdings = list(
        holding_model.objects.filter(
            loan_id__in=loan_ids,
            status="active",
            current_principal_minor__gt=0,
        ).order_by("loan_id", "economic_entitlement_start_at", "created_at", "id")
    )
    holdings_by_loan: dict[str, list[Any]] = {loan_id: [] for loan_id in loan_ids}
    for holding in all_holdings:
        holdings_by_loan[str(cast(Any, holding).loan_id)].append(holding)
    profiles = {
        str(profile.loan_id): profile
        for profile in OriginatorLoanProfile.objects.filter(loan_id__in=loan_ids)
        .select_related("loan__currency", "current_import")
        .prefetch_related("current_import__schedule_rows")
    }
    for loan_id in loan_ids:
        profile = profiles.get(loan_id)
        if profile is None:
            continue
        loan_import = profile.current_import
        if loan_import is None:
            continue
        late_days = loan_status_thresholds(profile.loan).late_days
        loan_holdings = holdings_by_loan.get(loan_id, [])
        remaining = {
            str(cast(Any, holding).pk): int(cast(Any, holding).current_principal_minor)
            for holding in loan_holdings
        }
        originator_remaining = int(profile.unsold_principal_minor)
        if sum(remaining.values()) + originator_remaining != int(
            profile.current_outstanding_principal_minor
        ):
            raise OriginatorClaimsValidationError(
                "Originator claim holdings do not reconcile to current loan principal."
            )
        schedule_rows = list(
            loan_import.schedule_rows.filter(due_date__gt=loan_import.as_of_date).order_by(
                "due_date", "installment_number", "id"
            )
        )
        automatic_activation = OriginatorSubscriptionActivation.objects.filter(
            loan_profile=profile, metadata__activation_mode="funding_close"
        ).exists()
        for row in schedule_rows:
            if (
                automatic_activation
                and profile.entitlement_start_date is not None
                and row.due_date <= profile.entitlement_start_date
            ):
                originator_remaining -= int(row.principal_minor)
                if originator_remaining < 0:
                    raise OriginatorClaimsValidationError(
                        "The LO cannot cover its boundary installment principal."
                    )
                continue
            ordered_holdings = [
                holding for holding in loan_holdings if remaining[str(cast(Any, holding).pk)] > 0
            ]
            holding_weights = [
                remaining[str(cast(Any, holding).pk)] for holding in ordered_holdings
            ]
            weights = [*holding_weights, originator_remaining]
            if sum(weights) != int(row.opening_principal_minor):
                raise OriginatorClaimsValidationError(
                    "Imported originator schedule does not reconcile to current claim ownership."
                )
            currency = str(profile.loan.currency_id)
            principal_parts, retained_after_minor = _allocate_principal_with_retention(
                holding_principals=holding_weights,
                originator_principal_minor=originator_remaining,
                skin_in_the_game_bps=int(profile.loan.skin_in_the_game_bps),
                principal_minor=int(row.principal_minor),
                currency=currency,
            )
            if _is_par_subscription(profile):
                investor_principal = sum(holding_weights)
                interest_pool = _component_pool_minor(
                    component_minor=int(row.interest_minor),
                    investor_principal_minor=investor_principal,
                    total_principal_minor=sum(weights),
                    participation_bps=int(profile.investor_interest_participation_bps),
                )
                penalty_pool = _component_pool_minor(
                    component_minor=int(row.penalty_minor),
                    investor_principal_minor=investor_principal,
                    total_principal_minor=sum(weights),
                    participation_bps=int(profile.investor_penalty_participation_bps),
                )
                interest_parts = (
                    [
                        part.amount_minor
                        for part in allocate_by_weights(
                            Money(interest_pool, currency),
                            holding_weights,
                        )
                    ]
                    if interest_pool > 0 and investor_principal > 0
                    else [0 for _holding in ordered_holdings]
                )
                penalty_parts = (
                    [
                        part.amount_minor
                        for part in allocate_by_weights(
                            Money(penalty_pool, currency),
                            holding_weights,
                        )
                    ]
                    if penalty_pool > 0 and investor_principal > 0
                    else [0 for _holding in ordered_holdings]
                )
            else:
                all_penalty_parts = allocate_by_weights(
                    Money(int(row.penalty_minor), currency),
                    weights,
                )
                penalty_parts = [part.amount_minor for part in all_penalty_parts[:-1]]
                full_period_days = max(0, (row.due_date - row.accrual_start_date).days)
                numerators: list[int] = []
                for holding, principal_weight in zip(
                    ordered_holdings,
                    holding_weights,
                    strict=True,
                ):
                    entitlement_at = (
                        cast(Any, holding).economic_entitlement_start_at
                        or cast(Any, holding).assignment_effective_at
                    )
                    entitlement_date = business_date(cast(datetime, entitlement_at))
                    eligible_days = max(
                        0,
                        (row.due_date - max(row.accrual_start_date, entitlement_date)).days,
                    )
                    numerators.append(principal_weight * eligible_days)
                denominator = int(row.opening_principal_minor) * full_period_days
                if full_period_days == 0:
                    numerators = holding_weights
                    denominator = int(row.opening_principal_minor)
                interest_parts = _allocate_proportional_entitlement(
                    total_minor=int(row.interest_minor),
                    numerators=numerators,
                    denominator=denominator,
                )
            for index, holding in enumerate(ordered_holdings):
                holding_id = str(cast(Any, holding).pk)
                principal_minor = principal_parts[index].amount_minor
                interest_minor = interest_parts[index]
                penalty_minor = penalty_parts[index]
                remaining[holding_id] -= principal_minor
                if remaining[holding_id] < 0:
                    raise OriginatorClaimsValidationError(
                        "Projected repayment exceeds an originator claim holding."
                    )
                if holding_id not in target_ids:
                    continue
                payloads[holding_id].append(
                    {
                        "loan_installment_id": str(row.id),
                        "schedule_version": int(profile.schedule_revision),
                        "installment_number": int(row.installment_number),
                        "due_date": row.due_date,
                        "projected_principal_minor": principal_minor,
                        "projected_interest_minor": interest_minor,
                        "projected_penalty_minor": penalty_minor,
                        "projected_fee_minor": 0,
                        "projected_total_minor": (principal_minor + interest_minor + penalty_minor),
                        "days_past_due": max(0, (as_of_date - row.due_date).days),
                        "status": _schedule_row_status(
                            due_date=row.due_date,
                            as_of_date=as_of_date,
                            is_outstanding=True,
                            late_days=late_days,
                        ),
                        "accrual_start_date": row.accrual_start_date,
                    }
                )
            originator_remaining -= principal_parts[-1].amount_minor
            if originator_remaining < retained_after_minor:
                raise OriginatorClaimsValidationError(
                    "Projected repayment breaches the originator retention floor."
                )
        if any(remaining.values()) or originator_remaining:
            raise OriginatorClaimsValidationError(
                "Originator claim schedule does not fully amortize current ownership."
            )
    return payloads


def _covered_term_months(rows: Sequence[Any], *, maturity_date: date, as_of_date: date) -> int:
    """The claim's duration in whole calendar months: the period that the remaining payments
    cover, from the start of the first remaining payment period to maturity (a started month
    counts as one). 18 monthly payments show 18 months on any day.

    The old value, remaining days / 30 rounded up, showed 19 months for the same 18 payments on
    some days, because a 30-day month is shorter than a calendar month (QA 2026-11-30)."""
    remaining = [row for row in rows if row.due_date > as_of_date]
    start = remaining[0].accrual_start_date if remaining else as_of_date
    if maturity_date <= start:
        return 1

    def shifted(months: int) -> date:
        index = start.month - 1 + months
        year, month = start.year + index // 12, index % 12 + 1
        return date(year, month, min(start.day, calendar.monthrange(year, month)[1]))

    months = (maturity_date.year - start.year) * 12 + (maturity_date.month - start.month)
    while months > 0 and shifted(months - 1) >= maturity_date:
        months -= 1
    while shifted(months) < maturity_date:
        months += 1
    return max(1, months)


def originator_portfolio_loan_payload(
    profile: OriginatorLoanProfile,
    *,
    as_of_date: date,
) -> dict[str, Any]:
    profile = OriginatorLoanProfile.objects.select_related(
        "loan__currency", "originator", "current_import"
    ).get(id=profile.id)
    loan = profile.loan
    collateral_value = int(loan.collateral_value_minor)
    ltv_bps = (
        (2 * int(profile.current_outstanding_principal_minor) * 10_000 + collateral_value)
        // (2 * collateral_value)
        if collateral_value > 0
        else None
    )
    remaining_days = max(0, (profile.maturity_date - as_of_date).days)
    loan_import = profile.current_import
    future_rows = []
    if loan_import is not None:
        future_rows = list(
            loan_import.schedule_rows.filter(due_date__gt=loan_import.as_of_date).order_by(
                "due_date", "installment_number", "id"
            )
        )
    days_past_due = max(
        [(as_of_date - row.due_date).days for row in future_rows if row.due_date < as_of_date],
        default=0,
    )
    return {
        "loan_id": str(loan.id),
        "product_type": "originator_claim",
        "loan_title": str(loan.title),
        "loan_status": str(loan.status),
        "borrower_id": None,
        "borrower_name": str(profile.borrower_display_name),
        "borrower_country": str(profile.borrower_country),
        "originator_id": str(profile.originator_id),
        "originator_name": str(profile.originator.public_name),
        "purpose": str(loan.purpose),
        "collateral_type": str(loan.collateral_type),
        "collateral_value_minor": int(loan.collateral_value_minor),
        "collateral_description": str(loan.collateral_description),
        "skin_in_the_game_bps": int(loan.skin_in_the_game_bps),
        "interest_rate_bps": int(profile.target_yield_bps),
        "yield_bps": int(profile.target_yield_bps),
        "underlying_interest_rate_bps": int(loan.interest_rate_bps),
        "default_penalty_interest_bps": int(loan.default_penalty_interest_bps),
        "term_months": _covered_term_months(
            future_rows, maturity_date=profile.maturity_date, as_of_date=as_of_date
        ),
        "remaining_term_days": remaining_days,
        "maturity_date": profile.maturity_date,
        "repayment_type": str(loan.repayment_type),
        "payment_frequency": str(getattr(loan, "payment_frequency", "") or "monthly"),
        "currency": str(loan.currency_id),
        "is_refinancing": False,
        "original_principal_minor": int(loan.original_principal_minor),
        "original_repayment_type": str(loan.repayment_type),
        "original_interest_only_months": int(loan.interest_only_months),
        "principal_minor": int(profile.current_outstanding_principal_minor),
        "funding_deadline": profile.funding_deadline,
        "loan_start_date": loan.loan_start_date,
        "first_payment_date": future_rows[0].due_date if future_rows else None,
        "ltv_bps": ltv_bps,
        "days_past_due": days_past_due,
        "contract_terminated_on": profile.loan.contract_terminated_on,
        "schedule_version": int(profile.schedule_revision),
        "schedule": originator_portfolio_schedule_payload(profile, as_of_date=as_of_date),
    }


def _originator_opportunity_closed_reason(
    profile: OriginatorLoanProfile,
    *,
    is_par_subscription: bool,
    as_of_date: date,
    due_unpaid: bool | None = None,
) -> str:
    """Why the opportunity cannot take investment today; empty when it is open."""
    expected_loan_status = "published" if is_par_subscription else "active"
    if (
        profile.opportunity_status != OriginatorOpportunityStatus.OPEN
        or profile.loan.status != expected_loan_status
        or profile.originator.status != LoanOriginatorStatus.ACTIVE
        or originator_sellable_principal_minor(profile) <= 0
        or profile.is_on_hold
    ):
        return "Originator claim opportunity is not open."
    if is_par_subscription and (
        profile.funding_deadline is None or as_of_date > profile.funding_deadline
    ):
        return "Originator subscription funding period has ended."
    if profile.maturity_date <= as_of_date + timedelta(days=30):
        return "Originator claim opportunity is within 30 days of maturity."
    # C03 (Vlad, 2026-11-17): closed from the due date of an unpaid installment until the
    # payment is recorded (this also covers a loan that is Late).
    if due_unpaid is None:
        due_unpaid = originator_installment_due_unpaid(profile, as_of_date=as_of_date)
    if due_unpaid:
        return DUE_INSTALLMENT_UNAVAILABLE_MESSAGE
    return ""


@dataclass(frozen=True)
class _MarketplaceListPrefetch:
    """Data read once for a whole opportunity list (audit S1-6)."""

    due_unpaid_loan_ids: frozenset[str]
    schedule_rows_by_import_id: dict[str, list[OriginatorLoanScheduleRow]]


# A published opportunity stays readable after its round closes (JOURNEY-09): holders
# and other investors open it from emails, notices and the portfolio, read-only.
READABLE_CLOSED_OPPORTUNITY_STATUSES = frozenset(
    {
        OriginatorOpportunityStatus.OPEN,
        OriginatorOpportunityStatus.AWAITING_ACTIVATION,
        OriginatorOpportunityStatus.ACTIVE,
        OriginatorOpportunityStatus.CLOSED,
    }
)


def originator_marketplace_payload(
    profile: OriginatorLoanProfile,
    *,
    include_detail: bool,
    pricing_date: date | None = None,
    allow_closed: bool = False,
    viewer_user_id: str | None = None,
    allow_coming_soon: bool = False,
    _prefetch: _MarketplaceListPrefetch | None = None,
) -> dict[str, Any]:
    """Marketplace projection of an originator opportunity.

    By default only an open opportunity is returned (the list, Smart-Invest). With
    ``allow_closed`` a published opportunity whose round has closed is returned
    read-only: no capacity is offered, and investing is still refused by the quote and
    order services. With a viewer, ``minimum_investment_minor`` is what that investor
    must invest now; without one, what a new investor must invest (Swiss-borrower
    limit, MKT-DEC-028).
    """
    if _prefetch is None:
        profile = OriginatorLoanProfile.objects.select_related(
            "loan__currency", "originator", "current_import"
        ).get(id=profile.id)
    is_par_subscription = _is_par_subscription(profile)
    as_of_date = pricing_date or business_date(now_utc())
    closed_reason = _originator_opportunity_closed_reason(
        profile,
        is_par_subscription=is_par_subscription,
        as_of_date=as_of_date,
        due_unpaid=(
            None if _prefetch is None else str(profile.loan_id) in _prefetch.due_unpaid_loan_ids
        ),
    )
    coming_soon = (
        allow_coming_soon
        and str(profile.loan.status) == "draft"
        and profile.loan.coming_soon_at is not None
    )
    if coming_soon:
        closed_reason = "This offer is coming soon; it opens when it is published."
    elif closed_reason and not allow_closed:
        raise OriginatorClaimsValidationError(closed_reason)
    elif closed_reason and (
        profile.opportunity_status not in READABLE_CLOSED_OPPORTUNITY_STATUSES
        or profile.loan.status in {"draft", "cancelled"}
    ):
        raise OriginatorClaimsValidationError(closed_reason)
    loan_import = profile.current_import
    if loan_import is None:
        raise OriginatorClaimsValidationError("Current schedule evidence is unavailable.")
    if _prefetch is not None and str(loan_import.id) in _prefetch.schedule_rows_by_import_id:
        schedule_rows = _prefetch.schedule_rows_by_import_id[str(loan_import.id)]
    else:
        schedule_rows = list(loan_import.schedule_rows.order_by("installment_number", "id"))
    sellable_principal_minor = originator_sellable_principal_minor(profile)
    committed_principal_minor = (
        int(profile.loan.committed_principal_minor)
        if is_par_subscription
        else int(profile.current_outstanding_principal_minor - profile.unsold_principal_minor)
    )
    remaining_capacity_minor = (
        sellable_principal_minor - committed_principal_minor
        if is_par_subscription
        else sellable_principal_minor
    )
    investable = not closed_reason and remaining_capacity_minor > 0
    if not investable and not allow_closed and not coming_soon:
        raise OriginatorClaimsValidationError("Originator claim opportunity is fully subscribed.")
    if not investable:
        remaining_capacity_minor = 0
        fillable_amount_minor = 0
    elif is_par_subscription:
        fillable_amount_minor = remaining_capacity_minor
    else:
        try:
            fillable_amount_minor, _fillable_cashflows = price_assigned_principal(
                schedule_rows=schedule_rows,
                current_outstanding_principal_minor=profile.current_outstanding_principal_minor,
                assigned_principal_minor=sellable_principal_minor,
                target_yield_bps=profile.target_yield_bps,
                pricing_date=as_of_date,
                currency=profile.loan.currency_id,
            )
        except PricingValidationError as exc:
            raise OriginatorClaimsValidationError(str(exc)) from exc
    # The minimum is in cash: for a quoted claim the cash that buys every sellable
    # principal is the remaining capacity a new investor's minimum is capped by.
    limit_fields = _investor_limit_selectors().investor_limit_payload(
        _profile_investor_limit(profile),
        minimum_minor=int(profile.minimum_investment_minor),
        remaining_minor=int(fillable_amount_minor),
        viewer_user_id=viewer_user_id,
    )
    remaining_term_days = max(0, (profile.maturity_date - as_of_date).days)
    collateral_value = int(profile.loan.collateral_value_minor)
    ltv_bps = (
        (2 * profile.current_outstanding_principal_minor * 10_000 + collateral_value)
        // (2 * collateral_value)
        if collateral_value > 0
        else None
    )
    future_rows = [row for row in schedule_rows if row.due_date > as_of_date]
    payload: dict[str, Any] = {
        "loan_id": str(profile.loan_id),
        "product_type": "originator_claim",
        "investment_flow": (
            "primary_order" if is_par_subscription else "immediate_claim_assignment"
        ),
        "title": profile.loan.title,
        "purpose": profile.loan.purpose,
        "collateral_type": profile.loan.collateral_type,
        "security_types": import_module("backend.apps.loans.securities").loan_security_types(
            profile.loan
        ),
        # Compatibility for older clients. New clients should display yield_bps.
        "interest_rate_bps": int(profile.target_yield_bps),
        "yield_bps": int(profile.target_yield_bps),
        "underlying_interest_rate_bps": int(profile.loan.interest_rate_bps),
        "term_months": _covered_term_months(
            schedule_rows, maturity_date=profile.maturity_date, as_of_date=as_of_date
        ),
        "remaining_term_days": remaining_term_days,
        "funding_deadline": profile.funding_deadline,
        "maturity_date": profile.maturity_date,
        # A closed round reports the loan's own status, like a funded Direct loan.
        "status": "published" if investable else str(profile.loan.status),
        "loan_status": profile.loan.status,
        "opportunity_status": profile.opportunity_status,
        "currency": profile.loan.currency_id,
        "principal_minor": int(profile.current_outstanding_principal_minor),
        "committed_principal_minor": committed_principal_minor,
        "remaining_capacity_minor": remaining_capacity_minor,
        "fillable_amount_minor": fillable_amount_minor,
        "skin_in_the_game_bps": int(cast(Any, profile.loan).skin_in_the_game_bps),
        **limit_fields,
        "ltv_bps": ltv_bps,
        "is_refinancing": False,
        "originator_id": str(profile.originator_id),
        "originator_name": profile.originator.public_name,
        "borrower_display_name": profile.borrower_display_name,
        "borrower_country": str(profile.borrower_country),
        "borrower_city": str(profile.borrower_city),
        "repayment_type": str(profile.loan.repayment_type),
        "payment_frequency": str(getattr(profile.loan, "payment_frequency", "") or "monthly"),
        "collateral_description": str(profile.loan.collateral_description),
        "published_at": profile.loan.published_at,
        "distribution_model": profile.distribution_model,
        "entitlement_start_date": profile.entitlement_start_date,
        "investor_interest_participation_bps": int(profile.investor_interest_participation_bps),
        "investor_penalty_participation_bps": int(profile.investor_penalty_participation_bps),
        # 18.9: the Swiss creditor mode of the final borrower and the sandbox notice.
        **import_module("backend.apps.marketplace_primary.services").creditor_mode_fields(
            cast(Model, profile.loan)
        ),
    }
    if not include_detail:
        return payload
    payload.update(
        {
            "borrower_id": None,
            "borrower_disclosure": _public_borrower_snapshot(profile),
            "story": _story_payload(profile.originator.investor_story),
            "investor_summary": profile.loan.investor_summary,
            "purpose_description": profile.loan.purpose_description,
            "collateral_value_minor": collateral_value,
            "collateral_description": profile.loan.collateral_description,
            "default_penalty_interest_bps": int(profile.loan.default_penalty_interest_bps),
            "ltv_warnings": (
                ["Loan-to-value exceeds 100%."] if ltv_bps and ltv_bps > 10_000 else []
            ),
            "original_principal_minor": int(profile.loan.original_principal_minor),
            "original_interest_rate_bps": int(profile.loan.interest_rate_bps),
            "original_term_months": len(schedule_rows),
            "original_repayment_type": profile.loan.repayment_type,
            "original_interest_only_months": int(profile.loan.interest_only_months),
            "original_loan_start_date": profile.loan.loan_start_date,
            "repayment_type": profile.loan.repayment_type,
            "loan_start_date": profile.loan.loan_start_date,
            "first_payment_date": future_rows[0].due_date if future_rows else None,
            "schedule_version": int(profile.schedule_revision),
            "originator_schedule": _originator_schedule_payload(profile),
            "originator_payment_history": _originator_payment_history_payload(profile),
            "schedule_revision": int(profile.schedule_revision),
            "pricing_as_of_date": as_of_date,
            # 18.7: principal + accrued interest of the bought rights, fixed for the planned
            # settlement day (None for offers priced at par after a boundary installment).
            "offer_price": originator_offer_price_payload(profile),
        }
    )
    return payload


def bought_accrued_interest_by_holding(holding_ids: list[str]) -> dict[str, int]:
    """Audit S6-3: the accrued interest each holding paid in the price of an accrued-interest
    offer (price less principal); holdings without one are not in the result."""
    if not holding_ids:
        return {}
    rows = OriginatorClaimPurchase.objects.filter(
        holding_id__in=holding_ids,
        loan_profile__pricing_rule=OriginatorPricingRule.ACCRUED_INTEREST,
    ).values_list("holding_id", "cash_consideration_minor", "assigned_principal_minor")
    return {
        str(holding_id): max(0, int(cash) - int(principal))
        for holding_id, cash, principal in rows
        if int(cash) > int(principal)
    }


def bought_interest_returned_by_line(holding_ids: list[str]) -> dict[str, int]:
    """Audit S6-3: per Loan Originator distribution line, the part of its interest that only
    gives back the accrued interest the investor paid in the price (oldest payments first,
    until that amount is back). It is a return of the purchase price, not interest earned."""
    bought = bought_accrued_interest_by_holding(holding_ids)
    if not bought:
        return {}
    remaining = dict(bought)
    returned: dict[str, int] = {}
    lines = (
        InvestorOriginatorRepaymentDistributionLine.objects.filter(holding_id__in=list(bought))
        .order_by("repayment__value_date", "created_at", "id")
        .values_list("id", "holding_id", "interest_minor")
    )
    for line_id, holding_id, interest in lines:
        key = str(holding_id)
        part = min(remaining.get(key, 0), max(0, int(interest)))
        if part:
            returned[str(line_id)] = part
            remaining[key] -= part
    return returned


def list_open_originator_marketplace_payloads(
    *,
    limit: int = 100,
    viewer_user_id: str | None = None,
) -> list[dict[str, Any]]:
    profiles = (
        OriginatorLoanProfile.objects.filter(
            opportunity_status=OriginatorOpportunityStatus.OPEN,
            originator__status=LoanOriginatorStatus.ACTIVE,
            unsold_principal_minor__gt=0,
            is_on_hold=False,
        )
        .filter(
            Q(
                distribution_model=OriginatorDistributionModel.PAR_COMPONENT_V2,
                loan__status="published",
            )
            | Q(
                distribution_model=OriginatorDistributionModel.LEGACY_YIELD_V1,
                loan__status="active",
            )
        )
        .select_related("loan__currency", "originator", "current_import")
        .order_by("maturity_date", "id")[:limit]
    )
    profile_list = list(profiles)
    # Audit S1-6: the C03 check and the schedules are read once for the whole list.
    import_ids = {
        str(profile.current_import_id): str(profile.loan_id)
        for profile in profile_list
        if profile.current_import_id is not None
    }
    schedule_rows_by_import_id: dict[str, list[OriginatorLoanScheduleRow]] = {}
    for row in OriginatorLoanScheduleRow.objects.filter(loan_import_id__in=import_ids).order_by(
        "loan_import_id", "installment_number", "id"
    ):
        schedule_rows_by_import_id.setdefault(str(row.loan_import_id), []).append(row)
    prefetch = _MarketplaceListPrefetch(
        due_unpaid_loan_ids=frozenset(
            _due_unpaid_loan_ids(import_ids, as_of_date=business_date(now_utc()))
        ),
        schedule_rows_by_import_id=schedule_rows_by_import_id,
    )
    payloads: list[dict[str, Any]] = []
    for profile in profile_list:
        try:
            payloads.append(
                originator_marketplace_payload(
                    profile,
                    include_detail=False,
                    viewer_user_id=viewer_user_id,
                    _prefetch=prefetch,
                )
            )
        except OriginatorClaimsValidationError:
            continue
    return payloads


def originator_coming_soon_payload(*, loan_id: str, include_detail: bool) -> dict[str, Any]:
    """Q17: a draft offer shown as Coming soon: read-only, nothing can be reserved."""
    profile = OriginatorLoanProfile.objects.filter(loan_id=loan_id).first()
    if profile is None:
        raise OriginatorClaimsValidationError("Originator claim opportunity does not exist.")
    return originator_marketplace_payload(
        profile, include_detail=include_detail, allow_coming_soon=True
    )


def get_originator_marketplace_payload(*, actor: Model, loan_id: str) -> dict[str, Any]:
    if not user_can_access_financial_features(actor):
        raise OriginatorClaimsAuthorizationError(
            "Financial access, phone verification, and approved KYC are required."
        )
    profile = OriginatorLoanProfile.objects.filter(loan_id=loan_id).first()
    if profile is None:
        raise OriginatorClaimsValidationError("Originator claim opportunity does not exist.")
    return originator_marketplace_payload(
        profile,
        include_detail=True,
        allow_closed=True,
        viewer_user_id=str(actor.pk),
    )


def _quote_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _cash_flow_payload(flow: Any) -> dict[str, Any]:
    return {
        "installment_number": flow.installment_number,
        "accrual_start_date": flow.accrual_start_date.isoformat(),
        "due_date": flow.due_date.isoformat(),
        "principal_minor": flow.principal_minor,
        "interest_minor": flow.interest_minor,
        "penalty_minor": flow.penalty_minor,
        "total_minor": flow.total_minor,
        "days_to_payment": flow.days_to_payment,
        "present_value_minor": flow.present_value_minor,
    }


@transaction.atomic
def _close_mature_originator_opportunity(*, loan_id: str, as_of_date: date) -> bool:
    # Re-audit R7-2: one lock order (loan, then profile) also for this short step.
    apps.get_model("loans", "Loan").objects.select_for_update().filter(id=loan_id).first()
    profile = _locked_profile_for_loan(loan_id)
    if (
        profile.opportunity_status != OriginatorOpportunityStatus.OPEN
        or profile.maturity_date > as_of_date + timedelta(days=30)
    ):
        return False
    profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
    profile.closed_at = now_utc()
    profile.close_reason = "maturity_within_30_days"
    profile.save(update_fields=["opportunity_status", "closed_at", "close_reason", "updated_at"])
    return True


def create_originator_claim_quote(
    command: CreateOriginatorClaimQuoteCommand,
) -> OriginatorClaimQuote:
    if not user_can_access_financial_features(command.actor):
        raise OriginatorClaimsAuthorizationError(
            "Financial access, phone verification, and approved KYC are required."
        )
    today = business_date(now_utc())
    profile = (
        OriginatorLoanProfile.objects.filter(loan_id=command.loan_id)
        .only("distribution_model")
        .first()
    )
    if profile is not None and _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "This Loan Originator opportunity uses a funding subscription, not an executable quote."
        )
    if _close_mature_originator_opportunity(
        loan_id=command.loan_id,
        as_of_date=today,
    ):
        raise OriginatorClaimsValidationError(
            "This opportunity is closed because 30 days or less remain to maturity."
        )
    return _create_originator_claim_quote_locked(command, today=today)


def _require_verified_securities(loan: Any) -> None:
    """Audit S7-4: no new quote or purchase while a security of a verified claim needs a new
    verification. Called under the loan lock."""
    proofs: Any = import_module("backend.apps.loans.security_proofs")
    try:
        proofs.assert_investment_allowed(loan)
    except proofs.SecurityProofError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc


@transaction.atomic
def _create_originator_claim_quote_locked(
    command: CreateOriginatorClaimQuoteCommand,
    *,
    today: date,
) -> OriginatorClaimQuote:
    # Re-audit R7-2: the loan row before the profile, so the security proof check below waits
    # for a security change in progress.
    apps.get_model("loans", "Loan").objects.select_for_update().filter(id=command.loan_id).first()
    profile = _locked_profile_for_loan(
        command.loan_id,
        "loan",
        "originator",
        "current_import",
        "loan__currency",
    )
    if _is_par_subscription(profile):
        raise OriginatorClaimsValidationError(
            "This Loan Originator opportunity uses a funding subscription, not an executable quote."
        )
    if (
        profile.opportunity_status != OriginatorOpportunityStatus.OPEN
        or profile.loan.status != "active"
    ):
        raise OriginatorClaimsValidationError("Originator claim opportunity is not open.")
    if profile.originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError("Loan Originator is not active.")
    _require_verified_securities(profile.loan)
    if profile.maturity_date <= today + timedelta(days=30):
        raise OriginatorClaimsValidationError(
            "This opportunity is closed because 30 days or less remain to maturity."
        )
    if originator_installment_due_unpaid(profile, as_of_date=today):
        raise OriginatorClaimsValidationError(DUE_INSTALLMENT_UNAVAILABLE_MESSAGE)
    loan_import = profile.current_import
    if loan_import is None:
        raise OriginatorClaimsValidationError("Current schedule evidence is unavailable.")
    schedule_rows = list(loan_import.schedule_rows.order_by("installment_number"))
    minimum_investment_minor = _quoted_claim_minimum_minor(
        profile,
        investor_user_id=str(command.actor.pk),
        schedule_rows=schedule_rows,
        pricing_date=today,
    )
    if type(command.requested_cash_minor) is int and (
        command.requested_cash_minor < minimum_investment_minor
        and minimum_investment_minor > int(profile.minimum_investment_minor)
    ):
        raise OriginatorClaimsValidationError(
            _swiss_new_investor_minimum_message(
                _profile_investor_limit(profile),
                minimum_minor=minimum_investment_minor,
                currency=profile.loan.currency_id,
            )
        )
    try:
        priced = quote_cash_consideration(
            schedule_rows=schedule_rows,
            current_outstanding_principal_minor=profile.current_outstanding_principal_minor,
            unsold_principal_minor=originator_sellable_principal_minor(profile),
            requested_cash_minor=command.requested_cash_minor,
            minimum_investment_minor=minimum_investment_minor,
            target_yield_bps=profile.target_yield_bps,
            premium_fee_bps=profile.premium_fee_bps,
            pricing_date=today,
            currency=profile.loan.currency.code,
        )
    except PricingValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    now = now_utc()
    cash_flows = [_cash_flow_payload(flow) for flow in priced.cash_flows]
    fingerprint_payload = {
        "loan_id": str(profile.loan_id),
        "investor_user_id": str(command.actor.pk),
        "requested_cash_minor": priced.requested_cash_minor,
        "executable_cash_minor": priced.executable_cash_minor,
        "assigned_principal_minor": priced.assigned_principal_minor,
        "outstanding_principal_at_pricing_minor": (profile.current_outstanding_principal_minor),
        "target_yield_bps": profile.target_yield_bps,
        "schedule_revision": profile.schedule_revision,
        "entitlement_start_at": now,
        "cash_flows": cash_flows,
    }
    quote = OriginatorClaimQuote.objects.create(
        loan_profile=profile,
        investor_user_id=command.actor.pk,
        currency=profile.loan.currency,
        requested_cash_minor=priced.requested_cash_minor,
        executable_cash_minor=priced.executable_cash_minor,
        assigned_principal_minor=priced.assigned_principal_minor,
        outstanding_principal_at_pricing_minor=(profile.current_outstanding_principal_minor),
        share_ppm=priced.share_ppm,
        target_yield_bps=profile.target_yield_bps,
        premium_discount_minor=priced.premium_discount_minor,
        platform_fee_minor=priced.platform_fee_minor,
        originator_payable_minor=priced.originator_payable_minor,
        rounding_remainder_minor=priced.rounding_remainder_minor,
        schedule_revision=profile.schedule_revision,
        entitlement_start_at=now,
        expires_at=now + timedelta(minutes=5),
        cash_flows=cash_flows,
        calculation_fingerprint=_quote_fingerprint(fingerprint_payload),
    )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.QUOTE_CREATED,
        originator=profile.originator,
        loan_id=profile.loan_id,
        metadata={
            "quote_id": str(quote.id),
            "executable_cash_minor": quote.executable_cash_minor,
            "assigned_principal_minor": quote.assigned_principal_minor,
        },
    )
    return cast(OriginatorClaimQuote, quote)


def _purchase_request_fingerprint(command: PurchaseOriginatorClaimCommand) -> str:
    return _quote_fingerprint(
        {
            "investor_user_id": str(command.actor.pk),
            "quote_id": str(command.quote_id),
            "document_acceptance_id": str(command.document_acceptance_id),
            "idempotency_key": command.idempotency_key.strip(),
        }
    )


def _existing_purchase(
    *,
    idempotency_key: str,
    expected_fingerprint: str,
) -> OriginatorClaimPurchase | None:
    existing = OriginatorClaimPurchase.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if existing.request_fingerprint != expected_fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different originator claim purchase."
        )
    return cast(OriginatorClaimPurchase, existing)


def _validate_purchase_acceptance(
    *,
    acceptance_id: str,
    actor: Model,
    quote: OriginatorClaimQuote,
) -> Model:
    acceptance_model = apps.get_model("documents", "DocumentAcceptanceEvidence")
    acceptance = cast(
        Model | None,
        acceptance_model.objects.select_related("template", "template_version")
        .filter(id=acceptance_id, user_id=actor.pk)
        .first(),
    )
    if acceptance is None:
        raise OriginatorClaimsValidationError("Document acceptance does not exist.")
    acceptance_ref = cast(Any, acceptance)
    if str(acceptance_ref.category) != "primary_market_investment":
        raise OriginatorClaimsValidationError("Document acceptance category is not valid.")
    if str(acceptance_ref.context_type) != "originator_claim_quote":
        raise OriginatorClaimsValidationError("Document acceptance context is not valid.")
    if str(acceptance_ref.context_id) != str(quote.id):
        raise OriginatorClaimsValidationError("Document acceptance does not match this quote.")
    if str(acceptance_ref.template.current_published_version_id) != str(
        acceptance_ref.template_version_id
    ):
        raise OriginatorClaimsValidationError("Document acceptance is no longer current.")
    return acceptance


def _purchase_operation_details(command: PurchaseOriginatorClaimCommand) -> dict[str, object]:
    """18.5: the investment the email code must have been requested for (loan and amount)."""
    quote = (
        OriginatorClaimQuote.objects.select_related("loan_profile")
        .filter(id=_required(command.quote_id, "Quote"), investor_user_id=command.actor.pk)
        .first()
    )
    if quote is None:
        raise OriginatorClaimsValidationError("Originator claim quote was not found.")
    return {
        "amount_minor": int(quote.requested_cash_minor),
        "currency": str(quote.currency_id),
        "loan_id": str(quote.loan_profile.loan_id),
    }


def purchase_originator_claim(
    command: PurchaseOriginatorClaimCommand,
) -> OriginatorClaimPurchase:
    if not user_can_access_financial_features(command.actor):
        raise OriginatorClaimsAuthorizationError(
            "Financial access, phone verification, and approved KYC are required."
        )
    # 18.10: declarations missing, a necessary review open or re-verification overdue.
    compliance: Any = import_module("backend.apps.kyc_compliance.declarations")
    compliance_block = compliance.investment_block(command.actor)
    if compliance_block is not None:
        raise OriginatorClaimsValidationError(compliance.BLOCK_MESSAGES[compliance_block])
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    request_fingerprint = _purchase_request_fingerprint(command)
    existing = _existing_purchase(
        idempotency_key=idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=PRIMARY_INVESTMENT_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation=_purchase_operation_details(command),
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    return _purchase_originator_claim_after_sensitive_code(
        command,
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint,
    )


def purchase_originator_claim_in_verified_batch(
    command: PurchaseOriginatorClaimInVerifiedBatchCommand,
) -> OriginatorClaimPurchase:
    """Purchase one quoted claim after the parent batch verified its single code.

    This is intentionally not exposed through an API view. The marketplace batch
    orchestrator owns the preceding sensitive-action verification and wraps all
    child purchases and direct allocations in one outer transaction.
    """

    if not user_can_access_financial_features(command.actor):
        raise OriginatorClaimsAuthorizationError(
            "Financial access, phone verification, and approved KYC are required."
        )
    compliance: Any = import_module("backend.apps.kyc_compliance.declarations")
    compliance_block = compliance.investment_block(command.actor)
    if compliance_block is not None:
        raise OriginatorClaimsValidationError(compliance.BLOCK_MESSAGES[compliance_block])
    purchase_command = PurchaseOriginatorClaimCommand(
        actor=command.actor,
        quote_id=command.quote_id,
        document_acceptance_id=command.document_acceptance_id,
        sensitive_action_code_id="",
        sensitive_action_code="",
        idempotency_key=command.idempotency_key,
        ip_address=command.ip_address,
        user_agent=command.user_agent,
    )
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    request_fingerprint = _purchase_request_fingerprint(purchase_command)
    existing = _existing_purchase(
        idempotency_key=idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    return _purchase_originator_claim_after_sensitive_code(
        purchase_command,
        idempotency_key=idempotency_key,
        request_fingerprint=request_fingerprint,
    )


@transaction.atomic
def _purchase_originator_claim_after_sensitive_code(
    command: PurchaseOriginatorClaimCommand,
    *,
    idempotency_key: str,
    request_fingerprint: str,
) -> OriginatorClaimPurchase:
    loan_id = (
        OriginatorClaimQuote.objects.filter(id=command.quote_id, investor_user_id=command.actor.pk)
        .values_list("loan_profile__loan_id", flat=True)
        .first()
    )
    if loan_id is None:
        raise OriginatorClaimsValidationError("Originator claim quote does not exist.")
    # Re-audit R7-2: the loan row first on every claim (Swiss or not), so a security change,
    # a publication or a close waits, and the security proof below is read under this lock.
    # Order: loan -> regime -> quote -> profile -> investor -> money rows.
    locked_loan = (
        apps.get_model("loans", "Loan").objects.select_for_update().filter(id=loan_id).first()
    )
    quote = (
        OriginatorClaimQuote.objects.select_for_update(of=("self",))
        .select_related(
            "loan_profile__loan__currency",
            "loan_profile__originator",
            "loan_profile__current_import",
        )
        .filter(id=command.quote_id, investor_user_id=command.actor.pk)
        .first()
    )
    if quote is None or locked_loan is None:
        raise OriginatorClaimsValidationError("Originator claim quote does not exist.")
    swiss_limit_applies = (
        _investor_limit_selectors().max_investors_for_borrower_country(
            quote.loan_profile.borrower_country
        )
        is not None
    )
    if swiss_limit_applies:
        # 18.9: the borrower's regime row, so creditors of one UID queue (a Swiss claim
        # without a valid UID is refused: audit S6-5); the investors are counted under the
        # loan lock (MKT-DEC-028).
        _check_creditor_mode(lambda regimes: regimes.lock_borrower(locked_loan))
    profile = (
        OriginatorLoanProfile.objects.select_for_update(of=("self",))
        .select_related("loan", "originator", "current_import", "loan__currency")
        .get(id=quote.loan_profile_id)
    )
    existing = _existing_purchase(
        idempotency_key=idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    # Audit S7-2: after the replay check, the compliance block again under the investor row
    # lock (after the loan, regime and profile locks), before the money moves.
    compliance_locked: Any = import_module("backend.apps.kyc_compliance.declarations")
    try:
        compliance_locked.assert_can_invest_locked(command.actor)
    except compliance_locked.InvestmentComplianceBlock as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    _require_verified_securities(quote.loan_profile.loan)
    quote_purchase = OriginatorClaimPurchase.objects.filter(quote=quote).first()
    if quote_purchase is not None:
        raise OriginatorClaimsValidationError("This quote has already been purchased.")
    now = now_utc()
    today = business_date(now)
    if quote.expires_at <= now:
        raise OriginatorClaimsValidationError("Originator claim quote has expired.")
    if profile.opportunity_status != OriginatorOpportunityStatus.OPEN:
        raise OriginatorClaimsValidationError("Originator claim opportunity is not open.")
    if profile.loan.status != "active" or profile.originator.status != LoanOriginatorStatus.ACTIVE:
        raise OriginatorClaimsValidationError("Originator claim opportunity is not executable.")
    if profile.maturity_date <= today + timedelta(days=30):
        raise OriginatorClaimsValidationError(
            "Originator claim opportunity is within 30 days of maturity."
        )
    if originator_installment_due_unpaid(profile, as_of_date=today):
        raise OriginatorClaimsValidationError(DUE_INSTALLMENT_UNAVAILABLE_MESSAGE)
    loan_import = profile.current_import
    if loan_import is None or quote.schedule_revision != profile.schedule_revision:
        raise OriginatorClaimsValidationError(
            "The loan schedule changed after this quote was issued. Request a new quote."
        )
    if quote.assigned_principal_minor > originator_sellable_principal_minor(profile):
        raise OriginatorClaimsValidationError(
            "The remaining originator claim is smaller than this quote. Request a new quote."
        )
    if swiss_limit_applies:
        # Other investors may have joined since the quote: the place and the minimum of
        # now apply. Buying every sellable principal is never below the minimum.
        swiss_minimum = _quoted_claim_minimum_minor(
            profile,
            investor_user_id=str(command.actor.pk),
            schedule_rows=list(loan_import.schedule_rows.order_by("installment_number")),
            pricing_date=today,
        )
        if (
            quote.executable_cash_minor < swiss_minimum
            and quote.assigned_principal_minor < originator_sellable_principal_minor(profile)
        ):
            raise OriginatorClaimsValidationError(
                _swiss_new_investor_minimum_message(
                    _profile_investor_limit(profile),
                    minimum_minor=swiss_minimum,
                    currency=profile.loan.currency_id,
                )
                + " Request a new quote."
            )
    acceptance = _validate_purchase_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        quote=quote,
    )
    purchase_id = _operation_uuid(
        "originator-claim-purchase",
        f"{command.actor.pk}:{idempotency_key}",
    )
    ledger = import_module("backend.apps.ledger.services")
    holdings = import_module("backend.apps.holdings.services")
    try:
        ledger_result = ledger.settle_originator_claim_purchase_ledger(
            ledger.SettleOriginatorClaimPurchaseLedgerCommand(
                actor=command.actor,
                purchase_id=str(purchase_id),
                loan_id=str(profile.loan_id),
                originator_id=str(profile.originator_id),
                investor_user_id=str(command.actor.pk),
                currency=profile.loan.currency.code,
                cash_consideration_minor=quote.executable_cash_minor,
                assigned_principal_minor=quote.assigned_principal_minor,
                platform_fee_minor=quote.platform_fee_minor,
                originator_payable_minor=quote.originator_payable_minor,
                source_type="originator_claim_purchase",
                source_id=str(purchase_id),
                idempotency_key=f"originator-purchase-ledger:{idempotency_key}",
                as_of=now,
                metadata={"quote_id": str(quote.id)},
            )
        )
    except ledger.LedgerError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    try:
        holding = holdings.create_originator_claim_holding(
            holdings.CreateOriginatorClaimHoldingCommand(
                actor=command.actor,
                investor_user_id=str(command.actor.pk),
                loan_id=str(profile.loan_id),
                purchase_id=str(purchase_id),
                principal_minor=quote.assigned_principal_minor,
                current_loan_principal_minor=profile.current_outstanding_principal_minor,
                currency=profile.loan.currency.code,
                assignment_effective_at=now,
                idempotency_key=f"originator-purchase-holding:{idempotency_key}",
                loan_share_ppm=quote.share_ppm,
                metadata={
                    "quote_id": str(quote.id),
                    "target_yield_bps": quote.target_yield_bps,
                    "cash_consideration_minor": quote.executable_cash_minor,
                    "outstanding_principal_at_pricing_minor": (
                        quote.outstanding_principal_at_pricing_minor
                    ),
                },
            )
        )
    except holdings.HoldingsError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    try:
        with transaction.atomic():
            purchase = cast(
                OriginatorClaimPurchase,
                OriginatorClaimPurchase.objects.create(
                    id=purchase_id,
                    loan_profile=profile,
                    quote=quote,
                    investor_user_id=command.actor.pk,
                    currency=quote.currency,
                    cash_consideration_minor=quote.executable_cash_minor,
                    assigned_principal_minor=quote.assigned_principal_minor,
                    outstanding_principal_at_pricing_minor=(
                        quote.outstanding_principal_at_pricing_minor
                    ),
                    share_ppm=quote.share_ppm,
                    target_yield_bps=quote.target_yield_bps,
                    premium_discount_minor=quote.premium_discount_minor,
                    platform_fee_minor=quote.platform_fee_minor,
                    originator_payable_minor=quote.originator_payable_minor,
                    schedule_revision=quote.schedule_revision,
                    entitlement_start_at=now,
                    document_acceptance=acceptance,
                    journal_entry=ledger_result.journal_entry,
                    holding=holding,
                    lot_allocations=ledger_result.investor_lot_allocations,
                    purchased_at=now,
                    idempotency_key=idempotency_key,
                    request_fingerprint=request_fingerprint,
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_purchase(
            idempotency_key=idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    rows_by_number = {
        row.installment_number: row for row in loan_import.schedule_rows.filter(due_date__gte=today)
    }
    entitlements: list[OriginatorClaimEntitlement] = []
    for flow in cast(list[dict[str, Any]], quote.cash_flows):
        installment_number = int(flow["installment_number"])
        schedule_row = rows_by_number.get(installment_number)
        if schedule_row is None:
            raise OriginatorClaimsValidationError(
                "Quoted entitlement references an unavailable schedule row."
            )
        entitlement_principal = int(flow["principal_minor"])
        entitlement_interest = int(flow["interest_minor"])
        entitlement_penalty = int(flow.get("penalty_minor", 0))
        entitlements.append(
            OriginatorClaimEntitlement(
                purchase=purchase,
                schedule_row=schedule_row,
                accrual_start_date=date.fromisoformat(str(flow["accrual_start_date"])),
                due_date=date.fromisoformat(str(flow["due_date"])),
                expected_principal_minor=entitlement_principal,
                expected_interest_minor=entitlement_interest,
                expected_penalty_minor=entitlement_penalty,
                expected_total_minor=(
                    entitlement_principal + entitlement_interest + entitlement_penalty
                ),
            )
        )
    OriginatorClaimEntitlement.objects.bulk_create(entitlements)
    profile.unsold_principal_minor -= quote.assigned_principal_minor
    update_fields = ["unsold_principal_minor", "updated_at"]
    if originator_sellable_principal_minor(profile) == 0:
        profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
        profile.closed_at = now
        profile.close_reason = (
            "skin_in_the_game_floor_reached" if profile.unsold_principal_minor > 0 else "fully_sold"
        )
        update_fields.extend(["opportunity_status", "closed_at", "close_reason"])
    profile.save(update_fields=update_fields)
    profile.loan.committed_principal_minor += quote.assigned_principal_minor
    profile.loan.save(update_fields=["committed_principal_minor", "updated_at"])
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.CLAIM_PURCHASED,
        originator=profile.originator,
        loan_id=profile.loan_id,
        purchase_id=purchase.id,
        metadata={
            "quote_id": str(quote.id),
            "holding_id": str(holding.id),
            "journal_entry_id": str(ledger_result.journal_entry.id),
            "investor_user_id": str(command.actor.pk),
            "cash_consideration_minor": purchase.cash_consideration_minor,
            "assigned_principal_minor": purchase.assigned_principal_minor,
            "outstanding_principal_at_pricing_minor": (
                purchase.outstanding_principal_at_pricing_minor
            ),
            "share_ppm": purchase.share_ppm,
            "entitlement_count": len(entitlements),
        },
    )
    purchase_currency = str(purchase.currency_id)
    purchase_cash_display = format_amount_minor(
        purchase.cash_consideration_minor, purchase_currency
    )
    purchase_principal_display = format_amount_minor(
        purchase.assigned_principal_minor, purchase_currency
    )
    purchase_yield_display = (
        f"{purchase.target_yield_bps // 100}.{purchase.target_yield_bps % 100:02d}%"
    )
    _enqueue_investor_email(
        investor_user_id=str(command.actor.pk),
        topic="email.originator_claim_purchase_confirmation",
        subject="BANXUM loan claim purchase completed",
        body_text=(
            f"Your purchase of {profile.loan.title} completed.\n"
            "You now hold a legal assignment of part of the final-borrower claim.\n"
            f"Cash paid: {purchase_cash_display}.\n"
            f"Assigned principal: {purchase_principal_display}.\n"
            f"Target yield at purchase: {purchase_yield_display} p.a. effective, ACT/365.\n"
            f"Economic entitlement starts: {purchase.entitlement_start_at.isoformat()}.\n"
            "Yield is before credit losses and investor taxes and is not guaranteed."
        ),
        template_key="originator_claim.purchase_confirmation.v1",
        idempotency_key=f"originator-purchase-email:{purchase.id}",
        metadata={
            "purchase_id": str(purchase.id),
            "loan_id": str(profile.loan_id),
            "loan_title": str(profile.loan.title),
            "currency": str(purchase.currency_id),
            "cash_consideration_minor": purchase.cash_consideration_minor,
            "assigned_principal_minor": purchase.assigned_principal_minor,
            "target_yield_bps": purchase.target_yield_bps,
            "entitlement_start_at": purchase.entitlement_start_at.isoformat(),
        },
    )
    return purchase


def _payment_signature(payment: Any) -> tuple[Any, ...]:
    return (
        payment.reference,
        payment.value_date,
        payment.payment_type,
        payment.principal_minor,
        payment.interest_minor,
        payment.penalty_minor,
        payment.fee_minor,
        payment.total_minor,
        payment.resulting_principal_minor,
    )


def _repayment_request_fingerprint(
    command: RecordOriginatorBorrowerRepaymentCommand,
    *,
    source_sha256: str,
) -> str:
    return _quote_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "source_sha256": source_sha256,
            "source_filename": command.source_filename.strip(),
            "as_of_date": command.as_of_date.isoformat(),
            "payment_reference": command.payment_reference.strip(),
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "bank_payment_reference": command.bank_payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": command.idempotency_key.strip(),
        }
    )


def _existing_originator_repayment(
    *,
    idempotency_key: str,
    expected_fingerprint: str | None = None,
) -> OriginatorBorrowerRepayment | None:
    existing = OriginatorBorrowerRepayment.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if expected_fingerprint and existing.request_fingerprint != expected_fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different originator repayment."
        )
    return cast(OriginatorBorrowerRepayment, existing)


def _repayment_accrual_start(
    *,
    loan_import: OriginatorLoanImport,
    value_date: date,
) -> date:
    rows = list(loan_import.schedule_rows.order_by("accrual_start_date", "id"))
    ending_today = [row for row in rows if row.due_date == value_date]
    if ending_today:
        return ending_today[-1].accrual_start_date
    containing = [row for row in rows if row.accrual_start_date <= value_date < row.due_date]
    if containing:
        return containing[-1].accrual_start_date
    prior_starts = [row.accrual_start_date for row in rows if row.accrual_start_date <= value_date]
    if prior_starts:
        return max(prior_starts)
    return rows[0].accrual_start_date


_WATERFALL_COMPONENT_FIELDS = ("fee_minor", "penalty_minor", "interest_minor", "principal_minor")


def _schedule_amounts_settled(*, rows: list[Any], prior_payments: list[Any]) -> dict[str, int]:
    """Return how much of each component of the current schedule rows is already paid.

    A regular payment only pays scheduled rows, so all of it counts. A repayment in
    advance first pays what is overdue on the rows due by its bank date; its remainder
    (accrued stub interest and prepaid principal) belongs to no row of the current
    schedule, because the replacement schedule is re-amortized on the reduced principal
    with interest from the advance bank date. Netting that remainder against the
    replacement rows again would count the prepayment twice.
    """
    settled = dict.fromkeys(_WATERFALL_COMPONENT_FIELDS, 0)
    # Same-day regular installments are settled before an advance on that date.
    ordered = sorted(
        prior_payments,
        key=lambda item: (
            item.value_date,
            item.payment_type == OriginatorImportPaymentType.REPAYMENT_IN_ADVANCE,
        ),
    )
    for prior in ordered:
        if prior.payment_type != OriginatorImportPaymentType.REPAYMENT_IN_ADVANCE:
            for field in _WATERFALL_COMPONENT_FIELDS:
                settled[field] += int(getattr(prior, field))
            continue
        rows_due = [row for row in rows if row.due_date <= prior.value_date]
        for field in _WATERFALL_COMPONENT_FIELDS:
            overdue = max(0, sum(int(getattr(row, field)) for row in rows_due) - settled[field])
            settled[field] += min(int(getattr(prior, field)), overdue)
    return settled


def _originator_payment_waterfall(
    *,
    loan_import: OriginatorLoanImport,
    payment: Any,
    outstanding_principal_minor: int,
) -> PaymentWaterfallAllocation:
    rows = list(loan_import.schedule_rows.order_by("due_date", "installment_number", "id"))
    prior_payments = list(loan_import.payment_rows.order_by("value_date", "reference", "id"))
    due_rows = [row for row in rows if row.due_date <= payment.value_date]
    if payment.payment_type == "regular" and not any(
        row.due_date == payment.value_date for row in due_rows
    ):
        next_rows = [row for row in rows if row.due_date > payment.value_date]
        if next_rows and (next_rows[0].due_date - payment.value_date).days <= 1:
            due_rows.append(next_rows[0])

    settled = _schedule_amounts_settled(rows=rows, prior_payments=prior_payments)
    fee_due = max(0, sum(int(row.fee_minor) for row in due_rows) - settled["fee_minor"])
    penalty_due = max(0, sum(int(row.penalty_minor) for row in due_rows) - settled["penalty_minor"])
    interest_due = max(
        0, sum(int(row.interest_minor) for row in due_rows) - settled["interest_minor"]
    )

    if payment.payment_type == "repayment_in_advance":
        containing = [
            row for row in rows if row.accrual_start_date <= payment.value_date < row.due_date
        ]
        if containing:
            row = containing[-1]
            # An earlier advance in this period already collected interest up to its bank
            # date; the replacement row's interest accrues only from that date.
            accrual_start = max(
                [
                    row.accrual_start_date,
                    *(
                        prior.value_date
                        for prior in prior_payments
                        if prior.payment_type == OriginatorImportPaymentType.REPAYMENT_IN_ADVANCE
                        and row.accrual_start_date <= prior.value_date <= payment.value_date
                    ),
                ]
            )
            period_days = max(1, (row.due_date - accrual_start).days)
            elapsed_days = max(0, (payment.value_date - accrual_start).days)
            prorated_interest = int(
                (
                    Decimal(int(row.interest_minor)) * Decimal(elapsed_days) / Decimal(period_days)
                ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )
            interest_due = max(
                interest_due,
                max(
                    0,
                    sum(int(item.interest_minor) for item in due_rows)
                    + prorated_interest
                    - settled["interest_minor"],
                ),
            )
        principal_due = outstanding_principal_minor
    else:
        principal_due = min(
            outstanding_principal_minor,
            max(
                0,
                sum(int(row.principal_minor) for row in due_rows) - settled["principal_minor"],
            ),
        )

    try:
        allocation = allocate_payment_waterfall(
            int(payment.total_minor),
            PaymentWaterfallObligations(
                costs_minor=fee_due,
                penalty_minor=penalty_due,
                interest_minor=interest_due,
                principal_minor=principal_due,
            ),
        )
    except PaymentWaterfallError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    actual = (
        int(payment.fee_minor),
        int(payment.penalty_minor),
        int(payment.interest_minor),
        int(payment.principal_minor),
    )
    expected = (
        allocation.costs_minor,
        allocation.penalty_minor,
        allocation.interest_minor,
        allocation.principal_minor,
    )
    if actual != expected:
        raise OriginatorClaimsValidationError(
            "Imported repayment split violates the universal payment waterfall. "
            "Apply Garanta legal costs/recovery fee first, then penalty, interest, "
            "and principal."
        )
    return allocation


def _boundary_components_remaining(profile: OriginatorLoanProfile) -> dict[str, int]:
    """Unpaid boundary components belong to the LO, not to active investor holdings."""
    components = {f"{name}_minor": 0 for name in ("principal", "interest", "penalty")}
    activation = OriginatorSubscriptionActivation.objects.filter(loan_profile=profile).first()
    if activation is None or activation.metadata.get("activation_mode") != "funding_close":
        return components
    boundary = activation.metadata.get("boundary_installment")
    if not boundary:
        # 18.7: an offer priced with accrued interest has no boundary installment (found with
        # the audit S6-3 test: its first payment failed here).
        return components
    paid = list(
        OriginatorBorrowerRepayment.objects.filter(loan_profile=profile).values_list(
            "metadata", flat=True
        )
    )
    return {
        key: max(
            0,
            int(boundary.get(key, 0))
            - sum(int(item.get("boundary_components", {}).get(key, 0)) for item in paid),
        )
        for key in components
    }


def _originator_repayment_plan(
    *,
    holdings: list[Any],
    originator_principal_minor: int,
    skin_in_the_game_bps: int,
    principal_minor: int,
    interest_minor: int,
    penalty_minor: int,
    value_date: date,
    accrual_start_date: date,
    currency: str,
    distribution_model: str = OriginatorDistributionModel.LEGACY_YIELD_V1,
    investor_interest_participation_bps: int = 10_000,
    investor_penalty_participation_bps: int = 10_000,
    boundary_principal_remaining_minor: int = 0,
    boundary_interest_minor: int = 0,
    boundary_penalty_minor: int = 0,
) -> tuple[list[OriginatorRepaymentPlanLine], dict[str, int]]:
    holding_principals = [int(holding.current_principal_minor) for holding in holdings]
    boundary_principal_minor = min(principal_minor, boundary_principal_remaining_minor)
    participating_originator_principal = (
        originator_principal_minor - boundary_principal_remaining_minor
    )
    if participating_originator_principal < 0:
        raise OriginatorClaimsValidationError("Boundary principal exceeds LO ownership.")
    principal_weights = [*holding_principals, participating_originator_principal]
    principal_parts, retained_after_minor = _allocate_principal_with_retention(
        holding_principals=holding_principals,
        originator_principal_minor=participating_originator_principal,
        skin_in_the_game_bps=skin_in_the_game_bps,
        principal_minor=principal_minor - boundary_principal_minor,
        currency=currency,
    )
    principal_parts[-1] = Money(
        principal_parts[-1].amount_minor + boundary_principal_minor, currency
    )
    total_principal = sum(principal_weights)
    if distribution_model == OriginatorDistributionModel.PAR_COMPONENT_V2:
        investor_principal = sum(holding_principals)
        investor_interest_pool = _component_pool_minor(
            component_minor=interest_minor - boundary_interest_minor,
            investor_principal_minor=investor_principal,
            total_principal_minor=total_principal,
            participation_bps=_participation_bps(
                investor_interest_participation_bps,
                "Investor interest participation",
            ),
        )
        investor_penalty_pool = _component_pool_minor(
            component_minor=penalty_minor - boundary_penalty_minor,
            investor_principal_minor=investor_principal,
            total_principal_minor=total_principal,
            participation_bps=_participation_bps(
                investor_penalty_participation_bps,
                "Investor penalty participation",
            ),
        )
        investor_interest_parts = (
            [
                part.amount_minor
                for part in allocate_by_weights(
                    Money(investor_interest_pool, currency),
                    holding_principals,
                )
            ]
            if investor_interest_pool > 0 and investor_principal > 0
            else [0 for _holding in holdings]
        )
        investor_penalty_parts = (
            [
                part.amount_minor
                for part in allocate_by_weights(
                    Money(investor_penalty_pool, currency),
                    holding_principals,
                )
            ]
            if investor_penalty_pool > 0 and investor_principal > 0
            else [0 for _holding in holdings]
        )
        originator_interest_minor = interest_minor - investor_interest_pool
        originator_penalty_minor = penalty_minor - investor_penalty_pool
    else:
        penalty_parts = allocate_by_weights(Money(penalty_minor, currency), principal_weights)
        investor_penalty_parts = [part.amount_minor for part in penalty_parts[:-1]]
        originator_penalty_minor = penalty_parts[-1].amount_minor
        full_period_days = max(0, (value_date - accrual_start_date).days)
        investor_interest_numerators: list[int] = []
        for holding, holding_principal in zip(holdings, holding_principals, strict=True):
            entitlement_start = (
                holding.economic_entitlement_start_at or holding.assignment_effective_at
            )
            assignment_date = business_date(cast(datetime, entitlement_start))
            eligible_days = max(
                0,
                (value_date - max(accrual_start_date, assignment_date)).days,
            )
            investor_interest_numerators.append(holding_principal * eligible_days)
        if full_period_days > 0:
            interest_denominator = total_principal * full_period_days
        else:
            interest_denominator = total_principal
            investor_interest_numerators = holding_principals
        investor_interest_parts = _allocate_proportional_entitlement(
            total_minor=interest_minor,
            numerators=investor_interest_numerators,
            denominator=interest_denominator,
        )
        originator_interest_minor = interest_minor - sum(investor_interest_parts)

    plan: list[OriginatorRepaymentPlanLine] = []
    for index, holding in enumerate(holdings):
        before = holding_principals[index]
        principal_part = principal_parts[index].amount_minor
        if principal_part > before:
            raise OriginatorClaimsValidationError(
                "Repayment principal allocation exceeds an investor holding."
            )
        interest_part = investor_interest_parts[index]
        penalty_part = investor_penalty_parts[index]
        amount = principal_part + interest_part + penalty_part
        if amount <= 0:
            continue
        plan.append(
            OriginatorRepaymentPlanLine(
                holding=holding,
                investor_user_id=str(holding.investor_user_id),
                principal_minor=principal_part,
                interest_minor=interest_part,
                penalty_minor=penalty_part,
                amount_minor=amount,
                principal_before_minor=before,
                principal_after_minor=before - principal_part,
            )
        )
    originator_components = {
        "principal_minor": principal_parts[-1].amount_minor,
        "interest_minor": originator_interest_minor,
        "penalty_minor": originator_penalty_minor,
        "fee_minor": 0,
    }
    if originator_principal_minor - originator_components["principal_minor"] < retained_after_minor:
        raise OriginatorClaimsValidationError(
            "Repayment would breach the declared skin-in-the-game floor."
        )
    if sum(line.amount_minor for line in plan) + sum(originator_components.values()) != (
        principal_minor + interest_minor + penalty_minor
    ):
        raise OriginatorClaimsValidationError(
            "Originator repayment distribution does not reconcile."
        )
    return plan, originator_components


def _allocate_proportional_entitlement(
    *,
    total_minor: int,
    numerators: list[int],
    denominator: int,
) -> list[int]:
    if total_minor <= 0:
        return [0 for _ in numerators]
    if denominator <= 0 or any(value < 0 for value in numerators):
        raise OriginatorClaimsValidationError("Interest entitlement weights are invalid.")
    numerator_total = sum(numerators)
    if numerator_total > denominator:
        raise OriginatorClaimsValidationError(
            "Investor interest entitlement exceeds the full accrual period."
        )
    raw = [total_minor * value for value in numerators]
    parts = [value // denominator for value in raw]
    target_total = (2 * total_minor * numerator_total + denominator) // (2 * denominator)
    remainder_count = target_total - sum(parts)
    ranked = sorted(
        range(len(numerators)),
        key=lambda index: (-(raw[index] % denominator), index),
    )
    for index in ranked[:remainder_count]:
        parts[index] += 1
    return parts


def _record_originator_holding_repayment(
    *,
    actor: Model,
    repayment_id: str,
    line: OriginatorRepaymentPlanLine,
) -> None:
    holding = cast(Any, line.holding)
    previous_status = str(holding.status)
    holding.current_principal_minor = line.principal_after_minor
    if line.principal_after_minor == 0:
        holding.status = "closed"
    holding.save(update_fields=["current_principal_minor", "status", "updated_at"])
    event_model = apps.get_model("holdings", "InvestorLoanHoldingEvent")
    event_model.objects.create(
        holding=holding,
        loan_id=holding.loan_id,
        investor_user_id=holding.investor_user_id,
        event_type=("closed" if line.principal_after_minor == 0 else "principal_updated"),
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=str(holding.status),
        note="Originator-loan borrower repayment distribution.",
        metadata={
            "originator_repayment_id": repayment_id,
            "principal_repaid_minor": line.principal_minor,
            "current_principal_before_minor": line.principal_before_minor,
            "current_principal_after_minor": line.principal_after_minor,
        },
    )


@transaction.atomic
def record_originator_borrower_repayment(
    command: RecordOriginatorBorrowerRepaymentCommand,
) -> OriginatorBorrowerRepayment:
    _require_admin(command.actor)
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    source_sha256 = hashlib.sha256(command.csv_content.encode("utf-8")).hexdigest()
    fingerprint = _repayment_request_fingerprint(command, source_sha256=source_sha256)
    existing = _existing_originator_repayment(
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    profile = _locked_profile_for_loan(
        command.loan_id,
        "loan__currency",
        "originator",
        "current_import",
    )
    existing_after_lock = _existing_originator_repayment(
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
    )
    if existing_after_lock is not None:
        return existing_after_lock
    loan = cast(Any, profile.loan)
    if loan.status not in {"active", "late", "defaulted"}:
        raise OriginatorClaimsValidationError(
            "Only active, late, or defaulted originator loans accept repayments."
        )
    current_import = profile.current_import
    if current_import is None:
        raise OriginatorClaimsValidationError("Originator loan has no current import.")
    if command.value_date > command.as_of_date:
        raise OriginatorClaimsValidationError(
            "Replacement schedule as-of date cannot precede the repayment value date."
        )
    today = business_date(now_utc())
    for label, value in (
        ("Value date", command.value_date),
        ("Booking date", command.booking_date),
        ("Import as-of date", command.as_of_date),
    ):
        if value > today:
            raise OriginatorClaimsValidationError(
                f"{label} cannot be in the future: {value.isoformat()} is after today "
                f"({today.isoformat()}, Europe/Zurich)."
            )
    if _is_par_subscription(profile):
        close = OriginatorFundingRoundClose.objects.filter(loan_profile=profile).first()
        if close is not None:
            close_date = date.fromisoformat(str(close.metadata["as_of_date"]))
            if command.value_date < close_date:
                raise OriginatorClaimsValidationError(
                    "The payment predates funding close. A funding-period asset change "
                    "requires a reviewed correction, not a post-close repayment."
                )
    try:
        parsed = parse_originator_import_csv(
            csv_content=command.csv_content,
            original_principal_minor=int(loan.original_principal_minor),
            as_of_date=command.as_of_date,
            repayment_type=str(loan.repayment_type),
            interest_only_months=int(loan.interest_only_months),
        )
    except OriginatorImportValidationError as exc:
        raise OriginatorClaimsValidationError(str(exc)) from exc
    previous_payments = {
        row.reference: _payment_signature(row) for row in current_import.payment_rows.all()
    }
    parsed_payments = {row.reference: row for row in parsed.payment_rows}
    for reference, signature in previous_payments.items():
        replacement = parsed_payments.get(reference)
        if replacement is None or _payment_signature(replacement) != signature:
            raise OriginatorClaimsValidationError(
                "Replacement CSV must preserve every previously imported payment exactly."
            )
    added_references = sorted(set(parsed_payments) - set(previous_payments))
    payment_reference = _required(command.payment_reference, "Payment reference")
    if added_references != [payment_reference]:
        raise OriginatorClaimsValidationError(
            "Replacement CSV must add exactly the repayment reference being recorded."
        )
    payment = parsed_payments[payment_reference]
    if payment.value_date != command.value_date:
        raise OriginatorClaimsValidationError(
            "CSV payment value date must match the declared bank value date."
        )
    if (
        _is_par_subscription(profile)
        and payment.payment_type == OriginatorImportPaymentType.REGULAR
    ):
        schedule_fields = (
            "installment_number",
            "accrual_start_date",
            "due_date",
            "opening_principal_minor",
            "principal_minor",
            "interest_minor",
            "penalty_minor",
            "fee_minor",
            "total_minor",
            "closing_principal_minor",
        )
        previous_schedule = {
            tuple(getattr(row, field) for field in schedule_fields)
            for row in current_import.schedule_rows.all()
        }
        replacement_schedule = {
            tuple(getattr(row, field) for field in schedule_fields) for row in parsed.schedule_rows
        }
        if previous_schedule != replacement_schedule:
            raise OriginatorClaimsValidationError(
                "A regular repayment must preserve the agreed loan schedule. "
                "Use the repayment-in-advance flow for an actual principal prepayment."
            )
    before_principal = int(profile.current_outstanding_principal_minor)
    waterfall = _originator_payment_waterfall(
        loan_import=current_import,
        payment=payment,
        outstanding_principal_minor=before_principal,
    )
    expected_after = before_principal - payment.principal_minor
    if expected_after < 0 or parsed.current_outstanding_principal_minor != expected_after:
        raise OriginatorClaimsValidationError(
            "Replacement CSV outstanding principal does not reconcile to this repayment."
        )
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    holdings = list(
        holding_model.objects.select_for_update()
        .filter(loan_id=loan.id, status="active", current_principal_minor__gt=0)
        .order_by("assignment_effective_at", "created_at", "id")
    )
    holding_total = sum(int(holding.current_principal_minor) for holding in holdings)
    if holding_total + int(profile.unsold_principal_minor) != before_principal:
        raise OriginatorClaimsValidationError(
            "Investor holdings and originator principal do not reconcile to the loan."
        )
    accrual_start = _repayment_accrual_start(
        loan_import=current_import,
        value_date=command.value_date,
    )
    boundary_remaining = _boundary_components_remaining(profile)
    boundary_components = {
        key: min(int(getattr(payment, key)), amount) for key, amount in boundary_remaining.items()
    }
    plan, originator_components = _originator_repayment_plan(
        holdings=holdings,
        originator_principal_minor=int(profile.unsold_principal_minor),
        skin_in_the_game_bps=int(loan.skin_in_the_game_bps),
        principal_minor=payment.principal_minor,
        interest_minor=payment.interest_minor,
        penalty_minor=payment.penalty_minor,
        value_date=command.value_date,
        accrual_start_date=accrual_start,
        currency=str(loan.currency_id),
        distribution_model=str(profile.distribution_model),
        investor_interest_participation_bps=int(profile.investor_interest_participation_bps),
        investor_penalty_participation_bps=int(profile.investor_penalty_participation_bps),
        boundary_principal_remaining_minor=boundary_remaining["principal_minor"],
        boundary_interest_minor=boundary_components["interest_minor"],
        boundary_penalty_minor=boundary_components["penalty_minor"],
    )
    originator_principal_before = int(profile.unsold_principal_minor)
    originator_principal_after = (
        originator_principal_before - originator_components["principal_minor"]
    )
    if originator_principal_after < 0:
        raise OriginatorClaimsValidationError(
            "Repayment principal allocation exceeds the originator-owned portion."
        )
    originator_payable = sum(originator_components.values())
    platform_costs_minor = waterfall.costs_minor
    investor_distributed = sum(line.amount_minor for line in plan)
    repayment_id = _operation_uuid(
        "originator-borrower-repayment",
        f"{command.loan_id}:{idempotency_key}",
    )
    ledger = import_module("backend.apps.ledger.services")
    ledger_result = ledger.declare_originator_borrower_repayment_ledger(
        ledger.DeclareOriginatorBorrowerRepaymentLedgerCommand(
            actor=command.actor,
            repayment_id=str(repayment_id),
            loan_id=str(loan.id),
            originator_id=str(profile.originator_id),
            amount_minor=payment.total_minor,
            originator_payable_minor=originator_payable,
            platform_costs_minor=platform_costs_minor,
            currency=str(loan.currency_id),
            booking_date=command.booking_date,
            value_date=command.value_date,
            collection_account_identifier=command.collection_account_identifier,
            payer_name=command.payer_name,
            payer_account_identifier=command.payer_account_identifier,
            bank_reference=command.bank_reference,
            payment_reference=command.bank_payment_reference,
            evidence_reference=command.evidence_reference,
            notes=command.notes,
            source_type="originator_borrower_repayment",
            source_id=str(repayment_id),
            distribution_lines=[
                ledger.OriginatorRepaymentCreditLineCommand(
                    investor_user_id=line.investor_user_id,
                    holding_id=str(line.holding.pk),
                    amount_minor=line.amount_minor,
                    principal_minor=line.principal_minor,
                    interest_minor=line.interest_minor,
                    penalty_minor=line.penalty_minor,
                    metadata={"payment_reference": payment_reference},
                )
                for line in plan
            ],
            idempotency_key=f"originator-repayment-bank:{idempotency_key}",
        )
    )
    revision = profile.schedule_revision + 1
    loan_import = _persist_import_revision(
        actor=command.actor,
        loan=loan,
        revision=revision,
        parsed=parsed,
        as_of_date=command.as_of_date,
        source_filename=command.source_filename,
        csv_content=command.csv_content,
        validation_summary={
            "maturity_date": parsed.maturity_date.isoformat(),
            "recorded_payment_reference": payment_reference,
            "previous_revision": profile.schedule_revision,
        },
    )
    repayment = OriginatorBorrowerRepayment.objects.create(
        id=repayment_id,
        loan_profile=profile,
        loan_import=loan_import,
        payment_reference=payment.reference,
        payment_type=payment.payment_type,
        currency=loan.currency,
        principal_minor=payment.principal_minor,
        interest_minor=payment.interest_minor,
        penalty_minor=payment.penalty_minor,
        fee_minor=payment.fee_minor,
        amount_minor=payment.total_minor,
        investor_distributed_minor=investor_distributed,
        originator_payable_minor=originator_payable,
        platform_costs_minor=platform_costs_minor,
        principal_before_minor=before_principal,
        principal_after_minor=expected_after,
        originator_principal_before_minor=originator_principal_before,
        originator_principal_after_minor=originator_principal_after,
        booking_date=command.booking_date,
        value_date=command.value_date,
        bank_operation=ledger_result.bank_operation,
        journal_entry=ledger_result.journal_entry,
        created_by_admin_id=command.actor.pk,
        evidence_reference=command.evidence_reference.strip(),
        notes=command.notes.strip(),
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        metadata={
            "accrual_start_date": accrual_start.isoformat(),
            "schedule_revision": revision,
            "originator_components": originator_components,
            "boundary_components": boundary_components,
            "payment_waterfall_version": PAYMENT_WATERFALL_VERSION,
            "payment_waterfall_order": list(PAYMENT_WATERFALL_ORDER),
            "platform_costs_minor": platform_costs_minor,
            "distribution_model": profile.distribution_model,
            "investor_interest_participation_bps": int(profile.investor_interest_participation_bps),
            "investor_penalty_participation_bps": int(profile.investor_penalty_participation_bps),
        },
    )
    credit_by_index = {credit.line_index: credit for credit in ledger_result.balance_credits}
    distribution_records: list[InvestorOriginatorRepaymentDistributionLine] = []
    for index, line in enumerate(plan):
        credit = credit_by_index[index]
        _record_originator_holding_repayment(
            actor=command.actor,
            repayment_id=str(repayment.id),
            line=line,
        )
        distribution_records.append(
            InvestorOriginatorRepaymentDistributionLine(
                repayment=repayment,
                holding=line.holding,
                investor_user_id=line.investor_user_id,
                currency=loan.currency,
                balance_lot=credit.balance_lot,
                amount_minor=line.amount_minor,
                principal_minor=line.principal_minor,
                interest_minor=line.interest_minor,
                penalty_minor=line.penalty_minor,
                current_principal_before_minor=line.principal_before_minor,
                current_principal_after_minor=line.principal_after_minor,
                metadata={"payment_reference": payment_reference},
            )
        )
    InvestorOriginatorRepaymentDistributionLine.objects.bulk_create(distribution_records)
    profile.current_import = loan_import
    profile.schedule_revision = revision
    profile.current_outstanding_principal_minor = expected_after
    profile.unsold_principal_minor = originator_principal_after
    profile.maturity_date = parsed.maturity_date
    profile_fields = [
        "current_import",
        "schedule_revision",
        "current_outstanding_principal_minor",
        "unsold_principal_minor",
        "maturity_date",
        "updated_at",
    ]
    previous_status = str(loan.status)
    if expected_after == 0:
        loan.status = "repaid"
        profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
        profile.closed_at = now_utc()
        profile.close_reason = "repaid"
        profile_fields.extend(["opportunity_status", "closed_at", "close_reason"])
    elif parsed.maturity_date <= command.as_of_date + timedelta(days=30):
        profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
        profile.closed_at = now_utc()
        profile.close_reason = "within_30_days_of_maturity"
        profile_fields.extend(["opportunity_status", "closed_at", "close_reason"])
    elif (
        profile.opportunity_status == OriginatorOpportunityStatus.OPEN
        and originator_sellable_principal_minor(profile) == 0
    ):
        profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
        profile.closed_at = now_utc()
        profile.close_reason = "skin_in_the_game_floor_reached"
        profile_fields.extend(["opportunity_status", "closed_at", "close_reason"])
    profile.save(update_fields=profile_fields)
    investor_principal_repaid = sum(line.principal_minor for line in plan)
    loan.committed_principal_minor -= investor_principal_repaid
    if loan.committed_principal_minor < 0:
        raise OriginatorClaimsValidationError(
            "Repayment would underflow committed investor principal."
        )
    future_rows = [row for row in parsed.schedule_rows if row.due_date > command.as_of_date]
    loan.schedule_version = revision
    loan.total_scheduled_principal_minor = sum(row.principal_minor for row in future_rows)
    loan.total_scheduled_interest_minor = sum(row.interest_minor for row in future_rows)
    loan.save(
        update_fields=[
            "status",
            "committed_principal_minor",
            "schedule_version",
            "total_scheduled_principal_minor",
            "total_scheduled_interest_minor",
            "updated_at",
        ]
    )
    loan_event_model = apps.get_model("loans", "LoanEvent")
    loan_event_model.objects.create(
        loan=loan,
        event_type=("servicing_status_changed" if previous_status != loan.status else "updated"),
        actor_user_id=command.actor.pk,
        actor_account_type=str(getattr(command.actor, "account_type", "")),
        previous_status=previous_status,
        new_status=str(loan.status),
        note="Originator-loan borrower repayment recorded.",
        metadata={
            "originator_repayment_id": str(repayment.id),
            "payment_reference": payment_reference,
            "schedule_revision": revision,
        },
    )
    secondary = import_module("backend.apps.secondary_market.services")
    secondary.refresh_open_secondary_market_listings_for_loan(
        actor=command.actor,
        loan=loan,
        as_of_date=command.value_date,
        source_type="originator_borrower_repayment",
        source_id=str(repayment.id),
    )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.REPAYMENT_RECORDED,
        originator=profile.originator,
        loan_id=loan.id,
        metadata={
            "repayment_id": str(repayment.id),
            "payment_reference": payment_reference,
            "amount_minor": payment.total_minor,
            "investor_distributed_minor": investor_distributed,
            "originator_payable_minor": originator_payable,
            "schedule_revision": revision,
        },
    )
    email_totals: dict[str, dict[str, int]] = {}
    for distribution in distribution_records:
        totals = email_totals.setdefault(
            str(distribution.investor_user_id),
            {"amount_minor": 0, "principal_minor": 0, "interest_minor": 0, "penalty_minor": 0},
        )
        totals["amount_minor"] += int(distribution.amount_minor)
        totals["principal_minor"] += int(distribution.principal_minor)
        totals["interest_minor"] += int(distribution.interest_minor)
        totals["penalty_minor"] += int(distribution.penalty_minor)
    for investor_user_id, totals in email_totals.items():
        repayment_currency = str(loan.currency_id)
        total_display = format_amount_minor(totals["amount_minor"], repayment_currency)
        principal_display = format_amount_minor(totals["principal_minor"], repayment_currency)
        interest_display = format_amount_minor(totals["interest_minor"], repayment_currency)
        penalty_display = format_amount_minor(totals["penalty_minor"], repayment_currency)
        _enqueue_investor_email(
            investor_user_id=investor_user_id,
            topic="email.originator_claim_repayment_credited",
            subject="BANXUM loan claim repayment credited",
            body_text=(
                f"A borrower repayment for {loan.title} was credited to your BANXUM balance.\n"
                f"Total credited: {total_display}.\n"
                f"Principal: {principal_display}.\n"
                f"Interest: {interest_display}.\n"
                f"Penalty: {penalty_display}.\n"
                f"Value date: {command.value_date.isoformat()}."
            ),
            template_key="originator_claim.repayment_credited.v1",
            idempotency_key=(f"originator-repayment-email:{repayment.id}:{investor_user_id}"),
            metadata={
                "repayment_id": str(repayment.id),
                "loan_id": str(loan.id),
                "loan_title": str(loan.title),
                "currency": str(loan.currency_id),
                **totals,
                "value_date": command.value_date.isoformat(),
            },
        )
    return cast(OriginatorBorrowerRepayment, repayment)


@dataclass(frozen=True, slots=True)
class ConfirmClaimPurchaseAnnexCommand:
    actor: Model
    loan_id: str
    annex_reference: str
    annex_signed_on: date


ANNEX_NOT_CONFIRMED_MESSAGE = (
    'The Claim Purchase Annex of {title} is not confirmed. Record "Claim Purchase Annex '
    'signed, formalities done" with its reference and date before closing or paying the round.'
)


def confirm_claim_purchase_annex(
    command: ConfirmClaimPurchaseAnnexCommand,
) -> OriginatorLoanProfile:
    """Register 04.19: record that the Claim Purchase Annex is signed and its formalities done.

    Recorded once for each funding round (Loan Originator loan). A repeat with the same reference
    and date returns the record; a different one is refused (the record is evidence).
    """
    _require_admin(command.actor)
    reference = _required(command.annex_reference, "Annex reference")
    if len(reference) > 128:
        raise OriginatorClaimsValidationError(
            "The Annex reference can have at most 128 characters."
        )
    today = business_date(now_utc())
    if command.annex_signed_on > today:
        raise OriginatorClaimsValidationError(
            f"The Annex signature date cannot be in the future (today is {today.isoformat()})."
        )
    with transaction.atomic():
        profile = _locked_profile_for_loan(command.loan_id, "originator")
        if not _is_par_subscription(profile):
            raise OriginatorClaimsValidationError(
                "Only a Loan Originator funding round (subscription) has a Claim Purchase Annex."
            )
        if profile.opportunity_status == OriginatorOpportunityStatus.DRAFT:
            raise OriginatorClaimsValidationError(
                "Publish the final loan revision before confirming its Claim Purchase Annex."
            )
        if profile.annex_confirmed_at is not None:
            if (
                profile.annex_reference == reference
                and profile.annex_signed_on == command.annex_signed_on
            ):
                return profile
            raise OriginatorClaimsValidationError(
                "The Claim Purchase Annex is already confirmed for this loan "
                f"({profile.annex_reference}, signed {profile.annex_signed_on})."
            )
        profile.annex_reference = reference
        profile.annex_signed_on = command.annex_signed_on
        profile.annex_confirmed_at = now_utc()
        profile.annex_confirmed_by_admin_id = command.actor.pk
        profile.save(
            update_fields=[
                "annex_reference",
                "annex_signed_on",
                "annex_confirmed_at",
                "annex_confirmed_by_admin_id",
                "updated_at",
            ]
        )
        _record_event(
            actor=command.actor,
            event_type=OriginatorClaimEventType.CLAIM_PURCHASE_ANNEX_CONFIRMED,
            originator=profile.originator,
            loan_id=profile.loan_id,
            metadata={
                "annex_reference": reference,
                "annex_signed_on": command.annex_signed_on.isoformat(),
                "originator_id": str(profile.originator_id),
                "loan_import_id": str(profile.current_import_id),
                "schedule_revision": profile.schedule_revision,
            },
        )
    return profile


def _annex_missing(profile: OriginatorLoanProfile) -> bool:
    """Register 04.19: a subscription round's purchases wait for the Annex confirmation."""
    return _is_par_subscription(profile) and profile.annex_confirmed_at is None


def list_outstanding_originator_settlements(*, actor: Model) -> list[dict[str, Any]]:
    _require_admin(actor)
    purchases = (
        OriginatorClaimPurchase.objects.filter(settlement_link__isnull=True)
        .select_related("loan_profile__originator", "currency")
        .order_by("purchased_at", "id")
    )
    grouped: dict[tuple[str, str], dict[str, Any]] = {}
    for purchase in purchases:
        key = (str(purchase.loan_profile.originator_id), str(purchase.currency_id))
        row = grouped.setdefault(
            key,
            {
                "originator_id": key[0],
                "originator_name": purchase.loan_profile.originator.legal_name,
                "currency": key[1],
                "amount_minor": 0,
                "purchase_amount_minor": 0,
                "servicing_amount_minor": 0,
                "purchase_count": 0,
                "repayment_count": 0,
                "purchase_ids": [],
                "repayment_ids": [],
                "oldest_purchased_at": purchase.purchased_at,
                "settlement_due_at": purchase.purchased_at + timedelta(days=5),
                "task_due_at": purchase.purchased_at + timedelta(days=3),
                "annex_missing_loan_ids": [],
            },
        )
        row["amount_minor"] += int(purchase.originator_payable_minor)
        row["purchase_amount_minor"] += int(purchase.originator_payable_minor)
        row["purchase_count"] += 1
        row["purchase_ids"].append(str(purchase.id))
        loan_key = str(purchase.loan_profile.loan_id)
        if _annex_missing(purchase.loan_profile) and loan_key not in row["annex_missing_loan_ids"]:
            row["annex_missing_loan_ids"].append(loan_key)
    repayments = (
        OriginatorBorrowerRepayment.objects.filter(
            settlement_link__isnull=True,
            originator_payable_minor__gt=0,
        )
        .select_related("loan_profile__originator", "currency")
        .order_by("created_at", "id")
    )
    for repayment in repayments:
        key = (str(repayment.loan_profile.originator_id), str(repayment.currency_id))
        row = grouped.setdefault(
            key,
            {
                "originator_id": key[0],
                "originator_name": repayment.loan_profile.originator.legal_name,
                "currency": key[1],
                "amount_minor": 0,
                "purchase_amount_minor": 0,
                "servicing_amount_minor": 0,
                "purchase_count": 0,
                "repayment_count": 0,
                "purchase_ids": [],
                "repayment_ids": [],
                "oldest_purchased_at": repayment.created_at,
                "settlement_due_at": repayment.created_at + timedelta(days=5),
                "task_due_at": repayment.created_at + timedelta(days=3),
                "annex_missing_loan_ids": [],
            },
        )
        row["amount_minor"] += int(repayment.originator_payable_minor)
        row["servicing_amount_minor"] += int(repayment.originator_payable_minor)
        row["repayment_count"] += 1
        row["repayment_ids"].append(str(repayment.id))
        if repayment.created_at < row["oldest_purchased_at"]:
            row["oldest_purchased_at"] = repayment.created_at
            row["settlement_due_at"] = repayment.created_at + timedelta(days=5)
            row["task_due_at"] = repayment.created_at + timedelta(days=3)
    return sorted(
        grouped.values(),
        key=lambda row: (row["oldest_purchased_at"], row["originator_name"]),
    )


def _settlement_request_fingerprint(
    command: FinalizeOriginatorSettlementCommand,
    *,
    purchase_ids: list[str],
    repayment_ids: list[str],
    amount_minor: int,
    purchase_amount_minor: int,
    servicing_amount_minor: int,
) -> str:
    return _quote_fingerprint(
        {
            "originator_id": str(command.originator_id),
            "currency": command.currency.strip().upper(),
            "purchase_ids": purchase_ids,
            "repayment_ids": repayment_ids,
            "amount_minor": amount_minor,
            "purchase_amount_minor": purchase_amount_minor,
            "servicing_amount_minor": servicing_amount_minor,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": command.idempotency_key.strip(),
        }
    )


def _existing_settlement(
    *,
    idempotency_key: str,
    expected_fingerprint: str | None = None,
) -> OriginatorSettlement | None:
    settlement = OriginatorSettlement.objects.filter(idempotency_key=idempotency_key).first()
    if settlement is None:
        return None
    if expected_fingerprint and settlement.request_fingerprint != expected_fingerprint:
        raise OriginatorClaimsValidationError(
            "Idempotency key was already used for a different originator settlement."
        )
    return cast(OriginatorSettlement, settlement)


@transaction.atomic
def finalize_originator_settlement(
    command: FinalizeOriginatorSettlementCommand,
) -> OriginatorSettlement:
    _require_admin(command.actor)
    idempotency_key = _required(command.idempotency_key, "Idempotency key")
    if len(idempotency_key) > 160:
        raise OriginatorClaimsValidationError("Idempotency key cannot exceed 160 characters.")
    currency_code = command.currency.strip().upper()
    requested_ids = sorted(
        {str(item).strip() for item in command.purchase_ids if str(item).strip()}
    )
    requested_repayment_ids = sorted(
        {str(item).strip() for item in command.repayment_ids if str(item).strip()}
    )
    existing = _existing_settlement(idempotency_key=idempotency_key)
    if existing is not None:
        # A retry must be the same request: the same items, amounts and bank data.
        # Otherwise the new items would look settled while they are not.
        replay_purchase_amount = sum(
            int(amount)
            for amount in OriginatorClaimPurchase.objects.filter(id__in=requested_ids).values_list(
                "originator_payable_minor", flat=True
            )
        )
        replay_servicing_amount = sum(
            int(amount)
            for amount in OriginatorBorrowerRepayment.objects.filter(
                id__in=requested_repayment_ids
            ).values_list("originator_payable_minor", flat=True)
        )
        replay_fingerprint = _settlement_request_fingerprint(
            command,
            purchase_ids=requested_ids,
            repayment_ids=requested_repayment_ids,
            amount_minor=replay_purchase_amount + replay_servicing_amount,
            purchase_amount_minor=replay_purchase_amount,
            servicing_amount_minor=replay_servicing_amount,
        )
        if existing.request_fingerprint != replay_fingerprint:
            raise OriginatorClaimsValidationError(
                "Idempotency key was already used for a different originator settlement."
            )
        return existing
    today = business_date(now_utc())
    for label, value in (
        ("Value date", command.value_date),
        ("Booking date", command.booking_date),
    ):
        if value > today:
            raise OriginatorClaimsValidationError(
                f"{label} cannot be in the future: {value.isoformat()} is after today "
                f"({today.isoformat()}, Europe/Zurich)."
            )
    originator = LoanOriginator.objects.select_for_update().filter(id=command.originator_id).first()
    if originator is None:
        raise OriginatorClaimsValidationError("Loan Originator does not exist.")
    if not requested_ids and not requested_repayment_ids:
        raise OriginatorClaimsValidationError(
            "At least one purchase or servicing repayment must be settled."
        )
    purchases = list(
        OriginatorClaimPurchase.objects.select_for_update()
        .select_related("loan_profile", "currency")
        .filter(id__in=requested_ids)
        .order_by("purchased_at", "id")
    )
    if len(purchases) != len(requested_ids):
        raise OriginatorClaimsValidationError("One or more settlement purchases do not exist.")
    for purchase in purchases:
        if str(purchase.loan_profile.originator_id) != str(originator.id):
            raise OriginatorClaimsValidationError(
                "All settlement purchases must belong to the selected Loan Originator."
            )
        if str(purchase.currency_id) != currency_code:
            raise OriginatorClaimsValidationError(
                "All settlement purchases must use the selected currency."
            )
        if OriginatorSettlementPurchase.objects.filter(purchase=purchase).exists():
            raise OriginatorClaimsValidationError("A selected purchase is already settled.")
        if _annex_missing(purchase.loan_profile):
            raise OriginatorClaimsValidationError(
                ANNEX_NOT_CONFIRMED_MESSAGE.format(
                    title=str(cast(Any, purchase.loan_profile.loan).title)
                )
            )
    repayments = list(
        OriginatorBorrowerRepayment.objects.select_for_update()
        .select_related("loan_profile", "currency")
        .filter(id__in=requested_repayment_ids)
        .order_by("created_at", "id")
    )
    if len(repayments) != len(requested_repayment_ids):
        raise OriginatorClaimsValidationError("One or more servicing repayments do not exist.")
    for repayment in repayments:
        if str(repayment.loan_profile.originator_id) != str(originator.id):
            raise OriginatorClaimsValidationError(
                "All servicing repayments must belong to the selected Loan Originator."
            )
        if str(repayment.currency_id) != currency_code:
            raise OriginatorClaimsValidationError(
                "All servicing repayments must use the selected currency."
            )
        if OriginatorSettlementRepayment.objects.filter(repayment=repayment).exists():
            raise OriginatorClaimsValidationError(
                "A selected servicing repayment is already settled."
            )
    purchase_amount_minor = sum(int(purchase.originator_payable_minor) for purchase in purchases)
    servicing_amount_minor = sum(
        int(repayment.originator_payable_minor) for repayment in repayments
    )
    amount_minor = purchase_amount_minor + servicing_amount_minor
    if amount_minor <= 0:
        raise OriginatorClaimsValidationError("Originator settlement amount must be positive.")
    fingerprint = _settlement_request_fingerprint(
        command,
        purchase_ids=requested_ids,
        repayment_ids=requested_repayment_ids,
        amount_minor=amount_minor,
        purchase_amount_minor=purchase_amount_minor,
        servicing_amount_minor=servicing_amount_minor,
    )
    existing = _existing_settlement(
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    settlement_id = _operation_uuid(
        "originator-settlement",
        f"{originator.id}:{idempotency_key}",
    )
    ledger = import_module("backend.apps.ledger.services")
    ledger_result = ledger.finalize_originator_settlement_ledger(
        ledger.FinalizeOriginatorSettlementLedgerCommand(
            actor=command.actor,
            settlement_id=str(settlement_id),
            originator_id=str(originator.id),
            amount_minor=amount_minor,
            purchase_amount_minor=purchase_amount_minor,
            servicing_amount_minor=servicing_amount_minor,
            currency=currency_code,
            booking_date=command.booking_date,
            value_date=command.value_date,
            collection_account_identifier=command.collection_account_identifier,
            payee_name=originator.settlement_account_name,
            payee_account_identifier=originator.settlement_iban,
            purchase_ids=requested_ids,
            repayment_ids=requested_repayment_ids,
            bank_reference=command.bank_reference,
            payment_reference=command.payment_reference,
            evidence_reference=command.evidence_reference,
            notes=command.notes,
            idempotency_key=f"originator-settlement-bank:{idempotency_key}",
        )
    )
    now = now_utc()
    try:
        with transaction.atomic():
            settlement = cast(
                OriginatorSettlement,
                OriginatorSettlement.objects.create(
                    id=settlement_id,
                    originator=originator,
                    currency_id=currency_code,
                    amount_minor=amount_minor,
                    purchase_amount_minor=purchase_amount_minor,
                    servicing_amount_minor=servicing_amount_minor,
                    purchase_count=len(purchases),
                    repayment_count=len(repayments),
                    bank_operation=ledger_result.bank_operation,
                    journal_entry=ledger_result.journal_entry,
                    settled_by_admin_id=command.actor.pk,
                    settled_at=now,
                    idempotency_key=idempotency_key,
                    request_fingerprint=fingerprint,
                    metadata={
                        "purchase_ids": requested_ids,
                        "repayment_ids": requested_repayment_ids,
                        "oldest_source_at": min(
                            [purchase.purchased_at for purchase in purchases]
                            + [repayment.created_at for repayment in repayments]
                        ).isoformat(),
                    },
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_settlement(
            idempotency_key=idempotency_key,
            expected_fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    OriginatorSettlementPurchase.objects.bulk_create(
        [
            OriginatorSettlementPurchase(
                settlement=settlement,
                purchase=purchase,
                amount_minor=purchase.originator_payable_minor,
            )
            for purchase in purchases
        ]
    )
    OriginatorSettlementRepayment.objects.bulk_create(
        [
            OriginatorSettlementRepayment(
                settlement=settlement,
                repayment=repayment,
                amount_minor=repayment.originator_payable_minor,
            )
            for repayment in repayments
        ]
    )
    _record_event(
        actor=command.actor,
        event_type=OriginatorClaimEventType.SETTLEMENT_RECORDED,
        originator=originator,
        metadata={
            "settlement_id": str(settlement.id),
            "currency": currency_code,
            "amount_minor": amount_minor,
            "purchase_amount_minor": purchase_amount_minor,
            "servicing_amount_minor": servicing_amount_minor,
            "purchase_count": len(purchases),
            "repayment_count": len(repayments),
            "bank_operation_id": str(ledger_result.bank_operation.id),
            "journal_entry_id": str(ledger_result.journal_entry.id),
        },
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    task = (
        apps.get_model("admin_ops", "AdminTask")
        .objects.filter(
            task_type="originator_settlement",
            related_object_type="LoanOriginatorSettlementQueue",
            related_object_id=f"{originator.id}:{currency_code}",
        )
        .first()
    )
    if task is not None and task.status not in {"resolved", "cancelled"}:
        admin_ops.update_admin_task(
            admin_ops.UpdateAdminTaskCommand(
                actor=command.actor,
                task_id=str(task.id),
                status="resolved",
                completion_note=f"Settled in batch {settlement.id}.",
            )
        )
    return settlement


def sync_originator_settlement_tasks(
    *,
    actor: Model,
    as_of: Any | None = None,
) -> list[Any]:
    _require_admin(actor)
    current = as_of or now_utc()
    admin_ops = import_module("backend.apps.admin_ops.services")
    task_model = apps.get_model("admin_ops", "AdminTask")
    tasks: list[Any] = []
    for row in list_outstanding_originator_settlements(actor=actor):
        if row["task_due_at"] > current:
            continue
        related_id = f"{row['originator_id']}:{row['currency']}"
        title = f"Settle {row['currency']} payable to {row['originator_name']}"
        notes = (
            f"{row['purchase_count']} unsettled claim purchases and "
            f"{row['repayment_count']} unsettled servicing receipts; "
            f"amount {row['amount_minor']} minor units. "
            f"Oldest unsettled source: {row['oldest_purchased_at'].isoformat()}. "
            "Settlement must occur no later than five calendar days after receipt."
        )
        task = task_model.objects.filter(
            task_type="originator_settlement",
            related_object_type="LoanOriginatorSettlementQueue",
            related_object_id=related_id,
        ).first()
        if task is None:
            task = admin_ops.create_admin_task(
                admin_ops.CreateAdminTaskCommand(
                    actor=actor,
                    task_type="originator_settlement",
                    title=title,
                    priority=("urgent" if row["settlement_due_at"] <= current else "high"),
                    due_at=row["settlement_due_at"],
                    notes=notes,
                    related_object_type="LoanOriginatorSettlementQueue",
                    related_object_id=related_id,
                )
            )
        elif task.status in {"resolved", "cancelled"}:
            task = admin_ops.update_admin_task(
                admin_ops.UpdateAdminTaskCommand(
                    actor=actor,
                    task_id=str(task.id),
                    status="open",
                    title=title,
                    priority=("urgent" if row["settlement_due_at"] <= current else "high"),
                    due_at=row["settlement_due_at"],
                    notes=notes,
                )
            )
        tasks.append(task)
    return tasks


def _open_originator_loan_default_review_task(
    *,
    actor: Model,
    loan: Any,
    profile: OriginatorLoanProfile,
    as_of_date: date,
    days_past_due: int,
    default_possible: bool = False,
) -> None:
    loan_import = profile.current_import
    first_outstanding = (
        loan_import.schedule_rows.filter(due_date__gt=loan_import.as_of_date)
        .order_by("due_date", "installment_number", "id")
        .first()
        if loan_import is not None
        else None
    )
    admin_ops = import_module("backend.apps.admin_ops.services")
    admin_ops.ensure_loan_default_review_task(
        admin_ops.EnsureLoanDefaultReviewTaskCommand(
            actor=actor,
            loan_id=str(loan.id),
            loan_title=str(loan.title),
            product_type=str(loan.product_type),
            currency=str(loan.currency_id),
            as_of_date=as_of_date,
            days_past_due=days_past_due,
            outstanding_minor=int(first_outstanding.total_minor) if first_outstanding else 0,
            triggering_due_date=first_outstanding.due_date if first_outstanding else None,
            default_possible=default_possible,
        )
    )


@transaction.atomic
def _scan_originator_profile_lifecycle(
    *,
    actor: Model,
    profile_id: str,
    as_of_date: date,
) -> dict[str, str] | None:
    loan_id = (
        OriginatorLoanProfile.objects.filter(id=profile_id)
        .values_list("loan_id", flat=True)
        .first()
    )
    if loan_id is None:
        return None
    loan_model = apps.get_model("loans", "Loan")
    loan = loan_model.objects.select_for_update().filter(id=loan_id).first()
    if loan is None:
        return None
    profile = _locked_profile_for_loan(
        str(loan_id),
        "originator",
        "current_import",
    )
    previous_loan_status = str(loan.status)
    days_past_due = _originator_days_past_due(
        profile,
        as_of_date=as_of_date,
    )
    if previous_loan_status in {"active", "late"}:
        # U33-DEC-09: the loan's own or the platform's Late / Default days.
        new_loan_status = servicing_status_for_days_past_due(
            days_past_due, loan_status_thresholds(loan)
        )
        if new_loan_status != previous_loan_status:
            loan.status = new_loan_status
            loan.save(update_fields=["status", "updated_at"])
            loan_event_model = apps.get_model("loans", "LoanEvent")
            loan_event_model.objects.create(
                loan=loan,
                event_type="servicing_status_changed",
                actor_user_id=actor.pk,
                actor_account_type=str(getattr(actor, "account_type", "")),
                previous_status=previous_loan_status,
                new_status=new_loan_status,
                note="Originator-loan servicing status scan.",
                metadata={
                    "as_of_date": as_of_date.isoformat(),
                    "days_past_due": days_past_due,
                },
            )
            _record_event(
                actor=actor,
                event_type=OriginatorClaimEventType.SERVICING_STATUS_CHANGED,
                originator=profile.originator,
                loan_id=profile.loan_id,
                metadata={
                    "previous_status": previous_loan_status,
                    "new_status": new_loan_status,
                    "as_of_date": as_of_date.isoformat(),
                    "days_past_due": days_past_due,
                },
            )
            secondary = import_module("backend.apps.secondary_market.services")
            secondary.refresh_open_secondary_market_listings_for_loan(
                actor=actor,
                loan=loan,
                as_of_date=as_of_date,
                source_type="originator_servicing_status_scan",
                source_id=(f"{profile.loan_id}:{new_loan_status}:{as_of_date.isoformat()}"),
            )
            if new_loan_status == "defaulted":
                _open_originator_loan_default_review_task(
                    actor=actor,
                    loan=loan,
                    profile=profile,
                    as_of_date=as_of_date,
                    days_past_due=days_past_due,
                )
            notify_loan_holders_of_status_change(
                loan=loan,
                new_status=new_loan_status,
                as_of_date=as_of_date,
                days_past_due=days_past_due,
            )
        # 18.6: Default is never automatic; from the Default days the admin is asked to decide.
        default_days = loan_status_thresholds(loan).default_days
        if str(loan.status) == "late" and days_past_due >= default_days:
            _open_originator_loan_default_review_task(
                actor=actor,
                loan=loan,
                profile=profile,
                as_of_date=as_of_date,
                days_past_due=days_past_due,
                default_possible=True,
            )

    # Subscription opportunities leave the marketplace at their funding close and
    # remain ACTIVE only as servicing records. Historical v1 rows retain the old
    # continuously quoted catalogue lifecycle below.
    if _is_par_subscription(profile):
        return None

    reason = ""
    if profile.is_on_hold:
        reason = "administrative_hold"
    elif profile.originator.status != LoanOriginatorStatus.ACTIVE:
        reason = "originator_not_active"
    elif profile.current_outstanding_principal_minor <= 0 or loan.status == "repaid":
        reason = "repaid"
    elif originator_sellable_principal_minor(profile) <= 0:
        reason = "skin_in_the_game_floor_reached"
    elif loan.status in {"late", "defaulted", "written_off", "cancelled"}:
        reason = f"loan_status_{loan.status}"
    elif loan.status != "active":
        reason = f"loan_not_active_{loan.status}"
    elif profile.maturity_date <= as_of_date + timedelta(days=30):
        reason = "maturity_within_30_days"
    if not reason or profile.opportunity_status != OriginatorOpportunityStatus.OPEN:
        return None
    profile.opportunity_status = OriginatorOpportunityStatus.CLOSED
    profile.closed_at = now_utc()
    profile.close_reason = reason
    profile.save(update_fields=["opportunity_status", "closed_at", "close_reason", "updated_at"])
    _record_event(
        actor=actor,
        event_type=OriginatorClaimEventType.OPPORTUNITY_CLOSED,
        originator=profile.originator,
        loan_id=profile.loan_id,
        metadata={"close_reason": reason, "as_of_date": as_of_date.isoformat()},
    )
    return {"loan_id": str(profile.loan_id), "reason": reason}


def _ensure_paused_round_task_if_paused(
    *,
    actor: Model,
    profile_id: str,
    as_of_date: date,
) -> dict[str, str] | None:
    profile = OriginatorLoanProfile.objects.select_related("loan").filter(id=profile_id).first()
    if profile is None or not _has_explicit_subscription_hold(profile, str(profile.loan.status)):
        return None
    loan = profile.loan
    admin_ops = import_module("backend.apps.admin_ops.services")
    task = admin_ops.ensure_paused_subscription_round_task(
        admin_ops.EnsurePausedSubscriptionRoundTaskCommand(
            actor=actor,
            loan_id=str(loan.id),
            loan_title=str(loan.title),
            currency=str(loan.currency_id),
            reserved_principal_minor=int(loan.committed_principal_minor),
            funding_deadline=profile.funding_deadline,
            hold_reason=str(profile.hold_reason),
        )
    )
    return {
        "loan_id": str(loan.id),
        "reason": "paused_round_awaiting_admin",
        "task_id": str(task.id),
        "as_of_date": as_of_date.isoformat(),
    }


def scan_originator_opportunity_lifecycle(
    *,
    actor: Model,
    as_of_date: date,
    limit: int = 1000,
) -> list[dict[str, str]]:
    _require_admin(actor)
    if as_of_date > business_date(now_utc()):
        raise OriginatorClaimsValidationError(
            "Funding resolution cannot run for a future date. Use the QA clock to advance time."
        )
    if limit < 1 or limit > 5000:
        raise OriginatorClaimsValidationError("Lifecycle scan limit must be between 1 and 5000.")
    profile_rows = (
        OriginatorLoanProfile.objects.filter(
            Q(opportunity_status=OriginatorOpportunityStatus.OPEN)
            | Q(
                opportunity_status=OriginatorOpportunityStatus.AWAITING_ACTIVATION,
                loan__status="funded",
            )
            | Q(loan__status__in=["active", "late", "funding_close_failed"])
        )
        .order_by("id")
        .values(
            "id",
            "loan_id",
            "distribution_model",
            "opportunity_status",
            "funding_deadline",
            "loan__status",
            "loan__committed_principal_minor",
            "is_on_hold",
            "entitlement_start_date",
            "pricing_rule",
            "price_next_due_date",
        )
        .iterator(chunk_size=limit)
    )
    closed: list[dict[str, str]] = []
    for row in profile_rows:
        is_subscription = row["distribution_model"] == OriginatorDistributionModel.PAR_COMPONENT_V2
        # 18.7 (F04): a due date before the settlement fails an accrued-interest offer.
        if (
            is_subscription
            and row["pricing_rule"] == OriginatorPricingRule.ACCRUED_INTEREST
            and row["opportunity_status"]
            in {OriginatorOpportunityStatus.OPEN, OriginatorOpportunityStatus.AWAITING_ACTIVATION}
            and row["loan__status"] in {"published", "funded", "funding_close_failed"}
            and row["price_next_due_date"] is not None
            and as_of_date >= row["price_next_due_date"]
        ):
            failed = fail_originator_offer_if_needed(
                actor=actor,
                loan_id=str(row["loan_id"]),
                cause=OFFER_FAILED_DUE_DATE,
                as_of_date=as_of_date,
            )
            if failed is not None:
                closed.append({"loan_id": str(row["loan_id"]), "reason": "offer_failed_due_date"})
                continue
        is_awaiting_activation = (
            is_subscription
            and row["opportunity_status"] == OriginatorOpportunityStatus.AWAITING_ACTIVATION
            and row["loan__status"] == "funded"
        )
        if is_awaiting_activation:
            failure_reason = "Explicit operational hold requires admin review."
            if not row["is_on_hold"]:
                try:
                    upgrade_closed_originator_subscription(actor=actor, loan_id=str(row["loan_id"]))
                    closed.append(
                        {"loan_id": str(row["loan_id"]), "reason": "legacy_subscription_upgraded"}
                    )
                    continue
                except Exception as exc:
                    failure_reason = str(exc).strip() or exc.__class__.__name__
            escalation = _escalate_legacy_subscription_upgrade(
                actor=actor,
                profile_id=str(row["id"]),
                as_of_date=as_of_date,
                failure_reason=failure_reason,
            )
            if escalation is not None:
                closed.append(escalation)
            continue
        deadline = row["funding_deadline"]
        is_expired_open_round = (
            is_subscription
            and row["opportunity_status"] == OriginatorOpportunityStatus.OPEN
            and row["loan__status"] in {"published", "funding_close_failed"}
            and deadline is not None
            and (as_of_date > deadline or row["loan__status"] == "funding_close_failed")
        )
        if is_expired_open_round and row["is_on_hold"]:
            paused_action = _ensure_paused_round_task_if_paused(
                actor=actor,
                profile_id=str(row["id"]),
                as_of_date=as_of_date,
            )
            if paused_action is not None:
                # A paused round waits for an admin decision. It is not a failure:
                # the daily job does not try to close it and sends no daily alert.
                closed.append(paused_action)
                continue
        if is_expired_open_round:
            loan_id = str(row["loan_id"])
            resolution_action = (
                "funding-deadline close"
                if int(row["loan__committed_principal_minor"] or 0) > 0
                else "empty-round cancellation"
            )
            try:
                if int(row["loan__committed_principal_minor"] or 0) > 0:
                    close_originator_subscription_round(
                        CloseOriginatorSubscriptionRoundCommand(
                            actor=actor,
                            loan_id=loan_id,
                            as_of_date=as_of_date,
                            close_reason="funding_deadline_reached",
                            idempotency_key=f"originator-round-deadline-close:{loan_id}",
                        )
                    )
                    closed.append({"loan_id": loan_id, "reason": "funding_deadline_reached"})
                else:
                    cancel_originator_subscription(
                        CancelOriginatorSubscriptionCommand(
                            actor=actor,
                            loan_id=loan_id,
                            reason="Funding period ended without an allocated subscription.",
                            investor_message=(
                                "The funding period ended before any balance was allocated. "
                                "No investor money was transferred to the Loan Originator."
                            ),
                            idempotency_key=f"originator-round-empty-cancel:{loan_id}",
                        )
                    )
                    closed.append({"loan_id": loan_id, "reason": "no_subscriptions"})
            except Exception as exc:
                closed.append(
                    mark_originator_funding_close_failed(
                        triggering_actor=actor,
                        loan_id=loan_id,
                        as_of_date=as_of_date,
                        resolution_action=resolution_action,
                        error=exc,
                    )
                )
            continue
        result = _scan_originator_profile_lifecycle(
            actor=actor,
            profile_id=str(row["id"]),
            as_of_date=as_of_date,
        )
        if result is not None:
            closed.append(result)
    return closed

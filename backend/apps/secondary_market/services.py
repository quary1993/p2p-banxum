from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import asdict, dataclass
from dataclasses import field as dataclass_field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from importlib import import_module
from typing import Any, cast

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import F, Max, Model, Q, Sum

from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    is_admin_actor,
    user_can_access_financial_features,
)
from backend.apps.platform_core.domain.investor_limit import (
    SWISS_INVESTOR_LIMIT_CODE,
    InvestorLimit,
    swiss_investor_limit_message,
)
from backend.apps.platform_core.domain.money import (
    Money,
    MoneyError,
    format_amount_minor,
    normalize_currency,
)
from backend.apps.platform_core.domain.time import business_date, now_utc, to_business_time
from backend.apps.platform_core.models import Currency
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    OutboxCommand,
    enqueue_outbox_message,
    record_domain_event,
)
from backend.apps.platform_core.services.sensitive_actions import (
    SECONDARY_MARKET_LISTING_ACTION,
    SECONDARY_MARKET_PURCHASE_ACTION,
    SensitiveActionPinError,
    SensitiveActionVerificationCommand,
    SensitiveActionVerificationError,
    verify_sensitive_action_code,
)
from backend.apps.secondary_market.models import (
    SecondaryMarketListing,
    SecondaryMarketListingEvent,
    SecondaryMarketListingEventType,
    SecondaryMarketListingPublicationType,
    SecondaryMarketListingStatus,
    SecondaryMarketPurchase,
)


class SecondaryMarketError(ValueError):
    pass


class SecondaryMarketAuthorizationError(SecondaryMarketError):
    pass


class SecondaryMarketValidationError(SecondaryMarketError):
    pass


SECONDARY_PRICE_CHANGED_CODE = "secondary_price_changed"
SECONDARY_PRICE_CHANGED_MESSAGE = (
    "The price of this listing changed. Review the new price and confirm again."
)


class SecondaryMarketPriceChangedError(SecondaryMarketValidationError):
    """The economics the buyer reviewed no longer match the price at settlement."""

    code = SECONDARY_PRICE_CHANGED_CODE

    def __init__(self, message: str = SECONDARY_PRICE_CHANGED_MESSAGE) -> None:
        super().__init__(message)


class SecondaryMarketSwissInvestorLimitError(SecondaryMarketValidationError):
    """The buyer would be one investor too many on a Swiss-borrower loan (409)."""

    code = SWISS_INVESTOR_LIMIT_CODE


MAX_IDEMPOTENCY_KEY_LENGTH = 160
# U33-DEC-06: the principal price is at most 102% of the outstanding principal (discount allowed,
# premium at most 2%); accrued interest is added separately. Register 05.5: above 0%.
PAR_PRICE_BPS = 10_000
MAX_PRICE_BPS = 10_200
# Register 05.5 (10 December 2026): prices move in steps of 0.1 points; the lowest is 0.1%.
PRICE_STEP_BPS = 10
MIN_PRICE_BPS = PRICE_STEP_BPS
SALE_PRICE_ABOVE_PAR_MESSAGE = "The sale price can be at most 102% of the outstanding principal."
SALE_PRICE_ZERO_MESSAGE = "The sale price must be above 0% of the outstanding principal."
SALE_PRICE_STEP_MESSAGE = "The sale price must be a multiple of 0.1% of the outstanding principal."
ZERO_TOTAL_SALE_MESSAGE = (
    "Nothing would be paid for this sale: at 0% there is no accrued interest to pay today. "
    "Choose a price above 0%."
)
# U33-DEC-07: seller fee = min(2% x principal price, 2% x outstanding principal); no fee on
# accrued interest. New and repriced listings use the approved seller rate. Design resale mechanism
# (2026-12-02): buyers pay no fee, whatever the old buyer-fee settings hold.
DEFAULT_MAKER_FEE_BPS = 200
DEFAULT_TAKER_FEE_BPS = 0
LISTING_CONTEXT_TYPE = "secondary_market_listing"
PURCHASE_CONTEXT_TYPE = "secondary_market_purchase"
LISTING_FINGERPRINT_METADATA_KEY = "listing_request_fingerprint"
PURCHASE_FINGERPRINT_METADATA_KEY = "purchase_request_fingerprint"
APPROVAL_FINGERPRINT_METADATA_KEY = "approval_request_fingerprint"
APPROVAL_IDEMPOTENCY_METADATA_KEY = "approval_idempotency_key"
REJECTION_FINGERPRINT_METADATA_KEY = "rejection_request_fingerprint"
REJECTION_IDEMPOTENCY_METADATA_KEY = "rejection_idempotency_key"
REMOVAL_FINGERPRINT_METADATA_KEY = "removal_request_fingerprint"
REMOVAL_IDEMPOTENCY_METADATA_KEY = "removal_idempotency_key"
CANCELLATION_FINGERPRINT_METADATA_KEY = "cancellation_request_fingerprint"
CANCELLATION_IDEMPOTENCY_METADATA_KEY = "cancellation_idempotency_key"
PERFORMING_LOAN_STATUS = "active"
# Product rule C18: holdings of loans that are late, in default or time-extended are
# never listable. There is no admin approval path for them (plan/09 MKT-DEC-009).
NON_PERFORMING_LOAN_STATUSES = {"late", "defaulted"}
LATE_OR_DEFAULTED_DIRECT_LISTING_MESSAGE = (
    "Late or defaulted loans cannot be listed on the secondary market."
)
LATE_OR_DEFAULTED_ORIGINATOR_LISTING_MESSAGE = (
    "Late or defaulted Loan Originator claims cannot be transferred on the secondary market."
)
LISTING_CANCELLED_BY_LOAN_STATUS_NOTICE_SUBJECT = "secondary-market listing cancelled"
_USE_DATABASE_PRICING_VALUE = object()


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


@dataclass(frozen=True, slots=True)
class SecondaryMarketListingPricing:
    current_principal_minor: int
    transfer_price_minor: int
    discount_premium_bps: int
    accrued_interest_minor: int
    accrued_interest_from_date: Any
    accrued_interest_to_date: Any
    maker_fee_bps: int
    taker_fee_bps: int
    minimum_maker_fee_minor: int
    minimum_taker_fee_minor: int
    maker_fee_minor: int
    taker_fee_minor: int
    seller_net_proceeds_minor: int
    buyer_total_cost_minor: int
    loan_status_at_listing: str
    days_past_due: int
    last_payment_date: Any
    risk_acknowledgement_required: bool


@dataclass(frozen=True, slots=True)
class SecondaryMarketListingRefresh:
    listing_id: str
    holding_id: str
    seller_user_id: str
    status: str
    price_bps: int
    principal_before_minor: int
    principal_after_minor: int
    transfer_price_before_minor: int
    transfer_price_after_minor: int
    automatically_cancelled: bool


@dataclass(frozen=True, slots=True)
class CreateSecondaryMarketListingCommand:
    actor: Model
    holding_id: str
    price_bps: int
    document_acceptance_id: str
    idempotency_key: str
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    notes: str = ""
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class EditSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    price_bps: int
    document_acceptance_id: str
    idempotency_key: str
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    notes: str = ""
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class ApproveSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    reason: str
    disclosure_note: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class RejectSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    reason: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class RemoveSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    reason: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class CancelSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    reason: str
    idempotency_key: str


@dataclass(frozen=True, slots=True)
class PurchaseSecondaryMarketListingCommand:
    actor: Model
    listing_id: str
    document_acceptance_id: str
    idempotency_key: str
    # The economics the buyer reviewed and accepted. Settlement charges exactly
    # these values or rejects the purchase without moving money.
    expected_buyer_total_cost_minor: int
    expected_price_bps: int
    expected_current_principal_minor: int
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    risk_acknowledgement_accepted: bool = False
    ip_address: str | None = None
    user_agent: str = ""


def _model(app_label: str, model_name: str) -> Any:
    return apps.get_model(app_label, model_name)


def _ledger_services() -> Any:
    return import_module("backend.apps.ledger.services")


def _holdings_services() -> Any:
    return import_module("backend.apps.holdings.services")


def _servicing_services() -> Any:
    return import_module("backend.apps.servicing.services")


def _originator_services() -> Any:
    return import_module("backend.apps.originator_claims.services")


def _assert_transfer_within_investor_limit(
    *,
    loan: Model,
    buyer_user_id: str,
    seller_user_id: str,
    holding_id: str,
) -> None:
    """A whole-holding purchase by a new creditor must not raise the creditor counts of a Swiss
    borrower in 10/20 mode above the limits (18.9: 10 per financing, 20 per borrower).

    The buyer takes the seller's place in the financing when this is the seller's last holding
    of the loan, and in the borrower count when the seller also has no holding in another
    financing of the borrower; otherwise the buyer needs a free place. The authoritative check
    runs under the loan lock and the borrower's regime lock.
    """
    selectors = import_module("backend.apps.marketplace_primary.investor_limit")
    limit = cast(InvestorLimit, selectors.loan_investor_limit(loan))
    if not limit.applies or limit.is_investor(buyer_user_id):
        return
    seller_stays_investor = (
        _model("holdings", "InvestorLoanHolding")
        .objects.filter(loan_id=cast(Any, loan).pk, investor_user_id=seller_user_id)
        .exclude(status="transferred")
        .exclude(id=holding_id)
        .exists()
    )
    seller_stays_borrower_creditor = seller_stays_investor or bool(
        selectors.is_creditor_in_other_financings(loan, seller_user_id)
    )
    if limit.transfer_refused(
        buyer_user_id=buyer_user_id,
        seller_stays_investor=seller_stays_investor,
        seller_stays_borrower_creditor=seller_stays_borrower_creditor,
    ):
        raise SecondaryMarketSwissInvestorLimitError(
            swiss_investor_limit_message(int(limit.max_investors or 0))
        )


def _is_originator_claim_loan(loan: Model) -> bool:
    return str(getattr(cast(Any, loan), "product_type", "direct")) == "originator_claim"


def _validate_loan_listing_price(loan: Model, price_bps: int) -> None:
    """Apply the same price grid to existing listings, including at purchase under lock."""
    _validate_listing_price_bps(price_bps)


# C03 (Vlad, 2026-11-17): from the due date of an unpaid installment until the payment is
# recorded, the loan is closed to new buyers. Listings stay open but leave the market (the
# seller sees them as "Pending"); they return when the payment is recorded.
# Register 05.15 (owner, 10 December 2026): no resale of the loan completes in that period.
# Today a resale completes at purchase, which _require_purchasable_loan_status refuses. When
# the transfer moves to Garanta's signature (register 05.9), check this again at the transfer.
DUE_INSTALLMENT_LISTING_MESSAGE = (
    "An installment of this loan is due and not yet paid. "
    "You can list it after the payment is recorded."
)
DUE_INSTALLMENT_PURCHASE_MESSAGE = (
    "This listing is paused while an installment of the loan is due and not yet paid."
)


def loan_ids_closed_to_new_buyers(*, loans: list[Model], as_of_date: date) -> set[str]:
    """Loans with an installment due on or before ``as_of_date`` and not yet paid (C03)."""
    direct = [loan for loan in loans if not _is_originator_claim_loan(loan)]
    originator = [loan for loan in loans if _is_originator_claim_loan(loan)]
    closed: set[str] = set()
    if direct:
        closed |= _servicing_services().loan_ids_with_due_unpaid_installment(
            loans=direct, as_of_date=as_of_date
        )
    if originator:
        closed |= _originator_services().originator_loan_ids_with_due_unpaid_installment(
            loans=originator, as_of_date=as_of_date
        )
    return closed


def _loan_closed_to_new_buyers(loan: Model) -> bool:
    return bool(loan_ids_closed_to_new_buyers(loans=[loan], as_of_date=business_date(now_utc())))


def _require_listable_loan_status(loan: Model) -> str:
    """Only holdings of performing (``active``) loans can be listed, edited or bought."""
    loan_status = str(cast(Any, loan).status)
    if loan_status == PERFORMING_LOAN_STATUS:
        if _loan_closed_to_new_buyers(loan):
            raise SecondaryMarketValidationError(DUE_INSTALLMENT_LISTING_MESSAGE)
        return loan_status
    if _is_originator_claim_loan(loan):
        raise SecondaryMarketValidationError(LATE_OR_DEFAULTED_ORIGINATOR_LISTING_MESSAGE)
    if loan_status in NON_PERFORMING_LOAN_STATUSES:
        raise SecondaryMarketValidationError(LATE_OR_DEFAULTED_DIRECT_LISTING_MESSAGE)
    raise SecondaryMarketValidationError("Loan status is not listable on the secondary market.")


def _require_purchasable_loan_status(loan: Model) -> None:
    """A listing can be bought only while its loan performs (rule C18) and no installment is due."""
    loan_status = str(cast(Any, loan).status)
    if loan_status == PERFORMING_LOAN_STATUS:
        if _loan_closed_to_new_buyers(loan):
            raise SecondaryMarketValidationError(DUE_INSTALLMENT_PURCHASE_MESSAGE)
        return
    if loan_status in NON_PERFORMING_LOAN_STATUSES:
        raise SecondaryMarketValidationError(
            "This listing is no longer available because the loan is late or in default."
        )
    raise SecondaryMarketValidationError("This listing is no longer available.")


def _loan_status_cancellation_reason(loan_status: str) -> str:
    if loan_status == "late":
        return "Cancelled automatically because the loan is late. Late loans cannot be listed."
    if loan_status == "defaulted":
        return (
            "Cancelled automatically because the loan is in default. "
            "Loans in default cannot be listed."
        )
    return f"Cancelled automatically because the loan status changed to {loan_status}."


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise SecondaryMarketValidationError(f"{label} is required.")
    return cleaned


def _clean_idempotency_key(value: str) -> str:
    key = _clean_required(value, "Idempotency key")
    if len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise SecondaryMarketValidationError(
            f"Idempotency key cannot exceed {MAX_IDEMPOTENCY_KEY_LENGTH} characters."
        )
    return key


def _stable_json_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _round_minor(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _enabled_currency(currency_code: str) -> Currency:
    try:
        code = normalize_currency(currency_code)
    except MoneyError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc
    currency = Currency.objects.filter(code=code, is_enabled=True).first()
    if currency is None:
        raise SecondaryMarketValidationError(f"Currency is not enabled: {code}")
    return currency


def _validate_money(amount_minor: int, currency_code: str, label: str) -> int:
    try:
        Money(amount_minor, currency_code)
    except MoneyError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc
    if amount_minor <= 0:
        raise SecondaryMarketValidationError(f"{label} must be positive.")
    return amount_minor


def _require_investor_financial_access(actor: Model) -> None:
    if not user_can_access_financial_features(actor):
        raise SecondaryMarketAuthorizationError(
            "Investor account cannot access secondary-market listing features."
        )


def _require_admin_actor(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise SecondaryMarketAuthorizationError(
            "Only an active admin can manage secondary-market listings."
        )


def _actor_account_type(actor: Model) -> str:
    return str(getattr(actor, "account_type", ""))


def _fee_minor(transfer_price_minor: int, fee_bps: int, minimum_fee_minor: int) -> int:
    calculated = _round_minor(Decimal(transfer_price_minor) * Decimal(fee_bps) / Decimal(10_000))
    return max(calculated, minimum_fee_minor)


def _seller_fee_minor(
    *,
    transfer_price_minor: int,
    current_principal_minor: int,
    fee_bps: int,
    minimum_fee_minor: int,
) -> int:
    """U33-DEC-07: min(rate x principal price, rate x outstanding principal).

    The minimum is the one an older listing accepted (MKT-DEC-017); new and edited listings
    store 0, so a principal price of zero has no fee.
    """
    on_price = _round_minor(Decimal(transfer_price_minor) * Decimal(fee_bps) / Decimal(10_000))
    on_principal = _round_minor(
        Decimal(current_principal_minor) * Decimal(fee_bps) / Decimal(10_000)
    )
    return max(min(on_price, on_principal), minimum_fee_minor)


def _transfer_price_minor(current_principal_minor: int, price_bps: int) -> int:
    return _round_minor(Decimal(current_principal_minor) * Decimal(price_bps) / Decimal(10_000))


def _last_payment_date(loan_id: str) -> Any:
    event_model = _model("servicing", "BorrowerRepaymentEvent")
    event = (
        event_model.objects.filter(loan_id=loan_id).order_by("-value_date", "-created_at").first()
    )
    if event is None:
        return None
    return cast(Any, event).value_date


def _originator_last_payment_date(loan_id: str) -> Any:
    repayment_model = _model("originator_claims", "OriginatorBorrowerRepayment")
    repayment = (
        repayment_model.objects.filter(loan_profile__loan_id=loan_id)
        .order_by("-value_date", "-created_at", "-id")
        .first()
    )
    return cast(Any, repayment).value_date if repayment is not None else None


def _originator_holding_projection(
    *,
    holding: Model,
    as_of_date: date,
) -> list[dict[str, Any]]:
    return cast(
        dict[str, list[dict[str, Any]]],
        _originator_services().get_originator_holding_schedule_payloads(
            holdings=[holding],
            as_of_date=as_of_date,
        ),
    ).get(str(cast(Any, holding).pk), [])


def _direct_holding_projection(
    *,
    holding: Model,
    loan_schedule: list[Any],
) -> list[dict[str, Any]]:
    """Return a projection only when legacy direct-loan data reconciles exactly."""
    servicing = _servicing_services()
    try:
        schedules = servicing.get_holding_repayment_schedule_snapshots(
            holdings=[holding],
            loan_schedules={str(cast(Any, holding).loan_id): loan_schedule},
        )
    except servicing.ServicingValidationError:
        return []
    return [asdict(row) for row in schedules.get(str(cast(Any, holding).pk), [])]


def _originator_accrued_interest(
    *,
    holding: Model,
    as_of_date: date,
) -> tuple[int, Any, Any]:
    current = next(
        (
            row
            for row in _originator_holding_projection(
                holding=holding,
                as_of_date=as_of_date,
            )
            if isinstance(row.get("accrual_start_date"), date)
            and row["accrual_start_date"] <= as_of_date <= row["due_date"]
        ),
        None,
    )
    if current is None:
        return 0, None, as_of_date
    holding_ref = cast(Any, holding)
    entitlement_at = (
        holding_ref.economic_entitlement_start_at or holding_ref.assignment_effective_at
    )
    entitlement_date = to_business_time(entitlement_at).date()
    from_date = max(current["accrual_start_date"], entitlement_date)
    eligible_days = max(0, (current["due_date"] - from_date).days)
    elapsed_days = max(0, (min(as_of_date, current["due_date"]) - from_date).days)
    if eligible_days <= 0 or elapsed_days <= 0:
        return 0, from_date, as_of_date
    accrued = _round_minor(
        Decimal(int(current["projected_interest_minor"]))
        * Decimal(elapsed_days)
        / Decimal(eligible_days)
    )
    return accrued, from_date, as_of_date


def _projected_effective_yield_bps(
    *,
    initial_cost_minor: int,
    cash_flows: list[dict[str, Any]],
    pricing_date: date,
) -> int | None:
    dated_flows = [
        (cast(date, row["due_date"]), int(row["projected_total_minor"]))
        for row in cash_flows
        if cast(date, row["due_date"]) >= pricing_date and int(row["projected_total_minor"]) > 0
    ]
    if initial_cost_minor <= 0 or not dated_flows:
        return None

    def present_value(rate: Decimal) -> Decimal:
        base = Decimal(1) + rate
        if base <= 0:
            return Decimal("Infinity")
        total = Decimal(0)
        for due_date, amount_minor in dated_flows:
            years = Decimal(max(0, (due_date - pricing_date).days)) / Decimal(365)
            total += Decimal(amount_minor) / (base**years)
        return total

    target = Decimal(initial_cost_minor)
    low = Decimal("-0.9999")
    high = Decimal("10")
    while present_value(high) > target and high < Decimal("1000000"):
        high *= Decimal(2)
    if present_value(low) < target or present_value(high) > target:
        return None
    for _ in range(120):
        midpoint = (low + high) / Decimal(2)
        if present_value(midpoint) > target:
            low = midpoint
        else:
            high = midpoint
    return _round_minor(((low + high) / Decimal(2)) * Decimal(10_000))


def _interest_covered_until_date(loan_id: str) -> Any:
    """Return the latest date through which a recorded repayment paid interest."""
    event_model = _model("servicing", "BorrowerRepaymentEvent")
    covered_dates: list[Any] = []
    for event in event_model.objects.filter(loan_id=loan_id).select_related("installment"):
        event_ref = cast(Any, event)
        raw_paid_through = cast(dict[str, Any], event_ref.metadata).get(
            "interest_paid_through_date"
        )
        if raw_paid_through:
            # Recorded explicitly since a payment can reach only overdue items.
            covered_dates.append(date.fromisoformat(str(raw_paid_through)))
        elif str(event_ref.event_type) == "early_repayment":
            raw_bank_date = cast(dict[str, Any], event_ref.metadata).get(
                "borrower_repayment_bank_date"
            )
            covered_dates.append(
                date.fromisoformat(str(raw_bank_date)) if raw_bank_date else event_ref.value_date
            )
        else:
            # A regular installment pays its full contractual interest even
            # when it is accepted shortly before the contractual due date.
            covered_dates.append(event_ref.installment.due_date)
    return max(covered_dates, default=None)


def _paid_totals_by_installment_id(loan_id: str) -> dict[str, int]:
    event_model = _model("servicing", "BorrowerRepaymentEvent")
    rows = (
        event_model.objects.filter(loan_id=loan_id)
        .values("installment_id")
        .annotate(
            principal_sum=Sum("principal_applied_minor"),
            interest_sum=Sum("interest_applied_minor"),
        )
    )
    return {
        str(row["installment_id"]): int(row["principal_sum"] or 0) + int(row["interest_sum"] or 0)
        for row in rows
    }


def _days_past_due(loan: Model, as_of_date: Any) -> int:
    loan_ref = cast(Any, loan)
    if str(loan_ref.status) == PERFORMING_LOAN_STATUS:
        return 0
    installment_model = _model("loans", "LoanInstallment")
    paid_totals = _paid_totals_by_installment_id(str(loan_ref.id))
    installments = installment_model.objects.filter(
        loan_id=loan_ref.id,
        schedule_version=loan_ref.schedule_version,
    ).order_by("due_date", "installment_number", "id")
    for installment in installments:
        installment_ref = cast(Any, installment)
        scheduled = int(installment_ref.principal_minor) + int(installment_ref.interest_minor)
        paid = paid_totals.get(str(installment_ref.id), 0)
        if paid < scheduled:
            return int(max(0, (as_of_date - installment_ref.due_date).days))
    return 0


def _originator_days_past_due(loan: Model, as_of_date: date) -> int:
    profile = cast(Any, cast(Any, loan).originator_profile)
    if str(cast(Any, loan).status) == PERFORMING_LOAN_STATUS:
        return 0
    if profile.current_import_id is None:
        return 0
    first_outstanding = (
        profile.current_import.schedule_rows.filter(due_date__gt=profile.current_import.as_of_date)
        .order_by("due_date", "installment_number", "id")
        .first()
    )
    if first_outstanding is None:
        return 0
    due_date = cast(date, cast(Any, first_outstanding).due_date)
    return max(0, (as_of_date - due_date).days)


def _accrued_interest(
    *,
    holding: Model,
    loan: Model,
    interest_covered_until: Any,
    as_of_date: Any,
) -> tuple[int, Any, Any]:
    loan_ref = cast(Any, loan)
    if str(loan_ref.status) != PERFORMING_LOAN_STATUS:
        return 0, None, as_of_date
    if _is_originator_claim_loan(loan):
        return _originator_accrued_interest(
            holding=holding,
            as_of_date=cast(date, as_of_date),
        )
    holding_ref = cast(Any, holding)
    # Direct-loan interest is loan-level: whoever holds the claim at the next
    # installment receives that installment's full interest. Accrual therefore
    # runs from the date interest is next owed from, i.e. the later of the loan
    # start date (the schedule's interest start, as in repayment-in-advance
    # servicing) and the last date already covered by a borrower payment. The
    # holding's own assignment date ("Yours since") must not be used: in a
    # resale chain it would make the next buyer skip the accrued interest the
    # intermediate holder already paid for.
    interest_start = cast(date, loan_ref.loan_start_date)
    from_date = (
        max(interest_start, interest_covered_until) if interest_covered_until else interest_start
    )
    days = max(0, (as_of_date - from_date).days)
    if days == 0:
        return 0, from_date, as_of_date
    accrued = (
        Decimal(int(holding_ref.current_principal_minor))
        * Decimal(int(loan_ref.interest_rate_bps))
        * Decimal(days)
        / Decimal(10_000 * 365)
    )
    return _round_minor(accrued), from_date, as_of_date


def _pricing_snapshot(
    *,
    holding: Model,
    loan: Model,
    price_bps: int,
    as_of_date: Any,
    last_payment_date_override: Any = _USE_DATABASE_PRICING_VALUE,
    interest_covered_until_override: Any = _USE_DATABASE_PRICING_VALUE,
    days_past_due_override: Any = _USE_DATABASE_PRICING_VALUE,
    listing_maker_fee: tuple[int, int] | None = None,
) -> SecondaryMarketListingPricing:
    """Listing economics on ``as_of_date``.

    New and repriced listings use the approved 2% seller rate. A sale uses the
    rate and minimum the seller accepted for that listing.
    """
    holding_ref = cast(Any, holding)
    loan_ref = cast(Any, loan)
    currency_code = str(holding_ref.currency_id)
    current_principal_minor = _validate_money(
        int(holding_ref.current_principal_minor),
        currency_code,
        "Current holding principal",
    )
    transfer_price_minor = _transfer_price_minor(current_principal_minor, price_bps)
    if transfer_price_minor < 0:
        raise SecondaryMarketValidationError("Transfer price cannot be negative.")
    if listing_maker_fee is None:
        maker_fee_bps = DEFAULT_MAKER_FEE_BPS
        # U33-DEC-07 has no minimum seller fee: a principal price of zero has no fee.
        minimum_maker_fee_minor = 0
    else:
        # A sale charges the seller fee the seller accepted for the listing (MKT-DEC-017).
        maker_fee_bps, minimum_maker_fee_minor = listing_maker_fee
    # Buyers pay no fee (design resale mechanism, 2026-12-02): no buyer rate and no minimum.
    taker_fee_bps = DEFAULT_TAKER_FEE_BPS
    minimum_taker_fee_minor = 0
    maker_fee_minor = _seller_fee_minor(
        transfer_price_minor=transfer_price_minor,
        current_principal_minor=current_principal_minor,
        fee_bps=maker_fee_bps,
        minimum_fee_minor=minimum_maker_fee_minor,
    )
    taker_fee_minor = _fee_minor(transfer_price_minor, taker_fee_bps, minimum_taker_fee_minor)
    default_last_payment_date = (
        _originator_last_payment_date(str(loan_ref.id))
        if _is_originator_claim_loan(loan)
        else _last_payment_date(str(loan_ref.id))
    )
    last_payment_date = (
        default_last_payment_date
        if last_payment_date_override is _USE_DATABASE_PRICING_VALUE
        else last_payment_date_override
    )
    interest_covered_until = (
        _interest_covered_until_date(str(loan_ref.id))
        if interest_covered_until_override is _USE_DATABASE_PRICING_VALUE
        else interest_covered_until_override
    )
    accrued_interest_minor, accrued_from_date, accrued_to_date = _accrued_interest(
        holding=holding,
        loan=loan,
        interest_covered_until=interest_covered_until,
        as_of_date=as_of_date,
    )
    seller_net = transfer_price_minor + accrued_interest_minor - maker_fee_minor
    if seller_net < 0:
        raise SecondaryMarketValidationError("Seller fee exceeds listing proceeds.")
    buyer_total = transfer_price_minor + accrued_interest_minor + taker_fee_minor
    if buyer_total <= 0:
        raise SecondaryMarketValidationError(ZERO_TOTAL_SALE_MESSAGE)
    status = str(loan_ref.status)
    return SecondaryMarketListingPricing(
        current_principal_minor=current_principal_minor,
        transfer_price_minor=transfer_price_minor,
        discount_premium_bps=price_bps - 10_000,
        accrued_interest_minor=accrued_interest_minor,
        accrued_interest_from_date=accrued_from_date,
        accrued_interest_to_date=accrued_to_date,
        maker_fee_bps=maker_fee_bps,
        taker_fee_bps=taker_fee_bps,
        minimum_maker_fee_minor=minimum_maker_fee_minor,
        minimum_taker_fee_minor=minimum_taker_fee_minor,
        maker_fee_minor=maker_fee_minor,
        taker_fee_minor=taker_fee_minor,
        seller_net_proceeds_minor=seller_net,
        buyer_total_cost_minor=buyer_total,
        loan_status_at_listing=status,
        days_past_due=(
            (
                _originator_days_past_due(loan, cast(date, as_of_date))
                if _is_originator_claim_loan(loan)
                else _days_past_due(loan, as_of_date)
            )
            if days_past_due_override is _USE_DATABASE_PRICING_VALUE
            else int(days_past_due_override)
        ),
        last_payment_date=last_payment_date,
        risk_acknowledgement_required=status != PERFORMING_LOAN_STATUS,
    )


def _listing_maker_fee(listing: SecondaryMarketListing) -> tuple[int, int]:
    """The seller fee rate and minimum stored on the listing (set at listing, edit or refresh)."""
    return int(listing.maker_fee_bps), int(listing.minimum_maker_fee_minor)


def _pricing_context_from_schedule(
    *,
    loan: Model,
    schedule: list[Any],
) -> tuple[Any, int]:
    coverage_dates = [
        row.payment_date if row.status == "paid_in_advance" else row.due_date
        for row in schedule
        if row.row_type == "repayment_event"
        and (row.payment_date if row.status == "paid_in_advance" else row.due_date) is not None
    ]
    interest_covered_until = max(coverage_dates, default=None)
    days_past_due = 0
    if str(cast(Any, loan).status) != PERFORMING_LOAN_STATUS:
        first_outstanding = next(
            (
                row
                for row in schedule
                if row.row_type == "scheduled_installment" and not row.is_paid
            ),
            None,
        )
        if first_outstanding is not None:
            days_past_due = int(first_outstanding.days_past_due)
    return interest_covered_until, days_past_due


def _apply_current_buyer_pricing(
    listing: SecondaryMarketListing,
    pricing: SecondaryMarketListingPricing,
) -> None:
    for field_name in (
        "current_principal_minor",
        "transfer_price_minor",
        "discount_premium_bps",
        "accrued_interest_minor",
        "accrued_interest_from_date",
        "accrued_interest_to_date",
        "taker_fee_bps",
        "minimum_taker_fee_minor",
        "taker_fee_minor",
        "buyer_total_cost_minor",
        "loan_status_at_listing",
        "days_past_due",
        "last_payment_date",
        "risk_acknowledgement_required",
    ):
        setattr(listing, field_name, getattr(pricing, field_name))


def _validate_listing_price_bps(price_bps: int) -> int:
    """Above 0% and at most 102% of the current principal, in steps of 0.1 points.

    U33-DEC-06 set the 102% maximum. Register 05.5 (owner, 10 December 2026): a price of 0%
    is refused and only steps of 0.1 points (10 basis points) are accepted.
    """
    if type(price_bps) is not int:
        raise SecondaryMarketValidationError("Sale price percentage must be an integer bps value.")
    if price_bps < 0:
        raise SecondaryMarketValidationError("Sale price percentage cannot be negative.")
    if price_bps > MAX_PRICE_BPS:
        raise SecondaryMarketValidationError(SALE_PRICE_ABOVE_PAR_MESSAGE)
    if price_bps % PRICE_STEP_BPS:
        raise SecondaryMarketValidationError(SALE_PRICE_STEP_MESSAGE)
    if price_bps < MIN_PRICE_BPS:
        raise SecondaryMarketValidationError(SALE_PRICE_ZERO_MESSAGE)
    return price_bps


def _validate_listing_acceptance(
    *,
    acceptance_id: str,
    actor: Model,
    holding: Model,
    price_bps: int,
) -> Model:
    acceptance_model = _model("documents", "DocumentAcceptanceEvidence")
    acceptance = cast(
        Model | None,
        acceptance_model.objects.select_related("template", "template_version")
        .filter(id=acceptance_id, user_id=actor.pk)
        .first(),
    )
    if acceptance is None:
        raise SecondaryMarketValidationError("Document acceptance does not exist.")
    acceptance_ref = cast(Any, acceptance)
    if str(acceptance_ref.category) != "secondary_market_listing":
        raise SecondaryMarketValidationError("Document acceptance category is not valid.")
    if str(acceptance_ref.context_type) != LISTING_CONTEXT_TYPE:
        raise SecondaryMarketValidationError("Document acceptance context is not valid.")
    if str(acceptance_ref.context_id) != str(cast(Any, holding).id):
        raise SecondaryMarketValidationError("Document acceptance does not match this holding.")
    if str(acceptance_ref.template.current_published_version_id) != str(
        acceptance_ref.template_version_id
    ):
        raise SecondaryMarketValidationError("Document acceptance is no longer current.")
    snapshot = acceptance_ref.data_snapshot
    accepted_price = snapshot.get("price_bps") if isinstance(snapshot, dict) else None
    if accepted_price is not None and str(accepted_price) != str(price_bps):
        # The acceptance evidence records the reviewed price (audit A-36).
        raise SecondaryMarketValidationError(
            "The listing terms were accepted for a different price. "
            "Review the listing and accept the terms again."
        )
    return acceptance


def _validate_purchase_acceptance(
    *,
    acceptance_id: str,
    actor: Model,
    listing: SecondaryMarketListing,
) -> Model:
    acceptance_model = _model("documents", "DocumentAcceptanceEvidence")
    acceptance = cast(
        Model | None,
        acceptance_model.objects.select_related("template", "template_version")
        .filter(id=acceptance_id, user_id=actor.pk)
        .first(),
    )
    if acceptance is None:
        raise SecondaryMarketValidationError("Document acceptance does not exist.")
    acceptance_ref = cast(Any, acceptance)
    if str(acceptance_ref.category) != "secondary_market_purchase":
        raise SecondaryMarketValidationError("Document acceptance category is not valid.")
    if str(acceptance_ref.context_type) != PURCHASE_CONTEXT_TYPE:
        raise SecondaryMarketValidationError("Document acceptance context is not valid.")
    if str(acceptance_ref.context_id) != str(listing.id):
        raise SecondaryMarketValidationError(
            "Document acceptance does not match this secondary-market listing."
        )
    if str(acceptance_ref.template.current_published_version_id) != str(
        acceptance_ref.template_version_id
    ):
        raise SecondaryMarketValidationError("Document acceptance is no longer current.")
    return acceptance


def _iso_or_none(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def listing_terms_acceptance_snapshot(
    *,
    actor: Model,
    holding_id: str,
    price_bps: Any,
    listing_id: str = "",
) -> dict[str, Any]:
    """Server-built evidence for secondary-market listing terms (SECCODE-11).

    The holding must exist and belong to the seller; an edit names the seller's own
    open listing of that holding. Every amount comes from the platform's pricing, so
    the seller cannot write their own money terms into the evidence. Only the chosen
    price percentage is a seller input.
    """
    _require_investor_financial_access(actor)
    price = _validate_listing_price_bps(price_bps)
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_related("loan", "currency")
        .filter(id=holding_id, investor_user_id=actor.pk)
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Holding does not exist.")
    holding_ref = cast(Any, holding)
    listing_id_clean = str(listing_id or "").strip()
    if listing_id_clean:
        listing_exists = SecondaryMarketListing.objects.filter(
            id=listing_id_clean,
            seller_user_id=actor.pk,
            holding_id=holding_ref.id,
            status__in=[
                SecondaryMarketListingStatus.ACTIVE,
                SecondaryMarketListingStatus.APPROVAL_REQUESTED,
            ],
        ).exists()
        if not listing_exists:
            raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    if str(holding_ref.status) != "active" or int(holding_ref.current_principal_minor) <= 0:
        raise SecondaryMarketValidationError("Only active holdings with principal can be listed.")
    loan = cast(Model, holding_ref.loan)
    loan_ref = cast(Any, loan)
    _require_listable_loan_status(loan)
    _validate_loan_listing_price(loan, price)
    pricing_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=price,
        as_of_date=pricing_date,
    )
    currency = str(holding_ref.currency_id)
    listing_terms = {
        "price_bps": price,
        "current_principal_minor": pricing.current_principal_minor,
        "transfer_price_minor": pricing.transfer_price_minor,
        "discount_premium_bps": pricing.discount_premium_bps,
        "accrued_interest_minor": pricing.accrued_interest_minor,
        "maker_fee_bps": pricing.maker_fee_bps,
        "maker_fee_minor": pricing.maker_fee_minor,
        "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
        "currency": currency,
        "pricing_date": pricing_date.isoformat(),
    }
    return {
        "action": "edit" if listing_id_clean else "create",
        "holding_id": str(holding_ref.id),
        "listing_id": listing_id_clean,
        "price_bps": price,
        "current_principal_minor": pricing.current_principal_minor,
        "currency": currency,
        "loan": {
            "id": str(loan_ref.id),
            "title": str(loan_ref.title),
            "product_type": str(getattr(loan_ref, "product_type", "direct")),
            "status": str(loan_ref.status),
        },
        "holding": {
            "id": str(holding_ref.id),
            "current_principal_minor": pricing.current_principal_minor,
            "currency": currency,
        },
        "listing": listing_terms,
    }


def purchase_terms_acceptance_snapshot(
    *,
    actor: Model,
    listing_id: str,
    reviewed: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Server-built evidence for secondary-market purchase terms (SECCODE-11).

    The listing must be open to this buyer. The recorded economics are the fresh
    buyer pricing; when the buyer's reviewed figures differ, the price changed and the
    buyer must review again (SecondaryMarketPriceChangedError, nothing is recorded).
    """
    listing_id_clean = str(listing_id or "").strip()
    seller_user_id = (
        SecondaryMarketListing.objects.filter(id=listing_id_clean)
        .values_list("seller_user_id", flat=True)
        .first()
        if listing_id_clean
        else None
    )
    if seller_user_id is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    if str(seller_user_id) == str(actor.pk):
        raise SecondaryMarketValidationError("Buyer cannot purchase their own listing.")
    detail = get_active_secondary_market_listing_detail(actor=actor, listing_id=listing_id_clean)
    reviewed_values = reviewed if isinstance(reviewed, dict) else {}
    for key in ("buyer_total_cost_minor", "price_bps", "current_principal_minor", "currency"):
        if key in reviewed_values and reviewed_values[key] != detail[key]:
            raise SecondaryMarketPriceChangedError()
    terms = {
        "listing_id": str(detail["id"]),
        "currency": str(detail["currency"]),
        "price_bps": int(detail["price_bps"]),
        "current_principal_minor": int(detail["current_principal_minor"]),
        "transfer_price_minor": int(detail["transfer_price_minor"]),
        "discount_premium_bps": int(detail["discount_premium_bps"]),
        "accrued_interest_minor": int(detail["accrued_interest_minor"]),
        "accrued_interest_from_date": _iso_or_none(detail["accrued_interest_from_date"]),
        "accrued_interest_to_date": _iso_or_none(detail["accrued_interest_to_date"]),
        "taker_fee_bps": int(detail["taker_fee_bps"]),
        "taker_fee_minor": int(detail["taker_fee_minor"]),
        "buyer_total_cost_minor": int(detail["buyer_total_cost_minor"]),
        "pricing_date": business_date(now_utc()).isoformat(),
    }
    return {
        **terms,
        "loan": {
            "id": str(detail["loan_id"]),
            "title": str(detail["loan_title"]),
            "product_type": str(detail["product_type"]),
            "status": str(detail["loan_status_at_listing"]),
        },
        "listing": dict(terms),
        "risk_acknowledgement_required": bool(detail["risk_acknowledgement_required"]),
    }


def _validate_expected_purchase_values(command: PurchaseSecondaryMarketListingCommand) -> None:
    for value, label in (
        (command.expected_buyer_total_cost_minor, "Expected buyer total cost"),
        (command.expected_current_principal_minor, "Expected principal"),
    ):
        if type(value) is not int or value <= 0:
            raise SecondaryMarketValidationError(
                f"{label} must be the positive amount shown in the purchase review."
            )
    # U33-DEC-06: a principal price of 0% is allowed (the buyer pays the accrued interest).
    if type(command.expected_price_bps) is not int or command.expected_price_bps < 0:
        raise SecondaryMarketValidationError(
            "Expected sale price must be the amount shown in the purchase review."
        )


def _require_reviewed_purchase_economics(
    *,
    command: PurchaseSecondaryMarketListingCommand,
    acceptance: Model,
    listing: SecondaryMarketListing,
    price_bps: int,
    pricing: SecondaryMarketListingPricing,
) -> None:
    """Charge only what the buyer reviewed and what the acceptance evidence records.

    Any difference between the reviewed economics and the settlement pricing (a
    seller edit, servicing repricing, or accrued interest from a new business
    day) rejects the purchase before any money moves. The acceptance snapshot is
    the source of the generated purchase document, so it must state the same
    total that settlement charges.
    """
    if (
        command.expected_buyer_total_cost_minor != pricing.buyer_total_cost_minor
        or command.expected_price_bps != price_bps
        or command.expected_current_principal_minor != pricing.current_principal_minor
    ):
        raise SecondaryMarketPriceChangedError()
    snapshot = cast(Any, acceptance).data_snapshot
    snapshot = snapshot if isinstance(snapshot, dict) else {}
    accepted_total = snapshot.get("buyer_total_cost_minor")
    if type(accepted_total) is not int:
        raise SecondaryMarketValidationError(
            "Purchase terms acceptance must record the reviewed total cost."
        )
    expected_snapshot_values: dict[str, Any] = {
        "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
        "price_bps": price_bps,
        "current_principal_minor": pricing.current_principal_minor,
        "currency": str(listing.currency_id),
        "listing_id": str(listing.id),
    }
    for key, expected in expected_snapshot_values.items():
        if key in snapshot and snapshot[key] != expected:
            raise SecondaryMarketPriceChangedError()


def _listing_request_fingerprint(
    command: CreateSecondaryMarketListingCommand,
    *,
    seller_user_id: str,
    loan_id: str,
    pricing: SecondaryMarketListingPricing,
    currency_code: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "seller_user_id": seller_user_id,
            "holding_id": str(command.holding_id),
            "loan_id": loan_id,
            "price_bps": command.price_bps,
            "document_acceptance_id": str(command.document_acceptance_id),
            "currency": currency_code,
            "current_principal_minor": pricing.current_principal_minor,
            "transfer_price_minor": pricing.transfer_price_minor,
            "accrued_interest_minor": pricing.accrued_interest_minor,
            "maker_fee_bps": pricing.maker_fee_bps,
            "taker_fee_bps": pricing.taker_fee_bps,
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _listing_edit_request_fingerprint(
    command: EditSecondaryMarketListingCommand,
    *,
    seller_user_id: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "listing_id": str(command.listing_id),
            "seller_user_id": seller_user_id,
            "price_bps": command.price_bps,
            "document_acceptance_id": str(command.document_acceptance_id),
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _purchase_request_fingerprint(
    command: PurchaseSecondaryMarketListingCommand,
    *,
    buyer_user_id: str,
    seller_user_id: str,
    holding_id: str,
    loan_id: str,
    price_bps: int,
    pricing: SecondaryMarketListingPricing,
    currency_code: str,
    risk_acknowledgement_accepted: bool,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "listing_id": str(command.listing_id),
            "buyer_user_id": buyer_user_id,
            "seller_user_id": seller_user_id,
            "holding_id": holding_id,
            "loan_id": loan_id,
            "document_acceptance_id": str(command.document_acceptance_id),
            "currency": currency_code,
            "current_principal_minor": pricing.current_principal_minor,
            "price_bps": price_bps,
            "transfer_price_minor": pricing.transfer_price_minor,
            "accrued_interest_minor": pricing.accrued_interest_minor,
            "maker_fee_minor": pricing.maker_fee_minor,
            "taker_fee_minor": pricing.taker_fee_minor,
            "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
            "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
            "loan_status_at_purchase": pricing.loan_status_at_listing,
            "risk_acknowledgement_accepted": risk_acknowledgement_accepted,
            "idempotency_key": idempotency_key,
        }
    )


def _admin_transition_fingerprint(
    *,
    listing_id: str,
    action: str,
    reason: str,
    disclosure_note: str = "",
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "listing_id": str(listing_id),
            "action": action,
            "reason": reason.strip(),
            "disclosure_note": disclosure_note.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _existing_listing_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> SecondaryMarketListing | None:
    existing = SecondaryMarketListing.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(LISTING_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different listing request."
        )
    return existing


def _existing_purchase_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> SecondaryMarketPurchase | None:
    existing = SecondaryMarketPurchase.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(PURCHASE_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    return cast(SecondaryMarketPurchase, existing)


def _existing_purchase_replay(
    command: PurchaseSecondaryMarketListingCommand,
    *,
    buyer_user_id: str,
    idempotency_key: str,
) -> SecondaryMarketPurchase | None:
    existing = (
        SecondaryMarketPurchase.objects.select_related(
            "listing",
            "seller_holding",
            "buyer_holding",
            "loan",
            "currency",
        )
        .filter(idempotency_key=idempotency_key)
        .first()
    )
    if existing is None:
        return None
    if str(existing.listing_id) != str(command.listing_id):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    if str(existing.buyer_user_id) != buyer_user_id:
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    if str(existing.purchase_document_acceptance_id) != str(command.document_acceptance_id):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    if bool(existing.risk_acknowledgement_accepted) != bool(command.risk_acknowledgement_accepted):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    if (
        int(existing.buyer_total_cost_minor) != command.expected_buyer_total_cost_minor
        or int(existing.price_bps) != command.expected_price_bps
        or int(existing.current_principal_minor) != command.expected_current_principal_minor
    ):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different purchase request."
        )
    return cast(SecondaryMarketPurchase, existing)


def _record_listing_event(
    *,
    listing: SecondaryMarketListing,
    actor: Model,
    event_type: SecondaryMarketListingEventType,
    previous_status: str = "",
    new_status: str = "",
    note: str = "",
    metadata: dict[str, Any] | None = None,
    idempotency_key: str = "",
    request_fingerprint: str = "",
) -> SecondaryMarketListingEvent:
    return cast(
        SecondaryMarketListingEvent,
        SecondaryMarketListingEvent.objects.create(
            listing=listing,
            holding_id=listing.holding_id,
            loan_id=listing.loan_id,
            seller_user_id=listing.seller_user_id,
            event_type=event_type,
            actor_user_id=actor.pk,
            actor_account_type=_actor_account_type(actor),
            previous_status=previous_status,
            new_status=new_status,
            note=note.strip(),
            metadata=metadata or {},
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        ),
    )


def _notify_seller_listing_cancelled_by_loan_status(
    *,
    listing: SecondaryMarketListing,
    loan_title: str,
    loan_status: str,
    refresh_event_id: str,
) -> None:
    """Tell the seller (portal notice + email) why the listing was cancelled."""
    status_text = "is in default" if loan_status == "defaulted" else f"is {loan_status}"
    _enqueue_investor_email(
        investor_user_id=str(listing.seller_user_id),
        topic="email.secondary_market_listing_status",
        subject=(
            f"{settings.PLATFORM_BRAND_NAME} {LISTING_CANCELLED_BY_LOAN_STATUS_NOTICE_SUBJECT}"
        ),
        body_text=(
            f"We cancelled your secondary-market listing for loan {loan_title}, because the "
            f"loan {status_text}. Loans that are late or in default cannot be sold on the "
            "secondary market.\n\n"
            "No money was moved. You keep the holding in your portfolio. You can list it "
            "again when the loan is up to date."
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:auto-cancelled:{refresh_event_id}",
        metadata={
            "listing_id": str(listing.id),
            "holding_id": str(listing.holding_id),
            "loan_id": str(listing.loan_id),
            "loan_status": loan_status,
            "reason": "loan_not_performing",
        },
    )


@transaction.atomic
def refresh_open_secondary_market_listings_for_loan(
    *,
    actor: Model,
    loan: Model,
    as_of_date: Any,
    source_type: str,
    source_id: str,
) -> list[SecondaryMarketListingRefresh]:
    """Reprice open listings after a servicing mutation without changing seller price bps."""
    _require_admin_actor(actor)
    loan_model = _model("loans", "Loan")
    locked_loan = cast(
        Model | None,
        loan_model.objects.select_for_update().filter(id=cast(Any, loan).pk).first(),
    )
    if locked_loan is None:
        raise SecondaryMarketValidationError("Listing loan does not exist.")
    loan = locked_loan
    loan_ref = cast(Any, locked_loan)
    source_type_clean = _clean_required(source_type, "Refresh source type")
    source_id_clean = _clean_required(source_id, "Refresh source id")
    listings = list(
        SecondaryMarketListing.objects.select_for_update()
        .select_related("holding", "currency")
        .filter(
            loan_id=loan_ref.id,
            status__in=[
                SecondaryMarketListingStatus.ACTIVE,
                SecondaryMarketListingStatus.APPROVAL_REQUESTED,
            ],
        )
        .order_by("id")
    )
    refreshed: list[SecondaryMarketListingRefresh] = []
    for listing in listings:
        event_key = (
            "secondary-refresh:"
            + hashlib.sha256(
                f"{source_type_clean}:{source_id_clean}:{listing.id}".encode()
            ).hexdigest()
        )
        existing_event = SecondaryMarketListingEvent.objects.filter(
            idempotency_key=event_key
        ).first()
        if existing_event is not None:
            continue
        holding = cast(Model, listing.holding)
        holding_ref = cast(Any, holding)
        previous_status = str(listing.status)
        principal_before = int(listing.current_principal_minor)
        transfer_before = int(listing.transfer_price_minor)
        loan_status = str(loan_ref.status)
        holding_principal = int(holding_ref.current_principal_minor)
        holding_is_open = str(holding_ref.status) == "active" and holding_principal > 0
        # Product rule C18: a listing stays open only while the loan performs. When the
        # loan turns late or defaulted the listing is cancelled (no money moves); it is
        # never re-priced into an approval queue.
        loan_is_listable = loan_status == PERFORMING_LOAN_STATUS
        automatically_cancelled = not holding_is_open or not loan_is_listable
        cancelled_by_loan_status = holding_is_open and not loan_is_listable
        event_metadata: dict[str, Any]
        if automatically_cancelled:
            listing.status = SecondaryMarketListingStatus.CANCELLED
            # This is a system-driven lifecycle consequence, not a seller action.
            listing.cancelled_by_user_id = None
            listing.cancelled_at = now_utc()
            listing.cancellation_reason = (
                "Automatically cancelled because the holding has no remaining principal."
                if not holding_is_open
                else _loan_status_cancellation_reason(loan_status)
            )
            listing.listed_at = None
            listing.metadata = {
                **cast(dict[str, Any], listing.metadata),
                "last_automatic_refresh": {
                    "source_type": source_type_clean,
                    "source_id": source_id_clean,
                    "as_of_date": str(as_of_date),
                    "result": "cancelled",
                },
            }
            listing.save(
                update_fields=[
                    "status",
                    "cancelled_by_user_id",
                    "cancelled_at",
                    "cancellation_reason",
                    "listed_at",
                    "metadata",
                    "updated_at",
                ]
            )
            event_metadata = {
                "source_type": source_type_clean,
                "source_id": source_id_clean,
                "loan_id": str(loan_ref.id),
                "loan_status": loan_status,
                "price_bps_preserved": int(listing.price_bps),
                "principal_before_minor": principal_before,
                "principal_after_minor": holding_principal,
                "transfer_price_before_minor": transfer_before,
                "transfer_price_after_minor": 0,
            }
            event_type = SecondaryMarketListingEventType.AUTO_CANCELLED
        else:
            pricing = _pricing_snapshot(
                holding=holding,
                loan=loan,
                price_bps=int(listing.price_bps),
                as_of_date=as_of_date,
            )
            # Only a performing loan reaches this branch (see loan_is_listable above).
            listing.status = SecondaryMarketListingStatus.ACTIVE
            listing.publication_type = SecondaryMarketListingPublicationType.AUTOMATIC
            listing.current_principal_minor = pricing.current_principal_minor
            listing.transfer_price_minor = pricing.transfer_price_minor
            listing.discount_premium_bps = pricing.discount_premium_bps
            listing.accrued_interest_minor = pricing.accrued_interest_minor
            listing.accrued_interest_from_date = pricing.accrued_interest_from_date
            listing.accrued_interest_to_date = pricing.accrued_interest_to_date
            listing.maker_fee_bps = pricing.maker_fee_bps
            listing.taker_fee_bps = pricing.taker_fee_bps
            listing.minimum_maker_fee_minor = pricing.minimum_maker_fee_minor
            listing.minimum_taker_fee_minor = pricing.minimum_taker_fee_minor
            listing.maker_fee_minor = pricing.maker_fee_minor
            listing.taker_fee_minor = pricing.taker_fee_minor
            listing.seller_net_proceeds_minor = pricing.seller_net_proceeds_minor
            listing.buyer_total_cost_minor = pricing.buyer_total_cost_minor
            listing.loan_status_at_listing = pricing.loan_status_at_listing
            listing.days_past_due = pricing.days_past_due
            listing.last_payment_date = pricing.last_payment_date
            listing.risk_acknowledgement_required = pricing.risk_acknowledgement_required
            listing.listed_at = listing.listed_at or now_utc()
            listing.public_disclosure_note = ""
            listing.metadata = {
                **cast(dict[str, Any], listing.metadata),
                "last_automatic_refresh": {
                    "source_type": source_type_clean,
                    "source_id": source_id_clean,
                    "as_of_date": str(as_of_date),
                    "price_bps_preserved": int(listing.price_bps),
                },
            }
            listing.save(
                update_fields=[
                    "status",
                    "publication_type",
                    "current_principal_minor",
                    "transfer_price_minor",
                    "discount_premium_bps",
                    "accrued_interest_minor",
                    "accrued_interest_from_date",
                    "accrued_interest_to_date",
                    "maker_fee_bps",
                    "taker_fee_bps",
                    "minimum_maker_fee_minor",
                    "minimum_taker_fee_minor",
                    "maker_fee_minor",
                    "taker_fee_minor",
                    "seller_net_proceeds_minor",
                    "buyer_total_cost_minor",
                    "loan_status_at_listing",
                    "days_past_due",
                    "last_payment_date",
                    "risk_acknowledgement_required",
                    "listed_at",
                    "approved_by_admin_id",
                    "approved_at",
                    "approval_reason",
                    "public_disclosure_note",
                    "metadata",
                    "updated_at",
                ]
            )
            event_metadata = {
                "source_type": source_type_clean,
                "source_id": source_id_clean,
                "loan_id": str(loan_ref.id),
                "loan_status": loan_status,
                "price_bps_preserved": int(listing.price_bps),
                "principal_before_minor": principal_before,
                "principal_after_minor": pricing.current_principal_minor,
                "transfer_price_before_minor": transfer_before,
                "transfer_price_after_minor": pricing.transfer_price_minor,
                "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
                "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
            }
            event_type = SecondaryMarketListingEventType.REPRICED
        refresh_event = _record_listing_event(
            listing=listing,
            actor=actor,
            event_type=event_type,
            previous_status=previous_status,
            new_status=str(listing.status),
            note="Listing economics automatically refreshed after a loan servicing change.",
            metadata=event_metadata,
            idempotency_key=event_key,
            request_fingerprint=_stable_json_fingerprint(event_metadata),
        )
        _record_audit_and_domain(
            actor=actor,
            action="secondary_market.listing_automatically_refreshed",
            event_type="SecondaryMarketListingAutomaticallyRefreshed",
            listing=listing,
            metadata=event_metadata,
            idempotency_suffix=str(refresh_event.id),
        )
        if cancelled_by_loan_status:
            _notify_seller_listing_cancelled_by_loan_status(
                listing=listing,
                loan_title=str(loan_ref.title),
                loan_status=loan_status,
                refresh_event_id=str(refresh_event.id),
            )
        refreshed.append(
            SecondaryMarketListingRefresh(
                listing_id=str(listing.id),
                holding_id=str(listing.holding_id),
                seller_user_id=str(listing.seller_user_id),
                status=str(listing.status),
                price_bps=int(listing.price_bps),
                principal_before_minor=principal_before,
                principal_after_minor=(
                    int(listing.current_principal_minor)
                    if not automatically_cancelled
                    else holding_principal
                ),
                transfer_price_before_minor=transfer_before,
                transfer_price_after_minor=(
                    int(listing.transfer_price_minor) if not automatically_cancelled else 0
                ),
                automatically_cancelled=automatically_cancelled,
            )
        )
    return refreshed


def _existing_listing_edit_for_idempotency(
    *,
    listing_id: str,
    idempotency_key: str,
    expected_fingerprint: str,
) -> SecondaryMarketListing | None:
    event = (
        SecondaryMarketListingEvent.objects.select_related("listing")
        .filter(idempotency_key=idempotency_key)
        .first()
    )
    if event is None:
        return None
    if (
        str(event.listing_id) != str(listing_id)
        or str(event.event_type) != SecondaryMarketListingEventType.EDITED
        or event.request_fingerprint != expected_fingerprint
    ):
        raise SecondaryMarketValidationError(
            "Idempotency key was already used for a different listing edit."
        )
    return cast(SecondaryMarketListing, event.listing)


def _record_audit_and_domain(
    *,
    actor: Model,
    action: str,
    event_type: str,
    listing: SecondaryMarketListing,
    metadata: dict[str, Any],
    idempotency_suffix: str = "",
) -> None:
    actor_ref = actor_ref_for_user(actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action=action,
            target_type="SecondaryMarketListing",
            target_id=str(listing.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type=event_type,
            aggregate_type="SecondaryMarketListing",
            aggregate_id=str(listing.id),
            payload=metadata,
            idempotency_key=(
                f"secondary-listing:{listing.id}:{event_type}:{idempotency_suffix}"
                if idempotency_suffix
                else f"secondary-listing:{listing.id}:{event_type}"
            ),
        )
    )


def _open_listing_exists_for_holding(holding_id: str) -> bool:
    return SecondaryMarketListing.objects.filter(
        holding_id=cast(Any, holding_id),
        status__in=[
            SecondaryMarketListingStatus.ACTIVE,
            SecondaryMarketListingStatus.APPROVAL_REQUESTED,
        ],
    ).exists()


def create_secondary_market_listing(
    command: CreateSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_investor_financial_access(command.actor)
    seller_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    price_bps = _validate_listing_price_bps(command.price_bps)
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_related("loan", "currency")
        .filter(id=command.holding_id, investor_user_id=command.actor.pk)
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Holding does not exist.")
    holding_ref = cast(Any, holding)
    loan = cast(Model, holding_ref.loan)
    loan_ref = cast(Any, loan)
    if str(holding_ref.status) != "active":
        raise SecondaryMarketValidationError("Only active holdings can be listed.")
    if int(holding_ref.current_principal_minor) <= 0:
        raise SecondaryMarketValidationError("Only holdings with principal can be listed.")
    if str(holding_ref.currency_id) != str(loan_ref.currency_id):
        raise SecondaryMarketValidationError("Holding currency does not match loan currency.")
    _require_listable_loan_status(loan)
    _validate_loan_listing_price(loan, price_bps)
    currency = _enabled_currency(str(holding_ref.currency_id))
    _validate_listing_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        holding=holding,
        price_bps=price_bps,
    )
    snapshot_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=price_bps,
        as_of_date=snapshot_date,
    )
    request_fingerprint = _listing_request_fingerprint(
        command,
        seller_user_id=seller_user_id,
        loan_id=str(loan_ref.id),
        pricing=pricing,
        currency_code=currency.code,
        idempotency_key=idempotency_key,
    )
    existing = _existing_listing_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    if _open_listing_exists_for_holding(str(holding_ref.id)):
        raise SecondaryMarketValidationError(
            "Holding already has an open secondary-market listing."
        )

    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=SECONDARY_MARKET_LISTING_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={"holding_id": command.holding_id, "price_bps": command.price_bps},
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc

    return _create_secondary_market_listing_after_sensitive_code(command)


@transaction.atomic
def _create_secondary_market_listing_after_sensitive_code(
    command: CreateSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_investor_financial_access(command.actor)
    seller_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    price_bps = _validate_listing_price_bps(command.price_bps)
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_for_update()
        .select_related("loan", "currency")
        .filter(id=command.holding_id, investor_user_id=command.actor.pk)
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Holding does not exist.")
    holding_ref = cast(Any, holding)
    loan = cast(Model, holding_ref.loan)
    loan_ref = cast(Any, loan)
    if str(holding_ref.status) != "active":
        raise SecondaryMarketValidationError("Only active holdings can be listed.")
    if int(holding_ref.current_principal_minor) <= 0:
        raise SecondaryMarketValidationError("Only holdings with principal can be listed.")
    if str(holding_ref.currency_id) != str(loan_ref.currency_id):
        raise SecondaryMarketValidationError("Holding currency does not match loan currency.")
    _require_listable_loan_status(loan)
    _validate_loan_listing_price(loan, price_bps)
    currency = _enabled_currency(str(holding_ref.currency_id))
    acceptance = _validate_listing_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        holding=holding,
        price_bps=price_bps,
    )
    snapshot_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=price_bps,
        as_of_date=snapshot_date,
    )
    request_fingerprint = _listing_request_fingerprint(
        command,
        seller_user_id=seller_user_id,
        loan_id=str(loan_ref.id),
        pricing=pricing,
        currency_code=currency.code,
        idempotency_key=idempotency_key,
    )
    existing = _existing_listing_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    if _open_listing_exists_for_holding(str(holding_ref.id)):
        raise SecondaryMarketValidationError(
            "Holding already has an open secondary-market listing."
        )
    now = now_utc()
    # _require_listable_loan_status admits performing loans only (rule C18), so every
    # new listing is published automatically; nothing waits for an admin approval.
    status = SecondaryMarketListingStatus.ACTIVE
    publication_type = SecondaryMarketListingPublicationType.AUTOMATIC
    metadata = {
        LISTING_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "pricing_date": str(snapshot_date),
        "notes": command.notes.strip(),
        "terms_context": {
            "context_type": LISTING_CONTEXT_TYPE,
            "context_id": str(holding_ref.id),
        },
        "accrual_day_count": "ACT/365",
    }
    try:
        listing = SecondaryMarketListing.objects.create(
            holding=cast(Any, holding),
            loan=cast(Any, loan),
            seller_user_id=command.actor.pk,
            status=status,
            publication_type=publication_type,
            current_principal_minor=pricing.current_principal_minor,
            currency=currency,
            price_bps=price_bps,
            transfer_price_minor=pricing.transfer_price_minor,
            discount_premium_bps=pricing.discount_premium_bps,
            accrued_interest_minor=pricing.accrued_interest_minor,
            accrued_interest_from_date=pricing.accrued_interest_from_date,
            accrued_interest_to_date=pricing.accrued_interest_to_date,
            maker_fee_bps=pricing.maker_fee_bps,
            taker_fee_bps=pricing.taker_fee_bps,
            minimum_maker_fee_minor=pricing.minimum_maker_fee_minor,
            minimum_taker_fee_minor=pricing.minimum_taker_fee_minor,
            maker_fee_minor=pricing.maker_fee_minor,
            taker_fee_minor=pricing.taker_fee_minor,
            seller_net_proceeds_minor=pricing.seller_net_proceeds_minor,
            buyer_total_cost_minor=pricing.buyer_total_cost_minor,
            loan_status_at_listing=pricing.loan_status_at_listing,
            days_past_due=pricing.days_past_due,
            last_payment_date=pricing.last_payment_date,
            risk_acknowledgement_required=pricing.risk_acknowledgement_required,
            document_acceptance=cast(Any, acceptance),
            listed_at=now,
            created_by_user_id=command.actor.pk,
            metadata=metadata,
            idempotency_key=idempotency_key,
        )
    except IntegrityError:
        existing_after_race = _existing_listing_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is not None:
            return existing_after_race
        if _open_listing_exists_for_holding(str(holding_ref.id)):
            raise SecondaryMarketValidationError(
                "Holding already has an open secondary-market listing."
            ) from None
        raise
    event_metadata = {
        "seller_user_id": seller_user_id,
        "holding_id": str(holding_ref.id),
        "loan_id": str(loan_ref.id),
        "currency": currency.code,
        "current_principal_minor": pricing.current_principal_minor,
        "price_bps": price_bps,
        "transfer_price_minor": pricing.transfer_price_minor,
        "accrued_interest_minor": pricing.accrued_interest_minor,
        "maker_fee_minor": pricing.maker_fee_minor,
        "taker_fee_minor": pricing.taker_fee_minor,
        "loan_status_at_listing": pricing.loan_status_at_listing,
        "risk_acknowledgement_required": pricing.risk_acknowledgement_required,
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.CREATED,
        new_status=listing.status,
        note=command.notes,
        metadata=event_metadata,
    )
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.AUTO_PUBLISHED,
        new_status=listing.status,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_created",
        event_type="SecondaryMarketListingCreated",
        listing=listing,
        metadata=event_metadata,
    )
    status_label = "active"
    _enqueue_investor_email(
        investor_user_id=seller_user_id,
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing {status_label}",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing for loan "
            f"{loan_ref.title} is {status_label}.\n\n"
            f"Current principal: "
            f"{format_amount_minor(pricing.current_principal_minor, currency.code)}.\n"
            f"Transfer price: {format_amount_minor(pricing.transfer_price_minor, currency.code)}.\n"
            f"Loan status disclosed at listing: {pricing.loan_status_at_listing}."
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:created",
        metadata=event_metadata,
    )
    return listing


def _require_unused_listing_acceptance(holding_id: Any, acceptance_id: uuid.UUID) -> None:
    if (
        SecondaryMarketListing.objects.filter(
            holding_id=holding_id, document_acceptance_id=acceptance_id
        ).exists()
        or SecondaryMarketListingEvent.objects.filter(
            listing__holding_id=holding_id,
            metadata__previous__document_acceptance_id=str(acceptance_id),
        ).exists()
    ):
        raise SecondaryMarketValidationError(
            "A fresh terms acceptance is required to edit a listing."
        )


def edit_secondary_market_listing(
    command: EditSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_investor_financial_access(command.actor)
    seller_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    _validate_listing_price_bps(command.price_bps)
    request_fingerprint = _listing_edit_request_fingerprint(
        command,
        seller_user_id=seller_user_id,
        idempotency_key=idempotency_key,
    )
    existing = _existing_listing_edit_for_idempotency(
        listing_id=command.listing_id,
        idempotency_key=idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    listing = (
        SecondaryMarketListing.objects.select_related("holding")
        .filter(id=command.listing_id, seller_user_id=command.actor.pk)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    if listing.status not in {
        SecondaryMarketListingStatus.ACTIVE,
        SecondaryMarketListingStatus.APPROVAL_REQUESTED,
    }:
        raise SecondaryMarketValidationError("Only open listings can be edited.")
    _validate_loan_listing_price(cast(Model, listing.loan), command.price_bps)
    acceptance = _validate_listing_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        holding=cast(Model, listing.holding),
        price_bps=command.price_bps,
    )
    _require_unused_listing_acceptance(listing.holding_id, cast(Any, acceptance).pk)
    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=SECONDARY_MARKET_LISTING_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={"listing_id": command.listing_id, "price_bps": command.price_bps},
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc
    return _edit_secondary_market_listing_after_sensitive_code(command)


@transaction.atomic
def _edit_secondary_market_listing_after_sensitive_code(
    command: EditSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_investor_financial_access(command.actor)
    seller_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    price_bps = _validate_listing_price_bps(command.price_bps)
    request_fingerprint = _listing_edit_request_fingerprint(
        command,
        seller_user_id=seller_user_id,
        idempotency_key=idempotency_key,
    )
    existing = _existing_listing_edit_for_idempotency(
        listing_id=command.listing_id,
        idempotency_key=idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    locator = (
        SecondaryMarketListing.objects.filter(
            id=command.listing_id,
            seller_user_id=command.actor.pk,
        )
        .values("loan_id", "holding_id")
        .first()
    )
    if locator is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")

    # Servicing mutations lock loan -> holding -> listing. Keep the same order
    # here so an edit cannot deadlock with repayment-driven automatic repricing.
    loan_model = _model("loans", "Loan")
    loan = cast(
        Model | None,
        loan_model.objects.select_for_update().filter(id=locator["loan_id"]).first(),
    )
    if loan is None:
        raise SecondaryMarketValidationError("Listing loan does not exist.")
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_for_update()
        .select_related("currency")
        .filter(
            id=locator["holding_id"],
            loan_id=locator["loan_id"],
            investor_user_id=command.actor.pk,
        )
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Holding does not exist.")
    listing = (
        SecondaryMarketListing.objects.select_for_update()
        .select_related("currency")
        .filter(id=command.listing_id, seller_user_id=command.actor.pk)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    if listing.status not in {
        SecondaryMarketListingStatus.ACTIVE,
        SecondaryMarketListingStatus.APPROVAL_REQUESTED,
    }:
        raise SecondaryMarketValidationError("Only open listings can be edited.")
    if str(listing.loan_id) != str(locator["loan_id"]) or str(listing.holding_id) != str(
        locator["holding_id"]
    ):
        raise SecondaryMarketValidationError("Listing ownership changed during the edit.")
    holding_ref = cast(Any, holding)
    loan_ref = cast(Any, loan)
    if str(holding_ref.status) != "active" or int(holding_ref.current_principal_minor) <= 0:
        raise SecondaryMarketValidationError("Only active holdings with principal can be listed.")
    if str(holding_ref.currency_id) != str(loan_ref.currency_id):
        raise SecondaryMarketValidationError("Holding currency does not match loan currency.")
    _require_listable_loan_status(loan)
    _validate_loan_listing_price(loan, price_bps)
    acceptance = _validate_listing_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        holding=holding,
        price_bps=price_bps,
    )
    _require_unused_listing_acceptance(holding.pk, cast(Any, acceptance).pk)

    snapshot_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=price_bps,
        as_of_date=snapshot_date,
    )
    previous_status = str(listing.status)
    previous_values = {
        "price_bps": int(listing.price_bps),
        "current_principal_minor": int(listing.current_principal_minor),
        "transfer_price_minor": int(listing.transfer_price_minor),
        "seller_net_proceeds_minor": int(listing.seller_net_proceeds_minor),
        "document_acceptance_id": str(listing.document_acceptance_id),
    }
    now = now_utc()
    # Only performing loans pass _require_listable_loan_status (rule C18).
    listing.status = SecondaryMarketListingStatus.ACTIVE
    listing.publication_type = SecondaryMarketListingPublicationType.AUTOMATIC
    listing.current_principal_minor = pricing.current_principal_minor
    listing.price_bps = price_bps
    listing.transfer_price_minor = pricing.transfer_price_minor
    listing.discount_premium_bps = pricing.discount_premium_bps
    listing.accrued_interest_minor = pricing.accrued_interest_minor
    listing.accrued_interest_from_date = pricing.accrued_interest_from_date
    listing.accrued_interest_to_date = pricing.accrued_interest_to_date
    listing.maker_fee_bps = pricing.maker_fee_bps
    listing.taker_fee_bps = pricing.taker_fee_bps
    listing.minimum_maker_fee_minor = pricing.minimum_maker_fee_minor
    listing.minimum_taker_fee_minor = pricing.minimum_taker_fee_minor
    listing.maker_fee_minor = pricing.maker_fee_minor
    listing.taker_fee_minor = pricing.taker_fee_minor
    listing.seller_net_proceeds_minor = pricing.seller_net_proceeds_minor
    listing.buyer_total_cost_minor = pricing.buyer_total_cost_minor
    listing.loan_status_at_listing = pricing.loan_status_at_listing
    listing.days_past_due = pricing.days_past_due
    listing.last_payment_date = pricing.last_payment_date
    listing.risk_acknowledgement_required = pricing.risk_acknowledgement_required
    listing.document_acceptance = cast(Any, acceptance)
    listing.listed_at = now
    listing.approved_by_admin_id = None
    listing.approved_at = None
    listing.approval_reason = ""
    listing.public_disclosure_note = ""
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        "last_edit": {
            "edited_at": now.isoformat(),
            "edited_by_user_id": seller_user_id,
            "pricing_date": str(snapshot_date),
            "notes": command.notes.strip(),
        },
    }
    listing.save(
        update_fields=[
            "status",
            "publication_type",
            "current_principal_minor",
            "price_bps",
            "transfer_price_minor",
            "discount_premium_bps",
            "accrued_interest_minor",
            "accrued_interest_from_date",
            "accrued_interest_to_date",
            "maker_fee_bps",
            "taker_fee_bps",
            "minimum_maker_fee_minor",
            "minimum_taker_fee_minor",
            "maker_fee_minor",
            "taker_fee_minor",
            "seller_net_proceeds_minor",
            "buyer_total_cost_minor",
            "loan_status_at_listing",
            "days_past_due",
            "last_payment_date",
            "risk_acknowledgement_required",
            "document_acceptance",
            "listed_at",
            "approved_by_admin_id",
            "approved_at",
            "approval_reason",
            "public_disclosure_note",
            "metadata",
            "updated_at",
        ]
    )
    event_metadata = {
        "seller_user_id": seller_user_id,
        "holding_id": str(holding_ref.id),
        "loan_id": str(loan_ref.id),
        "currency": str(listing.currency_id),
        "previous": previous_values,
        "current_principal_minor": pricing.current_principal_minor,
        "price_bps": price_bps,
        "transfer_price_minor": pricing.transfer_price_minor,
        "accrued_interest_minor": pricing.accrued_interest_minor,
        "maker_fee_minor": pricing.maker_fee_minor,
        "taker_fee_minor": pricing.taker_fee_minor,
        "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
        "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
        "loan_status_at_listing": pricing.loan_status_at_listing,
        "risk_acknowledgement_required": pricing.risk_acknowledgement_required,
        "document_acceptance_id": str(cast(Any, acceptance).pk),
    }
    try:
        with transaction.atomic():
            edit_event = _record_listing_event(
                listing=listing,
                actor=command.actor,
                event_type=SecondaryMarketListingEventType.EDITED,
                previous_status=previous_status,
                new_status=str(listing.status),
                note=command.notes,
                metadata=event_metadata,
                idempotency_key=idempotency_key,
                request_fingerprint=request_fingerprint,
            )
    except IntegrityError as exc:
        existing_after_race = _existing_listing_edit_for_idempotency(
            listing_id=command.listing_id,
            idempotency_key=idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is not None:
            return existing_after_race
        raise SecondaryMarketValidationError(
            "Listing edit could not be recorded idempotently."
        ) from exc
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_edited",
        event_type="SecondaryMarketListingEdited",
        listing=listing,
        metadata=event_metadata,
        idempotency_suffix=str(edit_event.id),
    )
    status_label = "active"
    _enqueue_investor_email(
        investor_user_id=seller_user_id,
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing updated",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing for loan "
            f"{loan_ref.title} was updated and is now {status_label}.\n\n"
            f"Current principal: "
            f"{format_amount_minor(pricing.current_principal_minor, str(listing.currency_id))}.\n"
            f"Transfer price: "
            f"{format_amount_minor(pricing.transfer_price_minor, str(listing.currency_id))}."
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:edited:{edit_event.id}",
        metadata=event_metadata,
    )
    return listing


def _ensure_transition_idempotency(
    *,
    listing: SecondaryMarketListing,
    metadata_key: str,
    idempotency_key_metadata_key: str,
    idempotency_key: str,
    expected_fingerprint: str,
    terminal_status: SecondaryMarketListingStatus,
) -> bool:
    metadata = cast(dict[str, Any], listing.metadata)
    if str(listing.status) != terminal_status:
        return False
    if (
        metadata.get(idempotency_key_metadata_key) == idempotency_key
        and metadata.get(metadata_key) == expected_fingerprint
    ):
        return True
    raise SecondaryMarketValidationError("Listing is not in the required status.")


@transaction.atomic
def list_admin_secondary_market_listings(
    *,
    actor: Model,
    status: str = "",
    limit: int = 100,
) -> list[SecondaryMarketListing]:
    """Admin table listing of secondary-market listings, newest first."""
    _require_admin_actor(actor)
    queryset = SecondaryMarketListing.objects.select_related("currency", "loan").order_by(
        "-created_at", "-id"
    )
    cleaned_status = status.strip().lower()
    if cleaned_status:
        valid = {choice.value for choice in SecondaryMarketListingStatus}
        if cleaned_status not in valid:
            raise SecondaryMarketValidationError("Unknown listing status filter.")
        queryset = queryset.filter(status=cleaned_status)
    listings = list(queryset[: max(1, min(int(limit), 250))])
    user_model = get_user_model()
    sellers = {
        str(user.pk): user
        for user in user_model.objects.filter(
            id__in={listing.seller_user_id for listing in listings}
        )
    }
    for listing in listings:
        listing_ref = cast(Any, listing)
        seller = sellers.get(str(listing_ref.seller_user_id))
        listing_ref.seller_email = str(getattr(seller, "email", "") or "")
        listing_ref.seller_full_name = str(getattr(seller, "full_name", "") or "")
    return listings


@transaction.atomic
def approve_secondary_market_listing(
    command: ApproveSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    """Legacy admin approval. No new listing waits for approval (rule C18).

    Kept so an old ``approval_requested`` row can be resolved safely: approval never
    publishes a listing whose loan is not performing.
    """
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    reason = _clean_required(command.reason, "Approval reason")
    disclosure_note = _clean_required(command.disclosure_note, "Disclosure note")
    listing = (
        SecondaryMarketListing.objects.select_for_update()
        .select_related("loan")
        .filter(id=command.listing_id)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    fingerprint = _admin_transition_fingerprint(
        listing_id=str(listing.id),
        action="approve",
        reason=reason,
        disclosure_note=disclosure_note,
        idempotency_key=idempotency_key,
    )
    if _ensure_transition_idempotency(
        listing=listing,
        metadata_key=APPROVAL_FINGERPRINT_METADATA_KEY,
        idempotency_key_metadata_key=APPROVAL_IDEMPOTENCY_METADATA_KEY,
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
        terminal_status=SecondaryMarketListingStatus.ACTIVE,
    ):
        return listing
    if listing.status != SecondaryMarketListingStatus.APPROVAL_REQUESTED:
        raise SecondaryMarketValidationError("Only requested listings can be approved.")
    _require_listable_loan_status(cast(Model, listing.loan))
    previous_status = str(listing.status)
    now = now_utc()
    listing.status = SecondaryMarketListingStatus.ACTIVE
    listing.listed_at = now
    listing.approved_by_admin_id = command.actor.pk
    listing.approved_at = now
    listing.approval_reason = reason
    listing.public_disclosure_note = disclosure_note
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        APPROVAL_IDEMPOTENCY_METADATA_KEY: idempotency_key,
        APPROVAL_FINGERPRINT_METADATA_KEY: fingerprint,
    }
    listing.save(
        update_fields=[
            "status",
            "listed_at",
            "approved_by_admin_id",
            "approved_at",
            "approval_reason",
            "public_disclosure_note",
            "metadata",
            "updated_at",
        ]
    )
    event_metadata = {
        "reason": reason,
        "disclosure_note": disclosure_note,
        "approved_by_admin_id": str(command.actor.pk),
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.APPROVED,
        previous_status=previous_status,
        new_status=listing.status,
        note=reason,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_approved",
        event_type="SecondaryMarketListingApproved",
        listing=listing,
        metadata=event_metadata,
    )
    _enqueue_investor_email(
        investor_user_id=str(listing.seller_user_id),
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing approved",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing is now visible "
            "to eligible buyers.\n\n"
            f"Disclosure note: {disclosure_note}"
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:approved",
        metadata=event_metadata,
    )
    return listing


@transaction.atomic
def reject_secondary_market_listing(
    command: RejectSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    reason = _clean_required(command.reason, "Rejection reason")
    listing = (
        SecondaryMarketListing.objects.select_for_update().filter(id=command.listing_id).first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    fingerprint = _admin_transition_fingerprint(
        listing_id=str(listing.id),
        action="reject",
        reason=reason,
        idempotency_key=idempotency_key,
    )
    if _ensure_transition_idempotency(
        listing=listing,
        metadata_key=REJECTION_FINGERPRINT_METADATA_KEY,
        idempotency_key_metadata_key=REJECTION_IDEMPOTENCY_METADATA_KEY,
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
        terminal_status=SecondaryMarketListingStatus.REJECTED,
    ):
        return listing
    if listing.status != SecondaryMarketListingStatus.APPROVAL_REQUESTED:
        raise SecondaryMarketValidationError("Only requested listings can be rejected.")
    previous_status = str(listing.status)
    now = now_utc()
    listing.status = SecondaryMarketListingStatus.REJECTED
    listing.rejected_by_admin_id = command.actor.pk
    listing.rejected_at = now
    listing.rejection_reason = reason
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        REJECTION_IDEMPOTENCY_METADATA_KEY: idempotency_key,
        REJECTION_FINGERPRINT_METADATA_KEY: fingerprint,
    }
    listing.save(
        update_fields=[
            "status",
            "rejected_by_admin_id",
            "rejected_at",
            "rejection_reason",
            "metadata",
            "updated_at",
        ]
    )
    event_metadata = {
        "reason": reason,
        "rejected_by_admin_id": str(command.actor.pk),
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.REJECTED,
        previous_status=previous_status,
        new_status=listing.status,
        note=reason,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_rejected",
        event_type="SecondaryMarketListingRejected",
        listing=listing,
        metadata=event_metadata,
    )
    _enqueue_investor_email(
        investor_user_id=str(listing.seller_user_id),
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing rejected",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing request was "
            f"rejected.\n\nReason: {reason}"
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:rejected",
        metadata=event_metadata,
    )
    return listing


@transaction.atomic
def remove_secondary_market_listing(
    command: RemoveSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    reason = _clean_required(command.reason, "Removal reason")
    listing = (
        SecondaryMarketListing.objects.select_for_update().filter(id=command.listing_id).first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    fingerprint = _admin_transition_fingerprint(
        listing_id=str(listing.id),
        action="remove",
        reason=reason,
        idempotency_key=idempotency_key,
    )
    if _ensure_transition_idempotency(
        listing=listing,
        metadata_key=REMOVAL_FINGERPRINT_METADATA_KEY,
        idempotency_key_metadata_key=REMOVAL_IDEMPOTENCY_METADATA_KEY,
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
        terminal_status=SecondaryMarketListingStatus.REMOVED,
    ):
        return listing
    if listing.status not in {
        SecondaryMarketListingStatus.ACTIVE,
        SecondaryMarketListingStatus.APPROVAL_REQUESTED,
    }:
        raise SecondaryMarketValidationError("Only open listings can be removed.")
    previous_status = str(listing.status)
    now = now_utc()
    listing.status = SecondaryMarketListingStatus.REMOVED
    listing.removed_by_admin_id = command.actor.pk
    listing.removed_at = now
    listing.removal_reason = reason
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        REMOVAL_IDEMPOTENCY_METADATA_KEY: idempotency_key,
        REMOVAL_FINGERPRINT_METADATA_KEY: fingerprint,
    }
    listing.save(
        update_fields=[
            "status",
            "removed_by_admin_id",
            "removed_at",
            "removal_reason",
            "metadata",
            "updated_at",
        ]
    )
    event_metadata = {
        "reason": reason,
        "removed_by_admin_id": str(command.actor.pk),
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.REMOVED,
        previous_status=previous_status,
        new_status=listing.status,
        note=reason,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_removed",
        event_type="SecondaryMarketListingRemoved",
        listing=listing,
        metadata=event_metadata,
    )
    _enqueue_investor_email(
        investor_user_id=str(listing.seller_user_id),
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing removed",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing was removed by "
            f"Garanta.\n\nReason: {reason}"
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:removed",
        metadata=event_metadata,
    )
    return listing


@transaction.atomic
def cancel_secondary_market_listing(
    command: CancelSecondaryMarketListingCommand,
) -> SecondaryMarketListing:
    _require_investor_financial_access(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    reason = _clean_required(command.reason, "Cancellation reason")
    listing = (
        SecondaryMarketListing.objects.select_for_update().filter(id=command.listing_id).first()
    )
    if listing is None or str(listing.seller_user_id) != str(command.actor.pk):
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    fingerprint = _admin_transition_fingerprint(
        listing_id=str(listing.id),
        action="cancel",
        reason=reason,
        idempotency_key=idempotency_key,
    )
    if _ensure_transition_idempotency(
        listing=listing,
        metadata_key=CANCELLATION_FINGERPRINT_METADATA_KEY,
        idempotency_key_metadata_key=CANCELLATION_IDEMPOTENCY_METADATA_KEY,
        idempotency_key=idempotency_key,
        expected_fingerprint=fingerprint,
        terminal_status=SecondaryMarketListingStatus.CANCELLED,
    ):
        return listing
    if listing.status not in {
        SecondaryMarketListingStatus.ACTIVE,
        SecondaryMarketListingStatus.APPROVAL_REQUESTED,
    }:
        raise SecondaryMarketValidationError("Only open listings can be cancelled.")
    previous_status = str(listing.status)
    now = now_utc()
    listing.status = SecondaryMarketListingStatus.CANCELLED
    listing.cancelled_by_user_id = command.actor.pk
    listing.cancelled_at = now
    listing.cancellation_reason = reason
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        CANCELLATION_IDEMPOTENCY_METADATA_KEY: idempotency_key,
        CANCELLATION_FINGERPRINT_METADATA_KEY: fingerprint,
    }
    listing.save(
        update_fields=[
            "status",
            "cancelled_by_user_id",
            "cancelled_at",
            "cancellation_reason",
            "metadata",
            "updated_at",
        ]
    )
    event_metadata = {
        "reason": reason,
        "cancelled_by_user_id": str(command.actor.pk),
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.CANCELLED,
        previous_status=previous_status,
        new_status=listing.status,
        note=reason,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.listing_cancelled",
        event_type="SecondaryMarketListingCancelled",
        listing=listing,
        metadata=event_metadata,
    )
    _enqueue_investor_email(
        investor_user_id=str(listing.seller_user_id),
        topic="email.secondary_market_listing_status",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market listing cancelled",
        body_text=(
            f"Your {settings.PLATFORM_BRAND_NAME} secondary-market listing was cancelled.\n\n"
            f"Reason: {reason}"
        ),
        template_key="secondary_market.listing_status.v1",
        idempotency_key=f"email:secondary-listing:{listing.id}:cancelled",
        metadata=event_metadata,
    )
    return listing


def purchase_secondary_market_listing(
    command: PurchaseSecondaryMarketListingCommand,
) -> SecondaryMarketPurchase:
    _require_investor_financial_access(command.actor)
    # 18.10: declarations missing, a necessary review open or re-verification overdue.
    _compliance: Any = import_module("backend.apps.kyc_compliance.declarations")
    _block = _compliance.investment_block(command.actor)
    if _block is not None:
        raise SecondaryMarketValidationError(_compliance.BLOCK_MESSAGES[_block])
    buyer_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    _validate_expected_purchase_values(command)
    replay = _existing_purchase_replay(
        command,
        buyer_user_id=buyer_user_id,
        idempotency_key=idempotency_key,
    )
    if replay is not None:
        return replay

    listing = (
        SecondaryMarketListing.objects.select_related(
            "holding",
            "loan",
            "loan__originator_profile",
            "loan__originator_profile__originator",
            "loan__originator_profile__current_import",
            "currency",
        )
        .filter(id=command.listing_id)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    replay_after_listing_read = _existing_purchase_replay(
        command,
        buyer_user_id=buyer_user_id,
        idempotency_key=idempotency_key,
    )
    if replay_after_listing_read is not None:
        return replay_after_listing_read
    if listing.status != SecondaryMarketListingStatus.ACTIVE:
        raise SecondaryMarketValidationError("Secondary-market listing is not active.")
    seller_user_id = str(listing.seller_user_id)
    if seller_user_id == buyer_user_id:
        raise SecondaryMarketValidationError("Buyer cannot purchase their own listing.")
    if SecondaryMarketPurchase.objects.filter(listing=listing).exists():
        raise SecondaryMarketValidationError("Secondary-market listing has already been sold.")

    loan_model = _model("loans", "Loan")
    loan = cast(Model | None, loan_model.objects.filter(id=listing.loan_id).first())
    if loan is None:
        raise SecondaryMarketValidationError("Listing loan does not exist.")
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_related("currency").filter(id=listing.holding_id).first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Seller holding does not exist.")
    holding_ref = cast(Any, holding)
    loan_ref = cast(Any, loan)
    _require_purchasable_loan_status(loan)
    _validate_loan_listing_price(loan, int(listing.price_bps))
    if str(holding_ref.status) != "active":
        raise SecondaryMarketValidationError("Seller holding is no longer active.")
    if str(holding_ref.investor_user_id) != seller_user_id:
        raise SecondaryMarketValidationError("Seller holding no longer belongs to the seller.")
    if str(holding_ref.loan_id) != str(loan_ref.id):
        raise SecondaryMarketValidationError("Seller holding no longer matches the listed loan.")
    if str(holding_ref.currency_id) != str(listing.currency_id):
        raise SecondaryMarketValidationError("Seller holding currency has changed.")
    if int(holding_ref.current_principal_minor) != int(listing.current_principal_minor):
        raise SecondaryMarketValidationError("Seller holding principal has changed.")
    if str(loan_ref.status) != str(listing.loan_status_at_listing):
        raise SecondaryMarketValidationError(
            "Loan status changed after listing; seller must relist with current disclosures."
        )
    if listing.risk_acknowledgement_required and not command.risk_acknowledgement_accepted:
        raise SecondaryMarketValidationError(
            "Buyer must acknowledge the non-standard listing risk disclosure."
        )
    # Early check before the email code is used; it repeats under the loan lock.
    _assert_transfer_within_investor_limit(
        loan=loan,
        buyer_user_id=buyer_user_id,
        seller_user_id=seller_user_id,
        holding_id=str(holding_ref.id),
    )

    acceptance = _validate_purchase_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        listing=listing,
    )
    settlement_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=int(listing.price_bps),
        as_of_date=settlement_date,
        listing_maker_fee=_listing_maker_fee(listing),
    )
    if pricing.loan_status_at_listing != str(listing.loan_status_at_listing):
        raise SecondaryMarketValidationError(
            "Loan status changed after listing; seller must relist with current disclosures."
        )
    # Early check before the email code is consumed, so a buyer whose review went
    # stale can review the new price and confirm again with the same code. The
    # authoritative check repeats under the settlement row locks.
    _require_reviewed_purchase_economics(
        command=command,
        acceptance=acceptance,
        listing=listing,
        price_bps=int(listing.price_bps),
        pricing=pricing,
    )
    request_fingerprint = _purchase_request_fingerprint(
        command,
        buyer_user_id=buyer_user_id,
        seller_user_id=seller_user_id,
        holding_id=str(holding_ref.id),
        loan_id=str(loan_ref.id),
        price_bps=int(listing.price_bps),
        pricing=pricing,
        currency_code=str(listing.currency_id),
        risk_acknowledgement_accepted=bool(command.risk_acknowledgement_accepted),
        idempotency_key=idempotency_key,
    )
    existing = _existing_purchase_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=SECONDARY_MARKET_PURCHASE_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={
                    "amount_minor": command.expected_buyer_total_cost_minor,
                    "currency": str(listing.currency_id),
                    "listing_id": str(listing.id),
                },
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc

    return _purchase_secondary_market_listing_after_sensitive_code(command)


@transaction.atomic
def _purchase_secondary_market_listing_after_sensitive_code(
    command: PurchaseSecondaryMarketListingCommand,
) -> SecondaryMarketPurchase:
    _require_investor_financial_access(command.actor)
    buyer_user_id = str(command.actor.pk)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    _validate_expected_purchase_values(command)
    replay = _existing_purchase_replay(
        command,
        buyer_user_id=buyer_user_id,
        idempotency_key=idempotency_key,
    )
    if replay is not None:
        return replay
    locator = (
        SecondaryMarketListing.objects.filter(id=command.listing_id)
        .values("loan_id", "holding_id")
        .first()
    )
    if locator is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")

    # Match servicing's loan -> holding -> listing lock order. This serializes a
    # purchase against repayment/recovery repricing without circular waits.
    loan_model = _model("loans", "Loan")
    loan = cast(
        Model | None,
        loan_model.objects.select_for_update().filter(id=locator["loan_id"]).first(),
    )
    if loan is None:
        raise SecondaryMarketValidationError("Listing loan does not exist.")
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_for_update()
        .select_related("currency")
        .filter(id=locator["holding_id"], loan_id=locator["loan_id"])
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Seller holding does not exist.")
    listing = (
        SecondaryMarketListing.objects.select_for_update()
        .select_related("currency")
        .filter(id=command.listing_id)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing does not exist.")
    replay_after_listing_lock = _existing_purchase_replay(
        command,
        buyer_user_id=buyer_user_id,
        idempotency_key=idempotency_key,
    )
    if replay_after_listing_lock is not None:
        return replay_after_listing_lock
    if listing.status != SecondaryMarketListingStatus.ACTIVE:
        raise SecondaryMarketValidationError("Secondary-market listing is not active.")
    seller_user_id = str(listing.seller_user_id)
    if seller_user_id == buyer_user_id:
        raise SecondaryMarketValidationError("Buyer cannot purchase their own listing.")
    if SecondaryMarketPurchase.objects.filter(listing=listing).exists():
        raise SecondaryMarketValidationError("Secondary-market listing has already been sold.")
    if str(listing.loan_id) != str(locator["loan_id"]) or str(listing.holding_id) != str(
        locator["holding_id"]
    ):
        raise SecondaryMarketValidationError("Listing changed during purchase settlement.")
    holding_ref = cast(Any, holding)
    loan_ref = cast(Any, loan)
    _require_purchasable_loan_status(loan)
    _validate_loan_listing_price(loan, int(listing.price_bps))
    if str(holding_ref.status) != "active":
        raise SecondaryMarketValidationError("Seller holding is no longer active.")
    if str(holding_ref.investor_user_id) != seller_user_id:
        raise SecondaryMarketValidationError("Seller holding no longer belongs to the seller.")
    if str(holding_ref.loan_id) != str(loan_ref.id):
        raise SecondaryMarketValidationError("Seller holding no longer matches the listed loan.")
    if str(holding_ref.currency_id) != str(listing.currency_id):
        raise SecondaryMarketValidationError("Seller holding currency has changed.")
    if int(holding_ref.current_principal_minor) != int(listing.current_principal_minor):
        raise SecondaryMarketValidationError("Seller holding principal has changed.")
    if str(loan_ref.status) != str(listing.loan_status_at_listing):
        raise SecondaryMarketValidationError(
            "Loan status changed after listing; seller must relist with current disclosures."
        )
    if listing.risk_acknowledgement_required and not command.risk_acknowledgement_accepted:
        raise SecondaryMarketValidationError(
            "Buyer must acknowledge the non-standard listing risk disclosure."
        )
    # The loan row is locked, and (18.9) the borrower's regime row: two new creditors of one
    # UID cannot both take the last place.
    regimes = import_module("backend.apps.marketplace_primary.creditor_regime")
    try:
        regimes.lock_borrower(loan)
    except regimes.CreditorRegimeViolation as exc:
        # Audit S6-5: a Swiss loan without a valid UID cannot change creditors.
        raise SecondaryMarketValidationError(str(exc)) from exc
    # Audit S7-2: the buyer's compliance block again, under the investor row lock.
    compliance_locked: Any = import_module("backend.apps.kyc_compliance.declarations")
    try:
        compliance_locked.assert_can_invest_locked(command.actor)
    except compliance_locked.InvestmentComplianceBlock as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc
    # Audit S7-4: no resale purchase while a security of a verified loan needs a new
    # verification (the loan row is locked above).
    proofs: Any = import_module("backend.apps.loans.security_proofs")
    try:
        proofs.assert_investment_allowed(loan)
    except proofs.SecurityProofError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc
    _assert_transfer_within_investor_limit(
        loan=loan,
        buyer_user_id=buyer_user_id,
        seller_user_id=seller_user_id,
        holding_id=str(holding_ref.id),
    )

    acceptance = _validate_purchase_acceptance(
        acceptance_id=command.document_acceptance_id,
        actor=command.actor,
        listing=listing,
    )
    settlement_at = now_utc()
    settlement_date = business_date(settlement_at)
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=int(listing.price_bps),
        as_of_date=settlement_date,
        listing_maker_fee=_listing_maker_fee(listing),
    )
    if pricing.loan_status_at_listing != str(listing.loan_status_at_listing):
        raise SecondaryMarketValidationError(
            "Loan status changed after listing; seller must relist with current disclosures."
        )
    # Loan, holding and listing rows are locked: a seller edit or servicing
    # repricing cannot change these economics between this check and the ledger.
    _require_reviewed_purchase_economics(
        command=command,
        acceptance=acceptance,
        listing=listing,
        price_bps=int(listing.price_bps),
        pricing=pricing,
    )
    if _is_originator_claim_loan(loan):
        buyer_cash_flows = _originator_holding_projection(
            holding=holding,
            as_of_date=settlement_date,
        )
    else:
        loan_schedule = (
            _servicing_services()
            .get_loan_repayment_schedule_snapshots(
                loans=[loan],
                as_of_date=settlement_date,
            )
            .get(str(loan_ref.id), [])
        )
        buyer_cash_flows = _direct_holding_projection(
            holding=holding,
            loan_schedule=loan_schedule,
        )
    buyer_projected_yield_bps = _projected_effective_yield_bps(
        initial_cost_minor=pricing.buyer_total_cost_minor,
        cash_flows=buyer_cash_flows,
        pricing_date=settlement_date,
    )
    purchase_id = uuid.uuid4()
    request_fingerprint = _purchase_request_fingerprint(
        command,
        buyer_user_id=buyer_user_id,
        seller_user_id=seller_user_id,
        holding_id=str(holding_ref.id),
        loan_id=str(loan_ref.id),
        price_bps=int(listing.price_bps),
        pricing=pricing,
        currency_code=str(listing.currency_id),
        risk_acknowledgement_accepted=bool(command.risk_acknowledgement_accepted),
        idempotency_key=idempotency_key,
    )
    existing = _existing_purchase_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    ledger = _ledger_services()
    try:
        ledger_result = ledger.settle_secondary_market_purchase_ledger(
            ledger.SettleSecondaryMarketPurchaseLedgerCommand(
                actor=command.actor,
                purchase_id=str(purchase_id),
                listing_id=str(listing.id),
                loan_id=str(loan_ref.id),
                buyer_user_id=buyer_user_id,
                seller_user_id=seller_user_id,
                currency=str(listing.currency_id),
                current_principal_minor=pricing.current_principal_minor,
                transfer_price_minor=pricing.transfer_price_minor,
                accrued_interest_minor=pricing.accrued_interest_minor,
                maker_fee_minor=pricing.maker_fee_minor,
                taker_fee_minor=pricing.taker_fee_minor,
                seller_net_proceeds_minor=pricing.seller_net_proceeds_minor,
                buyer_total_cost_minor=pricing.buyer_total_cost_minor,
                source_type="secondary_market_purchase",
                source_id=str(purchase_id),
                idempotency_key=idempotency_key,
                as_of=settlement_at,
                metadata={"request_fingerprint": request_fingerprint},
            )
        )
    except ledger.LedgerError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc

    holdings = _holdings_services()
    try:
        holding_result = holdings.transfer_holding_for_secondary_market_purchase(
            holdings.TransferSecondaryMarketHoldingCommand(
                actor=command.actor,
                seller_holding_id=str(holding_ref.id),
                buyer_user_id=buyer_user_id,
                purchase_id=str(purchase_id),
                principal_minor=pricing.current_principal_minor,
                currency=str(listing.currency_id),
                assignment_effective_at=settlement_at,
                idempotency_key=idempotency_key,
                metadata={"request_fingerprint": request_fingerprint},
            )
        )
    except holdings.HoldingsError as exc:
        raise SecondaryMarketValidationError(str(exc)) from exc

    metadata = {
        PURCHASE_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "terms_context": {
            "context_type": PURCHASE_CONTEXT_TYPE,
            "context_id": str(listing.id),
        },
        "pricing_date": str(settlement_date),
        "accrual_day_count": "ACT/365",
        "ledger_journal_entry_id": str(ledger_result.journal_entry.id),
        "seller_balance_lot_id": str(ledger_result.seller_balance_lot.id),
        "buyer_lot_allocations": ledger_result.buyer_lot_allocations,
        "seller_holding_id": str(holding_ref.id),
        "buyer_holding_id": str(holding_result.buyer_holding.id),
        "buyer_projected_yield_bps": buyer_projected_yield_bps,
    }
    try:
        with transaction.atomic():
            purchase = SecondaryMarketPurchase.objects.create(
                id=purchase_id,
                listing=listing,
                seller_holding=holding_result.seller_holding,
                buyer_holding=holding_result.buyer_holding,
                loan=cast(Any, loan),
                buyer_user_id=buyer_user_id,
                seller_user_id=seller_user_id,
                currency=listing.currency,
                current_principal_minor=pricing.current_principal_minor,
                price_bps=int(listing.price_bps),
                transfer_price_minor=pricing.transfer_price_minor,
                discount_premium_bps=pricing.discount_premium_bps,
                accrued_interest_minor=pricing.accrued_interest_minor,
                accrued_interest_from_date=pricing.accrued_interest_from_date,
                accrued_interest_to_date=pricing.accrued_interest_to_date,
                maker_fee_bps=pricing.maker_fee_bps,
                taker_fee_bps=pricing.taker_fee_bps,
                minimum_maker_fee_minor=pricing.minimum_maker_fee_minor,
                minimum_taker_fee_minor=pricing.minimum_taker_fee_minor,
                maker_fee_minor=pricing.maker_fee_minor,
                taker_fee_minor=pricing.taker_fee_minor,
                seller_net_proceeds_minor=pricing.seller_net_proceeds_minor,
                buyer_total_cost_minor=pricing.buyer_total_cost_minor,
                loan_status_at_purchase=pricing.loan_status_at_listing,
                days_past_due=pricing.days_past_due,
                last_payment_date=pricing.last_payment_date,
                purchase_document_acceptance=cast(Any, acceptance),
                risk_acknowledgement_accepted=bool(command.risk_acknowledgement_accepted),
                ledger_journal_entry=ledger_result.journal_entry,
                seller_balance_lot=ledger_result.seller_balance_lot,
                buyer_lot_allocations=ledger_result.buyer_lot_allocations,
                purchased_at=settlement_at,
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_purchase_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    previous_status = str(listing.status)
    listing.status = SecondaryMarketListingStatus.SOLD
    listing.sold_to_user_id = command.actor.pk
    listing.sold_at = settlement_at
    listing.metadata = {
        **cast(dict[str, Any], listing.metadata),
        "secondary_market_purchase_id": str(purchase.id),
        "sold_to_user_id": buyer_user_id,
        "sold_at": settlement_at.isoformat(),
    }
    listing.save(update_fields=["status", "sold_to_user_id", "sold_at", "metadata", "updated_at"])
    event_metadata = {
        "purchase_id": str(purchase.id),
        "listing_id": str(listing.id),
        "seller_holding_id": str(holding_ref.id),
        "buyer_holding_id": str(holding_result.buyer_holding.id),
        "loan_id": str(loan_ref.id),
        "currency": str(listing.currency_id),
        "buyer_user_id": buyer_user_id,
        "seller_user_id": seller_user_id,
        "current_principal_minor": pricing.current_principal_minor,
        "transfer_price_minor": pricing.transfer_price_minor,
        "accrued_interest_minor": pricing.accrued_interest_minor,
        "maker_fee_minor": pricing.maker_fee_minor,
        "taker_fee_minor": pricing.taker_fee_minor,
        "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
        "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
        "buyer_projected_yield_bps": buyer_projected_yield_bps,
    }
    _record_listing_event(
        listing=listing,
        actor=command.actor,
        event_type=SecondaryMarketListingEventType.SOLD,
        previous_status=previous_status,
        new_status=listing.status,
        metadata=event_metadata,
    )
    _record_audit_and_domain(
        actor=command.actor,
        action="secondary_market.purchase_completed",
        event_type="SecondaryMarketPurchaseCompleted",
        listing=listing,
        metadata=event_metadata,
    )
    _enqueue_investor_email(
        investor_user_id=buyer_user_id,
        topic="email.secondary_market_purchase_confirmation",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market purchase completed",
        body_text=(
            f"You purchased a secondary-market holding in {settings.PLATFORM_BRAND_NAME} "
            f"loan {loan_ref.title}.\n\n"
            f"Principal transferred: "
            f"{format_amount_minor(pricing.current_principal_minor, str(listing.currency_id))}.\n"
            f"Transfer price: "
            f"{format_amount_minor(pricing.transfer_price_minor, str(listing.currency_id))}.\n"
            f"Accrued interest paid to seller: "
            f"{format_amount_minor(pricing.accrued_interest_minor, str(listing.currency_id))}.\n"
            f"Taker fee: "
            f"{format_amount_minor(pricing.taker_fee_minor, str(listing.currency_id))}.\n"
            f"Total cost: "
            f"{format_amount_minor(pricing.buyer_total_cost_minor, str(listing.currency_id))}."
        ),
        template_key="secondary_market.purchase_confirmation.buyer.v1",
        idempotency_key=f"email:secondary-purchase:{purchase.id}:buyer",
        metadata={
            **event_metadata,
            "recipient_role": "buyer",
            "seller_user_id": "",
        },
    )
    _enqueue_investor_email(
        investor_user_id=seller_user_id,
        topic="email.secondary_market_sale_confirmation",
        subject=f"{settings.PLATFORM_BRAND_NAME} secondary-market sale completed",
        body_text=(
            f"Your secondary-market sale in {settings.PLATFORM_BRAND_NAME} loan "
            f"{loan_ref.title} has completed.\n\n"
            f"Principal transferred: "
            f"{format_amount_minor(pricing.current_principal_minor, str(listing.currency_id))}.\n"
            f"Transfer price: "
            f"{format_amount_minor(pricing.transfer_price_minor, str(listing.currency_id))}.\n"
            f"Accrued interest paid to you: "
            f"{format_amount_minor(pricing.accrued_interest_minor, str(listing.currency_id))}.\n"
            f"Maker fee: "
            f"{format_amount_minor(pricing.maker_fee_minor, str(listing.currency_id))}.\n"
            f"Net proceeds credited to your balance: "
            f"{format_amount_minor(pricing.seller_net_proceeds_minor, str(listing.currency_id))}."
        ),
        template_key="secondary_market.purchase_confirmation.seller.v1",
        idempotency_key=f"email:secondary-purchase:{purchase.id}:seller",
        metadata={
            **event_metadata,
            "recipient_role": "seller",
            "buyer_user_id": "",
        },
    )
    return cast(SecondaryMarketPurchase, purchase)


def preview_secondary_market_listing_pricing(
    *,
    actor: Model,
    holding_id: str,
    price_bps: int,
) -> dict[str, Any]:
    """Seller-side pricing of a holding at a price, as a listing made now would record.

    The listing form shows these server values (transfer price, accrued interest,
    configured maker fee with its minimum, seller net proceeds) instead of a browser
    estimate. It uses the same pricing as listing creation and a same-day sale.
    """
    _require_investor_financial_access(actor)
    price_bps = _validate_listing_price_bps(price_bps)
    holding_model = _model("holdings", "InvestorLoanHolding")
    holding = cast(
        Model | None,
        holding_model.objects.select_related("loan", "currency")
        .filter(id=holding_id, investor_user_id=actor.pk)
        .first(),
    )
    if holding is None:
        raise SecondaryMarketValidationError("Holding does not exist.")
    holding_ref = cast(Any, holding)
    loan = cast(Model, holding_ref.loan)
    if str(holding_ref.status) != "active" or int(holding_ref.current_principal_minor) <= 0:
        raise SecondaryMarketValidationError("Only active holdings with principal can be listed.")
    _require_listable_loan_status(loan)
    _validate_loan_listing_price(loan, price_bps)
    pricing_date = business_date(now_utc())
    pricing = _pricing_snapshot(
        holding=holding,
        loan=loan,
        price_bps=price_bps,
        as_of_date=pricing_date,
    )
    return {
        "holding_id": str(holding_ref.id),
        "currency": str(holding_ref.currency_id),
        "price_bps": price_bps,
        "pricing_date": pricing_date,
        "current_principal_minor": pricing.current_principal_minor,
        "transfer_price_minor": pricing.transfer_price_minor,
        "discount_premium_bps": pricing.discount_premium_bps,
        "accrued_interest_minor": pricing.accrued_interest_minor,
        "accrued_interest_from_date": pricing.accrued_interest_from_date,
        "accrued_interest_to_date": pricing.accrued_interest_to_date,
        "maker_fee_bps": pricing.maker_fee_bps,
        "minimum_maker_fee_minor": pricing.minimum_maker_fee_minor,
        "maker_fee_minor": pricing.maker_fee_minor,
        "seller_net_proceeds_minor": pricing.seller_net_proceeds_minor,
        "taker_fee_minor": pricing.taker_fee_minor,
        "buyer_total_cost_minor": pricing.buyer_total_cost_minor,
    }


def list_active_secondary_market_listings(
    *,
    actor: Model,
    limit: int = 100,
) -> list[SecondaryMarketListing]:
    _require_investor_financial_access(actor)
    safe_limit = min(max(int(limit), 1), 250)
    offered = (
        SecondaryMarketListing.objects.filter(
            status=SecondaryMarketListingStatus.ACTIVE,
            loan__status=F("loan_status_at_listing"),
        )
        .alias(price_remainder=F("price_bps") % PRICE_STEP_BPS)
        .filter(
            Q(seller_user_id=actor.pk)
            | Q(price_bps__gte=MIN_PRICE_BPS, price_bps__lte=MAX_PRICE_BPS, price_remainder=0),
            # Rule C18: only performing loans are offered, Direct and Loan Originator alike.
            loan__status=PERFORMING_LOAN_STATUS,
        )
    )
    # Audit S2-4: C03 is applied before the limit, so hidden listings do not use up the page.
    as_of_date = business_date(now_utc())
    loan_model = SecondaryMarketListing._meta.get_field("loan").related_model
    closed_loan_ids = loan_ids_closed_to_new_buyers(
        loans=list(
            cast(Any, loan_model).objects.filter(pk__in=offered.values("loan_id").distinct())
        ),
        as_of_date=as_of_date,
    )
    listings: list[SecondaryMarketListing] = list(
        offered.select_related(
            "holding",
            "loan",
            "loan__borrower",
            "loan__originator_profile__originator",
            "currency",
        )
        # C03: other sellers' listings of a loan with a due installment leave the market.
        .exclude(Q(loan_id__in=list(closed_loan_ids)) & ~Q(seller_user_id=actor.pk))
        .order_by("-listed_at", "-created_at", "-id")[:safe_limit]
    )
    for listing in listings:
        # The viewer's own listing is shown as "Your listing", without a Buy action.
        listing.is_own_listing = str(listing.seller_user_id) == str(actor.pk)  # type: ignore[attr-defined]
        listing.paused_for_due_installment = str(listing.loan_id) in closed_loan_ids  # type: ignore[attr-defined]
    if not listings:
        return listings

    direct_listings = [
        listing for listing in listings if not _is_originator_claim_loan(cast(Model, listing.loan))
    ]
    loans_by_id = {str(listing.loan_id): cast(Model, listing.loan) for listing in direct_listings}
    schedule_by_loan_id = _servicing_services().get_loan_repayment_schedule_snapshots(
        loans=list(loans_by_id.values()),
        as_of_date=as_of_date,
    )
    event_model = _model("servicing", "BorrowerRepaymentEvent")
    last_payment_by_loan_id = {
        str(row["loan_id"]): row["last_payment_date"]
        for row in event_model.objects.filter(loan_id__in=loans_by_id)
        .values("loan_id")
        .annotate(last_payment_date=Max("value_date"))
    }
    for listing in listings:
        if _is_originator_claim_loan(cast(Model, listing.loan)):
            pricing = _pricing_snapshot(
                holding=cast(Model, listing.holding),
                loan=cast(Model, listing.loan),
                price_bps=int(listing.price_bps),
                as_of_date=as_of_date,
            )
            _apply_current_buyer_pricing(listing, pricing)
            projection = _originator_holding_projection(
                holding=cast(Model, listing.holding),
                as_of_date=as_of_date,
            )
            profile = cast(Any, listing.loan).originator_profile
            listing.maturity_date = profile.maturity_date  # type: ignore[attr-defined]
            listing.remaining_term_months = max(  # type: ignore[attr-defined]
                1,
                ((profile.maturity_date - as_of_date).days + 29) // 30,
            )
            listing.projected_yield_bps = _projected_effective_yield_bps(  # type: ignore[attr-defined]
                initial_cost_minor=pricing.buyer_total_cost_minor,
                cash_flows=projection,
                pricing_date=as_of_date,
            )
            continue
        schedule = schedule_by_loan_id.get(str(listing.loan_id), [])
        interest_covered_until, days_past_due = _pricing_context_from_schedule(
            loan=cast(Model, listing.loan),
            schedule=schedule,
        )
        pricing = _pricing_snapshot(
            holding=cast(Model, listing.holding),
            loan=cast(Model, listing.loan),
            price_bps=int(listing.price_bps),
            as_of_date=as_of_date,
            last_payment_date_override=last_payment_by_loan_id.get(str(listing.loan_id)),
            interest_covered_until_override=interest_covered_until,
            days_past_due_override=days_past_due,
        )
        _apply_current_buyer_pricing(listing, pricing)
        listing.remaining_term_months = sum(  # type: ignore[attr-defined]
            1 for row in schedule if row.row_type == "scheduled_installment" and not row.is_paid
        )
        listing.maturity_date = _schedule_maturity_date(  # type: ignore[attr-defined]
            schedule, listing.loan
        )
        direct_projection = _direct_holding_projection(
            holding=cast(Model, listing.holding),
            loan_schedule=schedule,
        )
        listing.projected_yield_bps = _projected_effective_yield_bps(  # type: ignore[attr-defined]
            initial_cost_minor=pricing.buyer_total_cost_minor,
            cash_flows=direct_projection,
            pricing_date=as_of_date,
        )
    return listings


def _schedule_maturity_date(schedule: Any, loan: Any = None) -> date | None:
    """18.3: the last due date of the scheduled installments (the loan's maturity).

    Without installments yet, the loan's start date plus its term in months.
    """
    dates: list[date] = []
    for row in schedule or []:
        row_type = row.get("row_type") if isinstance(row, dict) else getattr(row, "row_type", "")
        due = row.get("due_date") if isinstance(row, dict) else getattr(row, "due_date", None)
        if row_type in {"scheduled_installment", "originator_schedule"} and isinstance(due, date):
            dates.append(due)
    if dates:
        return max(dates)
    start = getattr(loan, "loan_start_date", None)
    term = getattr(loan, "term_months", None)
    if isinstance(start, date) and isinstance(term, int) and term > 0:
        schedules = import_module("backend.apps.loans.domain.schedules")
        return cast(date, schedules.add_months(start, term))
    return None


def get_active_secondary_market_listing_detail(
    *,
    actor: Model,
    listing_id: str,
) -> dict[str, Any]:
    _require_investor_financial_access(actor)
    listing = (
        SecondaryMarketListing.objects.select_related(
            "holding",
            "loan",
            "loan__borrower",
            "loan__originator_profile",
            "loan__originator_profile__originator",
            "loan__originator_profile__current_import",
            "currency",
        )
        .filter(
            id=listing_id,
            status=SecondaryMarketListingStatus.ACTIVE,
            loan__status=F("loan_status_at_listing"),
        )
        .filter(loan__status=PERFORMING_LOAN_STATUS)
        .first()
    )
    if listing is None:
        raise SecondaryMarketValidationError("Secondary-market listing is not available.")

    loan = cast(Any, listing.loan)
    holding = cast(Model, listing.holding)
    as_of = now_utc()
    as_of_date = business_date(as_of)
    is_own_listing = str(listing.seller_user_id) == str(actor.pk)
    if not is_own_listing:
        _validate_listing_price_bps(int(listing.price_bps))
    paused_for_due_installment = bool(
        loan_ids_closed_to_new_buyers(loans=[cast(Model, loan)], as_of_date=as_of_date)
    )
    # C03: only the seller still opens a listing paused for a due installment.
    if paused_for_due_installment and not is_own_listing:
        raise SecondaryMarketValidationError("Secondary-market listing is not available.")
    is_originator = _is_originator_claim_loan(cast(Model, loan))
    originator_loan_payload: dict[str, Any] | None = None
    if is_originator:
        originator_loan_payload = cast(
            dict[str, Any],
            _originator_services().originator_portfolio_loan_payload(
                loan.originator_profile,
                as_of_date=as_of_date,
            ),
        )
        loan_schedule = originator_loan_payload["schedule"]
        investment_schedule = _originator_holding_projection(
            holding=holding,
            as_of_date=as_of_date,
        )
        current_pricing = _pricing_snapshot(
            holding=holding,
            loan=cast(Model, loan),
            price_bps=int(listing.price_bps),
            as_of_date=as_of_date,
        )
    else:
        servicing = _servicing_services()
        loan_schedules = servicing.get_loan_repayment_schedule_snapshots(
            loans=[cast(Model, loan)],
            as_of_date=as_of_date,
        )
        loan_schedule = loan_schedules.get(str(loan.pk), [])
        investment_schedule = _direct_holding_projection(
            holding=holding,
            loan_schedule=loan_schedule,
        )
        interest_covered_until, days_past_due = _pricing_context_from_schedule(
            loan=cast(Model, loan),
            schedule=loan_schedule,
        )
        current_pricing = _pricing_snapshot(
            holding=holding,
            loan=cast(Model, loan),
            price_bps=int(listing.price_bps),
            as_of_date=as_of_date,
            interest_covered_until_override=interest_covered_until,
            days_past_due_override=days_past_due,
        )

    note_model = _model("servicing", "LoanRiskNote")
    latest_public_note = (
        note_model.objects.filter(loan_id=loan.pk, visibility="public")
        .order_by("-occurred_at", "-id")
        .first()
    )
    borrower = cast(Any, loan.borrower) if not is_originator else None
    projected_yield_bps = _projected_effective_yield_bps(
        initial_cost_minor=current_pricing.buyer_total_cost_minor,
        cash_flows=[
            asdict(row) if not isinstance(row, dict) else row for row in investment_schedule
        ],
        pricing_date=as_of_date,
    )
    return {
        "id": str(listing.pk),
        "loan_id": str(listing.loan_id),
        "loan_title": str(loan.title),
        "product_type": str(getattr(loan, "product_type", "direct")),
        "is_own_listing": is_own_listing,
        "paused_for_due_installment": paused_for_due_installment,
        "status": str(listing.status),
        "current_principal_minor": current_pricing.current_principal_minor,
        "currency": str(listing.currency_id),
        "price_bps": int(listing.price_bps),
        "transfer_price_minor": current_pricing.transfer_price_minor,
        "discount_premium_bps": current_pricing.discount_premium_bps,
        "accrued_interest_minor": current_pricing.accrued_interest_minor,
        "accrued_interest_from_date": current_pricing.accrued_interest_from_date,
        "accrued_interest_to_date": current_pricing.accrued_interest_to_date,
        "taker_fee_bps": current_pricing.taker_fee_bps,
        "minimum_taker_fee_minor": current_pricing.minimum_taker_fee_minor,
        "taker_fee_minor": current_pricing.taker_fee_minor,
        "buyer_total_cost_minor": current_pricing.buyer_total_cost_minor,
        "loan_status_at_listing": current_pricing.loan_status_at_listing,
        "days_past_due": current_pricing.days_past_due,
        "last_payment_date": current_pricing.last_payment_date,
        "risk_acknowledgement_required": current_pricing.risk_acknowledgement_required,
        "public_disclosure_note": str(listing.public_disclosure_note),
        "listed_at": listing.listed_at,
        "borrower_name": (
            str(originator_loan_payload["borrower_name"])
            if originator_loan_payload is not None
            else str(getattr(borrower, "legal_name", ""))
        ),
        "borrower_country": (
            str(originator_loan_payload["borrower_country"])
            if originator_loan_payload is not None
            else str(getattr(borrower, "country", ""))
        ),
        "originator_id": (
            originator_loan_payload["originator_id"]
            if originator_loan_payload is not None
            else None
        ),
        "originator_name": (
            str(originator_loan_payload["originator_name"])
            if originator_loan_payload is not None
            else ""
        ),
        "purpose": str(loan.purpose),
        "collateral_type": str(loan.collateral_type),
        # QA 2026-12-04: "Annual interest rate" of the offer page. The rate of the loan as its
        # holder sees it: the loan rate, or the investor rate of a Loan Originator claim (the
        # borrower rate of a claim is underlying_interest_rate_bps). The buyer's return at
        # this price is projected_yield_bps (yield_bps is its older name).
        "interest_rate_bps": (
            int(originator_loan_payload["interest_rate_bps"])
            if originator_loan_payload is not None
            else int(loan.interest_rate_bps)
        ),
        "yield_bps": projected_yield_bps,
        "projected_yield_bps": projected_yield_bps,
        "underlying_interest_rate_bps": int(loan.interest_rate_bps),
        "term_months": (
            int(originator_loan_payload["term_months"])
            if originator_loan_payload is not None
            else int(loan.term_months)
        ),
        "repayment_type": str(loan.repayment_type),
        "payment_frequency": str(getattr(loan, "payment_frequency", "") or "monthly"),
        "ltv_bps": (
            originator_loan_payload["ltv_bps"]
            if originator_loan_payload is not None
            else loan.ltv_bps
        ),
        "loan_start_date": loan.loan_start_date,
        "first_payment_date": (
            originator_loan_payload["first_payment_date"]
            if originator_loan_payload is not None
            else loan.first_payment_date
        ),
        "maturity_date": (
            originator_loan_payload["maturity_date"]
            if originator_loan_payload is not None
            else _schedule_maturity_date(loan_schedule, loan)
        ),
        "schedule_version": (
            int(originator_loan_payload["schedule_version"])
            if originator_loan_payload is not None
            else int(loan.schedule_version)
        ),
        "remaining_term_months": len(
            [
                row
                for row in loan_schedule
                if (
                    (row.get("row_type") == "originator_schedule" and not row.get("is_paid"))
                    if isinstance(row, dict)
                    else row.row_type == "scheduled_installment" and not row.is_paid
                )
            ]
        ),
        "loan_schedule": [
            (
                row
                if isinstance(row, dict)
                else {key: value for key, value in asdict(row).items() if key != "admin_overridden"}
            )
            for row in loan_schedule
        ],
        "investment_schedule": [
            asdict(row) if not isinstance(row, dict) else row for row in investment_schedule
        ],
        "latest_public_note": (
            {
                "id": str(latest_public_note.pk),
                "title": str(latest_public_note.title),
                "occurred_at": latest_public_note.occurred_at,
            }
            if latest_public_note is not None
            else None
        ),
    }

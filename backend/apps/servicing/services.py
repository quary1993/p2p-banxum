# IP of Webby-Soft SRL.
# source-seal: SVAgQkVMT05HUyBUTyBXRUJCWS1TT0ZUIFNSTC4=
from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import ROUND_HALF_UP, Decimal
from importlib import import_module
from typing import Any, cast

from django.apps import apps
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Model, Sum

from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    is_admin_actor,
    user_can_access_financial_features,
)
from backend.apps.platform_core.domain.loan_status import (
    LoanStatusThresholds,
    default_can_be_declared,
    servicing_status_for_days_past_due,
    valid_threshold_pair,
)
from backend.apps.platform_core.domain.money import (
    Money,
    MoneyError,
    allocate_by_weights,
    format_amount_minor,
    normalize_currency,
)
from backend.apps.platform_core.domain.payment_waterfall import (
    PAYMENT_WATERFALL_ORDER,
    PAYMENT_WATERFALL_VERSION,
    PaymentWaterfallAllocation,
    PaymentWaterfallError,
    PaymentWaterfallObligations,
    allocate_payment_waterfall,
)
from backend.apps.platform_core.domain.time import business_date, business_timezone, now_utc
from backend.apps.platform_core.models import Currency
from backend.apps.platform_core.selectors.settings import (
    get_collection_account_identifier,
    loan_status_thresholds,
    platform_loan_status_thresholds,
)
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
from backend.apps.platform_core.services.settlement_calendar import settlement_calendar
from backend.apps.servicing.models import (
    BorrowerRepaymentEvent,
    BorrowerRepaymentEventType,
    InvestorLossRecognitionLine,
    InvestorRecoveryDistributionLine,
    InvestorRepaymentDistributionLine,
    LoanRecoveryEvent,
    LoanRiskNote,
    LoanRiskNoteType,
    LoanRiskNoteVisibility,
    LoanWriteOffEvent,
)


class ServicingError(ValueError):
    pass


class ServicingAuthorizationError(ServicingError):
    pass


class ServicingValidationError(ServicingError):
    pass


class ServicingDuplicatePaymentError(ServicingValidationError):
    """A borrower receipt repeats a bank movement that was already recorded."""

    def __init__(self, message: str, *, duplicate_bank_operation_id: str) -> None:
        super().__init__(message)
        self.duplicate_bank_operation_id = duplicate_bank_operation_id


MAX_IDEMPOTENCY_KEY_LENGTH = 160
REQUEST_FINGERPRINT_METADATA_KEY = "request_fingerprint"
LOAN_STATUS_FUNDED = "funded"
LOAN_STATUS_ACTIVE = "active"
LOAN_STATUS_LATE = "late"
LOAN_STATUS_DEFAULTED = "defaulted"
LOAN_STATUS_REPAID = "repaid"
LOAN_STATUS_WRITTEN_OFF = "written_off"
REPAYMENT_ALLOWED_LOAN_STATUSES = {LOAN_STATUS_ACTIVE, LOAN_STATUS_LATE}
STATUS_SCAN_LOAN_STATUSES = {LOAN_STATUS_ACTIVE, LOAN_STATUS_LATE}
PROJECTABLE_LOAN_STATUSES = {
    LOAN_STATUS_FUNDED,
    LOAN_STATUS_ACTIVE,
    LOAN_STATUS_LATE,
}
RECOVERY_ALLOWED_LOAN_STATUSES = {LOAN_STATUS_DEFAULTED}
NO_RECOVERY_FEE_MESSAGE = (
    "Banxum charges investors no recovery fee (U33-DEC-12). Record real external costs as "
    "externally deducted or third-party recovery costs."
)
# U33-DEC-09: Late / Default days come from loan_status_thresholds() (platform settings
# servicing.late_threshold_days / servicing.default_threshold_days, or the loan's contract).
PUBLIC_NOTE_LOAN_STATUSES = {
    LOAN_STATUS_FUNDED,
    LOAN_STATUS_ACTIVE,
    LOAN_STATUS_LATE,
    LOAN_STATUS_DEFAULTED,
    LOAN_STATUS_REPAID,
    LOAN_STATUS_WRITTEN_OFF,
}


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
class RecordBorrowerRepaymentCommand:
    actor: Model
    loan_id: str
    amount_minor: int
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    payer_account_identifier: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    admin_notes: str = ""
    repayment_in_advance: bool = False
    borrower_repayment_bank_date: date | None = None
    early_regular_payment_acknowledged: bool = False
    idempotency_key: str = ""
    # Explicit admin confirmation that the borrower really sent a second payment
    # identical to one already recorded (see _guard_duplicate_borrower_receipt).
    confirm_repeat_payment: bool = False


@dataclass(frozen=True, slots=True)
class AdvanceRepaymentScheduleRow:
    installment_number: int
    due_date: date
    principal_minor: int
    interest_minor: int
    total_minor: int
    admin_overridden: bool = False
    # True for an overdue installment of which this payment paid only a part.
    partially_paid: bool = False


@dataclass(frozen=True, slots=True)
class AdvanceRepaymentOverdueRow:
    """How a payment is applied to one installment due on or before the bank date."""

    installment_number: int
    due_date: date
    interest_due_minor: int
    principal_due_minor: int
    interest_applied_minor: int
    principal_applied_minor: int
    remaining_minor: int


@dataclass(frozen=True, slots=True)
class AdvanceRepaymentPlan:
    loan_id: str
    currency: str
    amount_minor: int
    bank_date: date
    interest_accrual_start_date: date
    interest_accrual_end_date: date
    accrued_interest_days: int
    scheduled_interest_due_minor: int
    accrued_interest_minor: int
    interest_applied_minor: int
    principal_applied_minor: int
    outstanding_principal_before_minor: int
    outstanding_principal_after_minor: int
    anchor_installment_number: int
    old_schedule_rows: list[AdvanceRepaymentScheduleRow]
    new_schedule_rows: list[AdvanceRepaymentScheduleRow]
    # Installments due on or before the bank date are paid first, oldest first
    # (interest, then principal). Only money beyond them is a prepayment.
    overdue_interest_due_minor: int = 0
    overdue_principal_due_minor: int = 0
    overdue_interest_applied_minor: int = 0
    overdue_principal_applied_minor: int = 0
    overdue_remaining_minor: int = 0
    prepayment_minor: int = 0
    overdue_rows: tuple[AdvanceRepaymentOverdueRow, ...] = ()
    # Date through which contractual interest is paid after this payment.
    interest_paid_through_date: date | None = None
    # Interest of the first new installment runs from this date to its due date.
    first_new_installment_interest_start_date: date | None = None

    @property
    def overdue_only(self) -> bool:
        return self.prepayment_minor == 0


@dataclass(frozen=True, slots=True)
class ServicingDistributionPlanLine:
    holding: Model
    investor_user_id: str
    principal_minor: int
    interest_minor: int
    amount_minor: int
    current_principal_before_minor: int
    current_principal_after_minor: int


@dataclass(frozen=True, slots=True)
class RecoveryDistributionPlanLine:
    holding: Model
    investor_user_id: str
    principal_minor: int
    contractual_interest_minor: int
    default_interest_minor: int
    penalties_minor: int
    other_costs_minor: int
    amount_minor: int
    current_principal_before_minor: int
    current_principal_after_minor: int


@dataclass(frozen=True, slots=True)
class LossRecognitionPlanLine:
    holding: Model
    investor_user_id: str
    principal_loss_minor: int
    contractual_interest_loss_minor: int
    default_interest_loss_minor: int
    fees_loss_minor: int
    penalties_loss_minor: int
    total_loss_minor: int
    current_principal_before_minor: int
    current_principal_after_minor: int


@dataclass(frozen=True, slots=True)
class RecordBorrowerRepaymentResult:
    repayment_event: BorrowerRepaymentEvent
    distribution_lines: list[InvestorRepaymentDistributionLine]


@dataclass(frozen=True, slots=True)
class RecordLoanRecoveryPaymentCommand:
    actor: Model
    loan_id: str
    gross_recovered_minor: int
    externally_deducted_costs_minor: int
    third_party_costs_from_received_minor: int
    recovery_fee_applied: bool
    recovery_fee_bps: int
    contractual_interest_due_minor: int
    default_interest_due_minor: int
    penalties_due_minor: int
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    payer_account_identifier: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    metadata: dict[str, Any] | None = None
    idempotency_key: str = ""
    confirm_repeat_payment: bool = False


@dataclass(frozen=True, slots=True)
class RecordLoanRecoveryPaymentResult:
    recovery_event: LoanRecoveryEvent
    distribution_lines: list[InvestorRecoveryDistributionLine]


@dataclass(frozen=True, slots=True)
class ScanLoanServicingStatusesCommand:
    actor: Model
    as_of_date: date
    loan_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class SetLoanStatusThresholdsCommand:
    """U33-DEC-09: the contract's own Late / Default days, or None/None for the platform's."""

    actor: Model
    loan_id: str
    late_threshold_days: int | None
    default_threshold_days: int | None
    reason: str


@dataclass(frozen=True, slots=True)
class RecordLoanContractTerminationCommand:
    """U33-DEC-09: an admin records that the loan contract was terminated (never automatic)."""

    actor: Model
    loan_id: str
    terminated_on: date
    note: str


@dataclass(frozen=True, slots=True)
class LoanServicingStatusChange:
    loan_id: str
    previous_status: str
    new_status: str
    days_past_due: int
    outstanding_minor: int
    triggering_installment_id: str
    triggering_due_date: date | None


@dataclass(frozen=True, slots=True)
class LoanServicingStatusSnapshot:
    loan_id: str
    status: str
    days_past_due: int
    outstanding_minor: int
    triggering_installment_id: str
    triggering_due_date: date | None


@dataclass(frozen=True, slots=True)
class LoanRepaymentScheduleRowSnapshot:
    id: str
    schedule_version: int
    installment_number: int
    due_date: date
    principal_minor: int
    interest_minor: int
    total_minor: int
    paid_principal_minor: int
    paid_interest_minor: int
    outstanding_principal_minor: int
    outstanding_interest_minor: int
    outstanding_total_minor: int
    is_paid: bool
    days_past_due: int
    status: str
    row_type: str
    label: str
    payment_date: date | None
    admin_overridden: bool
    # 18.6: the due date before the business-day move and the grace, and the interest start.
    original_due_date: date | None = None
    interest_start: date | None = None


def _metadata_date(metadata: Any, key: str) -> date | None:
    value = (metadata or {}).get(key) if isinstance(metadata, dict) else None
    return date.fromisoformat(str(value)) if value else None


@dataclass(frozen=True, slots=True)
class HoldingRepaymentScheduleRowSnapshot:
    loan_installment_id: str
    schedule_version: int
    installment_number: int
    due_date: date
    projected_principal_minor: int
    projected_interest_minor: int
    projected_total_minor: int
    days_past_due: int
    status: str


@dataclass(frozen=True, slots=True)
class ScanLoanServicingStatusesResult:
    as_of_date: date
    changes: list[LoanServicingStatusChange]


@dataclass(frozen=True, slots=True)
class AddLoanRiskNoteCommand:
    actor: Model
    loan_id: str
    visibility: str
    note_type: str
    body: str
    idempotency_key: str
    title: str = ""
    evidence_reference: str = ""
    metadata: dict[str, Any] | None = None
    # Bulk email to the loan's current lenders (COMMS-DEC-005: public note only,
    # email only, or both). Internal visibility plus email means "email only".
    email_affected_investors: bool = False


@dataclass(frozen=True, slots=True)
class RecordLoanWriteOffCommand:
    actor: Model
    loan_id: str
    written_off_principal_minor: int
    reason: str
    idempotency_key: str
    written_off_contractual_interest_minor: int = 0
    written_off_default_interest_minor: int = 0
    written_off_fees_minor: int = 0
    written_off_penalties_minor: int = 0
    notes: str = ""
    evidence_reference: str = ""
    metadata: dict[str, Any] | None = None


def _ledger_services() -> Any:
    return import_module("backend.apps.ledger.services")


def _is_engine_loan(loan: Any) -> bool:
    return bool(import_module("backend.apps.servicing.engine").is_engine_loan(loan))


def _secondary_market_services() -> Any:
    return import_module("backend.apps.secondary_market.services")


def _schedule_domain() -> Any:
    return import_module("backend.apps.loans.domain.schedules")


def _admin_ops_services() -> Any:
    return import_module("backend.apps.admin_ops.services")


def _require_admin_actor(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise ServicingAuthorizationError("Only an active admin can manage servicing.")


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ServicingValidationError(f"{label} is required.")
    return cleaned


def _clean_idempotency_key(value: str) -> str:
    key = _clean_required(value, "Idempotency key")
    if len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise ServicingValidationError(
            f"Idempotency key cannot exceed {MAX_IDEMPOTENCY_KEY_LENGTH} characters."
        )
    return key


def _stable_json_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _enabled_currency(currency_code: str) -> Currency:
    try:
        code = normalize_currency(currency_code)
    except MoneyError as exc:
        raise ServicingValidationError(str(exc)) from exc
    currency = Currency.objects.filter(code=code, is_enabled=True).first()
    if currency is None:
        raise ServicingValidationError(f"Currency is not enabled: {code}")
    return currency


def _validate_money(amount_minor: int, currency_code: str, label: str) -> int:
    try:
        Money(amount_minor, currency_code)
    except MoneyError as exc:
        raise ServicingValidationError(str(exc)) from exc
    if amount_minor <= 0:
        raise ServicingValidationError(f"{label} must be positive.")
    return amount_minor


def _validate_positive_minor_amount(amount_minor: int, label: str) -> int:
    if type(amount_minor) is not int:
        raise ServicingValidationError(f"{label} must be an integer minor-unit amount.")
    if amount_minor <= 0:
        raise ServicingValidationError(f"{label} must be positive.")
    return amount_minor


def _validate_nonnegative_minor_amount(amount_minor: int, label: str) -> int:
    if type(amount_minor) is not int:
        raise ServicingValidationError(f"{label} must be an integer minor-unit amount.")
    if amount_minor < 0:
        raise ServicingValidationError(f"{label} cannot be negative.")
    return amount_minor


def _allocate_universal_waterfall(
    amount_minor: int,
    *,
    costs_minor: int = 0,
    penalty_minor: int = 0,
    interest_minor: int = 0,
    principal_minor: int = 0,
) -> PaymentWaterfallAllocation:
    try:
        return allocate_payment_waterfall(
            amount_minor,
            PaymentWaterfallObligations(
                costs_minor=costs_minor,
                penalty_minor=penalty_minor,
                interest_minor=interest_minor,
                principal_minor=principal_minor,
            ),
        )
    except PaymentWaterfallError as exc:
        raise ServicingValidationError(str(exc)) from exc


def _loan_model() -> Any:
    return apps.get_model("loans", "Loan")


def _loan_event_model() -> Any:
    return apps.get_model("loans", "LoanEvent")


def _locked_loan(loan_id: str) -> Model:
    loan = cast(
        Model | None,
        _loan_model().objects.select_for_update(of=("self",))
        .select_related("borrower", "currency")
        .filter(id=loan_id)
        .first(),
    )
    if loan is None:
        raise ServicingValidationError("Loan does not exist.")
    return loan


def _received_at_from_value_date(value_date: date) -> datetime:
    return datetime.combine(value_date, time.min, tzinfo=business_timezone())


def _validate_bank_dates_not_in_future(*, booking_date: date, value_date: date) -> None:
    # Receipts are recorded after the money arrives. Past value dates stay allowed.
    today = business_date(now_utc())
    for label, value in (("Value date", value_date), ("Booking date", booking_date)):
        if value > today:
            raise ServicingValidationError(
                f"{label} cannot be in the future: {value.isoformat()} is after today "
                f"({today.isoformat()}, Europe/Zurich)."
            )


def _guard_duplicate_borrower_receipt(
    *,
    loan_id: str,
    currency: str,
    amount_minor: int,
    payer_account_identifier: str,
    value_date: date,
    bank_reference: str,
    confirm_repeat_payment: bool,
) -> list[str]:
    """Refuse a receipt that repeats an already-recorded borrower bank movement.

    Call it while the loan row is locked, so two submissions of one movement
    cannot both pass. Returns the ids of the earlier movements when the admin
    explicitly confirmed a genuine second payment.
    """

    ledger = _ledger_services()
    matches = ledger.find_matching_borrower_receipts(
        loan_id=loan_id,
        currency=currency,
        amount_minor=amount_minor,
        payer_account_identifier=payer_account_identifier,
        value_date=value_date,
        bank_reference=bank_reference,
    )
    if matches and not confirm_repeat_payment:
        earlier = matches[0]
        amount = format_amount_minor(int(earlier.amount_minor), str(earlier.currency_id))
        recorded_at = (
            earlier.confirmed_at.astimezone(business_timezone()).strftime("%Y-%m-%d %H:%M")
            if earlier.confirmed_at
            else "earlier"
        )
        payer = str(earlier.payer_account_identifier).strip() or "an unknown account"
        raise ServicingDuplicatePaymentError(
            f"Possible duplicate: {amount} from {payer} with value date "
            f"{earlier.value_date.isoformat()} was already recorded for this loan "
            f"(bank operation {earlier.id}, recorded {recorded_at}). It was not recorded "
            "again. If the borrower really sent a second identical payment, confirm the "
            "repeat payment and submit again.",
            duplicate_bank_operation_id=str(earlier.id),
        )
    return [str(operation.id) for operation in matches]


def _resolve_repayment_collection_account_identifier(
    *,
    currency: str,
    supplied_identifier: str,
) -> str:
    supplied = supplied_identifier.strip()
    if supplied:
        return supplied
    configured = get_collection_account_identifier(currency)
    if not configured:
        raise ServicingValidationError(
            f"The {currency.upper()} collection account is not configured."
        )
    return configured


def _repayment_collection_account_fingerprint(supplied_identifier: str) -> str:
    supplied = supplied_identifier.strip()
    return supplied if supplied else "platform-configured-collection-account"


def _request_fingerprint(
    command: RecordBorrowerRepaymentCommand,
    *,
    amount_minor: int,
    collection_account_identifier: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "amount_minor": amount_minor,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": collection_account_identifier,
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "admin_notes": command.admin_notes.strip(),
            "repayment_in_advance": command.repayment_in_advance,
            "borrower_repayment_bank_date": (
                command.borrower_repayment_bank_date.isoformat()
                if command.borrower_repayment_bank_date is not None
                else ""
            ),
            "early_regular_payment_acknowledged": (
                command.early_regular_payment_acknowledged
            ),
            "idempotency_key": idempotency_key,
        }
    )


def _existing_repayment_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> RecordBorrowerRepaymentResult | None:
    existing = BorrowerRepaymentEvent.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(REQUEST_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise ServicingValidationError(
            "Idempotency key was already used for a different repayment request."
        )
    return RecordBorrowerRepaymentResult(
        repayment_event=existing,
        distribution_lines=list(existing.distribution_lines.select_related("holding")),
    )


def _recovery_payment_fingerprint(
    command: RecordLoanRecoveryPaymentCommand,
    *,
    gross_recovered_minor: int,
    externally_deducted_costs_minor: int,
    net_received_minor: int,
    third_party_costs_from_received_minor: int,
    recovery_fee_base_minor: int,
    recovery_fee_minor: int,
    net_available_for_distribution_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "gross_recovered_minor": gross_recovered_minor,
            "externally_deducted_costs_minor": externally_deducted_costs_minor,
            "net_received_minor": net_received_minor,
            "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
            "recovery_fee_applied": command.recovery_fee_applied,
            "recovery_fee_bps": command.recovery_fee_bps,
            "recovery_fee_base_minor": recovery_fee_base_minor,
            "recovery_fee_minor": recovery_fee_minor,
            "net_available_for_distribution_minor": net_available_for_distribution_minor,
            "contractual_interest_due_minor": command.contractual_interest_due_minor,
            "default_interest_due_minor": command.default_interest_due_minor,
            "penalties_due_minor": command.penalties_due_minor,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": _repayment_collection_account_fingerprint(
                command.collection_account_identifier
            ),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "metadata": command.metadata or {},
            "idempotency_key": idempotency_key,
        }
    )


def _existing_recovery_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> RecordLoanRecoveryPaymentResult | None:
    existing = LoanRecoveryEvent.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(REQUEST_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise ServicingValidationError(
            "Idempotency key was already used for a different recovery payment request."
        )
    return RecordLoanRecoveryPaymentResult(
        recovery_event=existing,
        distribution_lines=list(existing.distribution_lines.select_related("holding")),
    )


def _risk_note_fingerprint(
    command: AddLoanRiskNoteCommand,
    *,
    visibility: str,
    note_type: str,
    title: str,
    body: str,
    evidence_reference: str,
    idempotency_key: str,
) -> str:
    payload: dict[str, Any] = {
        "loan_id": str(command.loan_id),
        "visibility": visibility,
        "note_type": note_type,
        "title": title,
        "body": body,
        "evidence_reference": evidence_reference,
        "metadata": command.metadata or {},
        "idempotency_key": idempotency_key,
    }
    if command.email_affected_investors:
        # Only added when set, so fingerprints of earlier note requests are unchanged.
        payload["email_affected_investors"] = True
    return _stable_json_fingerprint(payload)


def _existing_risk_note_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> LoanRiskNote | None:
    existing = LoanRiskNote.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(REQUEST_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise ServicingValidationError(
            "Idempotency key was already used for a different risk-note request."
        )
    return cast(LoanRiskNote, existing)


def _write_off_fingerprint(
    command: RecordLoanWriteOffCommand,
    *,
    currency_code: str,
    principal_minor: int,
    contractual_interest_minor: int,
    default_interest_minor: int,
    fees_minor: int,
    penalties_minor: int,
    total_minor: int,
    reason: str,
    notes: str,
    evidence_reference: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "currency": currency_code,
            "written_off_principal_minor": principal_minor,
            "written_off_contractual_interest_minor": contractual_interest_minor,
            "written_off_default_interest_minor": default_interest_minor,
            "written_off_fees_minor": fees_minor,
            "written_off_penalties_minor": penalties_minor,
            "total_written_off_minor": total_minor,
            "reason": reason,
            "notes": notes,
            "evidence_reference": evidence_reference,
            "metadata": command.metadata or {},
            "idempotency_key": idempotency_key,
        }
    )


def _existing_write_off_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> LoanWriteOffEvent | None:
    existing = LoanWriteOffEvent.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    if (
        cast(dict[str, Any], existing.metadata).get(REQUEST_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise ServicingValidationError(
            "Idempotency key was already used for a different write-off request."
        )
    return cast(LoanWriteOffEvent, existing)


def _locked_repayable_loan(loan_id: str) -> Model:
    loan = _locked_loan(loan_id)
    loan_ref = cast(Any, loan)
    if str(getattr(loan_ref, "product_type", "direct")) != "direct":
        raise ServicingValidationError(
            "Loan Originator repayments must use the Loan Originator servicing workflow."
        )
    status = str(loan_ref.status)
    if status == LOAN_STATUS_DEFAULTED:
        raise ServicingValidationError(
            "Defaulted loans must be handled through the recovery workflow."
        )
    if status not in REPAYMENT_ALLOWED_LOAN_STATUSES:
        if status == LOAN_STATUS_FUNDED:
            raise ServicingValidationError(
                "Loan funds must be disbursed to the borrower before repayments can be recorded."
            )
        raise ServicingValidationError("Loan must be active or late before borrower repayment.")
    if not bool(getattr(loan_ref.borrower, "can_transact", False)):
        raise ServicingValidationError(
            "Borrower KYB must be approved and free of compliance hold."
        )
    return loan


def _installment_paid_totals(installment: Model) -> tuple[int, int]:
    # Paid totals are version-scoped: every regenerated schedule version contains
    # only rows that were entirely unpaid at regeneration time, so repayment events
    # recorded against earlier versions never count against regenerated rows.
    installment_ref = cast(Any, installment)
    aggregate = BorrowerRepaymentEvent.objects.filter(
        loan_id=installment_ref.loan_id,
        installment__schedule_version=installment_ref.schedule_version,
        installment__installment_number=installment_ref.installment_number,
    ).aggregate(
        principal=Sum("principal_applied_minor"),
        interest=Sum("interest_applied_minor"),
    )
    return int(aggregate["principal"] or 0), int(aggregate["interest"] or 0)


def _first_outstanding_installment_status(
    loan: Model,
    *,
    as_of_date: date,
    lock_installments: bool = True,
) -> tuple[str, int, int, Model | None]:
    loan_ref = cast(Any, loan)
    installment_model = apps.get_model("loans", "LoanInstallment")
    installments = installment_model.objects.filter(
        loan=loan,
        schedule_version=loan_ref.schedule_version,
    ).order_by("due_date", "installment_number", "id")
    if lock_installments:
        installments = installments.select_for_update()
    thresholds = loan_status_thresholds(loan)
    for installment in installments:
        principal_paid, interest_paid = _installment_paid_totals(cast(Model, installment))
        remaining_principal = int(installment.principal_minor) - principal_paid
        remaining_interest = int(installment.interest_minor) - interest_paid
        if remaining_principal < 0 or remaining_interest < 0:
            raise ServicingValidationError("Installment payment totals exceed scheduled amounts.")
        outstanding = remaining_principal + remaining_interest
        if outstanding <= 0:
            continue
        days_past_due = max(0, (as_of_date - installment.due_date).days)
        status = servicing_status_for_days_past_due(days_past_due, thresholds)
        return status, days_past_due, outstanding, cast(Model, installment)
    return LOAN_STATUS_REPAID, 0, 0, None


def get_loan_servicing_status_snapshot(
    *,
    loan: Model,
    as_of_date: date,
) -> LoanServicingStatusSnapshot:
    status, days_past_due, outstanding, installment = _first_outstanding_installment_status(
        loan,
        as_of_date=as_of_date,
        lock_installments=False,
    )
    installment_ref = cast(Any, installment) if installment is not None else None
    return LoanServicingStatusSnapshot(
        loan_id=str(cast(Any, loan).pk),
        status=status,
        days_past_due=days_past_due,
        outstanding_minor=outstanding,
        triggering_installment_id=str(installment_ref.pk) if installment_ref is not None else "",
        triggering_due_date=cast(date, installment_ref.due_date)
        if installment_ref is not None
        else None,
    )


def loan_ids_with_due_unpaid_installment(*, loans: list[Model], as_of_date: date) -> set[str]:
    """Direct loans with an installment due on or before ``as_of_date`` and not fully paid.

    C03 (Vlad, 2026-11-17): from the due date itself until the payment is recorded, the loan
    is closed to new buyers (resale listings hidden, purchases refused). A payment recorded
    for the installment, also on its due date, reopens it.
    """
    loan_ids = [str(cast(Any, loan).pk) for loan in loans]
    if not loan_ids:
        return set()
    installment_model = apps.get_model("loans", "LoanInstallment")
    due_rows = list(
        installment_model.objects.filter(
            loan_id__in=loan_ids,
            schedule_version=F("loan__schedule_version"),
            due_date__lte=as_of_date,
        ).values_list("id", "loan_id", "principal_minor", "interest_minor")
    )
    if not due_rows:
        return set()
    paid_by_installment_id = {
        str(row["installment_id"]): int(row["paid_principal_minor"] or 0)
        + int(row["paid_interest_minor"] or 0)
        for row in BorrowerRepaymentEvent.objects.filter(
            installment_id__in=[row[0] for row in due_rows]
        )
        .values("installment_id")
        .annotate(
            paid_principal_minor=Sum("principal_applied_minor"),
            paid_interest_minor=Sum("interest_applied_minor"),
        )
    }
    return {
        str(loan_id)
        for installment_id, loan_id, principal_minor, interest_minor in due_rows
        if paid_by_installment_id.get(str(installment_id), 0)
        < int(principal_minor) + int(interest_minor)
    }


def get_loan_repayment_schedule_snapshots(
    *,
    loans: list[Model],
    as_of_date: date,
) -> dict[str, list[LoanRepaymentScheduleRowSnapshot]]:
    loan_by_id = {str(cast(Any, loan).pk): loan for loan in loans}
    schedule_by_loan_id: dict[str, list[LoanRepaymentScheduleRowSnapshot]] = {
        loan_id: [] for loan_id in loan_by_id
    }
    if not loan_by_id:
        return schedule_by_loan_id

    installment_model = apps.get_model("loans", "LoanInstallment")
    installments = list(
        installment_model.objects.filter(
            loan_id__in=loan_by_id,
            schedule_version=F("loan__schedule_version"),
        ).order_by("loan_id", "installment_number", "id")
    )
    platform_thresholds = platform_loan_status_thresholds()
    late_days_by_loan_id = {
        loan_id: loan_status_thresholds(loan, platform=platform_thresholds).late_days
        for loan_id, loan in loan_by_id.items()
    }
    # 18.6: the 2 business days after a due date of an engine loan are "Pending".
    pending_calendar_by_loan_id = {
        loan_id: settlement_calendar(str(cast(Any, loan).currency_id))
        for loan_id, loan in loan_by_id.items()
        if _is_engine_loan(loan)
    }
    installment_ids = [installment.pk for installment in installments]
    paid_by_installment_id = {
        str(row["installment_id"]): (
            int(row["paid_principal_minor"] or 0),
            int(row["paid_interest_minor"] or 0),
        )
        for row in BorrowerRepaymentEvent.objects.filter(
            installment_id__in=installment_ids,
        )
        .values("installment_id")
        .annotate(
            paid_principal_minor=Sum("principal_applied_minor"),
            paid_interest_minor=Sum("interest_applied_minor"),
        )
    }
    event_count_by_installment_id = {
        str(row["installment_id"]): int(row["event_count"])
        for row in BorrowerRepaymentEvent.objects.filter(
            installment_id__in=installment_ids,
        )
        .values("installment_id")
        .annotate(event_count=Count("id"))
    }
    for event in (
        BorrowerRepaymentEvent.objects.filter(loan_id__in=loan_by_id)
        .select_related("installment")
        .order_by("value_date", "created_at", "id")
    ):
        event_ref = cast(Any, event)
        is_advance = str(event_ref.event_type) == BorrowerRepaymentEventType.EARLY_REPAYMENT
        is_overdue_payment = (
            str(event_ref.event_type) == BorrowerRepaymentEventType.PARTIAL_INSTALLMENT
        )
        payment_date = _event_payment_date(event_ref)
        paid_principal_minor = int(event_ref.principal_applied_minor) + int(
            event_ref.future_principal_applied_minor
        )
        paid_interest_minor = int(event_ref.interest_applied_minor)
        schedule_by_loan_id[str(event_ref.loan_id)].append(
            LoanRepaymentScheduleRowSnapshot(
                id=str(event_ref.pk),
                schedule_version=int(event_ref.installment.schedule_version),
                installment_number=int(event_ref.installment.installment_number),
                due_date=cast(date, event_ref.installment.due_date),
                principal_minor=paid_principal_minor,
                interest_minor=paid_interest_minor,
                total_minor=int(event_ref.amount_minor),
                paid_principal_minor=paid_principal_minor,
                paid_interest_minor=paid_interest_minor,
                outstanding_principal_minor=0,
                outstanding_interest_minor=0,
                outstanding_total_minor=0,
                is_paid=True,
                days_past_due=0,
                status="paid_in_advance" if is_advance else "paid",
                row_type="repayment_event",
                label=(
                    "Repayment in advance"
                    if is_advance
                    else "Payment of overdue amounts"
                    if is_overdue_payment
                    else f"Installment {event_ref.installment.installment_number} paid"
                ),
                payment_date=payment_date,
                admin_overridden=bool(event_ref.installment.admin_overridden),
            )
        )
    for installment in installments:
        installment_ref = cast(Any, installment)
        paid_principal_minor, paid_interest_minor = paid_by_installment_id.get(
            str(installment_ref.pk),
            (0, 0),
        )
        outstanding_principal_minor = (
            int(installment_ref.principal_minor) - paid_principal_minor
        )
        outstanding_interest_minor = int(installment_ref.interest_minor) - paid_interest_minor
        if outstanding_principal_minor < 0 or outstanding_interest_minor < 0:
            raise ServicingValidationError(
                "Installment payment totals exceed scheduled amounts."
            )
        outstanding_total_minor = outstanding_principal_minor + outstanding_interest_minor
        has_recorded_event = event_count_by_installment_id.get(str(installment_ref.pk), 0) > 0
        # A row carried over after a payment of part of an overdue installment
        # shows only what is still due.
        partially_paid = bool(
            cast(dict[str, Any], installment_ref.metadata or {}).get("partially_paid")
        )
        if has_recorded_event and outstanding_total_minor == 0:
            # The immutable repayment event above is the historical row. Keeping
            # the fully-paid contractual row as well would double-count it.
            continue
        is_paid = outstanding_total_minor == 0
        days_past_due = (
            max(0, (as_of_date - installment_ref.due_date).days) if not is_paid else 0
        )
        if is_paid:
            row_status = "paid"
        elif days_past_due >= late_days_by_loan_id[str(installment_ref.loan_id)]:
            # Overdue from the late threshold (U33-DEC-09: day 15), when the loan is Late.
            row_status = "overdue"
        elif installment_ref.due_date <= as_of_date:
            # Due on the due date and before the late threshold: due, not yet overdue.
            row_status = "due"
            calendar = pending_calendar_by_loan_id.get(str(installment_ref.loan_id))
            if calendar is not None and as_of_date <= calendar.add(installment_ref.due_date, 2):
                row_status = "pending"
        else:
            row_status = "upcoming"
        displayed_principal_minor = (
            outstanding_principal_minor
            if has_recorded_event
            else int(installment_ref.principal_minor)
        )
        displayed_interest_minor = (
            outstanding_interest_minor
            if has_recorded_event
            else int(installment_ref.interest_minor)
        )
        displayed_total_minor = displayed_principal_minor + displayed_interest_minor
        schedule_by_loan_id[str(installment_ref.loan_id)].append(
            LoanRepaymentScheduleRowSnapshot(
                id=str(installment_ref.pk),
                schedule_version=int(installment_ref.schedule_version),
                installment_number=int(installment_ref.installment_number),
                due_date=cast(date, installment_ref.due_date),
                principal_minor=displayed_principal_minor,
                interest_minor=displayed_interest_minor,
                total_minor=displayed_total_minor,
                paid_principal_minor=0 if has_recorded_event else paid_principal_minor,
                paid_interest_minor=0 if has_recorded_event else paid_interest_minor,
                outstanding_principal_minor=outstanding_principal_minor,
                outstanding_interest_minor=outstanding_interest_minor,
                outstanding_total_minor=outstanding_total_minor,
                is_paid=is_paid,
                days_past_due=days_past_due,
                status=row_status,
                row_type="scheduled_installment",
                label=(
                    f"Remaining installment {installment_ref.installment_number}"
                    if has_recorded_event or partially_paid
                    else f"Installment {installment_ref.installment_number}"
                ),
                payment_date=None,
                admin_overridden=bool(installment_ref.admin_overridden),
                original_due_date=_metadata_date(installment_ref.metadata, "original_due_date"),
                interest_start=_metadata_date(installment_ref.metadata, "interest_start"),
            )
        )
    for rows in schedule_by_loan_id.values():
        rows.sort(
            key=lambda row: (
                row.payment_date or row.due_date,
                0 if row.row_type == "repayment_event" else 1,
                row.installment_number,
                row.id,
            )
        )
    return schedule_by_loan_id


def get_holding_repayment_schedule_snapshots(
    *,
    holdings: list[Model],
    loan_schedules: dict[str, list[LoanRepaymentScheduleRowSnapshot]],
) -> dict[str, list[HoldingRepaymentScheduleRowSnapshot]]:
    target_holding_ids = {str(cast(Any, holding).pk) for holding in holdings}
    schedule_by_holding_id: dict[str, list[HoldingRepaymentScheduleRowSnapshot]] = {
        holding_id: [] for holding_id in target_holding_ids
    }
    loan_ids = {str(cast(Any, holding).loan_id) for holding in holdings}
    loan_status_by_id = {
        str(cast(Any, holding).loan_id): str(cast(Any, holding).loan.status)
        for holding in holdings
    }
    if not loan_ids:
        return schedule_by_holding_id

    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    active_holdings = list(
        holding_model.objects.filter(
            loan_id__in=loan_ids,
            status="active",
            current_principal_minor__gt=0,
        ).order_by("loan_id", "assignment_effective_at", "created_at", "id")
    )
    active_holdings_by_loan: dict[str, list[Model]] = {loan_id: [] for loan_id in loan_ids}
    for active_holding in active_holdings:
        active_holdings_by_loan[str(cast(Any, active_holding).loan_id)].append(
            cast(Model, active_holding)
        )

    for loan_id in loan_ids:
        if loan_status_by_id.get(loan_id) not in PROJECTABLE_LOAN_STATUSES:
            continue
        loan_schedule = [
            row
            for row in loan_schedules.get(loan_id, [])
            if row.outstanding_total_minor > 0
        ]
        if not loan_schedule:
            continue
        loan_holdings = active_holdings_by_loan.get(loan_id, [])
        if not loan_holdings:
            raise ServicingValidationError(
                "Outstanding loan schedule has no active investor holdings."
            )
        remaining_principal_by_holding_id = {
            str(cast(Any, holding).pk): int(cast(Any, holding).current_principal_minor)
            for holding in loan_holdings
        }
        outstanding_schedule_principal = sum(
            row.outstanding_principal_minor for row in loan_schedule
        )
        active_holding_principal = sum(remaining_principal_by_holding_id.values())
        if outstanding_schedule_principal != active_holding_principal:
            raise ServicingValidationError(
                "Outstanding loan schedule principal does not reconcile to active holdings."
            )

        currency_code = str(cast(Any, loan_holdings[0]).currency_id)
        for row in loan_schedule:
            weights = [
                remaining_principal_by_holding_id[str(cast(Any, holding).pk)]
                for holding in loan_holdings
            ]
            principal_parts = allocate_by_weights(
                Money(row.outstanding_principal_minor, currency_code),
                weights,
            )
            interest_parts = allocate_by_weights(
                Money(row.outstanding_interest_minor, currency_code),
                weights,
            )
            for holding, principal_part, interest_part in zip(
                loan_holdings,
                principal_parts,
                interest_parts,
                strict=True,
            ):
                holding_id = str(cast(Any, holding).pk)
                principal_minor = principal_part.amount_minor
                interest_minor = interest_part.amount_minor
                remaining_principal = (
                    remaining_principal_by_holding_id[holding_id] - principal_minor
                )
                if remaining_principal < 0:
                    raise ServicingValidationError(
                        "Projected installment principal exceeds holding principal."
                    )
                remaining_principal_by_holding_id[holding_id] = remaining_principal
                if holding_id not in target_holding_ids:
                    continue
                schedule_by_holding_id[holding_id].append(
                    HoldingRepaymentScheduleRowSnapshot(
                        loan_installment_id=row.id,
                        schedule_version=row.schedule_version,
                        installment_number=row.installment_number,
                        due_date=row.due_date,
                        projected_principal_minor=principal_minor,
                        projected_interest_minor=interest_minor,
                        projected_total_minor=principal_minor + interest_minor,
                        days_past_due=row.days_past_due,
                        status=row.status,
                    )
                )

        if any(remaining_principal_by_holding_id.values()):
            raise ServicingValidationError(
                "Projected installment principal does not fully amortize active holdings."
            )

    return schedule_by_holding_id


def _record_loan_servicing_status_change(
    *,
    loan: Model,
    actor: Model,
    new_status: str,
    as_of_date: date,
    days_past_due: int,
    outstanding_minor: int,
    triggering_installment: Model | None,
    reason: str,
    metadata: dict[str, Any] | None = None,
) -> LoanServicingStatusChange | None:
    loan_ref = cast(Any, loan)
    previous_status = str(loan_ref.status)
    if previous_status == new_status:
        return None
    loan_ref.status = new_status
    loan_ref.updated_by_admin_id = actor.pk
    loan.save(update_fields=["status", "updated_by_admin_id", "updated_at"])
    triggering_installment_id = (
        str(cast(Any, triggering_installment).id) if triggering_installment is not None else ""
    )
    triggering_due_date = (
        cast(date, cast(Any, triggering_installment).due_date)
        if triggering_installment is not None
        else None
    )
    event_metadata = {
        "previous_status": previous_status,
        "new_status": new_status,
        "as_of_date": as_of_date.isoformat(),
        "days_past_due": days_past_due,
        "outstanding_minor": outstanding_minor,
        "triggering_installment_id": triggering_installment_id,
        "triggering_due_date": triggering_due_date.isoformat()
        if triggering_due_date is not None
        else "",
        "reason": reason,
        **(metadata or {}),
    }
    event_model = apps.get_model("loans", "LoanEvent")
    event_model.objects.create(
        loan=loan,
        event_type="servicing_status_changed",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=new_status,
        note=f"Loan servicing status changed to {new_status}.",
        metadata=event_metadata,
    )
    actor_ref = actor_ref_for_user(actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="loan.servicing_status_changed",
            target_type="Loan",
            target_id=str(loan_ref.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanServicingStatusChanged",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=event_metadata,
            idempotency_key=(
                f"loan:{loan_ref.id}:servicing-status:"
                f"{new_status}:{as_of_date.isoformat()}"
            ),
        )
    )
    if new_status == LOAN_STATUS_DEFAULTED:
        admin_ops = _admin_ops_services()
        admin_ops.ensure_loan_default_review_task(
            admin_ops.EnsureLoanDefaultReviewTaskCommand(
                actor=actor,
                loan_id=str(loan_ref.id),
                loan_title=str(loan_ref.title),
                product_type=str(getattr(loan_ref, "product_type", "direct")),
                currency=str(loan_ref.currency_id),
                as_of_date=as_of_date,
                days_past_due=days_past_due,
                outstanding_minor=outstanding_minor,
                triggering_due_date=triggering_due_date,
            )
        )
    notify_loan_holders_of_status_change(
        loan=loan, new_status=new_status, as_of_date=as_of_date, days_past_due=days_past_due
    )
    return LoanServicingStatusChange(
        loan_id=str(loan_ref.id),
        previous_status=previous_status,
        new_status=new_status,
        days_past_due=days_past_due,
        outstanding_minor=outstanding_minor,
        triggering_installment_id=triggering_installment_id,
        triggering_due_date=triggering_due_date,
    )


def _refresh_loan_status_after_repayment(
    *,
    loan: Model,
    actor: Model,
    as_of_date: date,
    repayment_event_id: str,
    oldest_unpaid_before: tuple[int, date] | None = None,
) -> LoanServicingStatusChange | None:
    loan_ref = cast(Any, loan)
    if str(loan_ref.status) not in {LOAN_STATUS_ACTIVE, LOAN_STATUS_LATE}:
        return None
    new_status, days_past_due, outstanding, installment = _first_outstanding_installment_status(
        loan,
        as_of_date=as_of_date,
    )
    if new_status == LOAN_STATUS_DEFAULTED:
        # Repayment recording never escalates a loan into default; the status scanner owns that.
        return None
    if (
        str(loan_ref.status) == LOAN_STATUS_LATE
        and new_status == LOAN_STATUS_ACTIVE
        and installment is not None
        and oldest_unpaid_before is not None
        and (
            int(cast(Any, installment).installment_number),
            cast(date, cast(Any, installment).due_date),
        )
        == oldest_unpaid_before
    ):
        # Part of the oldest unpaid installment is still unpaid, so this payment
        # did not cure the arrears (even when its value date falls inside the
        # grace period). The loan stays Late until every overdue amount is paid.
        return None
    return _record_loan_servicing_status_change(
        loan=loan,
        actor=actor,
        new_status=new_status,
        as_of_date=as_of_date,
        days_past_due=days_past_due,
        outstanding_minor=outstanding,
        triggering_installment=installment,
        reason="borrower_repayment",
        metadata={"repayment_event_id": repayment_event_id},
    )


def _next_due_installment(loan: Model) -> tuple[Model, int, int]:
    loan_ref = cast(Any, loan)
    installment_model = apps.get_model("loans", "LoanInstallment")
    installments = installment_model.objects.select_for_update().filter(
        loan=loan,
        schedule_version=loan_ref.schedule_version,
    ).order_by("due_date", "installment_number", "id")
    for installment in installments:
        principal_paid, interest_paid = _installment_paid_totals(cast(Model, installment))
        remaining_principal = int(installment.principal_minor) - principal_paid
        remaining_interest = int(installment.interest_minor) - interest_paid
        if remaining_principal < 0 or remaining_interest < 0:
            raise ServicingValidationError("Installment payment totals exceed scheduled amounts.")
        if remaining_principal + remaining_interest > 0:
            return cast(Model, installment), remaining_principal, remaining_interest
    raise ServicingValidationError("Loan has no outstanding scheduled installment.")


def _active_holdings_for_loan(loan: Model) -> list[Model]:
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    return list(
        holding_model.objects.select_for_update()
        .filter(
            loan=loan,
            status="active",
            current_principal_minor__gt=0,
        )
        .order_by("assignment_effective_at", "created_at", "id")
    )


def _distribution_plan(
    *,
    holdings: list[Model],
    principal_minor: int,
    interest_minor: int,
    currency_code: str,
) -> list[ServicingDistributionPlanLine]:
    if not holdings:
        raise ServicingValidationError("Loan has no active investor holdings.")
    weights = [int(cast(Any, holding).current_principal_minor) for holding in holdings]
    principal_parts = allocate_by_weights(Money(principal_minor, currency_code), weights)
    interest_parts = allocate_by_weights(Money(interest_minor, currency_code), weights)
    plan: list[ServicingDistributionPlanLine] = []
    for holding, principal_part, interest_part in zip(
        holdings,
        principal_parts,
        interest_parts,
        strict=True,
    ):
        holding_ref = cast(Any, holding)
        before = int(holding_ref.current_principal_minor)
        principal_amount = principal_part.amount_minor
        if principal_amount > before:
            raise ServicingValidationError("Distribution principal exceeds holding principal.")
        amount = principal_amount + interest_part.amount_minor
        if amount <= 0:
            continue
        plan.append(
            ServicingDistributionPlanLine(
                holding=holding,
                investor_user_id=str(holding_ref.investor_user_id),
                principal_minor=principal_amount,
                interest_minor=interest_part.amount_minor,
                amount_minor=amount,
                current_principal_before_minor=before,
                current_principal_after_minor=before - principal_amount,
            )
        )
    if sum(line.amount_minor for line in plan) != principal_minor + interest_minor:
        raise ServicingValidationError("Distribution plan does not reconcile to repayment amount.")
    return plan


def _recovery_distribution_plan(
    *,
    holdings: list[Model],
    principal_minor: int,
    contractual_interest_minor: int,
    default_interest_minor: int,
    penalties_minor: int,
    other_costs_minor: int,
    currency_code: str,
) -> list[RecoveryDistributionPlanLine]:
    if not holdings:
        raise ServicingValidationError("Loan has no active investor holdings.")
    weights = [int(cast(Any, holding).current_principal_minor) for holding in holdings]
    if principal_minor > sum(weights):
        raise ServicingValidationError("Recovered principal exceeds current holding principal.")

    category_allocations = {
        "principal": allocate_by_weights(Money(principal_minor, currency_code), weights),
        "contractual_interest": allocate_by_weights(
            Money(contractual_interest_minor, currency_code),
            weights,
        ),
        "default_interest": allocate_by_weights(
            Money(default_interest_minor, currency_code),
            weights,
        ),
        "penalties": allocate_by_weights(Money(penalties_minor, currency_code), weights),
        "other_costs": allocate_by_weights(Money(other_costs_minor, currency_code), weights),
    }
    plan: list[RecoveryDistributionPlanLine] = []
    for index, holding in enumerate(holdings):
        holding_ref = cast(Any, holding)
        before = int(holding_ref.current_principal_minor)
        principal_part = category_allocations["principal"][index].amount_minor
        contractual_interest_part = category_allocations["contractual_interest"][
            index
        ].amount_minor
        default_interest_part = category_allocations["default_interest"][index].amount_minor
        penalties_part = category_allocations["penalties"][index].amount_minor
        other_costs_part = category_allocations["other_costs"][index].amount_minor
        if principal_part > before:
            raise ServicingValidationError("Recovered principal exceeds holding principal.")
        amount = (
            principal_part
            + contractual_interest_part
            + default_interest_part
            + penalties_part
            + other_costs_part
        )
        if amount <= 0:
            continue
        plan.append(
            RecoveryDistributionPlanLine(
                holding=holding,
                investor_user_id=str(holding_ref.investor_user_id),
                principal_minor=principal_part,
                contractual_interest_minor=contractual_interest_part,
                default_interest_minor=default_interest_part,
                penalties_minor=penalties_part,
                other_costs_minor=other_costs_part,
                amount_minor=amount,
                current_principal_before_minor=before,
                current_principal_after_minor=before - principal_part,
            )
        )
    expected = (
        principal_minor
        + contractual_interest_minor
        + default_interest_minor
        + penalties_minor
        + other_costs_minor
    )
    if sum(line.amount_minor for line in plan) != expected:
        raise ServicingValidationError("Recovery distribution plan does not reconcile.")
    return plan


def _loss_recognition_plan(
    *,
    holdings: list[Model],
    principal_loss_minor: int,
    contractual_interest_loss_minor: int,
    default_interest_loss_minor: int,
    fees_loss_minor: int,
    penalties_loss_minor: int,
    currency_code: str,
) -> list[LossRecognitionPlanLine]:
    if not holdings:
        raise ServicingValidationError("Loan has no active investor holdings to loss-recognize.")
    weights = [int(cast(Any, holding).current_principal_minor) for holding in holdings]
    total_current_principal = sum(weights)
    if principal_loss_minor != total_current_principal:
        raise ServicingValidationError(
            "Written-off principal must equal the remaining active holding principal."
        )
    category_allocations = {
        "principal": allocate_by_weights(Money(principal_loss_minor, currency_code), weights),
        "contractual_interest": allocate_by_weights(
            Money(contractual_interest_loss_minor, currency_code),
            weights,
        ),
        "default_interest": allocate_by_weights(
            Money(default_interest_loss_minor, currency_code),
            weights,
        ),
        "fees": allocate_by_weights(Money(fees_loss_minor, currency_code), weights),
        "penalties": allocate_by_weights(Money(penalties_loss_minor, currency_code), weights),
    }
    plan: list[LossRecognitionPlanLine] = []
    for index, holding in enumerate(holdings):
        holding_ref = cast(Any, holding)
        before = int(holding_ref.current_principal_minor)
        principal_part = category_allocations["principal"][index].amount_minor
        contractual_interest_part = category_allocations["contractual_interest"][
            index
        ].amount_minor
        default_interest_part = category_allocations["default_interest"][index].amount_minor
        fees_part = category_allocations["fees"][index].amount_minor
        penalties_part = category_allocations["penalties"][index].amount_minor
        if principal_part != before:
            raise ServicingValidationError(
                "Written-off principal allocation must close every active holding."
            )
        total = (
            principal_part
            + contractual_interest_part
            + default_interest_part
            + fees_part
            + penalties_part
        )
        if total <= 0:
            continue
        plan.append(
            LossRecognitionPlanLine(
                holding=holding,
                investor_user_id=str(holding_ref.investor_user_id),
                principal_loss_minor=principal_part,
                contractual_interest_loss_minor=contractual_interest_part,
                default_interest_loss_minor=default_interest_part,
                fees_loss_minor=fees_part,
                penalties_loss_minor=penalties_part,
                total_loss_minor=total,
                current_principal_before_minor=before,
                current_principal_after_minor=0,
            )
        )
    if sum(line.principal_loss_minor for line in plan) != principal_loss_minor:
        raise ServicingValidationError("Loss principal allocation does not reconcile.")
    if sum(line.total_loss_minor for line in plan) != (
        principal_loss_minor
        + contractual_interest_loss_minor
        + default_interest_loss_minor
        + fees_loss_minor
        + penalties_loss_minor
    ):
        raise ServicingValidationError("Loss recognition plan does not reconcile.")
    return plan


def _current_lender_holding_ids_for_loan(loan_id: str) -> dict[str, str]:
    """One current holding per lender, used for authorized investor deep links."""
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    rows = (
        holding_model.objects.filter(
            loan_id=loan_id,
            status="active",
            current_principal_minor__gt=0,
        )
        .order_by("investor_user_id", "assignment_effective_at", "id")
        .values_list("investor_user_id", "id")
    )
    holdings_by_investor: dict[str, str] = {}
    for investor_user_id, holding_id in rows:
        holdings_by_investor.setdefault(str(investor_user_id), str(holding_id))
    return holdings_by_investor


def _actor_has_loan_holding_history(actor: Model, loan_id: str) -> bool:
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    return bool(holding_model.objects.filter(loan_id=loan_id, investor_user_id=actor.pk).exists())


def _loan_is_public(loan_id: str) -> bool:
    """True for a loan that the public project list shows (published, and not a draft,
    a cancelled round or a failed funding close)."""
    public_site: Any = import_module("backend.apps.marketplace_primary.public_site")
    return bool(
        apps.get_model("loans", "Loan")
        .objects.filter(
            id=loan_id, status__in=public_site.PUBLIC_LOAN_STATUSES, published_at__isnull=False
        )
        .exists()
    )


def _validate_visibility(value: str) -> str:
    cleaned = _clean_required(value, "Visibility")
    allowed = {choice.value for choice in LoanRiskNoteVisibility}
    if cleaned not in allowed:
        raise ServicingValidationError("Risk-note visibility is not valid.")
    return cleaned


def _validate_note_type(value: str) -> str:
    cleaned = _clean_required(value, "Note type")
    allowed = {choice.value for choice in LoanRiskNoteType}
    if cleaned not in allowed:
        raise ServicingValidationError("Risk-note type is not valid.")
    return cleaned


def list_admin_loan_risk_notes(
    *,
    actor: Model,
    loan_id: str,
    include_internal: bool = True,
    limit: int = 100,
) -> list[LoanRiskNote]:
    _require_admin_actor(actor)
    safe_limit = min(max(int(limit), 1), 250)
    query = LoanRiskNote.objects.select_related("loan", "loan__currency").filter(loan_id=loan_id)
    if not include_internal:
        query = query.filter(visibility=LoanRiskNoteVisibility.PUBLIC)
    return list(query.order_by("-occurred_at", "-id")[:safe_limit])


def list_public_loan_risk_notes(
    *,
    actor: Model,
    loan_id: str,
    limit: int = 100,
) -> list[LoanRiskNote]:
    if not is_admin_actor(actor):
        if not user_can_access_financial_features(actor):
            raise ServicingAuthorizationError("Investor account cannot view loan risk notes.")
        # Regression 2026-12-04: the credit file of a loan that the investor does not hold
        # (an opportunity) asked for the notes and got an error. A public note of a public
        # loan is public: the website shows the latest one to every visitor
        # (marketplace_primary.public_site). Notes of a loan that is not public stay with
        # its current and earlier holders.
        if not _actor_has_loan_holding_history(actor, loan_id) and not _loan_is_public(loan_id):
            raise ServicingAuthorizationError(
                "Investor can only view public notes for loans they hold or previously held."
            )
    safe_limit = min(max(int(limit), 1), 250)
    return list(
        LoanRiskNote.objects.select_related("loan", "loan__currency")
        .filter(loan_id=loan_id, visibility=LoanRiskNoteVisibility.PUBLIC)
        .order_by("-occurred_at", "-id")[:safe_limit]
    )


def _record_holding_principal_update(
    *,
    holding: Model,
    actor: Model,
    repayment_event: BorrowerRepaymentEvent,
    principal_minor: int,
    before_minor: int,
    after_minor: int,
) -> None:
    if principal_minor <= 0:
        return
    holding_ref = cast(Any, holding)
    previous_status = str(holding_ref.status)
    holding_ref.current_principal_minor = after_minor
    if after_minor == 0:
        holding_ref.status = "closed"
    holding.save(update_fields=["current_principal_minor", "status", "updated_at"])
    event_model = apps.get_model("holdings", "InvestorLoanHoldingEvent")
    event_model.objects.create(
        holding=holding,
        loan_id=holding_ref.loan_id,
        investor_user_id=holding_ref.investor_user_id,
        event_type="closed" if after_minor == 0 else "principal_updated",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=str(holding_ref.status),
        note="Borrower repayment principal distribution.",
        metadata={
            "repayment_event_id": str(repayment_event.id),
            "principal_repaid_minor": principal_minor,
            "current_principal_before_minor": before_minor,
            "current_principal_after_minor": after_minor,
        },
    )


def _record_recovery_holding_principal_update(
    *,
    holding: Model,
    actor: Model,
    recovery_event: LoanRecoveryEvent,
    principal_minor: int,
    before_minor: int,
    after_minor: int,
) -> None:
    if principal_minor <= 0:
        return
    holding_ref = cast(Any, holding)
    previous_status = str(holding_ref.status)
    holding_ref.current_principal_minor = after_minor
    if after_minor == 0:
        holding_ref.status = "closed"
    holding.save(update_fields=["current_principal_minor", "status", "updated_at"])
    event_model = apps.get_model("holdings", "InvestorLoanHoldingEvent")
    event_model.objects.create(
        holding=holding,
        loan_id=holding_ref.loan_id,
        investor_user_id=holding_ref.investor_user_id,
        event_type="closed" if after_minor == 0 else "principal_updated",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=str(holding_ref.status),
        note="Recovery principal distribution.",
        metadata={
            "recovery_event_id": str(recovery_event.id),
            "principal_recovered_minor": principal_minor,
            "current_principal_before_minor": before_minor,
            "current_principal_after_minor": after_minor,
        },
    )


def _record_loss_holding_principal_update(
    *,
    holding: Model,
    actor: Model,
    write_off_event: LoanWriteOffEvent,
    principal_loss_minor: int,
    before_minor: int,
    after_minor: int,
) -> None:
    holding_ref = cast(Any, holding)
    previous_status = str(holding_ref.status)
    holding_ref.current_principal_minor = after_minor
    holding_ref.status = "closed" if after_minor == 0 else previous_status
    holding.save(update_fields=["current_principal_minor", "status", "updated_at"])
    event_model = apps.get_model("holdings", "InvestorLoanHoldingEvent")
    event_model.objects.create(
        holding=holding,
        loan_id=holding_ref.loan_id,
        investor_user_id=holding_ref.investor_user_id,
        event_type="closed" if after_minor == 0 else "principal_updated",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status=str(holding_ref.status),
        note="Final default loss recognition.",
        metadata={
            "write_off_event_id": str(write_off_event.id),
            "principal_loss_minor": principal_loss_minor,
            "current_principal_before_minor": before_minor,
            "current_principal_after_minor": after_minor,
        },
    )


def _regenerated_future_rows(
    *,
    loan: Model,
    remaining_principal_minor: int,
    currency_code: str,
    remaining_term: int,
    first_due_date: date,
    start_number: int,
) -> list[Any]:
    if remaining_principal_minor <= 0 or remaining_term <= 0:
        return []
    loan_ref = cast(Any, loan)
    schedules = _schedule_domain()
    repayment_type = str(loan_ref.repayment_type)
    if repayment_type == "equal_installments":
        rows = schedules.generate_equal_installment_schedule(
            principal_minor=remaining_principal_minor,
            currency=currency_code,
            term_months=remaining_term,
            annual_interest_bps=int(loan_ref.interest_rate_bps),
            first_due_date=first_due_date,
        )
    elif repayment_type == "amortizing_principal_interest":
        rows = schedules.generate_equal_principal_schedule(
            principal_minor=remaining_principal_minor,
            currency=currency_code,
            term_months=remaining_term,
            annual_interest_bps=int(loan_ref.interest_rate_bps),
            first_due_date=first_due_date,
        )
    elif repayment_type in {"bullet_periodic_interest", "interest_only_then_bullet"}:
        rows = schedules.generate_bullet_schedule(
            principal_minor=remaining_principal_minor,
            currency=currency_code,
            term_months=remaining_term,
            annual_interest_bps=int(loan_ref.interest_rate_bps),
            first_due_date=first_due_date,
        )
    elif repayment_type == "interest_only_then_amortizing":
        remaining_interest_only_months = max(
            0,
            int(loan_ref.interest_only_months) - (start_number - 1),
        )
        if 0 < remaining_interest_only_months < remaining_term:
            rows = schedules.generate_interest_only_then_amortizing_schedule(
                principal_minor=remaining_principal_minor,
                currency=currency_code,
                term_months=remaining_term,
                annual_interest_bps=int(loan_ref.interest_rate_bps),
                first_due_date=first_due_date,
                interest_only_months=remaining_interest_only_months,
            )
        else:
            rows = schedules.generate_equal_installment_schedule(
                principal_minor=remaining_principal_minor,
                currency=currency_code,
                term_months=remaining_term,
                annual_interest_bps=int(loan_ref.interest_rate_bps),
                first_due_date=first_due_date,
            )
    else:
        raise ServicingValidationError(
            "Repayment-in-advance schedule recalculation is not supported for this "
            "repayment type."
        )

    schedule_row_type = schedules.ScheduleInstallmentDraft
    return [
        schedule_row_type(
            installment_number=start_number + index,
            due_date=row.due_date,
            principal_minor=row.principal_minor,
            interest_minor=row.interest_minor,
            total_minor=row.total_minor,
            admin_overridden=False,
        )
        for index, row in enumerate(rows)
    ]


def _advance_schedule_row(row: Any) -> AdvanceRepaymentScheduleRow:
    return AdvanceRepaymentScheduleRow(
        installment_number=int(row.installment_number),
        due_date=cast(date, row.due_date),
        principal_minor=int(row.principal_minor),
        interest_minor=int(row.interest_minor),
        total_minor=int(row.total_minor),
    )


def _event_payment_date(event: Any) -> date:
    """Actual borrower payment date of a recorded repayment event."""
    raw_bank_date = cast(dict[str, Any], event.metadata).get("borrower_repayment_bank_date")
    if raw_bank_date:
        return date.fromisoformat(str(raw_bank_date))
    return cast(date, event.value_date)


def _event_interest_paid_through_date(event: Any) -> date:
    """Date through which a recorded repayment event paid contractual interest."""
    metadata = cast(dict[str, Any], event.metadata)
    raw_paid_through = metadata.get("interest_paid_through_date")
    if raw_paid_through:
        return date.fromisoformat(str(raw_paid_through))
    if str(event.event_type) == BorrowerRepaymentEventType.EARLY_REPAYMENT:
        return _event_payment_date(event)
    # A regular installment collects its full contractual interest, even when the
    # bank value date is shortly before its due date.
    return cast(date, event.installment.due_date)


def _accrued_interest_minor(*, principal_minor: int, rate_bps: int, days: int) -> int:
    return int(
        (
            Decimal(principal_minor)
            * Decimal(rate_bps)
            * Decimal(max(0, days))
            / Decimal(10_000 * 365)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )


def _advance_repayment_plan(
    *,
    loan: Model,
    amount_minor: int,
    bank_date: date,
    currency_code: str,
) -> tuple[AdvanceRepaymentPlan, Model]:
    """Waterfall plan for a payment declared through the repayment-in-advance flow.

    Installments due on or before the bank date come first: the interest of all of
    them (oldest first), then their principal (oldest first). Unpaid parts of those
    installments stay in the schedule with their original due dates, so a loan
    keeps its days-past-due clock until they are paid. Only money beyond all of
    them is a prepayment: it pays ACT/365 interest since the latest
    interest-paid-through date, then reduces principal, and only then is the
    future schedule re-amortized.
    """
    loan_ref = cast(Any, loan)
    today = business_date(now_utc())
    if bank_date > today:
        raise ServicingValidationError(
            "Borrower repayment bank date cannot be in the future."
        )
    loan_start_date = cast(date, loan_ref.loan_start_date)
    if bank_date < loan_start_date:
        raise ServicingValidationError(
            "Borrower repayment bank date cannot be before the loan start date."
        )
    installment_model = apps.get_model("loans", "LoanInstallment")
    rows = list(
        installment_model.objects.filter(
            loan=loan,
            schedule_version=loan_ref.schedule_version,
        ).order_by("due_date", "installment_number", "id")
    )
    if not rows:
        raise ServicingValidationError("Loan has no active schedule rows.")

    prior_events = list(
        BorrowerRepaymentEvent.objects.filter(loan=loan)
        .select_related("installment")
        .order_by("value_date", "created_at", "id")
    )
    latest_actual_payment_date = max(
        (_event_payment_date(event) for event in prior_events),
        default=None,
    )
    if latest_actual_payment_date is not None and bank_date < latest_actual_payment_date:
        raise ServicingValidationError(
            "Borrower repayment bank date cannot precede an already-recorded repayment."
        )

    next_unpaid: Model | None = None
    # (row, remaining principal, remaining interest) of installments due on or
    # before the bank date, oldest first.
    overdue: list[tuple[Any, int, int]] = []
    future_slots: list[tuple[Any, int, int]] = []
    for row in rows:
        principal_paid, interest_paid = _installment_paid_totals(cast(Model, row))
        remaining_principal = int(row.principal_minor) - principal_paid
        remaining_interest = int(row.interest_minor) - interest_paid
        if remaining_principal < 0 or remaining_interest < 0:
            raise ServicingValidationError("Installment payment totals exceed scheduled amounts.")
        if remaining_principal + remaining_interest <= 0:
            continue
        if next_unpaid is None:
            next_unpaid = cast(Model, row)
        if row.due_date <= bank_date:
            overdue.append((row, remaining_principal, remaining_interest))
        else:
            future_slots.append((row, remaining_principal, remaining_interest))
    if next_unpaid is None:
        raise ServicingValidationError("Loan has no outstanding scheduled installment.")

    holdings = _active_holdings_for_loan(loan)
    outstanding_principal = sum(
        int(cast(Any, holding).current_principal_minor) for holding in holdings
    )
    if outstanding_principal <= 0:
        raise ServicingValidationError("Loan has no outstanding principal.")

    overdue_interest_due = sum(remaining_interest for _, _, remaining_interest in overdue)
    overdue_principal_due = sum(remaining_principal for _, remaining_principal, _ in overdue)
    overdue_total_due = overdue_interest_due + overdue_principal_due
    if overdue_principal_due > outstanding_principal:
        raise ServicingValidationError(
            "Overdue schedule principal exceeds the outstanding loan principal."
        )
    # Universal waterfall on the overdue items: costs and penalty (zero at launch),
    # interest of every overdue installment, then their principal.
    overdue_waterfall = _allocate_universal_waterfall(
        min(amount_minor, overdue_total_due),
        interest_minor=overdue_interest_due,
        principal_minor=overdue_principal_due,
    )
    interest_left = overdue_waterfall.interest_minor
    principal_left = overdue_waterfall.principal_minor
    overdue_rows: list[AdvanceRepaymentOverdueRow] = []
    remaining_overdue_rows: list[AdvanceRepaymentScheduleRow] = []
    prior_interest_paid_through = max(
        [loan_start_date, *(_event_interest_paid_through_date(event) for event in prior_events)],
    )
    interest_paid_through_overdue = prior_interest_paid_through
    interest_paid_in_order = True
    for row, remaining_principal, remaining_interest in overdue:
        interest_applied = min(interest_left, remaining_interest)
        interest_left -= interest_applied
        principal_applied = min(principal_left, remaining_principal)
        principal_left -= principal_applied
        # Interest is paid through a due date only when it and every older
        # installment's interest are fully paid.
        interest_paid_in_order = interest_paid_in_order and interest_applied == remaining_interest
        if interest_paid_in_order:
            interest_paid_through_overdue = max(
                interest_paid_through_overdue,
                cast(date, row.due_date),
            )
        principal_after = remaining_principal - principal_applied
        interest_after = remaining_interest - interest_applied
        overdue_rows.append(
            AdvanceRepaymentOverdueRow(
                installment_number=int(row.installment_number),
                due_date=cast(date, row.due_date),
                interest_due_minor=remaining_interest,
                principal_due_minor=remaining_principal,
                interest_applied_minor=interest_applied,
                principal_applied_minor=principal_applied,
                remaining_minor=principal_after + interest_after,
            )
        )
        if principal_after + interest_after > 0:
            # Unpaid parts of an overdue installment are never re-amortized: the
            # row stays due on its original date.
            remaining_overdue_rows.append(
                AdvanceRepaymentScheduleRow(
                    installment_number=int(row.installment_number),
                    due_date=cast(date, row.due_date),
                    principal_minor=principal_after,
                    interest_minor=interest_after,
                    total_minor=principal_after + interest_after,
                    admin_overridden=bool(row.admin_overridden),
                    partially_paid=(
                        interest_applied + principal_applied > 0
                        or bool(cast(dict[str, Any], row.metadata or {}).get("partially_paid"))
                    ),
                )
            )
    overdue_remaining = sum(row.total_minor for row in remaining_overdue_rows)
    prepayment = max(0, amount_minor - overdue_total_due)

    interest_covered_until = prior_interest_paid_through
    if overdue:
        interest_covered_until = max(interest_covered_until, cast(date, overdue[-1][0].due_date))
    days_elapsed = 0
    accrued_interest = 0
    prepayment_principal = 0
    new_rows: list[AdvanceRepaymentScheduleRow] = []
    first_new_interest_start: date | None = None
    if prepayment == 0:
        # Overdue items only: the rest of the schedule stays exactly as it is.
        interest_paid_through = interest_paid_through_overdue
        new_rows = [
            *remaining_overdue_rows,
            *(
                AdvanceRepaymentScheduleRow(
                    installment_number=int(row.installment_number),
                    due_date=cast(date, row.due_date),
                    principal_minor=remaining_principal,
                    interest_minor=remaining_interest,
                    total_minor=remaining_principal + remaining_interest,
                    admin_overridden=bool(row.admin_overridden),
                )
                for row, remaining_principal, remaining_interest in future_slots
            ),
        ]
        new_outstanding = outstanding_principal - overdue_waterfall.principal_minor
    else:
        # Every overdue item is paid. Interest accrues at end of day, so a payment
        # received on bank_date owes interest through the preceding day.
        days_elapsed = max(0, (bank_date - interest_covered_until).days)
        accrued_interest = _accrued_interest_minor(
            principal_minor=outstanding_principal,
            rate_bps=int(loan_ref.interest_rate_bps),
            days=days_elapsed,
        )
        if prepayment < accrued_interest:
            if overdue_total_due > 0:
                raise ServicingValidationError(
                    "This payment pays all overdue amounts "
                    f"({format_amount_minor(overdue_total_due, currency_code)}) and leaves "
                    f"{format_amount_minor(prepayment, currency_code)}. That is less than the "
                    "interest due since "
                    f"{interest_covered_until.isoformat()} "
                    f"({format_amount_minor(accrued_interest, currency_code)}), so it cannot "
                    "be a repayment in advance. Record exactly the overdue amount, or at least "
                    f"{format_amount_minor(overdue_total_due + accrued_interest, currency_code)}."
                )
            raise ServicingValidationError(
                "Repayment in advance must cover all interest due until the bank date "
                f"({accrued_interest} minor units) before principal can be repaid."
            )
        prepayment_waterfall = _allocate_universal_waterfall(
            prepayment,
            interest_minor=accrued_interest,
            principal_minor=outstanding_principal - overdue_principal_due,
        )
        prepayment_principal = prepayment_waterfall.principal_minor
        interest_paid_through = bank_date
        new_outstanding = outstanding_principal - overdue_principal_due - prepayment_principal
        if new_outstanding > 0:
            if not future_slots:
                raise ServicingValidationError(
                    "Bank date is on or after the final scheduled installment; repayment in "
                    "advance must settle the full outstanding principal."
                )
            first_slot = future_slots[0][0]
            generated = _regenerated_future_rows(
                loan=loan,
                remaining_principal_minor=new_outstanding,
                currency_code=currency_code,
                remaining_term=len(future_slots),
                first_due_date=cast(date, first_slot.due_date),
                start_number=int(first_slot.installment_number),
            )
            # The first regenerated installment carries interest only for the days
            # not already paid: from the later of the bank date and the date
            # interest was already paid to (an early regular installment pays its
            # full period), up to its due date.
            first_new_interest_start = max(bank_date, interest_covered_until)
            prorated_first_interest = _accrued_interest_minor(
                principal_minor=new_outstanding,
                rate_bps=int(loan_ref.interest_rate_bps),
                days=(cast(date, first_slot.due_date) - first_new_interest_start).days,
            )
            for index, generated_row in enumerate(generated):
                interest_minor = (
                    prorated_first_interest if index == 0 else int(generated_row.interest_minor)
                )
                # Keep the original future rows' due dates (and numbers) so
                # month-end schedules do not drift when the remaining term is
                # re-amortized.
                slot = future_slots[index][0]
                new_rows.append(
                    AdvanceRepaymentScheduleRow(
                        installment_number=int(slot.installment_number),
                        due_date=cast(date, slot.due_date),
                        principal_minor=int(generated_row.principal_minor),
                        interest_minor=interest_minor,
                        total_minor=int(generated_row.principal_minor) + interest_minor,
                    )
                )

    interest_applied_total = overdue_waterfall.interest_minor + accrued_interest
    principal_applied_total = overdue_waterfall.principal_minor + prepayment_principal
    plan = AdvanceRepaymentPlan(
        loan_id=str(loan_ref.id),
        currency=currency_code,
        amount_minor=amount_minor,
        bank_date=bank_date,
        interest_accrual_start_date=(
            min(interest_covered_until, bank_date) if prepayment > 0 else bank_date
        ),
        interest_accrual_end_date=bank_date,
        accrued_interest_days=days_elapsed,
        scheduled_interest_due_minor=overdue_interest_due,
        accrued_interest_minor=accrued_interest,
        interest_applied_minor=interest_applied_total,
        principal_applied_minor=principal_applied_total,
        outstanding_principal_before_minor=outstanding_principal,
        outstanding_principal_after_minor=new_outstanding,
        anchor_installment_number=(
            int(overdue[-1][0].installment_number) if overdue else 0
        ),
        old_schedule_rows=[_advance_schedule_row(row) for row in rows],
        new_schedule_rows=new_rows,
        overdue_interest_due_minor=overdue_interest_due,
        overdue_principal_due_minor=overdue_principal_due,
        overdue_interest_applied_minor=overdue_waterfall.interest_minor,
        overdue_principal_applied_minor=overdue_waterfall.principal_minor,
        overdue_remaining_minor=overdue_remaining,
        prepayment_minor=prepayment,
        overdue_rows=tuple(overdue_rows),
        interest_paid_through_date=interest_paid_through,
        first_new_installment_interest_start_date=first_new_interest_start,
    )
    if sum(row.principal_minor for row in new_rows) != new_outstanding:
        raise ServicingValidationError(
            "The schedule after this payment does not match the outstanding principal."
        )
    return plan, next_unpaid


def _apply_advance_repayment_schedule(
    *,
    loan: Model,
    actor: Model,
    repayment_event: BorrowerRepaymentEvent,
    plan: AdvanceRepaymentPlan,
) -> dict[str, Any]:
    loan_ref = cast(Any, loan)
    previous_schedule_version = int(loan_ref.schedule_version)
    next_schedule_version = previous_schedule_version + 1
    installment_model = apps.get_model("loans", "LoanInstallment")
    installment_model.objects.bulk_create(
        [
            installment_model(
                loan=loan,
                schedule_version=next_schedule_version,
                installment_number=row.installment_number,
                due_date=row.due_date,
                principal_minor=row.principal_minor,
                interest_minor=row.interest_minor,
                total_minor=row.total_minor,
                admin_overridden=row.admin_overridden,
                metadata={
                    "previous_schedule_version": previous_schedule_version,
                    "reason": (
                        "overdue_payment" if plan.overdue_only else "repayment_in_advance"
                    ),
                    "repayment_event_id": str(repayment_event.id),
                    "borrower_repayment_bank_date": plan.bank_date.isoformat(),
                    **({"partially_paid": True} if row.partially_paid else {}),
                },
            )
            for row in plan.new_schedule_rows
        ]
    )
    loan_ref.schedule_version = next_schedule_version
    # These totals describe the active schedule version. They are not lifetime
    # principal and are not a substitute for holding balances as outstanding principal.
    loan_ref.total_scheduled_principal_minor = sum(
        row.principal_minor for row in plan.new_schedule_rows
    )
    loan_ref.total_scheduled_interest_minor = sum(
        row.interest_minor for row in plan.new_schedule_rows
    )
    loan_ref.updated_by_admin_id = actor.pk
    loan.save(
        update_fields=[
            "schedule_version",
            "total_scheduled_principal_minor",
            "total_scheduled_interest_minor",
            "updated_by_admin_id",
            "updated_at",
        ]
    )
    metadata = {
        "previous_schedule_version": previous_schedule_version,
        "new_schedule_version": next_schedule_version,
        "borrower_repayment_bank_date": plan.bank_date.isoformat(),
        "interest_accrual_start_date": plan.interest_accrual_start_date.isoformat(),
        "interest_accrual_end_date": plan.interest_accrual_end_date.isoformat(),
        "accrued_interest_days": plan.accrued_interest_days,
        "scheduled_interest_due_minor": plan.scheduled_interest_due_minor,
        "accrued_interest_minor": plan.accrued_interest_minor,
        "principal_applied_minor": plan.principal_applied_minor,
        "remaining_principal_minor": plan.outstanding_principal_after_minor,
        "repayment_event_id": str(repayment_event.id),
        "installment_count": len(plan.new_schedule_rows),
        "overdue_interest_applied_minor": plan.overdue_interest_applied_minor,
        "overdue_principal_applied_minor": plan.overdue_principal_applied_minor,
        "overdue_remaining_minor": plan.overdue_remaining_minor,
        "prepayment_minor": plan.prepayment_minor,
        "overdue_only": plan.overdue_only,
    }
    event_model = apps.get_model("loans", "LoanEvent")
    event_model.objects.create(
        loan=loan,
        event_type="schedule_generated",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=str(loan_ref.status),
        new_status=str(loan_ref.status),
        note=(
            "Schedule updated after a payment of overdue amounts."
            if plan.overdue_only
            else "Schedule recalculated after repayment in advance."
        ),
        metadata=metadata,
    )
    actor_ref = actor_ref_for_user(actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="loan.schedule_recalculated_after_early_repayment",
            target_type="Loan",
            target_id=str(loan_ref.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanScheduleRecalculated",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=metadata,
            idempotency_key=f"loan:{loan_ref.id}:schedule:{next_schedule_version}",
        )
    )
    return metadata


@dataclass(frozen=True, slots=True)
class PreviewAdvanceRepaymentCommand:
    actor: Model
    loan_id: str
    amount_minor: int
    borrower_repayment_bank_date: date


@transaction.atomic
def preview_borrower_repayment_in_advance(
    command: PreviewAdvanceRepaymentCommand,
) -> AdvanceRepaymentPlan:
    """Dry-run of a repayment-in-advance declaration.

    Returns the waterfall allocation together with the current and proposed
    schedules so the admin can confirm before anything is written.
    """
    _require_admin_actor(command.actor)
    amount_minor = _validate_positive_minor_amount(command.amount_minor, "Repayment amount")
    loan = _locked_repayable_loan(command.loan_id)
    loan_ref = cast(Any, loan)
    currency = _enabled_currency(str(loan_ref.currency_id))
    plan, _ = _advance_repayment_plan(
        loan=loan,
        amount_minor=amount_minor,
        bank_date=command.borrower_repayment_bank_date,
        currency_code=currency.code,
    )
    return plan


@transaction.atomic
def _after_repayment_listing_refresh_and_emails(
    *,
    loan: Model,
    actor: Model,
    repayment_event: BorrowerRepaymentEvent,
    distribution_lines: list[InvestorRepaymentDistributionLine],
    currency: Currency,
    value_date: date,
) -> list[Any]:
    """Refresh the loan's open resale listings and email each investor what was credited."""
    loan_ref = cast(Any, loan)
    try:
        refresh_listings = (
            _secondary_market_services().refresh_open_secondary_market_listings_for_loan
        )
        listing_refreshes = refresh_listings(
            actor=actor,
            loan=loan,
            as_of_date=value_date,
            source_type="borrower_repayment_event",
            source_id=str(repayment_event.id),
        )
    except ValueError as exc:
        raise ServicingValidationError(
            "Repayment could not safely refresh affected secondary-market listings."
        ) from exc
    active_listing_by_holding_id = {
        refresh.holding_id: refresh
        for refresh in listing_refreshes
        if refresh.status == "active" and not refresh.automatically_cancelled
    }
    distribution_lines_by_investor: dict[
        str,
        list[InvestorRepaymentDistributionLine],
    ] = {}
    for line in distribution_lines:
        distribution_lines_by_investor.setdefault(
            str(line.investor_user_id),
            [],
        ).append(line)
    for investor_user_id, investor_lines in distribution_lines_by_investor.items():
        # One refresh per holding (an engine receipt can have one line per installment).
        investor_holding_ids = list(dict.fromkeys(str(line.holding_id) for line in investor_lines))
        active_listing_refreshes = [
            active_listing_by_holding_id[holding_id]
            for holding_id in investor_holding_ids
            if holding_id in active_listing_by_holding_id
        ]
        listing_notice = ""
        listing_metadata: dict[str, Any] = {}
        if len(active_listing_refreshes) == 1:
            listing_refresh = active_listing_refreshes[0]
            adjustment_bps = listing_refresh.price_bps - 10_000
            if adjustment_bps > 0:
                adjustment_label = f"{Decimal(adjustment_bps) / Decimal(100):.2f}% premium"
            elif adjustment_bps < 0:
                adjustment_label = (
                    f"{Decimal(abs(adjustment_bps)) / Decimal(100):.2f}% discount"
                )
            else:
                adjustment_label = "par price"
            listing_notice = (
                "\n\nYour active secondary-market listing was automatically recalculated "
                f"from the new outstanding principal while preserving its {adjustment_label}."
            )
            listing_metadata = {
                "secondary_listing_id": listing_refresh.listing_id,
                "secondary_listing_price_bps": listing_refresh.price_bps,
                "secondary_listing_principal_minor": (
                    listing_refresh.principal_after_minor
                ),
                "secondary_listing_repriced": True,
            }
        elif active_listing_refreshes:
            listing_notice = (
                "\n\nYour active secondary-market listings for this loan were "
                "automatically recalculated from their new outstanding principal. "
                "Each listing kept the premium or discount you selected."
            )
            listing_metadata = {
                "secondary_listing_ids": [
                    refresh.listing_id for refresh in active_listing_refreshes
                ],
                "secondary_listing_repriced": True,
                "secondary_listing_repriced_count": len(active_listing_refreshes),
            }
        amount_minor = sum(line.amount_minor for line in investor_lines)
        principal_minor = sum(line.principal_minor for line in investor_lines)
        interest_minor = sum(line.interest_minor for line in investor_lines)
        penalty_minor = sum(int(getattr(line, "penalty_minor", 0)) for line in investor_lines)
        penalty_text = (
            f"Penalty interest component: {format_amount_minor(penalty_minor, currency.code)}.\n"
            if penalty_minor
            else ""
        )
        _enqueue_investor_email(
            investor_user_id=investor_user_id,
            topic="email.repayment_distribution_credited",
            subject=f"{settings.PLATFORM_BRAND_NAME} repayment credited",
            body_text=(
                f"Your {settings.PLATFORM_BRAND_NAME} balance has been credited with "
                f"{format_amount_minor(amount_minor, currency.code)} "
                f"for loan {loan_ref.title}.\n\n"
                f"Principal component: "
                f"{format_amount_minor(principal_minor, currency.code)}.\n"
                f"Interest component: {format_amount_minor(interest_minor, currency.code)}.\n"
                f"{penalty_text}"
                f"Value date: {value_date.isoformat()}."
                f"{listing_notice}"
            ),
            template_key="servicing.repayment_distribution_credited.v1",
            idempotency_key=(
                f"email:repayment-distribution:{repayment_event.id}:{investor_user_id}"
            ),
            metadata={
                "repayment_event_id": str(repayment_event.id),
                "loan_id": str(loan_ref.id),
                "holding_ids": [str(line.holding_id) for line in investor_lines],
                "balance_lot_ids": [str(line.balance_lot_id) for line in investor_lines],
                "currency": currency.code,
                "amount_minor": amount_minor,
                "principal_minor": principal_minor,
                "interest_minor": interest_minor,
                **({"penalty_minor": penalty_minor} if penalty_minor else {}),
                "value_date": value_date.isoformat(),
                **listing_metadata,
            },
        )

    return cast(list[Any], listing_refreshes)


def record_borrower_repayment(
    command: RecordBorrowerRepaymentCommand,
) -> RecordBorrowerRepaymentResult:
    _require_admin_actor(command.actor)
    if _loan_model().objects.filter(
        id=command.loan_id, interest_convention="act_365_fixed", product_type="direct"
    ).exists():
        # 18.6: new direct loans: one payment form (amount + value date), allocated by the engine.
        from backend.apps.servicing import engine as engine_servicing

        try:
            result = engine_servicing.record_engine_repayment(command)
            return cast(RecordBorrowerRepaymentResult, result)
        except engine_servicing.EngineServicingError as exc:
            raise ServicingValidationError(str(exc)) from exc
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    amount_minor = _validate_positive_minor_amount(command.amount_minor, "Repayment amount")
    request_fingerprint = _request_fingerprint(
        command,
        amount_minor=amount_minor,
        collection_account_identifier=_repayment_collection_account_fingerprint(
            command.collection_account_identifier
        ),
        idempotency_key=idempotency_key,
    )
    existing = _existing_repayment_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )
    # The account the borrower paid from is the bank evidence for this receipt.
    payer_account_identifier = _clean_required(command.payer_account_identifier, "Payer account")

    loan = _locked_repayable_loan(command.loan_id)
    existing_after_lock = _existing_repayment_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_lock is not None:
        return existing_after_lock

    loan_ref = cast(Any, loan)
    repeat_of_bank_operation_ids = _guard_duplicate_borrower_receipt(
        loan_id=str(loan_ref.id),
        currency=str(loan_ref.currency_id),
        amount_minor=amount_minor,
        payer_account_identifier=payer_account_identifier,
        value_date=command.value_date,
        bank_reference=command.bank_reference,
        confirm_repeat_payment=command.confirm_repeat_payment,
    )
    currency = _enabled_currency(str(loan_ref.currency_id))
    collection_account_identifier = _resolve_repayment_collection_account_identifier(
        currency=currency.code,
        supplied_identifier=command.collection_account_identifier,
    )
    amount_minor = _validate_money(command.amount_minor, currency.code, "Repayment amount")
    if command.amount_minor != amount_minor:
        raise ServicingValidationError("Repayment amount changed during validation.")
    advance_plan: AdvanceRepaymentPlan | None = None
    if command.repayment_in_advance:
        if command.borrower_repayment_bank_date is None:
            raise ServicingValidationError(
                "Borrower repayment bank date is required for repayment in advance."
            )
        advance_plan, installment = _advance_repayment_plan(
            loan=loan,
            amount_minor=amount_minor,
            bank_date=command.borrower_repayment_bank_date,
            currency_code=str(loan_ref.currency_id),
        )
        installment_ref = cast(Any, installment)
        paid_principal, paid_interest = _installment_paid_totals(installment)
        remaining_principal = int(installment_ref.principal_minor) - paid_principal
        remaining_interest = int(installment_ref.interest_minor) - paid_interest
        expected_due = remaining_principal + remaining_interest
        interest_applied = advance_plan.interest_applied_minor
        principal_applied = min(remaining_principal, advance_plan.principal_applied_minor)
        future_principal_applied = advance_plan.principal_applied_minor - principal_applied
        # A payment that only reaches overdue installments is not a repayment in
        # advance: nothing is prepaid and the future schedule does not change.
        event_type = (
            BorrowerRepaymentEventType.PARTIAL_INSTALLMENT
            if advance_plan.overdue_only
            else BorrowerRepaymentEventType.EARLY_REPAYMENT
        )
    else:
        if command.borrower_repayment_bank_date is not None:
            raise ServicingValidationError(
                "Borrower repayment bank date is only used with repayment in advance."
            )
        installment, remaining_principal, remaining_interest = _next_due_installment(loan)
        expected_due = remaining_principal + remaining_interest
        if amount_minor != expected_due:
            raise ServicingValidationError(
                "Regular repayment amount must equal the outstanding amount of the next "
                "due installment. Use repayment in advance to declare a different amount."
            )
        days_before_due = (cast(Any, installment).due_date - command.value_date).days
        if days_before_due > 1 and not command.early_regular_payment_acknowledged:
            raise ServicingValidationError(
                "Regular repayment is more than one day before the installment due date. "
                "Confirm that the borrower is paying the full timely installment, including "
                "its full contractual interest; otherwise use repayment in advance."
            )
        waterfall = _allocate_universal_waterfall(
            amount_minor,
            interest_minor=remaining_interest,
            principal_minor=remaining_principal,
        )
        interest_applied = waterfall.interest_minor
        principal_applied = waterfall.principal_minor
        future_principal_applied = 0
        event_type = BorrowerRepaymentEventType.REGULAR_INSTALLMENT

    holdings = _active_holdings_for_loan(loan)
    total_holding_principal = sum(
        int(cast(Any, holding).current_principal_minor) for holding in holdings
    )
    principal_for_distribution = principal_applied + future_principal_applied
    if principal_for_distribution > total_holding_principal:
        raise ServicingValidationError(
            "Repayment exceeds outstanding loan principal after the current installment."
        )
    distribution_plan = _distribution_plan(
        holdings=holdings,
        principal_minor=principal_for_distribution,
        interest_minor=interest_applied,
        currency_code=currency.code,
    )
    event_id = uuid.uuid4()
    ledger = _ledger_services()
    try:
        ledger_result = ledger.declare_borrower_repayment_distribution(
            ledger.DeclareBorrowerRepaymentDistributionCommand(
                actor=command.actor,
                loan_id=str(loan_ref.id),
                borrower_id=str(loan_ref.borrower_id),
                amount_minor=amount_minor,
                currency=currency.code,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=command.payer_name,
                source_type="borrower_repayment_event",
                source_id=str(event_id),
                distribution_lines=[
                    ledger.InvestorBalanceCreditLineCommand(
                        investor_user_id=line.investor_user_id,
                        amount_minor=line.amount_minor,
                        principal_minor=line.principal_minor,
                        interest_minor=line.interest_minor,
                        holding_id=str(cast(Any, line.holding).id),
                        installment_id=str(cast(Any, installment).id),
                        metadata={
                            "current_principal_before_minor": (
                                line.current_principal_before_minor
                            ),
                            "current_principal_after_minor": line.current_principal_after_minor,
                        },
                    )
                    for line in distribution_plan
                ],
                payer_account_identifier=payer_account_identifier,
                bank_reference=command.bank_reference,
                payment_reference=command.payment_reference,
                evidence_reference=command.evidence_reference,
                admin_notes=command.admin_notes,
                idempotency_key=idempotency_key,
            )
        )
    except ledger.LedgerError as exc:
        raise ServicingValidationError(str(exc)) from exc

    received_at = _received_at_from_value_date(command.value_date)
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "installment_number": int(cast(Any, installment).installment_number),
        "future_principal_applied_minor": future_principal_applied,
        "repayment_in_advance": command.repayment_in_advance,
        "borrower_repayment_bank_date": (
            command.borrower_repayment_bank_date.isoformat()
            if command.borrower_repayment_bank_date is not None
            else ""
        ),
        "early_regular_payment_acknowledged": (
            command.early_regular_payment_acknowledged
        ),
        "payment_waterfall_version": PAYMENT_WATERFALL_VERSION,
        "payment_waterfall_order": list(PAYMENT_WATERFALL_ORDER),
        "scheduled_interest_due_minor": (
            advance_plan.scheduled_interest_due_minor if advance_plan is not None else 0
        ),
        "accrued_interest_minor": (
            advance_plan.accrued_interest_minor if advance_plan is not None else 0
        ),
        "interest_accrual_start_date": (
            advance_plan.interest_accrual_start_date.isoformat()
            if advance_plan is not None
            else ""
        ),
        "interest_accrual_end_date": (
            advance_plan.interest_accrual_end_date.isoformat()
            if advance_plan is not None
            else ""
        ),
        "accrued_interest_days": (
            advance_plan.accrued_interest_days if advance_plan is not None else 0
        ),
        "interest_paid_through_date": (
            advance_plan.interest_paid_through_date.isoformat()
            if advance_plan is not None and advance_plan.interest_paid_through_date is not None
            else cast(date, cast(Any, installment).due_date).isoformat()
        ),
        "overdue_interest_applied_minor": (
            advance_plan.overdue_interest_applied_minor if advance_plan is not None else 0
        ),
        "overdue_principal_applied_minor": (
            advance_plan.overdue_principal_applied_minor if advance_plan is not None else 0
        ),
        "overdue_remaining_minor": (
            advance_plan.overdue_remaining_minor if advance_plan is not None else 0
        ),
        "prepayment_minor": advance_plan.prepayment_minor if advance_plan is not None else 0,
        **(
            {"confirmed_repeat_of_bank_operation_ids": repeat_of_bank_operation_ids}
            if repeat_of_bank_operation_ids
            else {}
        ),
        "ledger_journal_entry_id": str(ledger_result.journal_entry.id),
        "bank_operation_id": str(ledger_result.bank_operation.id),
    }
    try:
        with transaction.atomic():
            repayment_event = BorrowerRepaymentEvent.objects.create(
                id=event_id,
                loan=loan,
                installment=installment,
                event_type=event_type,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                received_at=received_at,
                expected_due_minor=expected_due,
                interest_applied_minor=interest_applied,
                principal_applied_minor=principal_applied,
                future_principal_applied_minor=future_principal_applied,
                remaining_installment_interest_minor=max(
                    0, remaining_interest - interest_applied
                ),
                remaining_installment_principal_minor=remaining_principal - principal_applied,
                warning_acknowledged=(
                    command.repayment_in_advance
                    or command.early_regular_payment_acknowledged
                ),
                bank_operation=ledger_result.bank_operation,
                journal_entry=ledger_result.journal_entry,
                created_by_admin_id=command.actor.pk,
                notes=command.admin_notes.strip(),
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_repayment_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    distribution_lines: list[InvestorRepaymentDistributionLine] = []
    credits_by_index = {credit.line_index: credit for credit in ledger_result.balance_credits}
    for index, plan_line in enumerate(distribution_plan):
        credit = credits_by_index[index]
        _record_holding_principal_update(
            holding=plan_line.holding,
            actor=command.actor,
            repayment_event=repayment_event,
            principal_minor=plan_line.principal_minor,
            before_minor=plan_line.current_principal_before_minor,
            after_minor=plan_line.current_principal_after_minor,
        )
        distribution_lines.append(
            InvestorRepaymentDistributionLine.objects.create(
                repayment_event=repayment_event,
                holding=plan_line.holding,
                investor_user_id=plan_line.investor_user_id,
                currency=currency,
                balance_lot=credit.balance_lot,
                amount_minor=plan_line.amount_minor,
                principal_minor=plan_line.principal_minor,
                interest_minor=plan_line.interest_minor,
                fee_minor=0,
                current_principal_before_minor=plan_line.current_principal_before_minor,
                current_principal_after_minor=plan_line.current_principal_after_minor,
                metadata={"line_index": index},
            )
        )
    schedule_recalculation: dict[str, Any] = {}
    if advance_plan is not None:
        schedule_recalculation = _apply_advance_repayment_schedule(
            loan=loan,
            actor=command.actor,
            repayment_event=repayment_event,
            plan=advance_plan,
        )
    status_change = _refresh_loan_status_after_repayment(
        loan=loan,
        actor=command.actor,
        as_of_date=command.value_date,
        repayment_event_id=str(repayment_event.id),
        oldest_unpaid_before=(
            int(cast(Any, installment).installment_number),
            cast(date, cast(Any, installment).due_date),
        ),
    )
    listing_refreshes = _after_repayment_listing_refresh_and_emails(
        loan=loan,
        actor=command.actor,
        repayment_event=repayment_event,
        distribution_lines=distribution_lines,
        currency=currency,
        value_date=command.value_date,
    )

    event_metadata = {
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "installment_id": str(cast(Any, installment).id),
        "currency": currency.code,
        "amount_minor": amount_minor,
        "interest_applied_minor": interest_applied,
        "principal_applied_minor": principal_applied,
        "future_principal_applied_minor": future_principal_applied,
        "distribution_line_count": len(distribution_lines),
        "secondary_listing_refresh_count": len(listing_refreshes),
        "schedule_recalculation": schedule_recalculation,
        "loan_status_change": {
            "previous_status": status_change.previous_status,
            "new_status": status_change.new_status,
        }
        if status_change is not None
        else {},
    }
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="servicing.borrower_repayment_recorded",
            target_type="BorrowerRepaymentEvent",
            target_id=str(repayment_event.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerRepaymentRecorded",
            aggregate_type="BorrowerRepaymentEvent",
            aggregate_id=str(repayment_event.id),
            payload=event_metadata,
            idempotency_key=f"borrower-repayment:{repayment_event.id}:recorded",
        )
    )
    return RecordBorrowerRepaymentResult(
        repayment_event=repayment_event,
        distribution_lines=distribution_lines,
    )


@transaction.atomic
def record_loan_recovery_payment(
    command: RecordLoanRecoveryPaymentCommand,
) -> RecordLoanRecoveryPaymentResult:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    gross_recovered_minor = _validate_positive_minor_amount(
        command.gross_recovered_minor,
        "Gross recovered amount",
    )
    externally_deducted_costs_minor = _validate_nonnegative_minor_amount(
        command.externally_deducted_costs_minor,
        "Externally deducted recovery costs",
    )
    third_party_costs_from_received_minor = _validate_nonnegative_minor_amount(
        command.third_party_costs_from_received_minor,
        "Third-party recovery costs from received funds",
    )
    contractual_interest_due_minor = _validate_nonnegative_minor_amount(
        command.contractual_interest_due_minor,
        "Outstanding contractual interest",
    )
    default_interest_due_minor = _validate_nonnegative_minor_amount(
        command.default_interest_due_minor,
        "Outstanding default/penalty interest",
    )
    penalties_due_minor = _validate_nonnegative_minor_amount(
        command.penalties_due_minor,
        "Outstanding penalties",
    )
    if externally_deducted_costs_minor >= gross_recovered_minor:
        raise ServicingValidationError(
            "Externally deducted costs must be lower than the gross recovered amount."
        )
    net_received_minor = gross_recovered_minor - externally_deducted_costs_minor
    recovery_fee_base_minor = net_received_minor - third_party_costs_from_received_minor
    if recovery_fee_base_minor <= 0:
        raise ServicingValidationError(
            "Recovery fee/cost base must leave funds available after third-party costs."
        )
    # U33-DEC-12: Banxum charges investors no recovery fee. Real external costs are the
    # externally deducted and third-party costs above; the fee fields stay for history.
    if command.recovery_fee_applied or command.recovery_fee_bps != 0:
        raise ServicingValidationError(NO_RECOVERY_FEE_MESSAGE)
    recovery_fee_minor = 0
    net_available_for_distribution_minor = (
        net_received_minor - third_party_costs_from_received_minor - recovery_fee_minor
    )
    if net_available_for_distribution_minor <= 0:
        raise ServicingValidationError("Recovery payment leaves no amount to distribute.")
    request_fingerprint = _recovery_payment_fingerprint(
        command,
        gross_recovered_minor=gross_recovered_minor,
        externally_deducted_costs_minor=externally_deducted_costs_minor,
        net_received_minor=net_received_minor,
        third_party_costs_from_received_minor=third_party_costs_from_received_minor,
        recovery_fee_base_minor=recovery_fee_base_minor,
        recovery_fee_minor=recovery_fee_minor,
        net_available_for_distribution_minor=net_available_for_distribution_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_recovery_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    loan = _locked_loan(command.loan_id)
    existing_after_lock = _existing_recovery_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_lock is not None:
        return existing_after_lock
    loan_ref = cast(Any, loan)
    if str(getattr(loan_ref, "product_type", "direct")) != "direct":
        raise ServicingValidationError(
            "This is a Loan Originator loan. Record its recovery receipts through the Loan "
            "Originator servicing workflow (Manage > Record borrower repayment / schedule "
            "revision)."
        )
    if _is_engine_loan(loan):
        # Audit S5-5: a loan on the 18.6 engine is paid only through the engine (amount and
        # value date; the server works out expenses, penalties, interest and principal). The
        # amounts typed in this form would bypass the engine position.
        raise ServicingValidationError(
            "This loan uses the 18.6 interest engine. Record the receipt with 'Record payment' "
            "(amount and value date); the engine allocates it after the Default declaration."
        )
    if str(loan_ref.status) not in RECOVERY_ALLOWED_LOAN_STATUSES:
        raise ServicingValidationError(
            "Recovery payments can only be recorded for defaulted loans "
            "before final loss recognition."
        )
    # The bank movement is the net amount that reached the collection account.
    repeat_of_bank_operation_ids = _guard_duplicate_borrower_receipt(
        loan_id=str(loan_ref.id),
        currency=str(loan_ref.currency_id),
        amount_minor=net_received_minor,
        payer_account_identifier=command.payer_account_identifier,
        value_date=command.value_date,
        bank_reference=command.bank_reference,
        confirm_repeat_payment=command.confirm_repeat_payment,
    )
    currency = _enabled_currency(str(loan_ref.currency_id))
    # Recovered funds arrive in Garanta's collection account for the loan currency,
    # exactly like regular borrower repayments; the platform owns that setting.
    collection_account_identifier = _resolve_repayment_collection_account_identifier(
        currency=currency.code,
        supplied_identifier=command.collection_account_identifier,
    )
    holdings = _active_holdings_for_loan(loan)
    outstanding_principal_minor = sum(
        int(cast(Any, holding).current_principal_minor) for holding in holdings
    )
    penalty_due_minor = default_interest_due_minor + penalties_due_minor
    waterfall = _allocate_universal_waterfall(
        net_available_for_distribution_minor,
        penalty_minor=penalty_due_minor,
        interest_minor=contractual_interest_due_minor,
        principal_minor=outstanding_principal_minor,
    )
    principal_recovered_minor = waterfall.principal_minor
    contractual_interest_recovered_minor = waterfall.interest_minor
    if waterfall.penalty_minor and penalty_due_minor:
        default_interest_recovered_minor, penalties_recovered_minor = (
            allocation.amount_minor
            for allocation in allocate_by_weights(
                Money(waterfall.penalty_minor, currency.code),
                [default_interest_due_minor, penalties_due_minor],
            )
        )
    else:
        default_interest_recovered_minor = 0
        penalties_recovered_minor = 0
    other_costs_recovered_minor = 0
    for label, amount in [
        ("Gross recovered amount", gross_recovered_minor),
        ("Externally deducted recovery costs", externally_deducted_costs_minor),
        ("Net received amount", net_received_minor),
        ("Third-party recovery costs from received funds", third_party_costs_from_received_minor),
        ("Recovery fee base", recovery_fee_base_minor),
        ("Recovery fee amount", recovery_fee_minor),
        ("Net amount available for distribution", net_available_for_distribution_minor),
        ("Outstanding contractual interest", contractual_interest_due_minor),
        ("Outstanding default/penalty interest", default_interest_due_minor),
        ("Outstanding penalties", penalties_due_minor),
        ("Recovered principal", principal_recovered_minor),
        ("Recovered contractual interest", contractual_interest_recovered_minor),
        ("Recovered default interest", default_interest_recovered_minor),
        ("Recovered penalties", penalties_recovered_minor),
        ("Recovered other costs", other_costs_recovered_minor),
    ]:
        if amount > 0:
            _validate_money(amount, currency.code, label)
        else:
            _validate_nonnegative_minor_amount(amount, label)
    distribution_plan = _recovery_distribution_plan(
        holdings=holdings,
        principal_minor=principal_recovered_minor,
        contractual_interest_minor=contractual_interest_recovered_minor,
        default_interest_minor=default_interest_recovered_minor,
        penalties_minor=penalties_recovered_minor,
        other_costs_minor=other_costs_recovered_minor,
        currency_code=currency.code,
    )
    event_id = uuid.uuid4()
    ledger = _ledger_services()
    try:
        ledger_result = ledger.declare_recovery_distribution(
            ledger.DeclareRecoveryDistributionCommand(
                actor=command.actor,
                loan_id=str(loan_ref.id),
                borrower_id=str(loan_ref.borrower_id),
                net_received_minor=net_received_minor,
                recovery_fee_minor=recovery_fee_minor,
                third_party_costs_from_received_minor=third_party_costs_from_received_minor,
                currency=currency.code,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=command.payer_name,
                source_type="loan_recovery_event",
                source_id=str(event_id),
                distribution_lines=[
                    ledger.InvestorRecoveryCreditLineCommand(
                        investor_user_id=line.investor_user_id,
                        amount_minor=line.amount_minor,
                        principal_minor=line.principal_minor,
                        contractual_interest_minor=line.contractual_interest_minor,
                        default_interest_minor=line.default_interest_minor,
                        penalties_minor=line.penalties_minor,
                        other_costs_minor=line.other_costs_minor,
                        holding_id=str(cast(Any, line.holding).id),
                        metadata={
                            "current_principal_before_minor": (
                                line.current_principal_before_minor
                            ),
                            "current_principal_after_minor": line.current_principal_after_minor,
                        },
                    )
                    for line in distribution_plan
                ],
                payer_account_identifier=command.payer_account_identifier,
                bank_reference=command.bank_reference,
                payment_reference=command.payment_reference,
                evidence_reference=command.evidence_reference,
                admin_notes=command.notes,
                idempotency_key=idempotency_key,
            )
        )
    except ledger.LedgerError as exc:
        raise ServicingValidationError(str(exc)) from exc

    received_at = _received_at_from_value_date(command.value_date)
    recovery_waterfall_config = {
        "version": PAYMENT_WATERFALL_VERSION,
        "waterfall_order": list(PAYMENT_WATERFALL_ORDER),
        "allocation_method": "pro_rata_by_current_principal",
        "rounding": "currency_minor_unit_half_up_largest_remainder",
        "costs_applied_before_lender_distribution_minor": (
            externally_deducted_costs_minor
            + third_party_costs_from_received_minor
            + recovery_fee_minor
        ),
        "declared_obligations": {
            "default_interest_due_minor": default_interest_due_minor,
            "penalties_due_minor": penalties_due_minor,
            "contractual_interest_due_minor": contractual_interest_due_minor,
            "principal_outstanding_minor": outstanding_principal_minor,
        },
    }
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "ledger_journal_entry_id": str(ledger_result.journal_entry.id),
        "bank_operation_id": str(ledger_result.bank_operation.id),
        "distribution_line_count": len(distribution_plan),
        "fee_base_policy": "net_received_after_third_party_costs_from_received",
        "contractual_interest_due_minor": contractual_interest_due_minor,
        "default_interest_due_minor": default_interest_due_minor,
        "penalties_due_minor": penalties_due_minor,
        "outstanding_principal_before_recovery_minor": outstanding_principal_minor,
        "metadata": command.metadata or {},
        **(
            {"confirmed_repeat_of_bank_operation_ids": repeat_of_bank_operation_ids}
            if repeat_of_bank_operation_ids
            else {}
        ),
    }
    try:
        with transaction.atomic():
            recovery_event = LoanRecoveryEvent.objects.create(
                id=event_id,
                loan=loan,
                borrower_id=loan_ref.borrower_id,
                currency=currency,
                gross_recovered_minor=gross_recovered_minor,
                externally_deducted_costs_minor=externally_deducted_costs_minor,
                net_received_minor=net_received_minor,
                third_party_costs_from_received_minor=third_party_costs_from_received_minor,
                recovery_fee_applied=command.recovery_fee_applied,
                recovery_fee_bps=command.recovery_fee_bps,
                recovery_fee_base_minor=recovery_fee_base_minor,
                recovery_fee_minor=recovery_fee_minor,
                net_available_for_distribution_minor=net_available_for_distribution_minor,
                principal_recovered_minor=principal_recovered_minor,
                contractual_interest_recovered_minor=contractual_interest_recovered_minor,
                default_interest_recovered_minor=default_interest_recovered_minor,
                penalties_recovered_minor=penalties_recovered_minor,
                other_costs_recovered_minor=other_costs_recovered_minor,
                rounding_difference_minor=0,
                booking_date=command.booking_date,
                value_date=command.value_date,
                received_at=received_at,
                bank_operation=ledger_result.bank_operation,
                journal_entry=ledger_result.journal_entry,
                recovery_waterfall_config=recovery_waterfall_config,
                evidence_reference=command.evidence_reference.strip(),
                notes=command.notes.strip(),
                created_by_admin_id=command.actor.pk,
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_recovery_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    distribution_lines: list[InvestorRecoveryDistributionLine] = []
    credits_by_index = {credit.line_index: credit for credit in ledger_result.balance_credits}
    for index, plan_line in enumerate(distribution_plan):
        credit = credits_by_index[index]
        _record_recovery_holding_principal_update(
            holding=plan_line.holding,
            actor=command.actor,
            recovery_event=recovery_event,
            principal_minor=plan_line.principal_minor,
            before_minor=plan_line.current_principal_before_minor,
            after_minor=plan_line.current_principal_after_minor,
        )
        distribution_lines.append(
            InvestorRecoveryDistributionLine.objects.create(
                recovery_event=recovery_event,
                holding=plan_line.holding,
                investor_user_id=plan_line.investor_user_id,
                currency=currency,
                balance_lot=credit.balance_lot,
                amount_minor=plan_line.amount_minor,
                principal_minor=plan_line.principal_minor,
                contractual_interest_minor=plan_line.contractual_interest_minor,
                default_interest_minor=plan_line.default_interest_minor,
                penalties_minor=plan_line.penalties_minor,
                other_costs_minor=plan_line.other_costs_minor,
                current_principal_before_minor=plan_line.current_principal_before_minor,
                current_principal_after_minor=plan_line.current_principal_after_minor,
                metadata={"line_index": index},
            )
        )
    try:
        refresh_listings = (
            _secondary_market_services().refresh_open_secondary_market_listings_for_loan
        )
        listing_refreshes = refresh_listings(
            actor=command.actor,
            loan=loan,
            as_of_date=command.value_date,
            source_type="loan_recovery_event",
            source_id=str(recovery_event.id),
        )
    except ValueError as exc:
        raise ServicingValidationError(
            "Recovery could not safely refresh affected secondary-market listings."
        ) from exc
    for line in distribution_lines:
        _enqueue_investor_email(
            investor_user_id=str(line.investor_user_id),
            topic="email.recovery_distribution_credited",
            subject=f"{settings.PLATFORM_BRAND_NAME} recovery distribution credited",
            body_text=(
                f"Your {settings.PLATFORM_BRAND_NAME} balance has been credited with "
                f"{format_amount_minor(line.amount_minor, currency.code)} from a recovery payment "
                f"for loan {loan_ref.title}.\n\n"
                f"Default/penalty interest recovered: "
                f"{format_amount_minor(line.default_interest_minor, currency.code)}.\n"
                f"Other penalties recovered: "
                f"{format_amount_minor(line.penalties_minor, currency.code)}.\n"
                f"Contractual interest recovered: "
                f"{format_amount_minor(line.contractual_interest_minor, currency.code)}.\n"
                f"Principal recovered: "
                f"{format_amount_minor(line.principal_minor, currency.code)}.\n"
                f"Value date: {command.value_date.isoformat()}."
            ),
            template_key="servicing.recovery_distribution_credited.v1",
            idempotency_key=f"email:recovery-distribution:{recovery_event.id}:{line.investor_user_id}",
            metadata={
                "recovery_event_id": str(recovery_event.id),
                "loan_id": str(loan_ref.id),
                "holding_id": str(line.holding_id),
                "balance_lot_id": str(line.balance_lot_id),
                "currency": currency.code,
                "amount_minor": line.amount_minor,
                "principal_minor": line.principal_minor,
                "contractual_interest_minor": line.contractual_interest_minor,
                "default_interest_minor": line.default_interest_minor,
                "penalties_minor": line.penalties_minor,
                "other_costs_minor": line.other_costs_minor,
                "value_date": command.value_date.isoformat(),
            },
        )
    loan_event_model = _loan_event_model()
    loan_event_model.objects.create(
        loan=loan,
        event_type="recovery_recorded",
        actor_user_id=command.actor.pk,
        actor_account_type=str(getattr(command.actor, "account_type", "")),
        previous_status=str(loan_ref.status),
        new_status=str(loan_ref.status),
        note=command.notes.strip(),
        metadata={
            "recovery_event_id": str(recovery_event.id),
            "gross_recovered_minor": gross_recovered_minor,
            "net_received_minor": net_received_minor,
            "net_available_for_distribution_minor": net_available_for_distribution_minor,
            "recovery_fee_minor": recovery_fee_minor,
            "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
        },
    )
    event_metadata = {
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "currency": currency.code,
        "gross_recovered_minor": gross_recovered_minor,
        "externally_deducted_costs_minor": externally_deducted_costs_minor,
        "net_received_minor": net_received_minor,
        "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
        "recovery_fee_applied": command.recovery_fee_applied,
        "recovery_fee_bps": command.recovery_fee_bps,
        "recovery_fee_base_minor": recovery_fee_base_minor,
        "recovery_fee_minor": recovery_fee_minor,
        "net_available_for_distribution_minor": net_available_for_distribution_minor,
        "contractual_interest_due_minor": contractual_interest_due_minor,
        "default_interest_due_minor": default_interest_due_minor,
        "penalties_due_minor": penalties_due_minor,
        "outstanding_principal_before_recovery_minor": outstanding_principal_minor,
        "principal_recovered_minor": principal_recovered_minor,
        "contractual_interest_recovered_minor": contractual_interest_recovered_minor,
        "default_interest_recovered_minor": default_interest_recovered_minor,
        "penalties_recovered_minor": penalties_recovered_minor,
        "other_costs_recovered_minor": other_costs_recovered_minor,
        "distribution_line_count": len(distribution_lines),
        "secondary_listing_refresh_count": len(listing_refreshes),
        "journal_entry_id": str(ledger_result.journal_entry.id),
        "bank_operation_id": str(ledger_result.bank_operation.id),
    }
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="servicing.loan_recovery_recorded",
            target_type="LoanRecoveryEvent",
            target_id=str(recovery_event.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanRecoveryRecorded",
            aggregate_type="LoanRecoveryEvent",
            aggregate_id=str(recovery_event.id),
            payload=event_metadata,
            idempotency_key=f"loan-recovery:{recovery_event.id}:recorded",
        )
    )
    return RecordLoanRecoveryPaymentResult(
        recovery_event=recovery_event,
        distribution_lines=distribution_lines,
    )


@transaction.atomic
def scan_loan_servicing_statuses(
    command: ScanLoanServicingStatusesCommand,
) -> ScanLoanServicingStatusesResult:
    _require_admin_actor(command.actor)
    if command.as_of_date > business_date(now_utc()):
        raise ServicingValidationError(
            "Status scan cannot run for a future date. Use the QA clock to advance time."
        )
    loan_model = apps.get_model("loans", "Loan")
    loans = loan_model.objects.select_for_update().filter(
        status__in=STATUS_SCAN_LOAN_STATUSES,
        product_type="direct",
    )
    if command.loan_ids:
        loans = loans.filter(id__in=[str(loan_id) for loan_id in command.loan_ids])
    changes: list[LoanServicingStatusChange] = []
    from backend.apps.servicing import engine as engine_servicing

    for loan in loans.order_by("id"):
        if engine_servicing.is_engine_loan(cast(Model, loan)):
            # 18.6: Pending / Due / Late from the oldest unpaid installment; Default only when
            # declared; the admin is alerted when it can be declared.
            change = engine_servicing.refresh_engine_loan_status(
                cast(Model, loan),
                actor=command.actor,
                as_of=command.as_of_date,
                reason="servicing_status_scan",
            )
        else:
            new_status, days_past_due, outstanding, installment = (
                _first_outstanding_installment_status(
                    cast(Model, loan),
                    as_of_date=command.as_of_date,
                )
            )
            change = _record_loan_servicing_status_change(
                loan=cast(Model, loan),
                actor=command.actor,
                new_status=new_status,
                as_of_date=command.as_of_date,
                days_past_due=days_past_due,
                outstanding_minor=outstanding,
                triggering_installment=installment,
                reason="servicing_status_scan",
            )
            if new_status == LOAN_STATUS_LATE and default_can_be_declared(
                days_past_due, loan_status_thresholds(cast(Model, loan))
            ):
                _admin_ops_services().ensure_loan_default_review_task(
                    _admin_ops_services().EnsureLoanDefaultReviewTaskCommand(
                        actor=command.actor,
                        loan_id=str(cast(Any, loan).id),
                        loan_title=str(cast(Any, loan).title),
                        product_type=str(cast(Any, loan).product_type),
                        currency=str(cast(Any, loan).currency_id),
                        as_of_date=command.as_of_date,
                        days_past_due=days_past_due,
                        outstanding_minor=outstanding,
                        triggering_due_date=cast(Any, installment).due_date
                        if installment is not None
                        else None,
                        default_possible=True,
                    )
                )
        if change is not None:
            try:
                _secondary_market_services().refresh_open_secondary_market_listings_for_loan(
                    actor=command.actor,
                    loan=cast(Model, loan),
                    as_of_date=command.as_of_date,
                    source_type="servicing_status_scan",
                    source_id=(
                        f"{change.loan_id}:{change.new_status}:"
                        f"{command.as_of_date.isoformat()}"
                    ),
                )
            except ValueError as exc:
                raise ServicingValidationError(
                    "Loan status could not safely refresh affected secondary-market listings."
                ) from exc
            changes.append(change)
    return ScanLoanServicingStatusesResult(as_of_date=command.as_of_date, changes=changes)


@transaction.atomic
def add_loan_risk_note(command: AddLoanRiskNoteCommand) -> LoanRiskNote:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    visibility = _validate_visibility(command.visibility)
    note_type = _validate_note_type(command.note_type)
    title = command.title.strip()
    body = _clean_required(command.body, "Risk note body")
    evidence_reference = command.evidence_reference.strip()
    if visibility == LoanRiskNoteVisibility.PUBLIC and note_type in {
        LoanRiskNoteType.INTERNAL_NOTE,
        LoanRiskNoteType.DOCUMENT_NOTE,
    }:
        raise ServicingValidationError("Internal/document notes cannot be marked public.")
    if command.email_affected_investors and note_type in {
        LoanRiskNoteType.INTERNAL_NOTE,
        LoanRiskNoteType.DOCUMENT_NOTE,
    }:
        raise ServicingValidationError("Internal/document notes cannot be emailed to investors.")
    loan = _locked_loan(command.loan_id)
    loan_ref = cast(Any, loan)
    if visibility == LoanRiskNoteVisibility.PUBLIC and str(loan_ref.status) not in (
        PUBLIC_NOTE_LOAN_STATUSES
    ):
        raise ServicingValidationError("Public notes can only be added to active portfolio loans.")
    if command.email_affected_investors and str(loan_ref.status) not in (
        PUBLIC_NOTE_LOAN_STATUSES
    ):
        raise ServicingValidationError(
            "Investor update emails can only be sent for active portfolio loans."
        )
    email_recipient_ids: list[str] = []
    email_recipient_holding_ids: dict[str, str] = {}
    if command.email_affected_investors:
        email_recipient_holding_ids = _current_lender_holding_ids_for_loan(str(loan_ref.id))
        email_recipient_ids = list(email_recipient_holding_ids)
        if not email_recipient_ids:
            raise ServicingValidationError("This loan has no current lenders to email.")
    request_fingerprint = _risk_note_fingerprint(
        command,
        visibility=visibility,
        note_type=note_type,
        title=title,
        body=body,
        evidence_reference=evidence_reference,
        idempotency_key=idempotency_key,
    )
    existing = _existing_risk_note_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    # Loan Originator loans have no BANXUM borrower; their notes keep it empty.
    borrower_id = loan_ref.borrower_id
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(loan_ref.id),
        "borrower_id": str(borrower_id) if borrower_id else "",
        "product_type": str(getattr(loan_ref, "product_type", "direct")),
        "loan_status": str(loan_ref.status),
        **(command.metadata or {}),
    }
    if command.email_affected_investors:
        metadata["emailed_affected_investors"] = True
        metadata["email_recipient_count"] = len(email_recipient_ids)
    occurred_at = now_utc()
    try:
        with transaction.atomic():
            note = LoanRiskNote.objects.create(
                loan=loan,
                borrower_id=borrower_id,
                visibility=visibility,
                note_type=note_type,
                title=title,
                body=body,
                evidence_reference=evidence_reference,
                created_by_admin_id=command.actor.pk,
                occurred_at=occurred_at,
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_risk_note_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    actor_ref = actor_ref_for_user(command.actor)
    event_metadata = {
        "risk_note_id": str(note.id),
        "loan_id": str(loan_ref.id),
        "borrower_id": str(borrower_id) if borrower_id else "",
        "visibility": visibility,
        "note_type": note_type,
        "title": title,
        "evidence_reference": evidence_reference,
        "emailed_affected_investors": bool(command.email_affected_investors),
        "email_recipient_count": len(email_recipient_ids),
    }
    for investor_user_id in email_recipient_ids:
        _enqueue_investor_email(
            investor_user_id=investor_user_id,
            topic="email.loan_risk_note_published",
            subject=(
                f"{settings.PLATFORM_BRAND_NAME} update on {loan_ref.title}"
                + (f": {title}" if title else "")
            ),
            body_text=(
                f"There is an update on loan {loan_ref.title}, which is in your "
                f"{settings.PLATFORM_BRAND_NAME} portfolio.\n\n{body}"
            ),
            template_key="servicing.loan_risk_note_published.v1",
            idempotency_key=f"email:loan-risk-note:{note.id}:{investor_user_id}",
            metadata={
                "risk_note_id": str(note.id),
                "loan_id": str(loan_ref.id),
                "holding_id": email_recipient_holding_ids[investor_user_id],
                "note_type": note_type,
                "visibility": visibility,
            },
        )
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="servicing.loan_risk_note_added",
            target_type="LoanRiskNote",
            target_id=str(note.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanRiskNoteAdded",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=event_metadata,
            idempotency_key=f"loan-risk-note:{note.id}:added",
        )
    )
    return cast(LoanRiskNote, note)


@transaction.atomic
def record_loan_write_off(command: RecordLoanWriteOffCommand) -> LoanWriteOffEvent:
    """Record final default loss recognition and close remaining active holdings."""
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    principal_minor = _validate_nonnegative_minor_amount(
        command.written_off_principal_minor,
        "Written-off principal",
    )
    contractual_interest_minor = _validate_nonnegative_minor_amount(
        command.written_off_contractual_interest_minor,
        "Written-off contractual interest",
    )
    default_interest_minor = _validate_nonnegative_minor_amount(
        command.written_off_default_interest_minor,
        "Written-off default interest",
    )
    fees_minor = _validate_nonnegative_minor_amount(
        command.written_off_fees_minor,
        "Written-off fees",
    )
    penalties_minor = _validate_nonnegative_minor_amount(
        command.written_off_penalties_minor,
        "Written-off penalties",
    )
    total_minor = (
        principal_minor
        + contractual_interest_minor
        + default_interest_minor
        + fees_minor
        + penalties_minor
    )
    reason = _clean_required(command.reason, "Write-off reason")
    notes = command.notes.strip()
    evidence_reference = command.evidence_reference.strip()
    loan = _locked_loan(command.loan_id)
    loan_ref = cast(Any, loan)
    currency = _enabled_currency(str(loan_ref.currency_id))
    _validate_money(total_minor, currency.code, "Total written-off amount")
    request_fingerprint = _write_off_fingerprint(
        command,
        currency_code=currency.code,
        principal_minor=principal_minor,
        contractual_interest_minor=contractual_interest_minor,
        default_interest_minor=default_interest_minor,
        fees_minor=fees_minor,
        penalties_minor=penalties_minor,
        total_minor=total_minor,
        reason=reason,
        notes=notes,
        evidence_reference=evidence_reference,
        idempotency_key=idempotency_key,
    )
    existing = _existing_write_off_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    previous_status = str(loan_ref.status)
    if previous_status != LOAN_STATUS_DEFAULTED:
        raise ServicingValidationError("Only defaulted loans can be written off.")
    holdings = _active_holdings_for_loan(loan)
    loss_plan = _loss_recognition_plan(
        holdings=holdings,
        principal_loss_minor=principal_minor,
        contractual_interest_loss_minor=contractual_interest_minor,
        default_interest_loss_minor=default_interest_minor,
        fees_loss_minor=fees_minor,
        penalties_loss_minor=penalties_minor,
        currency_code=currency.code,
    )
    written_off_at = now_utc()
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "previous_loan_status": previous_status,
        "new_loan_status": LOAN_STATUS_WRITTEN_OFF,
        "loss_recognition_line_count": len(loss_plan),
        **(command.metadata or {}),
    }
    try:
        with transaction.atomic():
            write_off = LoanWriteOffEvent.objects.create(
                loan=loan,
                borrower_id=loan_ref.borrower_id,
                currency=currency,
                written_off_principal_minor=principal_minor,
                written_off_contractual_interest_minor=contractual_interest_minor,
                written_off_default_interest_minor=default_interest_minor,
                written_off_fees_minor=fees_minor,
                written_off_penalties_minor=penalties_minor,
                total_written_off_minor=total_minor,
                previous_loan_status=previous_status,
                new_loan_status=LOAN_STATUS_WRITTEN_OFF,
                reason=reason,
                notes=notes,
                evidence_reference=evidence_reference,
                written_off_at=written_off_at,
                created_by_admin_id=command.actor.pk,
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_write_off_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    loss_lines: list[InvestorLossRecognitionLine] = []
    for index, line in enumerate(loss_plan):
        _record_loss_holding_principal_update(
            holding=line.holding,
            actor=command.actor,
            write_off_event=write_off,
            principal_loss_minor=line.principal_loss_minor,
            before_minor=line.current_principal_before_minor,
            after_minor=line.current_principal_after_minor,
        )
        loss_lines.append(
            InvestorLossRecognitionLine.objects.create(
                write_off_event=write_off,
                holding=line.holding,
                investor_user_id=line.investor_user_id,
                currency=currency,
                principal_loss_minor=line.principal_loss_minor,
                contractual_interest_loss_minor=line.contractual_interest_loss_minor,
                default_interest_loss_minor=line.default_interest_loss_minor,
                fees_loss_minor=line.fees_loss_minor,
                penalties_loss_minor=line.penalties_loss_minor,
                total_loss_minor=line.total_loss_minor,
                current_principal_before_minor=line.current_principal_before_minor,
                current_principal_after_minor=line.current_principal_after_minor,
                metadata={"line_index": index},
            )
        )
    loan_ref.status = LOAN_STATUS_WRITTEN_OFF
    loan_ref.updated_by_admin_id = command.actor.pk
    loan.save(update_fields=["status", "updated_by_admin_id", "updated_at"])
    event_metadata = {
        "write_off_event_id": str(write_off.id),
        "loan_id": str(loan_ref.id),
        "borrower_id": str(loan_ref.borrower_id),
        "currency": currency.code,
        "written_off_principal_minor": principal_minor,
        "written_off_contractual_interest_minor": contractual_interest_minor,
        "written_off_default_interest_minor": default_interest_minor,
        "written_off_fees_minor": fees_minor,
        "written_off_penalties_minor": penalties_minor,
        "total_written_off_minor": total_minor,
        "previous_status": previous_status,
        "new_status": LOAN_STATUS_WRITTEN_OFF,
        "reason": reason,
        "evidence_reference": evidence_reference,
        "loss_recognition_line_count": len(loss_lines),
    }
    _loan_event_model().objects.create(
        loan=loan,
        event_type="write_off_recorded",
        actor_user_id=command.actor.pk,
        actor_account_type=str(getattr(command.actor, "account_type", "")),
        previous_status=previous_status,
        new_status=LOAN_STATUS_WRITTEN_OFF,
        note=reason,
        metadata=event_metadata,
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="servicing.loan_write_off_recorded",
            target_type="LoanWriteOffEvent",
            target_id=str(write_off.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanWriteOffRecorded",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=event_metadata,
            idempotency_key=f"loan:{loan_ref.id}:write-off:{write_off.id}",
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanLossRecognized",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=event_metadata,
            idempotency_key=f"loan:{loan_ref.id}:loss-recognized:{write_off.id}",
        )
    )
    # Audit S5-12: the write-off ends servicing; the cents kept for the investors are paid out.
    from backend.apps.servicing import engine as engine_servicing

    engine_servicing.settle_fractions_at_end_of_servicing(
        loan,
        actor=command.actor,
        value_date=business_date(now_utc()),
        source_type="loan_write_off_event",
        source_id=str(write_off.id),
        reason="final_write_off",
    )
    return cast(LoanWriteOffEvent, write_off)


# U33-DEC-09: thresholds can change until the loan is in default or closed; a defaulted
# loan keeps its status (the daily scan does not move it back).
THRESHOLD_CHANGE_BLOCKED_STATUSES = {
    LOAN_STATUS_DEFAULTED,
    LOAN_STATUS_REPAID,
    LOAN_STATUS_WRITTEN_OFF,
    "cancelled",
}
CONTRACT_TERMINATION_LOAN_STATUSES = {LOAN_STATUS_LATE, LOAN_STATUS_DEFAULTED}


def _thresholds_payload(thresholds: LoanStatusThresholds) -> dict[str, Any]:
    return {
        "late_days": thresholds.late_days,
        "default_days": thresholds.default_days,
        "source": thresholds.source,
    }


@transaction.atomic
def set_loan_status_thresholds(command: SetLoanStatusThresholdsCommand) -> Model:
    """Set or clear a loan's contract Late / Default days (U33-DEC-09).

    Both days together, or neither (the platform settings apply). For a direct loan that is
    active or late the status is checked again at once with the new days; other loans use
    them from their next status scan. Penalties and contract terms do not change.
    """
    _require_admin_actor(command.actor)
    reason = _clean_required(command.reason, "Reason")
    late_days = command.late_threshold_days
    default_days = command.default_threshold_days
    if (late_days is None) != (default_days is None):
        raise ServicingValidationError(
            "Enter both the Late day and the Default day, or leave both empty to use the "
            "platform values."
        )
    if late_days is not None and not valid_threshold_pair(late_days, default_days):
        raise ServicingValidationError(
            "The Late day must be from day 1 and before the Default day, and the Default day "
            "can be at most day 365."
        )
    loan = _locked_loan(command.loan_id)
    loan_ref = cast(Any, loan)
    status = str(loan_ref.status)
    if status in THRESHOLD_CHANGE_BLOCKED_STATUSES:
        raise ServicingValidationError(
            f"The status thresholds of a loan that is {status.replace('_', ' ')} cannot change."
        )
    previous = {
        "late_threshold_days": loan_ref.late_threshold_days,
        "default_threshold_days": loan_ref.default_threshold_days,
    }
    new = {"late_threshold_days": late_days, "default_threshold_days": default_days}
    if previous == new:
        return loan
    previous_effective = loan_status_thresholds(loan)
    loan_ref.late_threshold_days = late_days
    loan_ref.default_threshold_days = default_days
    loan_ref.updated_by_admin_id = command.actor.pk
    loan.save(
        update_fields=[
            "late_threshold_days",
            "default_threshold_days",
            "updated_by_admin_id",
            "updated_at",
        ]
    )
    effective = loan_status_thresholds(loan)
    metadata = {
        "decision": "U33-DEC-09",
        "previous": previous,
        "new": new,
        "previous_effective": _thresholds_payload(previous_effective),
        "effective": _thresholds_payload(effective),
    }
    _loan_event_model().objects.create(
        loan=loan,
        event_type="status_thresholds_changed",
        actor_user_id=command.actor.pk,
        actor_account_type=str(getattr(command.actor, "account_type", "")),
        note=reason,
        metadata=metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="servicing.loan_status_thresholds_changed",
            target_type="Loan",
            target_id=str(loan_ref.id),
            metadata={**metadata, "reason": reason},
        )
    )
    if status in STATUS_SCAN_LOAN_STATUSES and str(loan_ref.product_type) == "direct":
        scan_loan_servicing_statuses(
            ScanLoanServicingStatusesCommand(
                actor=command.actor,
                as_of_date=business_date(now_utc()),
                loan_ids=(str(loan_ref.id),),
            )
        )
        loan.refresh_from_db()
    return loan


@transaction.atomic
def record_loan_contract_termination(command: RecordLoanContractTerminationCommand) -> Model:
    """Record the termination of a late or defaulted loan's contract (U33-DEC-09).

    The status does not change: Default, termination and recovery are separate stages. The
    date is shown to the loan's investors. A termination is recorded once; sending the same
    date again changes nothing.
    """
    _require_admin_actor(command.actor)
    note = _clean_required(command.note, "Note")
    loan = _locked_loan(command.loan_id)
    loan_ref = cast(Any, loan)
    if loan_ref.contract_terminated_on is not None:
        if loan_ref.contract_terminated_on == command.terminated_on:
            return loan
        raise ServicingValidationError(
            "The contract termination is already recorded for "
            f"{loan_ref.contract_terminated_on.isoformat()}."
        )
    status = str(loan_ref.status)
    if status not in CONTRACT_TERMINATION_LOAN_STATUSES:
        raise ServicingValidationError(
            "A contract termination can be recorded only for a loan that is late or in default."
        )
    if command.terminated_on > business_date(now_utc()):
        raise ServicingValidationError("The termination date cannot be in the future.")
    if command.terminated_on < loan_ref.loan_start_date:
        raise ServicingValidationError(
            "The termination date cannot be before the start of the loan."
        )
    loan_ref.contract_terminated_on = command.terminated_on
    loan_ref.updated_by_admin_id = command.actor.pk
    loan.save(update_fields=["contract_terminated_on", "updated_by_admin_id", "updated_at"])
    metadata = {
        "decision": "U33-DEC-09",
        "terminated_on": command.terminated_on.isoformat(),
        "loan_status": status,
    }
    _loan_event_model().objects.create(
        loan=loan,
        event_type="contract_terminated",
        actor_user_id=command.actor.pk,
        actor_account_type=str(getattr(command.actor, "account_type", "")),
        note=note,
        metadata=metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="servicing.loan_contract_terminated",
            target_type="Loan",
            target_id=str(loan_ref.id),
            metadata={**metadata, "note": note},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanContractTerminated",
            aggregate_type="Loan",
            aggregate_id=str(loan_ref.id),
            payload=metadata,
            idempotency_key=f"loan:{loan_ref.id}:contract-terminated",
        )
    )
    return loan

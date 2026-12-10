# IP of Webby-Soft SRL.
# source-seal: SVAgQkVMT05HUyBUTyBXRUJCWS1TT0ZUIFNSTC4=
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from importlib import import_module
from time import time_ns as _wall_clock_ns
from typing import Any, cast

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.db.models import Model, Q, Sum

from backend.apps.ledger import notices as investor_notices
from backend.apps.ledger.models import (
    BalanceLotSourceType,
    BalanceLotStatus,
    BankOperation,
    BankOperationStatus,
    BankOperationType,
    InvestorBalanceLot,
    InvestorPayoutInstruction,
    InvestorPayoutInstructionStatus,
    InvestorWithdrawalRequest,
    InvestorWithdrawalRequestStatus,
    LedgerAccount,
    LedgerAccountType,
    LedgerDirection,
    LedgerJournalEntry,
    LedgerPosting,
    LedgerPostingSide,
    ReconciliationSnapshot,
)
from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    is_admin_actor,
    is_lender_actor,
    security_restriction_until,
    user_can_access_financial_features,
)
from backend.apps.platform_core.domain.funding import (
    BALANCE_COMPLIANCE_ALERT_DAY,
    BALANCE_HOLDING_LIMIT_DAYS,
    BalanceReturnSchedule,
    balance_is_overdue,
    balance_return_is_due,
    return_order_deadline,
)
from backend.apps.platform_core.domain.iban import IbanValidationError, normalize_and_validate_iban
from backend.apps.platform_core.domain.money import (
    Money,
    MoneyError,
    format_amount_minor,
    normalize_currency,
)
from backend.apps.platform_core.domain.time import (
    business_date,
    business_timezone,
    now_utc,
    to_business_time,
)
from backend.apps.platform_core.models import Currency, DomainEvent
from backend.apps.platform_core.selectors.settings import (
    balance_auto_return_after_days,
    balance_return_notice_days_before,
    get_collection_account,
    get_collection_account_identifier,
    platform_switch_enabled,
)
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.balance_schedule import BalanceScheduler
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    OutboxCommand,
    enqueue_outbox_message,
    record_domain_event,
)
from backend.apps.platform_core.services.investor_notices import masked_iban
from backend.apps.platform_core.services.sensitive_actions import (
    BANK_ACCOUNT_CHANGE_ACTION,
    WITHDRAWAL_ACTION,
    SensitiveActionPinError,
    SensitiveActionVerificationCommand,
    SensitiveActionVerificationError,
    verify_sensitive_action_code,
)
from backend.apps.platform_core.services.settlement_calendar import loan_closing_deadline


class LedgerError(ValueError):
    pass


class LedgerAuthorizationError(LedgerError):
    pass


class LedgerValidationError(LedgerError):
    pass


class LedgerDuplicateDepositError(LedgerValidationError):
    """A lender deposit repeats a bank movement that was already credited."""

    def __init__(self, message: str, *, duplicate_bank_operation_id: str) -> None:
        super().__init__(message)
        self.duplicate_bank_operation_id = duplicate_bank_operation_id


class LedgerConflictError(LedgerValidationError):
    """The request conflicts with the current state of the record (HTTP 409)."""

    def __init__(
        self,
        message: str,
        *,
        code: str,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


WITHDRAWAL_DEADLINE_DAYS = BALANCE_HOLDING_LIMIT_DAYS
# Reminder days and the automatic return day are platform settings (balance.reminder_days,
# balance.auto_return_after_days); see platform_core.selectors.settings.
# Oldest first by holding age. FX proceeds inherit their source deadline, so the
# deadline (not the FX time) is the lot's age; received time breaks ties.
BALANCE_LOT_CONSUMPTION_ORDER = ("withdrawal_deadline_at", "received_at", "created_at", "id")
MAX_IDEMPOTENCY_KEY_LENGTH = 160
REQUEST_FINGERPRINT_METADATA_KEY = "request_fingerprint"
# The real order of the journal entries. ``created_at`` is the platform clock, and a QA
# environment can pin that clock: every entry of one QA day then has the same instant. The
# wall-clock nanoseconds at posting follow the real order. They are a tie-break for displays
# (the "Available after" balance of the investor's transactions), never a business date.
POSTED_ORDER_METADATA_KEY = "posted_order_ns"
CANCELLATION_FINGERPRINT_METADATA_KEY = "cancellation_request_fingerprint"
CANCELLATION_IDEMPOTENCY_METADATA_KEY = "cancellation_idempotency_key"
INVESTMENT_RESERVATION_FINGERPRINT_METADATA_KEY = "investment_reservation_fingerprint"
INVESTMENT_RELEASE_FINGERPRINT_METADATA_KEY = "investment_release_fingerprint"
PRIMARY_LOAN_CLOSE_FINGERPRINT_METADATA_KEY = "primary_loan_close_fingerprint"
FX_EXCHANGE_FINGERPRINT_METADATA_KEY = "fx_exchange_fingerprint"
FX_EXTERNAL_SETTLEMENT_FINGERPRINT_METADATA_KEY = "fx_external_settlement_fingerprint"
SECONDARY_MARKET_PURCHASE_FINGERPRINT_METADATA_KEY = "secondary_market_purchase_fingerprint"
ORIGINATOR_CLAIM_PURCHASE_FINGERPRINT_METADATA_KEY = "originator_claim_purchase_fingerprint"
ORIGINATOR_SUBSCRIPTION_ACTIVATION_FINGERPRINT_METADATA_KEY = (
    "originator_subscription_activation_fingerprint"
)


def _fx_enabled() -> bool:
    """Currency exchange switch (fx.enabled, owner decision 2026-10-16): texts follow it."""
    return platform_switch_enabled("fx.enabled")


def _invest_or_exchange() -> str:
    return "invest or exchange" if _fx_enabled() else "invest"


def _investor_email_for_user_id(investor_user_id: str) -> str:
    user_model = get_user_model()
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
class PostingCommand:
    account: LedgerAccount
    side: str
    amount_minor: int
    memo: str = ""


@dataclass(frozen=True, slots=True)
class PostJournalEntryCommand:
    actor: Model
    event_type: str
    direction: str
    currency: str
    gross_amount_minor: int
    net_amount_minor: int
    booking_date: date
    value_date: date
    effective_at: datetime
    received_at: datetime
    source_type: str
    source_id: str
    idempotency_key: str
    postings: list[PostingCommand]
    lender_user_id: str | None = None
    borrower_id: str | None = None
    loan_id: str | None = None
    bank_operation: BankOperation | None = None
    bank_reference: str = ""
    evidence_reference: str = ""
    tax_metadata: dict[str, Any] | None = None
    metadata: dict[str, Any] | None = None
    reversal_of: LedgerJournalEntry | None = None


@dataclass(frozen=True, slots=True)
class DeclareLenderDepositCommand:
    actor: Model
    investor_user_id: str
    amount_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    payer_account_identifier: str
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    idempotency_key: str = ""
    # Explicit admin confirmation that the investor really sent a second transfer
    # identical to one already credited (same bank-movement key, see
    # _matching_lender_deposits). Without it such a deposit is rejected.
    confirm_repeat_deposit: bool = False
    # U33-DEC-05, audit S3-1: a deposit never verifies its paying account. The one way is
    # "verify from deposit" (``return_failures.verify_payout_account_from_deposit``): both
    # checks against the name from the identity check, with evidence.


@dataclass(frozen=True, slots=True)
class LenderDepositResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry
    balance_lot: InvestorBalanceLot
    payout_instruction: InvestorPayoutInstruction | None = None


@dataclass(frozen=True, slots=True)
class RegisterInvestorPayoutInstructionCommand:
    """Admin verification of an investor's pending payout-IBAN request, found by IBAN."""

    actor: Model
    investor_user_id: str
    currency: str
    destination_iban: str
    destination_account_name: str
    is_verified_usable: bool = True
    notes: str = ""
    metadata: dict[str, Any] | None = None
    evidence_reference: str = ""
    other_investor_override_reason: str = ""


@dataclass(frozen=True, slots=True)
class VerifyInvestorPayoutInstructionCommand:
    actor: Model
    instruction_id: str
    evidence_reference: str
    notes: str = ""
    other_investor_override_reason: str = ""
    # Optional: the account holder name confirmed by the evidence. Blank keeps the
    # name the investor entered.
    destination_account_name: str = ""


@dataclass(frozen=True, slots=True)
class RevokeInvestorPayoutInstructionCommand:
    actor: Model
    instruction_id: str
    reason: str


@dataclass(frozen=True, slots=True)
class RevokeInvestorPayoutInstructionResult:
    instruction: InvestorPayoutInstruction
    action: str
    flagged_withdrawal_request_ids: list[str]


@dataclass(frozen=True, slots=True)
class RegisterInvestorSelfServicePayoutInstructionCommand:
    actor: Model
    currency: str
    destination_iban: str
    destination_account_name: str
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    notes: str = ""
    ip_address: str | None = None
    user_agent: str = ""
    # 18.3: the bank name the investor types for an IBAN outside CH and LI (optional).
    bank_name: str = ""


@dataclass(frozen=True, slots=True)
class SetInvestorDefaultReturnAccountCommand:
    """U33-DEC-05: the investor picks the verified account money goes back to (PIN)."""

    actor: Model
    instruction_id: str
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class RequestInvestorWithdrawalCommand:
    actor: Model
    amount_minor: int
    currency: str
    destination_iban: str
    sensitive_action_code_id: str = ""
    sensitive_action_code: str = ""
    pin: str = dataclass_field(default="", repr=False)
    destination_account_name: str = ""
    notes: str = ""
    idempotency_key: str = ""
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class FinalizeInvestorWithdrawalCommand:
    actor: Model
    withdrawal_request_id: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    admin_notes: str = ""
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class FinalizeBorrowerDisbursementCommand:
    actor: Model
    loan_id: str
    borrower_id: str
    amount_minor: int
    fee_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payee_name: str
    payee_account_identifier: str
    override_note: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    admin_notes: str = ""
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class InvestorBalanceCreditLineCommand:
    investor_user_id: str
    amount_minor: int
    principal_minor: int = 0
    interest_minor: int = 0
    fee_minor: int = 0
    holding_id: str = ""
    installment_id: str = ""
    metadata: dict[str, Any] | None = None
    # 18.6: the investor's part of penalty X.
    penalty_minor: int = 0


@dataclass(frozen=True, slots=True)
class InvestorRecoveryCreditLineCommand:
    investor_user_id: str
    amount_minor: int
    principal_minor: int = 0
    contractual_interest_minor: int = 0
    default_interest_minor: int = 0
    penalties_minor: int = 0
    other_costs_minor: int = 0
    holding_id: str = ""
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class DeclareBorrowerRepaymentDistributionCommand:
    actor: Model
    loan_id: str
    borrower_id: str
    amount_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    source_type: str
    source_id: str
    distribution_lines: list[InvestorBalanceCreditLineCommand]
    payer_account_identifier: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    admin_notes: str = ""
    idempotency_key: str = ""
    # 18.6 engine loans: recovery expenses repaid and Garanta's part of penalty X (credited to
    # Garanta), cents kept back for the investors (F13 B) and earlier cents now paid out.
    garanta_minor: int = 0
    fractions_withheld_minor: int = 0
    fractions_released_minor: int = 0
    # Audit step 5 (D7): the part of ``garanta_minor`` that is Garanta's share of penalty X (the
    # rest are recovery expenses repaid by the borrower).
    garanta_penalty_minor: int = 0


@dataclass(frozen=True, slots=True)
class DeclareRecoveryDistributionCommand:
    actor: Model
    loan_id: str
    borrower_id: str
    net_received_minor: int
    recovery_fee_minor: int
    third_party_costs_from_received_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    source_type: str
    source_id: str
    distribution_lines: list[InvestorRecoveryCreditLineCommand]
    payer_account_identifier: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    admin_notes: str = ""
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class OriginatorRepaymentCreditLineCommand:
    investor_user_id: str
    holding_id: str
    amount_minor: int
    principal_minor: int
    interest_minor: int
    penalty_minor: int
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class DeclareOriginatorBorrowerRepaymentLedgerCommand:
    actor: Model
    repayment_id: str
    loan_id: str
    originator_id: str
    amount_minor: int
    originator_payable_minor: int
    platform_costs_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payer_name: str
    source_type: str
    source_id: str
    distribution_lines: list[OriginatorRepaymentCreditLineCommand]
    payer_account_identifier: str = ""
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    idempotency_key: str = ""
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class CancelInvestorWithdrawalCommand:
    actor: Model
    withdrawal_request_id: str
    reason: str
    idempotency_key: str = ""


@dataclass(frozen=True, slots=True)
class InvestorWithdrawalFinalizeResult:
    withdrawal_request: InvestorWithdrawalRequest
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class BorrowerDisbursementFinalizeResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class InvestorBalanceCreditResult:
    line_index: int
    investor_user_id: str
    amount_minor: int
    balance_lot: InvestorBalanceLot


@dataclass(frozen=True, slots=True)
class BorrowerRepaymentDistributionResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry
    balance_credits: list[InvestorBalanceCreditResult]


@dataclass(frozen=True, slots=True)
class RecoveryDistributionResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry
    balance_credits: list[InvestorBalanceCreditResult]


@dataclass(frozen=True, slots=True)
class OriginatorBorrowerRepaymentLedgerResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry
    balance_credits: list[InvestorBalanceCreditResult]


@dataclass(frozen=True, slots=True)
class InvestorWithdrawalCancelResult:
    withdrawal_request: InvestorWithdrawalRequest
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class BalanceAgeingReminderDue:
    lot_id: str
    investor_user_id: str
    currency: str
    amount_minor: int
    day: int
    withdrawal_deadline_at: datetime
    kind: str = ""
    return_date: date | None = None
    days_before_return: int | None = None


@dataclass(frozen=True, slots=True)
class BalanceAgeingPenaltyModeTransition:
    lot_id: str
    investor_user_id: str
    currency: str
    amount_minor: int
    days_overdue: int


@dataclass(frozen=True, slots=True)
class BalancePenaltyCharge:
    lot_id: str
    investor_user_id: str
    currency: str
    charge_date: date
    amount_minor: int
    penalty_bps_per_day: int
    penalty_basis_minor: int
    available_before_minor: int
    available_after_minor: int
    penalized_before_minor: int
    penalized_after_minor: int
    journal_entry_id: str


@dataclass(frozen=True, slots=True)
class BalanceAgeingForcedWithdrawalCandidate:
    investor_user_id: str
    currency: str
    amount_minor: int
    lot_ids: list[str]
    payout_instruction_id: str
    # deposit_proven or admin_verified (see _forced_return_payout_instruction).
    destination_rule: str = ""


@dataclass(frozen=True, slots=True)
class BalanceAgeingScanResult:
    as_of: datetime
    reminders_due: list[BalanceAgeingReminderDue]
    forced_withdrawal_candidates: list[BalanceAgeingForcedWithdrawalCandidate]
    forced_withdrawal_requests: list[InvestorWithdrawalRequest]
    penalty_mode_transitions: list[BalanceAgeingPenaltyModeTransition]
    penalty_charges: list[BalancePenaltyCharge]
    skipped_lot_ids: list[str]
    # 18.4: compliance alerts opened by this scan, and failed returns notified today.
    compliance_alerts: list[str] = dataclass_field(default_factory=list)
    return_failure_notices: list[str] = dataclass_field(default_factory=list)


@dataclass(frozen=True, slots=True)
class RunBalanceAgeingScanCommand:
    actor: Model
    as_of: datetime | None = None
    currency: str | None = None
    dry_run: bool = False


@dataclass(frozen=True, slots=True)
class BalanceSummary:
    investor_user_id: str
    currency: str
    total_available_minor: int
    investable_minor: int
    withdraw_only_minor: int
    overdue_minor: int
    frozen_minor: int
    penalty_mode_minor: int


@dataclass(frozen=True, slots=True)
class BalanceConsumptionPlanLine:
    lot_id: str
    amount_minor: int
    investment_deadline_at: datetime
    withdrawal_deadline_at: datetime


@dataclass(frozen=True, slots=True)
class ReserveInvestmentBalanceCommand:
    actor: Model
    investor_user_id: str
    loan_id: str
    amount_minor: int
    currency: str
    loan_funding_deadline: date
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None
    # F01 (18.4): a direct loan pays the borrower after the close; each lot must leave the
    # payout margin before its day 56. Loan Originator rounds keep the general rule.
    direct_loan: bool = False


@dataclass(frozen=True, slots=True)
class InvestmentBalanceReservationResult:
    journal_entry: LedgerJournalEntry
    lot_allocations: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class ReleaseInvestmentBalanceReservationCommand:
    actor: Model
    investor_user_id: str
    loan_id: str
    amount_minor: int
    currency: str
    source_type: str
    source_id: str
    reservation_journal_entry_id: str
    lot_allocations: list[dict[str, Any]]
    reason: str
    idempotency_key: str
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class InvestmentBalanceReleaseResult:
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class ClosePrimaryLoanFundingCommand:
    actor: Model
    loan_id: str
    borrower_id: str
    accepted_principal_minor: int
    borrower_success_fee_bps: int
    currency: str
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class ExecuteInvestorFxExchangeLedgerCommand:
    actor: Model
    investor_user_id: str
    source_currency: str
    target_currency: str
    source_amount_minor: int
    gross_target_amount_minor: int
    target_amount_minor: int
    fee_minor: int
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class SettleSecondaryMarketPurchaseLedgerCommand:
    actor: Model
    purchase_id: str
    listing_id: str
    loan_id: str
    buyer_user_id: str
    seller_user_id: str
    currency: str
    current_principal_minor: int
    transfer_price_minor: int
    accrued_interest_minor: int
    maker_fee_minor: int
    taker_fee_minor: int
    seller_net_proceeds_minor: int
    buyer_total_cost_minor: int
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class SettleOriginatorClaimPurchaseLedgerCommand:
    actor: Model
    purchase_id: str
    loan_id: str
    originator_id: str
    investor_user_id: str
    currency: str
    cash_consideration_minor: int
    assigned_principal_minor: int
    platform_fee_minor: int
    originator_payable_minor: int
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None
    metadata: dict[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class ActivateOriginatorSubscriptionLedgerCommand:
    actor: Model
    activation_id: str
    loan_id: str
    originator_id: str
    currency: str
    assigned_principal_minor: int
    source_type: str
    source_id: str
    idempotency_key: str
    as_of: datetime | None = None
    metadata: dict[str, Any] | None = None
    # 18.7: the accrued interest of the bought rights, paid to the Loan Originator with the
    # principal (0 for offers priced at par).
    accrued_interest_minor: int = 0


@dataclass(frozen=True, slots=True)
class FinalizeOriginatorSettlementLedgerCommand:
    actor: Model
    settlement_id: str
    originator_id: str
    amount_minor: int
    purchase_amount_minor: int
    servicing_amount_minor: int
    currency: str
    booking_date: date
    value_date: date
    collection_account_identifier: str
    payee_name: str
    payee_account_identifier: str
    purchase_ids: list[str]
    repayment_ids: list[str]
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    idempotency_key: str = ""
    as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class DeclareFxExternalSettlementLedgerCommand:
    actor: Model
    settlement_id: str
    sold_currency: str
    bought_currency: str
    sold_amount_minor: int
    bought_amount_minor: int
    booking_date: date
    value_date: date
    # The sold-currency collection account (and the bought side when the field below
    # is blank).
    collection_account_identifier: str
    bank_reference: str = ""
    payment_reference: str = ""
    evidence_reference: str = ""
    notes: str = ""
    idempotency_key: str = ""
    as_of: datetime | None = None
    metadata: dict[str, Any] | None = None
    bought_collection_account_identifier: str = ""


@dataclass(frozen=True, slots=True)
class ClosePrimaryLoanFundingResult:
    journal_entry: LedgerJournalEntry
    borrower_success_fee_minor: int
    borrower_disbursement_payable_minor: int


@dataclass(frozen=True, slots=True)
class InvestorFxExchangeLedgerResult:
    source_journal_entry: LedgerJournalEntry
    target_journal_entry: LedgerJournalEntry
    target_balance_lot: InvestorBalanceLot
    source_lot_allocations: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class FxExternalSettlementLedgerResult:
    sold_bank_operation: BankOperation
    bought_bank_operation: BankOperation
    sold_journal_entry: LedgerJournalEntry
    bought_journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class SecondaryMarketPurchaseLedgerResult:
    journal_entry: LedgerJournalEntry
    seller_balance_lot: InvestorBalanceLot
    buyer_lot_allocations: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class OriginatorClaimPurchaseLedgerResult:
    journal_entry: LedgerJournalEntry
    investor_lot_allocations: list[dict[str, Any]]


@dataclass(frozen=True, slots=True)
class OriginatorSubscriptionActivationLedgerResult:
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class OriginatorSettlementLedgerResult:
    bank_operation: BankOperation
    journal_entry: LedgerJournalEntry


@dataclass(frozen=True, slots=True)
class InvestorBalanceIntegrityBreak:
    investor_user_id: str
    currency: str
    lot_available_minor: int
    liability_posting_minor: int
    difference_minor: int


@dataclass(frozen=True, slots=True)
class CreateReconciliationSnapshotCommand:
    actor: Model
    currency: str
    as_of_date: date
    bank_stated_balance_minor: int
    pending_exception_balance_minor: int = 0
    notes: str = ""
    metadata: dict[str, Any] | None = None


def _require_admin_actor(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise LedgerAuthorizationError("Only an active admin can manage ledger operations.")


def _locked_funded_loan_for_disbursement(
    *,
    loan_id: str,
    borrower_id: str,
    currency_code: str,
) -> Model:
    loan_model = apps.get_model("loans", "Loan")
    loan = cast(
        Model | None,
        loan_model.objects.select_for_update(of=("self",))
        .select_related("borrower")
        .filter(id=loan_id)
        .first(),
    )
    if loan is None:
        raise LedgerValidationError("Loan does not exist.")
    if str(getattr(loan, "product_type", "direct")) != "direct":
        raise LedgerValidationError(
            "Loan Originator subscriptions do not use the direct-borrower disbursement workflow."
        )
    loan_status = str(getattr(loan, "status", ""))
    if loan_status in {"active", "late", "defaulted", "repaid", "written_off"}:
        raise LedgerValidationError("Loan has already been disbursed to the borrower.")
    if loan_status != "funded":
        raise LedgerValidationError("Loan must be funded before borrower disbursement.")
    if str(getattr(loan, "currency_id", "")) != currency_code:
        raise LedgerValidationError("Loan currency must match borrower disbursement currency.")
    loan_borrower_id = str(getattr(loan, "borrower_id", ""))
    if str(borrower_id) != loan_borrower_id:
        raise LedgerValidationError("Borrower does not match loan.")
    loan_ref = cast(Any, loan)
    borrower = cast(Model, loan_ref.borrower)
    if not bool(getattr(borrower, "can_transact", False)):
        raise LedgerValidationError("Borrower KYB must be approved and free of compliance hold.")
    return loan


def _activate_loan_after_disbursement(
    *,
    loan: Model,
    actor: Model,
    bank_operation: BankOperation,
    journal_entry: LedgerJournalEntry,
) -> None:
    """Move a funding-closed loan into servicing after cash actually leaves BANXUM."""
    loan_ref = cast(Any, loan)
    previous_status = str(loan_ref.status)
    if previous_status in {"active", "late", "defaulted", "repaid", "written_off"}:
        return
    if previous_status != "funded":
        raise LedgerValidationError(
            "Loan must be funded before borrower disbursement can activate servicing."
        )
    loan_ref.status = "active"
    loan_ref.updated_by_admin_id = actor.pk
    loan.save(update_fields=["status", "updated_by_admin_id", "updated_at"])
    # 18.6 (F10): the schedule of a new direct loan is calculated again from the real payout day
    # (the disbursement's value date); earlier loans keep theirs.
    import_module("backend.apps.loans.services").confirm_engine_schedule_at_payout(
        loan_id=str(loan_ref.id),
        payout_date=bank_operation.value_date,
        actor=actor,
    )
    loan_event_model = apps.get_model("loans", "LoanEvent")
    loan_event_model.objects.create(
        loan=loan,
        event_type="disbursed",
        actor_user_id=actor.pk,
        actor_account_type=str(getattr(actor, "account_type", "")),
        previous_status=previous_status,
        new_status="active",
        note="Borrower disbursement finalized; loan servicing is now active.",
        metadata={
            "bank_operation_id": str(bank_operation.id),
            "journal_entry_id": str(journal_entry.id),
        },
    )


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise LedgerValidationError(f"{label} is required.")
    return cleaned


def _clean_idempotency_key(value: str) -> str:
    key = _clean_required(value, "Idempotency key")
    if len(key) > MAX_IDEMPOTENCY_KEY_LENGTH:
        raise LedgerValidationError(
            f"Idempotency key cannot exceed {MAX_IDEMPOTENCY_KEY_LENGTH} characters."
        )
    return key


def _clean_iban(value: str) -> str:
    try:
        return normalize_and_validate_iban(value)
    except IbanValidationError as exc:
        raise LedgerValidationError(f"IBAN is not valid: {exc}") from exc


def collection_account_key(value: str) -> str:
    """Comparison key of a collection-account identifier: letters and digits, upper case.

    "Garanta CHF", "garanta_chf" and "Garanta-CHF" are the same account.
    """
    return "".join(character for character in value.upper() if character.isalnum())


def _canonical_collection_account_identifier(*, currency_code: str, identifier: str) -> str:
    """Map any spelling of the configured account (its name, IBAN or QR-IBAN) to its name."""
    cleaned = identifier.strip()
    account = get_collection_account(currency_code)
    configured = account["collection_account_identifier"]
    if not cleaned or not configured:
        return cleaned
    aliases = {
        collection_account_key(alias)
        for alias in (configured, account["iban"], account["qr_iban"])
        if alias
    }
    return configured if collection_account_key(cleaned) in aliases else cleaned


def _resolve_collection_account_identifier(*, currency_code: str, supplied_identifier: str) -> str:
    """Use the supplied account (in its configured spelling) or the configured default."""
    if supplied_identifier.strip():
        return _canonical_collection_account_identifier(
            currency_code=currency_code,
            identifier=supplied_identifier,
        )
    configured = get_collection_account_identifier(currency_code)
    if not configured:
        raise LedgerValidationError(
            f"The {currency_code} collection account is not configured. "
            "Enter the collection account."
        )
    return configured


def _derived_idempotency_key(namespace: str, source_key: str) -> str:
    key = f"{namespace}:{source_key}"
    if len(key) <= MAX_IDEMPOTENCY_KEY_LENGTH:
        return key
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"{namespace}:{digest}"


def _enabled_currency(currency_code: str) -> Currency:
    try:
        code = normalize_currency(currency_code)
    except MoneyError as exc:
        raise LedgerValidationError(str(exc)) from exc
    currency = Currency.objects.filter(code=code, is_enabled=True).first()
    if currency is None:
        raise LedgerValidationError(f"Currency is not enabled: {code}")
    return currency


def _validate_money(amount_minor: int, currency_code: str, label: str) -> int:
    try:
        Money(amount_minor, currency_code)
    except MoneyError as exc:
        raise LedgerValidationError(str(exc)) from exc
    if amount_minor <= 0:
        raise LedgerValidationError(f"{label} must be positive.")
    return amount_minor


def _validate_nonnegative_money(amount_minor: int, currency_code: str, label: str) -> int:
    try:
        Money(amount_minor, currency_code)
    except MoneyError as exc:
        raise LedgerValidationError(str(exc)) from exc
    if amount_minor < 0:
        raise LedgerValidationError(f"{label} cannot be negative.")
    return amount_minor


def _stable_json_fingerprint(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _metadata_without_reserved(metadata: dict[str, Any] | None) -> dict[str, Any]:
    cleaned = dict(metadata or {})
    cleaned.pop(REQUEST_FINGERPRINT_METADATA_KEY, None)
    cleaned.pop(POSTED_ORDER_METADATA_KEY, None)
    return cleaned


def _assert_fingerprint_matches(
    *,
    stored_metadata: dict[str, Any],
    expected_fingerprint: str | None,
) -> None:
    if expected_fingerprint is None:
        return
    stored_fingerprint = stored_metadata.get(REQUEST_FINGERPRINT_METADATA_KEY)
    if stored_fingerprint is None:
        return
    if stored_fingerprint != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")


def _ledger_direction(value: str) -> LedgerDirection:
    try:
        return LedgerDirection(value)
    except ValueError as exc:
        raise LedgerValidationError(f"Invalid ledger direction: {value}") from exc


def _posting_side(value: str) -> LedgerPostingSide:
    try:
        return LedgerPostingSide(value)
    except ValueError as exc:
        raise LedgerValidationError(f"Invalid posting side: {value}") from exc


def _bank_operation_type(value: str) -> BankOperationType:
    try:
        return BankOperationType(value)
    except ValueError as exc:
        raise LedgerValidationError(f"Invalid bank operation type: {value}") from exc


def _account_code(
    *,
    account_type: str,
    currency_code: str,
    owner_type: str = "",
    owner_id: str = "",
) -> str:
    owner_part = f":{owner_type}:{owner_id}" if owner_type and owner_id else ""
    return f"{account_type}:{currency_code}{owner_part}"


def get_or_create_ledger_account(
    *,
    account_type: str,
    currency: Currency,
    owner_type: str = "",
    owner_id: str = "",
    name: str = "",
) -> LedgerAccount:
    try:
        parsed_type = LedgerAccountType(account_type)
    except ValueError as exc:
        raise LedgerValidationError(f"Invalid ledger account type: {account_type}") from exc
    code = _account_code(
        account_type=parsed_type,
        currency_code=currency.code,
        owner_type=owner_type,
        owner_id=owner_id,
    )
    account, _ = LedgerAccount.objects.get_or_create(
        code=code,
        defaults={
            "name": name or code.replace(":", " "),
            "account_type": parsed_type,
            "currency": currency,
            "owner_type": owner_type,
            "owner_id": owner_id,
        },
    )
    return account


def _investor_for_id(investor_user_id: str) -> Model:
    user_model = get_user_model()
    investor = cast(Model | None, user_model.objects.filter(id=investor_user_id).first())
    if investor is None:
        raise LedgerValidationError("Investor account does not exist.")
    if not is_lender_actor(investor):
        raise LedgerValidationError("Investor account must be an active lender account.")
    return investor


def _lender_account_for_id(investor_user_id: str) -> Model:
    user_model = get_user_model()
    investor = cast(Model | None, user_model.objects.filter(id=investor_user_id).first())
    if investor is None:
        raise LedgerValidationError("Investor account does not exist.")
    account_type = str(getattr(investor, "account_type", ""))
    if account_type not in {"natural_person_lender", "legal_entity_lender_representative"}:
        raise LedgerValidationError("Account must be a lender account.")
    return investor


def _received_at_from_value_date(value_date: date) -> datetime:
    return datetime.combine(value_date, time.min, tzinfo=business_timezone())


def _validate_bank_dates_not_in_future(*, booking_date: date, value_date: date) -> None:
    # Bank movements are recorded after they happen. Past value dates stay allowed.
    today = business_date(now_utc())
    for label, value in (("Value date", value_date), ("Booking date", booking_date)):
        if value > today:
            raise LedgerValidationError(
                f"{label} cannot be in the future: {value.isoformat()} is after today "
                f"({today.isoformat()}, Europe/Zurich)."
            )


def _lot_deadlines(received_at: datetime) -> tuple[datetime, datetime]:
    business_received_at = to_business_time(received_at)
    withdrawal_deadline_at = business_received_at + timedelta(days=WITHDRAWAL_DEADLINE_DAYS)
    # Retain the legacy field for API/history compatibility; eligibility is per loan.
    return withdrawal_deadline_at, withdrawal_deadline_at


def _validate_lot_conservation_values(
    *,
    original_amount_minor: int,
    available_amount_minor: int,
    invested_amount_minor: int = 0,
    converted_amount_minor: int = 0,
    withdrawn_amount_minor: int = 0,
    penalized_amount_minor: int = 0,
    currency_code: str,
) -> None:
    amounts = {
        "Original amount": original_amount_minor,
        "Available amount": available_amount_minor,
        "Invested amount": invested_amount_minor,
        "Converted amount": converted_amount_minor,
        "Withdrawn amount": withdrawn_amount_minor,
        "Penalized amount": penalized_amount_minor,
    }
    for label, amount in amounts.items():
        _validate_nonnegative_money(amount, currency_code, label)
    consumed_total = (
        available_amount_minor
        + invested_amount_minor
        + converted_amount_minor
        + withdrawn_amount_minor
        + penalized_amount_minor
    )
    if consumed_total != original_amount_minor:
        raise LedgerValidationError("Balance-lot amounts must conserve the original amount.")


def _validate_lot_conservation(lot: InvestorBalanceLot) -> None:
    _validate_lot_conservation_values(
        original_amount_minor=lot.original_amount_minor,
        available_amount_minor=lot.available_amount_minor,
        invested_amount_minor=lot.invested_amount_minor,
        converted_amount_minor=lot.converted_amount_minor,
        withdrawn_amount_minor=lot.withdrawn_amount_minor,
        penalized_amount_minor=lot.penalized_amount_minor,
        currency_code=lot.currency_id,
    )


def _validate_postings(
    *,
    postings: list[PostingCommand],
    currency: Currency,
) -> tuple[int, int]:
    if len(postings) < 2:
        raise LedgerValidationError("A journal entry requires at least two postings.")
    debit_total = 0
    credit_total = 0
    sides_by_account: dict[str, set[LedgerPostingSide]] = {}
    for posting in postings:
        if posting.account.currency_id != currency.code:
            raise LedgerValidationError("Posting account currency must match journal currency.")
        amount = _validate_money(posting.amount_minor, currency.code, "Posting amount")
        side = _posting_side(posting.side)
        account_sides = sides_by_account.setdefault(str(posting.account.pk), set())
        account_sides.add(side)
        if len(account_sides) > 1:
            raise LedgerValidationError(
                "A ledger account cannot appear on both sides of one journal entry."
            )
        if side == LedgerPostingSide.DEBIT:
            debit_total += amount
        else:
            credit_total += amount
    if debit_total != credit_total:
        raise LedgerValidationError("Ledger postings must balance debit and credit totals.")
    return debit_total, credit_total


def _validate_received_at_matches_value_date(*, received_at: datetime, value_date: date) -> None:
    if to_business_time(received_at).date() != value_date:
        raise LedgerValidationError("Received timestamp must match the journal value date.")


def _journal_request_fingerprint(
    command: PostJournalEntryCommand,
    *,
    currency_code: str,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    metadata = _metadata_without_reserved(command.metadata)
    return _stable_json_fingerprint(
        {
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "event_type": command.event_type.strip(),
            "direction": command.direction,
            "currency": currency_code,
            "gross_amount_minor": command.gross_amount_minor,
            "net_amount_minor": command.net_amount_minor,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "effective_at": command.effective_at.isoformat(),
            "received_at": command.received_at.isoformat(),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "lender_user_id": str(command.lender_user_id or ""),
            "borrower_id": str(command.borrower_id or ""),
            "loan_id": str(command.loan_id or ""),
            "bank_operation_id": str(command.bank_operation.pk if command.bank_operation else ""),
            "bank_reference": command.bank_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "tax_metadata": command.tax_metadata or {},
            "metadata": metadata,
            "reversal_of_id": str(command.reversal_of.pk if command.reversal_of else ""),
            "idempotency_key": idempotency_key,
            "postings": [
                {
                    "account_id": str(posting.account.pk),
                    "side": posting.side,
                    "amount_minor": posting.amount_minor,
                    "memo": posting.memo.strip(),
                }
                for posting in command.postings
            ],
        }
    )


def _deposit_request_fingerprint(
    command: DeclareLenderDepositCommand,
    *,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
    payer_account_identifier: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "investor_user_id": str(command.investor_user_id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": payer_account_identifier,
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _withdrawal_request_fingerprint(
    command: RequestInvestorWithdrawalCommand,
    *,
    actor_id: str,
    currency_code: str,
    amount_minor: int,
    destination_iban: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "actor_id": actor_id,
            "amount_minor": amount_minor,
            "currency": currency_code,
            "destination_iban": destination_iban,
            "destination_account_name": command.destination_account_name.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _withdrawal_finalization_fingerprint(
    command: FinalizeInvestorWithdrawalCommand,
    *,
    withdrawal_request: InvestorWithdrawalRequest,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "withdrawal_request_id": str(withdrawal_request.id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "admin_notes": command.admin_notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _borrower_disbursement_finalization_fingerprint(
    command: FinalizeBorrowerDisbursementCommand,
    *,
    currency_code: str,
    amount_minor: int,
    collection_account_identifier: str,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "borrower_id": str(command.borrower_id),
            "amount_minor": amount_minor,
            "fee_minor": command.fee_minor,
            "override_note": command.override_note.strip(),
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": collection_account_identifier,
            "payee_name": command.payee_name.strip(),
            "payee_account_identifier": command.payee_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "admin_notes": command.admin_notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _borrower_repayment_distribution_fingerprint(
    command: DeclareBorrowerRepaymentDistributionCommand,
    *,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "borrower_id": str(command.borrower_id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "admin_notes": command.admin_notes.strip(),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "distribution_lines": [
                {
                    "investor_user_id": str(line.investor_user_id),
                    "amount_minor": line.amount_minor,
                    "principal_minor": line.principal_minor,
                    "interest_minor": line.interest_minor,
                    "fee_minor": line.fee_minor,
                    "holding_id": str(line.holding_id),
                    "installment_id": str(line.installment_id),
                    "metadata": line.metadata or {},
                    **({"penalty_minor": line.penalty_minor} if line.penalty_minor else {}),
                }
                for line in command.distribution_lines
            ],
            **(
                {
                    "garanta_minor": command.garanta_minor,
                    "fractions_withheld_minor": command.fractions_withheld_minor,
                    "fractions_released_minor": command.fractions_released_minor,
                    **(
                        {"garanta_penalty_minor": command.garanta_penalty_minor}
                        if command.garanta_penalty_minor
                        else {}
                    ),
                }
                if command.garanta_minor
                or command.fractions_withheld_minor
                or command.fractions_released_minor
                else {}
            ),
        }
    )


def _recovery_distribution_fingerprint(
    command: DeclareRecoveryDistributionCommand,
    *,
    currency_code: str,
    net_received_minor: int,
    recovery_fee_minor: int,
    third_party_costs_from_received_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "loan_id": str(command.loan_id),
            "borrower_id": str(command.borrower_id),
            "net_received_minor": net_received_minor,
            "recovery_fee_minor": recovery_fee_minor,
            "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "admin_notes": command.admin_notes.strip(),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "distribution_lines": [
                {
                    "investor_user_id": str(line.investor_user_id),
                    "amount_minor": line.amount_minor,
                    "principal_minor": line.principal_minor,
                    "contractual_interest_minor": line.contractual_interest_minor,
                    "default_interest_minor": line.default_interest_minor,
                    "penalties_minor": line.penalties_minor,
                    "other_costs_minor": line.other_costs_minor,
                    "holding_id": str(line.holding_id),
                    "metadata": line.metadata or {},
                }
                for line in command.distribution_lines
            ],
        }
    )


def _secondary_market_purchase_ledger_fingerprint(
    command: SettleSecondaryMarketPurchaseLedgerCommand,
    *,
    buyer_user_id: str,
    seller_user_id: str,
    currency_code: str,
    current_principal_minor: int,
    transfer_price_minor: int,
    accrued_interest_minor: int,
    maker_fee_minor: int,
    taker_fee_minor: int,
    seller_net_proceeds_minor: int,
    buyer_total_cost_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "purchase_id": str(command.purchase_id),
            "listing_id": str(command.listing_id),
            "loan_id": str(command.loan_id),
            "buyer_user_id": buyer_user_id,
            "seller_user_id": seller_user_id,
            "currency": currency_code,
            "current_principal_minor": current_principal_minor,
            "transfer_price_minor": transfer_price_minor,
            "accrued_interest_minor": accrued_interest_minor,
            "maker_fee_minor": maker_fee_minor,
            "taker_fee_minor": taker_fee_minor,
            "seller_net_proceeds_minor": seller_net_proceeds_minor,
            "buyer_total_cost_minor": buyer_total_cost_minor,
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "metadata": command.metadata or {},
        }
    )


def _originator_claim_purchase_ledger_fingerprint(
    command: SettleOriginatorClaimPurchaseLedgerCommand,
    *,
    investor_user_id: str,
    currency_code: str,
    cash_consideration_minor: int,
    assigned_principal_minor: int,
    platform_fee_minor: int,
    originator_payable_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "purchase_id": str(command.purchase_id),
            "loan_id": str(command.loan_id),
            "originator_id": str(command.originator_id),
            "investor_user_id": investor_user_id,
            "currency": currency_code,
            "cash_consideration_minor": cash_consideration_minor,
            "assigned_principal_minor": assigned_principal_minor,
            "platform_fee_minor": platform_fee_minor,
            "originator_payable_minor": originator_payable_minor,
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "metadata": command.metadata or {},
        }
    )


def _originator_subscription_activation_ledger_fingerprint(
    command: ActivateOriginatorSubscriptionLedgerCommand,
    *,
    currency_code: str,
    assigned_principal_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "activation_id": str(command.activation_id),
            "loan_id": str(command.loan_id),
            "originator_id": str(command.originator_id),
            "currency": currency_code,
            "assigned_principal_minor": assigned_principal_minor,
            "accrued_interest_minor": int(command.accrued_interest_minor),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "metadata": command.metadata or {},
        }
    )


def _originator_settlement_ledger_fingerprint(
    command: FinalizeOriginatorSettlementLedgerCommand,
    *,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "settlement_id": str(command.settlement_id),
            "originator_id": str(command.originator_id),
            "amount_minor": amount_minor,
            "purchase_amount_minor": command.purchase_amount_minor,
            "servicing_amount_minor": command.servicing_amount_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "payee_name": command.payee_name.strip(),
            "payee_account_identifier": command.payee_account_identifier.strip(),
            "purchase_ids": sorted(str(item) for item in command.purchase_ids),
            "repayment_ids": sorted(str(item) for item in command.repayment_ids),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _originator_borrower_repayment_ledger_fingerprint(
    command: DeclareOriginatorBorrowerRepaymentLedgerCommand,
    *,
    currency_code: str,
    amount_minor: int,
    originator_payable_minor: int,
    platform_costs_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "repayment_id": str(command.repayment_id),
            "loan_id": str(command.loan_id),
            "originator_id": str(command.originator_id),
            "amount_minor": amount_minor,
            "originator_payable_minor": originator_payable_minor,
            "platform_costs_minor": platform_costs_minor,
            "currency": currency_code,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": (command.collection_account_identifier.strip()),
            "payer_name": command.payer_name.strip(),
            "payer_account_identifier": command.payer_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "distribution_lines": [
                {
                    "investor_user_id": str(line.investor_user_id),
                    "holding_id": str(line.holding_id),
                    "amount_minor": line.amount_minor,
                    "principal_minor": line.principal_minor,
                    "interest_minor": line.interest_minor,
                    "penalty_minor": line.penalty_minor,
                    "metadata": line.metadata or {},
                }
                for line in command.distribution_lines
            ],
        }
    )


def _withdrawal_cancellation_fingerprint(
    command: CancelInvestorWithdrawalCommand,
    *,
    withdrawal_request: InvestorWithdrawalRequest,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "withdrawal_request_id": str(withdrawal_request.id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "reason": command.reason.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _existing_journal_entry_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> LedgerJournalEntry | None:
    existing = LedgerJournalEntry.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], existing.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    return cast(LedgerJournalEntry, existing)


@transaction.atomic
def post_journal_entry(command: PostJournalEntryCommand) -> LedgerJournalEntry:
    currency = _enabled_currency(command.currency)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    request_fingerprint = _journal_request_fingerprint(
        command,
        currency_code=currency.code,
        idempotency_key=idempotency_key,
    )
    existing = _existing_journal_entry_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _clean_required(command.event_type, "Event type")
    _clean_required(command.source_type, "Source type")
    _clean_required(command.source_id, "Source id")
    _ledger_direction(command.direction)
    _validate_money(command.gross_amount_minor, currency.code, "Gross amount")
    _validate_nonnegative_money(command.net_amount_minor, currency.code, "Net amount")
    if command.net_amount_minor > command.gross_amount_minor:
        raise LedgerValidationError("Net amount cannot exceed gross amount.")
    _validate_received_at_matches_value_date(
        received_at=command.received_at,
        value_date=command.value_date,
    )
    _validate_postings(postings=command.postings, currency=currency)
    actor_ref = actor_ref_for_user(command.actor)
    metadata = _metadata_without_reserved(command.metadata)
    metadata[REQUEST_FINGERPRINT_METADATA_KEY] = request_fingerprint
    metadata[POSTED_ORDER_METADATA_KEY] = _wall_clock_ns()
    try:
        with transaction.atomic():
            journal_entry = cast(
                LedgerJournalEntry,
                LedgerJournalEntry.objects.create(
                    event_type=command.event_type.strip(),
                    direction=command.direction,
                    booking_date=command.booking_date,
                    value_date=command.value_date,
                    effective_at=command.effective_at,
                    received_at=command.received_at,
                    currency=currency,
                    gross_amount_minor=command.gross_amount_minor,
                    net_amount_minor=command.net_amount_minor,
                    source_type=command.source_type.strip(),
                    source_id=command.source_id.strip(),
                    lender_user_id=command.lender_user_id,
                    borrower_id=command.borrower_id,
                    loan_id=command.loan_id,
                    bank_operation=command.bank_operation,
                    bank_reference=command.bank_reference.strip(),
                    evidence_reference=command.evidence_reference.strip(),
                    actor_type=actor_ref.actor_type,
                    actor_id=actor_ref.actor_id,
                    tax_metadata=command.tax_metadata or {},
                    metadata=metadata,
                    reversal_of=command.reversal_of,
                    idempotency_key=idempotency_key,
                ),
            )
    except IntegrityError:
        existing_after_race = _existing_journal_entry_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    LedgerPosting.objects.bulk_create(
        [
            LedgerPosting(
                journal_entry=journal_entry,
                account=posting.account,
                side=posting.side,
                amount_minor=posting.amount_minor,
                currency=currency,
                memo=posting.memo.strip(),
            )
            for posting in command.postings
        ]
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.journal_entry_posted",
            target_type="LedgerJournalEntry",
            target_id=str(journal_entry.id),
            metadata={
                "event_type": journal_entry.event_type,
                "currency": currency.code,
                "gross_amount_minor": journal_entry.gross_amount_minor,
                "source_type": journal_entry.source_type,
                "source_id": journal_entry.source_id,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LedgerJournalEntryPosted",
            aggregate_type="LedgerJournalEntry",
            aggregate_id=str(journal_entry.id),
            payload={
                "event_type": journal_entry.event_type,
                "currency": currency.code,
                "gross_amount_minor": journal_entry.gross_amount_minor,
                "source_type": journal_entry.source_type,
                "source_id": journal_entry.source_id,
            },
            idempotency_key=f"ledger:{journal_entry.id}:posted",
        )
    )
    return journal_entry


def _existing_lender_deposit_result(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> LenderDepositResult | None:
    existing_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if existing_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], existing_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    existing_journal = existing_operation.journal_entries.first()
    if existing_journal is None:
        raise LedgerValidationError("Existing bank operation has no journal entry.")
    existing_lot = existing_journal.balance_lots.first()
    if existing_lot is None:
        raise LedgerValidationError("Existing lender deposit has no balance lot.")
    return LenderDepositResult(
        cast(BankOperation, existing_operation),
        cast(LedgerJournalEntry, existing_journal),
        cast(InvestorBalanceLot, existing_lot),
        _verified_instruction_of_deposit(cast(BankOperation, existing_operation)),
    )


def _verified_instruction_of_deposit(deposit: BankOperation) -> InvestorPayoutInstruction | None:
    """The investor's verified bank account with the deposit's paying IBAN, when there is one.

    Read only: a deposit never verifies an account (audit S3-1).
    """
    return (
        InvestorPayoutInstruction.objects.filter(
            investor_user_id=deposit.linked_object_id,
            currency=deposit.currency,
            destination_iban=deposit.payer_account_identifier,
            status=InvestorPayoutInstructionStatus.ACTIVE,
            is_verified_usable=True,
        )
        .order_by("-verified_at", "-created_at", "-id")
        .first()
    )


@transaction.atomic
def _create_investor_payout_instruction(
    *,
    actor: Model,
    investor: Model,
    currency: Currency,
    destination_iban: str,
    destination_account_name: str,
    is_verified_usable: bool,
    notes: str,
    metadata: dict[str, Any],
) -> InvestorPayoutInstruction:
    operation_at = now_utc()
    instruction = (
        InvestorPayoutInstruction.objects.select_for_update()
        .filter(
            investor_user_id=investor.pk,
            currency=currency,
            destination_iban=destination_iban,
        )
        .order_by("-created_at", "-id")
        .first()
    )
    previously_verified = bool(
        instruction is not None
        and instruction.is_verified_usable
        and instruction.status == InvestorPayoutInstructionStatus.ACTIVE
    )
    if (
        instruction is not None
        and not is_verified_usable
        and instruction.is_verified_usable
        and instruction.status == InvestorPayoutInstructionStatus.ACTIVE
    ):
        return instruction

    created = instruction is None
    if instruction is None:
        try:
            with transaction.atomic():
                instruction = InvestorPayoutInstruction.objects.create(
                    investor_user_id=investor.pk,
                    currency=currency,
                    destination_iban=destination_iban,
                    destination_account_name=destination_account_name,
                    is_verified_usable=is_verified_usable,
                    verified_by_admin_id=actor.pk if is_verified_usable else None,
                    verified_at=operation_at if is_verified_usable else None,
                    created_by_admin_id=actor.pk,
                    notes=notes,
                    metadata=metadata,
                )
        except IntegrityError:
            instruction = (
                InvestorPayoutInstruction.objects.select_for_update()
                .filter(
                    investor_user_id=investor.pk,
                    currency=currency,
                    destination_iban=destination_iban,
                    status=InvestorPayoutInstructionStatus.ACTIVE,
                )
                .get()
            )
            created = False

    # An IBAN added again after a rejection or revocation is a new request for the investor.
    reactivated = not created and instruction.status != InvestorPayoutInstructionStatus.ACTIVE
    if not created:
        previous_metadata = dict(cast(dict[str, Any], instruction.metadata))
        if reactivated:
            # The old rejection or revocation does not describe the new request.
            previous_metadata.pop("revocation", None)
        instruction.status = InvestorPayoutInstructionStatus.ACTIVE
        instruction.destination_account_name = destination_account_name
        instruction.notes = notes
        instruction.metadata = {**previous_metadata, **metadata}
        instruction.is_verified_usable = is_verified_usable
        instruction.verified_by_admin_id = actor.pk if is_verified_usable else None
        instruction.verified_at = operation_at if is_verified_usable else None
        if reactivated:
            # A re-added IBAN is not the default return account until chosen again.
            instruction.is_default_return = False
        instruction.save(
            update_fields=[
                "status",
                "is_default_return",
                "destination_account_name",
                "notes",
                "metadata",
                "is_verified_usable",
                "verified_by_admin_id",
                "verified_at",
                "updated_at",
            ]
        )

    if instruction.is_verified_usable:
        _ensure_default_return_account(investor_user_id=str(investor.pk), currency=currency)
        instruction.refresh_from_db(fields=["is_default_return"])

    actor_ref = actor_ref_for_user(actor)
    event_metadata = {
        "investor_user_id": str(investor.pk),
        "currency": currency.code,
        "instruction_id": str(instruction.id),
        "is_verified_usable": instruction.is_verified_usable,
        "requires_admin_verification": not instruction.is_verified_usable,
        "created": created,
        "source": str(metadata.get("source") or metadata.get("submitted_by") or "admin"),
    }
    action = (
        "ledger.investor_payout_instruction_registered"
        if created
        else "ledger.investor_payout_instruction_updated"
    )
    event_type = (
        "InvestorPayoutInstructionRegistered" if created else "InvestorPayoutInstructionUpdated"
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action=action,
            target_type="InvestorPayoutInstruction",
            target_id=str(instruction.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type=event_type,
            aggregate_type="InvestorPayoutInstruction",
            aggregate_id=str(instruction.id),
            payload=event_metadata,
            idempotency_key=(
                f"payout-instruction:{instruction.id}:registered"
                if created
                else f"payout-instruction:{instruction.id}:updated:{operation_at.isoformat()}"
            ),
        )
    )
    investor_notices.notify_payout_instruction_saved(
        instruction, created=created or reactivated, previously_verified=previously_verified
    )
    return instruction


def _ensure_default_return_account(*, investor_user_id: str, currency: Currency) -> None:
    """Keep one default return account per currency while a verified account exists.

    When the investor has none (first verified account, or the default was revoked), the
    platform's pick becomes the default (PAY-DEC-022 ordering). The investor can change it.
    """
    locked = list(
        InvestorPayoutInstruction.objects.select_for_update()
        .filter(investor_user_id=investor_user_id, currency=currency)
        .order_by("id")
    )
    if any(
        item.is_default_return
        and item.is_verified_usable
        and item.status == InvestorPayoutInstructionStatus.ACTIVE
        for item in locked
    ):
        return
    stale_ids = [item.pk for item in locked if item.is_default_return]
    if stale_ids:
        InvestorPayoutInstruction.objects.filter(pk__in=stale_ids).update(
            is_default_return=False, updated_at=now_utc()
        )
    choice = _platform_return_choice(investor_user_id=investor_user_id, currency=currency)
    if choice is None:
        return
    instruction, _details = choice
    InvestorPayoutInstruction.objects.filter(pk=instruction.pk).update(
        is_default_return=True, updated_at=now_utc()
    )


def _refuse_during_security_pause(actor: Model, what: str) -> None:
    """18.5: 72 hours after an assisted recovery, no new bank account and no new default
    return account (checked before the email code is used)."""
    until = security_restriction_until(actor)
    if until is not None:
        raise LedgerValidationError(
            f"For your security you cannot {what} until "
            f"{to_business_time(until).strftime('%d %b %Y, %H:%M')} (Zurich time), 72 hours "
            "after your account was recovered. Withdrawals to your verified accounts still work."
        )


def set_investor_default_return_account(
    command: SetInvestorDefaultReturnAccountCommand,
) -> InvestorPayoutInstruction:
    """U33-DEC-05: the investor chooses the verified account that money goes back to.

    Confirmed like adding an account: the bank-account email code and the PIN.
    """
    if not is_lender_actor(command.actor):
        raise LedgerAuthorizationError("Only an active lender can choose a return account.")
    _refuse_during_security_pause(command.actor, "change the default return account")
    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=BANK_ACCOUNT_CHANGE_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={"instruction_id": command.instruction_id},
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise LedgerValidationError(str(exc)) from exc
    return _set_investor_default_return_account_after_sensitive_code(command)


@transaction.atomic
def _set_investor_default_return_account_after_sensitive_code(
    command: SetInvestorDefaultReturnAccountCommand,
) -> InvestorPayoutInstruction:
    instruction = (
        InvestorPayoutInstruction.objects.select_for_update()
        .select_related("currency")
        .filter(id=command.instruction_id, investor_user_id=command.actor.pk)
        .first()
    )
    if instruction is None:
        raise LedgerValidationError("This bank account does not exist.")
    if (
        instruction.status != InvestorPayoutInstructionStatus.ACTIVE
        or not instruction.is_verified_usable
    ):
        raise LedgerConflictError(
            "Only a verified bank account can receive the money that goes back to your bank.",
            code="payout_iban_not_verified",
        )
    if instruction.is_default_return:
        return instruction
    changed_at = now_utc()
    previous = list(
        InvestorPayoutInstruction.objects.select_for_update()
        .filter(
            investor_user_id=instruction.investor_user_id,
            currency=instruction.currency,
            is_default_return=True,
        )
        .exclude(pk=instruction.pk)
    )
    for item in previous:
        item.is_default_return = False
        item.save(update_fields=["is_default_return", "updated_at"])
    instruction.is_default_return = True
    instruction.save(update_fields=["is_default_return", "updated_at"])
    event_metadata = {
        "investor_user_id": str(instruction.investor_user_id),
        "currency": instruction.currency_id,
        "instruction_id": str(instruction.id),
        "previous_instruction_ids": [str(item.id) for item in previous],
        "changed_at": changed_at.isoformat(),
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.investor_default_return_account_changed",
            target_type="InvestorPayoutInstruction",
            target_id=str(instruction.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="InvestorDefaultReturnAccountChanged",
            aggregate_type="InvestorPayoutInstruction",
            aggregate_id=str(instruction.id),
            payload=event_metadata,
            idempotency_key=(
                f"payout-instruction:{instruction.id}:default:{changed_at.isoformat()}"
            ),
        )
    )
    investor_notices.notify_default_return_account_changed(instruction)
    return instruction


def _admin_ops_services() -> Any:
    return import_module("backend.apps.admin_ops.services")


def _ensure_payout_instruction_verification_task(
    *,
    requested_by: Model,
    investor: Model,
    instruction: InvestorPayoutInstruction,
) -> None:
    services = _admin_ops_services()
    investor_label = (
        str(getattr(investor, "full_name", "")).strip()
        or str(getattr(investor, "email", "")).strip()
        or str(investor.pk)
    )
    services.ensure_payout_instruction_verification_task(
        services.EnsurePayoutInstructionVerificationTaskCommand(
            requested_by=requested_by,
            instruction_id=str(instruction.pk),
            investor_user_id=str(investor.pk),
            investor_label=investor_label,
            currency=instruction.currency_id,
            destination_iban=instruction.destination_iban,
            destination_account_name=instruction.destination_account_name,
        )
    )


def _resolve_payout_instruction_verification_task(
    *,
    actor: Model,
    instruction: InvestorPayoutInstruction,
    completion_note: str,
) -> None:
    _admin_ops_services().resolve_payout_instruction_verification_task(
        actor=actor,
        instruction_id=str(instruction.pk),
        completion_note=completion_note,
    )


PAYOUT_IBAN_OWNERSHIP_CONFLICT_CODE = "payout_iban_verified_for_other_investor"


def _payout_iban_other_investor_ids(*, destination_iban: str, investor_user_id: str) -> list[str]:
    """Investors (other than this one) for whom the same IBAN is a verified payout account."""
    return sorted(
        {
            str(value)
            for value in InvestorPayoutInstruction.objects.filter(
                destination_iban=destination_iban,
                status=InvestorPayoutInstructionStatus.ACTIVE,
                is_verified_usable=True,
            )
            .exclude(investor_user_id=investor_user_id)
            .values_list("investor_user_id", flat=True)
        }
    )


def _masked_iban(iban: str) -> str:
    compact = iban.replace(" ", "")
    return f"{compact[:4]} ... {compact[-4:]}" if len(compact) > 8 else compact


def _payout_instruction_is_investor_request(instruction: InvestorPayoutInstruction) -> bool:
    metadata = cast(dict[str, Any], instruction.metadata)
    return str(instruction.created_by_admin_id) == str(instruction.investor_user_id) or (
        metadata.get("submitted_by") == "investor_self_service"
    )


@transaction.atomic
def verify_investor_payout_instruction(
    command: VerifyInvestorPayoutInstructionCommand,
) -> InvestorPayoutInstruction:
    """Verify an investor's pending payout-IBAN request with evidence.

    Only a pending request made by the investor can be verified. An IBAN that is already
    a verified payout account of another investor needs an explicit override reason.
    """
    _require_admin_actor(command.actor)
    instruction = (
        InvestorPayoutInstruction.objects.select_for_update()
        .select_related("currency")
        .filter(id=command.instruction_id)
        .first()
    )
    if instruction is None:
        raise LedgerValidationError("Payout IBAN request does not exist.")
    if instruction.status != InvestorPayoutInstructionStatus.ACTIVE:
        raise LedgerConflictError(
            "This IBAN request was rejected or revoked. The investor must add the IBAN again.",
            code="payout_iban_not_pending",
        )
    if instruction.is_verified_usable:
        raise LedgerConflictError(
            "This IBAN is already verified for this investor.",
            code="payout_iban_already_verified",
        )
    if not _payout_instruction_is_investor_request(instruction):
        raise LedgerValidationError(
            "Only an IBAN that the investor added in the portal can be verified."
        )
    evidence_reference = _clean_required(command.evidence_reference, "Evidence reference")
    override_reason = command.other_investor_override_reason.strip()
    other_investor_ids = _payout_iban_other_investor_ids(
        destination_iban=instruction.destination_iban,
        investor_user_id=str(instruction.investor_user_id),
    )
    if other_investor_ids and not override_reason:
        raise LedgerConflictError(
            "This IBAN is already a verified payout account of another investor. "
            "Check who owns the account. To verify it anyway, give an override reason.",
            code=PAYOUT_IBAN_OWNERSHIP_CONFLICT_CODE,
            details={"other_investor_count": len(other_investor_ids)},
        )
    verified_at = now_utc()
    previous_account_name = instruction.destination_account_name
    confirmed_account_name = command.destination_account_name.strip()
    verification = {
        "evidence_reference": evidence_reference,
        "notes": command.notes.strip(),
        "verified_by_admin_id": str(command.actor.pk),
        "verified_at": verified_at.isoformat(),
        "other_investor_user_ids": other_investor_ids,
        "other_investor_override_reason": override_reason if other_investor_ids else "",
    }
    if confirmed_account_name and confirmed_account_name != previous_account_name:
        verification["previous_destination_account_name"] = previous_account_name
        instruction.destination_account_name = confirmed_account_name
    instruction.is_verified_usable = True
    instruction.verified_by_admin_id = command.actor.pk
    instruction.verified_at = verified_at
    if command.notes.strip():
        instruction.notes = command.notes.strip()
    instruction.metadata = {
        **cast(dict[str, Any], instruction.metadata),
        "verification": verification,
    }
    instruction.save(
        update_fields=[
            "destination_account_name",
            "is_verified_usable",
            "verified_by_admin_id",
            "verified_at",
            "notes",
            "metadata",
            "updated_at",
        ]
    )
    _ensure_default_return_account(
        investor_user_id=str(instruction.investor_user_id), currency=instruction.currency
    )
    instruction.refresh_from_db(fields=["is_default_return"])
    event_metadata = {
        "investor_user_id": str(instruction.investor_user_id),
        "currency": instruction.currency_id,
        "instruction_id": str(instruction.id),
        **verification,
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.investor_payout_instruction_verified",
            target_type="InvestorPayoutInstruction",
            target_id=str(instruction.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="InvestorPayoutInstructionVerified",
            aggregate_type="InvestorPayoutInstruction",
            aggregate_id=str(instruction.id),
            payload=event_metadata,
            idempotency_key=(
                f"payout-instruction:{instruction.id}:verified:{verified_at.isoformat()}"
            ),
        )
    )
    _resolve_payout_instruction_verification_task(
        actor=command.actor,
        instruction=instruction,
        completion_note="IBAN ownership was verified by an administrator.",
    )
    investor_notices.notify_payout_instruction_saved(
        instruction, created=False, previously_verified=False
    )
    return instruction


@transaction.atomic
def register_investor_payout_instruction(
    command: RegisterInvestorPayoutInstructionCommand,
) -> InvestorPayoutInstruction:
    """Verify the investor's pending request for this IBAN (admin path by IBAN).

    Admins cannot create a payout account the investor never asked for: the IBAN must
    match a pending request of this investor and currency. To stop using an IBAN,
    revoke it instead.
    """
    _require_admin_actor(command.actor)
    investor = _lender_account_for_id(command.investor_user_id)
    currency = _enabled_currency(command.currency)
    destination_iban = _clean_iban(command.destination_iban)
    if not command.is_verified_usable:
        raise LedgerValidationError(
            "To stop using a payout IBAN, revoke it. Saving it as not verified changes nothing."
        )
    instruction = (
        InvestorPayoutInstruction.objects.filter(
            investor_user_id=investor.pk,
            currency=currency,
            destination_iban=destination_iban,
            status=InvestorPayoutInstructionStatus.ACTIVE,
        )
        .order_by("-created_at", "-id")
        .first()
    )
    if instruction is None:
        raise LedgerValidationError(
            "This investor has no pending request for this IBAN. The investor must add "
            "the IBAN in the portal first."
        )
    return verify_investor_payout_instruction(
        VerifyInvestorPayoutInstructionCommand(
            actor=command.actor,
            instruction_id=str(instruction.pk),
            evidence_reference=command.evidence_reference,
            notes=command.notes,
            other_investor_override_reason=command.other_investor_override_reason,
            destination_account_name=command.destination_account_name,
        )
    )


@transaction.atomic
def revoke_investor_payout_instruction(
    command: RevokeInvestorPayoutInstructionCommand,
) -> RevokeInvestorPayoutInstructionResult:
    """Revoke a verified payout IBAN, or reject a pending request.

    The IBAN leaves the investor's withdrawal choices and forced returns. Open
    withdrawals to it are flagged and cannot be finalized until an admin cancels them.
    """
    _require_admin_actor(command.actor)
    reason = _clean_required(command.reason, "Reason")
    instruction = (
        InvestorPayoutInstruction.objects.select_for_update()
        .select_related("currency")
        .filter(id=command.instruction_id)
        .first()
    )
    if instruction is None:
        raise LedgerValidationError("Payout IBAN does not exist.")
    if instruction.status != InvestorPayoutInstructionStatus.ACTIVE:
        raise LedgerConflictError(
            "This IBAN is already revoked or rejected.",
            code="payout_iban_not_active",
        )
    was_verified = bool(instruction.is_verified_usable)
    action = "revoked" if was_verified else "rejected"
    revoked_at = now_utc()
    revocation = {
        "action": action,
        "reason": reason,
        "revoked_by_admin_id": str(command.actor.pk),
        "revoked_at": revoked_at.isoformat(),
        "was_verified": was_verified,
        "verified_at": instruction.verified_at.isoformat() if instruction.verified_at else "",
    }
    was_default = bool(instruction.is_default_return)
    revocation["was_default_return"] = was_default
    instruction.status = InvestorPayoutInstructionStatus.DISABLED
    instruction.is_verified_usable = False
    instruction.is_default_return = False
    instruction.metadata = {**cast(dict[str, Any], instruction.metadata), "revocation": revocation}
    instruction.save(
        update_fields=[
            "status",
            "is_verified_usable",
            "is_default_return",
            "metadata",
            "updated_at",
        ]
    )
    # Another verified account in the currency, if any, becomes the default return account.
    _ensure_default_return_account(
        investor_user_id=str(instruction.investor_user_id), currency=instruction.currency
    )

    flagged_ids: list[str] = []
    open_withdrawals = InvestorWithdrawalRequest.objects.select_for_update().filter(
        investor_user_id=instruction.investor_user_id,
        currency=instruction.currency,
        destination_iban=instruction.destination_iban,
        status=InvestorWithdrawalRequestStatus.REQUESTED,
    )
    for withdrawal_request in open_withdrawals.order_by("requested_at", "id"):
        withdrawal_request.metadata = {
            **cast(dict[str, Any], withdrawal_request.metadata),
            "destination_revoked": {
                "payout_instruction_id": str(instruction.id),
                "reason": reason,
                "revoked_at": revoked_at.isoformat(),
                "revoked_by_admin_id": str(command.actor.pk),
            },
        }
        withdrawal_request.save(update_fields=["metadata", "updated_at"])
        flagged_ids.append(str(withdrawal_request.id))
        record_audit_event(
            AuditCommand(
                actor=actor_ref_for_user(command.actor),
                action="ledger.withdrawal_destination_revoked",
                target_type="InvestorWithdrawalRequest",
                target_id=str(withdrawal_request.id),
                metadata={
                    "payout_instruction_id": str(instruction.id),
                    "reason": reason,
                    "is_forced": bool(withdrawal_request.is_forced),
                },
            )
        )

    event_metadata = {
        "investor_user_id": str(instruction.investor_user_id),
        "currency": instruction.currency_id,
        "instruction_id": str(instruction.id),
        "flagged_withdrawal_request_ids": flagged_ids,
        **revocation,
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action=f"ledger.investor_payout_instruction_{action}",
            target_type="InvestorPayoutInstruction",
            target_id=str(instruction.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type=(
                "InvestorPayoutInstructionRevoked"
                if was_verified
                else "InvestorPayoutInstructionRejected"
            ),
            aggregate_type="InvestorPayoutInstruction",
            aggregate_id=str(instruction.id),
            payload=event_metadata,
            idempotency_key=f"payout-instruction:{instruction.id}:{action}:{revoked_at.isoformat()}",
        )
    )
    _resolve_payout_instruction_verification_task(
        actor=command.actor,
        instruction=instruction,
        completion_note=(
            f"IBAN request rejected: {reason}"
            if action == "rejected"
            else f"IBAN verification revoked: {reason}"
        ),
    )
    # One investor notice (portal and email) per event; the admin's reason stays internal.
    if was_verified:
        investor_notices.notify_payout_instruction_revoked(
            instruction, stopped_withdrawals=len(flagged_ids)
        )
    else:
        investor_notices.notify_payout_instruction_rejected(instruction)
    return RevokeInvestorPayoutInstructionResult(
        instruction=instruction,
        action=action,
        flagged_withdrawal_request_ids=flagged_ids,
    )


def register_investor_self_service_payout_instruction(
    command: RegisterInvestorSelfServicePayoutInstructionCommand,
) -> InvestorPayoutInstruction:
    if not is_lender_actor(command.actor):
        raise LedgerAuthorizationError("Only an active lender can register a payout instruction.")
    _refuse_during_security_pause(command.actor, "add a bank account")
    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=BANK_ACCOUNT_CHANGE_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={"currency": command.currency, "iban": command.destination_iban},
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise LedgerValidationError(str(exc)) from exc

    return _register_investor_self_service_payout_instruction_after_sensitive_code(command)


@transaction.atomic
def _register_investor_self_service_payout_instruction_after_sensitive_code(
    command: RegisterInvestorSelfServicePayoutInstructionCommand,
) -> InvestorPayoutInstruction:
    currency = _enabled_currency(command.currency)
    destination_iban = _clean_iban(command.destination_iban)
    account_name = _clean_required(command.destination_account_name, "Destination account name")
    instruction = _create_investor_payout_instruction(
        actor=command.actor,
        investor=command.actor,
        currency=currency,
        destination_iban=destination_iban,
        destination_account_name=account_name,
        is_verified_usable=False,
        notes=command.notes.strip(),
        metadata={
            "submitted_by": "investor_self_service",
            "requires_admin_verification": True,
            # 18.3: CH and LI names come from the SIX bank master, never from the investor.
            **(
                {"bank_name": command.bank_name.strip()[:120]}
                if command.bank_name.strip() and destination_iban[:2] not in {"CH", "LI"}
                else {}
            ),
        },
    )
    if not instruction.is_verified_usable:
        _ensure_payout_instruction_verification_task(
            requested_by=command.actor,
            investor=command.actor,
            instruction=instruction,
        )
    return instruction


def _references_differ(new_value: str, recorded_value: str) -> bool:
    new_reference = new_value.strip().casefold()
    recorded_reference = recorded_value.strip().casefold()
    return bool(new_reference and recorded_reference and new_reference != recorded_reference)


def _matching_lender_deposits(
    *,
    investor_user_id: str,
    currency: Currency,
    amount_minor: int,
    source_iban: str,
    collection_account_identifier: str,
    value_date: date,
    bank_reference: str,
    payment_reference: str,
) -> list[BankOperation]:
    """Return credited deposits that describe the same bank movement, newest first.

    A bank movement is identified by investor, currency, amount, source IBAN,
    receiving collection account and value date (the day the money arrived), so a
    genuine repeat transfer on another day is never blocked. The booking date is
    entry metadata and is not part of the key. When both deposits carry a bank or
    payment reference and those differ, they are separate movements.
    """

    candidates = BankOperation.objects.filter(
        operation_type=BankOperationType.LENDER_DEPOSIT,
        linked_object_type="investor",
        linked_object_id=investor_user_id,
        currency=currency,
        amount_minor=amount_minor,
        payer_account_identifier=source_iban,
        value_date=value_date,
    ).exclude(status=BankOperationStatus.RETURNED)
    # Spelling variants of one account ("Garanta CHF", "Garanta_CHF", its IBAN) match.
    account_key = collection_account_key(
        _canonical_collection_account_identifier(
            currency_code=currency.code,
            identifier=collection_account_identifier,
        )
    )
    return [
        cast(BankOperation, operation)
        for operation in candidates.order_by("-confirmed_at", "-id")
        if collection_account_key(
            _canonical_collection_account_identifier(
                currency_code=currency.code,
                identifier=str(operation.collection_account_identifier),
            )
        )
        == account_key
        and not _references_differ(bank_reference, str(operation.bank_reference))
        and not _references_differ(payment_reference, str(operation.payment_reference))
    ]


def _normalized_account_identifier(value: str) -> str:
    return "".join(value.split()).upper()


def find_matching_borrower_receipts(
    *,
    loan_id: str,
    currency: str,
    amount_minor: int,
    payer_account_identifier: str,
    value_date: date,
    bank_reference: str,
) -> list[BankOperation]:
    """Return recorded borrower receipts for a loan that look like the same bank movement.

    Same loan, currency, amount, value date and payer account (spaces and case
    ignored) describe one movement. When both receipts carry a bank reference and
    the references differ, they are separate payments. A blank payer account on
    either side is unknown, so it does not make two receipts different. Covers
    direct regular and advance repayments and recoveries (newest first).
    """

    payer = _normalized_account_identifier(payer_account_identifier)
    candidates = BankOperation.objects.filter(
        Q(linked_object_type="loan", linked_object_id=str(loan_id))
        | Q(linked_object_type="loan_recovery_event", metadata__loan_id=str(loan_id)),
        operation_type=BankOperationType.BORROWER_REPAYMENT,
        currency_id=normalize_currency(currency),
        amount_minor=amount_minor,
        value_date=value_date,
    ).exclude(status=BankOperationStatus.RETURNED)
    matches: list[BankOperation] = []
    for operation in candidates.order_by("-confirmed_at", "-id"):
        recorded_payer = _normalized_account_identifier(str(operation.payer_account_identifier))
        if payer and recorded_payer and payer != recorded_payer:
            continue
        if _references_differ(bank_reference, str(operation.bank_reference)):
            continue
        matches.append(cast(BankOperation, operation))
    return matches


def _duplicate_lender_deposit_message(earlier: BankOperation) -> str:
    amount = format_amount_minor(int(earlier.amount_minor), str(earlier.currency_id))
    recorded_at = to_business_time(earlier.confirmed_at).strftime("%Y-%m-%d %H:%M")
    return (
        f"Duplicate deposit: {amount} from {earlier.payer_account_identifier} with value "
        f"date {earlier.value_date.isoformat()} was already credited to this investor "
        f"(deposit {earlier.id}, recorded {recorded_at}). It was not credited again. "
        "If the investor really sent a second identical transfer, confirm the repeat "
        "deposit and submit again."
    )


@transaction.atomic
def declare_lender_deposit(command: DeclareLenderDepositCommand) -> LenderDepositResult:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Deposit amount")
    source_iban = _clean_iban(command.payer_account_identifier)
    request_fingerprint = _deposit_request_fingerprint(
        command,
        currency_code=currency.code,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
        payer_account_identifier=source_iban,
    )
    existing_result = _existing_lender_deposit_result(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_result is not None:
        return existing_result
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    investor = _investor_for_id(command.investor_user_id)
    collection_account_identifier = _resolve_collection_account_identifier(
        currency_code=currency.code,
        supplied_identifier=command.collection_account_identifier,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=str(investor.pk),
        name=f"{currency.code} investor balance liability {investor.pk}",
    )
    # Lock the investor's balance account so two concurrent submissions of the same
    # bank movement cannot both pass the duplicate check below.
    LedgerAccount.objects.select_for_update().filter(pk=investor_liability_account.pk).first()
    existing_after_lock = _existing_lender_deposit_result(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_lock is not None:
        return existing_after_lock
    matching_deposits = _matching_lender_deposits(
        investor_user_id=str(investor.pk),
        currency=currency,
        amount_minor=amount_minor,
        source_iban=source_iban,
        collection_account_identifier=collection_account_identifier,
        value_date=command.value_date,
        bank_reference=command.bank_reference,
        payment_reference=command.payment_reference,
    )
    if matching_deposits and not command.confirm_repeat_deposit:
        raise LedgerDuplicateDepositError(
            _duplicate_lender_deposit_message(matching_deposits[0]),
            duplicate_bank_operation_id=str(matching_deposits[0].id),
        )
    repeat_of_bank_operation_ids = [str(operation.id) for operation in matching_deposits]
    received_at = _received_at_from_value_date(command.value_date)
    confirmed_at = now_utc()
    bank_operation_metadata: dict[str, Any] = {
        "matched_investor_email": str(getattr(investor, "email", "")),
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
    }
    if repeat_of_bank_operation_ids:
        bank_operation_metadata["confirmed_repeat_of_bank_operation_ids"] = (
            repeat_of_bank_operation_ids
        )
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.LENDER_DEPOSIT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=command.payer_name.strip(),
                payer_account_identifier=source_iban,
                payee_name="Garanta Finanzgruppe AG",
                payee_account_identifier=collection_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="investor",
                linked_object_id=str(investor.pk),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=confirmed_at,
                notes=command.notes.strip(),
                metadata=bank_operation_metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_lender_deposit_result(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="lender_deposit_reconciled",
            direction=LedgerDirection.IN,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=confirmed_at,
            received_at=received_at,
            source_type="bank_operation",
            source_id=str(bank_operation.id),
            lender_user_id=str(investor.pk),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key("ledger", idempotency_key),
            postings=[
                PostingCommand(
                    account=collection_cash_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Cash received into collection account",
                ),
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Investor balance liability credited",
                ),
            ],
            metadata={
                "bank_operation_type": BankOperationType.LENDER_DEPOSIT,
                "payment_reference": command.payment_reference.strip(),
            },
        )
    )
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(received_at)
    _validate_lot_conservation_values(
        original_amount_minor=amount_minor,
        available_amount_minor=amount_minor,
        currency_code=currency.code,
    )
    balance_lot = InvestorBalanceLot.objects.create(
        investor_user_id=investor.pk,
        currency=currency,
        source_journal_entry=journal_entry,
        source_type=BalanceLotSourceType.DEPOSIT,
        source_id=str(bank_operation.id),
        received_at=received_at,
        investment_deadline_at=investment_deadline_at,
        withdrawal_deadline_at=withdrawal_deadline_at,
        original_amount_minor=amount_minor,
        available_amount_minor=amount_minor,
        lineage=[{"source_type": "bank_operation", "source_id": str(bank_operation.id)}],
        return_after_days=balance_auto_return_after_days(),
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.lender_deposit_declared",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata={
                "investor_user_id": str(investor.pk),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "balance_lot_id": str(balance_lot.id),
                "confirmed_repeat_of_bank_operation_ids": repeat_of_bank_operation_ids,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LenderDepositDeclared",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload={
                "investor_user_id": str(investor.pk),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "balance_lot_id": str(balance_lot.id),
                "journal_entry_id": str(journal_entry.id),
            },
            idempotency_key=f"bank-operation:{bank_operation.id}:lender-deposit-declared",
        )
    )
    investor_notices.notify_deposit_credited(bank_operation=bank_operation, balance_lot=balance_lot)
    return LenderDepositResult(
        bank_operation,
        journal_entry,
        balance_lot,
        _verified_instruction_of_deposit(bank_operation),
    )


def _existing_withdrawal_request_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> InvestorWithdrawalRequest | None:
    existing = InvestorWithdrawalRequest.objects.filter(idempotency_key=idempotency_key).first()
    if existing is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], existing.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    return existing


def _existing_withdrawal_finalization_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> InvestorWithdrawalFinalizeResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], bank_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    withdrawal_request = bank_operation.withdrawal_requests.first()
    if withdrawal_request is None:
        raise LedgerValidationError("Existing withdrawal bank operation has no request.")
    journal_entry = bank_operation.journal_entries.first()
    if journal_entry is None:
        raise LedgerValidationError("Existing withdrawal bank operation has no journal entry.")
    return InvestorWithdrawalFinalizeResult(
        withdrawal_request,
        cast(BankOperation, bank_operation),
        cast(LedgerJournalEntry, journal_entry),
    )


def _existing_borrower_disbursement_finalization_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> BorrowerDisbursementFinalizeResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], bank_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    journal_entry = bank_operation.journal_entries.first()
    if journal_entry is None:
        raise LedgerValidationError(
            "Existing borrower disbursement bank operation has no journal entry."
        )
    return BorrowerDisbursementFinalizeResult(
        cast(BankOperation, bank_operation),
        cast(LedgerJournalEntry, journal_entry),
    )


def _existing_borrower_repayment_distribution_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> BorrowerRepaymentDistributionResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], bank_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    journal_entry = bank_operation.journal_entries.first()
    if journal_entry is None:
        raise LedgerValidationError(
            "Existing borrower repayment bank operation has no journal entry."
        )
    credits: list[InvestorBalanceCreditResult] = []
    for index, lot in enumerate(journal_entry.balance_lots.order_by("created_at", "id")):
        credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(lot.investor_user_id),
                amount_minor=lot.original_amount_minor,
                balance_lot=cast(InvestorBalanceLot, lot),
            )
        )
    return BorrowerRepaymentDistributionResult(
        cast(BankOperation, bank_operation),
        cast(LedgerJournalEntry, journal_entry),
        credits,
    )


def _existing_originator_borrower_repayment_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> OriginatorBorrowerRepaymentLedgerResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], bank_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    journal_entry = bank_operation.journal_entries.first()
    if journal_entry is None:
        raise LedgerValidationError("Existing originator borrower repayment has no journal entry.")
    credits = [
        InvestorBalanceCreditResult(
            line_index=index,
            investor_user_id=str(lot.investor_user_id),
            amount_minor=lot.original_amount_minor,
            balance_lot=cast(InvestorBalanceLot, lot),
        )
        for index, lot in enumerate(journal_entry.balance_lots.order_by("created_at", "id"))
    ]
    return OriginatorBorrowerRepaymentLedgerResult(
        bank_operation=cast(BankOperation, bank_operation),
        journal_entry=cast(LedgerJournalEntry, journal_entry),
        balance_credits=credits,
    )


def _existing_recovery_distribution_for_idempotency(
    idempotency_key: str,
    *,
    expected_fingerprint: str | None = None,
) -> RecoveryDistributionResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    _assert_fingerprint_matches(
        stored_metadata=cast(dict[str, Any], bank_operation.metadata),
        expected_fingerprint=expected_fingerprint,
    )
    journal_entry = bank_operation.journal_entries.first()
    if journal_entry is None:
        raise LedgerValidationError("Existing recovery bank operation has no journal entry.")
    credits: list[InvestorBalanceCreditResult] = []
    for index, lot in enumerate(journal_entry.balance_lots.order_by("created_at", "id")):
        credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(lot.investor_user_id),
                amount_minor=lot.original_amount_minor,
                balance_lot=cast(InvestorBalanceLot, lot),
            )
        )
    return RecoveryDistributionResult(
        cast(BankOperation, bank_operation),
        cast(LedgerJournalEntry, journal_entry),
        credits,
    )


def _withdrawal_lots_for_update(
    *,
    investor_user_id: str,
    currency: Currency,
) -> list[InvestorBalanceLot]:
    return list(
        InvestorBalanceLot.objects.select_for_update()
        .filter(
            investor_user_id=investor_user_id,
            currency=currency,
            status__in=[BalanceLotStatus.AVAILABLE, BalanceLotStatus.PENALTY_MODE],
            available_amount_minor__gt=0,
        )
        .order_by(*BALANCE_LOT_CONSUMPTION_ORDER)
    )


def _consume_lots_for_withdrawal(
    *,
    lots: list[InvestorBalanceLot],
    amount_minor: int,
    currency_code: str,
) -> list[dict[str, Any]]:
    remaining = amount_minor
    allocations: list[dict[str, Any]] = []
    for lot in lots:
        _validate_lot_conservation(lot)
        if remaining <= 0:
            break
        amount = min(remaining, lot.available_amount_minor)
        if amount <= 0:
            continue
        status_before_withdrawal = str(lot.status)
        available_before_withdrawal = lot.available_amount_minor
        withdrawn_before_withdrawal = lot.withdrawn_amount_minor
        new_available = lot.available_amount_minor - amount
        new_withdrawn = lot.withdrawn_amount_minor + amount
        new_status = BalanceLotStatus.CONSUMED if new_available == 0 else lot.status
        _validate_lot_conservation_values(
            original_amount_minor=lot.original_amount_minor,
            available_amount_minor=new_available,
            invested_amount_minor=lot.invested_amount_minor,
            converted_amount_minor=lot.converted_amount_minor,
            withdrawn_amount_minor=new_withdrawn,
            penalized_amount_minor=lot.penalized_amount_minor,
            currency_code=currency_code,
        )
        lot.available_amount_minor = new_available
        lot.withdrawn_amount_minor = new_withdrawn
        lot.status = new_status
        lot.save(update_fields=["available_amount_minor", "withdrawn_amount_minor", "status"])
        allocations.append(
            {
                "lot_id": str(lot.id),
                "amount_minor": amount,
                "status_before_withdrawal": status_before_withdrawal,
                "available_before_withdrawal_minor": available_before_withdrawal,
                "withdrawn_before_withdrawal_minor": withdrawn_before_withdrawal,
                "received_at": lot.received_at.isoformat(),
                "investment_deadline_at": lot.investment_deadline_at.isoformat(),
                "withdrawal_deadline_at": lot.withdrawal_deadline_at.isoformat(),
                "source_type": lot.source_type,
                "source_id": lot.source_id,
            }
        )
        remaining -= amount

    if remaining > 0:
        raise LedgerValidationError("Insufficient withdrawable balance for the requested amount.")
    return allocations


def _restore_lots_from_withdrawal_allocations(
    *,
    withdrawal_request: InvestorWithdrawalRequest,
    currency: Currency,
) -> None:
    allocations = cast(list[dict[str, Any]], withdrawal_request.lot_allocations)
    if not allocations:
        raise LedgerValidationError("Withdrawal request has no lot allocations to restore.")
    lot_ids: list[str] = []
    for allocation in allocations:
        lot_id = str(allocation.get("lot_id", ""))
        if not lot_id:
            raise LedgerValidationError("Withdrawal allocation is missing a lot id.")
        lot_ids.append(lot_id)

    lots = {
        str(lot.id): lot
        for lot in InvestorBalanceLot.objects.select_for_update().filter(
            id__in=lot_ids,
            investor_user_id=withdrawal_request.investor_user_id,
            currency=currency,
        )
    }
    total_restored = 0
    for allocation in allocations:
        lot_id = str(allocation["lot_id"])
        lot = lots.get(lot_id)
        if lot is None:
            raise LedgerValidationError("Withdrawal allocation references an unavailable lot.")
        amount_value = allocation.get("amount_minor")
        if type(amount_value) is not int:
            raise LedgerValidationError("Withdrawal allocation amount must be integer minor units.")
        amount = _validate_money(amount_value, currency.code, "Withdrawal allocation amount")
        previous_status = str(
            allocation.get("status_before_withdrawal") or BalanceLotStatus.AVAILABLE
        )
        if previous_status not in {
            BalanceLotStatus.AVAILABLE.value,
            BalanceLotStatus.PENALTY_MODE.value,
        }:
            raise LedgerValidationError("Withdrawal allocation has an invalid previous lot status.")
        _validate_lot_conservation(lot)
        new_available = lot.available_amount_minor + amount
        new_withdrawn = lot.withdrawn_amount_minor - amount
        if new_withdrawn < 0:
            raise LedgerValidationError("Withdrawal allocation would over-restore a balance lot.")
        _validate_lot_conservation_values(
            original_amount_minor=lot.original_amount_minor,
            available_amount_minor=new_available,
            invested_amount_minor=lot.invested_amount_minor,
            converted_amount_minor=lot.converted_amount_minor,
            withdrawn_amount_minor=new_withdrawn,
            penalized_amount_minor=lot.penalized_amount_minor,
            currency_code=currency.code,
        )
        lot.available_amount_minor = new_available
        lot.withdrawn_amount_minor = new_withdrawn
        lot.status = previous_status
        lot.save(update_fields=["available_amount_minor", "withdrawn_amount_minor", "status"])
        total_restored += amount

    if total_restored != withdrawal_request.amount_minor:
        raise LedgerValidationError("Withdrawal allocations do not match the request amount.")


def request_investor_withdrawal(
    command: RequestInvestorWithdrawalCommand,
) -> InvestorWithdrawalRequest:
    if not user_can_access_financial_features(command.actor):
        raise LedgerAuthorizationError("Investor account cannot access financial features.")
    investor_id = str(command.actor.pk)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Withdrawal amount")
    destination_iban = _clean_iban(command.destination_iban)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    request_fingerprint = _withdrawal_request_fingerprint(
        command,
        actor_id=investor_id,
        currency_code=currency.code,
        amount_minor=amount_minor,
        destination_iban=destination_iban,
        idempotency_key=idempotency_key,
    )
    existing = _existing_withdrawal_request_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    try:
        verify_sensitive_action_code(
            SensitiveActionVerificationCommand(
                actor=command.actor,
                action=WITHDRAWAL_ACTION,
                code_id=command.sensitive_action_code_id,
                raw_code=command.sensitive_action_code,
                pin=command.pin,
                ip_address=command.ip_address,
                user_agent=command.user_agent,
                operation={
                    "amount_minor": command.amount_minor,
                    "currency": command.currency,
                    "iban": command.destination_iban,
                },
            )
        )
    except SensitiveActionPinError:
        raise
    except SensitiveActionVerificationError as exc:
        raise LedgerValidationError(str(exc)) from exc

    return _request_investor_withdrawal_after_sensitive_code(command)


@transaction.atomic
def _request_investor_withdrawal_after_sensitive_code(
    command: RequestInvestorWithdrawalCommand,
) -> InvestorWithdrawalRequest:
    if not user_can_access_financial_features(command.actor):
        raise LedgerAuthorizationError("Investor account cannot access financial features.")
    investor_id = str(command.actor.pk)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Withdrawal amount")
    destination_iban = _clean_iban(command.destination_iban)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    request_fingerprint = _withdrawal_request_fingerprint(
        command,
        actor_id=investor_id,
        currency_code=currency.code,
        amount_minor=amount_minor,
        destination_iban=destination_iban,
        idempotency_key=idempotency_key,
    )
    existing = _existing_withdrawal_request_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    # Withdrawals may only go to a bank account Garanta has verified
    # (an active, verified-usable payout instruction for this currency
    # whose IBAN matches the requested destination).
    verified_instruction = (
        InvestorPayoutInstruction.objects.filter(
            investor_user_id=investor_id,
            currency=currency,
            status=InvestorPayoutInstructionStatus.ACTIVE,
            is_verified_usable=True,
            destination_iban=destination_iban,
        )
        .order_by("-verified_at", "-created_at", "-id")
        .first()
    )
    if verified_instruction is None:
        raise LedgerValidationError(
            "Withdrawals can only be sent to a Garanta-verified bank account. "
            "The destination IBAN has no verified payout instruction for this "
            "currency yet; Garanta must verify it before a withdrawal can be "
            "requested."
        )

    requested_at = now_utc()
    value_date = to_business_time(requested_at).date()
    metadata: dict[str, Any] = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "payout_instruction_id": str(verified_instruction.id),
    }
    # The payee name comes from the verified payout instruction, never from the request.
    requested_account_name = command.destination_account_name.strip()
    if requested_account_name and requested_account_name != (
        verified_instruction.destination_account_name
    ):
        metadata["requested_destination_account_name"] = requested_account_name
    try:
        with transaction.atomic():
            withdrawal_request = InvestorWithdrawalRequest.objects.create(
                investor_user_id=command.actor.pk,
                amount_minor=amount_minor,
                currency=currency,
                destination_iban=destination_iban,
                destination_account_name=verified_instruction.destination_account_name,
                requested_by_user_id=command.actor.pk,
                requested_at=requested_at,
                notes=command.notes.strip(),
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_withdrawal_request_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    lots = _withdrawal_lots_for_update(investor_user_id=investor_id, currency=currency)
    allocations = _consume_lots_for_withdrawal(
        lots=lots,
        amount_minor=amount_minor,
        currency_code=currency.code,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{currency.code} investor balance liability {investor_id}",
    )
    withdrawal_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.WITHDRAWAL_PAYABLE,
        currency=currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{currency.code} withdrawal payable {investor_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="investor_withdrawal_requested",
            direction=LedgerDirection.OUT,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=requested_at,
            received_at=requested_at,
            source_type="withdrawal_request",
            source_id=str(withdrawal_request.id),
            lender_user_id=investor_id,
            idempotency_key=_derived_idempotency_key("ledger-withdrawal-request", idempotency_key),
            postings=[
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Investor balance liability reserved for withdrawal",
                ),
                PostingCommand(
                    account=withdrawal_payable_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Withdrawal payable created",
                ),
            ],
            metadata={"withdrawal_request_id": str(withdrawal_request.id)},
        )
    )
    withdrawal_request.request_journal_entry = journal_entry
    withdrawal_request.lot_allocations = allocations
    withdrawal_request.save(
        update_fields=["request_journal_entry", "lot_allocations", "updated_at"]
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.investor_withdrawal_requested",
            target_type="InvestorWithdrawalRequest",
            target_id=str(withdrawal_request.id),
            metadata={
                "investor_user_id": investor_id,
                "currency": currency.code,
                "amount_minor": amount_minor,
                "lot_allocations": allocations,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="InvestorWithdrawalRequested",
            aggregate_type="InvestorWithdrawalRequest",
            aggregate_id=str(withdrawal_request.id),
            payload={
                "investor_user_id": investor_id,
                "currency": currency.code,
                "amount_minor": amount_minor,
                "journal_entry_id": str(journal_entry.id),
            },
            idempotency_key=f"withdrawal-request:{withdrawal_request.id}:requested",
        )
    )
    investor_notices.notify_withdrawal_requested(withdrawal_request)
    return withdrawal_request


@transaction.atomic
def finalize_investor_withdrawal(
    command: FinalizeInvestorWithdrawalCommand,
) -> InvestorWithdrawalFinalizeResult:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    destination = (
        InvestorWithdrawalRequest.objects.filter(id=command.withdrawal_request_id)
        .values("investor_user_id", "currency_id", "destination_iban")
        .first()
    )
    if destination is not None:
        # Lock the destination's payout instructions before the request (the same order
        # as revocation), so a revocation and a finalization cannot cross.
        list(
            InvestorPayoutInstruction.objects.select_for_update().filter(
                investor_user_id=destination["investor_user_id"],
                currency_id=destination["currency_id"],
                destination_iban=destination["destination_iban"],
            )
        )
    withdrawal_request = (
        InvestorWithdrawalRequest.objects.select_for_update()
        .filter(id=command.withdrawal_request_id)
        .first()
    )
    if withdrawal_request is None:
        raise LedgerValidationError("Withdrawal request does not exist.")
    amount_minor = _validate_money(
        withdrawal_request.amount_minor,
        withdrawal_request.currency_id,
        "Withdrawal amount",
    )
    request_fingerprint = _withdrawal_finalization_fingerprint(
        command,
        withdrawal_request=withdrawal_request,
        currency_code=withdrawal_request.currency_id,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_withdrawal_finalization_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    if withdrawal_request.status == InvestorWithdrawalRequestStatus.FINALIZED:
        # Only a replay with the same idempotency key (handled above) returns the
        # earlier result; a new finalization attempt must not look successful.
        finalized_at = withdrawal_request.finalized_at
        raise LedgerConflictError(
            "This withdrawal was already finalized"
            + (f" on {to_business_time(finalized_at):%Y-%m-%d %H:%M}" if finalized_at else "")
            + ". Nothing was changed.",
            code="withdrawal_already_finalized",
        )
    if withdrawal_request.status != InvestorWithdrawalRequestStatus.REQUESTED:
        raise LedgerConflictError(
            "Withdrawal request is not pending finalization.",
            code="withdrawal_not_pending",
        )
    if not InvestorPayoutInstruction.objects.filter(
        investor_user_id=withdrawal_request.investor_user_id,
        currency=withdrawal_request.currency,
        destination_iban=withdrawal_request.destination_iban,
        status=InvestorPayoutInstructionStatus.ACTIVE,
        is_verified_usable=True,
    ).exists():
        raise LedgerConflictError(
            "The destination IBAN of this withdrawal is no longer verified. Do not pay it "
            "out. Cancel the withdrawal: the money goes back to the investor's balance.",
            code="withdrawal_destination_not_verified",
        )
    # The payout is recorded after the bank sent it.
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    currency = withdrawal_request.currency
    collection_account_identifier = _resolve_collection_account_identifier(
        currency_code=currency.code,
        supplied_identifier=command.collection_account_identifier,
    )
    finalized_at = now_utc()
    bank_operation_metadata = {REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint}
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.LENDER_WITHDRAWAL),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name="Garanta Finanzgruppe AG",
                payer_account_identifier=collection_account_identifier,
                payee_name=withdrawal_request.destination_account_name,
                payee_account_identifier=withdrawal_request.destination_iban,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="withdrawal_request",
                linked_object_id=str(withdrawal_request.id),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=finalized_at,
                notes=command.admin_notes.strip(),
                metadata=bank_operation_metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_withdrawal_finalization_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    withdrawal_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.WITHDRAWAL_PAYABLE,
        currency=currency,
        owner_type="investor",
        owner_id=str(withdrawal_request.investor_user_id),
        name=f"{currency.code} withdrawal payable {withdrawal_request.investor_user_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="lender_withdrawal_finalized",
            direction=LedgerDirection.OUT,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=finalized_at,
            received_at=_received_at_from_value_date(command.value_date),
            source_type="bank_operation",
            source_id=str(bank_operation.id),
            lender_user_id=str(withdrawal_request.investor_user_id),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key("ledger", idempotency_key),
            postings=[
                PostingCommand(
                    account=withdrawal_payable_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Withdrawal payable cleared",
                ),
                PostingCommand(
                    account=collection_cash_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Cash paid out from collection account",
                ),
            ],
            metadata={
                "bank_operation_type": BankOperationType.LENDER_WITHDRAWAL,
                "withdrawal_request_id": str(withdrawal_request.id),
            },
        )
    )
    withdrawal_request.status = InvestorWithdrawalRequestStatus.FINALIZED
    withdrawal_request.bank_operation = bank_operation
    withdrawal_request.finalization_journal_entry = journal_entry
    withdrawal_request.finalized_by_admin_id = command.actor.pk
    withdrawal_request.finalized_at = finalized_at
    withdrawal_request.bank_reference = command.bank_reference.strip()
    withdrawal_request.payment_reference = command.payment_reference.strip()
    withdrawal_request.evidence_reference = command.evidence_reference.strip()
    withdrawal_request.admin_notes = command.admin_notes.strip()
    withdrawal_request.save(
        update_fields=[
            "status",
            "bank_operation",
            "finalization_journal_entry",
            "finalized_by_admin_id",
            "finalized_at",
            "bank_reference",
            "payment_reference",
            "evidence_reference",
            "admin_notes",
            "updated_at",
        ]
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.investor_withdrawal_finalized",
            target_type="InvestorWithdrawalRequest",
            target_id=str(withdrawal_request.id),
            metadata={
                "investor_user_id": str(withdrawal_request.investor_user_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "bank_operation_id": str(bank_operation.id),
                "journal_entry_id": str(journal_entry.id),
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="InvestorWithdrawalFinalized",
            aggregate_type="InvestorWithdrawalRequest",
            aggregate_id=str(withdrawal_request.id),
            payload={
                "investor_user_id": str(withdrawal_request.investor_user_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "bank_operation_id": str(bank_operation.id),
                "journal_entry_id": str(journal_entry.id),
            },
            idempotency_key=f"withdrawal-request:{withdrawal_request.id}:finalized",
        )
    )
    investor_notices.notify_withdrawal_finalized(withdrawal_request)
    return InvestorWithdrawalFinalizeResult(withdrawal_request, bank_operation, journal_entry)


@transaction.atomic
def finalize_borrower_disbursement(
    command: FinalizeBorrowerDisbursementCommand,
) -> BorrowerDisbursementFinalizeResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Disbursement amount")
    fee_minor = _validate_nonnegative_money(
        command.fee_minor,
        currency.code,
        "BANXUM disbursement fee",
    )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    supplied_collection_account_identifier = command.collection_account_identifier.strip()
    collection_account_identifier = supplied_collection_account_identifier
    if not collection_account_identifier:
        collection_account_identifier = get_collection_account_identifier(currency.code)
    collection_account_identifier = _clean_required(
        collection_account_identifier,
        "Collection account identifier",
    )
    payee_name = _clean_required(command.payee_name, "Payee name")
    payee_account_identifier = _clean_required(
        command.payee_account_identifier,
        "Payee account identifier",
    )
    request_fingerprint = _borrower_disbursement_finalization_fingerprint(
        command,
        currency_code=currency.code,
        amount_minor=amount_minor,
        collection_account_identifier=(
            supplied_collection_account_identifier or "platform-configured-collection-account"
        ),
        idempotency_key=idempotency_key,
    )
    existing = _existing_borrower_disbursement_finalization_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        existing_loan = cast(
            Model | None,
            apps.get_model("loans", "Loan")
            .objects.select_for_update()
            .filter(id=command.loan_id)
            .first(),
        )
        if existing_loan is None:
            raise LedgerValidationError("Loan does not exist.")
        _activate_loan_after_disbursement(
            loan=existing_loan,
            actor=command.actor,
            bank_operation=existing.bank_operation,
            journal_entry=existing.journal_entry,
        )
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    loan = _locked_funded_loan_for_disbursement(
        loan_id=str(command.loan_id),
        borrower_id=str(command.borrower_id),
        currency_code=currency.code,
    )
    funded_principal_minor = int(getattr(loan, "principal_minor", 0))
    deadline = loan_closing_deadline(getattr(loan, "funding_deadline", None), currency.code)
    late = deadline is not None and command.value_date > deadline
    if late and not command.admin_notes.strip():
        raise LedgerValidationError(
            f"The bank value date is after the contractual closing deadline ({deadline}). "
            "To reconcile an actual late transfer, explain the delay in Admin notes."
        )
    deadline_evidence = {
        "closing_deadline": deadline.isoformat() if deadline else None,
        "payout_after_deadline": late,
        "late_payout_reason": command.admin_notes.strip() if late else "",
    }
    fee_bps = int(getattr(loan, "borrower_success_fee_bps", 0))
    default_fee_minor = int(
        (Decimal(funded_principal_minor) * Decimal(fee_bps) / Decimal(10_000)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )
    default_amount_minor = funded_principal_minor - default_fee_minor
    if fee_minor * 10 > funded_principal_minor:
        raise LedgerValidationError(
            "BANXUM disbursement fee must be between 0 and 10% of the funded amount."
        )
    if amount_minor + fee_minor > funded_principal_minor:
        raise LedgerValidationError(
            "Borrower transfer plus BANXUM fee cannot exceed the funded amount."
        )
    is_override = amount_minor != default_amount_minor or fee_minor != default_fee_minor
    if is_override and not command.override_note.strip():
        raise LedgerValidationError(
            "An explanation note is required to override the default disbursement amounts."
        )
    borrower_disbursement_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.BORROWER_DISBURSEMENT_PAYABLE,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} borrower disbursement payable loan {command.loan_id}",
    )
    payable_balance = _credit_balance_for_account(borrower_disbursement_account)
    if payable_balance <= 0:
        raise LedgerValidationError("Loan has no borrower disbursement payable balance.")
    if amount_minor + fee_minor > payable_balance:
        raise LedgerValidationError(
            "Borrower transfer plus BANXUM fee cannot exceed the outstanding payable balance."
        )
    if amount_minor + fee_minor != payable_balance:
        raise LedgerValidationError(
            "Borrower transfer plus BANXUM fee must clear the outstanding payable balance."
        )
    collection_cash_balance = _account_group_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.COLLECTION_CASH,
    )
    if collection_cash_balance < amount_minor:
        raise LedgerValidationError(
            "Collection cash balance is insufficient for borrower disbursement."
        )

    finalized_at = now_utc()
    bank_operation_metadata = {
        **deadline_evidence,
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(command.loan_id),
        "borrower_id": str(command.borrower_id),
        "payable_balance_before_disbursement_minor": payable_balance,
        "fee_minor": fee_minor,
        "default_amount_minor": default_amount_minor,
        "default_fee_minor": default_fee_minor,
        "amounts_overridden": is_override,
        "override_note": command.override_note.strip(),
    }
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.BORROWER_LOAN_DISBURSEMENT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name="Garanta Finanzgruppe AG",
                payer_account_identifier=collection_account_identifier,
                payee_name=payee_name,
                payee_account_identifier=payee_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="loan",
                linked_object_id=str(command.loan_id),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=finalized_at,
                notes=command.admin_notes.strip(),
                metadata=bank_operation_metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_borrower_disbursement_finalization_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    postings = [
        PostingCommand(
            account=borrower_disbursement_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=amount_minor + fee_minor,
            memo="Borrower disbursement payable cleared",
        ),
        PostingCommand(
            account=collection_cash_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=amount_minor,
            memo="Cash paid to borrower from collection account",
        ),
    ]
    if fee_minor > 0:
        garanta_revenue_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.GARANTA_ACCRUED_REVENUE,
            currency=currency,
            owner_type="garanta",
            owner_id="platform",
            name=f"{currency.code} Garanta accrued revenue",
        )
        postings.append(
            PostingCommand(
                account=garanta_revenue_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=fee_minor,
                memo="BANXUM fee recognized as revenue at borrower disbursement",
            )
        )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="borrower_loan_disbursement_finalized",
            direction=LedgerDirection.OUT,
            currency=currency.code,
            gross_amount_minor=amount_minor + fee_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=finalized_at,
            received_at=_received_at_from_value_date(command.value_date),
            source_type="bank_operation",
            source_id=str(bank_operation.id),
            borrower_id=str(command.borrower_id),
            loan_id=str(command.loan_id),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key("ledger", idempotency_key),
            postings=postings,
            tax_metadata={
                "client_money_flow_minor": amount_minor,
                "garanta_revenue_minor": fee_minor,
            },
            metadata={
                "bank_operation_type": BankOperationType.BORROWER_LOAN_DISBURSEMENT,
                **deadline_evidence,
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "payable_balance_before_disbursement_minor": payable_balance,
                "fee_minor": fee_minor,
                "default_amount_minor": default_amount_minor,
                "default_fee_minor": default_fee_minor,
                "amounts_overridden": is_override,
                "override_note": command.override_note.strip(),
            },
        )
    )
    _activate_loan_after_disbursement(
        loan=loan,
        actor=command.actor,
        bank_operation=bank_operation,
        journal_entry=journal_entry,
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.borrower_disbursement_finalized",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata={
                **deadline_evidence,
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "fee_minor": fee_minor,
                "amounts_overridden": is_override,
                "journal_entry_id": str(journal_entry.id),
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerDisbursementFinalized",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload={
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "fee_minor": fee_minor,
                "journal_entry_id": str(journal_entry.id),
            },
            idempotency_key=f"bank-operation:{bank_operation.id}:borrower-disbursement-finalized",
        )
    )
    return BorrowerDisbursementFinalizeResult(bank_operation, journal_entry)


def _validated_balance_credit_lines(
    lines: list[InvestorBalanceCreditLineCommand],
    *,
    currency_code: str,
) -> list[InvestorBalanceCreditLineCommand]:
    if not lines:
        raise LedgerValidationError("At least one investor balance credit line is required.")
    validated: list[InvestorBalanceCreditLineCommand] = []
    for line in lines:
        _lender_account_for_id(line.investor_user_id)
        amount_minor = _validate_money(
            line.amount_minor,
            currency_code,
            "Distribution line amount",
        )
        principal_minor = _validate_nonnegative_money(
            line.principal_minor,
            currency_code,
            "Distribution line principal",
        )
        interest_minor = _validate_nonnegative_money(
            line.interest_minor,
            currency_code,
            "Distribution line interest",
        )
        fee_minor = _validate_nonnegative_money(
            line.fee_minor,
            currency_code,
            "Distribution line fee",
        )
        penalty_minor = _validate_nonnegative_money(
            line.penalty_minor,
            currency_code,
            "Distribution line penalty",
        )
        if principal_minor + interest_minor + penalty_minor - fee_minor != amount_minor:
            raise LedgerValidationError(
                "Distribution line amount must equal principal plus interest plus penalty "
                "minus fee."
            )
        validated.append(
            InvestorBalanceCreditLineCommand(
                investor_user_id=str(line.investor_user_id),
                amount_minor=amount_minor,
                principal_minor=principal_minor,
                interest_minor=interest_minor,
                penalty_minor=penalty_minor,
                fee_minor=fee_minor,
                holding_id=str(line.holding_id),
                installment_id=str(line.installment_id),
                metadata=line.metadata or {},
            )
        )
    return validated


def _validated_recovery_credit_lines(
    lines: list[InvestorRecoveryCreditLineCommand],
    *,
    currency_code: str,
) -> list[InvestorRecoveryCreditLineCommand]:
    if not lines:
        raise LedgerValidationError("At least one investor recovery credit line is required.")
    validated: list[InvestorRecoveryCreditLineCommand] = []
    for line in lines:
        _lender_account_for_id(line.investor_user_id)
        amount_minor = _validate_money(
            line.amount_minor,
            currency_code,
            "Recovery line amount",
        )
        principal_minor = _validate_nonnegative_money(
            line.principal_minor,
            currency_code,
            "Recovery line principal",
        )
        contractual_interest_minor = _validate_nonnegative_money(
            line.contractual_interest_minor,
            currency_code,
            "Recovery line contractual interest",
        )
        default_interest_minor = _validate_nonnegative_money(
            line.default_interest_minor,
            currency_code,
            "Recovery line default interest",
        )
        penalties_minor = _validate_nonnegative_money(
            line.penalties_minor,
            currency_code,
            "Recovery line penalties",
        )
        other_costs_minor = _validate_nonnegative_money(
            line.other_costs_minor,
            currency_code,
            "Recovery line other costs",
        )
        if (
            principal_minor
            + contractual_interest_minor
            + default_interest_minor
            + penalties_minor
            + other_costs_minor
            != amount_minor
        ):
            raise LedgerValidationError(
                "Recovery line amount must equal its recovery category sum."
            )
        validated.append(
            InvestorRecoveryCreditLineCommand(
                investor_user_id=str(line.investor_user_id),
                amount_minor=amount_minor,
                principal_minor=principal_minor,
                contractual_interest_minor=contractual_interest_minor,
                default_interest_minor=default_interest_minor,
                penalties_minor=penalties_minor,
                other_costs_minor=other_costs_minor,
                holding_id=str(line.holding_id),
                metadata=line.metadata or {},
            )
        )
    return validated


@dataclass(frozen=True, slots=True)
class FractionReleaseLineCommand:
    investor_user_id: str
    holding_id: str
    interest_minor: int
    penalty_minor: int

    @property
    def amount_minor(self) -> int:
        return self.interest_minor + self.penalty_minor


@dataclass(frozen=True, slots=True)
class ReleaseLoanCentFractionsCommand:
    actor: Model
    loan_id: str
    currency: str
    value_date: date
    source_type: str
    source_id: str
    lines: list[FractionReleaseLineCommand]
    reason: str


@transaction.atomic
def release_loan_cent_fractions(
    command: ReleaseLoanCentFractionsCommand,
) -> list[InvestorBalanceCreditResult]:
    """Audit S5-12: pay the whole cents kept on the fractions account to the investors of a loan
    whose servicing ended without a final borrower payment (a final write-off). Internal
    movement: the fractions account to the investors' balances, one lot per investor."""
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    lines = [line for line in command.lines if line.amount_minor > 0]
    if any(line.interest_minor < 0 or line.penalty_minor < 0 for line in command.lines):
        raise LedgerValidationError("Released cents cannot be negative.")
    total = sum(line.amount_minor for line in lines)
    if total <= 0:
        return []
    fractions_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.UNDISTRIBUTED_FRACTIONS,
        currency=currency,
        name=f"{currency.code} undistributed investor cent fractions",
    )
    postings = [
        PostingCommand(
            account=fractions_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=total,
            memo="Carried cent fractions paid to the investors at the end of servicing",
        )
    ]
    for line in lines:
        postings.append(
            PostingCommand(
                account=get_or_create_ledger_account(
                    account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
                    currency=currency,
                    owner_type="investor",
                    owner_id=str(line.investor_user_id),
                    name=f"{currency.code} investor balance liability {line.investor_user_id}",
                ),
                side=LedgerPostingSide.CREDIT,
                amount_minor=line.amount_minor,
                memo="Carried cent fractions credited to investor balance",
            )
        )
    now = now_utc()
    received_at = _received_at_from_value_date(command.value_date)
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="loan_cent_fractions_released",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=total,
            net_amount_minor=total,
            booking_date=command.value_date,
            value_date=command.value_date,
            effective_at=now,
            received_at=received_at,
            source_type=command.source_type,
            source_id=command.source_id,
            loan_id=str(command.loan_id),
            idempotency_key=_derived_idempotency_key(
                "ledger-cent-fractions", f"{command.source_type}:{command.source_id}"
            ),
            postings=postings,
            tax_metadata={
                "interest_minor": sum(line.interest_minor for line in lines),
                "penalty_minor": sum(line.penalty_minor for line in lines),
            },
            metadata={"reason": command.reason, "line_count": len(lines)},
        )
    )
    # Re-audit R5-2: a replay gets the journal of the first call (the journal fingerprint covers
    # the lines); it must also get the lots of the first call, never new spendable lots.
    LedgerJournalEntry.objects.select_for_update().filter(id=journal_entry.id).first()
    existing_lots = list(
        InvestorBalanceLot.objects.filter(
            source_journal_entry=journal_entry, source_type=BalanceLotSourceType.INSTALLMENT
        )
    )
    if existing_lots:
        by_source = {str(lot.source_id): lot for lot in existing_lots}
        replayed: list[InvestorBalanceCreditResult] = []
        for index, line in enumerate(lines):
            lot = by_source.get(f"{command.source_id}:fractions:{index}")
            if (
                lot is None
                or str(lot.investor_user_id) != str(line.investor_user_id)
                or int(lot.original_amount_minor) != line.amount_minor
            ):
                raise LedgerValidationError(
                    "These carried cents were already released with other lines."
                )
            replayed.append(
                InvestorBalanceCreditResult(
                    line_index=index,
                    investor_user_id=str(line.investor_user_id),
                    amount_minor=line.amount_minor,
                    balance_lot=lot,
                )
            )
        if len(existing_lots) != len(lines):
            raise LedgerValidationError(
                "These carried cents were already released with other lines."
            )
        return replayed
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(received_at)
    credits: list[InvestorBalanceCreditResult] = []
    for index, line in enumerate(lines):
        lot = InvestorBalanceLot.objects.create(
            investor_user_id=line.investor_user_id,
            currency=currency,
            source_journal_entry=journal_entry,
            source_type=BalanceLotSourceType.INSTALLMENT,
            source_id=f"{command.source_id}:fractions:{index}",
            received_at=received_at,
            investment_deadline_at=investment_deadline_at,
            withdrawal_deadline_at=withdrawal_deadline_at,
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            return_after_days=balance_auto_return_after_days(),
            lineage=[
                {
                    "source_type": command.source_type,
                    "source_id": command.source_id,
                    "line_index": index,
                    "loan_id": str(command.loan_id),
                    "holding_id": line.holding_id,
                    "interest_minor": line.interest_minor,
                    "penalty_minor": line.penalty_minor,
                    "metadata": {"final_cents": True, "reason": command.reason},
                }
            ],
        )
        credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(line.investor_user_id),
                amount_minor=line.amount_minor,
                balance_lot=lot,
            )
        )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.loan_cent_fractions_released",
            target_type="LedgerJournalEntry",
            target_id=str(journal_entry.id),
            metadata={
                "loan_id": str(command.loan_id),
                "currency": currency.code,
                "amount_minor": total,
                "reason": command.reason,
                "balance_lot_ids": [str(credit.balance_lot.id) for credit in credits],
            },
        )
    )
    return credits


@transaction.atomic
def declare_borrower_repayment_distribution(
    command: DeclareBorrowerRepaymentDistributionCommand,
) -> BorrowerRepaymentDistributionResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Repayment amount")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    collection_account_identifier = _clean_required(
        command.collection_account_identifier,
        "Collection account identifier",
    )
    payer_name = _clean_required(command.payer_name, "Payer name")
    distribution_lines = _validated_balance_credit_lines(
        command.distribution_lines,
        currency_code=currency.code,
    )
    for label, value in (
        ("Garanta part", command.garanta_minor),
        ("Fractions kept back", command.fractions_withheld_minor),
        ("Fractions paid out", command.fractions_released_minor),
    ):
        _validate_nonnegative_money(value, currency.code, label)
    if (
        sum(line.amount_minor for line in distribution_lines)
        + command.garanta_minor
        + command.fractions_withheld_minor
        - command.fractions_released_minor
        != amount_minor
    ):
        raise LedgerValidationError(
            "Distribution line amounts must sum to the borrower repayment amount."
        )
    request_fingerprint = _borrower_repayment_distribution_fingerprint(
        DeclareBorrowerRepaymentDistributionCommand(
            actor=command.actor,
            loan_id=str(command.loan_id),
            borrower_id=str(command.borrower_id),
            amount_minor=amount_minor,
            currency=currency.code,
            booking_date=command.booking_date,
            value_date=command.value_date,
            collection_account_identifier=collection_account_identifier,
            payer_name=payer_name,
            source_type=source_type,
            source_id=source_id,
            distribution_lines=distribution_lines,
            payer_account_identifier=command.payer_account_identifier,
            bank_reference=command.bank_reference,
            payment_reference=command.payment_reference,
            evidence_reference=command.evidence_reference,
            admin_notes=command.admin_notes,
            garanta_minor=command.garanta_minor,
            fractions_withheld_minor=command.fractions_withheld_minor,
            fractions_released_minor=command.fractions_released_minor,
            # Re-audit R5-1: the split between expenses and penalty income changes the postings.
            garanta_penalty_minor=command.garanta_penalty_minor,
            idempotency_key=idempotency_key,
        ),
        currency_code=currency.code,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_borrower_repayment_distribution_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    confirmed_at = now_utc()
    bank_operation_metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(command.loan_id),
        "borrower_id": str(command.borrower_id),
        "distribution_line_count": len(distribution_lines),
    }
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.BORROWER_REPAYMENT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=payer_name,
                payer_account_identifier=command.payer_account_identifier.strip(),
                payee_name="Garanta Finanzgruppe AG",
                payee_account_identifier=collection_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="loan",
                linked_object_id=str(command.loan_id),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=confirmed_at,
                notes=command.admin_notes.strip(),
                metadata=bank_operation_metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_borrower_repayment_distribution_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    postings = [
        PostingCommand(
            account=collection_cash_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=amount_minor,
            memo="Borrower repayment received into collection account",
        )
    ]
    for line in distribution_lines:
        investor_liability_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
            currency=currency,
            owner_type="investor",
            owner_id=str(line.investor_user_id),
            name=f"{currency.code} investor balance liability {line.investor_user_id}",
        )
        postings.append(
            PostingCommand(
                account=investor_liability_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=line.amount_minor,
                memo="Borrower repayment distribution credited to investor balance",
            )
        )
    if not 0 <= command.garanta_penalty_minor <= command.garanta_minor:
        raise LedgerValidationError("Garanta's penalty part must be within the Garanta part.")
    garanta_expenses_minor = command.garanta_minor - command.garanta_penalty_minor
    if garanta_expenses_minor:
        postings.append(
            PostingCommand(
                account=get_or_create_ledger_account(
                    account_type=LedgerAccountType.GARANTA_RECOVERY_RECEIVABLE,
                    currency=currency,
                    name=f"{currency.code} Garanta recovery expenses repaid by borrowers",
                ),
                side=LedgerPostingSide.CREDIT,
                amount_minor=garanta_expenses_minor,
                memo="Recovery expenses repaid by the borrower",
            )
        )
    if command.garanta_penalty_minor:
        postings.append(
            PostingCommand(
                account=get_or_create_ledger_account(
                    account_type=LedgerAccountType.GARANTA_PENALTY_INCOME,
                    currency=currency,
                    owner_type="platform",
                    owner_id="garanta",
                    name=f"{currency.code} Garanta part of penalty X",
                ),
                side=LedgerPostingSide.CREDIT,
                amount_minor=command.garanta_penalty_minor,
                memo="Garanta's part of penalty X paid by the borrower",
            )
        )
    if command.fractions_withheld_minor or command.fractions_released_minor:
        fractions_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.UNDISTRIBUTED_FRACTIONS,
            currency=currency,
            name=f"{currency.code} undistributed investor cent fractions",
        )
        if command.fractions_withheld_minor:
            postings.append(
                PostingCommand(
                    account=fractions_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=command.fractions_withheld_minor,
                    memo="Cent fractions kept for the investors (paid out at the final payment)",
                )
            )
        if command.fractions_released_minor:
            postings.append(
                PostingCommand(
                    account=fractions_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=command.fractions_released_minor,
                    memo="Carried cent fractions paid to the investors",
                )
            )
    received_at = _received_at_from_value_date(command.value_date)
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="borrower_repayment_distributed",
            direction=LedgerDirection.IN,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=confirmed_at,
            received_at=received_at,
            source_type=source_type,
            source_id=source_id,
            borrower_id=str(command.borrower_id),
            loan_id=str(command.loan_id),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key("ledger", idempotency_key),
            postings=postings,
            tax_metadata={
                "client_money_flow_minor": amount_minor,
                "principal_minor": sum(line.principal_minor for line in distribution_lines),
                "interest_minor": sum(line.interest_minor for line in distribution_lines),
                "penalty_minor": sum(line.penalty_minor for line in distribution_lines),
                "garanta_minor": command.garanta_minor,
                "garanta_penalty_minor": command.garanta_penalty_minor,
                "fractions_withheld_minor": command.fractions_withheld_minor,
                "fractions_released_minor": command.fractions_released_minor,
            },
            metadata={
                "bank_operation_type": BankOperationType.BORROWER_REPAYMENT,
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "distribution_line_count": len(distribution_lines),
            },
        )
    )
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(received_at)
    balance_credits: list[InvestorBalanceCreditResult] = []
    for index, line in enumerate(distribution_lines):
        _validate_lot_conservation_values(
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            currency_code=currency.code,
        )
        balance_lot = InvestorBalanceLot.objects.create(
            investor_user_id=line.investor_user_id,
            currency=currency,
            source_journal_entry=journal_entry,
            source_type=BalanceLotSourceType.INSTALLMENT,
            source_id=f"{source_id}:{index}",
            received_at=received_at,
            investment_deadline_at=investment_deadline_at,
            withdrawal_deadline_at=withdrawal_deadline_at,
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            return_after_days=balance_auto_return_after_days(),
            lineage=[
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "line_index": index,
                    "loan_id": str(command.loan_id),
                    "holding_id": line.holding_id,
                    "installment_id": line.installment_id,
                    "principal_minor": line.principal_minor,
                    "interest_minor": line.interest_minor,
                    "fee_minor": line.fee_minor,
                    "metadata": line.metadata or {},
                }
            ],
        )
        balance_credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(line.investor_user_id),
                amount_minor=line.amount_minor,
                balance_lot=balance_lot,
            )
        )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.borrower_repayment_distributed",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata={
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "journal_entry_id": str(journal_entry.id),
                "balance_lot_ids": [str(credit.balance_lot.id) for credit in balance_credits],
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="BorrowerRepaymentDistributed",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload={
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "journal_entry_id": str(journal_entry.id),
                "balance_lot_ids": [str(credit.balance_lot.id) for credit in balance_credits],
            },
            idempotency_key=f"bank-operation:{bank_operation.id}:borrower-repayment-distributed",
        )
    )
    return BorrowerRepaymentDistributionResult(
        bank_operation=bank_operation,
        journal_entry=journal_entry,
        balance_credits=balance_credits,
    )


@transaction.atomic
def declare_recovery_distribution(
    command: DeclareRecoveryDistributionCommand,
) -> RecoveryDistributionResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    net_received_minor = _validate_money(
        command.net_received_minor,
        currency.code,
        "Net recovery received amount",
    )
    recovery_fee_minor = _validate_nonnegative_money(
        command.recovery_fee_minor,
        currency.code,
        "Recovery fee amount",
    )
    third_party_costs_from_received_minor = _validate_nonnegative_money(
        command.third_party_costs_from_received_minor,
        currency.code,
        "Third-party recovery costs from received funds",
    )
    net_available_minor = (
        net_received_minor - recovery_fee_minor - third_party_costs_from_received_minor
    )
    _validate_money(
        net_available_minor,
        currency.code,
        "Net recovery amount available for investor distribution",
    )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    collection_account_identifier = _clean_required(
        command.collection_account_identifier,
        "Collection account identifier",
    )
    payer_name = _clean_required(command.payer_name, "Payer name")
    distribution_lines = _validated_recovery_credit_lines(
        command.distribution_lines,
        currency_code=currency.code,
    )
    if sum(line.amount_minor for line in distribution_lines) != net_available_minor:
        raise LedgerValidationError(
            "Recovery distribution lines must sum to the net amount available."
        )
    request_fingerprint = _recovery_distribution_fingerprint(
        DeclareRecoveryDistributionCommand(
            actor=command.actor,
            loan_id=str(command.loan_id),
            borrower_id=str(command.borrower_id),
            net_received_minor=net_received_minor,
            recovery_fee_minor=recovery_fee_minor,
            third_party_costs_from_received_minor=third_party_costs_from_received_minor,
            currency=currency.code,
            booking_date=command.booking_date,
            value_date=command.value_date,
            collection_account_identifier=collection_account_identifier,
            payer_name=payer_name,
            source_type=source_type,
            source_id=source_id,
            distribution_lines=distribution_lines,
            payer_account_identifier=command.payer_account_identifier,
            bank_reference=command.bank_reference,
            payment_reference=command.payment_reference,
            evidence_reference=command.evidence_reference,
            admin_notes=command.admin_notes,
            idempotency_key=idempotency_key,
        ),
        currency_code=currency.code,
        net_received_minor=net_received_minor,
        recovery_fee_minor=recovery_fee_minor,
        third_party_costs_from_received_minor=third_party_costs_from_received_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_recovery_distribution_for_idempotency(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )

    confirmed_at = now_utc()
    bank_operation_metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "loan_id": str(command.loan_id),
        "borrower_id": str(command.borrower_id),
        "distribution_line_count": len(distribution_lines),
        "recovery_fee_minor": recovery_fee_minor,
        "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
    }
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.BORROWER_REPAYMENT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=net_received_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=payer_name,
                payer_account_identifier=command.payer_account_identifier.strip(),
                payee_name="Garanta Finanzgruppe AG",
                payee_account_identifier=collection_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="loan_recovery_event",
                linked_object_id=str(command.source_id),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=confirmed_at,
                notes=command.admin_notes.strip(),
                metadata=bank_operation_metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_recovery_distribution_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    postings = [
        PostingCommand(
            account=collection_cash_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=net_received_minor,
            memo="Recovery payment received into collection account",
        )
    ]
    for line in distribution_lines:
        investor_liability_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
            currency=currency,
            owner_type="investor",
            owner_id=str(line.investor_user_id),
            name=f"{currency.code} investor balance liability {line.investor_user_id}",
        )
        postings.append(
            PostingCommand(
                account=investor_liability_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=line.amount_minor,
                memo="Recovery distribution credited to investor balance",
            )
        )
    if recovery_fee_minor > 0:
        platform_fee_revenue_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.PLATFORM_FEE_REVENUE,
            currency=currency,
            owner_type="garanta",
            owner_id="platform",
            name=f"{currency.code} platform fee revenue",
        )
        postings.append(
            PostingCommand(
                account=platform_fee_revenue_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=recovery_fee_minor,
                memo="Garanta recovery fee revenue",
            )
        )
    if third_party_costs_from_received_minor > 0:
        recovery_cost_payable_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.RECOVERY_DISTRIBUTION_PAYABLE,
            currency=currency,
            owner_type="loan",
            owner_id=str(command.loan_id),
            name=f"{currency.code} recovery cost payable {command.loan_id}",
        )
        postings.append(
            PostingCommand(
                account=recovery_cost_payable_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=third_party_costs_from_received_minor,
                memo="Recovery costs payable from received funds",
            )
        )
    received_at = _received_at_from_value_date(command.value_date)
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="loan_recovery_distributed",
            direction=LedgerDirection.IN,
            currency=currency.code,
            gross_amount_minor=net_received_minor,
            net_amount_minor=net_available_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=confirmed_at,
            received_at=received_at,
            source_type=source_type,
            source_id=source_id,
            borrower_id=str(command.borrower_id),
            loan_id=str(command.loan_id),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key("ledger", idempotency_key),
            postings=postings,
            tax_metadata={
                "client_money_flow_minor": net_available_minor,
                "recovery_fee_revenue_minor": recovery_fee_minor,
                "third_party_costs_from_received_minor": (third_party_costs_from_received_minor),
                "principal_minor": sum(line.principal_minor for line in distribution_lines),
                "contractual_interest_minor": sum(
                    line.contractual_interest_minor for line in distribution_lines
                ),
                "default_interest_minor": sum(
                    line.default_interest_minor for line in distribution_lines
                ),
                "penalties_minor": sum(line.penalties_minor for line in distribution_lines),
                "other_costs_minor": sum(line.other_costs_minor for line in distribution_lines),
            },
            metadata={
                REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "bank_operation_type": BankOperationType.BORROWER_REPAYMENT,
                "bank_operation_subtype": "loan_recovery",
                "loan_id": str(command.loan_id),
                "borrower_id": str(command.borrower_id),
                "distribution_line_count": len(distribution_lines),
                "recovery_fee_minor": recovery_fee_minor,
                "third_party_costs_from_received_minor": (third_party_costs_from_received_minor),
            },
        )
    )
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(received_at)
    balance_credits: list[InvestorBalanceCreditResult] = []
    for index, line in enumerate(distribution_lines):
        _validate_lot_conservation_values(
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            currency_code=currency.code,
        )
        balance_lot = InvestorBalanceLot.objects.create(
            investor_user_id=line.investor_user_id,
            currency=currency,
            source_journal_entry=journal_entry,
            source_type=BalanceLotSourceType.RECOVERY_DISTRIBUTION,
            source_id=f"{source_id}:{index}",
            received_at=received_at,
            investment_deadline_at=investment_deadline_at,
            withdrawal_deadline_at=withdrawal_deadline_at,
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            return_after_days=balance_auto_return_after_days(),
            lineage=[
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "line_index": index,
                    "loan_id": str(command.loan_id),
                    "holding_id": line.holding_id,
                    "principal_minor": line.principal_minor,
                    "contractual_interest_minor": line.contractual_interest_minor,
                    "default_interest_minor": line.default_interest_minor,
                    "penalties_minor": line.penalties_minor,
                    "other_costs_minor": line.other_costs_minor,
                    "metadata": line.metadata or {},
                }
            ],
        )
        balance_credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(line.investor_user_id),
                amount_minor=line.amount_minor,
                balance_lot=balance_lot,
            )
        )
    actor_ref = actor_ref_for_user(command.actor)
    audit_payload = {
        "loan_id": str(command.loan_id),
        "borrower_id": str(command.borrower_id),
        "currency": currency.code,
        "net_received_minor": net_received_minor,
        "net_available_minor": net_available_minor,
        "recovery_fee_minor": recovery_fee_minor,
        "third_party_costs_from_received_minor": third_party_costs_from_received_minor,
        "journal_entry_id": str(journal_entry.id),
        "balance_lot_ids": [str(credit.balance_lot.id) for credit in balance_credits],
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.loan_recovery_distributed",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata=audit_payload,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="LoanRecoveryDistributed",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload=audit_payload,
            idempotency_key=f"bank-operation:{bank_operation.id}:loan-recovery-distributed",
        )
    )
    return RecoveryDistributionResult(
        bank_operation=bank_operation,
        journal_entry=journal_entry,
        balance_credits=balance_credits,
    )


@transaction.atomic
def cancel_investor_withdrawal(
    command: CancelInvestorWithdrawalCommand,
) -> InvestorWithdrawalCancelResult:
    _require_admin_actor(command.actor)
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    withdrawal_request = (
        InvestorWithdrawalRequest.objects.select_for_update()
        .filter(id=command.withdrawal_request_id)
        .first()
    )
    if withdrawal_request is None:
        raise LedgerValidationError("Withdrawal request does not exist.")
    amount_minor = _validate_money(
        withdrawal_request.amount_minor,
        withdrawal_request.currency_id,
        "Withdrawal amount",
    )
    cancellation_fingerprint = _withdrawal_cancellation_fingerprint(
        command,
        withdrawal_request=withdrawal_request,
        currency_code=withdrawal_request.currency_id,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing_cancellation_key = cast(dict[str, Any], withdrawal_request.metadata).get(
        CANCELLATION_IDEMPOTENCY_METADATA_KEY
    )
    if withdrawal_request.status == InvestorWithdrawalRequestStatus.CANCELLED:
        if (
            withdrawal_request.cancellation_journal_entry is not None
            and existing_cancellation_key == idempotency_key
        ):
            stored_fingerprint = cast(dict[str, Any], withdrawal_request.metadata).get(
                CANCELLATION_FINGERPRINT_METADATA_KEY
            )
            if stored_fingerprint and stored_fingerprint != cancellation_fingerprint:
                raise LedgerValidationError(
                    "Idempotency key was already used for a different request."
                )
            return InvestorWithdrawalCancelResult(
                withdrawal_request,
                withdrawal_request.cancellation_journal_entry,
            )
        raise LedgerValidationError("Withdrawal request is not pending cancellation.")
    if withdrawal_request.status != InvestorWithdrawalRequestStatus.REQUESTED:
        raise LedgerValidationError("Only requested withdrawals can be cancelled.")
    if withdrawal_request.request_journal_entry is None:
        raise LedgerValidationError("Withdrawal request has no reservation journal entry.")

    currency = withdrawal_request.currency
    cancelled_at = now_utc()
    value_date = to_business_time(cancelled_at).date()
    _restore_lots_from_withdrawal_allocations(
        withdrawal_request=withdrawal_request,
        currency=currency,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=str(withdrawal_request.investor_user_id),
        name=f"{currency.code} investor balance liability {withdrawal_request.investor_user_id}",
    )
    withdrawal_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.WITHDRAWAL_PAYABLE,
        currency=currency,
        owner_type="investor",
        owner_id=str(withdrawal_request.investor_user_id),
        name=f"{currency.code} withdrawal payable {withdrawal_request.investor_user_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="investor_withdrawal_cancelled",
            direction=LedgerDirection.IN,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=cancelled_at,
            received_at=cancelled_at,
            source_type="withdrawal_request",
            source_id=str(withdrawal_request.id),
            lender_user_id=str(withdrawal_request.investor_user_id),
            idempotency_key=_derived_idempotency_key("ledger-withdrawal-cancel", idempotency_key),
            reversal_of=withdrawal_request.request_journal_entry,
            postings=[
                PostingCommand(
                    account=withdrawal_payable_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Withdrawal payable released",
                ),
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Investor balance restored after withdrawal cancellation",
                ),
            ],
            metadata={
                "withdrawal_request_id": str(withdrawal_request.id),
                "cancellation_reason": command.reason.strip(),
            },
        )
    )
    metadata = dict(withdrawal_request.metadata)
    metadata[CANCELLATION_FINGERPRINT_METADATA_KEY] = cancellation_fingerprint
    metadata[CANCELLATION_IDEMPOTENCY_METADATA_KEY] = idempotency_key
    withdrawal_request.status = InvestorWithdrawalRequestStatus.CANCELLED
    withdrawal_request.cancellation_journal_entry = journal_entry
    withdrawal_request.cancelled_by_admin_id = command.actor.pk
    withdrawal_request.cancelled_at = cancelled_at
    withdrawal_request.cancellation_reason = command.reason.strip()
    withdrawal_request.metadata = metadata
    withdrawal_request.save(
        update_fields=[
            "status",
            "cancellation_journal_entry",
            "cancelled_by_admin_id",
            "cancelled_at",
            "cancellation_reason",
            "metadata",
            "updated_at",
        ]
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.investor_withdrawal_cancelled",
            target_type="InvestorWithdrawalRequest",
            target_id=str(withdrawal_request.id),
            metadata={
                "investor_user_id": str(withdrawal_request.investor_user_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "journal_entry_id": str(journal_entry.id),
                "reason": command.reason.strip(),
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="InvestorWithdrawalCancelled",
            aggregate_type="InvestorWithdrawalRequest",
            aggregate_id=str(withdrawal_request.id),
            payload={
                "investor_user_id": str(withdrawal_request.investor_user_id),
                "currency": currency.code,
                "amount_minor": amount_minor,
                "journal_entry_id": str(journal_entry.id),
                "reason": command.reason.strip(),
            },
            idempotency_key=f"withdrawal-request:{withdrawal_request.id}:cancelled",
        )
    )
    investor_notices.notify_withdrawal_cancelled(withdrawal_request)
    if withdrawal_request.is_forced:
        # Audit S3-3: the money is on the balance again. A cancelled "send again" opens its
        # failed return again (no automatic retry); any other forced return is requested again
        # by the next scan, also on the same day (new attempt key).
        from backend.apps.ledger import return_failures

        return_failures.reopen_failure_after_cancelled_resend(
            actor=command.actor, withdrawal_request=withdrawal_request
        )
    return InvestorWithdrawalCancelResult(withdrawal_request, journal_entry)


FORCED_RETURN_RULE_DEFAULT_ACCOUNT = "default_return_account"
FORCED_RETURN_RULE_DEPOSIT_PROVEN = "deposit_proven"
FORCED_RETURN_RULE_ADMIN_VERIFIED = "admin_verified"


def _forced_return_payout_instruction(
    *,
    investor_user_id: str,
    currency: Currency,
) -> tuple[InvestorPayoutInstruction, dict[str, Any]] | None:
    """Choose where a forced return goes, and why.

    The investor's default return account in the currency (U33-DEC-05). The platform keeps
    one for every currency with a verified account, so the rules below only apply to data
    that lost its default.
    """
    default = (
        InvestorPayoutInstruction.objects.filter(
            investor_user_id=investor_user_id,
            currency=currency,
            status=InvestorPayoutInstructionStatus.ACTIVE,
            is_verified_usable=True,
            is_default_return=True,
        )
        .order_by("-verified_at", "-id")
        .first()
    )
    if default is not None:
        return default, {
            "rule": FORCED_RETURN_RULE_DEFAULT_ACCOUNT,
            "payout_instruction_id": str(default.id),
            "destination_iban": default.destination_iban,
            "reason": "Default return account of the investor in this currency.",
        }
    return _platform_return_choice(investor_user_id=investor_user_id, currency=currency)


def _platform_return_choice(
    *,
    investor_user_id: str,
    currency: Currency,
) -> tuple[InvestorPayoutInstruction, dict[str, Any]] | None:
    """The platform's pick when the investor has no default return account (PAY-DEC-022).

    1. The verified IBAN of this investor that most recently sent an incoming deposit
       (the transfer proves the investor controls the account).
    2. Otherwise the IBAN an admin verified most recently.
    """
    candidates = list(
        InvestorPayoutInstruction.objects.filter(
            investor_user_id=investor_user_id,
            currency=currency,
            status=InvestorPayoutInstructionStatus.ACTIVE,
            is_verified_usable=True,
        ).order_by("-verified_at", "-created_at", "-id")
    )
    if not candidates:
        return None
    by_iban = {candidate.destination_iban: candidate for candidate in reversed(candidates)}
    latest_deposit = (
        BankOperation.objects.filter(
            operation_type=BankOperationType.LENDER_DEPOSIT,
            linked_object_type="investor",
            linked_object_id=str(investor_user_id),
            payer_account_identifier__in=list(by_iban),
        )
        .exclude(status=BankOperationStatus.RETURNED)
        .order_by("-value_date", "-confirmed_at", "-id")
        .first()
    )
    if latest_deposit is not None:
        instruction = by_iban[str(latest_deposit.payer_account_identifier)]
        return instruction, {
            "rule": FORCED_RETURN_RULE_DEPOSIT_PROVEN,
            "payout_instruction_id": str(instruction.id),
            "destination_iban": instruction.destination_iban,
            "deposit_bank_operation_id": str(latest_deposit.id),
            "deposit_value_date": latest_deposit.value_date.isoformat(),
            "reason": (
                "Most recent incoming deposit came from this IBAN "
                f"(value date {latest_deposit.value_date.isoformat()})."
            ),
        }
    instruction = candidates[0]
    return instruction, {
        "rule": FORCED_RETURN_RULE_ADMIN_VERIFIED,
        "payout_instruction_id": str(instruction.id),
        "destination_iban": instruction.destination_iban,
        "verified_at": instruction.verified_at.isoformat() if instruction.verified_at else "",
        "reason": "No deposit came from a verified IBAN. Most recently verified IBAN used.",
    }


# What an ageing notice says (18.4, Q01). Reminders come 14, 10 and 3 days before the scheduled
# return date; the notices from the return date on go out only when there is no usable account.
AGEING_NOTICE_REMINDER = "reminder"
AGEING_NOTICE_RETURN_BLOCKED = "return_blocked"
# U33-DEC-04: the day-60 notice no longer announces a penalty (the key is kept for history).
AGEING_NOTICE_LEGAL_LIMIT = "penalty_warning"
AGEING_NOTICE_TEMPLATE_KEYS = {
    AGEING_NOTICE_REMINDER: "balance.return_notice.v1",
    AGEING_NOTICE_RETURN_BLOCKED: "balance.return_blocked.v2",
    AGEING_NOTICE_LEGAL_LIMIT: "balance.legal_limit.v2",
}


def _record_balance_ageing_notice(
    *,
    actor: Model,
    lot: InvestorBalanceLot,
    schedule: BalanceReturnSchedule,
    kind: str,
    key_suffix: str,
    as_of: datetime,
    return_iban: str,
    days_before: int | None = None,
) -> bool:
    idempotency_key = f"balance-lot:{lot.id}:{key_suffix}"
    if DomainEvent.objects.filter(idempotency_key=idempotency_key).exists():
        return False
    today = business_date(as_of)
    payload = {
        "investor_user_id": str(lot.investor_user_id),
        "currency": lot.currency_id,
        "lot_id": str(lot.id),
        "amount_minor": lot.available_amount_minor,
        "day": schedule.holding_day(today),
        "kind": kind,
        "days_before_return": days_before,
        "as_of": as_of.isoformat(),
        "withdrawal_deadline_at": lot.withdrawal_deadline_at.isoformat(),
        "auto_return_after_days": schedule.return_after_days,
        "last_day": schedule.last_day.isoformat(),
        "return_date": schedule.return_date.isoformat(),
        "legal_limit_date": schedule.legal_limit_date.isoformat(),
        "has_usable_iban": bool(return_iban),
    }
    record_domain_event(
        DomainEventCommand(
            event_type="BalanceAgeingReminderDue",
            aggregate_type="InvestorBalanceLot",
            aggregate_id=str(lot.id),
            payload=payload,
            idempotency_key=idempotency_key,
        )
    )
    subject, body_text = _balance_ageing_notice_email(
        lot=lot, schedule=schedule, kind=kind, return_iban=return_iban, today=today
    )
    _enqueue_investor_email(
        investor_user_id=str(lot.investor_user_id),
        topic="email.balance_ageing_reminder",
        subject=subject,
        body_text=body_text,
        template_key=AGEING_NOTICE_TEMPLATE_KEYS[kind],
        idempotency_key=f"email:{idempotency_key}",
        metadata=payload,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(actor),
            action="ledger.balance_ageing_reminder_due",
            target_type="InvestorBalanceLot",
            target_id=str(lot.id),
            metadata=payload,
        )
    )
    return True


def _legal_limit_sentence(*, when: str) -> str:
    """U33-DEC-04: no daily penalty and no frozen account after the legal limit."""
    return (
        f"If the money is still on your balance {when}, it stays there until we can return "
        "it, and you cannot invest it. There is no penalty."
    )


def _balance_ageing_notice_email(
    *,
    lot: InvestorBalanceLot,
    schedule: BalanceReturnSchedule,
    kind: str,
    return_iban: str,
    today: date,
) -> tuple[str, str]:
    """Subject and text of one ageing notice (Q01: day 56 last day, return on day 57)."""
    brand = settings.PLATFORM_BRAND_NAME
    operator = settings.LEGAL_OPERATOR_NAME
    currency = str(lot.currency_id)
    amount = format_amount_minor(lot.available_amount_minor, currency)
    last_day = schedule.last_day.isoformat()
    return_date = schedule.return_date.isoformat()
    legal_deadline = schedule.legal_limit_date.isoformat()
    no_iban = f"{operator} has no verified bank account in your name for {currency}."
    after_legal_limit = f"after {legal_deadline} (the 60-day legal limit)"
    if kind == AGEING_NOTICE_RETURN_BLOCKED:
        return (
            "Urgent: add a verified bank account so we can return your money",
            f"{amount} of your {brand} {currency} balance was not invested in time, so it "
            f"must go back to your bank. {no_iban}\n\n"
            "Add a verified bank account so we can return your money. Until then the money "
            f"stays on your balance, and you cannot {_invest_or_exchange()} it.\n\n"
            f"{_legal_limit_sentence(when=after_legal_limit)}",
        )
    if kind == AGEING_NOTICE_LEGAL_LIMIT:
        return (
            "Today is the 60-day limit: add a bank account today",
            f"{amount} of your {brand} {currency} balance reaches the 60-day legal limit "
            f"today, {legal_deadline}. It must go back to your bank, but {no_iban}\n\n"
            "Add a bank account in your name today so we can return your money. The 60-day "
            "limit cannot be extended. Until we can return it, the money stays on your "
            "balance and you cannot invest it. There is no penalty.\n\n"
            "Your portfolio, documents, tax information statements, notices and messages "
            "stay available.",
        )
    invest_until = (schedule.last_day - timedelta(days=1)).isoformat()
    destination = (
        f"On {return_date} we start the return of what is left to your verified bank account "
        f"({masked_iban(return_iban)}). Our team sends the transfer by hand."
        if return_iban
        else f"{no_iban} We need one to return your money: add a bank account in your name."
    )
    days_left = (schedule.return_date - today).days
    return (
        f"Reminder: money not invested goes back to your bank on {return_date}",
        f"Your {brand} {currency} balance has {amount} that is not invested. It goes back to "
        f"your bank in {days_left} day{'s' if days_left != 1 else ''}.\n\n"
        f"Until {invest_until} you can "
        f"{'invest eligible money or exchange it' if _fx_enabled() else 'invest eligible money'}. "
        f"On {last_day} you can only withdraw it, until the end of the day "
        f"(Europe/Zurich).\n\n{destination}",
    )


def _balance_ageing_reminder_key_for_lot_id(lot_id: str, day: int) -> str:
    return f"balance-lot:{lot_id}:ageing-reminder-day:{day}"


def _return_notice_key_suffix(days_before: int) -> str:
    return f"return-notice:{days_before}"


def _due_return_notice(
    *,
    lot: InvestorBalanceLot,
    schedule: BalanceReturnSchedule,
    as_of: datetime,
    notice_days: tuple[int, ...],
) -> int | None:
    """The notice (days before the return) that is due now, or None (Q01).

    Only the closest passed notice goes out, so a missed scan does not send three at once;
    notices dated before the lot existed are not sent (FX proceeds), nor one already sent
    for an FX lot's source.
    """
    today = business_date(as_of)
    received = business_date(lot.received_at)
    passed = [
        days
        for days in notice_days
        if schedule.return_date - timedelta(days=days) <= today
        and schedule.return_date - timedelta(days=days) >= received
    ]
    if not passed:
        return None
    days_before = min(passed)
    suffix = _return_notice_key_suffix(days_before)
    keys = [f"balance-lot:{lot.id}:{suffix}"] + [
        f"balance-lot:{source_id}:{suffix}" for source_id in _source_lot_ids(lot)
    ]
    closer = [days for days in notice_days if days < days_before]
    keys += [f"balance-lot:{lot.id}:{_return_notice_key_suffix(days)}" for days in closer]
    if DomainEvent.objects.filter(idempotency_key__in=keys).exists():
        return None
    return days_before


def _return_blocked_notice_day(
    *,
    lot: InvestorBalanceLot,
    schedule: BalanceReturnSchedule,
    as_of: datetime,
) -> int | None:
    """Notice day for money that is due back but has no usable IBAN, or None.

    The return date gets the urgent "add a verified bank account" notice; day 60 (the legal
    limit) gets the last notice. A missed scan sends only the latest of them.
    """
    holding_day = schedule.holding_day(business_date(as_of))
    first_due_day = schedule.holding_day(schedule.return_date)
    due_days = [
        day
        for day in {first_due_day, BALANCE_HOLDING_LIMIT_DAYS}
        if day <= min(holding_day, BALANCE_HOLDING_LIMIT_DAYS)
    ]
    if not due_days:
        return None
    day = max(due_days)
    keys = [
        _balance_ageing_reminder_key_for_lot_id(lot_id, day)
        for lot_id in [str(lot.id), *_source_lot_ids(lot)]
    ]
    if DomainEvent.objects.filter(idempotency_key__in=keys).exists():
        return None
    return day


def _source_lot_ids(lot: InvestorBalanceLot) -> list[str]:
    lot_ids: list[str] = []
    for entry in cast(list[dict[str, Any]], lot.lineage or []):
        for allocation in entry.get("source_lot_allocations", []) or []:
            lot_id = allocation.get("lot_id") if isinstance(allocation, dict) else None
            if lot_id:
                lot_ids.append(str(lot_id))
    return lot_ids


def _forced_withdrawal_request_fingerprint(
    *,
    actor_id: str,
    investor_user_id: str,
    currency_code: str,
    amount_minor: int,
    destination_iban: str,
    payout_instruction_id: str,
    lot_ids: list[str],
    idempotency_key: str,
) -> str:
    return _stable_json_fingerprint(
        {
            "actor_id": actor_id,
            "investor_user_id": investor_user_id,
            "currency": currency_code,
            "amount_minor": amount_minor,
            "destination_iban": destination_iban,
            "payout_instruction_id": payout_instruction_id,
            "lot_ids": lot_ids,
            "idempotency_key": idempotency_key,
        }
    )


def _forced_withdrawal_lots_for_update(
    *,
    investor_user_id: str,
    currency: Currency,
    lot_ids: list[str],
    as_of: datetime,
    scheduler: BalanceScheduler,
) -> list[InvestorBalanceLot]:
    lots = list(
        InvestorBalanceLot.objects.select_for_update()
        .filter(
            id__in=lot_ids,
            investor_user_id=investor_user_id,
            currency=currency,
            status__in=[BalanceLotStatus.AVAILABLE, BalanceLotStatus.PENALTY_MODE],
            available_amount_minor__gt=0,
        )
        .order_by(*BALANCE_LOT_CONSUMPTION_ORDER)
    )
    if len(lots) != len(set(lot_ids)) or not all(
        balance_return_is_due(schedule=scheduler.schedule(lot), as_of=as_of) for lot in lots
    ):
        raise LedgerValidationError(
            "A forced withdrawal can only take balance lots that are due to go back to the bank."
        )
    return lots


def _return_timing(
    *,
    lots: list[InvestorBalanceLot],
    scheduler: BalanceScheduler,
    as_of: datetime,
) -> dict[str, Any]:
    """When the team sends a return and when the bank should debit Garanta's account (Q01).

    The transfer is sent on the return date before the bank's cut-off. A request made after
    the cut-off, or after the return date (a missed scan), moves the order to the next
    settlement day; the expected debit then follows the bank's processing days.
    """
    schedules = [scheduler.schedule(lot) for lot in lots]
    oldest = min(schedules, key=lambda schedule: schedule.day_zero)
    calendar = scheduler.calendars.for_currency(str(lots[0].currency_id))
    send_before = return_order_deadline(oldest.return_date, scheduler.cutoff)
    business_now = to_business_time(as_of)
    order_day = max(oldest.return_date, business_now.date())
    if business_now >= return_order_deadline(order_day, scheduler.cutoff):
        order_day += timedelta(days=1)
    if calendar is not None:
        order_day = calendar.add(order_day, 0)
        expected_debit = calendar.add(order_day, scheduler.processing_business_days)
    else:
        expected_debit = order_day + timedelta(days=scheduler.processing_business_days)
    latest_debit = min(schedule.latest_debit_date for schedule in schedules)
    return {
        "return_date": oldest.return_date.isoformat(),
        "send_before": send_before.isoformat(),
        "order_day": order_day.isoformat(),
        "expected_debit_date": expected_debit.isoformat(),
        "latest_debit_date": latest_debit.isoformat(),
        "legal_limit_date": min(item.legal_limit_date for item in schedules).isoformat(),
        "debit_after_latest_day": expected_debit > latest_debit,
    }


def _create_forced_withdrawal_request(
    *,
    actor: Model,
    investor_user_id: str,
    currency: Currency,
    amount_minor: int,
    payout_instruction: InvestorPayoutInstruction,
    destination_selection: dict[str, Any],
    lot_ids: list[str],
    as_of: datetime,
    scheduler: BalanceScheduler,
    extra_metadata: dict[str, Any] | None = None,
    key_suffix: str = "",
) -> InvestorWithdrawalRequest:
    amount_minor = _validate_money(amount_minor, currency.code, "Forced withdrawal amount")
    destination_iban = _clean_iban(payout_instruction.destination_iban)
    key_material = (
        f"{investor_user_id}:{currency.code}:{business_date(as_of).isoformat()}:"
        f"{':'.join(lot_ids)}{key_suffix}"
    )
    attempt = 0
    while True:
        idempotency_key = _derived_idempotency_key(
            "forced-withdrawal",
            key_material if attempt == 0 else f"{key_material}:attempt:{attempt}",
        )
        request_fingerprint = _forced_withdrawal_request_fingerprint(
            actor_id=str(actor.pk),
            investor_user_id=investor_user_id,
            currency_code=currency.code,
            amount_minor=amount_minor,
            destination_iban=destination_iban,
            payout_instruction_id=str(payout_instruction.id),
            lot_ids=lot_ids,
            idempotency_key=idempotency_key,
        )
        existing = InvestorWithdrawalRequest.objects.filter(idempotency_key=idempotency_key).first()
        if existing is None:
            break
        if existing.status != InvestorWithdrawalRequestStatus.CANCELLED:
            _assert_fingerprint_matches(
                stored_metadata=cast(dict[str, Any], existing.metadata),
                expected_fingerprint=request_fingerprint,
            )
            return existing
        # Audit S3-3: a cancelled return gave its lots back, so it is not the result of this
        # day's return. The money due back gets a new request under the next attempt key.
        attempt += 1
    # A forced return takes exactly the lots due back, never the investor's other money.
    lots = _forced_withdrawal_lots_for_update(
        investor_user_id=investor_user_id,
        currency=currency,
        lot_ids=lot_ids,
        as_of=as_of,
        scheduler=scheduler,
    )
    if sum(lot.available_amount_minor for lot in lots) != amount_minor:
        raise LedgerValidationError(
            "Forced withdrawal amount must equal the remaining amount of its overdue lots."
        )
    timing = _return_timing(lots=lots, scheduler=scheduler, as_of=as_of)
    return_after_days = min(lot.return_after_days for lot in lots)
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "payout_instruction_id": str(payout_instruction.id),
        "destination_selection": destination_selection,
        "forced_withdrawal_lot_ids": lot_ids,
        "generated_by": "balance_ageing_scan",
        **({"return_attempt": attempt + 1} if attempt else {}),
        "auto_return_after_days": return_after_days,
        "return_timing": timing,
        **(extra_metadata or {}),
    }
    try:
        withdrawal_request = InvestorWithdrawalRequest.objects.create(
            investor_user_id=investor_user_id,
            amount_minor=amount_minor,
            currency=currency,
            destination_iban=destination_iban,
            destination_account_name=payout_instruction.destination_account_name,
            requested_by_user_id=actor.pk,
            requested_at=as_of,
            is_forced=True,
            notes=(
                "Automatic return generated by the balance ageing scan: the money was not "
                f"invested by day {return_after_days} (60-day legal limit). Send the transfer "
                f"before {timing['send_before'][11:16]} on {timing['order_day']} "
                f"(Europe/Zurich) so the bank debits by {timing['latest_debit_date']}. "
                f"Destination: {destination_selection.get('reason', '')}"
            ),
            metadata=metadata,
            idempotency_key=idempotency_key,
        )
    except IntegrityError:
        existing_after_race = _existing_withdrawal_request_for_idempotency(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    allocations = _consume_lots_for_withdrawal(
        lots=lots,
        amount_minor=amount_minor,
        currency_code=currency.code,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=investor_user_id,
        name=f"{currency.code} investor balance liability {investor_user_id}",
    )
    withdrawal_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.WITHDRAWAL_PAYABLE,
        currency=currency,
        owner_type="investor",
        owner_id=investor_user_id,
        name=f"{currency.code} withdrawal payable {investor_user_id}",
    )
    value_date = business_date(as_of)
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=actor,
            event_type="forced_withdrawal_requested",
            direction=LedgerDirection.OUT,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type="withdrawal_request",
            source_id=str(withdrawal_request.id),
            lender_user_id=investor_user_id,
            idempotency_key=_derived_idempotency_key(
                "ledger-forced-withdrawal-request",
                idempotency_key,
            ),
            postings=[
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Investor balance liability reserved for forced withdrawal",
                ),
                PostingCommand(
                    account=withdrawal_payable_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Forced withdrawal payable created",
                ),
            ],
            metadata={
                "withdrawal_request_id": str(withdrawal_request.id),
                "payout_instruction_id": str(payout_instruction.id),
            },
        )
    )
    withdrawal_request.request_journal_entry = journal_entry
    withdrawal_request.lot_allocations = allocations
    withdrawal_request.save(
        update_fields=["request_journal_entry", "lot_allocations", "updated_at"]
    )
    event_metadata = {
        "investor_user_id": investor_user_id,
        "currency": currency.code,
        "amount_minor": amount_minor,
        "withdrawal_request_id": str(withdrawal_request.id),
        "journal_entry_id": str(journal_entry.id),
        "payout_instruction_id": str(payout_instruction.id),
        "destination_selection": destination_selection,
        "lot_allocations": allocations,
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(actor),
            action="ledger.forced_withdrawal_requested",
            target_type="InvestorWithdrawalRequest",
            target_id=str(withdrawal_request.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="ForcedWithdrawalRequested",
            aggregate_type="InvestorWithdrawalRequest",
            aggregate_id=str(withdrawal_request.id),
            payload=event_metadata,
            idempotency_key=f"withdrawal-request:{withdrawal_request.id}:forced-requested",
        )
    )
    return withdrawal_request


@transaction.atomic
def run_balance_ageing_scan(command: RunBalanceAgeingScanCommand) -> BalanceAgeingScanResult:
    """Daily scan of money not invested (18.4, Q01/Q02).

    - Notices 14, 10 and 3 days before each lot's return date.
    - From the return date: a return request to the default return account (the team sends
      it by hand before the cut-off); without a usable account, urgent notices instead.
    - Lots of a failed return wait for the team (no automatic retry): daily notices to the
      investor and compliance escalation (``ledger.return_failures``).
    - Compliance alerts when money reaches day 59 and its return transfer is not marked as made.
    """
    _require_admin_actor(command.actor)
    as_of = command.as_of or now_utc()
    to_business_time(as_of)
    if not command.dry_run and as_of > now_utc():
        raise LedgerValidationError(
            "A live balance ageing scan cannot run for a future time. Use a dry run to "
            "preview it, or the QA clock to advance time."
        )
    from backend.apps.ledger import return_failures

    currency = _enabled_currency(command.currency) if command.currency else None
    queryset = InvestorBalanceLot.objects.select_for_update().filter(
        available_amount_minor__gt=0,
        status__in=[BalanceLotStatus.AVAILABLE, BalanceLotStatus.PENALTY_MODE],
    )
    if currency is not None:
        queryset = queryset.filter(currency=currency)
    lots = list(
        queryset.select_related("currency").order_by(
            "investor_user_id", "currency", *BALANCE_LOT_CONSUMPTION_ORDER
        )
    )

    reminders_due: list[BalanceAgeingReminderDue] = []
    forced_withdrawal_candidates: list[BalanceAgeingForcedWithdrawalCandidate] = []
    forced_withdrawal_requests: list[InvestorWithdrawalRequest] = []
    skipped_lot_ids: list[str] = []
    compliance_alerts: list[str] = []
    due_back_by_investor_currency: dict[tuple[str, str], list[InvestorBalanceLot]] = {}
    scheduler = BalanceScheduler()
    notice_days = balance_return_notice_days_before()
    if not command.dry_run:
        # Re-audit R3-1: first open again the failed returns whose money came back, so their
        # lots are excluded below and never returned without a decision.
        return_failures.reopen_failures_with_money_again(actor=command.actor, currency=currency)
    failed_lot_ids = return_failures.open_failure_lot_ids(currency=currency)
    destinations: dict[
        tuple[str, str], tuple[InvestorPayoutInstruction, dict[str, Any]] | None
    ] = {}

    def destination_for(
        lot: InvestorBalanceLot,
    ) -> tuple[InvestorPayoutInstruction, dict[str, Any]] | None:
        key = (str(lot.investor_user_id), lot.currency_id)
        if key not in destinations:
            destinations[key] = _forced_return_payout_instruction(
                investor_user_id=str(lot.investor_user_id),
                currency=lot.currency,
            )
        return destinations[key]

    def record_notice(
        lot: InvestorBalanceLot,
        schedule: BalanceReturnSchedule,
        *,
        kind: str,
        key_suffix: str,
        days_before: int | None = None,
    ) -> None:
        reminders_due.append(
            BalanceAgeingReminderDue(
                lot_id=str(lot.id),
                investor_user_id=str(lot.investor_user_id),
                currency=lot.currency_id,
                amount_minor=lot.available_amount_minor,
                day=schedule.holding_day(business_date(as_of)),
                withdrawal_deadline_at=lot.withdrawal_deadline_at,
                kind=kind,
                return_date=schedule.return_date,
                days_before_return=days_before,
            )
        )
        if command.dry_run:
            return
        destination = destination_for(lot)
        _record_balance_ageing_notice(
            actor=command.actor,
            lot=lot,
            schedule=schedule,
            kind=kind,
            key_suffix=key_suffix,
            as_of=as_of,
            return_iban=destination[0].destination_iban if destination is not None else "",
            days_before=days_before,
        )

    today = business_date(as_of)
    for lot in lots:
        _validate_lot_conservation(lot)
        schedule = scheduler.schedule(lot)
        due_back = balance_return_is_due(schedule=schedule, as_of=as_of)
        if lot.status == BalanceLotStatus.AVAILABLE and not due_back:
            days_before = _due_return_notice(
                lot=lot, schedule=schedule, as_of=as_of, notice_days=notice_days
            )
            if days_before is not None:
                record_notice(
                    lot,
                    schedule,
                    kind=AGEING_NOTICE_REMINDER,
                    key_suffix=_return_notice_key_suffix(days_before),
                    days_before=days_before,
                )
            continue
        if not due_back:
            continue
        if str(lot.id) in failed_lot_ids:
            # Q02: a failed return waits for the team; no new request to the same data.
            skipped_lot_ids.append(str(lot.id))
            continue
        if schedule.holding_day(today) >= BALANCE_COMPLIANCE_ALERT_DAY and not command.dry_run:
            if return_failures.alert_lot_not_returned(
                actor=command.actor, lot=lot, schedule=schedule, as_of=as_of
            ):
                compliance_alerts.append(f"InvestorBalanceLot:{lot.id}")
        key = (str(lot.investor_user_id), lot.currency_id)
        due_back_by_investor_currency.setdefault(key, []).append(lot)

    for (investor_user_id, currency_code), overdue_lots in due_back_by_investor_currency.items():
        overdue_currency = overdue_lots[0].currency
        destination = destination_for(overdue_lots[0])
        amount_minor = sum(lot.available_amount_minor for lot in overdue_lots)
        lot_ids = [str(lot.id) for lot in overdue_lots]
        if destination is not None:
            payout_instruction, destination_selection = destination
            forced_withdrawal_candidates.append(
                BalanceAgeingForcedWithdrawalCandidate(
                    investor_user_id=investor_user_id,
                    currency=currency_code,
                    amount_minor=amount_minor,
                    lot_ids=lot_ids,
                    payout_instruction_id=str(payout_instruction.id),
                    destination_rule=str(destination_selection["rule"]),
                )
            )
            if not command.dry_run:
                forced_request = _create_forced_withdrawal_request(
                    actor=command.actor,
                    investor_user_id=investor_user_id,
                    currency=overdue_currency,
                    amount_minor=amount_minor,
                    payout_instruction=payout_instruction,
                    destination_selection=destination_selection,
                    lot_ids=lot_ids,
                    as_of=as_of,
                    scheduler=scheduler,
                )
                forced_withdrawal_requests.append(forced_request)
                if return_failures.alert_late_return_request(
                    actor=command.actor, withdrawal_request=forced_request
                ):
                    compliance_alerts.append(f"InvestorWithdrawalRequest:{forced_request.id}")
            continue

        # Due back but no usable account: the money stays withdraw-only, without penalty,
        # and the investor is told to add a verified bank account (return date, day 60).
        for lot in overdue_lots:
            schedule = scheduler.schedule(lot)
            if lot.status == BalanceLotStatus.AVAILABLE:
                notice_day = _return_blocked_notice_day(lot=lot, schedule=schedule, as_of=as_of)
                if notice_day is not None:
                    record_notice(
                        lot,
                        schedule,
                        kind=(
                            AGEING_NOTICE_LEGAL_LIMIT
                            if notice_day >= BALANCE_HOLDING_LIMIT_DAYS
                            else AGEING_NOTICE_RETURN_BLOCKED
                        ),
                        key_suffix=f"ageing-reminder-day:{notice_day}",
                    )
            if balance_is_overdue(schedule=schedule, as_of=as_of):
                skipped_lot_ids.append(str(lot.id))

    failure_summary: dict[str, list[str]] = {}
    if not command.dry_run:
        for forced_request in forced_withdrawal_requests:
            investor_notices.notify_forced_return_created(forced_request)
        compliance_alerts.extend(
            return_failures.alert_return_requests_not_made(
                actor=command.actor, as_of=as_of, currency=currency
            )
        )
        failure_summary = return_failures.process_open_failures(
            actor=command.actor, as_of=as_of, currency=currency
        )
        compliance_alerts.extend(failure_summary.get("escalated", []))
    return BalanceAgeingScanResult(
        as_of=as_of,
        reminders_due=reminders_due,
        forced_withdrawal_candidates=forced_withdrawal_candidates,
        forced_withdrawal_requests=forced_withdrawal_requests,
        penalty_mode_transitions=[],
        penalty_charges=[],
        skipped_lot_ids=skipped_lot_ids,
        compliance_alerts=compliance_alerts,
        return_failure_notices=failure_summary.get("notified", []),
    )


def summarize_investor_balance(
    *,
    investor_user_id: str,
    currency: str,
    as_of: datetime | None = None,
) -> BalanceSummary:
    currency_model = _enabled_currency(currency)
    now_value = as_of or now_utc()
    lots = InvestorBalanceLot.objects.filter(
        investor_user_id=investor_user_id,
        currency=currency_model,
    )
    total_available = 0
    investable = 0
    withdraw_only = 0
    overdue = 0
    frozen = 0
    penalty_mode = 0
    scheduler = BalanceScheduler()
    for lot in lots:
        _validate_lot_conservation(lot)
        amount = lot.available_amount_minor
        if amount <= 0:
            continue
        if lot.status == BalanceLotStatus.FROZEN:
            total_available += amount
            frozen += amount
        elif lot.status == BalanceLotStatus.PENALTY_MODE:
            total_available += amount
            penalty_mode += amount
        elif lot.status == BalanceLotStatus.AVAILABLE:
            total_available += amount
            last_day = scheduler.schedule(lot).last_day
            if business_date(now_value) > last_day:
                # Due back to the investor's bank (from the return date) and not yet returned.
                overdue += amount
            elif business_date(now_value) == last_day:
                # Last day (day 56): no funding window fits any more; only a withdrawal.
                withdraw_only += amount
            else:
                investable += amount
    return BalanceSummary(
        investor_user_id=investor_user_id,
        currency=currency_model.code,
        total_available_minor=total_available,
        investable_minor=investable,
        withdraw_only_minor=withdraw_only,
        overdue_minor=overdue,
        frozen_minor=frozen,
        penalty_mode_minor=penalty_mode,
    )


def _lot_fits_funding(
    scheduler: BalanceScheduler,
    lot: InvestorBalanceLot,
    *,
    loan_funding_deadline: date,
    as_of: datetime,
    direct_loan: bool,
) -> bool:
    """A lot can pay for this opportunity (18.4).

    Direct loans (F01): the funding close plus the payout margin is on or before day 56 of the
    lot. Loan Originator rounds and immediate purchases: the window ends before the last day.
    """
    if direct_loan:
        return scheduler.covers_direct_funding(
            lot, funding_deadline=loan_funding_deadline, as_of=as_of
        )
    return scheduler.covers_funding(lot, funding_deadline=loan_funding_deadline, as_of=as_of)


def _insufficient_investment_balance_error(
    *,
    lots: list[InvestorBalanceLot],
    amount_minor: int,
    currency_code: str,
    loan_funding_deadline: date,
    as_of: datetime,
    scheduler: BalanceScheduler,
    direct_loan: bool,
) -> LedgerValidationError | None:
    """The reason available lots cannot pay ``amount_minor``, or None when they can.

    SECONDARY-08: a plain shortfall says so; only money too old for the funding window
    gets the holding-time message. An immediate purchase (secondary market, Loan
    Originator claim) has no funding window: it can use any lot not yet on its last day.
    """
    available = sum(max(0, lot.available_amount_minor) for lot in lots)
    eligible = sum(
        max(0, lot.available_amount_minor)
        for lot in lots
        if _lot_fits_funding(
            scheduler,
            lot,
            loan_funding_deadline=loan_funding_deadline,
            as_of=as_of,
            direct_loan=direct_loan,
        )
    )
    if eligible >= amount_minor:
        return None
    if available <= 0:
        return LedgerValidationError(
            f"You have no available {currency_code} balance. "
            + ("Add funds or exchange currency first." if _fx_enabled() else "Add funds first.")
        )
    if available < amount_minor:
        return LedgerValidationError(
            f"Your available {currency_code} balance is "
            f"{format_amount_minor(available, currency_code)}. "
            f"This needs {format_amount_minor(amount_minor, currency_code)}."
        )
    usable = format_amount_minor(eligible, currency_code)
    if loan_funding_deadline <= business_date(as_of):
        return LedgerValidationError(
            f"Only {usable} of your {currency_code} balance can be used today. The rest "
            "has reached its last day and goes back to your bank: it can only be withdrawn."
        )
    if direct_loan:
        return LedgerValidationError(
            "Insufficient eligible balance for this loan. Only "
            f"{usable} of your {currency_code} balance has enough time left: money that funds "
            "a loan must reach the borrower by day 56 after it arrived, and the payout comes "
            f"{scheduler.payout_margin_business_days} settlement days after the funding deadline. "
            "Use newer funds or choose a loan that closes sooner."
        )
    return LedgerValidationError(
        "Insufficient eligible balance for this funding window. Only "
        f"{usable} of your {currency_code} balance has enough time left before it goes "
        "back to your bank to cover the last funding day. Use newer funds or choose an "
        "opportunity with a shorter remaining funding period."
    )


def plan_investment_balance_consumption(
    *,
    investor_user_id: str,
    currency: str,
    amount_minor: int,
    loan_funding_deadline: date,
    as_of: datetime | None = None,
    direct_loan: bool = False,
) -> list[BalanceConsumptionPlanLine]:
    currency_model = _enabled_currency(currency)
    _validate_money(amount_minor, currency_model.code, "Consumption amount")
    now_value = as_of or now_utc()
    remaining = amount_minor
    plan: list[BalanceConsumptionPlanLine] = []
    lots = list(
        InvestorBalanceLot.objects.filter(
            investor_user_id=investor_user_id,
            currency=currency_model,
            status=BalanceLotStatus.AVAILABLE,
            available_amount_minor__gt=0,
        ).order_by(*BALANCE_LOT_CONSUMPTION_ORDER)
    )
    scheduler = BalanceScheduler()
    shortfall = _insufficient_investment_balance_error(
        lots=lots,
        amount_minor=amount_minor,
        currency_code=currency_model.code,
        loan_funding_deadline=loan_funding_deadline,
        as_of=now_value,
        scheduler=scheduler,
        direct_loan=direct_loan,
    )
    if shortfall is not None:
        raise shortfall
    for lot in lots:
        _validate_lot_conservation(lot)
        if not _lot_fits_funding(
            scheduler,
            lot,
            loan_funding_deadline=loan_funding_deadline,
            as_of=now_value,
            direct_loan=direct_loan,
        ):
            continue
        amount = min(remaining, lot.available_amount_minor)
        plan.append(
            BalanceConsumptionPlanLine(
                lot_id=str(lot.id),
                amount_minor=amount,
                investment_deadline_at=lot.investment_deadline_at,
                withdrawal_deadline_at=lot.withdrawal_deadline_at,
            )
        )
        remaining -= amount
        if remaining == 0:
            return plan
    raise LedgerValidationError(
        "Insufficient eligible balance for this funding window. Each source must have enough "
        "time left before it goes back to your bank to cover the last funding day. Use newer "
        "funds or choose an opportunity with a shorter remaining funding period."
    )


def _investment_actor_for_id(actor: Model, investor_user_id: str) -> Model:
    investor = _lender_account_for_id(investor_user_id)
    if is_admin_actor(actor):
        return investor
    if str(actor.pk) != str(investor.pk):
        raise LedgerAuthorizationError("Investor can only reserve their own balance.")
    if not user_can_access_financial_features(actor):
        raise LedgerAuthorizationError("Investor account cannot access financial features.")
    return actor


def _reservation_request_fingerprint(
    command: ReserveInvestmentBalanceCommand,
    *,
    investor_user_id: str,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    return _stable_json_fingerprint(
        {
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "investor_user_id": investor_user_id,
            "loan_id": str(command.loan_id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "loan_funding_deadline": command.loan_funding_deadline.isoformat(),
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _release_request_fingerprint(
    command: ReleaseInvestmentBalanceReservationCommand,
    *,
    investor_user_id: str,
    currency_code: str,
    amount_minor: int,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    return _stable_json_fingerprint(
        {
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "investor_user_id": investor_user_id,
            "loan_id": str(command.loan_id),
            "amount_minor": amount_minor,
            "currency": currency_code,
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "reservation_journal_entry_id": str(command.reservation_journal_entry_id),
            "lot_allocations": command.lot_allocations,
            "reason": command.reason.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _primary_loan_close_request_fingerprint(
    command: ClosePrimaryLoanFundingCommand,
    *,
    currency_code: str,
    accepted_principal_minor: int,
    borrower_success_fee_minor: int,
    borrower_disbursement_payable_minor: int,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    return _stable_json_fingerprint(
        {
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "loan_id": str(command.loan_id),
            "borrower_id": str(command.borrower_id),
            "accepted_principal_minor": accepted_principal_minor,
            "borrower_success_fee_bps": command.borrower_success_fee_bps,
            "borrower_success_fee_minor": borrower_success_fee_minor,
            "borrower_disbursement_payable_minor": borrower_disbursement_payable_minor,
            "currency": currency_code,
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
        }
    )


def _fx_exchange_request_fingerprint(
    command: ExecuteInvestorFxExchangeLedgerCommand,
    *,
    investor_user_id: str,
    source_currency_code: str,
    target_currency_code: str,
    source_amount_minor: int,
    gross_target_amount_minor: int,
    target_amount_minor: int,
    fee_minor: int,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    return _stable_json_fingerprint(
        {
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "investor_user_id": investor_user_id,
            "source_currency": source_currency_code,
            "target_currency": target_currency_code,
            "source_amount_minor": source_amount_minor,
            "gross_target_amount_minor": gross_target_amount_minor,
            "target_amount_minor": target_amount_minor,
            "fee_minor": fee_minor,
            "source_type": command.source_type.strip(),
            "source_id": command.source_id.strip(),
            "idempotency_key": idempotency_key,
            "metadata": command.metadata or {},
        }
    )


def _fx_external_settlement_request_fingerprint(
    command: DeclareFxExternalSettlementLedgerCommand,
    *,
    sold_currency_code: str,
    bought_currency_code: str,
    sold_amount_minor: int,
    bought_amount_minor: int,
    idempotency_key: str,
) -> str:
    actor_ref = actor_ref_for_user(command.actor)
    optional_fields: dict[str, Any] = {}
    if command.bought_collection_account_identifier.strip():
        optional_fields["bought_collection_account_identifier"] = (
            command.bought_collection_account_identifier.strip()
        )
    return _stable_json_fingerprint(
        {
            **optional_fields,
            "actor_type": actor_ref.actor_type,
            "actor_id": actor_ref.actor_id,
            "settlement_id": str(command.settlement_id),
            "sold_currency": sold_currency_code,
            "bought_currency": bought_currency_code,
            "sold_amount_minor": sold_amount_minor,
            "bought_amount_minor": bought_amount_minor,
            "booking_date": command.booking_date.isoformat(),
            "value_date": command.value_date.isoformat(),
            "collection_account_identifier": command.collection_account_identifier.strip(),
            "bank_reference": command.bank_reference.strip(),
            "payment_reference": command.payment_reference.strip(),
            "evidence_reference": command.evidence_reference.strip(),
            "notes": command.notes.strip(),
            "idempotency_key": idempotency_key,
            "metadata": command.metadata or {},
        }
    )


def _existing_investment_reservation(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> InvestmentBalanceReservationResult | None:
    existing = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if existing is None:
        return None
    metadata = cast(dict[str, Any], existing.metadata)
    if metadata.get(INVESTMENT_RESERVATION_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    return InvestmentBalanceReservationResult(
        journal_entry=existing,
        lot_allocations=list(cast(list[dict[str, Any]], metadata.get("lot_allocations", []))),
    )


def _existing_investment_release(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> InvestmentBalanceReleaseResult | None:
    existing = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if existing is None:
        return None
    metadata = cast(dict[str, Any], existing.metadata)
    if metadata.get(INVESTMENT_RELEASE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    return InvestmentBalanceReleaseResult(journal_entry=existing)


def _existing_primary_loan_close(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> ClosePrimaryLoanFundingResult | None:
    existing = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if existing is None:
        return None
    metadata = cast(dict[str, Any], existing.metadata)
    if metadata.get(PRIMARY_LOAN_CLOSE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    return ClosePrimaryLoanFundingResult(
        journal_entry=existing,
        borrower_success_fee_minor=int(metadata.get("borrower_success_fee_minor", 0)),
        borrower_disbursement_payable_minor=int(
            metadata.get("borrower_disbursement_payable_minor", 0)
        ),
    )


def _existing_fx_exchange_ledger_result(
    source_journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> InvestorFxExchangeLedgerResult | None:
    source_journal = LedgerJournalEntry.objects.filter(
        idempotency_key=source_journal_idempotency_key
    ).first()
    if source_journal is None:
        return None
    metadata = cast(dict[str, Any], source_journal.metadata)
    if metadata.get(FX_EXCHANGE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    target_journal_id = str(metadata.get("target_journal_entry_id", ""))
    target_lot_id = str(metadata.get("target_balance_lot_id", ""))
    if not target_journal_id or not target_lot_id:
        raise LedgerValidationError("Existing FX source journal is missing target evidence.")
    target_journal = LedgerJournalEntry.objects.filter(id=target_journal_id).first()
    target_lot = InvestorBalanceLot.objects.filter(id=target_lot_id).first()
    if target_journal is None or target_lot is None:
        raise LedgerValidationError("Existing FX ledger evidence is incomplete.")
    return InvestorFxExchangeLedgerResult(
        source_journal_entry=cast(LedgerJournalEntry, source_journal),
        target_journal_entry=cast(LedgerJournalEntry, target_journal),
        target_balance_lot=target_lot,
        source_lot_allocations=list(
            cast(list[dict[str, Any]], metadata.get("source_lot_allocations", []))
        ),
    )


def _existing_secondary_market_purchase_ledger_result(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> SecondaryMarketPurchaseLedgerResult | None:
    journal = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if journal is None:
        return None
    metadata = cast(dict[str, Any], journal.metadata)
    if metadata.get(SECONDARY_MARKET_PURCHASE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    seller_balance_lot = journal.balance_lots.first()
    if seller_balance_lot is None:
        raise LedgerValidationError("Existing secondary-market seller balance lot is missing.")
    return SecondaryMarketPurchaseLedgerResult(
        journal_entry=cast(LedgerJournalEntry, journal),
        seller_balance_lot=cast(InvestorBalanceLot, seller_balance_lot),
        buyer_lot_allocations=list(
            cast(list[dict[str, Any]], metadata.get("buyer_lot_allocations", []))
        ),
    )


def _existing_originator_claim_purchase_ledger_result(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> OriginatorClaimPurchaseLedgerResult | None:
    journal = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if journal is None:
        return None
    metadata = cast(dict[str, Any], journal.metadata)
    if metadata.get(ORIGINATOR_CLAIM_PURCHASE_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    return OriginatorClaimPurchaseLedgerResult(
        journal_entry=cast(LedgerJournalEntry, journal),
        investor_lot_allocations=list(
            cast(list[dict[str, Any]], metadata.get("investor_lot_allocations", []))
        ),
    )


def _existing_originator_subscription_activation_ledger_result(
    journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> OriginatorSubscriptionActivationLedgerResult | None:
    journal = LedgerJournalEntry.objects.filter(idempotency_key=journal_idempotency_key).first()
    if journal is None:
        return None
    metadata = cast(dict[str, Any], journal.metadata)
    if (
        metadata.get(ORIGINATOR_SUBSCRIPTION_ACTIVATION_FINGERPRINT_METADATA_KEY)
        != expected_fingerprint
    ):
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    return OriginatorSubscriptionActivationLedgerResult(
        journal_entry=cast(LedgerJournalEntry, journal)
    )


def _existing_originator_settlement_ledger_result(
    idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> OriginatorSettlementLedgerResult | None:
    bank_operation = BankOperation.objects.filter(idempotency_key=idempotency_key).first()
    if bank_operation is None:
        return None
    metadata = cast(dict[str, Any], bank_operation.metadata)
    if metadata.get(REQUEST_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    journal = bank_operation.journal_entries.first()
    if journal is None:
        raise LedgerValidationError("Existing Loan Originator settlement journal is missing.")
    return OriginatorSettlementLedgerResult(
        bank_operation=cast(BankOperation, bank_operation),
        journal_entry=cast(LedgerJournalEntry, journal),
    )


def _existing_fx_external_settlement_ledger_result(
    sold_journal_idempotency_key: str,
    *,
    expected_fingerprint: str,
) -> FxExternalSettlementLedgerResult | None:
    sold_journal = LedgerJournalEntry.objects.filter(
        idempotency_key=sold_journal_idempotency_key
    ).first()
    if sold_journal is None:
        return None
    metadata = cast(dict[str, Any], sold_journal.metadata)
    if metadata.get(FX_EXTERNAL_SETTLEMENT_FINGERPRINT_METADATA_KEY) != expected_fingerprint:
        raise LedgerValidationError("Idempotency key was already used for a different request.")
    bought_journal_id = str(metadata.get("bought_journal_entry_id", ""))
    sold_bank_operation_id = str(metadata.get("sold_bank_operation_id", ""))
    bought_bank_operation_id = str(metadata.get("bought_bank_operation_id", ""))
    if not bought_journal_id or not sold_bank_operation_id or not bought_bank_operation_id:
        raise LedgerValidationError("Existing FX external settlement evidence is incomplete.")
    bought_journal = LedgerJournalEntry.objects.filter(id=bought_journal_id).first()
    sold_bank_operation = BankOperation.objects.filter(id=sold_bank_operation_id).first()
    bought_bank_operation = BankOperation.objects.filter(id=bought_bank_operation_id).first()
    if bought_journal is None or sold_bank_operation is None or bought_bank_operation is None:
        raise LedgerValidationError("Existing FX external settlement ledger records are missing.")
    return FxExternalSettlementLedgerResult(
        sold_bank_operation=cast(BankOperation, sold_bank_operation),
        bought_bank_operation=cast(BankOperation, bought_bank_operation),
        sold_journal_entry=sold_journal,
        bought_journal_entry=bought_journal,
    )


def _credit_balance_for_account(account: LedgerAccount) -> int:
    debit_total = (
        LedgerPosting.objects.filter(
            account=account,
            side=LedgerPostingSide.DEBIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    credit_total = (
        LedgerPosting.objects.filter(
            account=account,
            side=LedgerPostingSide.CREDIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    return int(credit_total) - int(debit_total)


def _investment_lots_for_update(
    *,
    investor_user_id: str,
    currency: Currency,
) -> list[InvestorBalanceLot]:
    return list(
        InvestorBalanceLot.objects.select_for_update()
        .filter(
            investor_user_id=investor_user_id,
            currency=currency,
            status=BalanceLotStatus.AVAILABLE,
            available_amount_minor__gt=0,
        )
        .order_by(*BALANCE_LOT_CONSUMPTION_ORDER)
    )


def _fx_source_lots_for_update(
    *,
    investor_user_id: str,
    currency: Currency,
) -> list[InvestorBalanceLot]:
    return list(
        InvestorBalanceLot.objects.select_for_update()
        .filter(
            investor_user_id=investor_user_id,
            currency=currency,
            status=BalanceLotStatus.AVAILABLE,
            available_amount_minor__gt=0,
        )
        .order_by(*BALANCE_LOT_CONSUMPTION_ORDER)
    )


def _consume_lots_for_fx(
    *,
    lots: list[InvestorBalanceLot],
    amount_minor: int,
    currency_code: str,
    as_of: datetime,
) -> list[dict[str, Any]]:
    remaining = amount_minor
    allocations: list[dict[str, Any]] = []
    scheduler = BalanceScheduler()
    for lot in lots:
        _validate_lot_conservation(lot)
        if remaining <= 0:
            break
        # From its last day (day 56) money can only be withdrawn, not exchanged.
        if business_date(as_of) >= scheduler.schedule(lot).last_day:
            continue
        amount = min(remaining, lot.available_amount_minor)
        if amount <= 0:
            continue
        status_before_conversion = str(lot.status)
        available_before_conversion = lot.available_amount_minor
        converted_before_conversion = lot.converted_amount_minor
        new_available = lot.available_amount_minor - amount
        new_converted = lot.converted_amount_minor + amount
        new_status = BalanceLotStatus.CONSUMED if new_available == 0 else lot.status
        _validate_lot_conservation_values(
            original_amount_minor=lot.original_amount_minor,
            available_amount_minor=new_available,
            invested_amount_minor=lot.invested_amount_minor,
            converted_amount_minor=new_converted,
            withdrawn_amount_minor=lot.withdrawn_amount_minor,
            penalized_amount_minor=lot.penalized_amount_minor,
            currency_code=currency_code,
        )
        lot.available_amount_minor = new_available
        lot.converted_amount_minor = new_converted
        lot.status = new_status
        lot.save(update_fields=["available_amount_minor", "converted_amount_minor", "status"])
        allocations.append(
            {
                "lot_id": str(lot.id),
                "amount_minor": amount,
                "status_before_conversion": status_before_conversion,
                "available_before_conversion_minor": available_before_conversion,
                "converted_before_conversion_minor": converted_before_conversion,
                "received_at": lot.received_at.isoformat(),
                "investment_deadline_at": lot.investment_deadline_at.isoformat(),
                "withdrawal_deadline_at": lot.withdrawal_deadline_at.isoformat(),
                "source_type": lot.source_type,
                "source_id": lot.source_id,
            }
        )
        remaining -= amount
    if remaining > 0:
        raise LedgerValidationError("Insufficient eligible balance for the requested FX exchange.")
    return allocations


def _consume_lots_for_investment(
    *,
    lots: list[InvestorBalanceLot],
    amount_minor: int,
    currency_code: str,
    loan_funding_deadline: date,
    as_of: datetime,
    direct_loan: bool = False,
) -> list[dict[str, Any]]:
    remaining = amount_minor
    allocations: list[dict[str, Any]] = []
    scheduler = BalanceScheduler()
    # Say why before any lot changes: no money, too little, or too old (SECONDARY-08).
    shortfall = _insufficient_investment_balance_error(
        lots=lots,
        amount_minor=amount_minor,
        currency_code=currency_code,
        loan_funding_deadline=loan_funding_deadline,
        as_of=as_of,
        scheduler=scheduler,
        direct_loan=direct_loan,
    )
    if shortfall is not None:
        raise shortfall
    for lot in lots:
        _validate_lot_conservation(lot)
        if remaining <= 0:
            break
        if not _lot_fits_funding(
            scheduler,
            lot,
            loan_funding_deadline=loan_funding_deadline,
            as_of=as_of,
            direct_loan=direct_loan,
        ):
            continue
        amount = min(remaining, lot.available_amount_minor)
        if amount <= 0:
            continue
        status_before_investment = str(lot.status)
        available_before_investment = lot.available_amount_minor
        invested_before_investment = lot.invested_amount_minor
        new_available = lot.available_amount_minor - amount
        new_invested = lot.invested_amount_minor + amount
        new_status = BalanceLotStatus.CONSUMED if new_available == 0 else lot.status
        _validate_lot_conservation_values(
            original_amount_minor=lot.original_amount_minor,
            available_amount_minor=new_available,
            invested_amount_minor=new_invested,
            converted_amount_minor=lot.converted_amount_minor,
            withdrawn_amount_minor=lot.withdrawn_amount_minor,
            penalized_amount_minor=lot.penalized_amount_minor,
            currency_code=currency_code,
        )
        lot.available_amount_minor = new_available
        lot.invested_amount_minor = new_invested
        lot.status = new_status
        lot.save(update_fields=["available_amount_minor", "invested_amount_minor", "status"])
        allocations.append(
            {
                "lot_id": str(lot.id),
                "amount_minor": amount,
                "status_before_investment": status_before_investment,
                "available_before_investment_minor": available_before_investment,
                "invested_before_investment_minor": invested_before_investment,
                "received_at": lot.received_at.isoformat(),
                "investment_deadline_at": lot.investment_deadline_at.isoformat(),
                "withdrawal_deadline_at": lot.withdrawal_deadline_at.isoformat(),
                "source_type": lot.source_type,
                "source_id": lot.source_id,
            }
        )
        remaining -= amount
    if remaining > 0:
        raise LedgerValidationError(
            "Insufficient eligible balance for this funding window. Each source must have enough "
            "time left before it goes back to your bank to cover the last funding day. Use "
            "newer funds or choose an opportunity with a shorter remaining funding period."
        )
    return allocations


def _restore_lots_from_investment_allocations(
    *,
    investor_user_id: str,
    currency: Currency,
    allocations: list[dict[str, Any]],
) -> int:
    if not allocations:
        raise LedgerValidationError("Investment reservation has no lot allocations to release.")
    lot_ids: list[str] = []
    for allocation in allocations:
        lot_id = str(allocation.get("lot_id", ""))
        if not lot_id:
            raise LedgerValidationError("Investment allocation is missing a lot id.")
        lot_ids.append(lot_id)
    lots = {
        str(lot.id): lot
        for lot in InvestorBalanceLot.objects.select_for_update().filter(
            id__in=lot_ids,
            investor_user_id=investor_user_id,
            currency=currency,
        )
    }
    total_released = 0
    for allocation in allocations:
        lot_id = str(allocation["lot_id"])
        lot = lots.get(lot_id)
        if lot is None:
            raise LedgerValidationError("Investment allocation references an unavailable lot.")
        amount_value = allocation.get("amount_minor")
        if type(amount_value) is not int:
            raise LedgerValidationError("Investment allocation amount must be integer minor units.")
        amount = _validate_money(amount_value, currency.code, "Investment allocation amount")
        previous_status = str(
            allocation.get("status_before_investment") or BalanceLotStatus.AVAILABLE
        )
        if previous_status != BalanceLotStatus.AVAILABLE:
            raise LedgerValidationError("Investment allocation has an invalid previous lot status.")
        _validate_lot_conservation(lot)
        new_available = lot.available_amount_minor + amount
        new_invested = lot.invested_amount_minor - amount
        if new_invested < 0:
            raise LedgerValidationError("Investment allocation would over-release a balance lot.")
        _validate_lot_conservation_values(
            original_amount_minor=lot.original_amount_minor,
            available_amount_minor=new_available,
            invested_amount_minor=new_invested,
            converted_amount_minor=lot.converted_amount_minor,
            withdrawn_amount_minor=lot.withdrawn_amount_minor,
            penalized_amount_minor=lot.penalized_amount_minor,
            currency_code=currency.code,
        )
        lot.available_amount_minor = new_available
        lot.invested_amount_minor = new_invested
        lot.status = previous_status
        lot.save(update_fields=["available_amount_minor", "invested_amount_minor", "status"])
        total_released += amount
    return total_released


def investor_has_verified_return_account(investor_user_id: str, currency: str) -> bool:
    """U33-DEC-04: a verified bank account in the currency exists to return money to."""
    return InvestorPayoutInstruction.objects.filter(
        investor_user_id=investor_user_id,
        currency_id=str(currency).upper(),
        status=InvestorPayoutInstructionStatus.ACTIVE,
        is_verified_usable=True,
    ).exists()


def verified_return_account_message(currency: str) -> str:
    return (
        f"Add a verified bank account in your name for {str(currency).upper()} before you "
        "invest. We need it to return money that you do not invest."
    )


def require_verified_return_account(investor_user_id: str, currency: str) -> None:
    if not investor_has_verified_return_account(investor_user_id, currency):
        raise LedgerValidationError(verified_return_account_message(currency))


@transaction.atomic
def reserve_investor_balance_for_investment(
    command: ReserveInvestmentBalanceCommand,
) -> InvestmentBalanceReservationResult:
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Investment amount")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    investor = _investment_actor_for_id(command.actor, command.investor_user_id)
    investor_id = str(investor.pk)
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-investment-reserve",
        idempotency_key,
    )
    request_fingerprint = _reservation_request_fingerprint(
        command,
        investor_user_id=investor_id,
        currency_code=currency.code,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_investment_reservation(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    # Direct orders, Loan Originator subscriptions and batch investments all reserve here.
    require_verified_return_account(investor_id, currency.code)

    lots = _investment_lots_for_update(investor_user_id=investor_id, currency=currency)
    existing_after_locks = _existing_investment_reservation(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_locks is not None:
        return existing_after_locks
    allocations = _consume_lots_for_investment(
        lots=lots,
        amount_minor=amount_minor,
        currency_code=currency.code,
        loan_funding_deadline=command.loan_funding_deadline,
        as_of=as_of,
        direct_loan=command.direct_loan,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{currency.code} investor balance liability {investor_id}",
    )
    loan_funding_escrow_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.LOAN_FUNDING_ESCROW,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} loan funding escrow {command.loan_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="primary_investment_balance_reserved",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=investor_id,
            loan_id=str(command.loan_id),
            idempotency_key=journal_idempotency_key,
            postings=[
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Investor balance liability reserved for primary investment",
                ),
                PostingCommand(
                    account=loan_funding_escrow_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Loan funding escrow credited by primary investment",
                ),
            ],
            metadata={
                INVESTMENT_RESERVATION_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "lot_allocations": allocations,
                "loan_funding_deadline": command.loan_funding_deadline.isoformat(),
            },
        )
    )
    return InvestmentBalanceReservationResult(
        journal_entry=journal_entry,
        lot_allocations=allocations,
    )


@transaction.atomic
def release_investor_balance_investment_reservation(
    command: ReleaseInvestmentBalanceReservationCommand,
) -> InvestmentBalanceReleaseResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(command.amount_minor, currency.code, "Investment release amount")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    investor = _lender_account_for_id(command.investor_user_id)
    investor_id = str(investor.pk)
    reason = _clean_required(command.reason, "Release reason")
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-investment-release",
        idempotency_key,
    )
    request_fingerprint = _release_request_fingerprint(
        command,
        investor_user_id=investor_id,
        currency_code=currency.code,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_investment_release(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    reservation_journal = LedgerJournalEntry.objects.filter(
        id=command.reservation_journal_entry_id,
        lender_user_id=investor_id,
        loan_id=command.loan_id,
        currency=currency,
    ).first()
    if reservation_journal is None:
        raise LedgerValidationError("Investment reservation journal entry does not exist.")

    total_released = _restore_lots_from_investment_allocations(
        investor_user_id=investor_id,
        currency=currency,
        allocations=command.lot_allocations,
    )
    if total_released != amount_minor:
        raise LedgerValidationError("Released lot allocations do not match the release amount.")
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{currency.code} investor balance liability {investor_id}",
    )
    loan_funding_escrow_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.LOAN_FUNDING_ESCROW,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} loan funding escrow {command.loan_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="primary_investment_balance_released",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=investor_id,
            loan_id=str(command.loan_id),
            idempotency_key=journal_idempotency_key,
            reversal_of=reservation_journal,
            postings=[
                PostingCommand(
                    account=loan_funding_escrow_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=amount_minor,
                    memo="Loan funding escrow released",
                ),
                PostingCommand(
                    account=investor_liability_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=amount_minor,
                    memo="Investor balance restored after primary investment release",
                ),
            ],
            metadata={
                INVESTMENT_RELEASE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "lot_allocations": command.lot_allocations,
                "release_reason": reason,
            },
        )
    )
    return InvestmentBalanceReleaseResult(journal_entry=journal_entry)


@transaction.atomic
def declare_originator_borrower_repayment_ledger(
    command: DeclareOriginatorBorrowerRepaymentLedgerCommand,
) -> OriginatorBorrowerRepaymentLedgerResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(
        command.amount_minor,
        currency.code,
        "Originator borrower repayment amount",
    )
    originator_payable_minor = _validate_nonnegative_money(
        command.originator_payable_minor,
        currency.code,
        "Originator servicing payable",
    )
    platform_costs_minor = _validate_nonnegative_money(
        command.platform_costs_minor,
        currency.code,
        "Garanta legal costs and recovery fee",
    )
    originator_id = _clean_required(str(command.originator_id), "Loan Originator id")
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    collection_account_identifier = _clean_required(
        command.collection_account_identifier,
        "Collection account identifier",
    )
    payer_name = _clean_required(command.payer_name, "Payer name")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    lines: list[OriginatorRepaymentCreditLineCommand] = []
    for line in command.distribution_lines:
        _lender_account_for_id(line.investor_user_id)
        line_amount = _validate_money(
            line.amount_minor,
            currency.code,
            "Originator repayment investor amount",
        )
        principal = _validate_nonnegative_money(
            line.principal_minor,
            currency.code,
            "Originator repayment investor principal",
        )
        interest = _validate_nonnegative_money(
            line.interest_minor,
            currency.code,
            "Originator repayment investor interest",
        )
        penalty = _validate_nonnegative_money(
            line.penalty_minor,
            currency.code,
            "Originator repayment investor penalty",
        )
        if line_amount != principal + interest + penalty:
            raise LedgerValidationError(
                "Originator repayment investor amount must equal its component sum."
            )
        lines.append(
            OriginatorRepaymentCreditLineCommand(
                investor_user_id=str(line.investor_user_id),
                holding_id=str(line.holding_id),
                amount_minor=line_amount,
                principal_minor=principal,
                interest_minor=interest,
                penalty_minor=penalty,
                metadata=line.metadata or {},
            )
        )
    investor_total = sum(line.amount_minor for line in lines)
    if investor_total + originator_payable_minor + platform_costs_minor != amount_minor:
        raise LedgerValidationError(
            "Investor distributions, originator payable, and Garanta costs must equal "
            "the repayment amount."
        )
    normalized = DeclareOriginatorBorrowerRepaymentLedgerCommand(
        actor=command.actor,
        repayment_id=str(command.repayment_id),
        loan_id=str(command.loan_id),
        originator_id=originator_id,
        amount_minor=amount_minor,
        originator_payable_minor=originator_payable_minor,
        platform_costs_minor=platform_costs_minor,
        currency=currency.code,
        booking_date=command.booking_date,
        value_date=command.value_date,
        collection_account_identifier=collection_account_identifier,
        payer_name=payer_name,
        source_type=source_type,
        source_id=source_id,
        distribution_lines=lines,
        payer_account_identifier=command.payer_account_identifier,
        bank_reference=command.bank_reference,
        payment_reference=command.payment_reference,
        evidence_reference=command.evidence_reference,
        notes=command.notes,
        idempotency_key=idempotency_key,
        as_of=command.as_of,
    )
    fingerprint = _originator_borrower_repayment_ledger_fingerprint(
        normalized,
        currency_code=currency.code,
        amount_minor=amount_minor,
        originator_payable_minor=originator_payable_minor,
        platform_costs_minor=platform_costs_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_originator_borrower_repayment_for_idempotency(
        idempotency_key,
        expected_fingerprint=fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )
    as_of = command.as_of or now_utc()
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: fingerprint,
        "repayment_id": str(command.repayment_id),
        "loan_id": str(command.loan_id),
        "originator_id": originator_id,
        "investor_distribution_minor": investor_total,
        "originator_payable_minor": originator_payable_minor,
        "platform_costs_minor": platform_costs_minor,
        "distribution_line_count": len(lines),
    }
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.BORROWER_REPAYMENT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name=payer_name,
                payer_account_identifier=command.payer_account_identifier.strip(),
                payee_name="Garanta Finanzgruppe AG",
                payee_account_identifier=collection_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="originator_loan",
                linked_object_id=str(command.loan_id),
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=as_of,
                notes=command.notes.strip(),
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_originator_borrower_repayment_for_idempotency(
            idempotency_key,
            expected_fingerprint=fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    collection_cash = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    postings = [
        PostingCommand(
            account=collection_cash,
            side=LedgerPostingSide.DEBIT,
            amount_minor=amount_minor,
            memo="Originator-loan borrower repayment received",
        )
    ]
    for line in lines:
        investor_liability = get_or_create_ledger_account(
            account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
            currency=currency,
            owner_type="investor",
            owner_id=str(line.investor_user_id),
            name=(f"{currency.code} investor balance liability {line.investor_user_id}"),
        )
        postings.append(
            PostingCommand(
                account=investor_liability,
                side=LedgerPostingSide.CREDIT,
                amount_minor=line.amount_minor,
                memo="Originator claim repayment credited to investor",
            )
        )
    if originator_payable_minor:
        servicing_payable = get_or_create_ledger_account(
            account_type=LedgerAccountType.ORIGINATOR_SERVICING_PAYABLE,
            currency=currency,
            owner_type="loan_originator",
            owner_id=originator_id,
            name=f"{currency.code} Loan Originator servicing payable {originator_id}",
        )
        postings.append(
            PostingCommand(
                account=servicing_payable,
                side=LedgerPostingSide.CREDIT,
                amount_minor=originator_payable_minor,
                memo="Unassigned originator-loan repayment payable to originator",
            )
        )
    if platform_costs_minor:
        platform_fee_revenue = get_or_create_ledger_account(
            account_type=LedgerAccountType.PLATFORM_FEE_REVENUE,
            currency=currency,
            owner_type="platform",
            owner_id="garanta",
            name=f"{currency.code} Garanta legal costs and recovery-fee revenue",
        )
        postings.append(
            PostingCommand(
                account=platform_fee_revenue,
                side=LedgerPostingSide.CREDIT,
                amount_minor=platform_costs_minor,
                memo="Garanta legal costs and recovery fee applied first",
            )
        )
    received_at = _received_at_from_value_date(command.value_date)
    journal = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="originator_borrower_repayment_distributed",
            direction=LedgerDirection.IN,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=as_of,
            received_at=received_at,
            source_type=source_type,
            source_id=source_id,
            loan_id=str(command.loan_id),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference,
            evidence_reference=command.evidence_reference,
            idempotency_key=_derived_idempotency_key(
                "ledger-originator-repayment",
                idempotency_key,
            ),
            postings=postings,
            tax_metadata={
                "client_money_flow_minor": amount_minor,
                "originator_servicing_payable_minor": originator_payable_minor,
                "platform_costs_minor": platform_costs_minor,
                "investor_distribution_minor": investor_total,
                "principal_minor": sum(line.principal_minor for line in lines),
                "interest_minor": sum(line.interest_minor for line in lines),
                "penalty_minor": sum(line.penalty_minor for line in lines),
            },
            metadata=metadata,
        )
    )
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(received_at)
    credits: list[InvestorBalanceCreditResult] = []
    for index, line in enumerate(lines):
        _validate_lot_conservation_values(
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            currency_code=currency.code,
        )
        lot = InvestorBalanceLot.objects.create(
            investor_user_id=line.investor_user_id,
            currency=currency,
            source_journal_entry=journal,
            source_type=BalanceLotSourceType.ORIGINATOR_CLAIM_REPAYMENT,
            source_id=f"{source_id}:{index}",
            received_at=received_at,
            investment_deadline_at=investment_deadline_at,
            withdrawal_deadline_at=withdrawal_deadline_at,
            original_amount_minor=line.amount_minor,
            available_amount_minor=line.amount_minor,
            return_after_days=balance_auto_return_after_days(),
            lineage=[
                {
                    "source_type": source_type,
                    "source_id": source_id,
                    "line_index": index,
                    "loan_id": str(command.loan_id),
                    "holding_id": line.holding_id,
                    "principal_minor": line.principal_minor,
                    "interest_minor": line.interest_minor,
                    "penalty_minor": line.penalty_minor,
                    "metadata": line.metadata or {},
                }
            ],
        )
        credits.append(
            InvestorBalanceCreditResult(
                line_index=index,
                investor_user_id=str(line.investor_user_id),
                amount_minor=line.amount_minor,
                balance_lot=lot,
            )
        )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.originator_borrower_repayment_distributed",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata={**metadata, "journal_entry_id": str(journal.id)},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="OriginatorBorrowerRepaymentDistributed",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload={**metadata, "journal_entry_id": str(journal.id)},
            idempotency_key=(
                f"bank-operation:{bank_operation.id}:originator-repayment-distributed"
            ),
        )
    )
    return OriginatorBorrowerRepaymentLedgerResult(
        bank_operation=bank_operation,
        journal_entry=journal,
        balance_credits=credits,
    )


@transaction.atomic
def activate_originator_subscription_ledger(
    command: ActivateOriginatorSubscriptionLedgerCommand,
) -> OriginatorSubscriptionActivationLedgerResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    assigned_principal_minor = _validate_money(
        command.assigned_principal_minor,
        currency.code,
        "Originator subscription assigned principal",
    )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    originator_id = _clean_required(str(command.originator_id), "Loan Originator id")
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-originator-subscription-activation",
        idempotency_key,
    )
    request_fingerprint = _originator_subscription_activation_ledger_fingerprint(
        command,
        currency_code=currency.code,
        assigned_principal_minor=assigned_principal_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_originator_subscription_activation_ledger_result(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    escrow_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.LOAN_FUNDING_ESCROW,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} loan funding escrow {command.loan_id}",
    )
    accrued_interest_minor = int(command.accrued_interest_minor)
    if accrued_interest_minor < 0:
        raise LedgerValidationError("Accrued interest cannot be negative.")
    activation_total_minor = assigned_principal_minor + accrued_interest_minor
    escrow_balance = _credit_balance_for_account(escrow_account)
    if escrow_balance != activation_total_minor:
        raise LedgerValidationError(
            "Loan funding escrow must equal the assigned originator subscription principal "
            "plus the accrued interest in the price."
        )
    originator_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE,
        currency=currency,
        owner_type="loan_originator",
        owner_id=originator_id,
        name=f"{currency.code} Loan Originator settlement payable {originator_id}",
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="originator_subscription_activated",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=activation_total_minor,
            net_amount_minor=activation_total_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            loan_id=str(command.loan_id),
            idempotency_key=journal_idempotency_key,
            postings=[
                PostingCommand(
                    account=escrow_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=activation_total_minor,
                    memo="Originator subscription escrow released at activation",
                ),
                PostingCommand(
                    account=originator_payable_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=activation_total_minor,
                    memo="Par consideration payable to Loan Originator",
                ),
            ],
            tax_metadata={
                "client_money_flow_minor": 0,
                "originator_subscription_assigned_principal_minor": assigned_principal_minor,
            },
            metadata={
                ORIGINATOR_SUBSCRIPTION_ACTIVATION_FINGERPRINT_METADATA_KEY: (request_fingerprint),
                "activation_id": str(command.activation_id),
                "loan_id": str(command.loan_id),
                "originator_id": originator_id,
                "assigned_principal_minor": assigned_principal_minor,
                "escrow_balance_before_activation_minor": escrow_balance,
                "metadata": command.metadata or {},
            },
        )
    )
    event_metadata = {
        "activation_id": str(command.activation_id),
        "loan_id": str(command.loan_id),
        "originator_id": originator_id,
        "currency": currency.code,
        "assigned_principal_minor": assigned_principal_minor,
        "journal_entry_id": str(journal_entry.id),
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.originator_subscription_activated",
            target_type="LedgerJournalEntry",
            target_id=str(journal_entry.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="OriginatorSubscriptionActivated",
            aggregate_type="LedgerJournalEntry",
            aggregate_id=str(journal_entry.id),
            payload=event_metadata,
            idempotency_key=f"ledger:{journal_entry.id}:originator-subscription-activated",
        )
    )
    return OriginatorSubscriptionActivationLedgerResult(journal_entry=journal_entry)


@transaction.atomic
def settle_originator_claim_purchase_ledger(
    command: SettleOriginatorClaimPurchaseLedgerCommand,
) -> OriginatorClaimPurchaseLedgerResult:
    currency = _enabled_currency(command.currency)
    cash_consideration_minor = _validate_money(
        command.cash_consideration_minor,
        currency.code,
        "Originator claim cash consideration",
    )
    assigned_principal_minor = _validate_money(
        command.assigned_principal_minor,
        currency.code,
        "Originator claim assigned principal",
    )
    platform_fee_minor = _validate_nonnegative_money(
        command.platform_fee_minor,
        currency.code,
        "Originator claim platform fee",
    )
    originator_payable_minor = _validate_nonnegative_money(
        command.originator_payable_minor,
        currency.code,
        "Originator claim payable",
    )
    if platform_fee_minor + originator_payable_minor != cash_consideration_minor:
        raise LedgerValidationError(
            "Originator claim consideration must equal originator payable plus platform fee."
        )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    originator_id = _clean_required(str(command.originator_id), "Loan Originator id")
    investor = _investment_actor_for_id(command.actor, command.investor_user_id)
    investor_id = str(investor.pk)
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-originator-claim-purchase",
        idempotency_key,
    )
    request_fingerprint = _originator_claim_purchase_ledger_fingerprint(
        command,
        investor_user_id=investor_id,
        currency_code=currency.code,
        cash_consideration_minor=cash_consideration_minor,
        assigned_principal_minor=assigned_principal_minor,
        platform_fee_minor=platform_fee_minor,
        originator_payable_minor=originator_payable_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_originator_claim_purchase_ledger_result(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    require_verified_return_account(investor_id, currency.code)

    lots = _investment_lots_for_update(investor_user_id=investor_id, currency=currency)
    existing_after_locks = _existing_originator_claim_purchase_ledger_result(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_locks is not None:
        return existing_after_locks
    allocations = _consume_lots_for_investment(
        lots=lots,
        amount_minor=cash_consideration_minor,
        currency_code=currency.code,
        loan_funding_deadline=value_date,
        as_of=as_of,
    )
    investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{currency.code} investor balance liability {investor_id}",
    )
    originator_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE,
        currency=currency,
        owner_type="loan_originator",
        owner_id=originator_id,
        name=f"{currency.code} Loan Originator settlement payable {originator_id}",
    )
    postings = [
        PostingCommand(
            account=investor_liability_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=cash_consideration_minor,
            memo="Investor balance exchanged for assigned originator loan claim",
        ),
        PostingCommand(
            account=originator_payable_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=originator_payable_minor,
            memo="Loan Originator purchase consideration payable",
        ),
    ]
    if platform_fee_minor:
        platform_fee_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.PLATFORM_FEE_REVENUE,
            currency=currency,
            owner_type="garanta",
            owner_id="platform",
            name=f"{currency.code} platform fee revenue",
        )
        postings.append(
            PostingCommand(
                account=platform_fee_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=platform_fee_minor,
                memo="Loan Originator premium participation fee revenue",
            )
        )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="originator_claim_purchase_settled",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=cash_consideration_minor,
            net_amount_minor=originator_payable_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=investor_id,
            loan_id=str(command.loan_id),
            idempotency_key=journal_idempotency_key,
            postings=postings,
            tax_metadata={
                "originator_claim_assigned_principal_minor": assigned_principal_minor,
                "originator_claim_consideration_minor": cash_consideration_minor,
                "originator_payable_minor": originator_payable_minor,
                "platform_fee_revenue_minor": platform_fee_minor,
            },
            metadata={
                ORIGINATOR_CLAIM_PURCHASE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "purchase_id": str(command.purchase_id),
                "loan_id": str(command.loan_id),
                "originator_id": originator_id,
                "investor_user_id": investor_id,
                "assigned_principal_minor": assigned_principal_minor,
                "cash_consideration_minor": cash_consideration_minor,
                "platform_fee_minor": platform_fee_minor,
                "originator_payable_minor": originator_payable_minor,
                "investor_lot_allocations": allocations,
                "metadata": command.metadata or {},
            },
        )
    )
    event_metadata = {
        "purchase_id": str(command.purchase_id),
        "loan_id": str(command.loan_id),
        "originator_id": originator_id,
        "investor_user_id": investor_id,
        "currency": currency.code,
        "cash_consideration_minor": cash_consideration_minor,
        "assigned_principal_minor": assigned_principal_minor,
        "originator_payable_minor": originator_payable_minor,
        "platform_fee_minor": platform_fee_minor,
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.originator_claim_purchase_settled",
            target_type="LedgerJournalEntry",
            target_id=str(journal_entry.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="OriginatorClaimPurchaseSettled",
            aggregate_type="LedgerJournalEntry",
            aggregate_id=str(journal_entry.id),
            payload=event_metadata,
            idempotency_key=f"ledger:{journal_entry.id}:originator-claim-purchase",
        )
    )
    return OriginatorClaimPurchaseLedgerResult(
        journal_entry=journal_entry,
        investor_lot_allocations=allocations,
    )


@transaction.atomic
def finalize_originator_settlement_ledger(
    command: FinalizeOriginatorSettlementLedgerCommand,
) -> OriginatorSettlementLedgerResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    amount_minor = _validate_money(
        command.amount_minor,
        currency.code,
        "Loan Originator settlement amount",
    )
    purchase_amount_minor = _validate_nonnegative_money(
        command.purchase_amount_minor,
        currency.code,
        "Loan Originator purchase settlement amount",
    )
    servicing_amount_minor = _validate_nonnegative_money(
        command.servicing_amount_minor,
        currency.code,
        "Loan Originator servicing settlement amount",
    )
    if purchase_amount_minor + servicing_amount_minor != amount_minor:
        raise LedgerValidationError(
            "Purchase and servicing settlement amounts must equal the total."
        )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    originator_id = _clean_required(str(command.originator_id), "Loan Originator id")
    settlement_id = _clean_required(str(command.settlement_id), "Settlement id")
    collection_account_identifier = _clean_required(
        command.collection_account_identifier,
        "Collection account identifier",
    )
    payee_name = _clean_required(command.payee_name, "Payee name")
    payee_account_identifier = _clean_required(
        command.payee_account_identifier,
        "Payee account identifier",
    )
    purchase_ids = sorted({str(item).strip() for item in command.purchase_ids if str(item).strip()})
    repayment_ids = sorted(
        {str(item).strip() for item in command.repayment_ids if str(item).strip()}
    )
    if not purchase_ids and not repayment_ids:
        raise LedgerValidationError(
            "At least one originator purchase or servicing repayment is required."
        )
    request_fingerprint = _originator_settlement_ledger_fingerprint(
        command,
        currency_code=currency.code,
        amount_minor=amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_originator_settlement_ledger_result(
        idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    _validate_bank_dates_not_in_future(
        booking_date=command.booking_date,
        value_date=command.value_date,
    )
    purchase_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE,
        currency=currency,
        owner_type="loan_originator",
        owner_id=originator_id,
        name=f"{currency.code} Loan Originator settlement payable {originator_id}",
    )
    servicing_payable_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.ORIGINATOR_SERVICING_PAYABLE,
        currency=currency,
        owner_type="loan_originator",
        owner_id=originator_id,
        name=f"{currency.code} Loan Originator servicing payable {originator_id}",
    )
    locked_accounts = {
        account.account_type: account
        for account in LedgerAccount.objects.select_for_update()
        .filter(id__in=[purchase_payable_account.id, servicing_payable_account.id])
        .order_by("id")
    }
    purchase_payable_account = locked_accounts[LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE]
    servicing_payable_account = locked_accounts[LedgerAccountType.ORIGINATOR_SERVICING_PAYABLE]
    purchase_payable_balance = _credit_balance_for_account(purchase_payable_account)
    servicing_payable_balance = _credit_balance_for_account(servicing_payable_account)
    if purchase_payable_balance < purchase_amount_minor:
        raise LedgerValidationError(
            "Loan Originator purchase settlement exceeds the outstanding payable."
        )
    if servicing_payable_balance < servicing_amount_minor:
        raise LedgerValidationError(
            "Loan Originator servicing settlement exceeds the outstanding payable."
        )
    collection_cash_balance = _account_group_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.COLLECTION_CASH,
    )
    if collection_cash_balance < amount_minor:
        raise LedgerValidationError(
            "Collection cash balance is insufficient for Loan Originator settlement."
        )
    as_of = command.as_of or now_utc()
    metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "settlement_id": settlement_id,
        "originator_id": originator_id,
        "purchase_ids": purchase_ids,
        "repayment_ids": repayment_ids,
        "purchase_amount_minor": purchase_amount_minor,
        "servicing_amount_minor": servicing_amount_minor,
        "purchase_payable_balance_before_minor": purchase_payable_balance,
        "servicing_payable_balance_before_minor": servicing_payable_balance,
    }
    try:
        with transaction.atomic():
            bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(BankOperationType.ORIGINATOR_SETTLEMENT),
                status=BankOperationStatus.RECONCILED,
                amount_minor=amount_minor,
                currency=currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name="Garanta Finanzgruppe AG",
                payer_account_identifier=collection_account_identifier,
                payee_name=payee_name,
                payee_account_identifier=payee_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="OriginatorSettlement",
                linked_object_id=settlement_id,
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=as_of,
                notes=command.notes.strip(),
                metadata=metadata,
                idempotency_key=idempotency_key,
            )
    except IntegrityError:
        existing_after_race = _existing_originator_settlement_ledger_result(
            idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    collection_cash_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.COLLECTION_CASH,
        currency=currency,
        name=f"{currency.code} collection cash",
    )
    postings: list[PostingCommand] = []
    if purchase_amount_minor:
        postings.append(
            PostingCommand(
                account=purchase_payable_account,
                side=LedgerPostingSide.DEBIT,
                amount_minor=purchase_amount_minor,
                memo="Loan Originator purchase settlement payable cleared",
            )
        )
    if servicing_amount_minor:
        postings.append(
            PostingCommand(
                account=servicing_payable_account,
                side=LedgerPostingSide.DEBIT,
                amount_minor=servicing_amount_minor,
                memo="Loan Originator servicing payable cleared",
            )
        )
    postings.append(
        PostingCommand(
            account=collection_cash_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=amount_minor,
            memo="Collection cash paid to Loan Originator",
        )
    )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="originator_settlement_finalized",
            direction=LedgerDirection.OUT,
            currency=currency.code,
            gross_amount_minor=amount_minor,
            net_amount_minor=amount_minor,
            booking_date=command.booking_date,
            value_date=command.value_date,
            effective_at=as_of,
            received_at=_received_at_from_value_date(command.value_date),
            source_type="originator_settlement",
            source_id=settlement_id,
            idempotency_key=_derived_idempotency_key(
                "ledger-originator-settlement",
                idempotency_key,
            ),
            bank_operation=bank_operation,
            bank_reference=command.bank_reference.strip(),
            evidence_reference=command.evidence_reference.strip(),
            postings=postings,
            tax_metadata={
                "originator_settlement_minor": amount_minor,
                "originator_purchase_settlement_minor": purchase_amount_minor,
                "originator_servicing_settlement_minor": servicing_amount_minor,
                "client_money_flow_minor": amount_minor,
            },
            metadata=metadata,
        )
    )
    event_metadata = {
        **metadata,
        "currency": currency.code,
        "amount_minor": amount_minor,
        "bank_operation_id": str(bank_operation.id),
        "journal_entry_id": str(journal_entry.id),
    }
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.actor),
            action="ledger.originator_settlement_finalized",
            target_type="BankOperation",
            target_id=str(bank_operation.id),
            metadata=event_metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="OriginatorSettlementFinalized",
            aggregate_type="BankOperation",
            aggregate_id=str(bank_operation.id),
            payload=event_metadata,
            idempotency_key=f"bank-operation:{bank_operation.id}:originator-settlement",
        )
    )
    return OriginatorSettlementLedgerResult(
        bank_operation=bank_operation,
        journal_entry=journal_entry,
    )


@transaction.atomic
def settle_secondary_market_purchase_ledger(
    command: SettleSecondaryMarketPurchaseLedgerCommand,
) -> SecondaryMarketPurchaseLedgerResult:
    currency = _enabled_currency(command.currency)
    current_principal_minor = _validate_money(
        command.current_principal_minor,
        currency.code,
        "Secondary-market current principal",
    )
    # U33-DEC-06: a principal price of zero is allowed; the buyer then pays the accrued interest.
    transfer_price_minor = _validate_nonnegative_money(
        command.transfer_price_minor,
        currency.code,
        "Secondary-market transfer price",
    )
    accrued_interest_minor = _validate_nonnegative_money(
        command.accrued_interest_minor,
        currency.code,
        "Secondary-market accrued interest",
    )
    maker_fee_minor = _validate_nonnegative_money(
        command.maker_fee_minor,
        currency.code,
        "Secondary-market maker fee",
    )
    taker_fee_minor = _validate_nonnegative_money(
        command.taker_fee_minor,
        currency.code,
        "Secondary-market taker fee",
    )
    seller_net_proceeds_minor = _validate_money(
        command.seller_net_proceeds_minor,
        currency.code,
        "Secondary-market seller net proceeds",
    )
    buyer_total_cost_minor = _validate_money(
        command.buyer_total_cost_minor,
        currency.code,
        "Secondary-market buyer total cost",
    )
    if transfer_price_minor + accrued_interest_minor - maker_fee_minor != seller_net_proceeds_minor:
        raise LedgerValidationError(
            "Secondary-market seller net must equal transfer price plus accrued interest "
            "minus maker fee."
        )
    if transfer_price_minor + accrued_interest_minor + taker_fee_minor != buyer_total_cost_minor:
        raise LedgerValidationError(
            "Secondary-market buyer total must equal transfer price plus accrued interest "
            "plus taker fee."
        )
    if seller_net_proceeds_minor + maker_fee_minor + taker_fee_minor != buyer_total_cost_minor:
        raise LedgerValidationError("Secondary-market purchase postings would not balance.")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    buyer = _investment_actor_for_id(command.actor, command.buyer_user_id)
    buyer_id = str(buyer.pk)
    seller = _lender_account_for_id(command.seller_user_id)
    seller_id = str(seller.pk)
    if buyer_id == seller_id:
        raise LedgerValidationError("Buyer and seller must be different investors.")
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-secondary-market-purchase",
        idempotency_key,
    )
    request_fingerprint = _secondary_market_purchase_ledger_fingerprint(
        command,
        buyer_user_id=buyer_id,
        seller_user_id=seller_id,
        currency_code=currency.code,
        current_principal_minor=current_principal_minor,
        transfer_price_minor=transfer_price_minor,
        accrued_interest_minor=accrued_interest_minor,
        maker_fee_minor=maker_fee_minor,
        taker_fee_minor=taker_fee_minor,
        seller_net_proceeds_minor=seller_net_proceeds_minor,
        buyer_total_cost_minor=buyer_total_cost_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_secondary_market_purchase_ledger_result(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing
    require_verified_return_account(buyer_id, currency.code)

    lots = _investment_lots_for_update(investor_user_id=buyer_id, currency=currency)
    existing_after_locks = _existing_secondary_market_purchase_ledger_result(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_locks is not None:
        return existing_after_locks
    buyer_lot_allocations = _consume_lots_for_investment(
        lots=lots,
        amount_minor=buyer_total_cost_minor,
        currency_code=currency.code,
        loan_funding_deadline=value_date,
        as_of=as_of,
    )

    buyer_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=buyer_id,
        name=f"{currency.code} investor balance liability {buyer_id}",
    )
    seller_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=currency,
        owner_type="investor",
        owner_id=seller_id,
        name=f"{currency.code} investor balance liability {seller_id}",
    )
    postings = [
        PostingCommand(
            account=buyer_liability_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=buyer_total_cost_minor,
            memo="Secondary-market buyer balance debited",
        ),
        PostingCommand(
            account=seller_liability_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=seller_net_proceeds_minor,
            memo="Secondary-market seller proceeds credited",
        ),
    ]
    platform_fee_minor = maker_fee_minor + taker_fee_minor
    if platform_fee_minor > 0:
        platform_fee_revenue_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.PLATFORM_FEE_REVENUE,
            currency=currency,
            owner_type="garanta",
            owner_id="platform",
            name=f"{currency.code} platform fee revenue",
        )
        postings.append(
            PostingCommand(
                account=platform_fee_revenue_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=platform_fee_minor,
                memo="Secondary-market maker and taker fee revenue",
            )
        )
    journal_entry = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="secondary_market_purchase_settled",
            direction=LedgerDirection.INTERNAL,
            currency=currency.code,
            gross_amount_minor=buyer_total_cost_minor,
            net_amount_minor=seller_net_proceeds_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=buyer_id,
            loan_id=str(command.loan_id),
            idempotency_key=journal_idempotency_key,
            postings=postings,
            tax_metadata={
                "client_money_transfer_minor": transfer_price_minor + accrued_interest_minor,
                "platform_fee_revenue_minor": platform_fee_minor,
                "secondary_market_transfer_price_minor": transfer_price_minor,
                "secondary_market_accrued_interest_minor": accrued_interest_minor,
                "secondary_market_maker_fee_minor": maker_fee_minor,
                "secondary_market_taker_fee_minor": taker_fee_minor,
            },
            metadata={
                SECONDARY_MARKET_PURCHASE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "purchase_id": str(command.purchase_id),
                "listing_id": str(command.listing_id),
                "loan_id": str(command.loan_id),
                "buyer_user_id": buyer_id,
                "seller_user_id": seller_id,
                "current_principal_minor": current_principal_minor,
                "transfer_price_minor": transfer_price_minor,
                "accrued_interest_minor": accrued_interest_minor,
                "maker_fee_minor": maker_fee_minor,
                "taker_fee_minor": taker_fee_minor,
                "seller_net_proceeds_minor": seller_net_proceeds_minor,
                "buyer_total_cost_minor": buyer_total_cost_minor,
                "buyer_lot_allocations": buyer_lot_allocations,
                "metadata": command.metadata or {},
            },
        )
    )
    investment_deadline_at, withdrawal_deadline_at = _lot_deadlines(as_of)
    _validate_lot_conservation_values(
        original_amount_minor=seller_net_proceeds_minor,
        available_amount_minor=seller_net_proceeds_minor,
        currency_code=currency.code,
    )
    seller_balance_lot = InvestorBalanceLot.objects.create(
        investor_user_id=seller_id,
        currency=currency,
        source_journal_entry=journal_entry,
        source_type=BalanceLotSourceType.SECONDARY_MARKET_PROCEEDS,
        source_id=source_id,
        received_at=as_of,
        investment_deadline_at=investment_deadline_at,
        withdrawal_deadline_at=withdrawal_deadline_at,
        original_amount_minor=seller_net_proceeds_minor,
        available_amount_minor=seller_net_proceeds_minor,
        return_after_days=balance_auto_return_after_days(),
        lineage=[
            {
                "source_type": source_type,
                "source_id": source_id,
                "purchase_id": str(command.purchase_id),
                "listing_id": str(command.listing_id),
                "loan_id": str(command.loan_id),
                "buyer_user_id": buyer_id,
                "seller_user_id": seller_id,
                "current_principal_minor": current_principal_minor,
                "transfer_price_minor": transfer_price_minor,
                "accrued_interest_minor": accrued_interest_minor,
                "maker_fee_minor": maker_fee_minor,
                "taker_fee_minor": taker_fee_minor,
                "seller_net_proceeds_minor": seller_net_proceeds_minor,
                "buyer_total_cost_minor": buyer_total_cost_minor,
                "metadata": command.metadata or {},
            }
        ],
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.secondary_market_purchase_settled",
            target_type="LedgerJournalEntry",
            target_id=str(journal_entry.id),
            metadata={
                "purchase_id": str(command.purchase_id),
                "listing_id": str(command.listing_id),
                "loan_id": str(command.loan_id),
                "buyer_user_id": buyer_id,
                "seller_user_id": seller_id,
                "currency": currency.code,
                "buyer_total_cost_minor": buyer_total_cost_minor,
                "seller_net_proceeds_minor": seller_net_proceeds_minor,
                "platform_fee_minor": platform_fee_minor,
                "seller_balance_lot_id": str(seller_balance_lot.id),
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="SecondaryMarketPurchaseSettled",
            aggregate_type="LedgerJournalEntry",
            aggregate_id=str(journal_entry.id),
            payload={
                "purchase_id": str(command.purchase_id),
                "listing_id": str(command.listing_id),
                "loan_id": str(command.loan_id),
                "buyer_user_id": buyer_id,
                "seller_user_id": seller_id,
                "currency": currency.code,
                "buyer_total_cost_minor": buyer_total_cost_minor,
                "seller_net_proceeds_minor": seller_net_proceeds_minor,
                "platform_fee_minor": platform_fee_minor,
                "seller_balance_lot_id": str(seller_balance_lot.id),
            },
            idempotency_key=f"ledger:{journal_entry.id}:secondary-market-purchase-settled",
        )
    )
    return SecondaryMarketPurchaseLedgerResult(
        journal_entry=journal_entry,
        seller_balance_lot=seller_balance_lot,
        buyer_lot_allocations=buyer_lot_allocations,
    )


@transaction.atomic
def execute_investor_fx_exchange_ledger(
    command: ExecuteInvestorFxExchangeLedgerCommand,
) -> InvestorFxExchangeLedgerResult:
    source_currency = _enabled_currency(command.source_currency)
    target_currency = _enabled_currency(command.target_currency)
    if source_currency.code == target_currency.code:
        raise LedgerValidationError("FX source and target currencies must differ.")
    source_amount_minor = _validate_money(
        command.source_amount_minor,
        source_currency.code,
        "FX source amount",
    )
    gross_target_amount_minor = _validate_money(
        command.gross_target_amount_minor,
        target_currency.code,
        "FX gross target amount",
    )
    target_amount_minor = _validate_money(
        command.target_amount_minor,
        target_currency.code,
        "FX target amount",
    )
    fee_minor = _validate_nonnegative_money(
        command.fee_minor,
        target_currency.code,
        "FX fee",
    )
    if target_amount_minor + fee_minor != gross_target_amount_minor:
        raise LedgerValidationError("FX gross target amount must equal target amount plus fee.")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    investor = _investment_actor_for_id(command.actor, command.investor_user_id)
    investor_id = str(investor.pk)
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    source_journal_key = _derived_idempotency_key("ledger-fx-source", idempotency_key)
    target_journal_key = _derived_idempotency_key("ledger-fx-target", idempotency_key)
    request_fingerprint = _fx_exchange_request_fingerprint(
        command,
        investor_user_id=investor_id,
        source_currency_code=source_currency.code,
        target_currency_code=target_currency.code,
        source_amount_minor=source_amount_minor,
        gross_target_amount_minor=gross_target_amount_minor,
        target_amount_minor=target_amount_minor,
        fee_minor=fee_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_fx_exchange_ledger_result(
        source_journal_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    lots = _fx_source_lots_for_update(investor_user_id=investor_id, currency=source_currency)
    existing_after_locks = _existing_fx_exchange_ledger_result(
        source_journal_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing_after_locks is not None:
        return existing_after_locks
    source_allocations = _consume_lots_for_fx(
        lots=lots,
        amount_minor=source_amount_minor,
        currency_code=source_currency.code,
        as_of=as_of,
    )
    inherited_investment_deadline_at = min(
        datetime.fromisoformat(str(allocation["investment_deadline_at"]))
        for allocation in source_allocations
    )
    inherited_withdrawal_deadline_at = min(
        datetime.fromisoformat(str(allocation["withdrawal_deadline_at"]))
        for allocation in source_allocations
    )
    # Q01: FX proceeds keep the return days of their source (the strictest of them).
    inherited_return_after_days = min(
        InvestorBalanceLot.objects.filter(
            id__in=[str(allocation["lot_id"]) for allocation in source_allocations]
        ).values_list("return_after_days", flat=True),
        default=balance_auto_return_after_days(),
    )

    target_fx_clearing_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.FX_CLEARING,
        currency=target_currency,
        owner_type="fx",
        owner_id="platform",
        name=f"{target_currency.code} FX clearing",
    )
    target_investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=target_currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{target_currency.code} investor balance liability {investor_id}",
    )
    target_postings = [
        PostingCommand(
            account=target_fx_clearing_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=gross_target_amount_minor,
            memo="FX target currency receivable created",
        ),
        PostingCommand(
            account=target_investor_liability_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=target_amount_minor,
            memo="FX target balance credited to investor",
        ),
    ]
    if fee_minor > 0:
        target_fee_revenue_account = get_or_create_ledger_account(
            account_type=LedgerAccountType.FX_FEE_REVENUE,
            currency=target_currency,
            owner_type="garanta",
            owner_id="platform",
            name=f"{target_currency.code} FX fee revenue",
        )
        target_postings.append(
            PostingCommand(
                account=target_fee_revenue_account,
                side=LedgerPostingSide.CREDIT,
                amount_minor=fee_minor,
                memo="FX platform fee revenue",
            )
        )
    target_journal = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="investor_fx_target_balance_credited",
            direction=LedgerDirection.INTERNAL,
            currency=target_currency.code,
            gross_amount_minor=gross_target_amount_minor,
            net_amount_minor=target_amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=investor_id,
            idempotency_key=target_journal_key,
            postings=target_postings,
            tax_metadata={
                "client_money_flow_minor": target_amount_minor,
                "fx_fee_revenue_minor": fee_minor,
            },
            metadata={
                FX_EXCHANGE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "source_currency": source_currency.code,
                "source_amount_minor": source_amount_minor,
                "gross_target_amount_minor": gross_target_amount_minor,
                "target_amount_minor": target_amount_minor,
                "fee_minor": fee_minor,
            },
        )
    )
    _validate_lot_conservation_values(
        original_amount_minor=target_amount_minor,
        available_amount_minor=target_amount_minor,
        currency_code=target_currency.code,
    )
    target_lot = InvestorBalanceLot.objects.create(
        investor_user_id=investor_id,
        currency=target_currency,
        source_journal_entry=target_journal,
        source_type=BalanceLotSourceType.FX_PROCEEDS,
        source_id=source_id,
        received_at=as_of,
        investment_deadline_at=inherited_investment_deadline_at,
        withdrawal_deadline_at=inherited_withdrawal_deadline_at,
        original_amount_minor=target_amount_minor,
        available_amount_minor=target_amount_minor,
        return_after_days=inherited_return_after_days,
        lineage=[
            {
                "source_type": source_type,
                "source_id": source_id,
                "source_currency": source_currency.code,
                "target_currency": target_currency.code,
                "source_lot_allocations": source_allocations,
                "gross_target_amount_minor": gross_target_amount_minor,
                "target_amount_minor": target_amount_minor,
                "fee_minor": fee_minor,
                "inherited_investment_deadline_at": inherited_investment_deadline_at.isoformat(),
                "inherited_withdrawal_deadline_at": inherited_withdrawal_deadline_at.isoformat(),
                "metadata": command.metadata or {},
            }
        ],
    )

    source_investor_liability_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        currency=source_currency,
        owner_type="investor",
        owner_id=investor_id,
        name=f"{source_currency.code} investor balance liability {investor_id}",
    )
    source_fx_clearing_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.FX_CLEARING,
        currency=source_currency,
        owner_type="fx",
        owner_id="platform",
        name=f"{source_currency.code} FX clearing",
    )
    source_journal = post_journal_entry(
        PostJournalEntryCommand(
            actor=command.actor,
            event_type="investor_fx_source_balance_converted",
            direction=LedgerDirection.INTERNAL,
            currency=source_currency.code,
            gross_amount_minor=source_amount_minor,
            net_amount_minor=source_amount_minor,
            booking_date=value_date,
            value_date=value_date,
            effective_at=as_of,
            received_at=as_of,
            source_type=source_type,
            source_id=source_id,
            lender_user_id=investor_id,
            idempotency_key=source_journal_key,
            postings=[
                PostingCommand(
                    account=source_investor_liability_account,
                    side=LedgerPostingSide.DEBIT,
                    amount_minor=source_amount_minor,
                    memo="FX source balance debited from investor",
                ),
                PostingCommand(
                    account=source_fx_clearing_account,
                    side=LedgerPostingSide.CREDIT,
                    amount_minor=source_amount_minor,
                    memo="FX source currency clearing credited",
                ),
            ],
            tax_metadata={
                "client_money_flow_minor": source_amount_minor,
            },
            metadata={
                FX_EXCHANGE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                "target_journal_entry_id": str(target_journal.id),
                "target_balance_lot_id": str(target_lot.id),
                "source_lot_allocations": source_allocations,
                "target_currency": target_currency.code,
                "gross_target_amount_minor": gross_target_amount_minor,
                "target_amount_minor": target_amount_minor,
                "fee_minor": fee_minor,
            },
        )
    )
    return InvestorFxExchangeLedgerResult(
        source_journal_entry=source_journal,
        target_journal_entry=target_journal,
        target_balance_lot=target_lot,
        source_lot_allocations=source_allocations,
    )


@transaction.atomic
def declare_fx_external_settlement_ledger(
    command: DeclareFxExternalSettlementLedgerCommand,
) -> FxExternalSettlementLedgerResult:
    _require_admin_actor(command.actor)
    sold_currency = _enabled_currency(command.sold_currency)
    bought_currency = _enabled_currency(command.bought_currency)
    if sold_currency.code == bought_currency.code:
        raise LedgerValidationError("FX external settlement currencies must differ.")
    sold_amount_minor = _validate_money(
        command.sold_amount_minor,
        sold_currency.code,
        "FX external sold amount",
    )
    bought_amount_minor = _validate_money(
        command.bought_amount_minor,
        bought_currency.code,
        "FX external bought amount",
    )
    settlement_id = _clean_required(str(command.settlement_id), "FX settlement id")
    collection_account_identifier = _clean_required(
        command.collection_account_identifier,
        "Collection account identifier",
    )
    bought_collection_account_identifier = (
        command.bought_collection_account_identifier.strip() or collection_account_identifier
    )
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    confirmed_at = command.as_of or now_utc()
    received_at = _received_at_from_value_date(command.value_date)
    sold_bank_key = _derived_idempotency_key("bank-fx-external-sold", idempotency_key)
    bought_bank_key = _derived_idempotency_key("bank-fx-external-bought", idempotency_key)
    sold_journal_key = _derived_idempotency_key("ledger-fx-external-sold", idempotency_key)
    bought_journal_key = _derived_idempotency_key("ledger-fx-external-bought", idempotency_key)
    request_fingerprint = _fx_external_settlement_request_fingerprint(
        command,
        sold_currency_code=sold_currency.code,
        bought_currency_code=bought_currency.code,
        sold_amount_minor=sold_amount_minor,
        bought_amount_minor=bought_amount_minor,
        idempotency_key=idempotency_key,
    )
    existing = _existing_fx_external_settlement_ledger_result(
        sold_journal_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    bank_metadata = {
        REQUEST_FINGERPRINT_METADATA_KEY: request_fingerprint,
        "settlement_id": settlement_id,
        "sold_currency": sold_currency.code,
        "bought_currency": bought_currency.code,
        "sold_amount_minor": sold_amount_minor,
        "bought_amount_minor": bought_amount_minor,
        "metadata": command.metadata or {},
    }
    actor_ref = actor_ref_for_user(command.actor)
    try:
        with transaction.atomic():
            sold_bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(
                    BankOperationType.CURRENCY_EXCHANGE_EXTERNAL_SETTLEMENT
                ),
                status=BankOperationStatus.RECONCILED,
                amount_minor=sold_amount_minor,
                currency=sold_currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=collection_account_identifier,
                payer_name="Garanta Finanzgruppe AG",
                payer_account_identifier=collection_account_identifier,
                payee_name="External FX counterparty",
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="fx_external_settlement",
                linked_object_id=settlement_id,
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=confirmed_at,
                notes=command.notes.strip(),
                metadata={**bank_metadata, "side": "sold"},
                idempotency_key=sold_bank_key,
            )
            bought_bank_operation = BankOperation.objects.create(
                operation_type=_bank_operation_type(
                    BankOperationType.CURRENCY_EXCHANGE_EXTERNAL_SETTLEMENT
                ),
                status=BankOperationStatus.RECONCILED,
                amount_minor=bought_amount_minor,
                currency=bought_currency,
                booking_date=command.booking_date,
                value_date=command.value_date,
                collection_account_identifier=bought_collection_account_identifier,
                payer_name="External FX counterparty",
                payee_name="Garanta Finanzgruppe AG",
                payee_account_identifier=bought_collection_account_identifier,
                bank_reference=command.bank_reference.strip(),
                payment_reference=command.payment_reference.strip(),
                linked_object_type="fx_external_settlement",
                linked_object_id=settlement_id,
                evidence_reference=command.evidence_reference.strip(),
                confirmed_by_admin_id=command.actor.pk,
                confirmed_at=confirmed_at,
                notes=command.notes.strip(),
                metadata={**bank_metadata, "side": "bought"},
                idempotency_key=bought_bank_key,
            )
            bought_collection_cash_account = get_or_create_ledger_account(
                account_type=LedgerAccountType.COLLECTION_CASH,
                currency=bought_currency,
                name=f"{bought_currency.code} collection cash",
            )
            bought_fx_clearing_account = get_or_create_ledger_account(
                account_type=LedgerAccountType.FX_CLEARING,
                currency=bought_currency,
                owner_type="fx",
                owner_id="platform",
                name=f"{bought_currency.code} FX clearing",
            )
            bought_journal = post_journal_entry(
                PostJournalEntryCommand(
                    actor=command.actor,
                    event_type="fx_external_target_cash_settled",
                    direction=LedgerDirection.IN,
                    currency=bought_currency.code,
                    gross_amount_minor=bought_amount_minor,
                    net_amount_minor=bought_amount_minor,
                    booking_date=command.booking_date,
                    value_date=command.value_date,
                    effective_at=confirmed_at,
                    received_at=received_at,
                    source_type="fx_external_settlement",
                    source_id=settlement_id,
                    bank_operation=bought_bank_operation,
                    bank_reference=command.bank_reference.strip(),
                    evidence_reference=command.evidence_reference.strip(),
                    idempotency_key=bought_journal_key,
                    postings=[
                        PostingCommand(
                            account=bought_collection_cash_account,
                            side=LedgerPostingSide.DEBIT,
                            amount_minor=bought_amount_minor,
                            memo="External FX bought currency received",
                        ),
                        PostingCommand(
                            account=bought_fx_clearing_account,
                            side=LedgerPostingSide.CREDIT,
                            amount_minor=bought_amount_minor,
                            memo="External FX target clearing settled",
                        ),
                    ],
                    tax_metadata={
                        "external_fx_settlement_minor": bought_amount_minor,
                    },
                    metadata={
                        FX_EXTERNAL_SETTLEMENT_FINGERPRINT_METADATA_KEY: request_fingerprint,
                        "settlement_id": settlement_id,
                        "sold_currency": sold_currency.code,
                        "bought_currency": bought_currency.code,
                        "sold_amount_minor": sold_amount_minor,
                        "bought_amount_minor": bought_amount_minor,
                        "sold_bank_operation_id": str(sold_bank_operation.id),
                        "bought_bank_operation_id": str(bought_bank_operation.id),
                        "metadata": command.metadata or {},
                    },
                )
            )
            sold_collection_cash_account = get_or_create_ledger_account(
                account_type=LedgerAccountType.COLLECTION_CASH,
                currency=sold_currency,
                name=f"{sold_currency.code} collection cash",
            )
            sold_fx_clearing_account = get_or_create_ledger_account(
                account_type=LedgerAccountType.FX_CLEARING,
                currency=sold_currency,
                owner_type="fx",
                owner_id="platform",
                name=f"{sold_currency.code} FX clearing",
            )
            sold_journal = post_journal_entry(
                PostJournalEntryCommand(
                    actor=command.actor,
                    event_type="fx_external_source_cash_settled",
                    direction=LedgerDirection.OUT,
                    currency=sold_currency.code,
                    gross_amount_minor=sold_amount_minor,
                    net_amount_minor=sold_amount_minor,
                    booking_date=command.booking_date,
                    value_date=command.value_date,
                    effective_at=confirmed_at,
                    received_at=received_at,
                    source_type="fx_external_settlement",
                    source_id=settlement_id,
                    bank_operation=sold_bank_operation,
                    bank_reference=command.bank_reference.strip(),
                    evidence_reference=command.evidence_reference.strip(),
                    idempotency_key=sold_journal_key,
                    postings=[
                        PostingCommand(
                            account=sold_fx_clearing_account,
                            side=LedgerPostingSide.DEBIT,
                            amount_minor=sold_amount_minor,
                            memo="External FX source clearing settled",
                        ),
                        PostingCommand(
                            account=sold_collection_cash_account,
                            side=LedgerPostingSide.CREDIT,
                            amount_minor=sold_amount_minor,
                            memo="External FX sold currency paid out",
                        ),
                    ],
                    tax_metadata={
                        "external_fx_settlement_minor": sold_amount_minor,
                    },
                    metadata={
                        FX_EXTERNAL_SETTLEMENT_FINGERPRINT_METADATA_KEY: request_fingerprint,
                        "settlement_id": settlement_id,
                        "sold_currency": sold_currency.code,
                        "bought_currency": bought_currency.code,
                        "sold_amount_minor": sold_amount_minor,
                        "bought_amount_minor": bought_amount_minor,
                        "sold_bank_operation_id": str(sold_bank_operation.id),
                        "bought_bank_operation_id": str(bought_bank_operation.id),
                        "bought_journal_entry_id": str(bought_journal.id),
                        "metadata": command.metadata or {},
                    },
                )
            )
    except IntegrityError:
        existing_after_race = _existing_fx_external_settlement_ledger_result(
            sold_journal_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race

    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.fx_external_settlement_declared",
            target_type="FxExternalSettlement",
            target_id=settlement_id,
            metadata={
                "sold_currency": sold_currency.code,
                "bought_currency": bought_currency.code,
                "sold_amount_minor": sold_amount_minor,
                "bought_amount_minor": bought_amount_minor,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="FxExternalSettlementLedgerPosted",
            aggregate_type="FxExternalSettlement",
            aggregate_id=settlement_id,
            payload={
                "sold_currency": sold_currency.code,
                "bought_currency": bought_currency.code,
                "sold_amount_minor": sold_amount_minor,
                "bought_amount_minor": bought_amount_minor,
                "sold_journal_entry_id": str(sold_journal.id),
                "bought_journal_entry_id": str(bought_journal.id),
            },
            idempotency_key=f"fx-external-settlement:{settlement_id}:ledger-posted",
        )
    )
    return FxExternalSettlementLedgerResult(
        sold_bank_operation=cast(BankOperation, sold_bank_operation),
        bought_bank_operation=cast(BankOperation, bought_bank_operation),
        sold_journal_entry=sold_journal,
        bought_journal_entry=bought_journal,
    )


@transaction.atomic
def close_primary_loan_funding(
    command: ClosePrimaryLoanFundingCommand,
) -> ClosePrimaryLoanFundingResult:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    accepted_principal = _validate_money(
        command.accepted_principal_minor,
        currency.code,
        "Accepted funded principal",
    )
    if type(command.borrower_success_fee_bps) is not int:
        raise LedgerValidationError("Borrower success fee must be an integer bps value.")
    if command.borrower_success_fee_bps < 0 or command.borrower_success_fee_bps > 10_000:
        raise LedgerValidationError("Borrower success fee must be between 0 and 10,000 bps.")
    idempotency_key = _clean_idempotency_key(command.idempotency_key)
    source_type = _clean_required(command.source_type, "Source type")
    source_id = _clean_required(command.source_id, "Source id")
    as_of = command.as_of or now_utc()
    value_date = business_date(as_of)
    # The BANXUM/Garanta fee is recognized as revenue at borrower disbursement,
    # not at funding close. The full accepted principal moves into the borrower
    # payable; the planned fee is recorded as evidence only.
    borrower_success_fee = int(
        (
            Decimal(accepted_principal)
            * Decimal(command.borrower_success_fee_bps)
            / Decimal(10_000)
        ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    )
    borrower_disbursement_payable = accepted_principal
    journal_idempotency_key = _derived_idempotency_key(
        "ledger-primary-loan-close",
        idempotency_key,
    )
    request_fingerprint = _primary_loan_close_request_fingerprint(
        command,
        currency_code=currency.code,
        accepted_principal_minor=accepted_principal,
        borrower_success_fee_minor=borrower_success_fee,
        borrower_disbursement_payable_minor=borrower_disbursement_payable,
        idempotency_key=idempotency_key,
    )
    existing = _existing_primary_loan_close(
        journal_idempotency_key,
        expected_fingerprint=request_fingerprint,
    )
    if existing is not None:
        return existing

    loan_funding_escrow_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.LOAN_FUNDING_ESCROW,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} loan funding escrow {command.loan_id}",
    )
    escrow_balance = _credit_balance_for_account(loan_funding_escrow_account)
    if escrow_balance < accepted_principal:
        raise LedgerValidationError("Loan funding escrow has insufficient balance to close.")
    borrower_disbursement_account = get_or_create_ledger_account(
        account_type=LedgerAccountType.BORROWER_DISBURSEMENT_PAYABLE,
        currency=currency,
        owner_type="loan",
        owner_id=str(command.loan_id),
        name=f"{currency.code} borrower disbursement payable loan {command.loan_id}",
    )
    postings = [
        PostingCommand(
            account=loan_funding_escrow_account,
            side=LedgerPostingSide.DEBIT,
            amount_minor=accepted_principal,
            memo="Loan funding escrow closed into borrower payable",
        ),
        PostingCommand(
            account=borrower_disbursement_account,
            side=LedgerPostingSide.CREDIT,
            amount_minor=borrower_disbursement_payable,
            memo="Borrower disbursement payable for full funded principal",
        ),
    ]
    try:
        journal_entry = post_journal_entry(
            PostJournalEntryCommand(
                actor=command.actor,
                event_type="primary_loan_funding_closed",
                direction=LedgerDirection.INTERNAL,
                currency=currency.code,
                gross_amount_minor=accepted_principal,
                net_amount_minor=borrower_disbursement_payable,
                booking_date=value_date,
                value_date=value_date,
                effective_at=as_of,
                received_at=as_of,
                source_type=source_type,
                source_id=source_id,
                borrower_id=str(command.borrower_id),
                loan_id=str(command.loan_id),
                idempotency_key=journal_idempotency_key,
                postings=postings,
                tax_metadata={
                    "garanta_revenue_minor": 0,
                    "client_money_flow_minor": accepted_principal,
                },
                metadata={
                    PRIMARY_LOAN_CLOSE_FINGERPRINT_METADATA_KEY: request_fingerprint,
                    "borrower_success_fee_bps": command.borrower_success_fee_bps,
                    "planned_borrower_success_fee_minor": borrower_success_fee,
                    "fee_booking_policy": "at_disbursement",
                    "borrower_disbursement_payable_minor": borrower_disbursement_payable,
                    "escrow_balance_before_close_minor": escrow_balance,
                },
            )
        )
    except IntegrityError:
        existing_after_race = _existing_primary_loan_close(
            journal_idempotency_key,
            expected_fingerprint=request_fingerprint,
        )
        if existing_after_race is None:
            raise
        return existing_after_race
    return ClosePrimaryLoanFundingResult(
        journal_entry=journal_entry,
        borrower_success_fee_minor=borrower_success_fee,
        borrower_disbursement_payable_minor=borrower_disbursement_payable,
    )


def investor_balance_liability_minor(*, currency: Currency) -> int:
    aggregate = InvestorBalanceLot.objects.filter(currency=currency).aggregate(
        total=Sum("available_amount_minor")
    )
    return int(aggregate["total"] or 0)


def investor_balance_liability_posting_minor(*, currency: Currency) -> int:
    account_ids = LedgerAccount.objects.filter(
        currency=currency,
        account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
    ).values_list("id", flat=True)
    debit_total = (
        LedgerPosting.objects.filter(
            account_id__in=account_ids,
            side=LedgerPostingSide.DEBIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    credit_total = (
        LedgerPosting.objects.filter(
            account_id__in=account_ids,
            side=LedgerPostingSide.CREDIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    return int(credit_total) - int(debit_total)


def investor_balance_integrity_breaks(
    *,
    currency: Currency,
) -> list[InvestorBalanceIntegrityBreak]:
    lot_totals: dict[str, int] = {}
    for lot in InvestorBalanceLot.objects.filter(currency=currency):
        _validate_lot_conservation(lot)
        investor_id = str(lot.investor_user_id)
        lot_totals[investor_id] = lot_totals.get(investor_id, 0) + lot.available_amount_minor

    posting_totals: dict[str, int] = {}
    postings = LedgerPosting.objects.filter(
        currency=currency,
        account__account_type=LedgerAccountType.INVESTOR_BALANCE_LIABILITY,
        account__owner_type="investor",
    ).select_related("account")
    for posting in postings:
        investor_id = posting.account.owner_id
        if not investor_id:
            continue
        signed_amount = posting.amount_minor
        if posting.side == LedgerPostingSide.DEBIT:
            signed_amount = -signed_amount
        posting_totals[investor_id] = posting_totals.get(investor_id, 0) + signed_amount

    breaks: list[InvestorBalanceIntegrityBreak] = []
    for investor_id in sorted(set(lot_totals) | set(posting_totals)):
        lot_total = lot_totals.get(investor_id, 0)
        posting_total = posting_totals.get(investor_id, 0)
        if lot_total != posting_total:
            breaks.append(
                InvestorBalanceIntegrityBreak(
                    investor_user_id=investor_id,
                    currency=currency.code,
                    lot_available_minor=lot_total,
                    liability_posting_minor=posting_total,
                    difference_minor=lot_total - posting_total,
                )
            )
    return breaks


def _account_group_balance_minor(
    *,
    currency: Currency,
    account_type: str,
) -> int:
    account_ids = LedgerAccount.objects.filter(
        currency=currency,
        account_type=account_type,
    ).values_list("id", flat=True)
    debit_total = (
        LedgerPosting.objects.filter(
            account_id__in=account_ids,
            side=LedgerPostingSide.DEBIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    credit_total = (
        LedgerPosting.objects.filter(
            account_id__in=account_ids,
            side=LedgerPostingSide.CREDIT,
        ).aggregate(total=Sum("amount_minor"))["total"]
        or 0
    )
    return int(debit_total) - int(credit_total)


def _credit_balance_minor(
    *,
    currency: Currency,
    account_type: str,
) -> int:
    return -_account_group_balance_minor(currency=currency, account_type=account_type)


@transaction.atomic
def create_reconciliation_snapshot(
    command: CreateReconciliationSnapshotCommand,
) -> ReconciliationSnapshot:
    _require_admin_actor(command.actor)
    currency = _enabled_currency(command.currency)
    bank_stated_balance = _validate_nonnegative_money(
        command.bank_stated_balance_minor,
        currency.code,
        "Bank-stated balance",
    )
    pending_exception_balance = _validate_nonnegative_money(
        command.pending_exception_balance_minor,
        currency.code,
        "Pending exception balance",
    )
    investor_balance = investor_balance_liability_minor(currency=currency)
    investor_posting_balance = investor_balance_liability_posting_minor(currency=currency)
    integrity_breaks = investor_balance_integrity_breaks(currency=currency)
    platform_accrued_revenue = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.GARANTA_ACCRUED_REVENUE,
    )
    platform_fee_revenue = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.PLATFORM_FEE_REVENUE,
    )
    fx_fee_revenue = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.FX_FEE_REVENUE,
    )
    garanta_accrued = platform_accrued_revenue + platform_fee_revenue + fx_fee_revenue
    fx_clearing = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.FX_CLEARING,
    )
    suspense = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.SUSPENSE_UNMATCHED_CASH,
    )
    withdrawal_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.WITHDRAWAL_PAYABLE,
    )
    borrower_disbursement_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.BORROWER_DISBURSEMENT_PAYABLE,
    )
    recovery_distribution_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.RECOVERY_DISTRIBUTION_PAYABLE,
    )
    originator_settlement_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE,
    )
    originator_servicing_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.ORIGINATOR_SERVICING_PAYABLE,
    )
    # Investor money reserved for open primary orders stays in the collection account
    # until the loan is disbursed, so it is part of the expected bank balance.
    loan_funding_escrow = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.LOAN_FUNDING_ESCROW,
    )
    refund_payable = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.REFUND_PAYABLE,
    )
    fx_gain_loss = _credit_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.FX_GAIN_LOSS,
    )
    collection_cash_balance = _account_group_balance_minor(
        currency=currency,
        account_type=LedgerAccountType.COLLECTION_CASH,
    )
    account_sign_anomalies = [
        {"account_type": account_type, "credit_balance_minor": amount}
        for account_type, amount in [
            (LedgerAccountType.GARANTA_ACCRUED_REVENUE, platform_accrued_revenue),
            (LedgerAccountType.PLATFORM_FEE_REVENUE, platform_fee_revenue),
            (LedgerAccountType.FX_FEE_REVENUE, fx_fee_revenue),
            (LedgerAccountType.SUSPENSE_UNMATCHED_CASH, suspense),
            (LedgerAccountType.WITHDRAWAL_PAYABLE, withdrawal_payable),
            (
                LedgerAccountType.BORROWER_DISBURSEMENT_PAYABLE,
                borrower_disbursement_payable,
            ),
            (
                LedgerAccountType.RECOVERY_DISTRIBUTION_PAYABLE,
                recovery_distribution_payable,
            ),
            (
                LedgerAccountType.ORIGINATOR_SETTLEMENT_PAYABLE,
                originator_settlement_payable,
            ),
            (
                LedgerAccountType.ORIGINATOR_SERVICING_PAYABLE,
                originator_servicing_payable,
            ),
            (LedgerAccountType.LOAN_FUNDING_ESCROW, loan_funding_escrow),
            (LedgerAccountType.REFUND_PAYABLE, refund_payable),
        ]
        if amount < 0
    ]
    expected = (
        investor_balance
        + withdrawal_payable
        + borrower_disbursement_payable
        + recovery_distribution_payable
        + originator_settlement_payable
        + originator_servicing_payable
        + loan_funding_escrow
        + refund_payable
        + garanta_accrued
        + fx_clearing
        + fx_gain_loss
        + suspense
        + pending_exception_balance
    )
    difference = bank_stated_balance - expected
    bank_to_collection_cash_difference = bank_stated_balance - collection_cash_balance
    metadata = dict(command.metadata or {})
    metadata.update(
        {
            "snapshot_semantics": (
                "current ledger state as of snapshot creation time; "
                "as_of_date is an admin-selected reconciliation label"
            ),
            "investor_balance_liability_posting_minor": investor_posting_balance,
            "platform_accrued_revenue_minor": platform_accrued_revenue,
            "platform_fee_revenue_minor": platform_fee_revenue,
            "fx_fee_revenue_minor": fx_fee_revenue,
            "fx_clearing_signed_balance_minor": fx_clearing,
            "fx_clearing_sign_policy": (
                "signed credit balance; positive means source currency sold by investors, "
                "negative means target currency receivable credited to investors"
            ),
            "withdrawal_payable_minor": withdrawal_payable,
            "borrower_disbursement_payable_minor": borrower_disbursement_payable,
            "recovery_distribution_payable_minor": recovery_distribution_payable,
            "originator_settlement_payable_minor": originator_settlement_payable,
            "originator_servicing_payable_minor": originator_servicing_payable,
            "loan_funding_escrow_minor": loan_funding_escrow,
            "refund_payable_minor": refund_payable,
            "fx_gain_loss_signed_balance_minor": fx_gain_loss,
            "expected_bank_balance_minor": expected,
            "collection_cash_ledger_balance_minor": collection_cash_balance,
            "bank_to_collection_cash_difference_minor": bank_to_collection_cash_difference,
            "account_sign_anomalies": account_sign_anomalies,
            "investor_balance_integrity_breaks": [
                {
                    "investor_user_id": item.investor_user_id,
                    "currency": item.currency,
                    "lot_available_minor": item.lot_available_minor,
                    "liability_posting_minor": item.liability_posting_minor,
                    "difference_minor": item.difference_minor,
                }
                for item in integrity_breaks
            ],
        }
    )
    snapshot = cast(
        ReconciliationSnapshot,
        ReconciliationSnapshot.objects.create(
            currency=currency,
            as_of_date=command.as_of_date,
            bank_stated_balance_minor=bank_stated_balance,
            investor_balance_liability_minor=investor_balance,
            garanta_accrued_revenue_minor=garanta_accrued,
            suspense_unmatched_cash_minor=suspense,
            pending_exception_balance_minor=pending_exception_balance,
            reconciliation_difference_minor=difference,
            created_by_admin_id=command.actor.pk,
            notes=command.notes.strip(),
            metadata=metadata,
        ),
    )
    actor_ref = actor_ref_for_user(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="ledger.reconciliation_snapshot_created",
            target_type="ReconciliationSnapshot",
            target_id=str(snapshot.id),
            metadata={
                "currency": currency.code,
                "as_of_date": command.as_of_date.isoformat(),
                "difference_minor": difference,
            },
        )
    )
    if difference != 0:
        record_domain_event(
            DomainEventCommand(
                event_type="LedgerReconciliationBreakDetected",
                aggregate_type="ReconciliationSnapshot",
                aggregate_id=str(snapshot.id),
                payload={
                    "currency": currency.code,
                    "as_of_date": command.as_of_date.isoformat(),
                    "difference_minor": difference,
                },
                idempotency_key=f"reconciliation:{snapshot.id}:break",
            )
        )
    if bank_to_collection_cash_difference != 0:
        record_domain_event(
            DomainEventCommand(
                event_type="LedgerCashLedgerMismatchDetected",
                aggregate_type="ReconciliationSnapshot",
                aggregate_id=str(snapshot.id),
                payload={
                    "currency": currency.code,
                    "as_of_date": command.as_of_date.isoformat(),
                    "difference_minor": bank_to_collection_cash_difference,
                },
                idempotency_key=f"reconciliation:{snapshot.id}:cash-ledger-mismatch",
            )
        )
    if integrity_breaks:
        record_domain_event(
            DomainEventCommand(
                event_type="LedgerInvestorBalanceIntegrityBreakDetected",
                aggregate_type="ReconciliationSnapshot",
                aggregate_id=str(snapshot.id),
                payload={
                    "currency": currency.code,
                    "as_of_date": command.as_of_date.isoformat(),
                    "breaks": metadata["investor_balance_integrity_breaks"],
                },
                idempotency_key=f"reconciliation:{snapshot.id}:investor-balance-integrity-break",
            )
        )
    return snapshot

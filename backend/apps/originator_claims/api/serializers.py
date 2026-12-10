from __future__ import annotations

from typing import Any, cast

from django.apps import apps
from rest_framework import serializers

from backend.apps.originator_claims.models import LoanOriginator, LoanOriginatorStatus
from backend.apps.platform_core.api.sensitive_actions import sensitive_action_pin_field
from backend.apps.platform_core.domain.day_count import CONVENTIONS as DAY_COUNT_CONVENTIONS


def _loan_field_choices(field_name: str) -> list[tuple[str, str]]:
    """Reuse the loan catalog without creating a domain-module import dependency."""
    loan_model = apps.get_model("loans", "Loan")
    field = cast(Any, loan_model)._meta.get_field(field_name)
    return [(str(value), str(label)) for value, label in field.choices]


LOAN_PURPOSE_CHOICES = _loan_field_choices("purpose")
REPAYMENT_TYPE_CHOICES = _loan_field_choices("repayment_type")
COLLATERAL_TYPE_CHOICES = _loan_field_choices("collateral_type")
RISK_RATING_CHOICES = _loan_field_choices("risk_rating")


class LoanOriginatorSerializer(serializers.ModelSerializer[LoanOriginator]):
    # Keep schema generation independent of each database backend's integer ranges.
    default_premium_fee_bps = serializers.IntegerField(
        min_value=0, max_value=10_000, required=False
    )
    # The service accepts 1800 to the current year; the explicit bounds keep the schema the
    # same on SQLite and PostgreSQL (CI drift on PR #1: 32767 against the int64 maximum).
    founded_year = serializers.IntegerField(
        min_value=1800, max_value=9999, required=False, allow_null=True
    )

    class Meta:
        model = LoanOriginator
        fields = (
            "id",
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
            "created_by_admin_id",
            "updated_by_admin_id",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "created_by_admin_id",
            "updated_by_admin_id",
            "created_at",
            "updated_at",
        )


class LoanOriginatorCreateSerializer(serializers.Serializer[dict[str, object]]):
    legal_name = serializers.CharField(max_length=255)
    public_name = serializers.CharField(max_length=255)
    registration_number = serializers.CharField(max_length=128)
    jurisdiction = serializers.CharField(max_length=64)
    registered_address = serializers.CharField()
    founded_year = serializers.IntegerField(required=False, allow_null=True, default=None)
    about = serializers.CharField(max_length=1200, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    sector = serializers.CharField(max_length=128, required=False, allow_blank=True, default="")
    contact_info = serializers.CharField(required=False, allow_blank=True, default="")
    settlement_account_name = serializers.CharField(max_length=255)
    settlement_iban = serializers.CharField(max_length=128)
    settlement_bic = serializers.CharField(
        max_length=64, required=False, allow_blank=True, default=""
    )
    kyb_evidence_reference = serializers.CharField(max_length=255, required=False, allow_blank=True)
    kyb_aml_observations = serializers.CharField(required=False, allow_blank=True, default="")
    risk_observations = serializers.CharField(required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(
        choices=LoanOriginatorStatus.choices,
        required=False,
        default=LoanOriginatorStatus.INACTIVE,
    )
    default_premium_fee_bps = serializers.IntegerField(
        min_value=0, max_value=10_000, required=False, default=5000
    )
    investor_story = serializers.JSONField(required=False)


class LoanOriginatorUpdateSerializer(serializers.Serializer[dict[str, object]]):
    legal_name = serializers.CharField(max_length=255, required=False)
    public_name = serializers.CharField(max_length=255, required=False)
    registration_number = serializers.CharField(max_length=128, required=False)
    jurisdiction = serializers.CharField(max_length=64, required=False)
    registered_address = serializers.CharField(required=False)
    founded_year = serializers.IntegerField(required=False, allow_null=True)
    about = serializers.CharField(max_length=1200, required=False, allow_blank=True)
    city = serializers.CharField(max_length=128, required=False, allow_blank=True)
    sector = serializers.CharField(max_length=128, required=False, allow_blank=True)
    contact_info = serializers.CharField(required=False, allow_blank=True)
    settlement_account_name = serializers.CharField(max_length=255, required=False)
    settlement_iban = serializers.CharField(max_length=128, required=False)
    settlement_bic = serializers.CharField(max_length=64, required=False, allow_blank=True)
    kyb_evidence_reference = serializers.CharField(max_length=255, required=False, allow_blank=True)
    kyb_aml_observations = serializers.CharField(required=False, allow_blank=True)
    risk_observations = serializers.CharField(required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=LoanOriginatorStatus.choices, required=False)
    default_premium_fee_bps = serializers.IntegerField(
        min_value=0, max_value=10_000, required=False
    )
    investor_story = serializers.JSONField(required=False)


class OriginatorLoanCreateSerializer(serializers.Serializer[dict[str, object]]):
    originator_id = serializers.UUIDField()
    title = serializers.CharField(max_length=255)
    investor_summary = serializers.CharField()
    purpose = serializers.ChoiceField(choices=LOAN_PURPOSE_CHOICES)
    purpose_description = serializers.CharField(required=False, allow_blank=True, default="")
    currency = serializers.CharField(min_length=3, max_length=3)
    original_principal_minor = serializers.IntegerField(min_value=1)
    interest_rate_bps = serializers.IntegerField(min_value=1)
    minimum_investment_minor = serializers.IntegerField(min_value=1)
    funding_deadline = serializers.DateField()
    # 18.7 (audit S6-4): a new offer is priced as principal + accrued interest; the removed
    # boundary-installment rule cannot be chosen here (the replace serializer below keeps it for
    # a draft created before 18.7).
    pricing_rule = serializers.ChoiceField(choices=["accrued_interest"], default="accrued_interest")
    interest_convention = serializers.ChoiceField(
        choices=[*DAY_COUNT_CONVENTIONS.keys()],
        required=False,
        allow_blank=True,
        default="",
        help_text="Day-count convention of the claim contract (F03); required for 18.7 offers.",
    )
    entitlement_start_date = serializers.DateField(required=False, allow_null=True, default=None)
    activation_outstanding_principal_minor = serializers.IntegerField(
        min_value=1, required=False, allow_null=True, default=None
    )
    investor_interest_participation_bps = serializers.IntegerField(min_value=0, max_value=10_000)
    investor_penalty_participation_bps = serializers.IntegerField(min_value=0, max_value=10_000)
    repayment_type = serializers.ChoiceField(choices=REPAYMENT_TYPE_CHOICES)
    interest_only_months = serializers.IntegerField(min_value=0, default=0)
    collateral_type = serializers.ChoiceField(choices=COLLATERAL_TYPE_CHOICES)
    collateral_value_minor = serializers.IntegerField(min_value=0)
    collateral_description = serializers.CharField(required=False, allow_blank=True, default="")
    risk_rating = serializers.ChoiceField(choices=RISK_RATING_CHOICES)
    csv_content = serializers.CharField()
    source_filename = serializers.CharField(max_length=255)
    as_of_date = serializers.DateField()
    borrower_snapshot = serializers.JSONField()
    premium_fee_bps = serializers.IntegerField(
        min_value=0, max_value=10_000, required=False, allow_null=True
    )
    skin_in_the_game_bps = serializers.IntegerField(
        min_value=0, max_value=9_999, required=False, default=0
    )
    # Register 07.18 (owner, 10 December 2026): creditor solidarity particulars, "No" by default.
    solidarity_originator_garanta = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Creditor solidarity between the Loan Originator and Garanta.",
    )
    solidarity_originator_investors = serializers.BooleanField(
        required=False,
        default=False,
        help_text="Direct creditor solidarity between the Loan Originator and the investors.",
    )

    def validate(self, attrs: dict[str, object]) -> dict[str, object]:
        premium_fee_bps = attrs.get("premium_fee_bps")
        if premium_fee_bps not in {None, 0}:
            raise serializers.ValidationError(
                {"premium_fee_bps": "Primary Loan Originator subscriptions have no purchase fee."}
            )
        if attrs.get("pricing_rule") == "accrued_interest":
            if not attrs.get("interest_convention"):
                raise serializers.ValidationError(
                    {"interest_convention": "Choose the day-count convention of the claim."}
                )
        else:
            missing = {
                field: "Required for the boundary-installment price rule."
                for field in ("entitlement_start_date", "activation_outstanding_principal_minor")
                if attrs.get(field) is None
            }
            if missing:
                raise serializers.ValidationError(missing)
        return attrs


class OriginatorLoanReplaceSerializer(OriginatorLoanCreateSerializer):
    """Replace a draft: a draft created before 18.7 may keep the boundary-installment rule (the
    service refuses it for any other draft)."""

    pricing_rule = serializers.ChoiceField(
        choices=["accrued_interest", "boundary_installment"], default="accrued_interest"
    )


class OriginatorLoanScheduleRowResponseSerializer(serializers.Serializer[dict[str, object]]):
    installment_number = serializers.IntegerField()
    accrual_start_date = serializers.DateField()
    due_date = serializers.DateField()
    opening_principal_minor = serializers.IntegerField()
    principal_minor = serializers.IntegerField()
    interest_minor = serializers.IntegerField()
    penalty_minor = serializers.IntegerField()
    fee_minor = serializers.IntegerField()
    total_minor = serializers.IntegerField()
    closing_principal_minor = serializers.IntegerField()
    is_originator_boundary = serializers.BooleanField()
    projected_investor_minor = serializers.IntegerField(allow_null=True)
    projected_originator_minor = serializers.IntegerField(allow_null=True)


class OriginatorLoanPaymentRowResponseSerializer(serializers.Serializer[dict[str, object]]):
    reference = serializers.CharField()
    value_date = serializers.DateField()
    payment_type = serializers.CharField()
    principal_minor = serializers.IntegerField()
    interest_minor = serializers.IntegerField()
    penalty_minor = serializers.IntegerField()
    fee_minor = serializers.IntegerField()
    total_minor = serializers.IntegerField()
    resulting_principal_minor = serializers.IntegerField()
    investor_distributed_minor = serializers.IntegerField(allow_null=True)
    originator_payable_minor = serializers.IntegerField(allow_null=True)
    platform_costs_minor = serializers.IntegerField(allow_null=True)


class OriginatorOfferPriceSerializer(serializers.Serializer[dict[str, object]]):
    """18.7 price facts of a Loan Originator offer (principal + accrued interest)."""

    pricing_rule = serializers.CharField()
    interest_convention = serializers.CharField()
    interest_convention_label = serializers.CharField()
    price_reference_date = serializers.DateField(
        help_text="Planned settlement day (1 settlement day after the funding deadline)."
    )
    accrual_start_date = serializers.DateField()
    next_due_date = serializers.DateField()
    next_installment_interest_minor = serializers.IntegerField()
    next_installment_principal_minor = serializers.IntegerField()
    next_installment_opening_principal_minor = serializers.IntegerField()
    accrued_day_units = serializers.IntegerField(
        help_text=(
            "Convention day units from the period start to the reference day. Accrued interest "
            "for a principal P = round half up(interest x P / opening principal x "
            "accrued_day_units / period_day_units x participation bps / 10000)."
        )
    )
    period_day_units = serializers.IntegerField()
    investor_interest_participation_bps = serializers.IntegerField()
    investor_penalty_participation_bps = serializers.IntegerField()
    principal_minor = serializers.IntegerField(required=False)
    accrued_interest_minor = serializers.IntegerField(required=False)
    total_minor = serializers.IntegerField(required=False)


class OriginatorAdminLoanDetailResponseSerializer(serializers.Serializer[dict[str, object]]):
    loan_id = serializers.UUIDField()
    originator_id = serializers.UUIDField()
    originator_name = serializers.CharField()
    title = serializers.CharField()
    investor_summary = serializers.CharField()
    purpose = serializers.CharField()
    purpose_description = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    opportunity_status = serializers.CharField()
    currency = serializers.CharField()
    original_principal_minor = serializers.IntegerField()
    current_outstanding_principal_minor = serializers.IntegerField()
    unsold_principal_minor = serializers.IntegerField()
    retained_principal_minor = serializers.IntegerField()
    sellable_principal_minor = serializers.IntegerField()
    interest_rate_bps = serializers.IntegerField()
    target_yield_bps = serializers.IntegerField()
    distribution_model = serializers.CharField()
    minimum_investment_minor = serializers.IntegerField()
    premium_fee_bps = serializers.IntegerField()
    funding_deadline = serializers.DateField(allow_null=True)
    entitlement_start_date = serializers.DateField(allow_null=True)
    pricing_rule = serializers.CharField()
    interest_convention = serializers.CharField(allow_blank=True)
    price = OriginatorOfferPriceSerializer(allow_null=True)
    activation_outstanding_principal_minor = serializers.IntegerField(allow_null=True)
    investor_interest_participation_bps = serializers.IntegerField()
    investor_penalty_participation_bps = serializers.IntegerField()
    skin_in_the_game_bps = serializers.IntegerField()
    repayment_type = serializers.CharField()
    interest_only_months = serializers.IntegerField()
    collateral_type = serializers.CharField()
    collateral_value_minor = serializers.IntegerField()
    collateral_description = serializers.CharField(allow_blank=True)
    solidarity_originator_garanta = serializers.BooleanField()
    solidarity_originator_investors = serializers.BooleanField()
    # Register 04.19: "Claim Purchase Annex signed, formalities done".
    annex_reference = serializers.CharField(allow_blank=True)
    annex_signed_on = serializers.DateField(allow_null=True)
    annex_confirmed_at = serializers.DateTimeField(allow_null=True)
    risk_rating = serializers.CharField()
    maturity_date = serializers.DateField()
    schedule_revision = serializers.IntegerField()
    borrower_snapshot = serializers.JSONField()
    current_import_id = serializers.UUIDField()
    import_as_of_date = serializers.DateField()
    source_filename = serializers.CharField()
    source_sha256 = serializers.CharField()
    schedule = OriginatorLoanScheduleRowResponseSerializer(many=True)
    payment_history = OriginatorLoanPaymentRowResponseSerializer(many=True)
    is_on_hold = serializers.BooleanField()
    hold_reason = serializers.CharField(allow_blank=True)
    is_subscription_paused = serializers.BooleanField()


class OriginatorLoanPublishSerializer(serializers.Serializer[dict[str, object]]):
    as_of_date = serializers.DateField()


class OriginatorFundingRoundCloseRequestSerializer(serializers.Serializer[dict[str, object]]):
    # Audit S6-2: ignored; the close runs on the server's business date (kept for older clients).
    as_of_date = serializers.DateField(required=False)
    close_reason = serializers.CharField(max_length=64)
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorSubscriptionActivationRequestSerializer(serializers.Serializer[dict[str, object]]):
    csv_content = serializers.CharField()
    source_filename = serializers.CharField(max_length=255)
    as_of_date = serializers.DateField()
    boundary_payment_reference = serializers.CharField(max_length=128)
    boundary_payment_date = serializers.DateField()
    notes = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorSubscriptionCancellationRequestSerializer(
    serializers.Serializer[dict[str, object]]
):
    reason = serializers.CharField()
    investor_message = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorOfferFailedRequestSerializer(serializers.Serializer[dict[str, object]]):
    """18.7 (F04): the borrower paid on the claim before the settlement."""

    cause = serializers.ChoiceField(choices=["payment"], default="payment")
    # Audit step 6 (D3): the bank evidence of the borrower payment.
    payment_reference = serializers.CharField(max_length=128)
    value_date = serializers.DateField()
    amount_minor = serializers.IntegerField(min_value=1)
    evidence_reference = serializers.CharField(max_length=255)


class OriginatorLoanHoldSerializer(serializers.Serializer[dict[str, object]]):
    reason = serializers.CharField(max_length=255)


class OriginatorSubscriptionResumeSerializer(serializers.Serializer[dict[str, object]]):
    reason = serializers.CharField(max_length=255)


class OriginatorClaimQuoteRequestSerializer(serializers.Serializer[dict[str, object]]):
    requested_cash_minor = serializers.IntegerField(min_value=1)


class OriginatorClaimPurchaseRequestSerializer(serializers.Serializer[dict[str, object]]):
    document_acceptance_id = serializers.UUIDField()
    sensitive_action_code_id = serializers.UUIDField()
    sensitive_action_code = serializers.RegexField(r"^\d{6}$")
    pin = sensitive_action_pin_field()
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorClaimPurchaseAnnexRequestSerializer(serializers.Serializer[dict[str, object]]):
    """Register 04.19: the admin confirms the Claim Purchase Annex of a funding round."""

    annex_reference = serializers.CharField(max_length=128)
    annex_signed_on = serializers.DateField()


class OriginatorSettlementRequestSerializer(serializers.Serializer[dict[str, object]]):
    originator_id = serializers.UUIDField()
    currency = serializers.CharField(min_length=3, max_length=3)
    purchase_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=True,
        required=False,
        default=list,
    )
    repayment_ids = serializers.ListField(
        child=serializers.UUIDField(),
        allow_empty=True,
        required=False,
        default=list,
    )
    booking_date = serializers.DateField()
    value_date = serializers.DateField()
    collection_account_identifier = serializers.CharField(max_length=128)
    bank_reference = serializers.CharField(max_length=160, required=False, allow_blank=True)
    payment_reference = serializers.CharField(max_length=160, required=False, allow_blank=True)
    evidence_reference = serializers.CharField(max_length=255, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorBorrowerRepaymentRequestSerializer(serializers.Serializer[dict[str, object]]):
    csv_content = serializers.CharField()
    source_filename = serializers.CharField(max_length=255)
    as_of_date = serializers.DateField()
    payment_reference = serializers.CharField(max_length=128)
    booking_date = serializers.DateField()
    value_date = serializers.DateField()
    collection_account_identifier = serializers.CharField(max_length=128)
    payer_name = serializers.CharField(max_length=255)
    payer_account_identifier = serializers.CharField(
        max_length=128,
        required=False,
        allow_blank=True,
    )
    bank_reference = serializers.CharField(
        max_length=160,
        required=False,
        allow_blank=True,
    )
    bank_payment_reference = serializers.CharField(
        max_length=160,
        required=False,
        allow_blank=True,
    )
    evidence_reference = serializers.CharField(
        max_length=255,
        required=False,
        allow_blank=True,
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    idempotency_key = serializers.CharField(max_length=160)


class OriginatorLoanProfileResponseSerializer(serializers.Serializer[dict[str, object]]):
    loan_id = serializers.UUIDField()
    originator_id = serializers.UUIDField()
    originator_name = serializers.CharField()
    opportunity_status = serializers.CharField()
    loan_status = serializers.CharField()
    distribution_model = serializers.CharField()
    target_yield_bps = serializers.IntegerField()
    minimum_investment_minor = serializers.IntegerField()
    premium_fee_bps = serializers.IntegerField()
    funding_deadline = serializers.DateField(allow_null=True)
    entitlement_start_date = serializers.DateField(allow_null=True)
    pricing_rule = serializers.CharField(
        help_text="18.7: accrued_interest (principal + accrued interest) or boundary_installment."
    )
    interest_convention = serializers.CharField(allow_blank=True)
    price_accrual_start_date = serializers.DateField(allow_null=True)
    price_reference_date = serializers.DateField(
        allow_null=True, help_text="Planned settlement day: the price reference (18.7)."
    )
    price_next_due_date = serializers.DateField(allow_null=True)
    activation_outstanding_principal_minor = serializers.IntegerField(allow_null=True)
    investor_interest_participation_bps = serializers.IntegerField()
    investor_penalty_participation_bps = serializers.IntegerField()
    current_outstanding_principal_minor = serializers.IntegerField()
    unsold_principal_minor = serializers.IntegerField()
    skin_in_the_game_bps = serializers.IntegerField()
    retained_principal_minor = serializers.IntegerField()
    sellable_principal_minor = serializers.IntegerField()
    maturity_date = serializers.DateField()
    schedule_revision = serializers.IntegerField()
    borrower_display_name = serializers.CharField()
    is_on_hold = serializers.BooleanField()
    hold_reason = serializers.CharField(allow_blank=True)
    import_id = serializers.UUIDField(required=False)


class OriginatorClaimCashFlowResponseSerializer(serializers.Serializer[dict[str, object]]):
    installment_number = serializers.IntegerField()
    accrual_start_date = serializers.DateField()
    due_date = serializers.DateField()
    principal_minor = serializers.IntegerField()
    interest_minor = serializers.IntegerField()
    penalty_minor = serializers.IntegerField()
    total_minor = serializers.IntegerField()
    days_to_payment = serializers.IntegerField()
    present_value_minor = serializers.IntegerField()


class OriginatorClaimQuoteResponseSerializer(serializers.Serializer[dict[str, object]]):
    quote_id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    currency = serializers.CharField()
    requested_cash_minor = serializers.IntegerField()
    executable_cash_minor = serializers.IntegerField()
    assigned_principal_minor = serializers.IntegerField()
    outstanding_principal_at_pricing_minor = serializers.IntegerField()
    share_ppm = serializers.IntegerField()
    target_yield_bps = serializers.IntegerField()
    premium_discount_minor = serializers.IntegerField()
    rounding_remainder_minor = serializers.IntegerField()
    entitlement_start_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    cash_flows = OriginatorClaimCashFlowResponseSerializer(many=True)


class OriginatorClaimPurchaseResponseSerializer(serializers.Serializer[dict[str, object]]):
    purchase_id = serializers.UUIDField()
    quote_id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    holding_id = serializers.UUIDField()
    currency = serializers.CharField()
    cash_consideration_minor = serializers.IntegerField()
    assigned_principal_minor = serializers.IntegerField()
    outstanding_principal_at_pricing_minor = serializers.IntegerField()
    share_ppm = serializers.IntegerField()
    target_yield_bps = serializers.IntegerField()
    purchased_at = serializers.DateTimeField()


class OriginatorSettlementQueueRowSerializer(serializers.Serializer[dict[str, object]]):
    originator_id = serializers.UUIDField()
    originator_name = serializers.CharField()
    currency = serializers.CharField()
    amount_minor = serializers.IntegerField()
    purchase_amount_minor = serializers.IntegerField()
    servicing_amount_minor = serializers.IntegerField()
    purchase_count = serializers.IntegerField()
    repayment_count = serializers.IntegerField()
    purchase_ids = serializers.ListField(child=serializers.UUIDField())
    repayment_ids = serializers.ListField(child=serializers.UUIDField())
    oldest_purchased_at = serializers.DateTimeField()
    settlement_due_at = serializers.DateTimeField()
    task_due_at = serializers.DateTimeField()
    # Register 04.19: loans whose Claim Purchase Annex is not confirmed (no payout until it is).
    annex_missing_loan_ids = serializers.ListField(child=serializers.UUIDField())


class OriginatorBorrowerRepaymentResponseSerializer(serializers.Serializer[dict[str, object]]):
    repayment_id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    payment_reference = serializers.CharField()
    currency = serializers.CharField()
    amount_minor = serializers.IntegerField()
    principal_minor = serializers.IntegerField()
    interest_minor = serializers.IntegerField()
    penalty_minor = serializers.IntegerField()
    fee_minor = serializers.IntegerField()
    investor_distributed_minor = serializers.IntegerField()
    originator_payable_minor = serializers.IntegerField()
    platform_costs_minor = serializers.IntegerField()
    principal_after_minor = serializers.IntegerField()
    schedule_revision = serializers.IntegerField()


class OriginatorSettlementResponseSerializer(serializers.Serializer[dict[str, object]]):
    settlement_id = serializers.UUIDField()
    originator_id = serializers.UUIDField()
    currency = serializers.CharField()
    amount_minor = serializers.IntegerField()
    purchase_count = serializers.IntegerField()
    repayment_count = serializers.IntegerField()
    purchase_amount_minor = serializers.IntegerField()
    servicing_amount_minor = serializers.IntegerField()
    bank_operation_id = serializers.UUIDField()
    journal_entry_id = serializers.UUIDField()
    settled_at = serializers.DateTimeField()

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from backend.apps.platform_core.api.sensitive_actions import sensitive_action_pin_field
from backend.apps.secondary_market.models import SecondaryMarketListing, SecondaryMarketPurchase


class SecondaryMarketListingSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    holding_id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    seller_user_id = serializers.UUIDField()
    status = serializers.CharField()
    publication_type = serializers.CharField()
    current_principal_minor = serializers.IntegerField()
    currency = serializers.CharField(source="currency.code")
    price_bps = serializers.IntegerField()
    transfer_price_minor = serializers.IntegerField()
    discount_premium_bps = serializers.IntegerField()
    accrued_interest_minor = serializers.IntegerField()
    accrued_interest_from_date = serializers.DateField(allow_null=True)
    accrued_interest_to_date = serializers.DateField()
    maker_fee_bps = serializers.IntegerField()
    taker_fee_bps = serializers.IntegerField()
    minimum_maker_fee_minor = serializers.IntegerField()
    minimum_taker_fee_minor = serializers.IntegerField()
    maker_fee_minor = serializers.IntegerField()
    taker_fee_minor = serializers.IntegerField()
    seller_net_proceeds_minor = serializers.IntegerField()
    buyer_total_cost_minor = serializers.IntegerField()
    loan_status_at_listing = serializers.CharField()
    days_past_due = serializers.IntegerField()
    last_payment_date = serializers.DateField(allow_null=True)
    risk_acknowledgement_required = serializers.BooleanField()
    document_acceptance_id = serializers.UUIDField()
    public_disclosure_note = serializers.CharField()
    listed_at = serializers.DateTimeField(allow_null=True)
    approved_by_admin_id = serializers.UUIDField(allow_null=True)
    approved_at = serializers.DateTimeField(allow_null=True)
    approval_reason = serializers.CharField()
    rejected_by_admin_id = serializers.UUIDField(allow_null=True)
    rejected_at = serializers.DateTimeField(allow_null=True)
    rejection_reason = serializers.CharField()
    removed_by_admin_id = serializers.UUIDField(allow_null=True)
    removed_at = serializers.DateTimeField(allow_null=True)
    removal_reason = serializers.CharField()
    cancelled_by_user_id = serializers.UUIDField(allow_null=True)
    cancelled_at = serializers.DateTimeField(allow_null=True)
    cancellation_reason = serializers.CharField()
    created_by_user_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class SecondaryMarketBuyerListingSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    loan_title = serializers.CharField(source="loan.title")
    product_type = serializers.CharField(source="loan.product_type")
    originator_name = serializers.SerializerMethodField()
    status = serializers.CharField()
    current_principal_minor = serializers.IntegerField()
    currency = serializers.CharField(source="currency.code")
    price_bps = serializers.IntegerField()
    transfer_price_minor = serializers.IntegerField()
    discount_premium_bps = serializers.IntegerField()
    accrued_interest_minor = serializers.IntegerField()
    accrued_interest_from_date = serializers.DateField(allow_null=True)
    accrued_interest_to_date = serializers.DateField()
    taker_fee_bps = serializers.IntegerField()
    minimum_taker_fee_minor = serializers.IntegerField()
    taker_fee_minor = serializers.IntegerField()
    buyer_total_cost_minor = serializers.IntegerField()
    loan_status_at_listing = serializers.CharField()
    days_past_due = serializers.IntegerField()
    last_payment_date = serializers.DateField(allow_null=True)
    risk_acknowledgement_required = serializers.BooleanField()
    public_disclosure_note = serializers.CharField()
    listed_at = serializers.DateTimeField(allow_null=True)
    # Buyer-safe loan context for the "For sale now" listing table. These
    # values are already disclosed on the listing detail; exposing them on the
    # list keeps the coupon and remaining-term columns authoritative.
    interest_rate_bps = serializers.IntegerField(source="loan.interest_rate_bps")
    underlying_interest_rate_bps = serializers.IntegerField(source="loan.interest_rate_bps")
    yield_bps = serializers.SerializerMethodField()
    projected_yield_bps = serializers.SerializerMethodField()
    collateral_type = serializers.CharField(source="loan.collateral_type")
    remaining_term_months = serializers.SerializerMethodField()
    # True for the viewer's own listing: it is shown without a Buy action.
    is_own_listing = serializers.SerializerMethodField()
    # C03: true while an installment of the loan is due and unpaid. Only the seller still sees the
    # listing (as "Pending", without actions that would reach buyers).
    paused_for_due_installment = serializers.SerializerMethodField()
    # Borrower and country of the "For sale now" row (U33 design: "Borrower · Country"). The same
    # buyer-safe values as on the listing detail.
    borrower_name = serializers.SerializerMethodField()
    borrower_country = serializers.SerializerMethodField()
    # 18.3: the loan's maturity (last scheduled due date) for the design's "Maturity" column.
    maturity_date = serializers.SerializerMethodField()

    @extend_schema_field(serializers.DateField(allow_null=True))
    def get_maturity_date(self, listing: Any) -> Any:
        if isinstance(listing, dict):
            return listing.get("maturity_date")
        return getattr(listing, "maturity_date", None)

    @extend_schema_field(serializers.BooleanField())
    def get_is_own_listing(self, listing: Any) -> bool:
        if isinstance(listing, dict):
            return bool(listing.get("is_own_listing", False))
        return bool(getattr(listing, "is_own_listing", False))

    @extend_schema_field(serializers.BooleanField())
    def get_paused_for_due_installment(self, listing: Any) -> bool:
        if isinstance(listing, dict):
            return bool(listing.get("paused_for_due_installment", False))
        return bool(getattr(listing, "paused_for_due_installment", False))

    @extend_schema_field(serializers.CharField())
    def get_borrower_name(self, listing: Any) -> str:
        if isinstance(listing, dict):
            return str(listing.get("borrower_name") or "")
        loan = getattr(listing, "loan", None)
        if str(getattr(loan, "product_type", "direct")) == "originator_claim":
            profile = getattr(loan, "originator_profile", None)
            return str(getattr(profile, "borrower_display_name", "") or "")
        return str(getattr(getattr(loan, "borrower", None), "legal_name", "") or "")

    @extend_schema_field(serializers.CharField())
    def get_borrower_country(self, listing: Any) -> str:
        if isinstance(listing, dict):
            return str(listing.get("borrower_country") or "")
        loan = getattr(listing, "loan", None)
        if str(getattr(loan, "product_type", "direct")) == "originator_claim":
            profile = getattr(loan, "originator_profile", None)
            return str(getattr(profile, "borrower_country", "") or "")
        return str(getattr(getattr(loan, "borrower", None), "country", "") or "")

    @extend_schema_field(serializers.IntegerField())
    def get_remaining_term_months(self, listing: Any) -> int:
        if isinstance(listing, dict):
            return int(listing.get("remaining_term_months") or 0)
        return int(getattr(listing, "remaining_term_months", 0))

    @extend_schema_field(serializers.CharField())
    def get_originator_name(self, listing: Any) -> str:
        if isinstance(listing, dict):
            return str(listing.get("originator_name") or "")
        loan = getattr(listing, "loan", None)
        if str(getattr(loan, "product_type", "direct")) != "originator_claim":
            return ""
        profile = getattr(loan, "originator_profile", None)
        return str(getattr(getattr(profile, "originator", None), "public_name", ""))

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_projected_yield_bps(self, listing: Any) -> int | None:
        if isinstance(listing, dict):
            value = listing.get("projected_yield_bps")
        else:
            value = getattr(listing, "projected_yield_bps", None)
        return int(value) if value is not None else None

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_yield_bps(self, listing: Any) -> int | None:
        return self.get_projected_yield_bps(listing)


class SecondaryMarketListingPricingPreviewQuerySerializer(serializers.Serializer[Any]):
    holding_id = serializers.UUIDField()
    price_bps = serializers.IntegerField(min_value=0)


class SecondaryMarketListingPricingPreviewSerializer(serializers.Serializer[Any]):
    holding_id = serializers.UUIDField()
    currency = serializers.CharField()
    price_bps = serializers.IntegerField()
    pricing_date = serializers.DateField()
    current_principal_minor = serializers.IntegerField()
    transfer_price_minor = serializers.IntegerField()
    discount_premium_bps = serializers.IntegerField()
    accrued_interest_minor = serializers.IntegerField()
    accrued_interest_from_date = serializers.DateField(allow_null=True)
    accrued_interest_to_date = serializers.DateField()
    maker_fee_bps = serializers.IntegerField()
    minimum_maker_fee_minor = serializers.IntegerField()
    maker_fee_minor = serializers.IntegerField()
    seller_net_proceeds_minor = serializers.IntegerField()
    taker_fee_minor = serializers.IntegerField()
    buyer_total_cost_minor = serializers.IntegerField()


class SecondaryMarketLoanInstallmentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    schedule_version = serializers.IntegerField()
    installment_number = serializers.IntegerField()
    due_date = serializers.DateField()
    principal_minor = serializers.IntegerField()
    interest_minor = serializers.IntegerField()
    penalty_minor = serializers.IntegerField(required=False, default=0)
    fee_minor = serializers.IntegerField(required=False, default=0)
    total_minor = serializers.IntegerField()
    paid_principal_minor = serializers.IntegerField()
    paid_interest_minor = serializers.IntegerField()
    outstanding_principal_minor = serializers.IntegerField()
    outstanding_interest_minor = serializers.IntegerField()
    outstanding_total_minor = serializers.IntegerField()
    is_paid = serializers.BooleanField()
    days_past_due = serializers.IntegerField()
    status = serializers.CharField()
    row_type = serializers.CharField()
    label = serializers.CharField()  # type: ignore[assignment]
    payment_date = serializers.DateField(allow_null=True)
    accrual_start_date = serializers.DateField(required=False)
    opening_principal_minor = serializers.IntegerField(required=False)
    closing_principal_minor = serializers.IntegerField(required=False)
    payment_reference = serializers.CharField(required=False, allow_blank=True)


class SecondaryMarketInvestmentInstallmentSerializer(serializers.Serializer[Any]):
    loan_installment_id = serializers.UUIDField()
    schedule_version = serializers.IntegerField()
    installment_number = serializers.IntegerField()
    due_date = serializers.DateField()
    projected_principal_minor = serializers.IntegerField()
    projected_interest_minor = serializers.IntegerField()
    projected_penalty_minor = serializers.IntegerField(required=False, default=0)
    projected_fee_minor = serializers.IntegerField(required=False, default=0)
    projected_total_minor = serializers.IntegerField()
    days_past_due = serializers.IntegerField()
    status = serializers.CharField()
    accrual_start_date = serializers.DateField(required=False)


class SecondaryMarketLatestPublicNoteSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    title = serializers.CharField(allow_blank=True)
    occurred_at = serializers.DateTimeField()


class SecondaryMarketBuyerListingDetailSerializer(SecondaryMarketBuyerListingSerializer):
    loan_title = serializers.CharField()
    swiss_tax_residents_only = serializers.BooleanField(required=False)
    currency = serializers.CharField()
    product_type = serializers.CharField()
    originator_id = serializers.UUIDField(allow_null=True)
    originator_name = serializers.CharField(allow_blank=True)  # type: ignore[assignment]
    borrower_name = serializers.CharField()  # type: ignore[assignment]
    borrower_country = serializers.CharField(allow_blank=True)  # type: ignore[assignment]
    purpose = serializers.CharField()
    collateral_type = serializers.CharField()
    interest_rate_bps = serializers.IntegerField()
    underlying_interest_rate_bps = serializers.IntegerField()
    yield_bps = serializers.IntegerField(allow_null=True)  # type: ignore[assignment]
    projected_yield_bps = serializers.IntegerField(allow_null=True)  # type: ignore[assignment]
    term_months = serializers.IntegerField()
    repayment_type = serializers.CharField()
    payment_frequency = serializers.CharField(
        required=False,
        default="monthly",
        help_text="18.6: monthly, quarterly, half_yearly or annual (the loan's PaymentFrequency).",
    )
    ltv_bps = serializers.IntegerField(allow_null=True)
    loan_start_date = serializers.DateField()
    first_payment_date = serializers.DateField(allow_null=True)
    maturity_date = serializers.DateField(allow_null=True)  # type: ignore[assignment]
    schedule_version = serializers.IntegerField()
    loan_schedule = SecondaryMarketLoanInstallmentSerializer(many=True)
    investment_schedule = SecondaryMarketInvestmentInstallmentSerializer(many=True)
    latest_public_note = SecondaryMarketLatestPublicNoteSerializer(allow_null=True)


class SecondaryMarketListingCreateRequestSerializer(serializers.Serializer[Any]):
    holding_id = serializers.UUIDField()
    price_bps = serializers.IntegerField(min_value=0, max_value=1_000_000)
    document_acceptance_id = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=160)
    sensitive_action_code_id = serializers.UUIDField()
    sensitive_action_code = serializers.CharField(max_length=32, trim_whitespace=True)
    pin = sensitive_action_pin_field()
    notes = serializers.CharField(required=False, allow_blank=True)


class SecondaryMarketListingEditRequestSerializer(serializers.Serializer[Any]):
    price_bps = serializers.IntegerField(min_value=0, max_value=1_000_000)
    document_acceptance_id = serializers.UUIDField()
    idempotency_key = serializers.CharField(max_length=160)
    sensitive_action_code_id = serializers.UUIDField()
    sensitive_action_code = serializers.CharField(max_length=32, trim_whitespace=True)
    pin = sensitive_action_pin_field()
    notes = serializers.CharField(required=False, allow_blank=True)


class SecondaryMarketListingApproveRequestSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField()
    disclosure_note = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class SecondaryMarketListingRejectRequestSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class SecondaryMarketListingRemoveRequestSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class SecondaryMarketListingCancelRequestSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField()
    idempotency_key = serializers.CharField(max_length=160)


class SecondaryMarketPurchaseRequestSerializer(serializers.Serializer[Any]):
    document_acceptance_id = serializers.UUIDField()
    risk_acknowledgement_accepted = serializers.BooleanField(required=False, default=False)
    idempotency_key = serializers.CharField(max_length=160)
    # The economics shown in the buyer's review. The purchase settles only when
    # the current price still matches them exactly (409 secondary_price_changed).
    expected_buyer_total_cost_minor = serializers.IntegerField(min_value=1)
    expected_price_bps = serializers.IntegerField(min_value=0, max_value=1_000_000)
    expected_current_principal_minor = serializers.IntegerField(min_value=1)
    sensitive_action_code_id = serializers.UUIDField()
    sensitive_action_code = serializers.CharField(max_length=32, trim_whitespace=True)
    pin = sensitive_action_pin_field()


class SecondaryMarketListingListQuerySerializer(serializers.Serializer[Any]):
    limit = serializers.IntegerField(required=False, min_value=1, max_value=250, default=100)


class SecondaryMarketPurchaseSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    listing_id = serializers.UUIDField()
    loan_id = serializers.UUIDField()
    buyer_holding_id = serializers.UUIDField()
    current_principal_minor = serializers.IntegerField()
    currency = serializers.CharField(source="currency.code")
    price_bps = serializers.IntegerField()
    transfer_price_minor = serializers.IntegerField()
    discount_premium_bps = serializers.IntegerField()
    accrued_interest_minor = serializers.IntegerField()
    accrued_interest_from_date = serializers.DateField(allow_null=True)
    accrued_interest_to_date = serializers.DateField()
    taker_fee_bps = serializers.IntegerField()
    minimum_taker_fee_minor = serializers.IntegerField()
    taker_fee_minor = serializers.IntegerField()
    buyer_total_cost_minor = serializers.IntegerField()
    loan_status_at_purchase = serializers.CharField()
    days_past_due = serializers.IntegerField()
    last_payment_date = serializers.DateField(allow_null=True)
    risk_acknowledgement_accepted = serializers.BooleanField()
    purchased_at = serializers.DateTimeField()


class AdminSecondaryMarketListingRowSerializer(SecondaryMarketListingSerializer):
    loan_title = serializers.CharField(source="loan.title")
    loan_status = serializers.CharField(source="loan.status")
    seller_email = serializers.CharField()
    seller_full_name = serializers.CharField()
    created_at = serializers.DateTimeField()


class AdminSecondaryMarketListingListQuerySerializer(serializers.Serializer[Any]):
    status = serializers.CharField(required=False, allow_blank=True, max_length=32)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=250, default=100)


def serialize_secondary_listing(listing: SecondaryMarketListing) -> dict[str, Any]:
    return dict(SecondaryMarketListingSerializer(listing).data)


def serialize_secondary_buyer_listing(listing: SecondaryMarketListing) -> dict[str, Any]:
    return dict(SecondaryMarketBuyerListingSerializer(listing).data)


def serialize_secondary_purchase(purchase: SecondaryMarketPurchase) -> dict[str, Any]:
    return dict(SecondaryMarketPurchaseSerializer(purchase).data)

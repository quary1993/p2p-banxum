from __future__ import annotations

from typing import Any, cast

from django.db.models import Model
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from backend.apps.originator_claims.api.serializers import (
    LoanOriginatorCreateSerializer,
    LoanOriginatorSerializer,
    LoanOriginatorUpdateSerializer,
    OriginatorAdminLoanDetailResponseSerializer,
    OriginatorBorrowerRepaymentRequestSerializer,
    OriginatorBorrowerRepaymentResponseSerializer,
    OriginatorClaimPurchaseAnnexRequestSerializer,
    OriginatorClaimPurchaseRequestSerializer,
    OriginatorClaimPurchaseResponseSerializer,
    OriginatorClaimQuoteRequestSerializer,
    OriginatorClaimQuoteResponseSerializer,
    OriginatorFundingRoundCloseRequestSerializer,
    OriginatorLoanCreateSerializer,
    OriginatorLoanHoldSerializer,
    OriginatorLoanProfileResponseSerializer,
    OriginatorLoanPublishSerializer,
    OriginatorLoanReplaceSerializer,
    OriginatorOfferFailedRequestSerializer,
    OriginatorSettlementQueueRowSerializer,
    OriginatorSettlementRequestSerializer,
    OriginatorSettlementResponseSerializer,
    OriginatorSubscriptionActivationRequestSerializer,
    OriginatorSubscriptionCancellationRequestSerializer,
    OriginatorSubscriptionResumeSerializer,
)
from backend.apps.originator_claims.assignment_register import (
    AssignmentRegisterError,
    export_assignment_register_csv,
)
from backend.apps.originator_claims.services import (
    OFFER_FAILED_PAYMENT,
    ActivateOriginatorSubscriptionCommand,
    CancelOriginatorSubscriptionCommand,
    CloseOriginatorSubscriptionRoundCommand,
    ConfirmClaimPurchaseAnnexCommand,
    CreateLoanOriginatorCommand,
    CreateOriginatorClaimQuoteCommand,
    CreateOriginatorLoanCommand,
    FinalizeOriginatorSettlementCommand,
    HoldOriginatorLoanCommand,
    OriginatorClaimsAuthorizationError,
    OriginatorClaimsSwissInvestorLimitError,
    OriginatorClaimsValidationError,
    PublishOriginatorLoanCommand,
    PurchaseOriginatorClaimCommand,
    RecordOriginatorBorrowerRepaymentCommand,
    ResumeOriginatorSubscriptionCommand,
    UpdateLoanOriginatorCommand,
    activate_originator_subscription,
    cancel_originator_subscription,
    close_originator_subscription_round,
    confirm_claim_purchase_annex,
    create_loan_originator,
    create_originator_claim_quote,
    create_originator_loan,
    fail_originator_offer_if_needed,
    finalize_originator_settlement,
    get_originator_admin_loan_payload,
    list_loan_originators,
    list_outstanding_originator_settlements,
    originator_retained_principal_minor,
    originator_sellable_principal_minor,
    place_originator_loan_on_hold,
    publish_originator_loan,
    purchase_originator_claim,
    record_originator_borrower_repayment,
    replace_originator_loan_draft,
    resume_originator_subscription,
    update_loan_originator,
)
from backend.apps.platform_core.api.request_meta import client_ip, user_agent
from backend.apps.platform_core.api.sensitive_actions import (
    sensitive_action_pin_error_response,
)
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.services.sensitive_actions import SensitiveActionPinError


def _error_response(exc: Exception) -> Response:
    if isinstance(exc, OriginatorClaimsSwissInvestorLimitError):
        # A Swiss-borrower claim has no place left for a new investor (MKT-DEC-028).
        return Response(
            {"detail": str(exc), "code": exc.code},
            status=status.HTTP_409_CONFLICT,
        )
    response_status = (
        status.HTTP_403_FORBIDDEN
        if isinstance(exc, OriginatorClaimsAuthorizationError)
        else status.HTTP_400_BAD_REQUEST
    )
    return Response({"detail": str(exc)}, status=response_status)


def _actor(request: Request) -> Model:
    """Return the authenticated actor after DRF permission enforcement."""
    return cast(Model, request.user)


class OriginatorListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_originators_list",
        parameters=[
            OpenApiParameter(
                name="query",
                type=str,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "Case-insensitive search over legal name, public name, and registration number."
                ),
            )
        ],
        responses={200: LoanOriginatorSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        try:
            queryset = list_loan_originators(
                actor=_actor(request),
                query=str(request.query_params.get("query", "")),
            )
        except OriginatorClaimsAuthorizationError as exc:
            return _error_response(exc)
        return Response(LoanOriginatorSerializer(queryset, many=True).data)

    @extend_schema(
        operation_id="originator_claims_admin_originators_create",
        request=LoanOriginatorCreateSerializer,
        responses={201: LoanOriginatorSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = LoanOriginatorCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            originator = create_loan_originator(
                CreateLoanOriginatorCommand(actor=_actor(request), **data)
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(LoanOriginatorSerializer(originator).data, status=status.HTTP_201_CREATED)


class OriginatorDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_originators_retrieve",
        responses={200: LoanOriginatorSerializer},
    )
    def get(self, request: Request, originator_id: Any) -> Response:
        try:
            queryset = list_loan_originators(actor=_actor(request))
        except OriginatorClaimsAuthorizationError as exc:
            return _error_response(exc)
        originator = get_object_or_404(queryset, id=originator_id)
        return Response(LoanOriginatorSerializer(originator).data)

    @extend_schema(
        operation_id="originator_claims_admin_originators_update",
        request=LoanOriginatorUpdateSerializer,
        responses={200: LoanOriginatorSerializer},
    )
    def patch(self, request: Request, originator_id: Any) -> Response:
        serializer = LoanOriginatorUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            originator = update_loan_originator(
                UpdateLoanOriginatorCommand(
                    actor=_actor(request),
                    originator_id=str(originator_id),
                    changes=dict(serializer.validated_data),
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(LoanOriginatorSerializer(originator).data)


def _profile_payload(profile: Any) -> dict[str, Any]:
    return {
        "loan_id": str(profile.loan_id),
        "originator_id": str(profile.originator_id),
        "originator_name": profile.originator.public_name,
        "opportunity_status": profile.opportunity_status,
        "loan_status": profile.loan.status,
        "distribution_model": profile.distribution_model,
        "target_yield_bps": profile.target_yield_bps,
        "minimum_investment_minor": profile.minimum_investment_minor,
        "premium_fee_bps": profile.premium_fee_bps,
        "funding_deadline": profile.funding_deadline,
        "entitlement_start_date": profile.entitlement_start_date,
        "pricing_rule": profile.pricing_rule,
        "interest_convention": profile.interest_convention,
        "price_accrual_start_date": profile.price_accrual_start_date,
        "price_reference_date": profile.price_reference_date,
        "price_next_due_date": profile.price_next_due_date,
        "activation_outstanding_principal_minor": (profile.activation_outstanding_principal_minor),
        "investor_interest_participation_bps": (profile.investor_interest_participation_bps),
        "investor_penalty_participation_bps": profile.investor_penalty_participation_bps,
        "current_outstanding_principal_minor": profile.current_outstanding_principal_minor,
        "unsold_principal_minor": profile.unsold_principal_minor,
        "skin_in_the_game_bps": profile.loan.skin_in_the_game_bps,
        "retained_principal_minor": originator_retained_principal_minor(profile),
        "sellable_principal_minor": originator_sellable_principal_minor(profile),
        "maturity_date": profile.maturity_date,
        "schedule_revision": profile.schedule_revision,
        "borrower_display_name": profile.borrower_display_name,
        "is_on_hold": profile.is_on_hold,
        "hold_reason": profile.hold_reason,
    }


class OriginatorLoanCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_create",
        request=OriginatorLoanCreateSerializer,
        responses={201: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = OriginatorLoanCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            result = create_originator_loan(
                CreateOriginatorLoanCommand(
                    actor=_actor(request),
                    originator_id=str(data.pop("originator_id")),
                    **data,
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        payload = _profile_payload(result.profile)
        payload["import_id"] = str(result.loan_import.id)
        return Response(payload, status=status.HTTP_201_CREATED)


class OriginatorClaimPurchaseAnnexView(APIView):
    """Register 04.19: "Claim Purchase Annex signed, formalities done" (admin)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_claim_purchase_annex",
        request=OriginatorClaimPurchaseAnnexRequestSerializer,
        responses={200: OriginatorAdminLoanDetailResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorClaimPurchaseAnnexRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            confirm_claim_purchase_annex(
                ConfirmClaimPurchaseAnnexCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    annex_reference=str(data["annex_reference"]),
                    annex_signed_on=data["annex_signed_on"],
                )
            )
            payload = get_originator_admin_loan_payload(actor=_actor(request), loan_id=str(loan_id))
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(payload)


class OriginatorAssignmentRegisterExportView(APIView):
    """Register 07.12: the Assignment Register of one Loan Originator loan (admin CSV)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_assignment_register",
        responses={(200, "text/csv"): OpenApiTypes.STR},
    )
    def get(self, request: Request, loan_id: Any) -> HttpResponse | Response:
        try:
            content = export_assignment_register_csv(actor=_actor(request), loan_id=str(loan_id))
        except AssignmentRegisterError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        response = HttpResponse(content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="assignment-register-{loan_id}.csv"'
        )
        return response


class OriginatorLoanDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_retrieve",
        responses={200: OriginatorAdminLoanDetailResponseSerializer},
    )
    def get(self, request: Request, loan_id: Any) -> Response:
        try:
            payload = get_originator_admin_loan_payload(
                actor=_actor(request),
                loan_id=str(loan_id),
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(payload)

    @extend_schema(
        operation_id="originator_claims_admin_loans_update",
        request=OriginatorLoanReplaceSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def patch(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorLoanReplaceSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            result = replace_originator_loan_draft(
                loan_id=str(loan_id),
                command=CreateOriginatorLoanCommand(
                    actor=_actor(request),
                    originator_id=str(data.pop("originator_id")),
                    **data,
                ),
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        payload = _profile_payload(result.profile)
        payload["import_id"] = str(result.loan_import.id)
        return Response(payload)


class OriginatorLoanPublishView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_publish",
        request=OriginatorLoanPublishSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorLoanPublishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            profile = publish_originator_loan(
                PublishOriginatorLoanCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    as_of_date=serializer.validated_data["as_of_date"],
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorFundingRoundCloseView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_funding_close",
        request=OriginatorFundingRoundCloseRequestSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorFundingRoundCloseRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            evidence = close_originator_subscription_round(
                CloseOriginatorSubscriptionRoundCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    # Audit S6-2: the server's business date, never a date from the form.
                    as_of_date=business_date(now_utc()),
                    close_reason=str(data["close_reason"]),
                    idempotency_key=str(data["idempotency_key"]),
                    admin_decision=True,
                )
            )
            profile = evidence.loan_profile
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorSubscriptionActivationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_subscription_activate",
        request=OriginatorSubscriptionActivationRequestSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorSubscriptionActivationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            evidence = activate_originator_subscription(
                ActivateOriginatorSubscriptionCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    csv_content=str(data["csv_content"]),
                    source_filename=str(data["source_filename"]),
                    as_of_date=data["as_of_date"],
                    boundary_payment_reference=str(data["boundary_payment_reference"]),
                    boundary_payment_date=data["boundary_payment_date"],
                    notes=str(data["notes"]),
                    idempotency_key=str(data["idempotency_key"]),
                )
            )
            profile = evidence.loan_profile
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorSubscriptionCancellationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_subscription_cancel",
        request=OriginatorSubscriptionCancellationRequestSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorSubscriptionCancellationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            evidence = cancel_originator_subscription(
                CancelOriginatorSubscriptionCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    reason=str(data["reason"]),
                    investor_message=str(data["investor_message"]),
                    idempotency_key=str(data["idempotency_key"]),
                )
            )
            profile = evidence.loan_profile
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorOfferFailedView(APIView):
    """18.7 (F04): an admin records that the borrower paid on the claim during the offer."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_offer_failed",
        request=OriginatorOfferFailedRequestSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorOfferFailedRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            if data["value_date"] > business_date(now_utc()):
                raise OriginatorClaimsValidationError("The value date cannot be in the future.")
            evidence = fail_originator_offer_if_needed(
                actor=_actor(request),
                loan_id=str(loan_id),
                cause=OFFER_FAILED_PAYMENT,
                as_of_date=business_date(now_utc()),
                evidence={
                    "payment_reference": str(data["payment_reference"]).strip(),
                    "value_date": data["value_date"].isoformat(),
                    "amount_minor": int(data["amount_minor"]),
                    "evidence_reference": str(data["evidence_reference"]).strip(),
                    "recorded_by_admin_id": str(_actor(request).pk),
                },
            )
            if evidence is None:
                raise OriginatorClaimsValidationError(
                    "Only an open offer priced with accrued interest can fail before its "
                    "settlement."
                )
            profile = evidence.loan_profile
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorLoanHoldView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_hold",
        request=OriginatorLoanHoldSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorLoanHoldSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            profile = place_originator_loan_on_hold(
                HoldOriginatorLoanCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    reason=str(serializer.validated_data["reason"]),
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorSubscriptionResumeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loans_subscription_resume",
        request=OriginatorSubscriptionResumeSerializer,
        responses={200: OriginatorLoanProfileResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorSubscriptionResumeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            profile = resume_originator_subscription(
                ResumeOriginatorSubscriptionCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    reason=str(serializer.validated_data["reason"]),
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(_profile_payload(profile))


class OriginatorClaimQuoteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_loans_quote_create",
        request=OriginatorClaimQuoteRequestSerializer,
        responses={200: OriginatorClaimQuoteResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorClaimQuoteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            quote = create_originator_claim_quote(
                CreateOriginatorClaimQuoteCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    requested_cash_minor=serializer.validated_data["requested_cash_minor"],
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(
            {
                "quote_id": str(quote.id),
                "loan_id": str(quote.loan_profile.loan_id),
                "currency": quote.currency_id,
                "requested_cash_minor": quote.requested_cash_minor,
                "executable_cash_minor": quote.executable_cash_minor,
                "assigned_principal_minor": quote.assigned_principal_minor,
                "outstanding_principal_at_pricing_minor": (
                    quote.outstanding_principal_at_pricing_minor
                ),
                "share_ppm": quote.share_ppm,
                "target_yield_bps": quote.target_yield_bps,
                "premium_discount_minor": quote.premium_discount_minor,
                "rounding_remainder_minor": quote.rounding_remainder_minor,
                "entitlement_start_at": quote.entitlement_start_at,
                "expires_at": quote.expires_at,
                "cash_flows": quote.cash_flows,
            }
        )


class OriginatorClaimPurchaseView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_quotes_purchase_create",
        request=OriginatorClaimPurchaseRequestSerializer,
        responses={201: OriginatorClaimPurchaseResponseSerializer},
    )
    def post(self, request: Request, quote_id: Any) -> Response:
        serializer = OriginatorClaimPurchaseRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            purchase = purchase_originator_claim(
                PurchaseOriginatorClaimCommand(
                    actor=_actor(request),
                    quote_id=str(quote_id),
                    document_acceptance_id=str(data["document_acceptance_id"]),
                    sensitive_action_code_id=str(data["sensitive_action_code_id"]),
                    sensitive_action_code=str(data["sensitive_action_code"]),
                    pin=data["pin"],
                    idempotency_key=str(data["idempotency_key"]),
                    ip_address=client_ip(request),
                    user_agent=user_agent(request),
                )
            )
        except SensitiveActionPinError as exc:
            return sensitive_action_pin_error_response(exc)
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(
            {
                "purchase_id": str(purchase.id),
                "quote_id": str(purchase.quote_id),
                "loan_id": str(purchase.loan_profile.loan_id),
                "holding_id": str(purchase.holding_id),
                "currency": purchase.currency_id,
                "cash_consideration_minor": purchase.cash_consideration_minor,
                "assigned_principal_minor": purchase.assigned_principal_minor,
                "outstanding_principal_at_pricing_minor": (
                    purchase.outstanding_principal_at_pricing_minor
                ),
                "share_ppm": purchase.share_ppm,
                "target_yield_bps": purchase.target_yield_bps,
                "purchased_at": purchase.purchased_at,
            },
            status=status.HTTP_201_CREATED,
        )


class OriginatorSettlementQueueView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_settlements_outstanding_list",
        responses={200: OriginatorSettlementQueueRowSerializer(many=True)},
    )
    def get(self, request: Request) -> Response:
        try:
            rows = list_outstanding_originator_settlements(actor=_actor(request))
        except OriginatorClaimsAuthorizationError as exc:
            return _error_response(exc)
        return Response(rows)


class OriginatorBorrowerRepaymentCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_loan_repayments_create",
        request=OriginatorBorrowerRepaymentRequestSerializer,
        responses={201: OriginatorBorrowerRepaymentResponseSerializer},
    )
    def post(self, request: Request, loan_id: Any) -> Response:
        serializer = OriginatorBorrowerRepaymentRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            repayment = record_originator_borrower_repayment(
                RecordOriginatorBorrowerRepaymentCommand(
                    actor=_actor(request),
                    loan_id=str(loan_id),
                    **data,
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(
            {
                "repayment_id": str(repayment.id),
                "loan_id": str(repayment.loan_profile.loan_id),
                "payment_reference": repayment.payment_reference,
                "currency": repayment.currency_id,
                "amount_minor": repayment.amount_minor,
                "principal_minor": repayment.principal_minor,
                "interest_minor": repayment.interest_minor,
                "penalty_minor": repayment.penalty_minor,
                "fee_minor": repayment.fee_minor,
                "investor_distributed_minor": repayment.investor_distributed_minor,
                "originator_payable_minor": repayment.originator_payable_minor,
                "platform_costs_minor": repayment.platform_costs_minor,
                "principal_after_minor": repayment.principal_after_minor,
                "schedule_revision": repayment.loan_profile.schedule_revision,
            },
            status=status.HTTP_201_CREATED,
        )


class OriginatorSettlementCreateView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="originator_claims_admin_settlements_create",
        request=OriginatorSettlementRequestSerializer,
        responses={201: OriginatorSettlementResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        serializer = OriginatorSettlementRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data: dict[str, Any] = serializer.validated_data
        try:
            settlement = finalize_originator_settlement(
                FinalizeOriginatorSettlementCommand(
                    actor=_actor(request),
                    originator_id=str(data["originator_id"]),
                    currency=str(data["currency"]),
                    purchase_ids=[str(item) for item in data["purchase_ids"]],
                    repayment_ids=[str(item) for item in data["repayment_ids"]],
                    booking_date=data["booking_date"],
                    value_date=data["value_date"],
                    collection_account_identifier=str(data["collection_account_identifier"]),
                    bank_reference=str(data.get("bank_reference", "")),
                    payment_reference=str(data.get("payment_reference", "")),
                    evidence_reference=str(data.get("evidence_reference", "")),
                    notes=str(data.get("notes", "")),
                    idempotency_key=str(data["idempotency_key"]),
                )
            )
        except (OriginatorClaimsAuthorizationError, OriginatorClaimsValidationError) as exc:
            return _error_response(exc)
        return Response(
            {
                "settlement_id": str(settlement.id),
                "originator_id": str(settlement.originator_id),
                "currency": settlement.currency_id,
                "amount_minor": settlement.amount_minor,
                "purchase_count": settlement.purchase_count,
                "repayment_count": settlement.repayment_count,
                "purchase_amount_minor": settlement.purchase_amount_minor,
                "servicing_amount_minor": settlement.servicing_amount_minor,
                "bank_operation_id": str(settlement.bank_operation_id),
                "journal_entry_id": str(settlement.journal_entry_id),
                "settled_at": settlement.settled_at,
            },
            status=status.HTTP_201_CREATED,
        )

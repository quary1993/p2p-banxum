from __future__ import annotations

from importlib import import_module
from typing import Any, cast

import pytest
from django.apps import apps
from django.db.models import Model
from django.test import Client
from django.utils import timezone

from backend.apps.admin_ops.tests.factories import create_user
from backend.apps.platform_core.models import AuditEvent, Currency
from backend.apps.platform_core.services.impersonation import resolve_readonly_impersonation


@pytest.fixture
def admin_user() -> Model:
    return create_user(email="lookup-admin@example.test")


@pytest.fixture
def superadmin_user() -> Model:
    return create_user(
        email="lookup-superadmin@example.test",
        account_type="superadmin",
        is_superuser=True,
    )


@pytest.fixture
def investor() -> Model:
    return create_user(
        email="alice.lender@example.test",
        account_type="natural_person_lender",
        status="active",
        is_staff=False,
    )


@pytest.mark.django_db
def test_lender_accounts_receive_short_unique_investor_reference(investor: Model) -> None:
    reference = str(cast(Any, investor).investor_reference)

    assert reference.startswith("L")
    assert 8 <= len(reference) <= 10
    assert "-" not in reference


@pytest.mark.django_db
def test_admin_investor_lookup_searches_by_reference_name_email_and_iban(
    admin_user: Model,
    investor: Model,
) -> None:
    chf = Currency.objects.get(code="CHF")
    payout_model = apps.get_model("ledger", "InvestorPayoutInstruction")
    payout_model.objects.create(
        investor_user_id=investor.pk,
        currency=chf,
        destination_iban="CH9300762011623852957",
        destination_account_name="Alice Lender",
        is_verified_usable=True,
        verified_by_admin_id=admin_user.pk,
        verified_at=timezone.now(),
        created_by_admin_id=admin_user.pk,
    )

    client = Client()
    client.force_login(cast(Any, admin_user))

    by_reference = client.get(
        "/api/v1/admin-ops/lookups/investors/",
        {"q": cast(Any, investor).investor_reference},
    )
    assert by_reference.status_code == 200
    assert by_reference.json()[0]["id"] == str(investor.pk)
    assert (
        by_reference.json()[0]["payload"]["investor_reference"]
        == cast(Any, investor).investor_reference
    )

    by_bank_reference = client.get(
        "/api/v1/admin-ops/lookups/investors/",
        {"q": f"BX-CHF-{cast(Any, investor).investor_reference}"},
    )
    assert by_bank_reference.status_code == 200
    assert by_bank_reference.json()[0]["id"] == str(investor.pk)

    by_name = client.get("/api/v1/admin-ops/lookups/investors/", {"q": "alice lender"})
    assert by_name.status_code == 200
    assert by_name.json()[0]["id"] == str(investor.pk)

    by_email = client.get("/api/v1/admin-ops/lookups/investors/", {"q": "lender@example"})
    assert by_email.status_code == 200
    assert by_email.json()[0]["id"] == str(investor.pk)

    by_iban = client.get("/api/v1/admin-ops/lookups/investors/", {"iban": "3852957"})
    assert by_iban.status_code == 200
    assert by_iban.json()[0]["id"] == str(investor.pk)
    assert by_iban.json()[0]["payload"]["matched_iban_suffix"] == "623852957"[-8:]


@pytest.mark.django_db
def test_admin_withdrawal_lookup_returns_human_readable_context(
    admin_user: Model,
    investor: Model,
) -> None:
    chf = Currency.objects.get(code="CHF")
    withdrawal_model = apps.get_model("ledger", "InvestorWithdrawalRequest")
    withdrawal = withdrawal_model.objects.create(
        investor_user_id=investor.pk,
        status="requested",
        amount_minor=2500000,
        currency=chf,
        destination_iban="CH5604835012345678009",
        destination_account_name="Alice Lender",
        requested_by_user_id=investor.pk,
        requested_at=timezone.now(),
        idempotency_key="lookup-withdrawal",
    )

    client = Client()
    client.force_login(cast(Any, admin_user))

    response = client.get(
        "/api/v1/admin-ops/lookups/withdrawal-requests/",
        {"q": "alice", "status": "requested"},
    )

    assert response.status_code == 200
    payload = response.json()[0]
    assert payload["id"] == str(withdrawal.pk)
    assert "Alice" in payload["label"]
    assert payload["payload"]["iban_suffix"] == "345678009"[-8:]
    assert payload["payload"]["amount_minor"] == 2500000
    by_id = client.get("/api/v1/admin-ops/lookups/withdrawal-requests/", {"q": str(withdrawal.pk)})
    assert [row["id"] for row in by_id.json()] == [str(withdrawal.pk)]


@pytest.mark.django_db
def test_admin_primary_order_lookup_shows_the_amount_and_the_status(
    admin_user: Model,
    investor: Model,
) -> None:
    """QA 2026-12-04: "Release an order's balance" shows what each order holds."""
    dashboard_tests: Any = import_module("backend.apps.admin_ops.tests.test_admin_dashboard")
    loan = dashboard_tests._loan(
        admin_user,
        dashboard_tests._borrower(admin_user, legal_name="Lookup Borrower AG"),
        title="Lookup order loan",
        status="published",
    )
    order_model = apps.get_model("marketplace_primary", "PrimaryInvestmentOrder")

    def order(key: str, **values: Any) -> Model:
        return cast(
            Model,
            order_model.objects.create(
                loan=loan,
                investor_user_id=investor.pk,
                requested_amount_minor=4_000_00,
                currency=cast(Any, loan).currency,
                created_by_user_id=investor.pk,
                idempotency_key=key,
                **values,
            ),
        )

    # A Loan Originator price reserves the principal plus the accrued interest (18.7).
    reserved = order(
        "lookup-order-reserved",
        status="balance_allocated",
        allocated_amount_minor=4_000_00,
        metadata={"price_accrued_interest_minor": 11_32},
    )
    pending = order("lookup-order-pending", status="pending", allocated_amount_minor=0)
    closed = {
        kind: order(
            f"lookup-order-{kind}",
            status=status,
            allocated_amount_minor=4_000_00,
            metadata={"price_accrued_interest_minor": 11_32},
        )
        for kind, status in (("released", "balance_released"), ("invested", "closed_invested"))
    }

    client = Client()
    client.force_login(cast(Any, admin_user))
    response = client.get("/api/v1/admin-ops/lookups/primary-orders/", {"q": "alice"})

    assert response.status_code == 200
    rows = {row["id"]: row for row in response.json()}
    assert rows[str(reserved.pk)]["meta"] == "balance_allocated / CHF 4'011.32 reserved"
    assert rows[str(reserved.pk)]["payload"]["reserved_amount_minor"] == 4_011_32
    assert rows[str(reserved.pk)]["payload"]["allocated_amount_minor"] == 4_000_00
    assert rows[str(pending.pk)]["meta"] == "pending / CHF 4'000.00 requested"
    assert rows[str(pending.pk)]["payload"]["reserved_amount_minor"] == 0
    assert "Lookup order loan" in rows[str(pending.pk)]["label"]
    for kind, record in closed.items():
        payload = rows[str(record.pk)]["payload"]
        assert payload["reserved_amount_minor"] == 0
        assert payload["display_amount_minor"] == 4_011_32
        assert payload["display_amount_kind"] == kind
    by_id = client.get("/api/v1/admin-ops/lookups/primary-orders/", {"q": str(reserved.pk)})
    assert [row["id"] for row in by_id.json()] == [str(reserved.pk)]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/admin-ops/lookups/users/",
        "/api/v1/admin-ops/lookups/investors/",
        "/api/v1/admin-ops/lookups/borrowers/",
        "/api/v1/admin-ops/lookups/loans/",
        "/api/v1/admin-ops/lookups/kyc-cases/",
        "/api/v1/admin-ops/lookups/withdrawal-requests/",
        "/api/v1/admin-ops/lookups/primary-orders/",
        "/api/v1/admin-ops/lookups/secondary-listings/",
        "/api/v1/admin-ops/lookups/document-template-versions/",
    ],
)
def test_admin_lookup_endpoints_reject_non_admin_users(path: str, investor: Model) -> None:
    client = Client()
    client.force_login(cast(Any, investor))

    response = client.get(path, {"q": "alice", "limit": "5"})

    assert response.status_code == 403


@pytest.mark.django_db
def test_admin_user_directory_is_paginated_and_marks_superadmin_impersonation(
    admin_user: Model,
    superadmin_user: Model,
    investor: Model,
) -> None:
    client = Client()
    client.force_login(cast(Any, superadmin_user))

    response = client.get("/api/v1/admin-ops/users/", {"q": "alice", "limit": "10"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    row = payload["results"][0]
    assert row["id"] == str(investor.pk)
    assert row["email"] == cast(Any, investor).email
    assert row["can_impersonate_readonly"] is True

    client.force_login(cast(Any, admin_user))
    response = client.get("/api/v1/admin-ops/users/", {"q": "alice", "limit": "10"})
    assert response.status_code == 200
    assert response.json()["results"][0]["can_impersonate_readonly"] is False


@pytest.mark.django_db
def test_readonly_impersonation_token_is_superadmin_only_and_blocks_admin_targets(
    admin_user: Model,
    superadmin_user: Model,
    investor: Model,
) -> None:
    client = Client()
    client.force_login(cast(Any, admin_user))

    response = client.post(
        f"/api/v1/admin-ops/users/{investor.pk}/readonly-impersonation/",
        content_type="application/json",
    )
    assert response.status_code == 403

    client.force_login(cast(Any, superadmin_user))
    response = client.post(
        f"/api/v1/admin-ops/users/{admin_user.pk}/readonly-impersonation/",
        content_type="application/json",
    )
    assert response.status_code == 403

    response = client.post(
        f"/api/v1/admin-ops/users/{investor.pk}/readonly-impersonation/",
        content_type="application/json",
    )
    assert response.status_code == 201
    token = response.json()["token"]
    target, context = resolve_readonly_impersonation(actor=superadmin_user, token=token)
    assert target.pk == investor.pk
    assert context.superadmin_user_id == str(superadmin_user.pk)


@pytest.mark.django_db
def test_admin_user_documents_list_and_artifact_download_are_admin_attributed(
    admin_user: Model,
    superadmin_user: Model,
    investor: Model,
) -> None:
    documents = import_module("backend.apps.documents.services")
    version = documents.create_document_template_version(
        documents.CreateDocumentTemplateVersionCommand(
            actor=superadmin_user,
            category="registration",
            name="Garanta Lender User Agreement",
            title="General Terms and Conditions / User Agreement for Lenders",
            body="Agreement body for {{user.full_name}}.",
            checkbox_labels=["I accept the lender user agreement."],
            publish_now=True,
            legal_review_reference="approved-test",
        )
    )
    acceptance = documents.accept_document_terms(
        documents.AcceptDocumentTermsCommand(
            actor=investor,
            category="registration",
            expected_template_version_id=str(version.id),
            accepted_checkbox_labels=["I accept the lender user agreement."],
            context_type="registration",
            context_id=str(investor.pk),
            idempotency_key="admin-user-docs-registration-acceptance",
        )
    )

    client = Client()
    client.force_login(cast(Any, admin_user))

    list_response = client.get(f"/api/v1/admin-ops/users/{investor.pk}/documents/")
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert list_payload["user"]["id"] == str(investor.pk)
    assert list_payload["documents"][0]["id"] == str(acceptance.pk)
    assert list_payload["documents"][0]["title"] == "Lender user agreement"
    assert list_payload["documents"][0]["template_title"] == str(version.title)
    assert AuditEvent.objects.filter(
        action="admin_user_documents.listed",
        target_id=str(investor.pk),
    ).exists()

    artifact_response = client.post(
        f"/api/v1/admin-ops/users/{investor.pk}/documents/{acceptance.pk}/artifact/",
        data={"output_format": "pdf"},
        content_type="application/json",
    )
    assert artifact_response.status_code == 200
    artifact_payload = artifact_response.json()
    assert artifact_payload["content_type"] == "application/pdf"
    artifact = apps.get_model("documents", "DocumentRenderedArtifact").objects.get(
        id=artifact_payload["rendered_artifact_id"]
    )
    assert artifact.user_id == investor.pk
    assert artifact.actor_user_id == admin_user.pk
    assert artifact.purpose == "admin_download"
    assert artifact.metadata["download_subject_user_id"] == str(investor.pk)
    assert artifact.metadata["download_actor_user_id"] == str(admin_user.pk)

    other_investor = create_user(
        email="other-docs-investor@example.test",
        account_type="natural_person_lender",
        status="active",
        is_staff=False,
    )
    wrong_user_response = client.post(
        f"/api/v1/admin-ops/users/{other_investor.pk}/documents/{acceptance.pk}/artifact/",
        data={"output_format": "pdf"},
        content_type="application/json",
    )
    assert wrong_user_response.status_code == 400

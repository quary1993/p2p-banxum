from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import check_password
from django.core import serializers
from django.core.cache import cache
from django.db import connection

from backend.apps.ledger.qa_seed import create_qa_opening_balance
from backend.apps.platform_core.services.qa_dev_mode import (
    AdvanceQaDevModeTimeCommand,
    EnableQaDevModeCommand,
    RevertQaDevModeCommand,
    advance_qa_dev_mode_time,
    enable_qa_dev_mode,
    revert_qa_dev_mode,
)
from backend.apps.platform_core.services.qa_regression import (
    REGRESSION_ADMIN_ROLES,
    REGRESSION_INVESTOR_PIN,
    RegressionAccounts,
    ensure_regression_admin_roles,
)
from backend.apps.platform_core.services.qa_reset import (
    _reset_models,
    qa_reset_plan,
    reset_qa_dataset,
)
from backend.apps.platform_core.services.qa_snapshot import SnapshotJSONEncoder
from backend.apps.platform_core.tests.test_qa_reset import setup_reset  # noqa: F401

pytestmark = pytest.mark.django_db


@pytest.fixture
def regression(setup_reset: Any, settings: Any, tmp_path: Path) -> Any:  # noqa: F811
    settings.QA_DEV_MODE_ALLOWED = True
    settings.QA_DEV_MODE_SNAPSHOT_DIR = str(tmp_path / "snapshots")
    get_user_model().objects.create_user(
        email="regression.admin@example.test",
        full_name="Regression admin",
        account_type="admin",
        status="active",
        is_staff=True,
    )
    return replace(
        setup_reset,
        regression_accounts=RegressionAccounts(
            admin="regression.admin@example.test",
            user1="regression+1@example.test",
            user2="regression+2@example.test",
            user3="regression+3@example.test",
        ),
        create_missing_investors=True,
    )


def test_regression_balances_identities_capacity_and_idempotence(regression: Any) -> None:
    admin = get_user_model().objects.get(email=regression.regression_accounts.admin)
    admin.staff_roles = ["compliance_deputy"]
    admin.save(update_fields=["staff_roles"])
    before = list(get_user_model().objects.values())
    result = reset_qa_dataset(regression)
    assert result["investors_credited"] == 3  # original seed investor plus two regression investors
    for row in before:
        expected = dict(row)
        if row["id"] == admin.pk:
            expected["staff_roles"] = list(REGRESSION_ADMIN_ROLES)
        assert get_user_model().objects.filter(pk=row["id"]).values().get() == expected
    loans = apps.get_model("loans", "Loan")
    # Five million per currency covers even the entire seeded catalogue at face value.
    for currency in ("CHF", "EUR"):
        assert (
            sum(
                loans.objects.filter(currency_id=currency).values_list("principal_minor", flat=True)
            )
            < 500_000_000
        )
    lots = apps.get_model("ledger", "InvestorBalanceLot")
    for role, email in regression.regression_accounts.emails().items():
        user = get_user_model().objects.get(email=email)
        balances = list(
            lots.objects.filter(investor_user_id=user.pk).values_list(
                "currency_id", "available_amount_minor"
            )
        )
        if role in {"user1", "user2"}:
            assert sorted(balances) == [("CHF", 500_000_000), ("EUR", 500_000_000)]
        else:
            assert balances == []
        if role != "admin":
            assert not user.has_usable_password()
            assert user.is_phone_verified and user.status == "active"
            if all(row["id"] != user.pk for row in before):
                # Created synthetic investors get the known QA PIN (ACC-DEC-009).
                pin = apps.get_model("accounts_auth", "SensitiveActionPin").objects.get(user=user)
                assert check_password(REGRESSION_INVESTOR_PIN, pin.pin_hash)
            assert (
                apps.get_model("kyc_compliance", "KycVerificationCase")
                .objects.get(user=user)
                .status
                == "approved"
            )
            assert (
                not apps.get_model("documents", "DocumentAcceptanceEvidence")
                .objects.filter(user_id=user.pk)
                .exists()
            )
    assert not apps.get_model("ledger", "InvestorPayoutInstruction").objects.exists()
    assert not apps.get_model("holdings", "InvestorLoanHolding").objects.exists()
    assert (
        not apps.get_model("platform_core", "OutboxMessage")
        .objects.exclude(status="processed")
        .exists()
    )
    assert reset_qa_dataset(regression)["already_completed"] is True
    assert not ensure_regression_admin_roles(actor=regression.actor, admin_id=str(admin.pk))
    assert (
        apps.get_model("platform_core", "AuditEvent")
        .objects.filter(action="account.staff_roles_changed", target_id=str(admin.pk))
        .count()
        == 1
    )
    with pytest.raises(ValueError, match="another account profile"):
        reset_qa_dataset(replace(regression, regression_accounts=None))


def test_regression_admin_grant_requires_qa_and_a_superadmin(
    regression: Any, settings: Any
) -> None:
    admin = get_user_model().objects.get(email=regression.regression_accounts.admin)
    with pytest.raises(ValueError, match="active superadmin"):
        ensure_regression_admin_roles(actor=admin, admin_id=str(admin.pk))
    with pytest.raises(ValueError, match="regular admin"):
        ensure_regression_admin_roles(actor=regression.actor, admin_id=str(regression.actor.pk))
    settings.IS_PRODUCTION = True
    with pytest.raises(ValueError, match="QA environment"):
        ensure_regression_admin_roles(actor=regression.actor, admin_id=str(admin.pk))
    admin.refresh_from_db()
    assert not admin.staff_roles


def test_profile_preview_is_read_only(regression: Any) -> None:
    before = get_user_model().objects.count()
    plan = qa_reset_plan(
        regression_accounts=regression.regression_accounts, create_missing_investors=True
    )
    assert get_user_model().objects.count() == before
    assert plan["regression"]["required_admin_staff_roles"] == list(REGRESSION_ADMIN_ROLES)
    assert not get_user_model().objects.get(email=regression.regression_accounts.admin).staff_roles
    assert sum(row["create_synthetic_investor"] for row in plan["regression"]["accounts"]) == 3
    assert plan["regression"]["accounts"][-1]["opening_balance_minor"] == {"CHF": 0, "EUR": 0}


@pytest.mark.parametrize(
    "problem", ["production", "duplicate", "missing", "admin_role", "existing_unverified"]
)
def test_profile_rejects_unsafe_setup_before_backup(
    regression: Any, settings: Any, problem: str
) -> None:
    if problem == "production":
        settings.IS_PRODUCTION = True
        regression = replace(regression, allow_production=True)
    elif problem == "duplicate":
        regression = replace(
            regression,
            regression_accounts=replace(
                regression.regression_accounts, user3=regression.regression_accounts.user1
            ),
        )
    elif problem == "missing":
        regression = replace(regression, create_missing_investors=False)
    elif problem == "admin_role":
        get_user_model().objects.filter(email=regression.regression_accounts.admin).update(
            account_type="superadmin"
        )
    else:
        get_user_model().objects.create_user(
            email=regression.regression_accounts.user1,
            account_type="natural_person_lender",
            status="pending_kyc",
        )
    with pytest.raises(ValueError):
        reset_qa_dataset(regression)
    assert not regression.backup_directory.exists()


def test_failed_reset_does_not_leave_created_accounts(regression: Any, monkeypatch: Any) -> None:
    before = get_user_model().objects.count()

    def fail(**kwargs: Any) -> None:
        raise ValueError("Synthetic failure")

    monkeypatch.setattr("backend.apps.platform_core.services.qa_reset._seed_catalogue", fail)
    with pytest.raises(ValueError, match="Synthetic failure"):
        reset_qa_dataset(regression)
    assert get_user_model().objects.count() == before


# PostgreSQL restore needs committed ledger triggers; SQLite teardown uses DELETE,
# so keep its append-only fixtures inside pytest's rollback transaction.
@pytest.mark.django_db(transaction=connection.vendor == "postgresql")
def test_baseline_snapshot_restores_balances_and_empty_account(
    regression: Any, settings: Any, tmp_path: Path
) -> None:
    settings.QA_DEV_MODE_ALLOWED = True
    settings.QA_DEV_MODE_SNAPSHOT_DIR = str(tmp_path / "snapshots")
    reset_qa_dataset(regression)
    initial_data = {
        model._meta.label: serializers.serialize(
            "json", model._base_manager.order_by("pk"), cls=SnapshotJSONEncoder
        )
        for model in _reset_models()
    }
    enable_qa_dev_mode(
        EnableQaDevModeCommand(actor=regression.actor, note="Regression initial baseline")
    )
    empty = get_user_model().objects.get(email=regression.regression_accounts.user3)
    admin = get_user_model().objects.get(email=regression.regression_accounts.admin)
    admin.staff_roles = []
    admin.save(update_fields=["staff_roles"])
    initial_time = apps.get_model("platform_core", "QaDevModeState").objects.get().current_time
    advance_qa_dev_mode_time(AdvanceQaDevModeTimeCommand(actor=regression.actor, days=1))
    create_qa_opening_balance(
        actor=regression.actor,
        investor_user_id=str(empty.pk),
        currency_code="CHF",
        reset_id=uuid4(),
        amount_minor=12345,
    )
    revert_qa_dev_mode(RevertQaDevModeCommand(actor=regression.actor, confirmation="REVERT QA DB"))
    admin.refresh_from_db()
    assert admin.staff_roles == list(REGRESSION_ADMIN_ROLES)
    assert (
        not apps.get_model("ledger", "InvestorBalanceLot")
        .objects.filter(investor_user_id=empty.pk)
        .exists()
    )
    assert apps.get_model("loans", "Loan").objects.count() == 20
    state = apps.get_model("platform_core", "QaDevModeState").objects.get()
    assert state.is_enabled
    seed_time = state.current_time
    assert seed_time == initial_time
    create_qa_opening_balance(
        actor=regression.actor,
        investor_user_id=str(empty.pk),
        currency_code="EUR",
        reset_id=uuid4(),
        amount_minor=9876,
    )
    revert_qa_dev_mode(RevertQaDevModeCommand(actor=regression.actor, confirmation="REVERT QA DB"))
    state.refresh_from_db()
    assert state.is_enabled and state.current_time == seed_time
    assert {
        model._meta.label: serializers.serialize(
            "json", model._base_manager.order_by("pk"), cls=SnapshotJSONEncoder
        )
        for model in _reset_models()
    } == initial_data
    assert (
        not apps.get_model("ledger", "InvestorBalanceLot")
        .objects.filter(investor_user_id=empty.pk)
        .exists()
    )
    cache.clear()


def test_optional_investor_password_signs_in_user1_to_3_and_survives_restore(
    regression: Any,
) -> None:
    # First reset without a password: the created investors have no usable password.
    reset_qa_dataset(regression)
    user1 = get_user_model().objects.get(email=regression.regression_accounts.user1)
    assert not user1.has_usable_password()
    admin = get_user_model().objects.get(email=regression.regression_accounts.admin)
    admin_hash = admin.password
    # A later reset with the password: the existing accounts get it, the admin does not.
    command = replace(
        regression, reset_id=uuid4(), regression_investor_password="chosen-by-testers"
    )
    assert "chosen-by-testers" not in repr(command)
    summary = reset_qa_dataset(command)
    assert "chosen-by-testers" not in str(summary)
    for role in ("user1", "user2", "user3"):
        user = get_user_model().objects.get(email=getattr(regression.regression_accounts, role))
        assert user.check_password("chosen-by-testers"), role
    admin.refresh_from_db()
    assert admin.password == admin_hash
    audit = apps.get_model("platform_core", "AuditEvent").objects.get(
        action="qa.regression_investor_passwords_set"
    )
    assert "chosen-by-testers" not in str(audit.metadata)
    assert len(audit.metadata["user_ids"]) == 3
    # Restore seed (revert to the seed snapshot) keeps the password.
    revert_qa_dev_mode(RevertQaDevModeCommand(actor=regression.actor, confirmation="REVERT QA DB"))
    user = get_user_model().objects.get(email=regression.regression_accounts.user2)
    assert user.check_password("chosen-by-testers")
    cache.clear()


def test_investor_password_needs_the_account_mapping(regression: Any) -> None:
    with pytest.raises(ValueError, match="needs the regression account mapping"):
        reset_qa_dataset(
            replace(
                regression,
                regression_accounts=None,
                create_missing_investors=False,
                regression_investor_password="x",
            )
        )


@pytest.mark.django_db(transaction=connection.vendor == "postgresql")
def test_staging_seed_keeps_current_factors_and_applies_private_access(
    regression: Any,
    settings: Any,
    django_capture_on_commit_callbacks: Any,
) -> None:
    from django.contrib.auth.hashers import make_password
    from django.utils import timezone

    from backend.apps.platform_core.services.qa_dev_mode import (
        CreateQaSnapshotCommand,
        QaDevModeValidationError,
        create_qa_snapshot,
    )
    from backend.apps.platform_core.services.qa_reset import reset_confirmation
    from backend.apps.platform_core.services.qa_seed_access import configure

    settings.ENVIRONMENT = "staging"
    operator = regression.actor
    operator.is_env_managed_superadmin = True
    operator.save(update_fields=["is_env_managed_superadmin"])
    settings.GARANTA_SUPERADMIN_ENABLED = True
    settings.GARANTA_SUPERADMIN_EMAIL = operator.email
    settings.GARANTA_SUPERADMIN_PASSWORD_HASH = make_password("fixture-managed-password")
    app = apps.get_model("accounts_auth", "AuthenticatorApp")
    code = apps.get_model("accounts_auth", "RecoveryCode")
    admin = get_user_model().objects.get(email=regression.regression_accounts.admin)
    with django_capture_on_commit_callbacks(execute=True):
        reset_qa_dataset(
            replace(regression, expected_environment="staging", confirmation=reset_confirmation())
        )
    with django_capture_on_commit_callbacks(execute=True):
        configure(
            accounts=regression.regression_accounts,
            password="fixture-investor",
            actor_email=operator.email,
        )
    investors = [
        get_user_model().objects.get(email=getattr(regression.regression_accounts, role))
        for role in ("user1", "user2", "user3")
    ]
    factor = app.objects.create(
        user=investors[0],
        encrypted_secret="fixture-only",
        confirmed_at=timezone.now(),
        last_used_step=12,
        failed_attempts=2,
    )
    used = code.objects.create(
        user=investors[0], batch_id=uuid4(), code_digest="test-only", used_at=timezone.now()
    )
    lots = apps.get_model("ledger", "InvestorBalanceLot")
    baseline = list(lots.objects.order_by("pk").values())
    for iteration in range(2):
        settings.GARANTA_SUPERADMIN_PASSWORD_HASH = make_password(f"rotated-config-{iteration}")
        admin.staff_roles = []
        admin.save(update_fields=["staff_roles"])
        if iteration:
            app.objects.filter(pk=factor.pk).update(disabled_at=timezone.now())
            app.objects.create(
                user=investors[2], encrypted_secret="later-fixture", confirmed_at=timezone.now()
            )
        revert_qa_dev_mode(
            RevertQaDevModeCommand(actor=admin, confirmation="REVERT QA DB", target="seed")
        )
        for user in investors:
            user.refresh_from_db()
            assert user.check_password("fixture-investor")
        operator.refresh_from_db()
        admin.refresh_from_db()
        assert operator.password == settings.GARANTA_SUPERADMIN_PASSWORD_HASH
        assert admin.staff_roles == [
            "compliance",
            "compliance_deputy",
            "security_verifier",
            "security_verifier_deputy",
        ]
        assert (
            admin.account_type == "admin"
            and not admin.is_superuser
            and not admin.is_env_managed_superadmin
        )
        factor.refresh_from_db()
        used.refresh_from_db()
        assert factor.last_used_step == 12 and factor.failed_attempts == 2 and used.used_at
        assert bool(factor.disabled_at) == bool(iteration)
        assert app.objects.filter(user=investors[2], disabled_at__isnull=True).exists() == bool(
            iteration
        )
        assert list(lots.objects.order_by("pk").values()) == baseline
    admin.staff_roles = []
    admin.save(update_fields=["staff_roles"])
    with django_capture_on_commit_callbacks(execute=True):
        create_qa_snapshot(CreateQaSnapshotCommand(actor=admin))
    investors[1].email = "different.identity@example.test"
    investors[1].save(update_fields=["email"])
    with pytest.raises(QaDevModeValidationError, match="Database unchanged"):
        revert_qa_dev_mode(
            RevertQaDevModeCommand(actor=admin, confirmation="REVERT QA DB", target="seed")
        )
    assert get_user_model().objects.filter(email="different.identity@example.test").exists()
    revert_qa_dev_mode(
        RevertQaDevModeCommand(actor=admin, confirmation="REVERT QA DB", target="snapshot")
    )
    admin.refresh_from_db()
    assert not admin.staff_roles
    settings.IS_PRODUCTION = True
    with pytest.raises(ValueError, match="offline staging"):
        configure(
            accounts=regression.regression_accounts, password="fixture", actor_email=operator.email
        )
    cache.clear()


@pytest.mark.parametrize("amount", [0, -1, 1.5, True])
def test_opening_balance_rejects_invalid_amount(regression: Any, amount: Any) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        create_qa_opening_balance(
            actor=regression.actor,
            investor_user_id=str(regression.actor.pk),
            currency_code="CHF",
            reset_id=uuid4(),
            amount_minor=amount,
        )

"""IP of Webby-Soft SRL. Account side of the offline staging regression profile."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.conf import settings
from django.db import connection
from django.utils import timezone

from backend.apps.accounts_auth import two_factor
from backend.apps.accounts_auth.models import (
    AssistedRecoveryCase,
    AuthenticatorApp,
    EmailLoginToken,
    PasswordResetToken,
    PhoneVerificationChallenge,
    RecoveryCode,
    SecurityRestriction,
    SensitiveActionPin,
    User,
)
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event


def _guard() -> None:
    if (
        settings.ENVIRONMENT != "staging"
        or settings.IS_PRODUCTION
        or not settings.QA_DEV_MODE_ALLOWED
        or not connection.in_atomic_block
    ):
        raise ValueError("Staging seed access requires an atomic QA maintenance operation.")


def _end_old_authorizations(user: User) -> None:
    now = timezone.now()
    two_factor.end_sessions(user, reason="qa_seed_access")
    two_factor.revoke_trusted_devices(user, reason="qa_seed_access")
    two_factor.invalidate_unfinished_authorizations(user)
    for model in (EmailLoginToken, PasswordResetToken):
        model.objects.filter(user=user, used_at__isnull=True, superseded_at__isnull=True).update(
            superseded_at=now
        )
    PhoneVerificationChallenge.objects.filter(user=user, status="pending").update(
        status="superseded", superseded_at=now
    )


def _audit(action: str, users: dict[str, User]) -> None:
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action=action,
            target_type="QaDevModeState",
            target_id="1",
            metadata={"account_ids": {role: str(user.pk) for role, user in users.items()}},
        )
    )


def finish_configuration(users: dict[str, User], changed: list[str]) -> None:
    _guard()
    for user in users.values():
        if str(user.pk) in changed:
            _end_old_authorizations(user)
    _audit("qa.regression_seed_access_configured", users)


@dataclass(repr=False)
class Factors:
    rows: dict[Any, list[Any]]
    phones: dict[str, tuple[Any, Any]]
    admin_password: str


def capture_factors(users: dict[str, User]) -> Factors:
    _guard()
    ids = [user.pk for user in users.values()]
    # Keep these in memory under the restore's database lock. Never write a second
    # copy of the authenticator secrets, or rewind a used recovery code or TOTP step.
    rows: dict[Any, list[Any]] = {
        AuthenticatorApp: list(
            AuthenticatorApp.objects.filter(user_id__in=ids, confirmed_at__isnull=False)
        )
    }
    for model in (
        RecoveryCode,
        SensitiveActionPin,
        AssistedRecoveryCase,
        SecurityRestriction,
    ):
        rows[model] = list(model.objects.filter(user_id__in=ids))
    return Factors(
        rows,
        {r: (u.phone_number, u.phone_verified_at) for r, u in users.items()},
        users["admin"].password,
    )


def restore_access(
    users: dict[str, User], factors: Factors, hashes: dict[str, str], roles: tuple[str, ...]
) -> None:
    _guard()
    ids = [user.pk for user in users.values()]
    for model, rows in factors.rows.items():
        model.objects.filter(user_id__in=ids).delete()
        for row in rows:
            row.save_base(raw=True, force_insert=True, using=connection.alias)
    for role, user in users.items():
        user.phone_number, user.phone_verified_at = factors.phones[role]
        fields = ["phone_number", "phone_verified_at", "password"]
        if role == "admin":
            user.password = factors.admin_password
            user.staff_roles = sorted(roles)
            fields.append("staff_roles")
        elif role == "managed":
            user.password = settings.GARANTA_SUPERADMIN_PASSWORD_HASH
        else:
            user.password = hashes[role]
        user.save(update_fields=fields)
        _end_old_authorizations(user)
    _audit("qa.regression_seed_access_restored", users)

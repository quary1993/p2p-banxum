"""IP of Webby-Soft SRL. Private, opt-in access settings for the staging regression seed."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from importlib import import_module
from pathlib import Path
from typing import Any
from uuid import UUID

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import identify_hasher
from django.db import transaction

from backend.apps.platform_core.services.qa_guard import qa_environment_guard
from backend.apps.platform_core.services.qa_regression import (
    REGRESSION_ADMIN_ROLES,
    REGRESSION_PROFILE,
    RegressionAccounts,
    ensure_regression_admin_roles,
    regression_accounts_plan,
    set_regression_investor_passwords,
)


def _staging() -> bool:
    return (
        settings.ENVIRONMENT == "staging"
        and not settings.IS_PRODUCTION
        and settings.QA_DEV_MODE_ALLOWED
    )


def _path() -> Path:
    return Path(settings.QA_DEV_MODE_SNAPSHOT_DIR) / "regression-seed-access-v1.json"


def _seed_profile(objects: list[Any]) -> str:
    state = next(
        (r.object for r in objects if r.object._meta.label_lower == "platform_core.qadevmodestate"),
        None,
    )
    prefix = "Manual regression seed baseline "
    if not state or not state.is_enabled or not state.note.startswith(prefix):
        return ""
    reset_id = UUID(state.note[len(prefix) :].split(".", 1)[0])
    reset = next(
        (
            r.object
            for r in objects
            if r.object._meta.label_lower == "platform_core.qadatasetreset"
            and r.object.pk == reset_id
        ),
        None,
    )
    profile = reset.summary.get("regression", {}) if reset else {}
    if not reset or reset.environment != "staging" or profile.get("profile") != REGRESSION_PROFILE:
        raise ValueError("The staging seed has no matching regression reset record.")
    return str(profile["accounts_fingerprint"])


def _users(policy: dict[str, Any]) -> dict[str, Any]:
    ids = policy["ids"]
    if set(ids) != {"admin", "user1", "user2", "user3", "managed"} or len(set(ids.values())) != 5:
        raise ValueError("Invalid staging regression account IDs.")
    found = get_user_model().objects.in_bulk(ids.values())
    users = {role: found[UUID(pk)] for role, pk in ids.items()}
    accounts = RegressionAccounts(
        **{role: user.email for role, user in users.items() if role != "managed"}
    )
    managed = users["managed"]
    if accounts.fingerprint() != policy["profile"] or not (
        settings.GARANTA_SUPERADMIN_ENABLED
        and settings.GARANTA_SUPERADMIN_EMAIL.strip().lower() == managed.email.lower()
        and managed.account_type == "superadmin"
        and managed.is_env_managed_superadmin
        and managed.is_superuser
        and managed.is_staff
        and managed.is_active
        and managed.status == "active"
    ):
        raise ValueError("The staging seed access identities do not match the configured accounts.")
    admin = users["admin"]
    if (
        admin.account_type != "admin"
        or not admin.is_staff
        or admin.is_superuser
        or admin.is_env_managed_superadmin
        or not admin.is_active
        or admin.status != "active"
    ):
        raise ValueError("The regression admin must be a regular admin.")
    for role in ("user1", "user2", "user3"):
        user = users[role]
        if (
            user.account_type != "natural_person_lender"
            or user.is_staff
            or user.is_superuser
            or user.is_env_managed_superadmin
        ):
            raise ValueError("The regression password can only be used for a mapped investor.")
        identify_hasher(policy["hashes"][role])
    identify_hasher(settings.GARANTA_SUPERADMIN_PASSWORD_HASH)
    return users


def capture(objects: list[Any]) -> Any:
    path = _path()
    if not _staging() or not path.exists():
        return None
    fingerprint = _seed_profile(objects)
    if not fingerprint:
        return None
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
        raise ValueError("The staging seed access file must be a private regular file.")
    policy = json.loads(path.read_bytes())
    if policy["version"] != 1 or policy["profile"] != fingerprint:
        raise ValueError("The staging seed access profile does not match this seed.")
    users = _users(policy)
    auth = import_module("backend.apps.accounts_auth.qa_seed_access")
    return policy, auth.capture_factors(users)


def apply(captured: Any) -> None:
    if captured is None:
        return
    policy, factors = captured
    users = _users(policy)  # Check the restored IDs and privileges before writing any credential.
    auth = import_module("backend.apps.accounts_auth.qa_seed_access")
    auth.restore_access(users, factors, policy["hashes"], REGRESSION_ADMIN_ROLES)


def configure(*, accounts: RegressionAccounts, password: str, actor_email: str) -> None:
    from django.core import serializers

    from backend.apps.platform_core.services.qa_dev_mode import _schema_signature
    from backend.apps.platform_core.services.qa_restore_points import (
        read_restore_points,
        validate_snapshot_file,
    )

    if not _staging() or not settings.QA_DATA_RESET_ALLOWED or not password:
        raise ValueError(
            "An offline staging maintenance process and a nonempty password are required."
        )
    if (
        not settings.GARANTA_SUPERADMIN_ENABLED
        or actor_email.strip().lower() != settings.GARANTA_SUPERADMIN_EMAIL.strip().lower()
    ):
        raise ValueError("Use the configured staging operator.")
    with qa_environment_guard(exclusive=True):
        seed = read_restore_points()["seed"]["path"]
        rows = list(
            serializers.deserialize(
                "json", validate_snapshot_file(seed, migrations=_schema_signature())
            )
        )
        if _seed_profile(rows) != accounts.fingerprint():
            raise ValueError("The private account mapping does not match the registered seed.")
        with transaction.atomic():
            actor = get_user_model().objects.get(
                email__iexact=actor_email,
                is_superuser=True,
                is_env_managed_superadmin=True,
                is_active=True,
                status="active",
            )
            plan = regression_accounts_plan(accounts, create_missing=False)
            ids = {row["role"]: row["account_id"] for row in plan["accounts"]}
            ids["managed"] = str(actor.pk)
            changed = set_regression_investor_passwords(
                actor=actor, accounts=accounts, password=password
            )
            hashes = {
                role: get_user_model().objects.get(pk=ids[role]).password
                for role in ("user1", "user2", "user3")
            }
            policy = {"version": 1, "profile": accounts.fingerprint(), "ids": ids, "hashes": hashes}
            users = _users(policy)
            baseline: dict[str, Any] = {
                str(r.object.pk): r.object
                for r in rows
                if r.object._meta.label_lower == get_user_model()._meta.label_lower
            }
            if any(
                pk not in baseline or baseline[pk].email.lower() != users[role].email.lower()
                for role, pk in ids.items()
            ):
                raise ValueError(
                    "The account IDs or identities in the registered seed no longer match."
                )
            ensure_regression_admin_roles(actor=actor, admin_id=ids["admin"])
            auth = import_module("backend.apps.accounts_auth.qa_seed_access")
            auth.finish_configuration(users, changed)
            path = _path()
            with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    json.dump(policy, stream)
                    stream.flush()
                    os.fsync(stream.fileno())
                except BaseException:
                    temporary.unlink(missing_ok=True)
                    raise
            transaction.on_commit(lambda: temporary.replace(path))

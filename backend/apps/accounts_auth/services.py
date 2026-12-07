from __future__ import annotations

import secrets
import time
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from datetime import datetime, timedelta
from importlib import import_module
from typing import Any, cast

from django.apps import apps
from django.conf import settings
from django.contrib.auth.hashers import identify_hasher, make_password
from django.core.cache import cache
from django.core.exceptions import ObjectDoesNotExist
from django.db import IntegrityError, transaction
from django.utils import timezone

from backend.apps.accounts_auth.crypto import (
    decrypt_delivery_secret,
    digest_secret,
    encrypt_delivery_secret,
)
from backend.apps.accounts_auth.factors import factor_kind
from backend.apps.accounts_auth.models import (
    AccountAccessEvent,
    AccountAccessReason,
    AccountStatus,
    AccountType,
    AssistedRecoveryCase,
    EmailLoginToken,
    PasswordResetToken,
    PhoneVerificationChallenge,
    PhoneVerificationPurpose,
    PhoneVerificationStatus,
    RegistrationTermsAcceptance,
    SensitiveAction,
    SensitiveActionCode,
    SignInMethod,
    SignInResult,
    User,
)
from backend.apps.accounts_auth.passwords import PasswordPolicyError, validate_new_password
from backend.apps.accounts_auth.phone_numbers import (
    InvalidPhoneNumberError,
    normalize_e164_phone_number,
)
from backend.apps.accounts_auth.phone_providers import (
    PhoneProviderError,
    check_twilio_verify,
    start_twilio_verify,
)
from backend.apps.accounts_auth.security_sessions import record_sign_in
from backend.apps.platform_core.domain import operation_binding
from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    has_admin_role,
    has_superadmin_role,
    is_admin_actor,
    is_lender_actor,
    is_superadmin_actor,
)
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.domain.money import NUMBER_FORMATS
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    OutboxCommand,
    enqueue_outbox_message,
    record_domain_event,
)
from backend.apps.platform_core.services.ip_privacy import keyed_ip_hash as ip_hash


class AccountsAuthError(ValueError):
    pass


class DuplicateEmailError(AccountsAuthError):
    pass


class InvalidOrExpiredTokenError(AccountsAuthError):
    pass


class MagicLinkSuppressedError(InvalidOrExpiredTokenError):
    """An unused link went to this address moments ago, so no new email is sent."""


class AccountLoginBlockedError(InvalidOrExpiredTokenError):
    """A valid login link belongs to an account whose status blocks login."""

    def __init__(self, message: str, *, account_status: str) -> None:
        super().__init__(message)
        self.account_status = account_status


class InvalidOrExpiredCodeError(AccountsAuthError):
    pass


class OperationDetailsError(AccountsAuthError):
    """18.5: a code request for an operation without valid operation details."""


class OperationMismatchError(InvalidOrExpiredCodeError):
    """18.5: the code is right but was sent for other operation details (it is now spent)."""


class TooManyCodeAttemptsError(AccountsAuthError):
    pass


class InvalidTermsAcceptanceError(AccountsAuthError):
    pass


class SensitiveActionCodeThrottleError(AccountsAuthError):
    pass


class PhoneVerificationThrottleError(AccountsAuthError):
    def __init__(
        self,
        message: str,
        *,
        retry_after_seconds: int | None = None,
        account_limit: bool = False,
    ) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds
        # True for the account's hourly or daily SMS limit (not the short cooldown).
        self.account_limit = account_limit


class PhoneVerificationProviderError(AccountsAuthError):
    pass


def lock_account_for_sms(user: User, *, now: datetime) -> None:
    """Audit S4-2: the account-wide SMS limits. Call it first in the transaction that sends a
    code. It locks the account's row, so two requests at the same time are served one after the
    other (the cooldown that follows is then exact too), and refuses when the account already
    got its hourly or daily number of SMS codes, for all purposes together.

    Real time from expires_at (created_at follows the QA clock).
    """
    User.objects.select_for_update().filter(pk=user.pk).first()
    ttl = timedelta(seconds=int(settings.AUTH_PHONE_VERIFICATION_TTL_SECONDS))
    sent = PhoneVerificationChallenge.objects.filter(user=user)
    for window, limit in (
        (timedelta(hours=1), int(settings.AUTH_SMS_ACCOUNT_HOURLY_LIMIT)),
        (timedelta(days=1), int(settings.AUTH_SMS_ACCOUNT_DAILY_LIMIT)),
    ):
        if limit > 0 and sent.filter(expires_at__gt=now - window + ttl).count() >= limit:
            raise PhoneVerificationThrottleError(
                "Too many SMS codes were sent to this account. Try again later.",
                retry_after_seconds=int(window.total_seconds()),
                account_limit=True,
            )


class PhoneAlreadyVerifiedError(AccountsAuthError):
    pass


class AdminLoginInvalidCredentialsError(AccountsAuthError):
    pass


class AdminAuthorizationError(AccountsAuthError):
    pass


class AccountAccessControlError(AccountsAuthError):
    pass


class InvalidPasswordError(AccountsAuthError):
    pass


class SuperadminBootstrapError(AccountsAuthError):
    pass


MAGIC_LINK_ACCOUNT_TYPES = frozenset(
    {
        AccountType.NATURAL_PERSON_LENDER,
        AccountType.LEGAL_ENTITY_LENDER_REPRESENTATIVE,
    }
)
INVESTOR_SENSITIVE_ACTION_ACCOUNT_TYPES = MAGIC_LINK_ACCOUNT_TYPES
# Login-blocking statuses whose owner is told why (by email, never in the request
# response, so the login form does not reveal whether an account exists).
LOGIN_BLOCKED_NOTICE_STATUSES = frozenset({AccountStatus.RESTRICTED, AccountStatus.LOCKED})
TWILIO_VERIFY_PROVIDER = "twilio_verify"
LOCAL_PHONE_VERIFICATION_PROVIDERS = {"mock", "local"}
# Why a login link is sent. "existing_account" answers a registration attempt for an
# address that already has an account (the email says so instead of the API).
MAGIC_LINK_PURPOSE_LOGIN = "login"
MAGIC_LINK_PURPOSE_EXISTING_ACCOUNT = "existing_account"
MAGIC_LINK_PURPOSES = frozenset({MAGIC_LINK_PURPOSE_LOGIN, MAGIC_LINK_PURPOSE_EXISTING_ACCOUNT})
# 18.5: the purpose stored on a link that continues a registration.
REGISTRATION_LINK_PURPOSE = "registration"
REGISTRATION_OUTCOME_CREATED = "created"
REGISTRATION_OUTCOME_INCOMPLETE = "incomplete_existing"
REGISTRATION_OUTCOME_EXISTING = "existing"


def _dispatch_auth_email_after_commit(outbox_message_id: int) -> None:
    if not settings.COMMUNICATIONS_IMMEDIATE_AUTH_EMAILS:
        return

    def _dispatch() -> None:
        try:
            communications = import_module("backend.apps.communications.services")
            communications.dispatch_email_outbox_message_now(outbox_message_id)
        except Exception:
            # The durable outbox remains pending or retryable. The scheduled
            # dispatcher and monitor own follow-up; login/code issuance must not
            # fail after the code record has already committed.
            return

    transaction.on_commit(_dispatch)


def _documents_services_module() -> Any:
    return import_module("backend.apps.documents.services")


def actor_for_user(user: User) -> ActorRef:
    return actor_ref_for_user(user)


def is_admin_account(user: User) -> bool:
    return has_admin_role(user)


def is_superadmin_account(user: User) -> bool:
    return has_superadmin_role(user)


def normalize_email(email: str) -> str:
    normalized = User.objects.normalize_email(email).strip().lower()
    if not normalized:
        raise AccountsAuthError("Email is required.")
    return normalized


def _audit_auth_failure(
    *,
    action: str,
    user_id: str = "",
    actor: ActorRef | None = None,
    metadata: dict[str, object] | None = None,
) -> None:
    record_audit_event(
        AuditCommand(
            actor=actor or (ActorRef("investor", user_id) if user_id else ActorRef.system()),
            action=action,
            target_type="User" if user_id else "",
            target_id=user_id,
            metadata=metadata or {},
        )
    )


def _validate_registration_terms(version: str, terms_hash: str) -> None:
    if (
        version != settings.REGISTRATION_TERMS_VERSION
        or terms_hash != settings.REGISTRATION_TERMS_HASH
    ):
        raise InvalidTermsAcceptanceError("Registration terms are not current.")


def _current_registration_document_template() -> Any | None:
    documents = _documents_services_module()
    try:
        return documents.get_current_document_template(category="registration")
    except documents.DocumentValidationError:
        return None


def _current_risk_disclosure_template() -> Any | None:
    documents = _documents_services_module()
    try:
        return documents.get_current_document_template(category="risk_disclosure")
    except documents.DocumentValidationError:
        return None


def _registration_terms_evidence_values(command: RegisterNaturalPersonCommand) -> tuple[str, str]:
    current_template = _current_registration_document_template()
    if current_template is None:
        _validate_registration_terms(command.terms_version, command.terms_hash)
        return command.terms_version, command.terms_hash

    if not command.registration_document_template_version_id:
        raise InvalidTermsAcceptanceError("Registration user agreement is required.")
    if str(current_template.id) != str(command.registration_document_template_version_id):
        raise InvalidTermsAcceptanceError("Registration user agreement is not current.")
    accepted_labels = command.accepted_checkbox_labels or []
    required_labels = list(cast(list[str], current_template.checkbox_labels))
    missing = [label for label in required_labels if label not in accepted_labels]
    if missing:
        raise InvalidTermsAcceptanceError("Registration user agreement checkbox is required.")
    return f"document:{current_template.id}", str(current_template.content_hash)


def _accept_registration_document_terms(
    *,
    user: User,
    command: RegisterNaturalPersonCommand,
    terms_acceptance: RegistrationTermsAcceptance,
) -> None:
    current_template = _current_registration_document_template()
    if current_template is None:
        return
    documents = _documents_services_module()
    documents.accept_document_terms(
        documents.AcceptDocumentTermsCommand(
            actor=user,
            category="registration",
            template_key=str(current_template.template.template_key),
            language=str(current_template.template.language),
            expected_template_version_id=str(current_template.id),
            accepted_checkbox_labels=list(command.accepted_checkbox_labels or []),
            context_type="registration",
            context_id=str(user.id),
            data_snapshot={
                "registration": {
                    "terms_acceptance_id": str(terms_acceptance.id),
                    "marketing_consent": command.marketing_consent,
                }
            },
            ip_address=command.ip_address,
            user_agent=command.user_agent,
            idempotency_key=(
                command.document_idempotency_key
                or f"registration-document:{user.id}:{terms_acceptance.id}"
            ),
            metadata={
                "source": "natural_person_registration",
                "registration_terms_acceptance_id": str(terms_acceptance.id),
            },
        )
    )


def _validate_registration_risk_disclosure(command: RegisterNaturalPersonCommand) -> Any | None:
    current_template = _current_risk_disclosure_template()
    if current_template is None:
        return None
    if not command.risk_document_template_version_id:
        raise InvalidTermsAcceptanceError("Registration risk disclosure is required.")
    if str(current_template.id) != str(command.risk_document_template_version_id):
        raise InvalidTermsAcceptanceError("Registration risk disclosure is not current.")
    accepted_labels = command.accepted_risk_checkbox_labels or []
    required_labels = list(cast(list[str], current_template.checkbox_labels))
    if any(label not in accepted_labels for label in required_labels):
        raise InvalidTermsAcceptanceError("Registration risk disclosure checkbox is required.")
    return current_template


def _accept_registration_risk_disclosure(
    *,
    user: User,
    command: RegisterNaturalPersonCommand,
    terms_acceptance: RegistrationTermsAcceptance,
    current_template: Any | None,
) -> None:
    if current_template is None:
        return
    documents = _documents_services_module()
    documents.accept_document_terms(
        documents.AcceptDocumentTermsCommand(
            actor=user,
            category="risk_disclosure",
            template_key=str(current_template.template.template_key),
            language=str(current_template.template.language),
            expected_template_version_id=str(current_template.id),
            accepted_checkbox_labels=list(command.accepted_risk_checkbox_labels or []),
            context_type="registration",
            context_id=str(user.id),
            data_snapshot={
                "registration": {
                    "terms_acceptance_id": str(terms_acceptance.id),
                }
            },
            ip_address=command.ip_address,
            user_agent=command.user_agent,
            idempotency_key=(
                command.risk_document_idempotency_key
                or f"registration-risk:{user.id}:{terms_acceptance.id}"
            ),
            metadata={
                "source": "natural_person_registration",
                "registration_terms_acceptance_id": str(terms_acceptance.id),
            },
        )
    )


def _current_terms_of_use_template() -> Any | None:
    documents = _documents_services_module()
    try:
        return documents.get_current_document_template(category="platform_terms_of_use")
    except documents.DocumentValidationError:
        return None


def _validate_registration_terms_of_use(command: RegisterNaturalPersonCommand) -> Any | None:
    """2026-12-07 (owner decision): the Platform Terms of Use are accepted apart from the
    account agreement, when a version is published."""
    current_template = _current_terms_of_use_template()
    if current_template is None:
        return None
    if not command.terms_of_use_document_template_version_id:
        raise InvalidTermsAcceptanceError("Platform terms of use are required.")
    if str(current_template.id) != str(command.terms_of_use_document_template_version_id):
        raise InvalidTermsAcceptanceError("Platform terms of use are not current.")
    accepted_labels = command.accepted_terms_of_use_checkbox_labels or []
    required_labels = list(cast(list[str], current_template.checkbox_labels))
    if any(label not in accepted_labels for label in required_labels):
        raise InvalidTermsAcceptanceError("Platform terms of use checkbox is required.")
    return current_template


def _accept_registration_terms_of_use(
    *,
    user: User,
    command: RegisterNaturalPersonCommand,
    terms_acceptance: RegistrationTermsAcceptance,
    current_template: Any | None,
) -> None:
    if current_template is None:
        return
    documents = _documents_services_module()
    documents.accept_document_terms(
        documents.AcceptDocumentTermsCommand(
            actor=user,
            category="platform_terms_of_use",
            template_key=str(current_template.template.template_key),
            language=str(current_template.template.language),
            expected_template_version_id=str(current_template.id),
            accepted_checkbox_labels=list(command.accepted_terms_of_use_checkbox_labels or []),
            context_type="registration",
            context_id=str(user.id),
            data_snapshot={
                "registration": {
                    "terms_acceptance_id": str(terms_acceptance.id),
                }
            },
            ip_address=command.ip_address,
            user_agent=command.user_agent,
            idempotency_key=f"registration-terms-of-use:{user.id}:{terms_acceptance.id}",
            metadata={
                "source": "natural_person_registration",
                "registration_terms_acceptance_id": str(terms_acceptance.id),
            },
        )
    )


def _user_has_started_kyc(user: User) -> bool:
    try:
        kyc_case = user.kyc_verification_case
    except ObjectDoesNotExist:
        return False
    return str(getattr(kyc_case, "status", "")) not in {"", "not_started"}


def _can_recover_incomplete_registration(user: User) -> bool:
    return (
        user.is_active
        and user.account_type == AccountType.NATURAL_PERSON_LENDER
        and user.status == AccountStatus.PENDING_KYC
        and user.phone_verified_at is None
        and not _user_has_started_kyc(user)
    )


@dataclass(frozen=True, slots=True)
class RegisterNaturalPersonCommand:
    email: str
    full_name: str
    phone_number: str
    terms_version: str
    terms_hash: str
    registration_document_template_version_id: str | None = None
    risk_document_template_version_id: str | None = None
    accepted_checkbox_labels: list[str] | None = None
    accepted_risk_checkbox_labels: list[str] | None = None
    terms_of_use_document_template_version_id: str | None = None
    accepted_terms_of_use_checkbox_labels: list[str] | None = None
    document_idempotency_key: str | None = None
    risk_document_idempotency_key: str | None = None
    ip_address: str | None = None
    user_agent: str = ""
    marketing_consent: bool = False
    # 18.5: the account password, chosen at registration (password policy in passwords.py).
    password: str = dataclass_field(default="", repr=False)


@dataclass(frozen=True, slots=True)
class RegistrationResult:
    """What a registration request did. For the service caller only: the API answers
    every outcome the same way, so it does not reveal which emails have an account."""

    user: User
    outcome: str


@dataclass(frozen=True, slots=True)
class MagicLinkRequestCommand:
    email: str
    ip_address: str | None = None
    user_agent: str = ""
    ttl: timedelta = timedelta(minutes=15)
    purpose: str = MAGIC_LINK_PURPOSE_LOGIN


@dataclass(frozen=True, slots=True)
class MagicLinkIssueResult:
    login_token: EmailLoginToken
    raw_token: str


@dataclass(frozen=True, slots=True)
class MagicLinkConsumeCommand:
    raw_token: str
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class SensitiveActionCodeCommand:
    user: User
    action: SensitiveAction
    ip_address: str | None = None
    user_agent: str = ""
    ttl: timedelta = timedelta(minutes=10)
    # None uses settings.AUTH_SENSITIVE_CODE_MAX_ATTEMPTS (default 3).
    max_attempts: int | None = None
    # 18.5: the details of the operation (platform_core.domain.operation_binding). Required
    # for the operation actions; the code then confirms only this operation.
    operation: Mapping[str, object] | None = None


@dataclass(frozen=True, slots=True)
class SensitiveActionCodeIssueResult:
    code_record: SensitiveActionCode
    raw_code: str


@dataclass(frozen=True, slots=True)
class SensitiveActionCodeConsumeCommand:
    code_id: str
    raw_code: str
    expected_user: User | None = None
    expected_action: SensitiveAction | None = None
    ip_address: str | None = None
    user_agent: str = ""
    # False only checks the code (a wrong code still counts as an attempt) and leaves it
    # usable, for a flow that must check a second factor before using the code up.
    consume: bool = True
    # 18.5: the fingerprint of the operation being confirmed, built by the module that runs it.
    # Required for the operation actions; a right code for other details is spent and refused.
    expected_operation_fingerprint: str | None = None


@dataclass(frozen=True, slots=True)
class PhoneVerificationRequestCommand:
    user: User
    ip_address: str | None = None
    user_agent: str = ""
    ttl: timedelta | None = None
    max_attempts: int | None = None
    # The signed-in owner may correct the number before it is verified.
    phone_number: str | None = None


@dataclass(frozen=True, slots=True)
class PhoneVerificationRequestResult:
    challenge: PhoneVerificationChallenge
    raw_code: str


@dataclass(frozen=True, slots=True)
class PhoneVerificationConfirmCommand:
    user: User
    challenge_id: str
    raw_code: str
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class AdminLoginStartCommand:
    email: str
    password: str
    ip_address: str | None = None
    user_agent: str = ""


@dataclass(frozen=True, slots=True)
class CreateAdminUserCommand:
    actor: User
    email: str
    password: str
    full_name: str


@dataclass(frozen=True, slots=True)
class ChangeAccountAccessCommand:
    actor: User
    user_id: str
    new_status: AccountStatus
    reason_code: AccountAccessReason
    note: str = ""
    evidence_summary: str = ""
    clean_account_confirmed: bool = False


@dataclass(frozen=True, slots=True)
class UpdateMarketingConsentCommand:
    user: User
    marketing_consent: bool


@dataclass(frozen=True, slots=True)
class BootstrapEnvSuperadminResult:
    user: User | None
    action: str
    disabled_user_ids: tuple[str, ...] = ()


class InvalidRegistrationDataError(AccountsAuthError):
    def __init__(self, message: str, *, field: str) -> None:
        super().__init__(message)
        self.field = field


def _record_repeated_registration(
    user: User,
    command: RegisterNaturalPersonCommand,
) -> RegistrationResult:
    """A registration for an address that already has an account.

    Nothing stored changes: an unauthenticated request must not rewrite another
    person's profile (audit A-50). The owner gets an email instead (see
    send_registration_follow_up_email) and can correct an unverified phone number
    after signing in.
    """

    outcome = (
        REGISTRATION_OUTCOME_INCOMPLETE
        if _can_recover_incomplete_registration(user)
        else REGISTRATION_OUTCOME_EXISTING
    )
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action="account.registration_repeated",
            target_type="User",
            target_id=str(user.id),
            metadata={
                "outcome": outcome,
                # Audit S4-1: the keyed hash, never the address.
                "requested_ip_hash": ip_hash(command.ip_address),
                "profile_changed": False,
            },
        )
    )
    return RegistrationResult(user=user, outcome=outcome)


@transaction.atomic
def register_natural_person_lender(command: RegisterNaturalPersonCommand) -> RegistrationResult:
    email = normalize_email(command.email)
    try:
        phone_number = normalize_e164_phone_number(command.phone_number)
    except InvalidPhoneNumberError as exc:
        raise InvalidRegistrationDataError(str(exc), field="phone_number") from exc
    terms_version, terms_hash = _registration_terms_evidence_values(command)
    current_risk_template = _validate_registration_risk_disclosure(command)
    current_terms_of_use_template = _validate_registration_terms_of_use(command)
    # Checked for every request (also for an existing address), so the answer does not
    # reveal which addresses have an account.
    try:
        validate_new_password(command.password, email=email)
    except PasswordPolicyError as exc:
        raise InvalidRegistrationDataError(str(exc), field="password") from exc

    user = User.objects.select_for_update().filter(email=email).first()
    if user is not None:
        return _record_repeated_registration(user, command)
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=email,
                password=command.password,
                password_changed_at=timezone.now(),
                full_name=command.full_name.strip(),
                account_type=AccountType.NATURAL_PERSON_LENDER,
                status=AccountStatus.PENDING_KYC,
                phone_number=phone_number,
                marketing_consent=command.marketing_consent,
            )
    except IntegrityError:
        existing = User.objects.select_for_update().filter(email=email).first()
        if existing is None:
            raise
        return _record_repeated_registration(existing, command)

    terms_acceptance = RegistrationTermsAcceptance.objects.create(
        user=user,
        terms_version=terms_version,
        terms_hash=terms_hash,
        ip_hash=ip_hash(command.ip_address),
        user_agent=command.user_agent,
    )
    _accept_registration_document_terms(
        user=user,
        command=command,
        terms_acceptance=terms_acceptance,
    )
    _accept_registration_terms_of_use(
        user=user,
        command=command,
        terms_acceptance=terms_acceptance,
        current_template=current_terms_of_use_template,
    )
    _accept_registration_risk_disclosure(
        user=user,
        command=command,
        terms_acceptance=terms_acceptance,
        current_template=current_risk_template,
    )
    actor = ActorRef("investor", str(user.id))
    record_audit_event(
        AuditCommand(
            actor=actor,
            action="account.registered",
            target_type="User",
            target_id=str(user.id),
            metadata={
                "account_type": user.account_type,
                "terms_version": terms_version,
                "marketing_consent": command.marketing_consent,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="NaturalPersonLenderRegistered",
            aggregate_type="User",
            aggregate_id=str(user.id),
            payload={"email": user.email, "phone_number_present": bool(user.phone_number)},
            idempotency_key=f"user:{user.id}:registered",
        )
    )
    return RegistrationResult(user=user, outcome=REGISTRATION_OUTCOME_CREATED)


def send_registration_follow_up_email(
    result: RegistrationResult,
    *,
    ip_address: str | None = None,
    user_agent: str = "",
) -> None:
    """Email the address owner after any registration request; never raises.

    New and unfinished accounts get a sign-in link to continue. A finished account
    gets a sign-in link that says the account already exists; a restricted or locked
    one gets the blocked notice; admins and closed accounts get a notice without a
    link. Every email is limited per address (link backoff or once an hour).
    """

    user = result.user
    try:
        if result.outcome == REGISTRATION_OUTCOME_EXISTING or factor_kind(user):
            # 18.5: an account with a second factor signs in with its password only; the
            # email says so and carries no link.
            if user.is_active and user.status in LOGIN_BLOCKED_NOTICE_STATUSES:
                _enqueue_login_blocked_notice(user)
            else:
                _enqueue_existing_account_notice(user)
        elif (
            user.is_active
            and user.account_type in MAGIC_LINK_ACCOUNT_TYPES
            and (user.can_login or user.status in LOGIN_BLOCKED_NOTICE_STATUSES)
        ):
            issue_magic_link(
                MagicLinkRequestCommand(
                    email=user.email,
                    ip_address=ip_address,
                    user_agent=user_agent,
                    purpose=MAGIC_LINK_PURPOSE_LOGIN,
                )
            )
        else:
            _enqueue_existing_account_notice(user)
    except AccountsAuthError:
        return


@transaction.atomic
def stop_marketing_consent_for_email(email: str, *, source: str) -> bool:
    """Q14: an unsubscribe from the public newsletter also stops "News from Banxum" of the
    account with the same (verified) email. Returns True when it changed."""
    normalized = email.strip().lower()
    if not normalized:
        return False
    user = (
        User.objects.select_for_update()
        .filter(email__iexact=normalized, marketing_consent=True)
        .first()
    )
    if user is None:
        return False
    user.marketing_consent = False
    user.save(update_fields=["marketing_consent"])
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(user),
            action="account.marketing_consent_changed",
            target_type="User",
            target_id=str(user.id),
            metadata={"previous_value": True, "new_value": False, "source": source},
        )
    )
    return True


@transaction.atomic
def update_marketing_consent(command: UpdateMarketingConsentCommand) -> User:
    # Lock order (audit S1-1): the account first, then the newsletter subscription.
    user = User.objects.select_for_update().filter(id=command.user.id).first()
    if user is None or not is_lender_actor(user):
        raise AccountsAuthError("Only an active lender can update communication preferences.")
    previous_value = user.marketing_consent
    if previous_value == command.marketing_consent:
        return user
    user.marketing_consent = command.marketing_consent
    user.save(update_fields=["marketing_consent"])
    newsletter_stopped = False
    if not command.marketing_consent:
        # Q14: one preference with the public newsletter of the same verified address.
        newsletter_stopped = bool(
            import_module(
                "backend.apps.communications.newsletter"
            ).unsubscribe_email_from_newsletter(str(user.email))
        )
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(user),
            action="account.marketing_consent_changed",
            target_type="User",
            target_id=str(user.id),
            metadata={
                "previous_value": previous_value,
                "new_value": command.marketing_consent,
                "newsletter_unsubscribed": newsletter_stopped,
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="MarketingConsentChanged",
            aggregate_type="User",
            aggregate_id=str(user.id),
            payload={
                "previous_value": previous_value,
                "new_value": command.marketing_consent,
            },
            idempotency_key=f"user:{user.id}:marketing-consent:{timezone.now().isoformat()}",
        )
    )
    return user


# U33-DEC-31: the interface languages of the investor platform (the public site adds DE/FR).
INTERFACE_LANGUAGES = ("en", "de-CH")


@dataclass(frozen=True, slots=True)
class UpdateDisplayPreferencesCommand:
    user: User
    number_format: str | None = None
    language: str | None = None


@transaction.atomic
def update_display_preferences(command: UpdateDisplayPreferencesCommand) -> User:
    """U33-DEC-31/-32: save the language and number format in the account (all devices, emails,
    reports)."""
    if command.number_format is None and command.language is None:
        raise AccountsAuthError("Choose a language or a number format.")
    if command.number_format is not None and command.number_format not in NUMBER_FORMATS:
        raise AccountsAuthError("Unknown number format.")
    if command.language is not None and command.language not in INTERFACE_LANGUAGES:
        raise AccountsAuthError("Unknown language.")
    user = User.objects.select_for_update().filter(id=command.user.id).first()
    if user is None:
        raise AccountsAuthError("Account does not exist.")
    changes = [
        (field, action, getattr(user, field), value)
        for field, action, value in (
            ("number_format", "account.number_format_changed", command.number_format),
            ("language", "account.language_changed", command.language),
        )
        if value is not None and getattr(user, field) != value
    ]
    if not changes:
        return user
    for field, _action, _previous, value in changes:
        setattr(user, field, value)
    user.save(update_fields=[field for field, *_rest in changes])
    for _field, action, previous, value in changes:
        record_audit_event(
            AuditCommand(
                actor=actor_for_user(user),
                action=action,
                target_type="User",
                target_id=str(user.id),
                metadata={"previous_value": previous, "new_value": value},
            )
        )
    return user


def _support_email() -> str:
    return str(getattr(settings, "SUPPORT_EMAIL", "") or "hq@banxum.com")


def _account_status_word(status: str) -> str:
    return "locked" if status == AccountStatus.LOCKED else "restricted"


@transaction.atomic
def _enqueue_login_blocked_notice(user: User) -> None:
    status_word = _account_status_word(str(user.status))
    brand = settings.PLATFORM_BRAND_NAME
    # One notice per account and hour is enough; repeated requests reuse it.
    hour_bucket = timezone.now().strftime("%Y%m%d%H")
    outbox_message = enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=f"login-blocked-notice:{user.id}:{hour_bucket}",
            topic="email.account_login_blocked",
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "subject": f"Your {brand} account is {status_word}",
                "headline": f"Your {brand} account is {status_word}",
                "notice_label": "Account notice",
                "status_label": "Important",
                "status_tone": "danger",
                "body_text": (
                    f"We received a request to log in to your {brand} account. Your account "
                    f"is currently {status_word}, so we did not send a login link.\n\n"
                    f"Please contact support at {_support_email()} for further details."
                ),
                "template_key": "accounts.login_blocked.v1",
                "metadata": {"account_status": str(user.status)},
            },
        )
    )
    _dispatch_auth_email_after_commit(outbox_message.id)
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(user),
            action="auth.login_blocked_notice_requested",
            target_type="User",
            target_id=str(user.id),
            metadata={"account_status": str(user.status)},
        )
    )


@transaction.atomic
def _enqueue_existing_account_notice(user: User) -> None:
    """Tell the owner that someone tried to register their address again (no link)."""

    brand = settings.PLATFORM_BRAND_NAME
    hour_bucket = timezone.now().strftime("%Y%m%d%H")
    outbox_message = enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=f"account-exists-notice:{user.id}:{hour_bucket}",
            topic="email.account_exists_notice",
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "subject": f"Your {brand} account already exists",
                "headline": f"Your {brand} account already exists",
                "notice_label": "Account notice",
                "status_label": "Information",
                "status_tone": "info",
                "body_text": (
                    f"We received a request to open a new {brand} account with this email "
                    "address. An account with this address already exists, so we did not "
                    "open a new one.\n\n"
                    "To use your account, sign in with your email address and password. If "
                    'you forgot the password, use "Forgot password" on the sign-in page.\n\n'
                    "If you did not make this request, you can ignore this email.\n\n"
                    f"For help, contact support at {_support_email()}."
                ),
                "template_key": "accounts.account_exists.v1",
            },
        )
    )
    _dispatch_auth_email_after_commit(outbox_message.id)
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action="auth.account_exists_notice_requested",
            target_type="User",
            target_id=str(user.id),
        )
    )


def _magic_link_send_history_key(user: User) -> str:
    return f"auth:magic-link-sends:{user.id}"


def _recent_magic_link_sends(user: User) -> list[float]:
    """Wall-clock times of links sent to this account in the last hour."""

    now = time.time()
    history = cache.get(_magic_link_send_history_key(user)) or []
    return [float(sent_at) for sent_at in history if now - float(sent_at) < 60 * 60]


def _remember_magic_link_send(user: User) -> None:
    history = _recent_magic_link_sends(user)
    history.append(time.time())
    cache.set(_magic_link_send_history_key(user), history[-50:], timeout=60 * 60)


def _magic_link_backoff_seconds(*, sent_last_hour: int, ttl: timedelta) -> float:
    """How long an unused link protects the address from another email.

    Doubles with every link sent in the last hour, and always stays at least a minute
    shorter than the link lifetime, so the newest link in the inbox is still valid when
    a new one may be sent.
    """

    base = int(settings.AUTH_MAGIC_LINK_EMAIL_BACKOFF_SECONDS)
    if base <= 0 or sent_last_hour <= 0:
        return 0.0
    cap = min(
        float(settings.AUTH_MAGIC_LINK_EMAIL_MAX_BACKOFF_SECONDS),
        max(ttl.total_seconds() - 60, 0.0),
    )
    return float(min(base * (2 ** min(sent_last_hour - 1, 20)), cap))


def issue_magic_link(command: MagicLinkRequestCommand) -> MagicLinkIssueResult:
    if command.purpose not in MAGIC_LINK_PURPOSES:
        raise AccountsAuthError("Unknown login-link purpose.")
    email = normalize_email(command.email)
    user = User.objects.filter(email=email).first()
    if (
        user is not None
        and user.is_active
        and user.account_type in MAGIC_LINK_ACCOUNT_TYPES
        and user.status in LOGIN_BLOCKED_NOTICE_STATUSES
    ):
        # Tell the owner why no link arrives. The caller still gets the generic error.
        _enqueue_login_blocked_notice(user)
        raise InvalidOrExpiredTokenError("Account cannot receive a login link.")
    result = _issue_magic_link_for_user(command, user)
    if result is None:
        raise MagicLinkSuppressedError("A login link was sent moments ago.")
    return result


@transaction.atomic
def _issue_magic_link_for_user(
    command: MagicLinkRequestCommand,
    user: User | None,
) -> MagicLinkIssueResult | None:
    """Create and queue a login link; ``None`` when the per-address backoff holds it."""
    if (
        user is None
        or not user.can_login
        or user.account_type not in MAGIC_LINK_ACCOUNT_TYPES
        or factor_kind(user)
    ):
        # 18.5: the email link only continues a registration (no second factor yet).
        raise InvalidOrExpiredTokenError("Account cannot receive a login link.")

    # Serialize link issuance per account.
    User.objects.select_for_update().filter(id=user.id).first()
    now = timezone.now()
    usable_links = EmailLoginToken.objects.filter(
        user=user,
        used_at__isnull=True,
        superseded_at__isnull=True,
        expires_at__gt=now,
    )
    recent_sends = _recent_magic_link_sends(user)
    if recent_sends and usable_links.exists():
        backoff = _magic_link_backoff_seconds(sent_last_hour=len(recent_sends), ttl=command.ttl)
        if time.time() - max(recent_sends) < backoff:
            # The newest link in the inbox still works; do not send another email.
            record_audit_event(
                AuditCommand(
                    actor=ActorRef("investor", str(user.id)),
                    action="auth.magic_link_request_suppressed",
                    target_type="User",
                    target_id=str(user.id),
                    metadata={
                        "purpose": command.purpose,
                        "links_sent_last_hour": len(recent_sends),
                    },
                )
            )
            return None

    # Only the newest link logs in (audit SECCODE-15).
    superseded_count = usable_links.update(superseded_at=now)
    raw_token = secrets.token_urlsafe(32)
    token = EmailLoginToken.objects.create(
        user=user,
        email=user.email,
        token_digest=digest_secret(raw_token),
        encrypted_token=encrypt_delivery_secret(raw_token),
        expires_at=now + command.ttl,
        requested_ip_hash=ip_hash(command.ip_address),
        requested_user_agent=command.user_agent,
        purpose=REGISTRATION_LINK_PURPOSE,
    )
    outbox_message = enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=f"magic-link:{token.id}",
            topic="email.magic_link_requested",
            payload={
                "user_id": str(user.id),
                "email": user.email,
                "delivery_secret_type": "email_login_token",
                "delivery_secret_ref": str(token.id),
                "secret_redacted": True,
                "expires_at": token.expires_at.isoformat(),
                "purpose": command.purpose,
            },
        )
    )
    _remember_magic_link_send(user)
    _dispatch_auth_email_after_commit(outbox_message.id)
    record_audit_event(
        AuditCommand(
            actor=ActorRef("investor", str(user.id)),
            action="auth.magic_link_requested",
            target_type="User",
            target_id=str(user.id),
            metadata={"purpose": command.purpose, "superseded_links": superseded_count},
        )
    )
    return MagicLinkIssueResult(login_token=token, raw_token=raw_token)


def consume_magic_link(command: MagicLinkConsumeCommand) -> User:
    failure: AccountsAuthError | None = None
    with transaction.atomic():
        token = (
            EmailLoginToken.objects.select_for_update()
            .filter(token_digest=digest_secret(command.raw_token))
            .first()
        )
        now = timezone.now()
        if (
            token is None
            or token.used_at is not None
            or token.superseded_at is not None
            or token.expires_at <= now
        ):
            _audit_auth_failure(
                action="auth.magic_link_failed",
                user_id=str(token.user_id) if token is not None else "",
                metadata={
                    "reason": (
                        "superseded"
                        if token is not None and token.superseded_at is not None
                        else "invalid_or_expired"
                    )
                },
            )
            failure = InvalidOrExpiredTokenError("Login link is invalid or expired.")
        elif token.purpose != REGISTRATION_LINK_PURPOSE or factor_kind(token.user):
            # 18.5: a link signs in only to continue a registration; an account with a
            # second factor signs in with its password and the factor.
            _audit_auth_failure(
                action="auth.magic_link_failed",
                user_id=str(token.user_id),
                actor=actor_for_user(token.user),
                metadata={"reason": "second_factor_active"},
            )
            failure = InvalidOrExpiredTokenError(
                "This link no longer signs you in. Sign in with your email address and password."
            )
        elif not token.user.can_login or token.user.account_type not in MAGIC_LINK_ACCOUNT_TYPES:
            _audit_auth_failure(
                action="auth.magic_link_failed",
                user_id=str(token.user_id),
                actor=actor_for_user(token.user),
                metadata={"reason": "account_cannot_login"},
            )
            if (
                token.user.is_active
                and token.user.account_type in MAGIC_LINK_ACCOUNT_TYPES
                and token.user.status in LOGIN_BLOCKED_NOTICE_STATUSES
            ):
                # Holding a valid link proves inbox ownership, so the reason can be shown.
                status_word = _account_status_word(str(token.user.status))
                failure = AccountLoginBlockedError(
                    f"Your account is {status_word}. Please contact support at "
                    f"{_support_email()} for further details.",
                    account_status=str(token.user.status),
                )
                # U33-DEC-25: a refused sign-in of a known account is in its history.
                record_sign_in(
                    user=token.user,
                    method=SignInMethod.EMAIL_LINK,
                    result=SignInResult.BLOCKED,
                    user_agent=command.user_agent,
                    ip_address=command.ip_address or "",
                )
            else:
                failure = InvalidOrExpiredTokenError("Account cannot log in.")
        else:
            token.used_at = now
            token.consumed_ip_hash = ip_hash(command.ip_address)
            token.consumed_user_agent = command.user_agent
            token.save(
                update_fields=["used_at", "consumed_ip_hash", "consumed_user_agent", "updated_at"]
            )
            record_audit_event(
                AuditCommand(
                    actor=ActorRef("investor", str(token.user_id)),
                    action="auth.magic_link_consumed",
                    target_type="User",
                    target_id=str(token.user_id),
                )
            )

    if failure is not None:
        raise failure
    assert token is not None
    return token.user


def _check_sensitive_code_volume(user: User, now: datetime, ttl: timedelta) -> None:
    """18.5: at most AUTH_SENSITIVE_CODE_HOURLY_LIMIT / _DAILY_LIMIT codes per account.

    Changed operation details skip the cooldown, so this cap stops a loop of new amounts from
    sending unlimited emails. Real time from expires_at (created_at follows the QA clock).
    The caller holds the account's row lock (audit S4-3).
    """
    codes = SensitiveActionCode.objects.filter(user=user)
    for window, limit in (
        (timedelta(hours=1), settings.AUTH_SENSITIVE_CODE_HOURLY_LIMIT),
        (timedelta(days=1), settings.AUTH_SENSITIVE_CODE_DAILY_LIMIT),
    ):
        if codes.filter(expires_at__gt=now - window + ttl).count() >= limit:
            raise SensitiveActionCodeThrottleError(
                "Too many confirmation codes requested. Try again later."
            )


def issue_sensitive_action_code(
    command: SensitiveActionCodeCommand,
) -> SensitiveActionCodeIssueResult:
    if not command.user.can_login:
        raise InvalidOrExpiredCodeError("Account cannot receive a sensitive-action code.")
    if command.action == SensitiveAction.ADMIN_LOGIN:
        if not is_admin_actor(command.user):
            raise InvalidOrExpiredCodeError("Account cannot receive an admin-login code.")
    elif command.user.account_type not in INVESTOR_SENSITIVE_ACTION_ACCOUNT_TYPES:
        raise InvalidOrExpiredCodeError("Account cannot receive this sensitive-action code.")
    max_attempts = (
        command.max_attempts
        if command.max_attempts is not None
        else int(settings.AUTH_SENSITIVE_CODE_MAX_ATTEMPTS)
    )
    if max_attempts <= 0:
        raise AccountsAuthError("max_attempts must be positive.")
    fingerprint = ""
    summary = ""
    if operation_binding.is_bound_action(command.action):
        if not command.operation:
            raise OperationDetailsError("Send the details of the operation with the code request.")
        try:
            fingerprint = operation_binding.operation_fingerprint(command.action, command.operation)
            summary = operation_binding.operation_summary(command.action, command.operation)
        except operation_binding.OperationBindingError as exc:
            raise OperationDetailsError(str(exc)) from exc
    elif command.operation:
        raise OperationDetailsError("This code is not for an operation.")

    # Audit S4-3: the caps, the cooldown, the supersession of the older code and the new code
    # are one transaction under the account's row lock. Two requests at the same time are
    # served one after the other: the second one sees the first one's code, so the cooldown and
    # the caps hold and only one active code per action is left.
    with transaction.atomic():
        User.objects.select_for_update().filter(pk=command.user.pk).first()
        now = timezone.now()
        _check_sensitive_code_volume(command.user, now, command.ttl)
        cooldown_seconds = settings.AUTH_SENSITIVE_CODE_COOLDOWN_SECONDS
        latest_active = (
            SensitiveActionCode.objects.filter(
                user=command.user,
                action=command.action,
                consumed_at__isnull=True,
                superseded_at__isnull=True,
                expires_at__gt=now,
            )
            .order_by("-created_at")
            .first()
        )
        if latest_active is not None:
            # created_at follows the platform (QA) clock, expires_at real time. Measure the
            # cooldown in real time: after a QA clock advance the QA-time created_at lies in
            # the future, and no new code could be sent until the old one expired.
            elapsed = now - (latest_active.expires_at - command.ttl)
            # 18.5: changed operation details (a new amount, or a price that moved) need a new
            # code at once; the cooldown holds only a repeated request for the same details.
            same_operation = latest_active.operation_fingerprint == fingerprint
            if same_operation and elapsed < timedelta(seconds=cooldown_seconds):
                raise SensitiveActionCodeThrottleError(
                    "Sensitive-action code requested too recently."
                )

            SensitiveActionCode.objects.filter(
                user=command.user,
                action=command.action,
                consumed_at__isnull=True,
                superseded_at__isnull=True,
                expires_at__gt=now,
            ).update(superseded_at=now)

        raw_code = f"{secrets.randbelow(1_000_000):06d}"
        code_record = SensitiveActionCode.objects.create(
            user=command.user,
            action=command.action,
            code_digest=digest_secret(raw_code),
            encrypted_code=encrypt_delivery_secret(raw_code),
            expires_at=now + command.ttl,
            max_attempts=max_attempts,
            requested_ip_hash=ip_hash(command.ip_address),
            requested_user_agent=command.user_agent,
            operation_fingerprint=fingerprint,
            operation_summary=summary[:255],
        )
        outbox_message = enqueue_outbox_message(
            OutboxCommand(
                idempotency_key=f"sensitive-action-code:{code_record.id}",
                topic="email.sensitive_action_code_requested",
                payload={
                    "user_id": str(command.user.id),
                    "email": command.user.email,
                    "action": command.action,
                    "delivery_secret_type": "sensitive_action_code",
                    "delivery_secret_ref": str(code_record.id),
                    "secret_redacted": True,
                    "expires_at": code_record.expires_at.isoformat(),
                },
            )
        )
        _dispatch_auth_email_after_commit(outbox_message.id)
        record_audit_event(
            AuditCommand(
                actor=actor_for_user(command.user),
                action="auth.sensitive_action_code_requested",
                target_type="User",
                target_id=str(command.user.id),
                metadata={"action": command.action, "operation_summary": summary},
            )
        )
    return SensitiveActionCodeIssueResult(code_record=code_record, raw_code=raw_code)


def _comparable_phone_number(value: str) -> str:
    try:
        return normalize_e164_phone_number(value)
    except InvalidPhoneNumberError:
        return value.strip()


def _correct_unverified_phone_number(user: User, raw_phone_number: str) -> None:
    """Let the signed-in owner fix the number before it is verified.

    A repeated registration never changes stored data (audit A-50); this is the path
    for an owner who typed a wrong number: they prove inbox ownership by signing in
    first. Allowed only until the phone is verified and KYC has started.
    """

    try:
        phone_number = normalize_e164_phone_number(raw_phone_number)
    except InvalidPhoneNumberError as exc:
        raise AccountsAuthError(str(exc)) from exc
    if phone_number == _comparable_phone_number(user.phone_number):
        return
    locked = User.objects.select_for_update().get(id=user.id)
    if not _can_recover_incomplete_registration(locked):
        raise AccountsAuthError(
            "The phone number can no longer be changed here. Contact support for help."
        )
    previous_present = bool(locked.phone_number.strip())
    locked.phone_number = phone_number
    locked.save(update_fields=["phone_number"])
    user.phone_number = phone_number
    now = timezone.now()
    PhoneVerificationChallenge.objects.filter(
        user=locked,
        status=PhoneVerificationStatus.PENDING,
        superseded_at__isnull=True,
    ).update(status=PhoneVerificationStatus.SUPERSEDED, superseded_at=now)
    record_audit_event(
        AuditCommand(
            actor=ActorRef("investor", str(locked.id)),
            action="account.unverified_phone_number_changed",
            target_type="User",
            target_id=str(locked.id),
            metadata={"previous_number_present": previous_present},
        )
    )


@transaction.atomic
def request_phone_verification(
    command: PhoneVerificationRequestCommand,
) -> PhoneVerificationRequestResult:
    user = command.user
    if not user.can_login:
        raise InvalidOrExpiredCodeError("Account cannot receive a phone verification code.")
    if user.is_phone_verified:
        raise PhoneAlreadyVerifiedError("Phone number is already verified.")
    if command.phone_number is not None and command.phone_number.strip():
        _correct_unverified_phone_number(user, command.phone_number)
    if not user.phone_number.strip():
        raise AccountsAuthError("Phone number is required.")

    now = timezone.now()
    lock_account_for_sms(user, now=now)
    cooldown_seconds = settings.AUTH_PHONE_VERIFICATION_COOLDOWN_SECONDS
    latest_active = (
        PhoneVerificationChallenge.objects.filter(
            user=user,
            status=PhoneVerificationStatus.PENDING,
            superseded_at__isnull=True,
            expires_at__gt=now,
        )
        .order_by("-created_at")
        .first()
    )
    if latest_active is not None:
        # Real-time cooldown, as for sensitive-action codes (QA clock safe).
        ttl = command.ttl or timedelta(seconds=settings.AUTH_PHONE_VERIFICATION_TTL_SECONDS)
        elapsed = now - (latest_active.expires_at - ttl)
        if elapsed < timedelta(seconds=cooldown_seconds):
            retry_after_seconds = max(
                1,
                int((timedelta(seconds=cooldown_seconds) - elapsed).total_seconds()) + 1,
            )
            raise PhoneVerificationThrottleError(
                "Phone verification requested too recently.",
                retry_after_seconds=retry_after_seconds,
            )

        PhoneVerificationChallenge.objects.filter(
            user=user,
            status=PhoneVerificationStatus.PENDING,
            superseded_at__isnull=True,
            expires_at__gt=now,
        ).update(
            status=PhoneVerificationStatus.SUPERSEDED,
            superseded_at=now,
        )

    ttl = command.ttl or timedelta(seconds=settings.AUTH_PHONE_VERIFICATION_TTL_SECONDS)
    max_attempts = command.max_attempts or settings.AUTH_PHONE_VERIFICATION_MAX_ATTEMPTS
    if max_attempts <= 0:
        raise AccountsAuthError("max_attempts must be positive.")

    provider = str(settings.PHONE_VERIFICATION_PROVIDER).strip().lower()
    if provider in LOCAL_PHONE_VERIFICATION_PROVIDERS:
        raw_code = f"{secrets.randbelow(1_000_000):06d}"
        code_digest = digest_secret(raw_code)
        encrypted_code = encrypt_delivery_secret(raw_code)
    elif provider == TWILIO_VERIFY_PROVIDER:
        raw_code = ""
        code_digest = ""
        encrypted_code = ""
    else:
        raise PhoneVerificationProviderError(
            f"Unsupported phone verification provider '{provider}'."
        )

    challenge = PhoneVerificationChallenge.objects.create(
        user=user,
        phone_number=user.phone_number,
        provider=provider,
        code_digest=code_digest,
        encrypted_code=encrypted_code,
        expires_at=now + ttl,
        max_attempts=max_attempts,
        requested_ip_hash=ip_hash(command.ip_address),
        requested_user_agent=command.user_agent,
    )
    if provider == TWILIO_VERIFY_PROVIDER:
        try:
            provider_result = start_twilio_verify(user.phone_number)
        except PhoneProviderError as exc:
            raise PhoneVerificationProviderError(
                "Phone verification provider is unavailable."
            ) from exc
        challenge.provider_reference = provider_result.provider_reference
        challenge.save(update_fields=["provider_reference", "updated_at"])
    else:
        enqueue_outbox_message(
            OutboxCommand(
                idempotency_key=f"phone-verification:{challenge.id}",
                topic="sms.phone_verification_requested",
                payload={
                    "user_id": str(user.id),
                    "phone_number": user.phone_number,
                    "delivery_secret_type": "phone_verification_code",
                    "delivery_secret_ref": str(challenge.id),
                    "secret_redacted": True,
                    "expires_at": challenge.expires_at.isoformat(),
                },
            )
        )
    record_audit_event(
        AuditCommand(
            actor=ActorRef("investor", str(user.id)),
            action="auth.phone_verification_requested",
            target_type="User",
            target_id=str(user.id),
            metadata={"provider": challenge.provider},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="PhoneVerificationRequested",
            aggregate_type="User",
            aggregate_id=str(user.id),
            payload={"challenge_id": str(challenge.id), "provider": challenge.provider},
            idempotency_key=f"user:{user.id}:phone-verification:{challenge.id}:requested",
        )
    )
    return PhoneVerificationRequestResult(challenge=challenge, raw_code=raw_code)


def confirm_phone_verification(
    command: PhoneVerificationConfirmCommand,
) -> PhoneVerificationChallenge:
    failure: AccountsAuthError | None = None
    with transaction.atomic():
        challenge = (
            PhoneVerificationChallenge.objects.select_for_update()
            .filter(
                id=command.challenge_id,
                user=command.user,
                # A PIN-reset SMS code never verifies a phone number.
                purpose=PhoneVerificationPurpose.PHONE_VERIFICATION,
            )
            .first()
        )
        now = timezone.now()
        if (
            challenge is None
            or challenge.status != PhoneVerificationStatus.PENDING
            or challenge.expires_at <= now
            or challenge.superseded_at is not None
        ):
            if (
                challenge is not None
                and challenge.status == PhoneVerificationStatus.PENDING
                and challenge.expires_at <= now
            ):
                challenge.status = PhoneVerificationStatus.EXPIRED
                challenge.save(update_fields=["status", "updated_at"])
            _audit_auth_failure(
                action="auth.phone_verification_failed",
                user_id=str(command.user.id),
                metadata={"reason": "invalid_expired_or_superseded"},
            )
            failure = InvalidOrExpiredCodeError("Phone verification code is invalid or expired.")
        elif challenge.attempts >= challenge.max_attempts:
            _audit_auth_failure(
                action="auth.phone_verification_failed",
                user_id=str(challenge.user_id),
                metadata={"reason": "too_many_attempts"},
            )
            failure = TooManyCodeAttemptsError("Phone verification attempt limit exceeded.")
        else:
            code_is_valid = False
            provider = str(challenge.provider).strip().lower()
            if provider == TWILIO_VERIFY_PROVIDER:
                try:
                    provider_result = check_twilio_verify(
                        challenge.phone_number,
                        command.raw_code,
                    )
                except PhoneProviderError:
                    failure = PhoneVerificationProviderError(
                        "Phone verification provider is unavailable."
                    )
                else:
                    code_is_valid = provider_result.approved
                    if provider_result.provider_reference and not challenge.provider_reference:
                        challenge.provider_reference = provider_result.provider_reference
            else:
                code_is_valid = secrets.compare_digest(
                    challenge.code_digest,
                    digest_secret(command.raw_code),
                )

            if failure is None and not code_is_valid:
                challenge.attempts += 1
                if challenge.attempts >= challenge.max_attempts:
                    challenge.status = PhoneVerificationStatus.FAILED
                    challenge.save(update_fields=["attempts", "status", "updated_at"])
                    _audit_auth_failure(
                        action="auth.phone_verification_failed",
                        user_id=str(challenge.user_id),
                        metadata={"reason": "too_many_attempts", "provider": provider},
                    )
                    failure = TooManyCodeAttemptsError("Phone verification attempt limit exceeded.")
                else:
                    challenge.save(update_fields=["attempts", "provider_reference", "updated_at"])
                    _audit_auth_failure(
                        action="auth.phone_verification_failed",
                        user_id=str(challenge.user_id),
                        metadata={"reason": "invalid_code", "provider": provider},
                    )
                    failure = InvalidOrExpiredCodeError(
                        "Phone verification code is invalid or expired."
                    )
            elif failure is None:
                challenge.attempts += 1
                challenge.status = PhoneVerificationStatus.VERIFIED
                challenge.verified_at = now
                challenge.confirmed_ip_hash = ip_hash(command.ip_address)
                challenge.confirmed_user_agent = command.user_agent
                challenge.save(
                    update_fields=[
                        "attempts",
                        "provider_reference",
                        "status",
                        "verified_at",
                        "confirmed_ip_hash",
                        "confirmed_user_agent",
                        "updated_at",
                    ]
                )
                challenge.user.phone_verified_at = now
                challenge.user.save(update_fields=["phone_verified_at"])
                record_audit_event(
                    AuditCommand(
                        actor=ActorRef("investor", str(challenge.user_id)),
                        action="auth.phone_verified",
                        target_type="User",
                        target_id=str(challenge.user_id),
                        metadata={"challenge_id": str(challenge.id), "provider": provider},
                    )
                )
                record_domain_event(
                    DomainEventCommand(
                        event_type="PhoneVerified",
                        aggregate_type="User",
                        aggregate_id=str(challenge.user_id),
                        payload={"challenge_id": str(challenge.id), "provider": provider},
                        idempotency_key=f"user:{challenge.user_id}:phone-verification:{challenge.id}:verified",
                    )
                )

    if failure is not None:
        raise failure
    assert challenge is not None
    return challenge


def consume_sensitive_action_code(
    command: SensitiveActionCodeConsumeCommand,
) -> SensitiveActionCode:
    failure: AccountsAuthError | None = None
    with transaction.atomic():
        code_record = (
            SensitiveActionCode.objects.select_for_update().filter(id=command.code_id).first()
        )
        now = timezone.now()
        if (
            code_record is None
            or code_record.consumed_at is not None
            or code_record.expires_at <= now
            or code_record.superseded_at is not None
        ):
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(code_record.user_id) if code_record is not None else "",
                actor=actor_for_user(code_record.user) if code_record is not None else None,
                metadata={"reason": "invalid_expired_or_superseded"},
            )
            failure = InvalidOrExpiredCodeError("Sensitive-action code is invalid or expired.")
        elif command.expected_user is not None and code_record.user_id != command.expected_user.id:
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(command.expected_user.id),
                actor=actor_for_user(command.expected_user),
                metadata={"reason": "user_mismatch"},
            )
            failure = InvalidOrExpiredCodeError("Sensitive-action code is invalid or expired.")
        elif command.expected_action is not None and code_record.action != command.expected_action:
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(code_record.user_id),
                actor=actor_for_user(code_record.user),
                metadata={"reason": "action_mismatch"},
            )
            failure = InvalidOrExpiredCodeError("Sensitive-action code is invalid or expired.")
        elif not code_record.user.can_login:
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(code_record.user_id),
                actor=actor_for_user(code_record.user),
                metadata={"action": code_record.action, "reason": "account_cannot_login"},
            )
            failure = InvalidOrExpiredCodeError("Sensitive-action code is invalid or expired.")
        elif code_record.attempts >= code_record.max_attempts:
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(code_record.user_id),
                actor=actor_for_user(code_record.user),
                metadata={"action": code_record.action, "reason": "too_many_attempts"},
            )
            failure = TooManyCodeAttemptsError("Sensitive-action code attempt limit exceeded.")
        elif not secrets.compare_digest(code_record.code_digest, digest_secret(command.raw_code)):
            code_record.attempts += 1
            code_record.save(update_fields=["attempts", "updated_at"])
            if code_record.attempts >= code_record.max_attempts:
                _audit_auth_failure(
                    action="auth.sensitive_action_code_failed",
                    user_id=str(code_record.user_id),
                    actor=actor_for_user(code_record.user),
                    metadata={"action": code_record.action, "reason": "too_many_attempts"},
                )
                failure = TooManyCodeAttemptsError("Sensitive-action code attempt limit exceeded.")
            else:
                _audit_auth_failure(
                    action="auth.sensitive_action_code_failed",
                    user_id=str(code_record.user_id),
                    actor=actor_for_user(code_record.user),
                    metadata={"action": code_record.action, "reason": "invalid_code"},
                )
                failure = InvalidOrExpiredCodeError("Sensitive-action code is invalid or expired.")
        elif operation_binding.is_bound_action(code_record.action) and not (
            command.expected_operation_fingerprint
            and code_record.operation_fingerprint
            and secrets.compare_digest(
                code_record.operation_fingerprint, command.expected_operation_fingerprint
            )
        ):
            # The right code for other operation details: spend it, so it cannot be tried again.
            code_record.attempts += 1
            code_record.superseded_at = now
            code_record.save(update_fields=["attempts", "superseded_at", "updated_at"])
            _audit_auth_failure(
                action="auth.sensitive_action_code_failed",
                user_id=str(code_record.user_id),
                actor=actor_for_user(code_record.user),
                metadata={"action": code_record.action, "reason": "operation_mismatch"},
            )
            failure = OperationMismatchError(
                "This email code was sent for other operation details. Ask for a new code "
                "and check the details in the email."
            )
        elif failure is None and command.consume:
            code_record.attempts += 1
            code_record.consumed_at = now
            code_record.consumed_ip_hash = ip_hash(command.ip_address)
            code_record.consumed_user_agent = command.user_agent
            code_record.save(
                update_fields=[
                    "attempts",
                    "consumed_at",
                    "consumed_ip_hash",
                    "consumed_user_agent",
                    "updated_at",
                ]
            )
            record_audit_event(
                AuditCommand(
                    actor=actor_for_user(code_record.user),
                    action="auth.sensitive_action_code_consumed",
                    target_type="User",
                    target_id=str(code_record.user_id),
                    metadata={"action": code_record.action},
                )
            )

    if failure is not None:
        raise failure
    assert code_record is not None
    return code_record


@transaction.atomic
def bootstrap_env_superadmin() -> BootstrapEnvSuperadminResult:
    enabled = settings.GARANTA_SUPERADMIN_ENABLED
    raw_email = (settings.GARANTA_SUPERADMIN_EMAIL or "").strip()
    password_hash = (settings.GARANTA_SUPERADMIN_PASSWORD_HASH or "").strip()

    if not enabled:
        env_managed_users = list(
            User.objects.select_for_update().filter(is_env_managed_superadmin=True)
        )
        disabled_ids: list[str] = []
        for env_user in env_managed_users:
            if env_user.is_active or env_user.status != AccountStatus.LOCKED:
                env_user.is_active = False
                env_user.status = AccountStatus.LOCKED
                env_user.save(update_fields=["is_active", "status"])
                disabled_ids.append(str(env_user.id))
                record_audit_event(
                    AuditCommand(
                        actor=ActorRef.system(),
                        action="admin.env_superadmin_disabled",
                        target_type="User",
                        target_id=str(env_user.id),
                    )
                )
        return BootstrapEnvSuperadminResult(
            user=None,
            action="disabled",
            disabled_user_ids=tuple(disabled_ids),
        )

    if not raw_email or not password_hash:
        raise SuperadminBootstrapError(
            "GARANTA_SUPERADMIN_EMAIL and GARANTA_SUPERADMIN_PASSWORD_HASH are required."
        )
    email = normalize_email(raw_email)
    try:
        identify_hasher(password_hash)
    except ValueError as exc:
        raise SuperadminBootstrapError(
            "GARANTA_SUPERADMIN_PASSWORD_HASH is not a valid Django password hash."
        ) from exc

    conflicting_user = (
        User.objects.select_for_update()
        .filter(email=email, is_env_managed_superadmin=False)
        .exclude(account_type=AccountType.SUPERADMIN)
        .first()
    )
    if conflicting_user is not None:
        raise SuperadminBootstrapError(
            "Configured superadmin email already belongs to another account."
        )

    disabled_ids = []
    for old_user in (
        User.objects.select_for_update().filter(is_env_managed_superadmin=True).exclude(email=email)
    ):
        old_user.is_active = False
        old_user.status = AccountStatus.LOCKED
        old_user.save(update_fields=["is_active", "status"])
        disabled_ids.append(str(old_user.id))
        record_audit_event(
            AuditCommand(
                actor=ActorRef.system(),
                action="admin.env_superadmin_disabled",
                target_type="User",
                target_id=str(old_user.id),
                metadata={"reason": "env_email_changed"},
            )
        )

    user = User.objects.select_for_update().filter(email=email).first()
    action = "updated"
    if user is None:
        user = User(email=email, date_joined=timezone.now())
        action = "created"

    user.full_name = (settings.GARANTA_SUPERADMIN_FULL_NAME or "Env Superadmin").strip()
    user.password = password_hash
    user.account_type = AccountType.SUPERADMIN
    user.status = AccountStatus.ACTIVE
    user.is_staff = True
    user.is_superuser = True
    user.is_active = True
    user.is_env_managed_superadmin = True
    user.save()
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action="admin.env_superadmin_bootstrapped",
            target_type="User",
            target_id=str(user.id),
            metadata={"result": action},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="EnvSuperadminBootstrapped",
            aggregate_type="User",
            aggregate_id=str(user.id),
            payload={"email": user.email, "result": action},
            idempotency_key=f"user:{user.id}:env-superadmin:{action}",
        )
    )
    return BootstrapEnvSuperadminResult(
        user=user,
        action=action,
        disabled_user_ids=tuple(disabled_ids),
    )


@transaction.atomic
def create_admin_user(command: CreateAdminUserCommand) -> User:
    if not is_superadmin_actor(command.actor):
        raise AdminAuthorizationError("Only an active superadmin can create admin users.")
    email = normalize_email(command.email)
    if User.objects.filter(email=email).exists():
        raise DuplicateEmailError("An account already exists for this email.")

    user = User(
        email=email,
        full_name=command.full_name.strip(),
        account_type=AccountType.ADMIN,
        status=AccountStatus.ACTIVE,
        is_staff=True,
        is_superuser=False,
        is_active=True,
    )
    # Audit S4-5: the one password policy (length, common list, breach check), as for investors.
    try:
        validate_new_password(command.password, email=email)
    except PasswordPolicyError as exc:
        raise InvalidPasswordError(str(exc)) from exc
    user.set_password(command.password)
    user.password_changed_at = timezone.now()
    user.save()
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(command.actor),
            action="admin.user_created",
            target_type="User",
            target_id=str(user.id),
            metadata={"email": user.email, "account_type": user.account_type},
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="AdminUserCreated",
            aggregate_type="User",
            aggregate_id=str(user.id),
            payload={"email": user.email},
            idempotency_key=f"user:{user.id}:admin-created",
        )
    )
    return user


def _account_closure_blockers(user: User) -> list[str]:
    """Return live obligations that make an account unsafe to close."""

    user_id = user.id
    blockers: list[str] = []
    balance_lot_model = apps.get_model("ledger", "InvestorBalanceLot")
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    order_model = apps.get_model("marketplace_primary", "PrimaryInvestmentOrder")
    withdrawal_model = apps.get_model("ledger", "InvestorWithdrawalRequest")
    listing_model = apps.get_model("secondary_market", "SecondaryMarketListing")
    kyc_case_model = apps.get_model("kyc_compliance", "KycVerificationCase")
    task_model = apps.get_model("admin_ops", "AdminTask")

    if balance_lot_model.objects.filter(
        investor_user_id=user_id,
        available_amount_minor__gt=0,
    ).exists():
        blockers.append("non-zero cash balance")
    if holding_model.objects.filter(
        investor_user_id=user_id,
        current_principal_minor__gt=0,
    ).exists():
        blockers.append("active loan holdings")
    if order_model.objects.filter(
        investor_user_id=user_id,
        status__in=["pending", "balance_allocated", "partially_allocated"],
    ).exists():
        blockers.append("open primary-market orders")
    if withdrawal_model.objects.filter(
        investor_user_id=user_id,
        status="requested",
    ).exists():
        blockers.append("pending withdrawals")
    if listing_model.objects.filter(
        seller_user_id=user_id,
        status__in=["active", "approval_requested"],
    ).exists():
        blockers.append("open secondary-market listings")
    if kyc_case_model.objects.filter(
        user_id=user_id,
        status__in=[
            "manual_review",
            "high_risk",
            "sanctions_hit",
            "pep_hit",
            "adverse_media_hit",
        ],
    ).exists():
        blockers.append("unresolved compliance review")
    if task_model.objects.filter(
        related_object_type="User",
        related_object_id=str(user_id),
        status__in=["open", "in_progress", "waiting"],
    ).exists():
        blockers.append("open admin tasks")
    return blockers


@transaction.atomic
def change_account_access(command: ChangeAccountAccessCommand) -> AccountAccessEvent:
    if not is_admin_actor(command.actor):
        raise AdminAuthorizationError("Only an active admin can change account access.")

    target_user = User.objects.select_for_update().filter(id=command.user_id).first()
    if target_user is None:
        raise AccountAccessControlError("Target account does not exist.")
    if target_user.is_env_managed_superadmin:
        raise AccountAccessControlError(
            "Environment-managed superadmin access is controlled by deployment config."
        )
    if is_admin_account(target_user) and not is_superadmin_account(command.actor):
        raise AdminAuthorizationError("Only a superadmin can change admin account access.")
    if target_user.status == AccountStatus.CLOSED and command.new_status != AccountStatus.CLOSED:
        raise AccountAccessControlError("Closed accounts cannot be reactivated in v1.")
    if command.new_status == AccountStatus.PENDING_KYC:
        raise AccountAccessControlError("Account access controls cannot set pending KYC.")
    if command.new_status == AccountStatus.CLOSED:
        if not command.clean_account_confirmed:
            raise AccountAccessControlError("Account closure requires clean-account confirmation.")
        blockers = _account_closure_blockers(target_user)
        if blockers:
            raise AccountAccessControlError(
                "Account cannot be closed while it has: " + ", ".join(blockers) + "."
            )
    if command.new_status == target_user.status:
        raise AccountAccessControlError("Account already has the requested status.")
    if not command.note.strip() and not command.evidence_summary.strip():
        raise AccountAccessControlError("A note or evidence summary is required.")

    previous_status = target_user.status
    previous_is_active = target_user.is_active
    target_user.status = command.new_status
    target_user.is_active = command.new_status != AccountStatus.CLOSED
    target_user.save(update_fields=["status", "is_active"])

    event = AccountAccessEvent.objects.create(
        user=target_user,
        actor_user_id=command.actor.id,
        actor_account_type=command.actor.account_type,
        previous_status=previous_status,
        new_status=command.new_status,
        previous_is_active=previous_is_active,
        new_is_active=target_user.is_active,
        reason_code=command.reason_code,
        note=command.note.strip(),
        evidence_summary=command.evidence_summary.strip(),
        clean_account_confirmed=command.clean_account_confirmed,
        changed_at=timezone.now(),
    )
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(command.actor),
            action="account.access_changed",
            target_type="User",
            target_id=str(target_user.id),
            metadata={
                "previous_status": previous_status,
                "new_status": command.new_status,
                "reason_code": command.reason_code,
                "event_id": str(event.id),
            },
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="AccountAccessChanged",
            aggregate_type="User",
            aggregate_id=str(target_user.id),
            payload={
                "previous_status": previous_status,
                "new_status": command.new_status,
                "reason_code": command.reason_code,
                "event_id": str(event.id),
            },
            idempotency_key=f"user:{target_user.id}:access-event:{event.id}",
        )
    )
    return cast(AccountAccessEvent, event)


def _spend_password_hash_time(password: str) -> None:
    """Run the password hasher once, like a real password check.

    Without it an unknown or non-admin email answers in milliseconds and an admin
    email in about 0.4 s, which reveals the admin addresses (audit A-57).
    """

    make_password(password)


def check_admin_credentials(command: AdminLoginStartCommand) -> User:
    """18.5: the first admin sign-in step (password). The second is the authenticator app
    (accounts_auth.two_factor). Wrong data gets one generic error."""
    email = normalize_email(command.email)
    user = User.objects.filter(email=email).first()
    if user is not None and is_admin_actor(user) and user.has_usable_password():
        password_ok = user.check_password(command.password)
    else:
        _spend_password_hash_time(command.password)
        password_ok = False
    if user is not None and is_admin_actor(user) and not password_ok:
        # U33-DEC-25: a wrong password of a known admin account is in its sign-in history.
        record_sign_in(
            user=user,
            method=SignInMethod.ADMIN_PASSWORD_APP,
            result=SignInResult.FAILED,
            user_agent=command.user_agent,
            ip_address=command.ip_address or "",
        )
    if user is None or not password_ok or not user.can_login:
        _audit_auth_failure(
            action="auth.admin_login_failed",
            user_id=str(user.id) if user is not None else "",
            actor=actor_for_user(user) if user is not None else None,
            metadata={"reason": "invalid_credentials_or_account"},
        )
        raise AdminLoginInvalidCredentialsError("Admin credentials are invalid.")
    record_audit_event(
        AuditCommand(
            actor=actor_for_user(user),
            action="auth.admin_login_password_accepted",
            target_type="User",
            target_id=str(user.id),
        )
    )
    return user


def issue_admin_enrollment_code(
    user: User, *, ip_address: str | None, user_agent: str
) -> SensitiveActionCode:
    """The email code an admin needs once, to set up the authenticator app."""
    return issue_sensitive_action_code(
        SensitiveActionCodeCommand(
            user=user,
            action=SensitiveAction.ADMIN_LOGIN,
            ip_address=ip_address,
            user_agent=user_agent,
        )
    ).code_record


def delivery_secret_for_magic_link(token: EmailLoginToken) -> str:
    return decrypt_delivery_secret(token.encrypted_token)


def delivery_secret_for_sensitive_action_code(code_record: SensitiveActionCode) -> str:
    return decrypt_delivery_secret(code_record.encrypted_code)


SECURITY_LINK_SECRET_TYPES = frozenset(
    {"password_reset_link", "assisted_recovery_link", "assisted_recovery_dispute_link"}
)


def delivery_secret_for_security_link(secret_type: str, ref: str) -> str:
    """18.5: the single-use token of a security email link, for the email provider only."""
    if secret_type in {"password_reset_link", "assisted_recovery_link"}:
        purpose = "password_reset" if secret_type == "password_reset_link" else "assisted_recovery"
        token = PasswordResetToken.objects.filter(
            id=ref,
            purpose=purpose,
            used_at__isnull=True,
            superseded_at__isnull=True,
            expires_at__gt=timezone.now(),
        ).first()
        if token is None:
            return ""
        return decrypt_delivery_secret(token.encrypted_token)
    if secret_type == "assisted_recovery_dispute_link":
        case = AssistedRecoveryCase.objects.get(id=ref)
        return decrypt_delivery_secret(case.encrypted_dispute_token)
    raise AccountsAuthError("Unknown security link.")


def delivery_secret_for_phone_verification(challenge: PhoneVerificationChallenge) -> str:
    if not challenge.encrypted_code:
        return ""
    return decrypt_delivery_secret(challenge.encrypted_code)

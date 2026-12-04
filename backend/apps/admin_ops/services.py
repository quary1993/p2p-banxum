from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from importlib import import_module
from typing import Any, cast
from uuid import UUID

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Model, Sum

from backend.apps.admin_ops.models import (
    TERMINAL_ADMIN_TASK_STATUSES,
    AdminTask,
    AdminTaskEvent,
    AdminTaskEventType,
    AdminTaskPriority,
    AdminTaskStatus,
    AdminTaskType,
)
from backend.apps.platform_core.domain.access import actor_ref_for_user, is_admin_actor
from backend.apps.platform_core.domain.actors import ActorRef
from backend.apps.platform_core.domain.money import format_amount_minor
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.balance_schedule import BalanceScheduler
from backend.apps.platform_core.services.events import (
    DomainEventCommand,
    OutboxCommand,
    enqueue_outbox_message,
    record_domain_event,
)


class AdminOpsError(ValueError):
    pass


class AdminTaskAuthorizationError(AdminOpsError):
    pass


class AdminTaskValidationError(AdminOpsError):
    pass


KYC_ADMIN_REVIEW_STATUSES = frozenset(
    {
        "declined",
        "manual_review",
        "high_risk",
        "sanctions_hit",
        "pep_hit",
        "adverse_media_hit",
        "reverification_required",
    }
)
LOAN_FUNDING_STATUSES = frozenset({"published", "funding_close_failed"})
LOAN_SERVICING_STATUSES = frozenset({"active", "late"})
LOAN_RISK_STATUSES = frozenset({"late", "defaulted", "written_off"})
BANK_OPERATION_EXCEPTION_STATUSES = frozenset({"pending_review", "unmatched"})
WITHDRAWAL_REQUESTED_STATUS = "requested"
BALANCE_AVAILABLE_STATUS = "available"
BALANCE_FROZEN_STATUS = "frozen"
BALANCE_PENALTY_MODE_STATUS = "penalty_mode"
SECONDARY_APPROVAL_REQUESTED_STATUS = "approval_requested"
OUTBOX_DEAD_LETTER_STATUS = "dead_letter"
# 18.10: the task of a necessary declaration review (kyc_compliance.ComplianceReview).
COMPLIANCE_REVIEW_RELATED_OBJECT_TYPE = "ComplianceReview"
FINANCE_ADMIN_TASK_TYPES = frozenset(
    {
        AdminTaskType.PAYMENT_RECONCILIATION,
        AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION,
        AdminTaskType.FX_SETTLEMENT,
        AdminTaskType.ORIGINATOR_SETTLEMENT,
    }
)


def _actor_account_type(actor: Model) -> str:
    return str(getattr(actor, "account_type", ""))


def _require_admin_actor(actor: Model) -> None:
    if not is_admin_actor(actor):
        raise AdminTaskAuthorizationError("Only an active admin can manage admin tasks.")


def _actor_for_admin(actor: Model) -> ActorRef:
    return actor_ref_for_user(actor)


def _task_type(value: str) -> AdminTaskType:
    try:
        return AdminTaskType(value)
    except ValueError as exc:
        raise AdminTaskValidationError(f"Invalid value: {value}") from exc


def _priority(value: str) -> AdminTaskPriority:
    try:
        return AdminTaskPriority(value)
    except ValueError as exc:
        raise AdminTaskValidationError(f"Invalid value: {value}") from exc


def _status(value: str) -> AdminTaskStatus:
    try:
        return AdminTaskStatus(value)
    except ValueError as exc:
        raise AdminTaskValidationError(f"Invalid value: {value}") from exc


def _clean_required(value: str, label: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise AdminTaskValidationError(f"{label} is required.")
    return cleaned


def _resolve_assignable_admin(admin_id: str | None) -> Model | None:
    if not admin_id:
        return None
    user_model = get_user_model()
    admin = cast(Model | None, user_model.objects.filter(id=admin_id).first())
    if admin is None or not is_admin_actor(admin):
        raise AdminTaskValidationError("Assigned user must be an active admin.")
    return admin


def admin_display_name(user: object | None) -> str:
    """The name of an admin in a task (assignee, history): the full name, else the email."""
    if user is None:
        return ""
    return str(getattr(user, "full_name", "") or getattr(user, "email", "") or "").strip()


def admin_display_names(user_ids: Iterable[object]) -> dict[str, str]:
    """The names of the users of a task history, found in one query."""
    ids = {str(user_id) for user_id in user_ids if user_id}
    if not ids:
        return {}
    return {
        str(user.pk): admin_display_name(user)
        for user in get_user_model().objects.filter(pk__in=ids)
    }


def _record_task_event(
    *,
    task: AdminTask,
    actor: Model,
    event_type: AdminTaskEventType,
    previous_status: str = "",
    new_status: str = "",
    note: str = "",
    metadata: dict[str, Any] | None = None,
) -> AdminTaskEvent:
    return cast(
        AdminTaskEvent,
        AdminTaskEvent.objects.create(
            task=task,
            event_type=event_type,
            actor_user_id=actor.pk,
            actor_account_type=_actor_account_type(actor),
            previous_status=previous_status,
            new_status=new_status,
            note=note.strip(),
            metadata=metadata or {},
        ),
    )


def _model(app_label: str, model_name: str) -> Any:
    return apps.get_model(app_label, model_name)


def _documents_services() -> Any:
    return import_module("backend.apps.documents.services")


def _servicing_services() -> Any:
    return import_module("backend.apps.servicing.services")


def _currency_code(instance: Any) -> str:
    currency = getattr(instance, "currency", None)
    code = getattr(currency, "code", None)
    if code:
        return str(code)
    currency_id = getattr(instance, "currency_id", "")
    return str(currency_id)


def _sum_minor(queryset: Any, field: str) -> int:
    aggregate = queryset.aggregate(total=Sum(field))
    return int(aggregate["total"] or 0)


def _queue_item(
    *,
    kind: str,
    item_id: str,
    title: str,
    status: str = "",
    priority: str = "",
    due_at: datetime | None = None,
    due_date: date | None = None,
    currency: str = "",
    amount_minor: int | None = None,
    object_type: str = "",
    object_id: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "kind": kind,
        "id": item_id,
        "title": title,
        "status": status,
        "priority": priority,
        "due_at": due_at,
        "due_date": due_date,
        "currency": currency,
        "amount_minor": amount_minor,
        "object_type": object_type,
        "object_id": object_id,
        "metadata": metadata or {},
    }


def _currency_summary_defaults(currency_code: str) -> dict[str, Any]:
    return {
        "currency": currency_code,
        "available_balance_minor": 0,
        "investable_available_minor": 0,
        "withdraw_only_available_minor": 0,
        "overdue_available_minor": 0,
        "frozen_available_minor": 0,
        "penalty_mode_available_minor": 0,
        "pending_withdrawal_minor": 0,
        "forced_withdrawal_minor": 0,
        "pending_bank_operation_minor": 0,
        "fx_unsettled_sold_minor": 0,
        "fx_unsettled_bought_minor": 0,
        "fx_unsettled_fee_minor": 0,
    }


def _currency_summary(
    summaries: dict[str, dict[str, Any]],
    currency_code: str,
) -> dict[str, Any]:
    if currency_code not in summaries:
        summaries[currency_code] = _currency_summary_defaults(currency_code)
    return summaries[currency_code]


def _reconciliation_break_signals(snapshot: Any) -> list[str]:
    signals: list[str] = []
    if int(getattr(snapshot, "reconciliation_difference_minor", 0)) != 0:
        signals.append("reconciliation_difference")
    metadata = cast(dict[str, Any], getattr(snapshot, "metadata", {}) or {})
    if metadata.get("account_sign_anomalies"):
        signals.append("account_sign_anomalies")
    if metadata.get("investor_balance_integrity_breaks"):
        signals.append("investor_balance_integrity_breaks")
    return signals


def _reconciliation_break_task_priority(signals: list[str]) -> AdminTaskPriority:
    if "investor_balance_integrity_breaks" in signals or "account_sign_anomalies" in signals:
        return AdminTaskPriority.URGENT
    return AdminTaskPriority.HIGH


def _reconciliation_break_task_title(snapshot: Any, signals: list[str]) -> str:
    signal_label = ", ".join(signal.replace("_", " ") for signal in signals)
    return (
        f"Reconciliation exception {getattr(snapshot, 'currency_id', '')} "
        f"{getattr(snapshot, 'as_of_date', '')}: {signal_label}"
    )


def _reconciliation_break_task_notes(snapshot: Any, signals: list[str]) -> str:
    metadata = cast(dict[str, Any], getattr(snapshot, "metadata", {}) or {})
    account_anomalies = metadata.get("account_sign_anomalies") or []
    investor_breaks = metadata.get("investor_balance_integrity_breaks") or []
    return "\n".join(
        [
            "Auto-created from a reconciliation snapshot integrity signal.",
            f"Snapshot ID: {snapshot.pk}",
            f"Currency: {getattr(snapshot, 'currency_id', '')}",
            f"As-of date: {getattr(snapshot, 'as_of_date', '')}",
            f"Signals: {', '.join(signals)}",
            (
                "Reconciliation difference minor: "
                f"{int(getattr(snapshot, 'reconciliation_difference_minor', 0))}"
            ),
            f"Bank stated balance minor: {int(getattr(snapshot, 'bank_stated_balance_minor', 0))}",
            (
                "Investor balance liability minor: "
                f"{int(getattr(snapshot, 'investor_balance_liability_minor', 0))}"
            ),
            (
                "Bank-to-collection-cash difference minor: "
                f"{int(metadata.get('bank_to_collection_cash_difference_minor') or 0)}"
            ),
            f"Account sign anomalies: {len(account_anomalies)}",
            f"Investor balance integrity breaks: {len(investor_breaks)}",
            (
                "Resolve this task only after finance/admin confirms the break is "
                "corrected, explained, or accepted as operational evidence."
            ),
        ]
    )


def _existing_reconciliation_break_task(snapshot: Any) -> AdminTask | None:
    return (
        AdminTask.objects.filter(
            task_type=AdminTaskType.PAYMENT_RECONCILIATION,
            related_object_type="ReconciliationSnapshot",
            related_object_id=str(snapshot.pk),
        )
        .order_by("-created_at", "-id")
        .first()
    )


@dataclass(frozen=True, slots=True)
class GetAdminDashboardCommand:
    actor: Model
    as_of: datetime | None = None
    due_window_days: int = 7
    queue_limit: int = 10


@dataclass(frozen=True, slots=True)
class SyncReconciliationBreakTasksCommand:
    actor: Model
    limit: int = 100


@dataclass(frozen=True, slots=True)
class ListAdminUserDocumentsCommand:
    actor: Model
    user_id: str


@dataclass(frozen=True, slots=True)
class RenderAdminUserDocumentCommand:
    actor: Model
    user_id: str
    acceptance_id: str
    output_format: str = "pdf"


@dataclass(frozen=True, slots=True)
class CreateAdminTaskCommand:
    actor: Model
    task_type: str
    title: str
    priority: str = AdminTaskPriority.NORMAL
    assigned_admin_id: str | None = None
    due_at: datetime | None = None
    notes: str = ""
    related_object_type: str = ""
    related_object_id: str = ""
    # Audit step 7 (D3): a platform rule raises the task because of a user's own action (an
    # investor's declaration). The user is recorded as the origin; it cannot manage tasks.
    raised_by_platform: bool = False


@dataclass(frozen=True, slots=True)
class UpdateAdminTaskCommand:
    actor: Model
    task_id: str
    task_type: str | None = None
    title: str | None = None
    priority: str | None = None
    status: str | None = None
    assigned_admin_id: str | None = None
    clear_assigned_admin: bool = False
    due_at: datetime | None = None
    clear_due_at: bool = False
    notes: str | None = None
    completion_note: str | None = None
    # Set only by ensure_related_admin_task: the platform opens its own task again for an
    # account that is not an admin (an investor whose new declaration joins an open review).
    # The API never sets it.
    by_platform: bool = False


@dataclass(frozen=True, slots=True)
class EnsurePayoutInstructionVerificationTaskCommand:
    requested_by: Model
    instruction_id: str
    investor_user_id: str
    investor_label: str
    currency: str
    destination_iban: str
    destination_account_name: str


@dataclass(frozen=True, slots=True)
class OpenAccountClosureRequestTaskCommand:
    """U33-DEC-28: an investor asked the team to close their account."""

    requested_by: Model
    support_request_id: str
    reference: str
    investor_user_id: str
    investor_label: str
    message: str = ""


@dataclass(frozen=True, slots=True)
class EnsureLoanFundingCloseFailureTaskCommand:
    actor: Model
    loan_id: str
    loan_title: str
    currency: str
    committed_principal_minor: int
    target_principal_minor: int
    minimum_subscription_bps: int
    failure_reason: str
    failure_event_id: str


@dataclass(frozen=True, slots=True)
class EnsurePausedSubscriptionRoundTaskCommand:
    actor: Model
    loan_id: str
    loan_title: str
    currency: str
    reserved_principal_minor: int
    funding_deadline: date | None
    hold_reason: str


@dataclass(frozen=True, slots=True)
class EnsureLoanDefaultReviewTaskCommand:
    actor: Model
    loan_id: str
    loan_title: str
    product_type: str
    currency: str
    as_of_date: date
    days_past_due: int
    outstanding_minor: int
    triggering_due_date: date | None = None
    # 18.6: the oldest unpaid installment is late by the Default days. Default is no longer
    # automatic: the task asks the admin to decide whether to declare it.
    default_possible: bool = False


@dataclass(frozen=True, slots=True)
class EnsureOriginatorActivationTaskCommand:
    requested_by: Model
    loan_id: str
    loan_title: str
    originator_name: str
    currency: str
    subscribed_principal_minor: int
    funding_round_close_id: str
    entitlement_start_date: date


@dataclass(frozen=True, slots=True)
class EscalateOriginatorActivationTaskResult:
    task: AdminTask
    changed: bool


def _document_subject_user(user_id: str) -> Model:
    user = get_user_model().objects.filter(id=user_id).first()
    if user is None:
        raise AdminTaskValidationError("User was not found.")
    return cast(Model, user)


def list_admin_user_support_requests(*, actor: Model, user_id: str) -> list[dict[str, Any]]:
    """U33-DEC-28/35: the investor's portal Help messages and closure requests (admin)."""
    _require_admin_actor(actor)
    subject = _document_subject_user(user_id)
    support = import_module("backend.apps.communications.support_requests")
    return list(support.admin_support_requests(investor_user_id=str(subject.pk)))


def closure_request_investor_ids(request_ids: list[str]) -> dict[str, str]:
    """Closure request (support request) id -> investor user id, for task links."""
    if not request_ids:
        return {}
    support = import_module("backend.apps.communications.support_requests")
    return dict(support.support_request_investor_ids(request_ids))


def _uuid_text(value: Any) -> str:
    try:
        return str(UUID(str(value)))
    except (TypeError, ValueError):
        return ""


def task_subject_user_ids(tasks: Iterable[AdminTask]) -> dict[str, str]:
    """Task id -> the account a task is about, when its related object names one.

    The task screen uses it to start with that account selected (the investor's compliance
    file, account access, help messages). One query per related object type, not per task.
    """
    # Related object type -> where the account id of that object is (app, model, field).
    sources: dict[str, tuple[str, str, str]] = {
        COMPLIANCE_REVIEW_RELATED_OBJECT_TYPE: ("kyc_compliance", "ComplianceReview", "user_id"),
        KYC_REVIEW_RELATED_OBJECT_TYPE: ("kyc_compliance", "KycVerificationCase", "user_id"),
        "InvestorPayoutInstruction": ("ledger", "InvestorPayoutInstruction", "investor_user_id"),
        "BalanceReturnFailure": ("ledger", "BalanceReturnFailure", "investor_user_id"),
        "InvestorWithdrawalRequest": ("ledger", "InvestorWithdrawalRequest", "investor_user_id"),
        "ForcedReturnNotMade": ("ledger", "InvestorWithdrawalRequest", "investor_user_id"),
        "BalanceLotReturnDeadline": ("ledger", "InvestorBalanceLot", "investor_user_id"),
    }
    subject_ids: dict[str, str] = {}
    by_type: dict[str, dict[str, list[str]]] = {}
    for task in tasks:
        object_type = str(task.related_object_type)
        object_id = str(task.related_object_id)
        if object_type in {"User", "Investor"}:
            user_id = _uuid_text(object_id)
        elif object_type == "InvestorMonthlyStatement":
            # "<investor id>:<month>" (reporting.investor_reports).
            user_id = _uuid_text(object_id.split(":", 1)[0])
        else:
            user_id = ""
            if object_type == ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE or (
                object_type in sources and _uuid_text(object_id)
            ):
                by_type.setdefault(object_type, {}).setdefault(object_id, []).append(str(task.id))
        if user_id:
            subject_ids[str(task.id)] = user_id
    for object_type, task_ids_by_object in by_type.items():
        if object_type == ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE:
            found = closure_request_investor_ids(list(task_ids_by_object))
        else:
            app_label, model_name, field = sources[object_type]
            found = {
                str(object_id): str(user_id)
                for object_id, user_id in _model(app_label, model_name)
                .objects.filter(pk__in=list(task_ids_by_object))
                .values_list("pk", field)
                if user_id
            }
        for object_id, user_id in found.items():
            for task_id in task_ids_by_object.get(str(object_id), []):
                subject_ids[task_id] = str(user_id)
    return subject_ids


def list_admin_user_documents(command: ListAdminUserDocumentsCommand) -> dict[str, Any]:
    _require_admin_actor(command.actor)
    subject = _document_subject_user(command.user_id)
    acceptance_model = _model("documents", "DocumentAcceptanceEvidence")
    documents = _documents_services()
    acceptances = (
        acceptance_model.objects.filter(user_id=subject.pk)
        .exclude(context_type="primary_order_batch")
        .select_related("template", "template_version")
        .order_by("-accepted_at", "-id")
    )
    document_rows = [documents.acceptance_history_item(acceptance) for acceptance in acceptances]
    payload = {
        "user": {
            "id": str(subject.pk),
            "email": str(getattr(subject, "email", "")),
            "full_name": str(getattr(subject, "full_name", "")),
            "investor_reference": str(getattr(subject, "investor_reference", "") or ""),
            "account_type": str(getattr(subject, "account_type", "")),
            "status": str(getattr(subject, "status", "")),
        },
        "documents": document_rows,
        "disclaimer": (
            "Accepted-document artifacts are generated on demand from immutable clickwrap "
            "evidence. "
            "The generation is audited to the admin actor, not to the user."
        ),
    }
    record_audit_event(
        AuditCommand(
            actor=_actor_for_admin(command.actor),
            action="admin_user_documents.listed",
            target_type="User",
            target_id=str(subject.pk),
            metadata={"document_count": len(document_rows)},
        )
    )
    return payload


def render_admin_user_document(command: RenderAdminUserDocumentCommand) -> dict[str, Any]:
    _require_admin_actor(command.actor)
    subject = _document_subject_user(command.user_id)
    acceptance_model = _model("documents", "DocumentAcceptanceEvidence")
    acceptance = acceptance_model.objects.filter(
        id=command.acceptance_id,
        user_id=subject.pk,
    ).first()
    if acceptance is None:
        raise AdminTaskValidationError("Document evidence was not found for this user.")
    documents = _documents_services()
    try:
        artifact = documents.render_document_acceptance_artifact(
            documents.RenderDocumentAcceptanceArtifactCommand(
                actor=command.actor,
                acceptance_id=str(acceptance.pk),
                output_format=command.output_format,
                purpose="admin_download",
                metadata={
                    "source": "admin_users",
                    "download_subject_user_id": str(subject.pk),
                    "download_actor_user_id": str(command.actor.pk),
                },
            )
        )
    except documents.DocumentAuthorizationError as exc:
        raise AdminTaskAuthorizationError(str(exc)) from exc
    except documents.DocumentValidationError as exc:
        raise AdminTaskValidationError(str(exc)) from exc
    return {
        "rendered_artifact_id": str(artifact.rendered_artifact.id),
        "content_type": artifact.content_type,
        "filename": artifact.filename,
        "content_encoding": artifact.content_encoding,
        "content": artifact.content,
        "content_sha256": artifact.content_sha256,
        "manifest": artifact.manifest,
    }


@transaction.atomic
def create_admin_task(command: CreateAdminTaskCommand) -> AdminTask:
    if not command.raised_by_platform:
        _require_admin_actor(command.actor)
    assigned_admin = _resolve_assignable_admin(command.assigned_admin_id)
    task = AdminTask.objects.create(
        task_type=_task_type(command.task_type),
        title=_clean_required(command.title, "Title"),
        priority=_priority(command.priority),
        assigned_admin=cast(Any, assigned_admin),
        created_by=cast(Any, command.actor),
        due_at=command.due_at,
        notes=command.notes.strip(),
        related_object_type=command.related_object_type.strip(),
        related_object_id=command.related_object_id.strip(),
    )
    metadata = {
        "task_type": task.task_type,
        "priority": task.priority,
        "status": task.status,
        "assigned_admin_id": str(task.assigned_admin_id or ""),
        "assigned_admin_name": admin_display_name(assigned_admin),
        "related_object_type": task.related_object_type,
        "related_object_id": task.related_object_id,
    }
    _record_task_event(
        task=task,
        actor=command.actor,
        event_type=AdminTaskEventType.CREATED,
        new_status=task.status,
        note=task.notes,
        metadata=metadata,
    )
    actor_ref = _actor_for_admin(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="admin_task.created",
            target_type="AdminTask",
            target_id=str(task.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="AdminTaskCreated",
            aggregate_type="AdminTask",
            aggregate_id=str(task.id),
            payload=metadata,
            idempotency_key=f"admin-task:{task.id}:created",
        )
    )
    return task


def find_related_admin_task(
    *, task_type: str, related_object_type: str, related_object_id: str
) -> AdminTask | None:
    """The single task of one object and one task type, or None (18.4)."""
    return AdminTask.objects.filter(
        task_type=_task_type(task_type),
        related_object_type=related_object_type,
        related_object_id=related_object_id,
    ).first()


@transaction.atomic
def ensure_related_admin_task(
    *,
    actor: Model,
    task_type: str,
    related_object_type: str,
    related_object_id: str,
    title: str,
    priority: str = AdminTaskPriority.NORMAL,
    notes: str = "",
    due_at: datetime | None = None,
    reopen_closed: bool = False,
    assigned_admin_id: str | None = None,
    raised_by_platform: bool = False,
) -> tuple[AdminTask, bool]:
    """The single task for one object and one task type; created once (18.4).

    Returns (task, opened). An existing task, open or closed, is returned unchanged with
    ``opened=False``: callers that need a new task for a new occurrence use a new related
    object id. With ``reopen_closed`` (audit S3-3, S3-4) a closed task is opened again with the
    new notes, because its object needs work again; then ``opened`` is True.
    """
    task_filter = {
        "task_type": _task_type(task_type),
        "related_object_type": related_object_type,
        "related_object_id": related_object_id,
    }
    existing = AdminTask.objects.select_for_update().filter(**task_filter).first()
    if existing is not None:
        by_platform = raised_by_platform and not is_admin_actor(actor)
        if reopen_closed and existing.status in TERMINAL_ADMIN_TASK_STATUSES:
            # A task raised by the platform also opens again for an actor that is not an admin
            # (for example the investor whose new declaration joins an open review).
            reopened = update_admin_task(
                UpdateAdminTaskCommand(
                    actor=actor,
                    task_id=str(existing.id),
                    status=AdminTaskStatus.OPEN,
                    title=title[:255],
                    priority=priority,
                    notes=notes,
                    due_at=due_at or now_utc(),
                    by_platform=by_platform,
                )
            )
            return reopened, True
        return existing, False
    try:
        with transaction.atomic():
            task = create_admin_task(
                CreateAdminTaskCommand(
                    actor=actor,
                    task_type=task_filter["task_type"],
                    title=title[:255],
                    priority=priority,
                    due_at=due_at or now_utc(),
                    notes=notes,
                    related_object_type=related_object_type,
                    related_object_id=related_object_id,
                    assigned_admin_id=assigned_admin_id,
                    raised_by_platform=raised_by_platform,
                )
            )
    except IntegrityError:
        return AdminTask.objects.get(**task_filter), False
    return task, True


@transaction.atomic
def resolve_related_admin_task(
    *,
    actor: Model,
    related_object_type: str,
    related_object_id: str,
    completion_note: str,
    task_type: str | None = None,
) -> list[AdminTask]:
    """Resolve the open tasks of one object (18.4); closed tasks stay as they are."""
    queryset = AdminTask.objects.select_for_update().filter(
        related_object_type=related_object_type, related_object_id=related_object_id
    )
    if task_type is not None:
        queryset = queryset.filter(task_type=_task_type(task_type))
    resolved: list[AdminTask] = []
    for task in queryset.exclude(status__in=TERMINAL_ADMIN_TASK_STATUSES):
        resolved.append(
            update_admin_task(
                UpdateAdminTaskCommand(
                    actor=actor,
                    task_id=str(task.id),
                    status=AdminTaskStatus.RESOLVED,
                    completion_note=completion_note,
                )
            )
        )
    return resolved


@transaction.atomic
def ensure_loan_funding_close_failure_task(
    command: EnsureLoanFundingCloseFailureTaskCommand,
) -> AdminTask:
    """Create or reopen the single operational close-failure task for a loan."""

    _require_admin_actor(command.actor)
    title = f"Funding close failed: {_clean_required(command.loan_title, 'Loan title')}"
    evidence_lines = [
        f"Failure: {command.failure_reason.strip() or 'Unknown close failure.'}",
        f"Reserved: {command.currency} {command.committed_principal_minor} minor units",
        f"Target: {command.currency} {command.target_principal_minor} minor units",
    ]
    if command.minimum_subscription_bps > 0:
        evidence_lines.append(f"Minimum subscription: {command.minimum_subscription_bps} bps")
    else:
        evidence_lines.append("Round minimum: none; resolve at subscribed principal")
    evidence_lines.append(f"Failure event: {command.failure_event_id}")
    notes = (
        "The automatic funding-deadline resolution failed. Investor reservations remain "
        "locked and the loan has been removed from the marketplace. Resolve the reported "
        "cause, then retry the deterministic funding resolution or cancel and refund the "
        "campaign.\n\n" + "\n".join(evidence_lines)
    )
    existing = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type="LoanFundingCloseFailure",
            related_object_id=command.loan_id,
        )
        .first()
    )
    if existing is None:
        try:
            with transaction.atomic():
                return create_admin_task(
                    CreateAdminTaskCommand(
                        actor=command.actor,
                        task_type=AdminTaskType.LOAN_SETUP,
                        title=title,
                        priority=AdminTaskPriority.URGENT,
                        due_at=now_utc(),
                        notes=notes,
                        related_object_type="LoanFundingCloseFailure",
                        related_object_id=command.loan_id,
                    )
                )
        except IntegrityError:
            existing = AdminTask.objects.select_for_update().get(
                task_type=AdminTaskType.LOAN_SETUP,
                related_object_type="LoanFundingCloseFailure",
                related_object_id=command.loan_id,
            )

    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=command.actor,
            task_id=str(existing.id),
            title=title,
            priority=AdminTaskPriority.URGENT,
            status=AdminTaskStatus.OPEN,
            due_at=now_utc(),
            notes=notes,
        )
    )


@transaction.atomic
def resolve_loan_funding_close_failure_task(
    *,
    actor: Model,
    loan_id: str,
    completion_note: str,
) -> AdminTask | None:
    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type="LoanFundingCloseFailure",
            related_object_id=loan_id,
        )
        .first()
    )
    if task is None or task.status == AdminTaskStatus.RESOLVED:
        return task
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            status=AdminTaskStatus.RESOLVED,
            completion_note=completion_note,
        )
    )


PAUSED_SUBSCRIPTION_ROUND_RELATED_OBJECT_TYPE = "PausedSubscriptionRound"


def _paused_subscription_round_notes(command: EnsurePausedSubscriptionRoundTaskCommand) -> str:
    deadline = command.funding_deadline.isoformat() if command.funding_deadline else "not set"
    reserved = format_amount_minor(command.reserved_principal_minor, command.currency)
    return (
        "This Loan Originator subscription is paused and its funding deadline has passed. "
        "The daily job does not close or cancel a paused round. Investor money stays "
        "reserved until an admin decides.\n\n"
        "Open the loan in Loans > Manage and choose one:\n"
        "- Resume subscription: the next daily run closes the round at its published "
        "result.\n"
        "- Close funding round: close it now at the subscribed amount.\n"
        "- Cancel and refund reservations: release every reservation to the investors.\n\n"
        f"Loan ID: {command.loan_id}\n"
        f"Funding deadline: {deadline}\n"
        f"Reserved: {reserved}\n"
        f"Pause reason: {command.hold_reason.strip() or 'not given'}"
    )


@transaction.atomic
def ensure_paused_subscription_round_task(
    command: EnsurePausedSubscriptionRoundTaskCommand,
) -> AdminTask:
    """Keep one open task for a paused round that passed its funding deadline."""

    _require_admin_actor(command.actor)
    loan_title = _clean_required(command.loan_title, "Loan title")
    title = f"Paused LO round past its deadline: {loan_title}"
    notes = _paused_subscription_round_notes(command)
    existing = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type=PAUSED_SUBSCRIPTION_ROUND_RELATED_OBJECT_TYPE,
            related_object_id=command.loan_id,
        )
        .first()
    )
    if existing is None:
        try:
            with transaction.atomic():
                return create_admin_task(
                    CreateAdminTaskCommand(
                        actor=command.actor,
                        task_type=AdminTaskType.LOAN_SETUP,
                        title=title,
                        priority=AdminTaskPriority.HIGH,
                        due_at=now_utc(),
                        notes=notes,
                        related_object_type=PAUSED_SUBSCRIPTION_ROUND_RELATED_OBJECT_TYPE,
                        related_object_id=command.loan_id,
                    )
                )
        except IntegrityError:
            existing = AdminTask.objects.select_for_update().get(
                task_type=AdminTaskType.LOAN_SETUP,
                related_object_type=PAUSED_SUBSCRIPTION_ROUND_RELATED_OBJECT_TYPE,
                related_object_id=command.loan_id,
            )
    if (
        existing.status != AdminTaskStatus.RESOLVED
        and existing.title == title
        and existing.notes == notes
    ):
        # Already open with the same facts: the daily run changes nothing.
        return existing
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=command.actor,
            task_id=str(existing.id),
            title=title,
            priority=AdminTaskPriority.HIGH,
            status=(
                AdminTaskStatus.OPEN
                if existing.status == AdminTaskStatus.RESOLVED
                else existing.status
            ),
            notes=notes,
        )
    )


@transaction.atomic
def resolve_paused_subscription_round_task(
    *,
    actor: Model,
    loan_id: str,
    completion_note: str,
) -> AdminTask | None:
    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type=PAUSED_SUBSCRIPTION_ROUND_RELATED_OBJECT_TYPE,
            related_object_id=loan_id,
        )
        .first()
    )
    if task is None or task.status == AdminTaskStatus.RESOLVED:
        return task
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            status=AdminTaskStatus.RESOLVED,
            completion_note=completion_note,
        )
    )


LOAN_DEFAULT_REVIEW_RELATED_OBJECT_TYPE = "LoanDefault"


def _loan_default_review_notes(command: EnsureLoanDefaultReviewTaskCommand) -> str:
    is_originator_loan = command.product_type == "originator_claim"
    outstanding = format_amount_minor(command.outstanding_minor, command.currency)
    lines = [
        f"Loan ID: {command.loan_id}",
        f"Product: {'Loan Originator claim' if is_originator_loan else 'Direct loan'}",
        f"Defaulted on: {command.as_of_date.isoformat()}",
        f"Days past due: {command.days_past_due}",
        f"Overdue installment outstanding: {outstanding}",
    ]
    if command.triggering_due_date is not None:
        lines.append(f"Missed installment due date: {command.triggering_due_date.isoformat()}")
    if is_originator_loan:
        next_steps = (
            "Follow up with the Loan Originator and record its receipts through the Loan "
            "Originator servicing workflow."
        )
    else:
        next_steps = (
            "Start offline recovery follow-up. Record recovered funds with Loans > Manage > "
            "Record a recovery payment."
        )
    if command.default_possible:
        lines[2] = f"Default possible since: {command.as_of_date.isoformat()}"
        return "\n".join(
            [
                "The oldest unpaid installment is late by the loan's Default days. Default is "
                "not automatic: decide whether to declare it (Loans > Manage > Declare Default) "
                "or to wait. The loan stays Late until you decide.",
                "",
                *lines,
            ]
        )
    return "\n".join(
        [
            "The loan moved to Defaulted after the day-16 servicing check. Review the risk "
            "position and decide on investor communication (public note and/or email).",
            next_steps,
            "",
            *lines,
        ]
    )


def _enqueue_loan_default_alert_email(
    command: EnsureLoanDefaultReviewTaskCommand,
    *,
    task: AdminTask,
    loan_title: str,
) -> None:
    operations_email = str(
        getattr(settings, "OPERATIONS_ALERT_EMAIL", "") or "hq@banxum.com"
    ).strip()
    brand = str(getattr(settings, "PLATFORM_BRAND_NAME", "") or "BANXUM")
    outstanding = format_amount_minor(command.outstanding_minor, command.currency)
    enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=(
                f"email:loan-defaulted:{command.loan_id}:{command.as_of_date.isoformat()}"
            ),
            topic="email.loan_defaulted",
            payload={
                "email": operations_email,
                "subject": (
                    f"{brand} Default can be declared: {loan_title}"
                    if command.default_possible
                    else f"{brand} loan defaulted: {loan_title}"
                ),
                "notice_label": "Operations alert",
                "headline": (
                    "Default can be declared"
                    if command.default_possible
                    else "A loan has defaulted"
                ),
                "status_label": "Review needed",
                "status_tone": "danger",
                "body_text": (
                    (
                        f"The oldest unpaid installment of loan {loan_title} "
                        f"({command.loan_id}) is {command.days_past_due} days late on "
                        f"{command.as_of_date.isoformat()} ({outstanding} outstanding), which "
                        "is the loan's Default days.\n\nDefault is not automatic. A task was "
                        "opened in the admin console: decide whether to declare Default."
                    )
                    if command.default_possible
                    else (
                        f"Loan {loan_title} ({command.loan_id}) moved to Defaulted on "
                        f"{command.as_of_date.isoformat()}, {command.days_past_due} days after "
                        f"a missed installment ({outstanding} outstanding).\n\n"
                        "A loan risk review task was opened in the admin console. Review the "
                        "position and decide on investor communication."
                    )
                ),
                "template_key": "ops.loan_defaulted.v1",
                "data_rows": [
                    ["Loan", loan_title],
                    ["Loan ID", command.loan_id],
                    ["Days past due", str(command.days_past_due)],
                    ["Outstanding", outstanding],
                    ["Admin task", str(task.id)],
                ],
                "metadata": {
                    "loan_id": command.loan_id,
                    "product_type": command.product_type,
                    "currency": command.currency,
                    "as_of_date": command.as_of_date.isoformat(),
                    "days_past_due": command.days_past_due,
                    "outstanding_minor": command.outstanding_minor,
                    "admin_task_id": str(task.id),
                },
            },
        )
    )


@transaction.atomic
def ensure_loan_default_review_task(command: EnsureLoanDefaultReviewTaskCommand) -> AdminTask:
    """Open the single risk-review task for a loan that has just defaulted.

    Servicing calls this where a loan moves to ``defaulted``. It is idempotent per
    loan: an open task is returned unchanged, a closed one is reopened, and the
    operations alert email is queued only when a task is created or reopened.
    """

    _require_admin_actor(command.actor)
    loan_title = _clean_required(command.loan_title, "Loan title")
    prefix = "Default can be declared" if command.default_possible else "Loan defaulted"
    title = f"{prefix}: {loan_title}"[:255]
    notes = _loan_default_review_notes(command)
    task_filter = {
        "task_type": AdminTaskType.LOAN_RISK_REVIEW,
        "related_object_type": LOAN_DEFAULT_REVIEW_RELATED_OBJECT_TYPE,
        "related_object_id": command.loan_id,
    }
    existing = AdminTask.objects.select_for_update().filter(**task_filter).first()
    if existing is not None and existing.status not in TERMINAL_ADMIN_TASK_STATUSES:
        return existing
    if existing is None:
        try:
            with transaction.atomic():
                task = create_admin_task(
                    CreateAdminTaskCommand(
                        actor=command.actor,
                        task_type=AdminTaskType.LOAN_RISK_REVIEW,
                        title=title,
                        priority=AdminTaskPriority.HIGH,
                        due_at=now_utc(),
                        notes=notes,
                        related_object_type=LOAN_DEFAULT_REVIEW_RELATED_OBJECT_TYPE,
                        related_object_id=command.loan_id,
                    )
                )
        except IntegrityError:
            # A concurrent scan opened the task first; it owns the alert email.
            return AdminTask.objects.get(**task_filter)
    else:
        task = update_admin_task(
            UpdateAdminTaskCommand(
                actor=command.actor,
                task_id=str(existing.id),
                title=title,
                priority=AdminTaskPriority.HIGH,
                status=AdminTaskStatus.OPEN,
                due_at=now_utc(),
                notes=notes,
            )
        )
    _enqueue_loan_default_alert_email(command, task=task, loan_title=loan_title)
    return task


@transaction.atomic
def ensure_originator_subscription_activation_task(
    command: EnsureOriginatorActivationTaskCommand,
) -> AdminTask:
    """Create a recovery task only for an incompatible legacy closed subscription."""

    _require_admin_actor(command.requested_by)
    related_type = "OriginatorSubscriptionActivationPending"
    loan_title = _clean_required(command.loan_title, "Loan title")
    title = f"Repair legacy LO subscription: {loan_title}"
    notes = "\n".join(
        [
            "Investor subscriptions are reserved and the funding round is closed.",
            f"Loan Originator: {_clean_required(command.originator_name, 'Loan Originator name')}",
            f"Subscribed: {command.currency} {command.subscribed_principal_minor} minor units",
            f"Boundary installment due: {command.entitlement_start_date.isoformat()}",
            "New subscriptions activate automatically at funding close. This historical "
            "record needs a consistency repair or explicit hold resolution before the "
            "lifecycle scan can upgrade it. Do not fabricate a borrower payment or change "
            "agreed economics. Cancel and refund if the original evidence cannot reconcile.",
        ]
    )
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type=related_type,
            related_object_id=command.loan_id,
        )
        .first()
    )
    if task is not None:
        return task
    try:
        with transaction.atomic():
            task = AdminTask.objects.create(
                task_type=AdminTaskType.LOAN_SETUP,
                title=title,
                priority=AdminTaskPriority.URGENT,
                status=AdminTaskStatus.OPEN,
                created_by=cast(Any, command.requested_by),
                due_at=now_utc(),
                notes=notes,
                related_object_type=related_type,
                related_object_id=command.loan_id,
            )
    except IntegrityError:
        return AdminTask.objects.get(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type=related_type,
            related_object_id=command.loan_id,
        )

    metadata = {
        "loan_id": command.loan_id,
        "funding_round_close_id": command.funding_round_close_id,
        "currency": command.currency,
        "subscribed_principal_minor": command.subscribed_principal_minor,
        "entitlement_start_date": command.entitlement_start_date.isoformat(),
    }
    _record_task_event(
        task=task,
        actor=command.requested_by,
        event_type=AdminTaskEventType.CREATED,
        new_status=task.status,
        note=notes,
        metadata=metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.requested_by),
            action="admin_task.originator_subscription_activation_requested",
            target_type="AdminTask",
            target_id=str(task.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="OriginatorSubscriptionActivationTaskCreated",
            aggregate_type="AdminTask",
            aggregate_id=str(task.id),
            payload=metadata,
            idempotency_key=f"admin-task:{task.id}:created",
        )
    )
    return task


@transaction.atomic
def escalate_originator_subscription_activation_task(
    *,
    actor: Model,
    loan_id: str,
    entitlement_start_date: date,
    failure_reason: str = "Historical subscription could not be upgraded automatically.",
) -> EscalateOriginatorActivationTaskResult:
    """Mark an unresolved activation task overdue without creating a second task."""

    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type="OriginatorSubscriptionActivationPending",
            related_object_id=loan_id,
        )
        .first()
    )
    if task is None:
        raise AdminTaskValidationError("Originator subscription activation task does not exist.")

    marker = "LEGACY UPGRADE CONTROL:"
    overdue_note = (
        f"{marker} Boundary: {entitlement_start_date.isoformat()}. {failure_reason} "
        "Reservations remain intact. Resolve the hold or source inconsistency and rerun "
        "the lifecycle scan, or explicitly cancel and refund. No manual activation is needed."
    )
    desired_title = f"URGENT: Repair legacy LO subscription {loan_id}"[:255]
    desired_notes = task.notes
    if marker not in desired_notes:
        desired_notes = f"{desired_notes.rstrip()}\n\n{overdue_note}".strip()

    needs_update = any(
        (
            task.title != desired_title,
            task.notes != desired_notes,
            task.priority != AdminTaskPriority.URGENT,
            task.status != AdminTaskStatus.OPEN,
        )
    )
    if not needs_update:
        return EscalateOriginatorActivationTaskResult(task=task, changed=False)

    updated = update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            title=desired_title,
            notes=desired_notes,
            priority=AdminTaskPriority.URGENT,
            status=AdminTaskStatus.OPEN,
        )
    )
    return EscalateOriginatorActivationTaskResult(task=updated, changed=True)


@transaction.atomic
def resolve_originator_subscription_activation_task(
    *,
    actor: Model,
    loan_id: str,
    completion_note: str,
) -> AdminTask | None:
    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.LOAN_SETUP,
            related_object_type="OriginatorSubscriptionActivationPending",
            related_object_id=loan_id,
        )
        .first()
    )
    if task is None or task.status == AdminTaskStatus.RESOLVED:
        return task
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            status=AdminTaskStatus.RESOLVED,
            completion_note=completion_note,
        )
    )


@transaction.atomic
def update_admin_task(command: UpdateAdminTaskCommand) -> AdminTask:
    if not command.by_platform:
        _require_admin_actor(command.actor)
    task = AdminTask.objects.select_for_update().filter(id=command.task_id).first()
    if task is None:
        raise AdminTaskValidationError("Admin task does not exist.")

    changes: dict[str, dict[str, str]] = {}

    if command.task_type is not None:
        new_type = _task_type(command.task_type)
        if task.task_type != new_type:
            changes["task_type"] = {"previous": task.task_type, "new": new_type}
            task.task_type = new_type
    if command.title is not None:
        new_title = _clean_required(command.title, "Title")
        if task.title != new_title:
            changes["title"] = {"previous": task.title, "new": new_title}
            task.title = new_title
    if command.priority is not None:
        new_priority = _priority(command.priority)
        if task.priority != new_priority:
            changes["priority"] = {"previous": task.priority, "new": new_priority}
            task.priority = new_priority
    previous_status = task.status
    if command.status is not None:
        new_status = _status(command.status)
        if task.status != new_status:
            changes["status"] = {"previous": task.status, "new": new_status}
            task.status = new_status
            if new_status in TERMINAL_ADMIN_TASK_STATUSES:
                task.completed_at = now_utc()
            else:
                task.completed_at = None
                task.completion_note = ""
    if command.clear_assigned_admin:
        if task.assigned_admin_id is not None:
            # QA 2026-12-04: the history names the assignee (the names as they were then).
            changes["assigned_admin_id"] = {
                "previous": str(task.assigned_admin_id),
                "new": "",
                "previous_name": admin_display_name(task.assigned_admin),
                "new_name": "",
            }
            task.assigned_admin = None
    elif command.assigned_admin_id is not None:
        assigned_admin = _resolve_assignable_admin(command.assigned_admin_id)
        new_assigned_id = str(assigned_admin.pk) if assigned_admin else ""
        if str(task.assigned_admin_id or "") != new_assigned_id:
            changes["assigned_admin_id"] = {
                "previous": str(task.assigned_admin_id or ""),
                "new": new_assigned_id,
                "previous_name": admin_display_name(task.assigned_admin),
                "new_name": admin_display_name(assigned_admin),
            }
            task.assigned_admin = cast(Any, assigned_admin)
    if command.clear_due_at:
        if task.due_at is not None:
            changes["due_at"] = {"previous": task.due_at.isoformat(), "new": ""}
            task.due_at = None
    elif command.due_at is not None:
        if task.due_at != command.due_at:
            changes["due_at"] = {
                "previous": task.due_at.isoformat() if task.due_at else "",
                "new": command.due_at.isoformat(),
            }
            task.due_at = command.due_at
    if command.notes is not None:
        new_notes = command.notes.strip()
        if task.notes != new_notes:
            changes["notes"] = {"previous": task.notes, "new": new_notes}
            task.notes = new_notes
    if command.completion_note is not None:
        new_completion_note = command.completion_note.strip()
        if task.completion_note != new_completion_note:
            changes["completion_note"] = {
                "previous": task.completion_note,
                "new": new_completion_note,
            }
            task.completion_note = new_completion_note

    if not changes:
        raise AdminTaskValidationError("No task changes were provided.")
    if (
        "status" in changes
        and task.status in TERMINAL_ADMIN_TASK_STATUSES
        and task.task_type == AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION
        and _payout_instruction_is_pending(task.related_object_id)
    ):
        # Closing the task alone would leave the IBAN request pending in no queue.
        raise AdminTaskValidationError(
            "Verify or reject the IBAN first. This task closes when the IBAN is verified "
            "or rejected."
        )
    if "status" in changes and task.status in TERMINAL_ADMIN_TASK_STATUSES:
        blocker = _task_close_blocker(task)
        if blocker:
            raise AdminTaskValidationError(blocker)

    task.save(
        update_fields=[
            "task_type",
            "title",
            "priority",
            "status",
            "assigned_admin",
            "due_at",
            "notes",
            "completed_at",
            "completion_note",
            "updated_at",
        ]
    )

    event_type = AdminTaskEventType.UPDATED
    if "status" in changes:
        event_type = AdminTaskEventType.STATUS_CHANGED
    elif "assigned_admin_id" in changes:
        event_type = AdminTaskEventType.ASSIGNED
    metadata = {"changes": changes}
    # Only a real status change carries a status pair (no "Resolved -> Resolved").
    status_changed = "status" in changes
    event = _record_task_event(
        task=task,
        actor=command.actor,
        event_type=event_type,
        previous_status=previous_status if status_changed else "",
        new_status=task.status if status_changed else "",
        note=command.notes or command.completion_note or "",
        metadata=metadata,
    )
    actor_ref = _actor_for_admin(command.actor)
    record_audit_event(
        AuditCommand(
            actor=actor_ref,
            action="admin_task.updated",
            target_type="AdminTask",
            target_id=str(task.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="AdminTaskUpdated",
            aggregate_type="AdminTask",
            aggregate_id=str(task.id),
            payload=metadata,
            idempotency_key=f"admin-task:{task.id}:event:{event.id}",
        )
    )
    # An IBAN request is rejected only through the ledger reject action, which sends the
    # investor notice; the verification task cannot be closed while the request is pending.
    return task


def _task_close_blocker(task: AdminTask) -> str:
    """Audit S3-2, S3-4: a task that mirrors an open state closes with that state, not alone."""
    if (
        task.task_type == AdminTaskType.SETTLEMENT_CALENDAR
        and task.related_object_type == "SettlementCalendarYear"
    ):
        calendars: Any = import_module("backend.apps.platform_core.services.settlement_calendar")
        if not calendars.calendar_year_is_confirmed(task.related_object_id):
            return (
                "Confirm the year in Settlement calendars first. This task closes when the "
                "calendar is confirmed."
            )
    if (
        task.task_type == AdminTaskType.RETURN_FAILED
        and task.related_object_type == "BalanceReturnFailure"
    ):
        try:
            failure_open = bool(
                _model("ledger", "BalanceReturnFailure")
                .objects.filter(pk=task.related_object_id, status="open")
                .exists()
            )
        except (ValueError, DjangoValidationError):
            failure_open = False
        if failure_open:
            return (
                "The failed return is still open. Send the money again to a verified account; "
                "this task closes when no money of the failed return is left on the balance."
            )
    if task.related_object_type == COMPLIANCE_REVIEW_RELATED_OBJECT_TYPE:
        # The investment block reads the review, not this task: a task closed alone would
        # leave the investor blocked with nothing in the queue. The object type alone decides,
        # so a changed task type cannot remove the guard.
        try:
            review_open = bool(
                _model("kyc_compliance", "ComplianceReview")
                .objects.filter(pk=task.related_object_id)
                .exclude(status="closed")
                .exists()
            )
        except (ValueError, DjangoValidationError):
            review_open = False
        if review_open:
            return (
                "The compliance review is still open, and the new investments of this "
                "investor stay paused. Close the review first: use the decision in this task, "
                "or Compliance > Declaration reviews. This task closes when the review is "
                "closed."
            )
    return ""


def _payout_instruction_is_pending(instruction_id: str) -> bool:
    try:
        return bool(
            _model("ledger", "InvestorPayoutInstruction")
            .objects.filter(id=instruction_id, status="active", is_verified_usable=False)
            .exists()
        )
    except (ValueError, DjangoValidationError):
        return False


def _payout_instruction_task_notes(
    command: EnsurePayoutInstructionVerificationTaskCommand,
) -> str:
    return "\n".join(
        [
            "An investor requested verification of an additional payout IBAN.",
            f"Investor: {command.investor_label}",
            f"Investor user ID: {command.investor_user_id}",
            f"Currency: {command.currency}",
            f"IBAN: {command.destination_iban}",
            f"Account name: {command.destination_account_name}",
            "Verify bank-account ownership before marking this instruction usable.",
        ]
    )


@transaction.atomic
def ensure_payout_instruction_verification_task(
    command: EnsurePayoutInstructionVerificationTaskCommand,
) -> AdminTask:
    related_type = "InvestorPayoutInstruction"
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION,
            related_object_type=related_type,
            related_object_id=command.instruction_id,
        )
        .first()
    )
    title = f"Verify payout IBAN for {command.investor_label}"
    notes = _payout_instruction_task_notes(command)
    if task is None:
        try:
            with transaction.atomic():
                task = AdminTask.objects.create(
                    task_type=AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION,
                    title=title,
                    priority=AdminTaskPriority.HIGH,
                    status=AdminTaskStatus.OPEN,
                    created_by=cast(Any, command.requested_by),
                    due_at=now_utc(),
                    notes=notes,
                    related_object_type=related_type,
                    related_object_id=command.instruction_id,
                )
        except IntegrityError:
            task = (
                AdminTask.objects.select_for_update()
                .filter(
                    task_type=AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION,
                    related_object_type=related_type,
                    related_object_id=command.instruction_id,
                )
                .get()
            )
        else:
            metadata = {
                "task_type": task.task_type,
                "priority": task.priority,
                "status": task.status,
                "related_object_type": related_type,
                "related_object_id": command.instruction_id,
                "investor_user_id": command.investor_user_id,
                "currency": command.currency,
            }
            _record_task_event(
                task=task,
                actor=command.requested_by,
                event_type=AdminTaskEventType.CREATED,
                new_status=task.status,
                note=notes,
                metadata=metadata,
            )
            record_audit_event(
                AuditCommand(
                    actor=actor_ref_for_user(command.requested_by),
                    action="admin_task.payout_instruction_verification_requested",
                    target_type="AdminTask",
                    target_id=str(task.id),
                    metadata=metadata,
                )
            )
            record_domain_event(
                DomainEventCommand(
                    event_type="PayoutInstructionVerificationTaskCreated",
                    aggregate_type="AdminTask",
                    aggregate_id=str(task.id),
                    payload=metadata,
                    idempotency_key=f"admin-task:{task.id}:created",
                )
            )
            return task

    previous_status = task.status
    changed = False
    if task.title != title:
        task.title = title
        changed = True
    if task.notes != notes:
        task.notes = notes
        changed = True
    if task.status in TERMINAL_ADMIN_TASK_STATUSES:
        task.status = AdminTaskStatus.OPEN
        task.completed_at = None
        task.completion_note = ""
        task.due_at = now_utc()
        changed = True
    if changed:
        task.save(
            update_fields=[
                "title",
                "notes",
                "status",
                "completed_at",
                "completion_note",
                "due_at",
                "updated_at",
            ]
        )
        event = _record_task_event(
            task=task,
            actor=command.requested_by,
            event_type=AdminTaskEventType.STATUS_CHANGED,
            previous_status=previous_status,
            new_status=task.status,
            note="Investor renewed the payout-IBAN verification request.",
            metadata={"reopened": previous_status in TERMINAL_ADMIN_TASK_STATUSES},
        )
        record_domain_event(
            DomainEventCommand(
                event_type="PayoutInstructionVerificationTaskUpdated",
                aggregate_type="AdminTask",
                aggregate_id=str(task.id),
                payload={"status": task.status},
                idempotency_key=f"admin-task:{task.id}:event:{event.id}",
            )
        )
    return task


@transaction.atomic
def resolve_payout_instruction_verification_task(
    *,
    actor: Model,
    instruction_id: str,
    completion_note: str,
) -> AdminTask | None:
    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.PAYOUT_INSTRUCTION_VERIFICATION,
            related_object_type="InvestorPayoutInstruction",
            related_object_id=instruction_id,
        )
        .first()
    )
    if task is None or task.status == AdminTaskStatus.RESOLVED:
        return task
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            status=AdminTaskStatus.RESOLVED,
            completion_note=completion_note,
        )
    )


KYC_REVIEW_RELATED_OBJECT_TYPE = "KycVerificationCase"


@dataclass(frozen=True, slots=True)
class EnsureKycReviewTaskCommand:
    """Open, or reopen, the single admin review task of a KYC case.

    Provider results arrive without a signed-in admin, so ``recorded_for`` is the case's
    investor (the task row needs a user reference, as for payout-IBAN verification tasks);
    the audit trail records the platform system as the actor. KYC callers hold the case row
    lock, which keeps this to one task per case.
    """

    recorded_for: Model
    case_id: str
    subject_label: str
    case_status: str
    finding: str
    urgent: bool = False


def _kyc_review_task_notes(command: EnsureKycReviewTaskCommand) -> str:
    return "\n".join(
        [
            "This KYC case needs an admin decision. The investor cannot start a new "
            "verification and has no financial access until an admin records a decision in "
            "KYC manual review (approve, decline, request re-verification or reopen).",
            "",
            f"Case status: {command.case_status}",
            f"Latest: {command.finding.strip()}",
        ]
    )


@transaction.atomic
def ensure_kyc_review_task(command: EnsureKycReviewTaskCommand) -> AdminTask:
    title = f"KYC review: {_clean_required(command.subject_label, 'Subject')}"[:255]
    notes = _kyc_review_task_notes(command)
    priority = AdminTaskPriority.URGENT if command.urgent else AdminTaskPriority.HIGH
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.KYC_MANUAL_REVIEW,
            related_object_type=KYC_REVIEW_RELATED_OBJECT_TYPE,
            related_object_id=command.case_id,
        )
        .order_by("-created_at", "-id")
        .first()
    )
    metadata: dict[str, Any] = {
        "task_type": AdminTaskType.KYC_MANUAL_REVIEW,
        "related_object_type": KYC_REVIEW_RELATED_OBJECT_TYPE,
        "related_object_id": command.case_id,
        "case_status": command.case_status,
    }
    if task is None:
        task = AdminTask.objects.create(
            task_type=AdminTaskType.KYC_MANUAL_REVIEW,
            title=title,
            priority=priority,
            status=AdminTaskStatus.OPEN,
            created_by=cast(Any, command.recorded_for),
            due_at=now_utc(),
            notes=notes,
            related_object_type=KYC_REVIEW_RELATED_OBJECT_TYPE,
            related_object_id=command.case_id,
        )
        metadata.update({"priority": task.priority, "status": task.status})
        _record_task_event(
            task=task,
            actor=command.recorded_for,
            event_type=AdminTaskEventType.CREATED,
            new_status=task.status,
            note=notes,
            metadata=metadata,
        )
        record_audit_event(
            AuditCommand(
                actor=ActorRef.system(),
                action="admin_task.kyc_review_requested",
                target_type="AdminTask",
                target_id=str(task.id),
                metadata=metadata,
            )
        )
        record_domain_event(
            DomainEventCommand(
                event_type="KycReviewTaskCreated",
                aggregate_type="AdminTask",
                aggregate_id=str(task.id),
                payload=metadata,
                idempotency_key=f"admin-task:{task.id}:created",
            )
        )
        return task

    previous_status = task.status
    changed = False
    if task.notes != notes:
        task.notes = notes
        changed = True
    if command.urgent and task.priority != AdminTaskPriority.URGENT:
        task.priority = AdminTaskPriority.URGENT
        changed = True
    if task.status in TERMINAL_ADMIN_TASK_STATUSES:
        task.status = AdminTaskStatus.OPEN
        task.completed_at = None
        task.completion_note = ""
        task.due_at = now_utc()
        changed = True
    if not changed:
        return task
    task.save(
        update_fields=[
            "notes",
            "priority",
            "status",
            "completed_at",
            "completion_note",
            "due_at",
            "updated_at",
        ]
    )
    metadata.update(
        {
            "priority": task.priority,
            "previous_status": previous_status,
            "status": task.status,
            "reopened": previous_status in TERMINAL_ADMIN_TASK_STATUSES,
        }
    )
    event = _record_task_event(
        task=task,
        actor=command.recorded_for,
        event_type=(
            AdminTaskEventType.STATUS_CHANGED
            if previous_status != task.status
            else AdminTaskEventType.UPDATED
        ),
        previous_status=previous_status,
        new_status=task.status,
        note=command.finding,
        metadata=metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=ActorRef.system(),
            action="admin_task.kyc_review_updated",
            target_type="AdminTask",
            target_id=str(task.id),
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="KycReviewTaskUpdated",
            aggregate_type="AdminTask",
            aggregate_id=str(task.id),
            payload=metadata,
            idempotency_key=f"admin-task:{task.id}:event:{event.id}",
        )
    )
    return task


@transaction.atomic
def resolve_kyc_review_task(
    *,
    actor: Model,
    case_id: str,
    completion_note: str,
) -> AdminTask | None:
    _require_admin_actor(actor)
    task = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.KYC_MANUAL_REVIEW,
            related_object_type=KYC_REVIEW_RELATED_OBJECT_TYPE,
            related_object_id=case_id,
        )
        .exclude(status__in=TERMINAL_ADMIN_TASK_STATUSES)
        .order_by("-created_at", "-id")
        .first()
    )
    if task is None:
        return None
    return update_admin_task(
        UpdateAdminTaskCommand(
            actor=actor,
            task_id=str(task.id),
            status=AdminTaskStatus.RESOLVED,
            completion_note=completion_note,
        )
    )


def sync_reconciliation_break_tasks(
    command: SyncReconciliationBreakTasksCommand,
) -> dict[str, Any]:
    _require_admin_actor(command.actor)
    limit = max(1, min(command.limit, 500))
    reconciliation_model = _model("ledger", "ReconciliationSnapshot")
    created_tasks: list[AdminTask] = []
    existing_tasks: list[AdminTask] = []
    skipped_count = 0
    synced_at = now_utc()

    for snapshot in reconciliation_model.objects.select_related("currency").order_by(
        "-as_of_date", "-created_at", "-id"
    )[:limit]:
        break_signals = _reconciliation_break_signals(snapshot)
        if not break_signals:
            skipped_count += 1
            continue
        existing = _existing_reconciliation_break_task(snapshot)
        if existing is not None:
            existing_tasks.append(existing)
            continue

        try:
            task = create_admin_task(
                CreateAdminTaskCommand(
                    actor=command.actor,
                    task_type=AdminTaskType.PAYMENT_RECONCILIATION,
                    title=_reconciliation_break_task_title(snapshot, break_signals),
                    priority=_reconciliation_break_task_priority(break_signals),
                    due_at=synced_at,
                    notes=_reconciliation_break_task_notes(snapshot, break_signals),
                    related_object_type="ReconciliationSnapshot",
                    related_object_id=str(snapshot.pk),
                )
            )
        except IntegrityError:
            existing = _existing_reconciliation_break_task(snapshot)
            if existing is None:
                raise
            existing_tasks.append(existing)
            continue
        created_tasks.append(task)

    metadata = {
        "limit": limit,
        "created_count": len(created_tasks),
        "existing_count": len(existing_tasks),
        "skipped_count": skipped_count,
        "created_task_ids": [str(task.id) for task in created_tasks],
        "existing_task_ids": [str(task.id) for task in existing_tasks],
    }
    record_audit_event(
        AuditCommand(
            actor=_actor_for_admin(command.actor),
            action="admin_ops.reconciliation_break_tasks_synced",
            target_type="AdminTask",
            metadata=metadata,
        )
    )
    record_domain_event(
        DomainEventCommand(
            event_type="ReconciliationBreakTasksSynced",
            aggregate_type="AdminOps",
            aggregate_id=str(command.actor.pk),
            payload=metadata,
            idempotency_key=(
                "admin-ops:reconciliation-break-tasks-synced:"
                f"{command.actor.pk}:{synced_at.isoformat()}"
            ),
        )
    )
    return {
        "created_count": len(created_tasks),
        "existing_count": len(existing_tasks),
        "skipped_count": skipped_count,
        "tasks": [*created_tasks, *existing_tasks],
    }


def get_admin_operations_dashboard(command: GetAdminDashboardCommand) -> dict[str, Any]:
    _require_admin_actor(command.actor)
    as_of = command.as_of or now_utc()
    as_of_day = business_date(as_of)
    due_window_days = max(0, min(command.due_window_days, 60))
    queue_limit = max(1, min(command.queue_limit, 50))
    due_window_end = as_of_day + timedelta(days=due_window_days)

    currency_summaries: dict[str, dict[str, Any]] = {}
    queues: dict[str, list[dict[str, Any]]] = {
        "admin_tasks": [],
        "kyc_reviews": [],
        "bank_operations_pending": [],
        "withdrawals_requested": [],
        "forced_withdrawals_requested": [],
        "balance_ageing_actions": [],
        "funding_loans": [],
        "servicing_due": [],
        "loan_risk": [],
        "secondary_listing_approvals": [],
        "fx_settlement_deltas": [],
        "failed_emails": [],
        "reconciliation_breaks": [],
    }

    open_task_queryset = AdminTask.objects.exclude(status__in=TERMINAL_ADMIN_TASK_STATUSES)
    overdue_task_count = open_task_queryset.filter(due_at__lt=as_of).count()
    for task in open_task_queryset.select_related("assigned_admin").order_by(
        "due_at", "-created_at", "id"
    )[:queue_limit]:
        queues["admin_tasks"].append(
            _queue_item(
                kind="admin_task",
                item_id=str(task.id),
                title=task.title,
                status=task.status,
                priority=task.priority,
                due_at=task.due_at,
                object_type=task.related_object_type,
                object_id=task.related_object_id,
                metadata={
                    "task_type": task.task_type,
                    "assigned_admin_id": str(task.assigned_admin_id or ""),
                },
            )
        )

    kyc_case_model = _model("kyc_compliance", "KycVerificationCase")
    kyc_review_queryset = kyc_case_model.objects.filter(status__in=KYC_ADMIN_REVIEW_STATUSES)
    for case in kyc_review_queryset.order_by("-updated_at", "-created_at", "id")[:queue_limit]:
        queues["kyc_reviews"].append(
            _queue_item(
                kind="kyc_review",
                item_id=str(case.pk),
                title=f"KYC review required: {getattr(case, 'subject_reference', '')}",
                status=str(getattr(case, "status", "")),
                object_type="KycVerificationCase",
                object_id=str(case.pk),
                metadata={
                    "subject_type": str(getattr(case, "subject_type", "")),
                    "subject_reference": str(getattr(case, "subject_reference", "")),
                    "provider": str(getattr(case, "provider", "")),
                    "manual_review_required": bool(getattr(case, "manual_review_required", False)),
                },
            )
        )

    bank_operation_model = _model("ledger", "BankOperation")
    bank_exception_queryset = bank_operation_model.objects.filter(
        status__in=BANK_OPERATION_EXCEPTION_STATUSES
    ).select_related("currency")
    for row in (
        bank_exception_queryset.values("currency_id")
        .annotate(total=Sum("amount_minor"))
        .order_by("currency_id")
    ):
        summary = _currency_summary(currency_summaries, str(row["currency_id"]))
        summary["pending_bank_operation_minor"] = int(row["total"] or 0)
    for operation in bank_exception_queryset.order_by("-value_date", "-confirmed_at", "-id")[
        :queue_limit
    ]:
        queues["bank_operations_pending"].append(
            _queue_item(
                kind="bank_operation",
                item_id=str(operation.pk),
                title=f"{getattr(operation, 'operation_type', '')} pending reconciliation",
                status=str(getattr(operation, "status", "")),
                due_date=getattr(operation, "value_date", None),
                currency=_currency_code(operation),
                amount_minor=int(getattr(operation, "amount_minor", 0)),
                object_type=str(getattr(operation, "linked_object_type", "")),
                object_id=str(getattr(operation, "linked_object_id", "")),
                metadata={
                    "bank_reference": str(getattr(operation, "bank_reference", "")),
                    "payment_reference": str(getattr(operation, "payment_reference", "")),
                },
            )
        )

    withdrawal_model = _model("ledger", "InvestorWithdrawalRequest")
    requested_withdrawals = withdrawal_model.objects.filter(
        status=WITHDRAWAL_REQUESTED_STATUS
    ).select_related("currency")
    forced_withdrawals = requested_withdrawals.filter(is_forced=True)
    for row in (
        requested_withdrawals.values("currency_id")
        .annotate(total=Sum("amount_minor"))
        .order_by("currency_id")
    ):
        summary = _currency_summary(currency_summaries, str(row["currency_id"]))
        summary["pending_withdrawal_minor"] = int(row["total"] or 0)
    for row in (
        forced_withdrawals.values("currency_id")
        .annotate(total=Sum("amount_minor"))
        .order_by("currency_id")
    ):
        summary = _currency_summary(currency_summaries, str(row["currency_id"]))
        summary["forced_withdrawal_minor"] = int(row["total"] or 0)
    queued_withdrawals = list(requested_withdrawals.order_by("requested_at", "id")[:queue_limit])
    withdrawal_owners = {
        str(user.pk): user
        for user in get_user_model().objects.filter(
            id__in={request.investor_user_id for request in queued_withdrawals}
        )
    }
    for request in queued_withdrawals:
        is_forced = bool(getattr(request, "is_forced", False))
        request_metadata = cast(dict[str, Any], getattr(request, "metadata", {}) or {})
        owner = withdrawal_owners.get(str(request.investor_user_id))
        withdrawal_item_metadata: dict[str, Any] = {
            "investor_name": str(getattr(owner, "full_name", "") or ""),
            "investor_email": str(getattr(owner, "email", "") or ""),
            "investor_reference": str(getattr(owner, "investor_reference", "") or ""),
            "investor_user_id": str(getattr(request, "investor_user_id", "")),
            "destination_iban": str(getattr(request, "destination_iban", "")),
            "destination_account_name": str(getattr(request, "destination_account_name", "")),
            "is_forced": is_forced,
        }
        selection = request_metadata.get("destination_selection")
        if is_forced and isinstance(selection, dict):
            withdrawal_item_metadata["destination_reason"] = str(selection.get("reason", ""))
        revoked = request_metadata.get("destination_revoked")
        if isinstance(revoked, dict):
            withdrawal_item_metadata["destination_revoked"] = "IBAN revoked: " + str(
                revoked.get("reason", "")
            )
        item = _queue_item(
            kind="withdrawal_request",
            item_id=str(request.pk),
            title=(
                "Destination IBAN revoked: cancel this withdrawal"
                if isinstance(revoked, dict)
                else "Forced return awaiting bank execution"
                if is_forced
                else "Investor withdrawal awaiting bank execution"
            ),
            status=str(getattr(request, "status", "")),
            priority="high" if isinstance(revoked, dict) or is_forced else "",
            due_at=getattr(request, "requested_at", None),
            currency=_currency_code(request),
            amount_minor=int(getattr(request, "amount_minor", 0)),
            object_type="InvestorWithdrawalRequest",
            object_id=str(request.pk),
            metadata=withdrawal_item_metadata,
        )
        queues["withdrawals_requested"].append(item)
        if (
            getattr(request, "is_forced", False)
            and len(queues["forced_withdrawals_requested"]) < queue_limit
        ):
            queues["forced_withdrawals_requested"].append(item)

    balance_lot_model = _model("ledger", "InvestorBalanceLot")
    active_lots = balance_lot_model.objects.filter(available_amount_minor__gt=0).select_related(
        "currency"
    )
    balance_lots_overdue_count = 0
    balance_lots_penalty_mode_count = 0
    # Same rule as the ledger scan (18.4): day 56 last day, return requested on the return date.
    scheduler = BalanceScheduler()
    today = business_date(as_of)
    for lot in active_lots.only(
        "id",
        "investor_user_id",
        "currency",
        "status",
        "available_amount_minor",
        "investment_deadline_at",
        "withdrawal_deadline_at",
        "source_type",
        "return_after_days",
    ):
        lot_ref = cast(Any, lot)
        currency_code = _currency_code(lot)
        summary = _currency_summary(currency_summaries, currency_code)
        amount = int(lot_ref.available_amount_minor)
        summary["available_balance_minor"] += amount
        status = str(lot_ref.status)
        if status == BALANCE_AVAILABLE_STATUS:
            lot_schedule = scheduler.schedule(lot_ref)
            last_day = lot_schedule.last_day
            if today > last_day:
                summary["overdue_available_minor"] += amount
                balance_lots_overdue_count += 1
                if len(queues["balance_ageing_actions"]) < queue_limit:
                    queues["balance_ageing_actions"].append(
                        _queue_item(
                            kind="balance_lot_overdue",
                            item_id=str(lot.pk),
                            title=(
                                "Balance lot not invested by day "
                                f"{lot_schedule.return_after_days}: due back to the "
                                "investor's bank"
                            ),
                            status=status,
                            due_at=getattr(lot, "withdrawal_deadline_at", None),
                            currency=currency_code,
                            amount_minor=amount,
                            object_type="InvestorBalanceLot",
                            object_id=str(lot.pk),
                            metadata={
                                "investor_user_id": str(lot_ref.investor_user_id),
                                "source_type": str(lot_ref.source_type),
                                "investment_deadline_at": (
                                    lot_ref.investment_deadline_at.isoformat()
                                ),
                                "withdrawal_deadline_at": (
                                    lot_ref.withdrawal_deadline_at.isoformat()
                                ),
                                "return_date": lot_schedule.return_date.isoformat(),
                            },
                        )
                    )
            elif today == last_day:
                summary["withdraw_only_available_minor"] += amount
            else:
                summary["investable_available_minor"] += amount
        elif status == BALANCE_FROZEN_STATUS:
            summary["frozen_available_minor"] += amount
        elif status == BALANCE_PENALTY_MODE_STATUS:
            summary["penalty_mode_available_minor"] += amount
            balance_lots_penalty_mode_count += 1
            if len(queues["balance_ageing_actions"]) < queue_limit:
                queues["balance_ageing_actions"].append(
                    _queue_item(
                        kind="balance_lot_penalty_mode",
                        item_id=str(lot.pk),
                        title="Balance lot in penalty mode awaiting usable payout IBAN",
                        status=status,
                        due_at=getattr(lot, "withdrawal_deadline_at", None),
                        currency=currency_code,
                        amount_minor=amount,
                        object_type="InvestorBalanceLot",
                        object_id=str(lot.pk),
                        metadata={
                            "investor_user_id": str(lot_ref.investor_user_id),
                            "source_type": str(lot_ref.source_type),
                        },
                    )
                )

    loan_model = _model("loans", "Loan")
    funding_loans = loan_model.objects.filter(status__in=LOAN_FUNDING_STATUSES).select_related(
        "currency", "borrower"
    )
    for loan in funding_loans.order_by("funding_deadline", "id")[:queue_limit]:
        queues["funding_loans"].append(
            _queue_item(
                kind="funding_loan",
                item_id=str(loan.pk),
                title=str(getattr(loan, "title", "")),
                status=str(getattr(loan, "status", "")),
                due_date=getattr(loan, "funding_deadline", None),
                currency=_currency_code(loan),
                amount_minor=int(getattr(loan, "principal_minor", 0))
                - int(getattr(loan, "committed_principal_minor", 0)),
                object_type="Loan",
                object_id=str(loan.pk),
                metadata={
                    "principal_minor": int(getattr(loan, "principal_minor", 0)),
                    "committed_principal_minor": int(getattr(loan, "committed_principal_minor", 0)),
                    "borrower_id": str(getattr(loan, "borrower_id", "")),
                },
            )
        )

    risk_loans = loan_model.objects.filter(status__in=LOAN_RISK_STATUSES).select_related(
        "currency", "borrower"
    )
    for loan in risk_loans.order_by("status", "funding_deadline", "id")[:queue_limit]:
        queues["loan_risk"].append(
            _queue_item(
                kind="loan_risk",
                item_id=str(loan.pk),
                title=str(getattr(loan, "title", "")),
                status=str(getattr(loan, "status", "")),
                currency=_currency_code(loan),
                amount_minor=int(getattr(loan, "principal_minor", 0)),
                object_type="Loan",
                object_id=str(loan.pk),
                metadata={"borrower_id": str(getattr(loan, "borrower_id", ""))},
            )
        )

    servicing_due_count = 0
    servicing_overdue_count = 0
    servicing = _servicing_services()
    for loan in (
        loan_model.objects.filter(status__in=LOAN_SERVICING_STATUSES)
        .select_related("currency", "borrower")
        .order_by("first_payment_date", "id")[:1000]
    ):
        snapshot = servicing.get_loan_servicing_status_snapshot(
            loan=loan,
            as_of_date=as_of_day,
        )
        if snapshot.triggering_due_date is None:
            continue
        if snapshot.triggering_due_date <= due_window_end:
            servicing_due_count += 1
            if snapshot.triggering_due_date < as_of_day:
                servicing_overdue_count += 1
            if len(queues["servicing_due"]) < queue_limit:
                queues["servicing_due"].append(
                    _queue_item(
                        kind="servicing_due",
                        item_id=str(snapshot.triggering_installment_id),
                        title=f"Borrower repayment due: {getattr(loan, 'title', '')}",
                        status=str(snapshot.status),
                        due_date=snapshot.triggering_due_date,
                        currency=_currency_code(loan),
                        amount_minor=int(snapshot.outstanding_minor),
                        object_type="LoanInstallment",
                        object_id=str(snapshot.triggering_installment_id),
                        metadata={
                            "loan_id": str(loan.pk),
                            "loan_status": str(getattr(loan, "status", "")),
                            "days_past_due": int(snapshot.days_past_due),
                        },
                    )
                )

    secondary_listing_model = _model("secondary_market", "SecondaryMarketListing")
    secondary_approval_queryset = secondary_listing_model.objects.filter(
        status=SECONDARY_APPROVAL_REQUESTED_STATUS
    ).select_related("loan", "currency")
    for listing in secondary_approval_queryset.order_by("created_at", "id")[:queue_limit]:
        listing_title = str(getattr(listing.loan, "title", ""))
        queues["secondary_listing_approvals"].append(
            _queue_item(
                kind="secondary_listing_approval",
                item_id=str(listing.pk),
                title=f"Secondary-market listing requires approval: {listing_title}",
                status=str(getattr(listing, "status", "")),
                currency=_currency_code(listing),
                amount_minor=int(getattr(listing, "current_principal_minor", 0)),
                object_type="SecondaryMarketListing",
                object_id=str(listing.pk),
                metadata={
                    "loan_id": str(getattr(listing, "loan_id", "")),
                    "loan_status_at_listing": str(getattr(listing, "loan_status_at_listing", "")),
                    "days_past_due": int(getattr(listing, "days_past_due", 0)),
                    "risk_acknowledgement_required": bool(
                        getattr(listing, "risk_acknowledgement_required", False)
                    ),
                },
            )
        )

    fx_exchange_model = _model("fx", "FxExchange")
    unsettled_fx = fx_exchange_model.objects.filter(settlement_links__isnull=True)
    for row in (
        unsettled_fx.values("source_currency_id", "target_currency_id")
        .annotate(
            count=Count("id"),
            sold=Sum("source_amount_minor"),
            bought=Sum("gross_target_amount_minor"),
            credited=Sum("target_amount_minor"),
            fees=Sum("fee_minor"),
        )
        .order_by("source_currency_id", "target_currency_id")
    ):
        source_currency = str(row["source_currency_id"])
        target_currency = str(row["target_currency_id"])
        sold = int(row["sold"] or 0)
        bought = int(row["bought"] or 0)
        fees = int(row["fees"] or 0)
        _currency_summary(currency_summaries, source_currency)["fx_unsettled_sold_minor"] += sold
        target_summary = _currency_summary(currency_summaries, target_currency)
        target_summary["fx_unsettled_bought_minor"] += bought
        target_summary["fx_unsettled_fee_minor"] += fees
        queues["fx_settlement_deltas"].append(
            _queue_item(
                kind="fx_settlement_delta",
                item_id=f"{source_currency}-{target_currency}",
                title=f"Unsettled FX {source_currency}/{target_currency}",
                currency=source_currency,
                amount_minor=sold,
                object_type="FxExchange",
                metadata={
                    "source_currency": source_currency,
                    "target_currency": target_currency,
                    "exchange_count": int(row["count"] or 0),
                    "source_sold_minor": sold,
                    "gross_target_bought_minor": bought,
                    "target_credited_minor": int(row["credited"] or 0),
                    "fees_minor": fees,
                },
            )
        )
    queues["fx_settlement_deltas"] = queues["fx_settlement_deltas"][:queue_limit]

    outbox_model = _model("platform_core", "OutboxMessage")
    failed_email_queryset = outbox_model.objects.filter(
        status=OUTBOX_DEAD_LETTER_STATUS,
        topic__startswith="email.",
    )
    for message in failed_email_queryset.order_by("-updated_at", "-created_at", "id")[:queue_limit]:
        queues["failed_emails"].append(
            _queue_item(
                kind="failed_email",
                item_id=str(message.pk),
                title=f"Failed email delivery: {getattr(message, 'topic', '')}",
                status=str(getattr(message, "status", "")),
                due_at=getattr(message, "next_attempt_at", None),
                object_type="OutboxMessage",
                object_id=str(message.pk),
                metadata={
                    "topic": str(getattr(message, "topic", "")),
                    "attempts": int(getattr(message, "attempts", 0)),
                    "last_error": str(getattr(message, "last_error", ""))[:500],
                },
            )
        )

    reconciliation_model = _model("ledger", "ReconciliationSnapshot")
    reconciliation_break_count = 0
    for snapshot in (
        reconciliation_model.objects.select_related("currency")
        .order_by("-as_of_date", "-created_at", "-id")
        .all()
    ):
        break_signals = _reconciliation_break_signals(snapshot)
        if not break_signals:
            continue
        reconciliation_break_count += 1
        if len(queues["reconciliation_breaks"]) >= queue_limit:
            continue
        snapshot_metadata = cast(dict[str, Any], getattr(snapshot, "metadata", {}) or {})
        queues["reconciliation_breaks"].append(
            _queue_item(
                kind="reconciliation_break",
                item_id=str(snapshot.pk),
                title="Ledger/bank reconciliation exception",
                status="break",
                due_date=getattr(snapshot, "as_of_date", None),
                currency=_currency_code(snapshot),
                amount_minor=int(getattr(snapshot, "reconciliation_difference_minor", 0)),
                object_type="ReconciliationSnapshot",
                object_id=str(snapshot.pk),
                metadata={
                    "break_signals": break_signals,
                    "account_sign_anomaly_count": len(
                        snapshot_metadata.get("account_sign_anomalies") or []
                    ),
                    "investor_balance_integrity_break_count": len(
                        snapshot_metadata.get("investor_balance_integrity_breaks") or []
                    ),
                    "bank_stated_balance_minor": int(
                        getattr(snapshot, "bank_stated_balance_minor", 0)
                    ),
                    "investor_balance_liability_minor": int(
                        getattr(snapshot, "investor_balance_liability_minor", 0)
                    ),
                    "bank_to_collection_cash_difference_minor": int(
                        snapshot_metadata.get("bank_to_collection_cash_difference_minor") or 0
                    ),
                },
            )
        )

    summary = {
        "admin_tasks_open": open_task_queryset.count(),
        "admin_tasks_overdue": overdue_task_count,
        "kyc_review_required": kyc_review_queryset.count(),
        "bank_operations_pending": bank_exception_queryset.count(),
        "withdrawals_requested": requested_withdrawals.count(),
        "forced_withdrawals_requested": forced_withdrawals.count(),
        "published_loans": funding_loans.filter(status="published").count(),
        "funding_close_failed_loans": funding_loans.filter(status="funding_close_failed").count(),
        "late_loans": risk_loans.filter(status="late").count(),
        "defaulted_loans": risk_loans.filter(status="defaulted").count(),
        "written_off_loans": risk_loans.filter(status="written_off").count(),
        "repayments_due_in_window": servicing_due_count,
        "repayments_overdue": servicing_overdue_count,
        "secondary_listing_approvals": secondary_approval_queryset.count(),
        "fx_unsettled_exchanges": unsettled_fx.count(),
        "failed_email_messages": failed_email_queryset.count(),
        "reconciliation_breaks": reconciliation_break_count,
        "balance_lots_overdue": balance_lots_overdue_count,
        "balance_lots_penalty_mode": balance_lots_penalty_mode_count,
    }

    return {
        "as_of": as_of,
        "as_of_date": as_of_day,
        "due_window_days": due_window_days,
        "queue_limit": queue_limit,
        "summary": summary,
        "currency_summaries": sorted(currency_summaries.values(), key=lambda row: row["currency"]),
        "queues": queues,
    }


ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE = "InvestorSupportRequest"


@transaction.atomic
def open_account_closure_request_task(command: OpenAccountClosureRequestTaskCommand) -> AdminTask:
    """One account access review task per closure request (U33-DEC-28, ACC-DEC-006).

    The team checks balances, investments, pending orders, payments and compliance before it
    closes the account; the investor gets a separate email when the account is closed.
    """
    existing = (
        AdminTask.objects.select_for_update()
        .filter(
            task_type=AdminTaskType.ACCOUNT_ACCESS_REVIEW,
            related_object_type=ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE,
            related_object_id=command.support_request_id,
        )
        .first()
    )
    if existing is not None:
        return existing
    notes_lines = [
        f"Account closure request {command.reference}.",
        f"Investor: {command.investor_label}",
        f"Investor user ID: {command.investor_user_id}",
        "Check balances, running investments, open orders and listings, pending payments "
        "and open KYC/compliance items before closing (ACC-DEC-006). Tell the investor by "
        "email when the account is closed; receiving the request did not close it.",
    ]
    if command.message.strip():
        notes_lines.append(f"Message from the investor: {command.message.strip()}")
    notes = "\n".join(notes_lines)
    task = AdminTask.objects.create(
        task_type=AdminTaskType.ACCOUNT_ACCESS_REVIEW,
        title=f"Account closure request {command.reference}"[:255],
        priority=AdminTaskPriority.NORMAL,
        status=AdminTaskStatus.OPEN,
        created_by=cast(Any, command.requested_by),
        due_at=now_utc(),
        notes=notes,
        related_object_type=ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE,
        related_object_id=command.support_request_id,
    )
    metadata = {
        "task_type": task.task_type,
        "status": task.status,
        "related_object_type": ACCOUNT_CLOSURE_REQUEST_RELATED_OBJECT_TYPE,
        "related_object_id": command.support_request_id,
        "reference": command.reference,
        "investor_user_id": command.investor_user_id,
    }
    _record_task_event(
        task=task,
        actor=command.requested_by,
        event_type=AdminTaskEventType.CREATED,
        new_status=task.status,
        note=notes,
        metadata=metadata,
    )
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(command.requested_by),
            action="admin_task.account_closure_requested",
            target_type="AdminTask",
            target_id=str(task.id),
            metadata=metadata,
        )
    )
    return task

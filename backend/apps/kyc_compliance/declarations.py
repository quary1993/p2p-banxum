# IP of Webby-Soft SRL.
"""Investor declarations, compliance reviews and re-verification dates (18.10, Q12, U33-DEC-27).

- An investor submits a declaration in registration or in Settings; each submission is a new
  version (append-only). Q12 answers open a necessary review.
- ``investment_block`` is the one check every investment path calls (primary order and allocation,
  Loan Originator claim purchase, resale purchase): no declaration yet, a necessary open review, or
  a re-verification date that has passed. Withdrawals, documents and existing investments are
  never blocked.
- Compliance (role ``compliance`` or ``compliance_deputy``) closes reviews, asks for more
  information, opens a review by hand and sets re-verification dates. A daily job sends the
  notices 30 and 7 days before the date.
- The admin task of a necessary review mirrors the review: it cannot be closed alone
  (``admin_ops`` refuses it), it opens again when a new trigger joins the review, and the daily
  job opens it again if it is closed while the review is open (``sync_review_tasks``).
- Answers that compliance already cleared open no new review: a declaration with the same
  answers as the version of the last closed necessary review is only a new version.
- When a necessary review closes, the investor gets one email and one portal notice, with the
  message of compliance when there is one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from importlib import import_module
from typing import Any, cast

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Model

from backend.apps.kyc_compliance.models import (
    ComplianceReview,
    ComplianceReviewStatus,
    InvestorDeclaration,
    InvestorReverification,
)
from backend.apps.platform_core.domain import declarations as rules
from backend.apps.platform_core.domain.access import (
    actor_ref_for_user,
    has_lender_role,
    is_admin_actor,
    is_superadmin_actor,
)
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.services.audit import AuditCommand, record_audit_event
from backend.apps.platform_core.services.events import OutboxCommand, enqueue_outbox_message
from backend.apps.platform_core.services.investor_notices import (
    InvestorNotice,
    enqueue_investor_notice,
)

BLOCK_NO_DECLARATION = "declaration_missing"
BLOCK_REVIEW_OPEN = "compliance_review_open"
BLOCK_REVERIFICATION_DUE = "reverification_due"

# Investor GTC v3.37 clause 22.2 (owner decision 2026-12-07): a project secured on Swiss real
# property is open (first purchase and resale) only to investors whose declared tax residence
# is Switzerland. No exceptions in this version.
SWISS_TAX_RESIDENTS_ONLY_MESSAGE = (
    "This project is open only to investors whose tax residence is Switzerland, because its "
    "security is Swiss real estate. Your country of tax residence is in Settings > Declarations."
)
TAX_RESIDENCE_MISSING_MESSAGE = (
    "This project is open only to investors whose tax residence is Switzerland. Add your country "
    "of tax residence in Settings > Declarations."
)

BLOCK_MESSAGES = {
    # QA 2026-12-04: the block stops the investment that the investor confirms now (Review &
    # sign, an order, a resale purchase), so the text names this investment.
    BLOCK_NO_DECLARATION: (
        "Complete your declarations (Settings > Declarations) to confirm this investment."
    ),
    BLOCK_REVIEW_OPEN: (
        "Our compliance team is reviewing your declarations. You can invest again when the "
        "review is closed. Your account, documents and investments stay available."
    ),
    BLOCK_REVERIFICATION_DUE: (
        "Your re-verification date has passed. Update your details to invest again; you can "
        "still withdraw your money."
    ),
}


class DeclarationsError(ValueError):
    """A declaration or compliance action that cannot be done, with a message to show."""


class DeclarationsPermissionError(PermissionError):
    pass


class DeclarationVersionConflict(DeclarationsError):
    """The declaration changed after the officer read the file."""


class InvestmentComplianceBlock(ValueError):
    """Raised by investment paths when ``investment_block`` returns a reason."""

    def __init__(self, reason: str) -> None:
        super().__init__(BLOCK_MESSAGES[reason])
        self.reason = reason


def _is_compliance(actor: Model) -> bool:
    return is_admin_actor(actor) and rules.has_staff_role(actor, rules.COMPLIANCE_ROLES)


def _require_compliance(actor: Model) -> None:
    if not _is_compliance(actor):
        raise DeclarationsPermissionError(
            "Only the compliance role or its deputy can do this (granted by a superadmin)."
        )


def _audit(actor: Model, action: str, target: Any, metadata: dict[str, Any]) -> None:
    record_audit_event(
        AuditCommand(
            actor=actor_ref_for_user(actor),
            action=action,
            target_type=type(target).__name__,
            target_id=str(target.pk),
            metadata=metadata,
        )
    )


# Investor side ------------------------------------------------------------------------------


def latest_declaration(user_id: Any) -> InvestorDeclaration | None:
    return InvestorDeclaration.objects.filter(user_id=user_id).order_by("-version").first()


def open_necessary_review(user_id: Any) -> ComplianceReview | None:
    return (
        ComplianceReview.objects.filter(user_id=user_id, necessary=True)
        .exclude(status=ComplianceReviewStatus.CLOSED)
        .order_by("created_at")
        .first()
    )


def current_reverification(user_id: Any) -> InvestorReverification | None:
    return (
        InvestorReverification.objects.filter(
            user_id=user_id, completed_at__isnull=True, replaced_at__isnull=True
        )
        .order_by("-created_at")
        .first()
    )


def investment_block(user: Any, *, on: date | None = None) -> str | None:
    """Why this investor cannot make a new investment now, or None (18.10)."""
    if not getattr(settings, "COMPLIANCE_DECLARATIONS_REQUIRED", True):
        return None
    user_id = getattr(user, "pk", None)
    if user_id is None:
        return None
    if latest_declaration(user_id) is None:
        return BLOCK_NO_DECLARATION
    if open_necessary_review(user_id) is not None:
        return BLOCK_REVIEW_OPEN
    reverification = current_reverification(user_id)
    today = on or business_date(now_utc())
    if reverification is not None and reverification.due_date < today:
        return BLOCK_REVERIFICATION_DUE
    return None


def tax_residence_country(user: Any) -> str:
    """The country of tax residence of the investor's latest declaration ("" when none)."""
    user_id = getattr(user, "pk", None)
    declaration = latest_declaration(user_id) if user_id is not None else None
    return str(declaration.tax_residence_country or "") if declaration is not None else ""


def loan_residence_block(user: Any, loan: Any) -> str | None:
    """Why this investor cannot invest in this loan because of its tax residence, or None."""
    if not bool(getattr(loan, "swiss_tax_residents_only", False)):
        return None
    country = tax_residence_country(user)
    if not country:
        return TAX_RESIDENCE_MISSING_MESSAGE
    if country != "CH":
        return SWISS_TAX_RESIDENTS_ONLY_MESSAGE
    return None


class LoanResidenceBlock(ValueError):
    """Raised by investment paths when ``loan_residence_block`` returns a message."""


def assert_can_invest_in_loan(user: Any, loan: Any) -> None:
    message = loan_residence_block(user, loan)
    if message is not None:
        raise LoanResidenceBlock(message)


def assert_can_invest(user: Any) -> None:
    reason = investment_block(user)
    if reason is not None:
        raise InvestmentComplianceBlock(reason)


def lock_investor(user_id: Any) -> Any:
    """Audit S7-2: the investor's user row is the one lock between compliance changes (new
    declaration, review opened or decided, re-verification set or completed) and the final step
    of a new investment."""
    return get_user_model().objects.select_for_update().filter(pk=user_id).first()


def assert_can_invest_locked(user: Any) -> None:
    """Audit S7-2: lock the investor row, then check the block again, inside the transaction
    that reserves or moves the money (after the loan and regime locks)."""
    if not getattr(settings, "COMPLIANCE_DECLARATIONS_REQUIRED", True):
        return
    lock_investor(getattr(user, "pk", None))
    assert_can_invest(user)


def _require_investor_target(investor_id: Any) -> Any:
    """Audit S7-6: a compliance action targets an investor account (locked)."""
    investor = lock_investor(investor_id)
    if investor is None or not has_lender_role(investor):
        raise DeclarationsError("This account is not an investor account.")
    return investor


def _event(kind: str, **values: Any) -> dict[str, Any]:
    return {"type": kind, "at": now_utc().isoformat(), **values}


def _same_text(value: Any) -> str:
    """Text for a comparison of two answers: spacing and letter case do not make a new answer."""
    return " ".join(str(value or "").split()).casefold()


def _answer_fingerprint(source: Any) -> tuple[Any, ...]:
    """All the answers of one declaration (validated answers or a stored version).

    The country of tax residence (Investor GTC v3.37 clause 22.2, 2026-12-07) is not a review
    answer: it only opens or closes the Swiss-only projects. A change of it alone opens no new
    review.
    """
    company = dict(getattr(source, "company_details", None) or {})
    return (
        str(source.subject_type),
        bool(source.beneficial_owner_is_self),
        _same_text(source.beneficial_owner_name),
        tuple(sorted(str(item) for item in source.sources_of_funds)),
        _same_text(source.savings_origin),
        _same_text(source.source_other_text),
        str(source.pep_status),
        _same_text(source.pep_person),
        _same_text(source.pep_relation),
        _same_text(source.pep_function),
        _same_text(source.pep_country),
        str(source.yearly_volume_band),
        tuple(sorted((str(key), _same_text(value)) for key, value in company.items())),
    )


def last_closed_necessary_review(user_id: Any) -> ComplianceReview | None:
    return (
        ComplianceReview.objects.filter(
            user_id=user_id, necessary=True, status=ComplianceReviewStatus.CLOSED
        )
        .select_related("declaration")
        .order_by("-closed_at", "-created_at")
        .first()
    )


def _review_that_cleared(
    user_id: Any, answers: rules.DeclarationAnswers, previous: InvestorDeclaration | None
) -> ComplianceReview | None:
    """The last closed necessary review, when compliance closed it on these same answers.

    A new version with unchanged answers then opens no new review: compliance decided on
    exactly this file. Any changed answer, or a review closed on other answers, gives None and
    the Q12 triggers open a review as usual. The re-verification date stays the tool for a
    later check of unchanged answers.
    """
    fingerprint = _answer_fingerprint(answers)
    if previous is None or _answer_fingerprint(previous) != fingerprint:
        return None
    review = last_closed_necessary_review(user_id)
    if review is None or review.declaration is None:
        return None
    if _answer_fingerprint(review.declaration) != fingerprint:
        return None
    return review


REVIEW_TASK_TYPE = "compliance_review"
REVIEW_TASK_RELATED_TYPE = "ComplianceReview"


def _open_review_task(review: ComplianceReview, *, actor: Model) -> bool:
    """Audit step 7 (D3): one admin task and one email to the compliance team when a
    necessary review opens; later triggers update the same task.

    The task mirrors the review. A task that was closed while the review is open opens again
    here (with a new email), so an open necessary review is never without an open task.
    Returns True when the task was opened or opened again.
    """
    user = cast(Any, review.user)
    reasons = ", ".join(rules.TRIGGER_LABELS.get(t, t) for t in review.triggers or []) or "manual"
    admin_ops: Any = import_module("backend.apps.admin_ops.services")
    task_key = {
        "task_type": REVIEW_TASK_TYPE,
        "related_object_type": REVIEW_TASK_RELATED_TYPE,
        "related_object_id": str(review.id),
    }
    opened_again = admin_ops.find_related_admin_task(**task_key) is not None
    task, opened = admin_ops.ensure_related_admin_task(
        actor=actor,
        **task_key,
        title=f"Compliance review: {user.full_name}",
        priority="high",
        notes=(
            f"Reasons: {reasons}. New investments of this investor wait for the review. "
            "Decide the review in this task or in Compliance > Declaration reviews. This task "
            "closes when the review is closed."
        ),
        raised_by_platform=True,
        reopen_closed=True,
    )
    if not opened:
        return False
    brand = settings.PLATFORM_BRAND_NAME
    recipient = str(
        getattr(settings, "COMPLIANCE_ALERT_EMAIL", "")
        or getattr(settings, "OPERATIONS_ALERT_EMAIL", "")
        or "hq@banxum.com"
    ).strip()
    if opened_again:
        key = f"email:compliance-review-opened:{review.id}:again:{task.updated_at.isoformat()}"
        subject = f"{brand} compliance review is still open"
        headline = "A compliance review is still open"
        body = (
            f"The necessary compliance review of investor {user.full_name} ({review.user_id}) "
            f"is still open, but its admin task was closed. The task is open again. Reasons: "
            f"{reasons}. New investments of this investor wait for the review. Open the admin "
            "console, Tasks or Compliance, and close the review."
        )
    else:
        key = f"email:compliance-review-opened:{review.id}"
        subject = f"{brand} compliance review opened"
        headline = "A compliance review was opened"
        body = (
            f"A necessary compliance review was opened for investor {user.full_name} "
            f"({review.user_id}). Reasons: {reasons}. New investments of this investor "
            "wait for the review. Open the admin console, Compliance."
        )
    enqueue_outbox_message(
        OutboxCommand(
            idempotency_key=key,
            topic="email.compliance_review_opened",
            payload={
                "email": recipient,
                "subject": subject,
                "notice_label": "Compliance alert",
                "headline": headline,
                "status_label": "Review needed",
                "status_tone": "warning",
                "body_text": body,
            },
        )
    )
    return True


def sync_review_tasks() -> list[str]:
    """Daily job: every open necessary review has an open admin task.

    The investment block reads the review, so a review without an open task would block the
    investor with nothing in the queue (tasks closed by hand before the task guard, or a task
    that was never created). Returns the ids of the reviews whose task was opened (again).
    """
    opened: list[str] = []
    rows = list(
        ComplianceReview.objects.filter(necessary=True)
        .exclude(status=ComplianceReviewStatus.CLOSED)
        .order_by("created_at")
        .values_list("id", "user_id")
    )
    for review_id, user_id in rows:
        with transaction.atomic():
            # The same lock as a decision or a new declaration (audit S7-2), then the review.
            lock_investor(user_id)
            review = (
                ComplianceReview.objects.select_related("user")
                .filter(pk=review_id, necessary=True)
                .exclude(status=ComplianceReviewStatus.CLOSED)
                .first()
            )
            if review is None:
                continue
            # The platform acts for the review; the task keeps the investor as its author.
            if _open_review_task(review, actor=cast(Model, review.user)):
                opened.append(str(review.id))
    return opened


@dataclass(frozen=True)
class SubmitDeclarationCommand:
    actor: Model
    data: dict[str, Any] = field(default_factory=dict)


def declaration_subject_for(user: Any) -> str:
    """Audit S7-1: the declaration subject follows the account type, never the request: a
    company representative declares for the company, a private investor as a person."""
    if str(getattr(user, "account_type", "")) == "legal_entity_lender_representative":
        return rules.SUBJECT_COMPANY
    return rules.SUBJECT_PERSON


def submit_declaration(command: SubmitDeclarationCommand) -> InvestorDeclaration:
    actor = cast(Any, command.actor)
    if not has_lender_role(actor):
        raise DeclarationsPermissionError("Only an investor account submits declarations.")
    expected_subject = declaration_subject_for(actor)
    given_subject = str(command.data.get("subject_type") or "").strip()
    if given_subject and given_subject != expected_subject:
        raise DeclarationsError(
            "A company account declares for the company."
            if expected_subject == rules.SUBJECT_COMPANY
            else "A private investor account declares as a private person."
        )
    try:
        answers = rules.validate_declaration({**command.data, "subject_type": expected_subject})
    except rules.DeclarationError as exc:
        raise DeclarationsError(str(exc)) from exc
    triggers = rules.review_triggers(answers)
    with transaction.atomic():
        # Serialize the versions of one investor.
        get_user_model().objects.select_for_update().filter(pk=actor.pk).first()
        previous = latest_declaration(actor.pk)
        declaration = InvestorDeclaration.objects.create(
            user_id=actor.pk,
            version=previous.version + 1 if previous else 1,
            subject_type=answers.subject_type,
            beneficial_owner_is_self=answers.beneficial_owner_is_self,
            beneficial_owner_name=answers.beneficial_owner_name,
            sources_of_funds=list(answers.sources_of_funds),
            savings_origin=answers.savings_origin,
            source_other_text=answers.source_other_text,
            pep_status=answers.pep_status,
            pep_person=answers.pep_person,
            pep_relation=answers.pep_relation,
            pep_function=answers.pep_function,
            pep_country=answers.pep_country,
            yearly_volume_band=answers.yearly_volume_band,
            company_details=dict(answers.company_details),
            tax_residence_country=answers.tax_residence_country,
            review_triggers=list(triggers),
            submitted_at=now_utc(),
        )
        review = open_necessary_review(actor.pk)
        # The same answers that compliance already cleared open no new review.
        cleared_by = (
            _review_that_cleared(actor.pk, answers, previous)
            if triggers and review is None
            else None
        )
        event = _event(
            "declaration",
            declaration_id=str(declaration.id),
            version=declaration.version,
            triggers=list(triggers),
        )
        if review is not None and (
            triggers or review.status == ComplianceReviewStatus.MORE_INFORMATION
        ):
            # Audit step 7 (D4, D5): the declaration joins the review (each version kept in
            # the history); an answer to a request for information puts it back to open.
            review.declaration = declaration
            review.triggers = sorted(set(review.triggers) | set(triggers))
            review.trigger_events = [*list(review.trigger_events or []), event]
            if review.status == ComplianceReviewStatus.MORE_INFORMATION:
                review.status = ComplianceReviewStatus.OPEN
            review.save(
                update_fields=["declaration", "triggers", "trigger_events", "status", "updated_at"]
            )
            _open_review_task(review, actor=actor)
        elif triggers and cleared_by is None:
            review = ComplianceReview.objects.create(
                user_id=actor.pk,
                declaration=declaration,
                triggers=list(triggers),
                necessary=True,
                opened_reason="Declaration answers that need a review (Q12).",
                trigger_events=[event],
            )
            _open_review_task(review, actor=actor)
        metadata: dict[str, Any] = {"version": declaration.version, "triggers": list(triggers)}
        if cleared_by is not None:
            # Evidence of why these triggers opened no review.
            metadata["no_new_review"] = "same_answers_as_closed_review"
            metadata["closed_review_id"] = str(cleared_by.id)
            metadata["reviewed_version"] = cast(Any, cleared_by.declaration).version
        _audit(actor, "compliance.declaration_submitted", declaration, metadata)
    return cast(InvestorDeclaration, declaration)


def declaration_payload(declaration: InvestorDeclaration) -> dict[str, Any]:
    return {
        "id": str(declaration.id),
        "version": declaration.version,
        "subject_type": declaration.subject_type,
        "beneficial_owner_is_self": declaration.beneficial_owner_is_self,
        "beneficial_owner_name": declaration.beneficial_owner_name,
        "sources_of_funds": list(declaration.sources_of_funds),
        "savings_origin": declaration.savings_origin,
        "source_other_text": declaration.source_other_text,
        "pep_status": declaration.pep_status,
        "pep_person": declaration.pep_person,
        "pep_relation": declaration.pep_relation,
        "pep_function": declaration.pep_function,
        "pep_country": declaration.pep_country,
        "yearly_volume_band": declaration.yearly_volume_band,
        "company_details": dict(declaration.company_details or {}),
        "tax_residence_country": declaration.tax_residence_country,
        "review_triggers": list(declaration.review_triggers or []),
        "submitted_at": declaration.submitted_at.isoformat(),
    }


def investor_compliance_status(user: Any) -> dict[str, Any]:
    """What the investor sees in Settings > Declarations and before investing."""
    user_id = user.pk
    declaration = latest_declaration(user_id)
    review = open_necessary_review(user_id)
    reverification = current_reverification(user_id)
    block = investment_block(user)
    return {
        "declaration": declaration_payload(declaration) if declaration is not None else None,
        "review_open": review is not None,
        "review_status": str(review.status) if review is not None else None,
        "review_message": review.investor_message if review is not None else "",
        "reverification_due_date": (
            reverification.due_date.isoformat() if reverification is not None else None
        ),
        "investment_block": block,
        "investment_block_message": BLOCK_MESSAGES[block] if block else "",
        # Audit S7-1: the declaration this account gives (from its account type).
        "declaration_subject": declaration_subject_for(user),
    }


# Compliance side ----------------------------------------------------------------------------


def review_payload(review: ComplianceReview) -> dict[str, Any]:
    user = cast(Any, review.user)
    return {
        "id": str(review.id),
        "investor_id": str(review.user_id),
        "investor_name": str(user.full_name),
        "investor_email": str(user.email),
        "declaration_version": review.declaration.version if review.declaration else None,
        "triggers": list(review.triggers or []),
        "trigger_labels": [rules.TRIGGER_LABELS.get(t, t) for t in review.triggers or []],
        "necessary": review.necessary,
        "status": str(review.status),
        "opened_reason": review.opened_reason,
        "investor_message": review.investor_message,
        "outcome_note": review.outcome_note,
        "created_at": review.created_at.isoformat(),
        "closed_at": review.closed_at.isoformat() if review.closed_at else None,
    }


def list_reviews(*, actor: Model, status: str | None = None) -> list[dict[str, Any]]:
    _require_compliance(actor)
    queryset = ComplianceReview.objects.select_related("user", "declaration")
    if status == "open":
        queryset = queryset.exclude(status=ComplianceReviewStatus.CLOSED)
    elif status:
        queryset = queryset.filter(status=status)
    return [review_payload(review) for review in queryset.order_by("-created_at")[:200]]


def investor_compliance_file(*, actor: Model, investor_id: str) -> dict[str, Any]:
    _require_compliance(actor)
    declarations = InvestorDeclaration.objects.filter(user_id=investor_id).order_by("-version")
    reviews = ComplianceReview.objects.filter(user_id=investor_id).select_related(
        "user", "declaration"
    )
    reverifications = InvestorReverification.objects.filter(user_id=investor_id)
    return {
        "investor_id": investor_id,
        "declarations": [declaration_payload(item) for item in declarations],
        "reviews": [review_payload(item) for item in reviews.order_by("-created_at")],
        "reverifications": [
            {
                "id": str(item.id),
                "due_date": item.due_date.isoformat(),
                "reason": item.reason,
                "notices_sent": list(item.notices_sent or []),
                "completed_at": item.completed_at.isoformat() if item.completed_at else None,
                "replaced_at": item.replaced_at.isoformat() if item.replaced_at else None,
            }
            for item in reverifications.order_by("-created_at")
        ],
    }


@dataclass(frozen=True)
class OpenReviewCommand:
    actor: Model
    investor_id: str
    reason: str
    necessary: bool = True


def open_review(command: OpenReviewCommand) -> ComplianceReview:
    """Compliance opens a review by hand (cases other than the Q12 triggers)."""
    _require_compliance(command.actor)
    reason = command.reason.strip()
    if len(reason) < 5:
        raise DeclarationsError("Give the reason for the review.")
    with transaction.atomic():
        _require_investor_target(command.investor_id)
        event = _event(
            "manual",
            reason=reason,
            necessary=command.necessary,
            by_user_id=str(cast(Any, command.actor).pk),
        )
        existing = open_necessary_review(command.investor_id) if command.necessary else None
        if existing is not None:
            # Audit S7-6: one unresolved necessary review per investor; a manual trigger joins it.
            existing.triggers = sorted(set(existing.triggers or []) | {"manual"})
            existing.trigger_events = [*list(existing.trigger_events or []), event]
            existing.save(update_fields=["triggers", "trigger_events", "updated_at"])
            _audit(command.actor, "compliance.review_joined", existing, {"reason": reason})
            _open_review_task(existing, actor=command.actor)
            return existing
        review = ComplianceReview.objects.create(
            user_id=command.investor_id,
            declaration=latest_declaration(command.investor_id),
            triggers=["manual"],
            necessary=command.necessary,
            opened_reason=reason,
            opened_by_user_id=cast(Any, command.actor).pk,
            assigned_to_user_id=cast(Any, command.actor).pk,
            trigger_events=[event],
        )
        _audit(command.actor, "compliance.review_opened", review, {"reason": reason})
        if command.necessary:
            _open_review_task(review, actor=command.actor)
    return review


def _notify_review_closed(review: ComplianceReview, *, message: str) -> None:
    """One email and one portal notice to the investor when a review closes.

    A necessary review paused the investor's new investments, so the investor always hears
    that it is closed. A nonblocking review also sends a closing notice if compliance has
    contacted the investor. Called inside the decision's transaction.
    """
    if not review.necessary and not (message or review.investor_message):
        return
    brand = settings.PLATFORM_BRAND_NAME
    remaining = investment_block(review.user)
    if not review.necessary:
        status_text = "Our compliance team completed a review of your declarations."
        headline, status_label, tone = "Review completed", "Information", "info"
    elif remaining is None:
        status_text = (
            "Our compliance team completed the review of your declarations. "
            "The investment restriction for this review has been lifted."
        )
        headline, status_label, tone = (
            "Declaration review completed",
            "Review completed",
            "confirmation",
        )
    else:
        status_text = (
            "Our compliance team completed the review of your declarations. "
            + BLOCK_MESSAGES[remaining]
        )
        headline, status_label, tone = "Review completed", "Action needed", "warning"
    body = status_text
    if message:
        body += f"\n\nMessage from our compliance team:\n{message}"
    enqueue_investor_notice(
        InvestorNotice(
            investor_user_id=str(review.user_id),
            topic="email.compliance_review_closed",
            idempotency_key=f"email:compliance-review-closed:{review.id}",
            subject=f"{brand}: the review of your declarations is complete",
            body_text=body,
            template_key="compliance.review_closed.v1",
            headline=headline,
            status_label=status_label,
            status_tone=tone,
            metadata={
                "review_id": str(review.id),
                # The tone of the portal notice.
                "category": "positive" if review.necessary and remaining is None else "neutral",
            },
        )
    )


@dataclass(frozen=True)
class DecideReviewCommand:
    actor: Model
    review_id: str
    decision: str  # "close" | "more_information"
    expected_declaration_version: int | None
    note: str = ""
    # Required for "more_information"; optional for "close" (sent with the closing notice).
    investor_message: str = ""


def decide_review(command: DecideReviewCommand) -> ComplianceReview:
    _require_compliance(command.actor)
    with transaction.atomic():
        investor_id = (
            ComplianceReview.objects.filter(pk=command.review_id)
            .values_list("user_id", flat=True)
            .first()
        )
        if investor_id is None:
            raise DeclarationsError("This review does not exist.")
        lock_investor(investor_id)
        review = ComplianceReview.objects.select_for_update().get(pk=command.review_id)
        if review.status == ComplianceReviewStatus.CLOSED:
            raise DeclarationsError("This review is already closed.")
        newest = latest_declaration(investor_id)
        if (newest.version if newest else None) != command.expected_declaration_version:
            raise DeclarationVersionConflict(
                "The declaration changed. Reload the file and review the current answers."
            )
        actor_id = cast(Any, command.actor).pk
        close_message = ""
        reviewed_version: int | None = None
        if command.decision == "close":
            if len(command.note.strip()) < 5:
                raise DeclarationsError("Record the outcome of the review.")
            close_message = command.investor_message.strip()
            review.status = ComplianceReviewStatus.CLOSED
            review.outcome_note = command.note.strip()
            review.closed_by_user_id = actor_id
            review.closed_at = now_utc()
            if newest is not None:
                review.declaration = newest
                reviewed_version = newest.version
            if close_message:
                review.investor_message = close_message
        elif command.decision == "more_information":
            message = command.investor_message.strip()
            if len(message) < 5:
                raise DeclarationsError("Say what the investor must send or update.")
            review.status = ComplianceReviewStatus.MORE_INFORMATION
            review.investor_message = message
        else:
            raise DeclarationsError("Unknown decision.")
        review.assigned_to_user_id = actor_id
        review.save()
        event_values: dict[str, Any] = {"by_user_id": str(actor_id)}
        if reviewed_version is not None:
            event_values["version"] = reviewed_version
        if close_message:
            event_values["investor_message"] = close_message
        review.trigger_events = [
            *list(review.trigger_events or []),
            _event(command.decision, **event_values),
        ]
        review.save(update_fields=["trigger_events", "updated_at"])
        _audit(
            command.actor,
            f"compliance.review_{command.decision}",
            review,
            {"note": review.outcome_note, "investor_message": review.investor_message},
        )
        if command.decision == "close":
            import_module("backend.apps.admin_ops.services").resolve_related_admin_task(
                actor=command.actor,
                related_object_type=REVIEW_TASK_RELATED_TYPE,
                related_object_id=str(review.id),
                completion_note=f"Review closed: {review.outcome_note}",
            )
            _notify_review_closed(review, message=close_message)
    if command.decision == "more_information":
        brand = settings.PLATFORM_BRAND_NAME
        enqueue_investor_notice(
            InvestorNotice(
                investor_user_id=str(review.user_id),
                topic="email.compliance_more_information",
                idempotency_key=f"email:compliance-more-info:{review.id}:{review.updated_at}",
                subject=f"{brand}: please update your declarations",
                body_text=review.investor_message,
                template_key="compliance.more_information.v1",
                headline="Please update your declarations",
                status_label="Action needed",
                status_tone="warning",
                metadata={"review_id": str(review.id)},
            )
        )
    return review


@dataclass(frozen=True)
class SetReverificationCommand:
    actor: Model
    investor_id: str
    due_date: date
    reason: str = ""


def set_reverification(command: SetReverificationCommand) -> InvestorReverification:
    """Compliance sets (or replaces) the investor's re-verification date (internal risk)."""
    _require_compliance(command.actor)
    if command.due_date <= business_date(now_utc()):
        raise DeclarationsError("The re-verification date must be in the future.")
    with transaction.atomic():
        _require_investor_target(command.investor_id)
        current = current_reverification(command.investor_id)
        if current is not None:
            current.replaced_at = now_utc()
            current.save(update_fields=["replaced_at", "updated_at"])
        item = InvestorReverification.objects.create(
            user_id=command.investor_id,
            due_date=command.due_date,
            reason=command.reason.strip(),
            set_by_user_id=cast(Any, command.actor).pk,
        )
        _audit(
            command.actor,
            "compliance.reverification_set",
            item,
            {"due_date": command.due_date.isoformat()},
        )
    return item


def complete_reverification(*, actor: Model, investor_id: str) -> InvestorReverification:
    _require_compliance(actor)
    with transaction.atomic():
        _require_investor_target(investor_id)
        current = current_reverification(investor_id)
        if current is None:
            raise DeclarationsError("This investor has no open re-verification date.")
        current.completed_at = now_utc()
        current.completed_by_user_id = cast(Any, actor).pk
        current.save(update_fields=["completed_at", "completed_by_user_id", "updated_at"])
        _audit(actor, "compliance.reverification_completed", current, {})
    return current


def send_reverification_notices(*, as_of: date | None = None) -> dict[str, Any]:
    """Daily job: notices 30 and 7 days before each open re-verification date (one per date and
    milestone; after a missed run only the closest milestone)."""
    today = as_of or business_date(now_utc())
    sent: list[str] = []
    brand = settings.PLATFORM_BRAND_NAME
    horizon = today + timedelta(days=max(rules.REVERIFICATION_NOTICE_DAYS))
    open_items = InvestorReverification.objects.filter(
        completed_at__isnull=True, replaced_at__isnull=True, due_date__gte=today
    ).filter(due_date__lte=horizon)
    for item in open_items:
        days_left = (item.due_date - today).days
        due = [m for m in rules.REVERIFICATION_NOTICE_DAYS if days_left <= m]
        if not due:
            continue
        milestone = min(due)
        already = {int(m) for m in item.notices_sent or []}
        if milestone in already or any(m <= milestone for m in already):
            continue
        enqueue_investor_notice(
            InvestorNotice(
                investor_user_id=str(item.user_id),
                topic="email.compliance_reverification_due",
                idempotency_key=f"email:reverification:{item.id}:{milestone}",
                subject=f"{brand}: re-verification due on {item.due_date.isoformat()}",
                body_text=(
                    f"Please update your details and declarations before "
                    f"{item.due_date.isoformat()}. After this date you cannot make new "
                    "investments until the re-verification is done; you can still withdraw."
                ),
                template_key="compliance.reverification_due.v1",
                headline="Re-verification due",
                status_label=f"{days_left} days left",
                status_tone="warning",
                data_rows=(("Due date", item.due_date.isoformat()),),
                metadata={"reverification_id": str(item.id), "milestone": milestone},
            )
        )
        item.notices_sent = sorted(already | {milestone}, reverse=True)
        item.save(update_fields=["notices_sent", "updated_at"])
        sent.append(f"{item.user_id}:{milestone}")
    return {"as_of_date": today.isoformat(), "sent": sent}


# Staff roles --------------------------------------------------------------------------------


@dataclass(frozen=True)
class SetStaffRolesCommand:
    actor: Model
    user_id: str
    roles: tuple[str, ...]


def set_staff_roles(command: SetStaffRolesCommand) -> Model:
    """A superadmin grants or removes the staff roles of an admin account (audited)."""
    if not is_superadmin_actor(command.actor):
        raise DeclarationsPermissionError("Only a superadmin can change staff roles.")
    unknown = [role for role in command.roles if role not in rules.STAFF_ROLES]
    if unknown:
        raise DeclarationsError(f"Unknown role: {', '.join(unknown)}.")
    user_model: Any = get_user_model()
    with transaction.atomic():
        user = user_model.objects.select_for_update().get(pk=command.user_id)
        if not is_admin_actor(user):
            raise DeclarationsError("Staff roles are for active admin accounts only.")
        before = list(user.staff_roles or [])
        user.staff_roles = sorted(set(command.roles))
        user.save(update_fields=["staff_roles"])
        _audit(
            command.actor,
            "account.staff_roles_changed",
            user,
            {"before": before, "after": list(user.staff_roles)},
        )
    return cast(Model, user)

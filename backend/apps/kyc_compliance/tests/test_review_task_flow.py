"""IP of Webby-Soft SRL. 18.10: the admin task of a declaration review mirrors the review.

The investment block reads the review, not the task. These tests keep the two together: the
task does not close alone, it opens again when it was closed alone, the same answers open no
second review, and the investor hears when the review closes.
"""

from __future__ import annotations

from datetime import timedelta
from importlib import import_module
from typing import Any, cast

import pytest
from django.contrib.auth import get_user_model
from django.db.models import Model
from django.test import Client

from backend.apps.kyc_compliance import declarations as services
from backend.apps.kyc_compliance.models import (
    ComplianceReview,
    InvestorDeclaration,
    InvestorReverification,
)
from backend.apps.platform_core.domain import declarations as rules
from backend.apps.platform_core.domain.access import user_can_access_financial_features
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.models import AuditEvent, OutboxMessage

OVER_250K = {
    "beneficial_owner_is_self": True,
    "sources_of_funds": ["salary", "savings"],
    "savings_origin": "Salary saved since 2015",
    "pep_status": "no",
    "yearly_volume_band": "over_250k",
    "tax_residence_country": "CH",
}
OPENED_TOPIC = "email.compliance_review_opened"
CLOSED_TOPIC = "email.compliance_review_closed"


@pytest.fixture(autouse=True)
def _gate_on(settings: Any) -> None:
    settings.COMPLIANCE_DECLARATIONS_REQUIRED = True


def _user(email: str, *, account_type: str = "natural_person_lender", **extra: Any) -> Model:
    user_model: Any = get_user_model()
    return cast(
        Model,
        user_model.objects.create_user(
            email=email,
            full_name=email.split("@")[0],
            account_type=account_type,
            status="active",
            **extra,
        ),
    )


def _officer(email: str = "officer@example.test") -> Model:
    return _user(email, account_type="admin", is_staff=True, staff_roles=[rules.ROLE_COMPLIANCE])


def _admin(email: str = "admin@example.test") -> Model:
    return _user(email, account_type="admin", is_staff=True)


def _client(user: Model) -> Client:
    client = Client()
    client.force_login(cast(Any, user))
    return client


def _declare(investor: Model, **changes: Any) -> InvestorDeclaration:
    return services.submit_declaration(
        services.SubmitDeclarationCommand(actor=investor, data={**OVER_250K, **changes})
    )


def _task_model() -> Any:
    return import_module("backend.apps.admin_ops.models").AdminTask


def _task(review: ComplianceReview) -> Any:
    return _task_model().objects.get(
        related_object_type="ComplianceReview", related_object_id=str(review.id)
    )


def _close(officer: Model, review: ComplianceReview, **extra: Any) -> ComplianceReview:
    return services.decide_review(
        services.DecideReviewCommand(
            actor=officer,
            review_id=str(review.id),
            decision="close",
            expected_declaration_version=review.declaration.version if review.declaration else None,
            note="Volume explained by a property sale.",
            **extra,
        )
    )


@pytest.mark.django_db
def test_the_task_does_not_close_while_the_review_is_open() -> None:
    investor = _user("guard@example.test")
    admin = _client(_admin())
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    task = _task(review)
    url = f"/api/v1/admin-ops/tasks/{task.id}/"

    for status in ("resolved", "cancelled"):
        refused = admin.patch(
            url, {"status": status, "completion_note": "Checked."}, content_type="application/json"
        )
        assert refused.status_code == 400, refused.content
        assert "review is still open" in refused.json()["detail"]
    task.refresh_from_db()
    assert str(task.status) == "open"
    assert services.investment_block(investor) == services.BLOCK_REVIEW_OPEN

    # Work on the task itself stays possible.
    assert (
        admin.patch(url, {"status": "in_progress"}, content_type="application/json").status_code
        == 200
    )
    # A changed task type does not remove the guard.
    retyped = admin.patch(url, {"task_type": "other"}, content_type="application/json")
    assert retyped.status_code == 200
    still_refused = admin.patch(url, {"status": "resolved"}, content_type="application/json")
    assert still_refused.status_code == 400

    # The review decision closes the task.
    _close(_officer(), review)
    task.refresh_from_db()
    assert str(task.status) == "resolved"
    assert services.investment_block(investor) is None


@pytest.mark.django_db
def test_the_task_api_names_the_investor_of_the_review() -> None:
    investor = _user("subject@example.test")
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    admin = _client(_admin())
    rows = admin.get("/api/v1/admin-ops/tasks/?task_type=compliance_review").json()
    assert [row["subject_user_id"] for row in rows] == [str(investor.pk)]
    one = admin.get(f"/api/v1/admin-ops/tasks/{_task(review).id}/").json()
    assert one["subject_user_id"] == str(investor.pk)


@pytest.mark.django_db
def test_a_task_closed_alone_opens_again_when_a_trigger_joins_the_review() -> None:
    investor = _user("joined@example.test")
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    # A task closed by hand before the guard existed.
    _task_model().objects.filter(pk=_task(review).pk).update(status="resolved")
    assert OutboxMessage.objects.filter(topic=OPENED_TOPIC).count() == 1

    _declare(investor, pep_status="not_sure")

    task = _task(review)
    assert str(task.status) == "open" and task.completed_at is None
    assert ComplianceReview.objects.filter(user_id=investor.pk).count() == 1
    emails = list(OutboxMessage.objects.filter(topic=OPENED_TOPIC).order_by("created_at"))
    assert len(emails) == 2
    assert "still open" in emails[-1].payload["body_text"]
    # A later trigger on an open task sends no further email.
    _declare(investor, pep_status="not_sure", sources_of_funds=["salary"])
    assert OutboxMessage.objects.filter(topic=OPENED_TOPIC).count() == 2


@pytest.mark.django_db
def test_the_daily_job_opens_the_task_of_an_open_review_again() -> None:
    jobs: Any = import_module("backend.apps.platform_core.services.scheduled_jobs")
    investor = _user("daily@example.test")
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    assert services.sync_review_tasks() == []

    _task_model().objects.filter(pk=_task(review).pk).update(status="cancelled")
    result = jobs.run_scheduled_jobs(
        jobs.RunScheduledJobsCommand(job_names=(jobs.REVERIFICATION_NOTICES_JOB,))
    )
    assert result.results[0].summary["review_tasks_opened"] == [str(review.id)]
    assert str(_task(review).status) == "open"
    assert OutboxMessage.objects.filter(topic=OPENED_TOPIC).count() == 2
    assert services.sync_review_tasks() == []

    # A review without any task gets one. A closed review is left alone.
    other = _user("no-task@example.test")
    bare = ComplianceReview.objects.create(user_id=other.pk, necessary=True, triggers=["manual"])
    assert services.sync_review_tasks() == [str(bare.id)]
    assert str(_task(bare).status) == "open"
    _close(_officer(), review)
    assert services.sync_review_tasks() == []
    assert str(_task(review).status) == "resolved"


@pytest.mark.django_db
def test_the_same_answers_after_the_close_open_no_new_review() -> None:
    investor = _user("same@example.test")
    officer = _officer()
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    _close(officer, review)
    assert services.investment_block(investor) is None

    # Saved again without a change (spacing and letter case are not a change).
    again = _declare(investor, savings_origin="  salary saved   since 2015 ")
    assert again.version == 2 and again.review_triggers == [rules.TRIGGER_VOLUME]
    assert ComplianceReview.objects.filter(user_id=investor.pk).count() == 1
    assert services.investment_block(investor) is None
    audit = AuditEvent.objects.filter(
        action="compliance.declaration_submitted", target_id=str(again.id)
    ).get()
    assert audit.metadata["no_new_review"] == "same_answers_as_closed_review"
    assert audit.metadata["closed_review_id"] == str(review.id)
    assert audit.metadata["reviewed_version"] == 1
    assert OutboxMessage.objects.filter(topic=OPENED_TOPIC).count() == 1

    # A changed answer with a trigger opens a review as before.
    _declare(investor, sources_of_funds=["inheritance"])
    assert ComplianceReview.objects.filter(user_id=investor.pk).count() == 2
    assert services.investment_block(investor) == services.BLOCK_REVIEW_OPEN


@pytest.mark.django_db
def test_the_close_covers_the_newest_version_of_the_investor() -> None:
    investor = _user("newest@example.test")
    officer = _officer()
    _declare(investor)  # version 1: over 250,000
    _declare(investor, pep_status="not_sure")  # version 2 joins the open review
    review = ComplianceReview.objects.get(user_id=investor.pk)
    _close(officer, review)
    review.refresh_from_db()
    assert cast(Any, review.declaration).version == 2
    assert review.trigger_events[-1]["type"] == "close"
    assert review.trigger_events[-1]["version"] == 2

    # Version 2 again: cleared. The answers of version 1 were not the closed file: a review.
    _declare(investor, pep_status="not_sure")
    assert ComplianceReview.objects.filter(user_id=investor.pk).count() == 1
    _declare(investor)
    assert ComplianceReview.objects.filter(user_id=investor.pk).count() == 2


@pytest.mark.django_db
def test_the_investor_gets_one_notice_when_a_necessary_review_closes() -> None:
    investor = _user("notice@example.test")
    officer = _officer()
    _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    staff = _client(officer)
    closed = staff.post(
        f"/api/v1/kyc/admin/compliance/reviews/{review.id}/decision/",
        {
            "decision": "close",
            "expected_declaration_version": 1,
            "note": "Volume explained by a property sale.",
            "investor_message": "Thank you for the sale contract.",
        },
        content_type="application/json",
    )
    assert closed.status_code == 200, closed.content
    assert closed.json()["investor_message"] == "Thank you for the sale contract."

    notice = OutboxMessage.objects.get(topic=CLOSED_TOPIC)
    payload = notice.payload
    assert not user_can_access_financial_features(investor)
    assert payload["user_id"] == str(investor.pk)
    assert payload["email"] == "notice@example.test"
    assert "The investment restriction for this review has been lifted." in payload["body_text"]
    assert "invest again" not in payload["headline"].lower()
    assert "Thank you for the sale contract." in payload["body_text"]
    assert payload["status_tone"] == "confirmation"
    assert payload["metadata"]["category"] == "positive"
    review.refresh_from_db()
    assert review.trigger_events[-1]["investor_message"] == "Thank you for the sale contract."

    # The portal lists the notice with its text.
    portal: Any = import_module("backend.apps.investor_portal.services")
    assert CLOSED_TOPIC in portal.PORTAL_BODY_VISIBLE_EMAIL_TOPICS
    assert portal.notification_topic_label(CLOSED_TOPIC) == "Declarations"


@pytest.mark.django_db
def test_the_closing_notice_names_a_block_that_stays() -> None:
    investor = _user("overdue@example.test")
    officer = _officer()
    _declare(investor)
    InvestorReverification.objects.create(
        user_id=investor.pk,
        due_date=business_date(now_utc()) - timedelta(days=1),
        reason="Risk",
        set_by_user_id=officer.pk,
    )
    _close(officer, ComplianceReview.objects.get(user_id=investor.pk))
    payload = OutboxMessage.objects.get(topic=CLOSED_TOPIC).payload
    assert "re-verification date has passed" in payload["body_text"]
    assert "You can make new investments again." not in payload["body_text"]
    assert payload["status_tone"] == "warning"


@pytest.mark.django_db
def test_a_review_that_paused_nothing_tells_the_investor_only_with_a_message() -> None:
    investor = _user("internal@example.test")
    officer = _officer()
    services.submit_declaration(
        services.SubmitDeclarationCommand(
            actor=investor, data={**OVER_250K, "yearly_volume_band": "10k_50k"}
        )
    )
    quiet = services.open_review(
        services.OpenReviewCommand(
            actor=officer, investor_id=str(investor.pk), reason="Internal check.", necessary=False
        )
    )
    _close(officer, quiet)
    assert not OutboxMessage.objects.filter(topic=CLOSED_TOPIC).exists()

    told = services.open_review(
        services.OpenReviewCommand(
            actor=officer, investor_id=str(investor.pk), reason="Second check.", necessary=False
        )
    )
    _close(officer, told, investor_message="We updated your file.")
    payload = OutboxMessage.objects.get(topic=CLOSED_TOPIC).payload
    assert "We updated your file." in payload["body_text"]
    assert "invest" not in payload["body_text"]


@pytest.mark.django_db
def test_stale_review_cannot_close_a_new_declaration() -> None:
    investor, officer = _user("changed@example.test"), _officer()
    initial = _declare(investor)
    review = ComplianceReview.objects.get(user_id=investor.pk)
    revised = _declare(investor, pep_status="not_sure")
    client = _client(officer)
    url = f"/api/v1/kyc/admin/compliance/reviews/{review.pk}/decision/"
    data: dict[str, Any] = {"decision": "close", "note": "Volume evidence checked."}
    assert client.post(url, data, content_type="application/json").status_code == 400
    data["expected_declaration_version"] = initial.version
    assert client.post(url, data, content_type="application/json").status_code == 409
    review.refresh_from_db()
    assert review.status == "open" and _task(review).status == "open"
    assert not OutboxMessage.objects.filter(topic=CLOSED_TOPIC).exists()
    data["expected_declaration_version"] = revised.version
    assert client.post(url, data, content_type="application/json").status_code == 200


@pytest.mark.django_db
def test_return_to_a_previous_risk_level_opens_a_review() -> None:
    investor, officer = _user("changed-volume@example.test"), _officer()
    _declare(investor)
    _close(officer, ComplianceReview.objects.get(user_id=investor.pk))
    _declare(investor, yearly_volume_band="under_10k")
    latest = _declare(investor)
    reopened = ComplianceReview.objects.get(user_id=investor.pk, status="open")
    assert reopened.declaration == latest and _task(reopened).status == "open"
    assert services.investment_block(investor) == services.BLOCK_REVIEW_OPEN


@pytest.mark.django_db
def test_contacted_investor_gets_closure_of_a_nonblocking_review() -> None:
    investor, officer = _user("follow-up@example.test"), _officer()
    review = services.open_review(
        services.OpenReviewCommand(
            actor=officer,
            investor_id=str(investor.pk),
            reason="Confirm source of funds.",
            necessary=False,
        )
    )
    services.decide_review(
        services.DecideReviewCommand(
            actor=officer,
            review_id=str(review.pk),
            decision="more_information",
            expected_declaration_version=None,
            investor_message="Please complete your declaration.",
        )
    )
    response = _declare(investor, yearly_volume_band="under_10k")
    services.decide_review(
        services.DecideReviewCommand(
            actor=officer,
            review_id=str(review.pk),
            decision="close",
            expected_declaration_version=response.version,
            note="Information received.",
        )
    )
    notice = OutboxMessage.objects.get(topic=CLOSED_TOPIC)
    assert notice.payload["user_id"] == str(investor.pk)
    assert "completed a review" in notice.payload["body_text"]
    assert "Please complete" not in notice.payload["body_text"]

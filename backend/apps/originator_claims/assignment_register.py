"""IP of Webby-Soft SRL. Register 07.12 (owner, 10 December 2026): the Assignment Register.

An admin CSV export for each Loan Originator loan, built from the data the platform already
keeps: who holds which part of the assigned claim, since when, from which assignment (the
funding round, a resale), and the components (interest and penalty participation) that each
holder receives. One row for each investor holding (current and past) and one row for the part
that the Loan Originator keeps. It is also the list that rows 05.16 and 06.23 ask for.
"""

from __future__ import annotations

import csv
import io
from typing import Any, cast

from django.apps import apps
from django.db.models import Model

from backend.apps.originator_claims.models import OriginatorLoanProfile
from backend.apps.platform_core.domain.access import is_admin_actor

ASSIGNMENT_REGISTER_COLUMNS = (
    "loan_id",
    "loan_title",
    "loan_originator",
    "currency",
    "holder_type",
    "holder_account_id",
    "holder_name",
    "status",
    "acquired_by",
    "acquisition_reference",
    "assignment_effective_at",
    "economic_entitlement_start_at",
    "original_principal_minor",
    "current_principal_minor",
    "loan_share_ppm",
    "interest_participation_bps",
    "penalty_participation_bps",
    "ended_at",
)

_ACQUIRED_BY = {
    "originator_claim": "funding round (assignment by the Loan Originator)",
    "primary_market": "funding round",
    "secondary_market": "resale (assignment by the seller)",
    "manual_admin": "manual admin entry",
}


class AssignmentRegisterError(Exception):
    pass


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_row(row: dict[str, Any]) -> dict[str, Any]:
    """A text cell cannot start a spreadsheet formula (names and references are user data)."""
    return {
        key: f"'{value}" if isinstance(value, str) and value.startswith(_FORMULA_START) else value
        for key, value in row.items()
    }


def _iso(value: Any) -> str:
    return value.isoformat() if value is not None else ""


def export_assignment_register_csv(*, actor: Model, loan_id: str) -> str:
    """The Assignment Register of one Loan Originator loan as CSV text (admins only)."""
    if not is_admin_actor(actor):
        raise AssignmentRegisterError("Only an admin can export the Assignment Register.")
    profile = (
        OriginatorLoanProfile.objects.select_related("loan", "originator")
        .filter(loan_id=loan_id)
        .first()
    )
    if profile is None:
        raise AssignmentRegisterError("This loan is not a Loan Originator loan.")
    loan = cast(Any, profile.loan)
    holding_model = apps.get_model("holdings", "InvestorLoanHolding")
    holdings = list(
        holding_model.objects.filter(loan_id=loan.id).order_by("assignment_effective_at", "id")
    )
    user_model = apps.get_model("accounts_auth", "User")
    users = {
        str(user.id): user
        for user in user_model.objects.filter(
            id__in={holding.investor_user_id for holding in holdings}
        )
    }
    ended_at = _holding_end_times(holdings)
    interest_bps = profile.investor_interest_participation_bps
    penalty_bps = profile.investor_penalty_participation_bps
    base = {
        "loan_id": str(loan.id),
        "loan_title": str(loan.title),
        "loan_originator": str(profile.originator.legal_name),
        "currency": str(loan.currency_id),
    }
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=ASSIGNMENT_REGISTER_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for holding in holdings:
        user = users.get(str(holding.investor_user_id))
        writer.writerow(
            _safe_row(
                {
                    **base,
                    "holder_type": "investor",
                    "holder_account_id": str(getattr(user, "investor_reference", "") or ""),
                    "holder_name": str(getattr(user, "full_name", "") or ""),
                    "status": str(holding.status),
                    "acquired_by": _ACQUIRED_BY.get(
                        str(holding.source_type), str(holding.source_type)
                    ),
                    "acquisition_reference": str(holding.source_id),
                    "assignment_effective_at": _iso(holding.assignment_effective_at),
                    "economic_entitlement_start_at": _iso(holding.economic_entitlement_start_at),
                    "original_principal_minor": int(holding.original_principal_minor),
                    "current_principal_minor": int(holding.current_principal_minor),
                    "loan_share_ppm": int(holding.loan_share_ppm),
                    "interest_participation_bps": "" if interest_bps is None else int(interest_bps),
                    "penalty_participation_bps": "" if penalty_bps is None else int(penalty_bps),
                    "ended_at": ended_at.get(str(holding.id), ""),
                }
            )
        )
    # The part of the claim that the Loan Originator keeps (unsold principal, including any
    # skin in the game). It keeps all components of that part and the remainder of the
    # investors' components (10,000 bps minus their participation).
    writer.writerow(
        _safe_row(
            {
                **base,
                "holder_type": "loan_originator",
                "holder_account_id": str(profile.originator.registration_number),
                "holder_name": str(profile.originator.legal_name),
                "status": str(profile.opportunity_status),
                "acquired_by": "keeps the part not assigned",
                "acquisition_reference": "",
                "assignment_effective_at": "",
                "economic_entitlement_start_at": "",
                "original_principal_minor": "",
                "current_principal_minor": int(profile.unsold_principal_minor),
                "loan_share_ppm": "",
                "interest_participation_bps": 10_000,
                "penalty_participation_bps": 10_000,
                "ended_at": _iso(
                    loan.events.filter(new_status="repaid")
                    .order_by("-occurred_at")
                    .values_list("occurred_at", flat=True)
                    .first()
                )
                if loan.status == "repaid"
                else "",
            }
        )
    )
    return buffer.getvalue()


def _holding_end_times(holdings: list[Any]) -> dict[str, str]:
    """When a holding was transferred or closed (from its events), by holding id."""
    if not holdings:
        return {}
    event_model = apps.get_model("holdings", "InvestorLoanHoldingEvent")
    ended: dict[str, str] = {}
    for event in event_model.objects.filter(
        holding_id__in=[holding.id for holding in holdings],
        event_type__in=["transferred", "closed"],
    ).order_by("occurred_at"):
        ended.setdefault(str(event.holding_id), _iso(event.occurred_at))
    return ended

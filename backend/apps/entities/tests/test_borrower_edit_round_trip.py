"""IP of Webby-Soft SRL. QA 2026-12-04: what an admin saves in the borrower "Edit" form is
stored and comes back.

A Swiss UID added in "Edit" was recorded in the borrower event but never stored: the service
kept a fixed list of saved fields, and the UID was not in it. The second test sends every field
of the edit request and reads the record again. A new field of the request must get a value in
``EDIT_VALUES`` (or a place in ``NOT_STORED``), so a field that is not saved cannot pass again.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from django.db.models import Model
from django.test import Client

from backend.apps.entities.api.serializers import BorrowerEntityUpdateRequestSerializer
from backend.apps.entities.models import (
    BorrowerEntity,
    BorrowerEntityEvent,
    BorrowerEntityEventType,
    BorrowerEntityType,
    BorrowerKybStatus,
)
from backend.apps.entities.tests.factories import create_user

BORROWERS_URL = "/api/v1/entities/admin/borrowers/"
STORY = {
    "version": 1,
    "blocks": [{"type": "paragraph", "runs": [{"text": "A family bakery since 1987."}]}],
}
# Each stored field of the edit request, with a value that differs from a new borrower.
EDIT_VALUES: dict[str, Any] = {
    "legal_name": "Edited Borrower AG",
    "year_founded": 1999,
    "entity_type": BorrowerEntityType.SPECIAL_PURPOSE_VEHICLE,
    "kyb_status": BorrowerKybStatus.APPROVED,
    "compliance_hold": True,
    "country": "CH",
    "city": "Zug",
    "employees": 42,
    "employees_year": 2025,
    "registration_number": "CH-170.3.012.345-6",
    "uid": "CHE-123.456.788",
    "business_classification": "Bakery",
    "business_classification_public": True,
    "registered_address": "Bahnhofstrasse 1, 6300 Zug",
    "registered_address_public": True,
    "operating_address": "Industriestrasse 2, 6300 Zug",
    "contact_info": "office@edited-borrower.example",
    "contact_info_public": True,
    "industry_activity": "Bread and pastry",
    "ownership_structure": "One owner, 100%",
    "beneficial_owners": [{"name": "Anna Example", "share_percent": 100}],
    "directors_officers": [{"name": "Anna Example", "role": "Director"}],
    "authorized_signatories": [{"name": "Anna Example"}],
    "bank_account_details": {"notes": "Account at a Swiss bank"},
    "kyb_aml_observations": "No findings.",
    "financial_risk": "Seasonal revenue.",
    "financials_currency": "CHF",
    "assets_minor": 900_000_00,
    "liabilities_minor": 400_000_00,
    "revenue_last_year_minor": 650_000_00,
    "profit_last_year_minor": 55_000_00,
    "investor_story": STORY,
}
# Fields of the request that are instructions or event text, not stored fields of the borrower.
NOT_STORED = {
    "clear_employees",
    "clear_assets",
    "clear_liabilities",
    "clear_revenue_last_year",
    "clear_profit_last_year",
    "note",
    "evidence_summary",
}


@pytest.fixture
def admin_user() -> Model:
    return create_user(email="admin@example.test")


def _create_borrower(client: Client, **fields: Any) -> str:
    response = client.post(
        BORROWERS_URL,
        data={"legal_name": "New Borrower AG", "year_founded": 2017, **fields},
        content_type="application/json",
    )
    assert response.status_code == 201, response.content
    return str(response.json()["id"])


def _listed_borrower(client: Client, borrower_id: str) -> dict[str, Any]:
    """The record as the admin list gives it to the "Edit" form."""
    response = client.get(BORROWERS_URL)
    assert response.status_code == 200, response.content
    return next(row for row in response.json() if row["id"] == borrower_id)


@pytest.mark.django_db
def test_a_swiss_uid_added_in_edit_is_stored(client: Client, admin_user: Model) -> None:
    client.force_login(cast(Any, admin_user))
    borrower_id = _create_borrower(client)
    assert _listed_borrower(client, borrower_id)["uid"] == ""

    response = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={"uid": "che 123 456 788"},
        content_type="application/json",
    )

    assert response.status_code == 200, response.content
    assert response.json()["uid"] == "CHE-123.456.788"
    assert BorrowerEntity.objects.get(id=borrower_id).uid == "CHE-123.456.788"
    assert _listed_borrower(client, borrower_id)["uid"] == "CHE-123.456.788"
    event = BorrowerEntityEvent.objects.get(
        borrower_id=borrower_id, event_type=BorrowerEntityEventType.UPDATED
    )
    assert event.metadata["changes"]["uid"] == {"previous": "", "new": "CHE-123.456.788"}

    # The same UID again is not a change (before the fix it was "changed" each time).
    repeated = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={"uid": "CHE-123.456.788"},
        content_type="application/json",
    )
    assert repeated.status_code == 400
    assert repeated.json()["detail"] == "No borrower changes were provided."


@pytest.mark.django_db
def test_a_swiss_uid_can_be_corrected_and_removed(client: Client, admin_user: Model) -> None:
    client.force_login(cast(Any, admin_user))
    borrower_id = _create_borrower(client, uid="CHE-123.456.788")

    corrected = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={"uid": "CHE-109.322.551"},
        content_type="application/json",
    )
    assert corrected.status_code == 200, corrected.content
    assert BorrowerEntity.objects.get(id=borrower_id).uid == "CHE-109.322.551"

    removed = client.patch(
        f"{BORROWERS_URL}{borrower_id}/", data={"uid": ""}, content_type="application/json"
    )
    assert removed.status_code == 200, removed.content
    assert BorrowerEntity.objects.get(id=borrower_id).uid == ""


@pytest.mark.django_db
def test_every_field_of_the_borrower_edit_request_is_stored(
    client: Client, admin_user: Model
) -> None:
    request_fields = set(BorrowerEntityUpdateRequestSerializer().fields)
    assert request_fields == set(EDIT_VALUES) | NOT_STORED, (
        "The borrower edit request changed. Give each new stored field a value in EDIT_VALUES "
        "so that this test proves it is saved."
    )
    client.force_login(cast(Any, admin_user))
    borrower_id = _create_borrower(client)

    response = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={**EDIT_VALUES, "evidence_summary": "KYB approved offline."},
        content_type="application/json",
    )

    assert response.status_code == 200, response.content
    stored = BorrowerEntity.objects.get(id=borrower_id)
    listed = _listed_borrower(client, borrower_id)
    for field, value in EDIT_VALUES.items():
        assert getattr(stored, field) == value, f"{field} is not stored"
        assert listed[field] == value, f"{field} does not come back to the admin list"
        assert response.json()[field] == value, f"{field} is not in the response"


@pytest.mark.django_db
def test_text_fields_and_amounts_of_a_borrower_can_be_emptied(
    client: Client, admin_user: Model
) -> None:
    client.force_login(cast(Any, admin_user))
    borrower_id = _create_borrower(client)
    filled = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={**EDIT_VALUES, "evidence_summary": "KYB approved offline."},
        content_type="application/json",
    )
    assert filled.status_code == 200, filled.content
    text_fields = [
        "city",
        "registration_number",
        "uid",
        "business_classification",
        "registered_address",
        "operating_address",
        "contact_info",
        "industry_activity",
        "ownership_structure",
        "kyb_aml_observations",
        "financial_risk",
    ]

    emptied = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        data={
            **{field: "" for field in text_fields},
            "clear_employees": True,
            "clear_assets": True,
            "clear_liabilities": True,
            "clear_revenue_last_year": True,
            "clear_profit_last_year": True,
            "bank_account_details": {},
            "business_classification_public": False,
            "compliance_hold": False,
        },
        content_type="application/json",
    )

    assert emptied.status_code == 200, emptied.content
    stored = BorrowerEntity.objects.get(id=borrower_id)
    for field in text_fields:
        assert getattr(stored, field) == "", f"{field} was not emptied"
    for field in (
        "employees",
        "employees_year",
        "assets_minor",
        "liabilities_minor",
        "revenue_last_year_minor",
        "profit_last_year_minor",
    ):
        assert getattr(stored, field) is None, f"{field} was not cleared"
    assert stored.bank_account_details == {}
    assert stored.business_classification_public is False
    assert stored.compliance_hold is False


@pytest.mark.django_db
def test_a_borrower_on_compliance_hold_stays_in_the_admin_list(
    client: Client, admin_user: Model
) -> None:
    client.force_login(cast(Any, admin_user))
    on_hold = _create_borrower(client, legal_name="On Hold AG")
    free = _create_borrower(client, legal_name="Free AG")
    held = client.patch(
        f"{BORROWERS_URL}{on_hold}/",
        data={"compliance_hold": True},
        content_type="application/json",
    )
    assert held.status_code == 200, held.content

    def listed(**query: str) -> set[str]:
        return {row["id"] for row in client.get(BORROWERS_URL, data=query).json()}

    everyone = listed()
    only_held = listed(compliance_hold="true")
    only_free = listed(compliance_hold="false")

    assert everyone == {on_hold, free}
    assert only_held == {on_hold}
    assert only_free == {free}


@pytest.mark.django_db
def test_borrower_history_distinguishes_zero_and_false_from_empty(
    client: Client, admin_user: Model
) -> None:
    client.force_login(cast(Any, admin_user))
    borrower_id = _create_borrower(client, compliance_hold=True)
    response = client.patch(
        f"{BORROWERS_URL}{borrower_id}/",
        {
            "compliance_hold": False,
            "assets_minor": 0,
            "financials_currency": "CHF",
        },
        content_type="application/json",
    )
    assert response.status_code == 200, response.content
    event = BorrowerEntityEvent.objects.get(
        borrower_id=borrower_id, event_type=BorrowerEntityEventType.UPDATED
    )
    assert event.metadata["changes"]["assets_minor"] == {"previous": "", "new": "0"}
    assert event.metadata["changes"]["compliance_hold"] == {"previous": "True", "new": "False"}

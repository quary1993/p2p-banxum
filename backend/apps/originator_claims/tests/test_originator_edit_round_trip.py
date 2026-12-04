"""IP of Webby-Soft SRL. QA 2026-12-04: what an admin saves in the Loan Originator form is
stored and comes back.

The test sends every field of the edit request and reads the record again from the admin list
(the list gives the record to the "Edit" form). A new field of the request must get a value in
``EDIT_VALUES``, so a field that is not saved cannot pass.
"""

from __future__ import annotations

from typing import Any, cast

import pytest
from django.contrib.auth import get_user_model
from django.db.models import Model
from django.test import Client

from backend.apps.originator_claims.api.serializers import LoanOriginatorUpdateSerializer
from backend.apps.originator_claims.models import LoanOriginator, LoanOriginatorStatus

ORIGINATORS_URL = "/api/v1/originator-claims/admin/originators/"
EDIT_VALUES: dict[str, Any] = {
    "legal_name": "Edited Originator AG",
    "public_name": "Edited Originator",
    "registration_number": "CHE-EDIT-2",
    "jurisdiction": "LI",
    "registered_address": "Landstrasse 1, 9490 Vaduz",
    "founded_year": 2011,
    "about": "Leasing for small companies.",
    "city": "Vaduz",
    "sector": "Equipment leasing",
    "contact_info": "ops@edited-originator.example",
    "settlement_account_name": "Edited Originator AG",
    "settlement_iban": "CH5604835012345678009",
    "settlement_bic": "CRESCHZZ80A",
    "kyb_evidence_reference": "KYB-2026-77",
    "kyb_aml_observations": "No findings.",
    "risk_observations": "Concentrated portfolio.",
    "status": LoanOriginatorStatus.ACTIVE,
    "default_premium_fee_bps": 4000,
    "investor_story": {
        "version": 1,
        "blocks": [{"type": "paragraph", "runs": [{"text": "Lender since 2011."}]}],
    },
}


@pytest.fixture
def admin_user() -> Model:
    user_model: Any = get_user_model()
    return cast(
        Model,
        user_model.objects.create_user(
            email="originator-admin@example.test",
            password="AdminPass123!",
            full_name="Originator Admin",
            account_type="admin",
            status="active",
            is_staff=True,
        ),
    )


def _create_originator(client: Client) -> str:
    response = client.post(
        ORIGINATORS_URL,
        data={
            "legal_name": "New Originator AG",
            "public_name": "New Originator",
            "registration_number": "CHE-NEW-1",
            "jurisdiction": "CH",
            "registered_address": "Zurich, Switzerland",
            "settlement_account_name": "New Originator AG",
            "settlement_iban": "CH93 0076 2011 6238 5295 7",
        },
        content_type="application/json",
    )
    assert response.status_code == 201, response.content
    return str(response.json()["id"])


def _listed_originator(client: Client, originator_id: str) -> dict[str, Any]:
    response = client.get(ORIGINATORS_URL)
    assert response.status_code == 200, response.content
    return next(row for row in response.json() if row["id"] == originator_id)


@pytest.mark.django_db
def test_every_field_of_the_originator_edit_request_is_stored(
    client: Client, admin_user: Model
) -> None:
    assert set(LoanOriginatorUpdateSerializer().fields) == set(EDIT_VALUES), (
        "The Loan Originator edit request changed. Give each new field a value in EDIT_VALUES "
        "so that this test proves it is saved."
    )
    client.force_login(cast(Any, admin_user))
    originator_id = _create_originator(client)

    response = client.patch(
        f"{ORIGINATORS_URL}{originator_id}/", data=EDIT_VALUES, content_type="application/json"
    )

    assert response.status_code == 200, response.content
    stored = LoanOriginator.objects.get(id=originator_id)
    listed = _listed_originator(client, originator_id)
    for field, value in EDIT_VALUES.items():
        assert getattr(stored, field) == value, f"{field} is not stored"
        assert listed[field] == value, f"{field} does not come back to the admin list"


@pytest.mark.django_db
def test_optional_fields_of_an_originator_can_be_emptied(client: Client, admin_user: Model) -> None:
    client.force_login(cast(Any, admin_user))
    originator_id = _create_originator(client)
    filled = client.patch(
        f"{ORIGINATORS_URL}{originator_id}/", data=EDIT_VALUES, content_type="application/json"
    )
    assert filled.status_code == 200, filled.content
    optional_text = [
        "about",
        "city",
        "sector",
        "contact_info",
        "settlement_bic",
        "kyb_evidence_reference",
        "kyb_aml_observations",
        "risk_observations",
    ]

    emptied = client.patch(
        f"{ORIGINATORS_URL}{originator_id}/",
        data={**{field: "" for field in optional_text}, "founded_year": None},
        content_type="application/json",
    )

    assert emptied.status_code == 200, emptied.content
    stored = LoanOriginator.objects.get(id=originator_id)
    for field in optional_text:
        assert getattr(stored, field) == "", f"{field} was not emptied"
    assert stored.founded_year is None

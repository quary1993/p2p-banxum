"""IP of Webby-Soft SRL. QA regression of 4 December 2026 (investor portal findings).

- A Loan Originator subscription shows the price that it reserved (principal + accrued
  interest) on every screen, and one "Investment" row per investment.
- "Available after" follows the real order of the postings, also when the clock is pinned.
- The newest notification is first, also when its email is not sent yet.
- Project updates of a public loan load for an investor who does not hold the loan.
- Resale terms show the loan, the currency and the price in the accepted-document PDF.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from importlib import import_module
from types import SimpleNamespace
from typing import Any, cast

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from django.db.models import Model

from backend.apps.investor_portal import services as portal
from backend.apps.investor_portal import transactions
from backend.apps.platform_core.domain.time import business_date, now_utc
from backend.apps.platform_core.models import OutboxMessage
from backend.apps.platform_core.services.investor_notices import (
    InvestorNotice,
    enqueue_investor_notice,
)

# Peer modules are loaded by name (the modules stay independent of each other, .importlinter).
documents_services: Any = import_module("backend.apps.documents.services")
DocumentCategory: Any = import_module("backend.apps.documents.models").DocumentCategory
originator: Any = import_module("backend.apps.originator_claims.services")
OriginatorLoanProfile: Any = import_module(
    "backend.apps.originator_claims.models"
).OriginatorLoanProfile
originator_tests: Any = import_module(
    "backend.apps.originator_claims.tests.test_originator_claims"
)
accrued_tests: Any = import_module(
    "backend.apps.originator_claims.tests.test_originator_accrued_price_18_7"
)
resale: Any = import_module("backend.apps.secondary_market.services")
resale_tests: Any = import_module("backend.apps.secondary_market.tests.test_secondary_market")

CloseOriginatorSubscriptionRoundCommand = originator.CloseOriginatorSubscriptionRoundCommand
accrued_interest_for_principal = originator.accrued_interest_for_principal
_allocate_par_subscription = accrued_tests._allocate_par_subscription
_create = accrued_tests._create
_approve_financial_access = originator_tests._approve_financial_access
_close_originator_at_as_of = originator_tests._close_originator_at_as_of
# The clock of the resale helpers (the listing price needs their fixed pricing date).
freeze_secondary_market_clock = resale_tests.freeze_secondary_market_clock


def _user(email: str, **extra: Any) -> Model:
    user_model: Any = get_user_model()
    defaults = {"full_name": email.split("@")[0], "account_type": "natural_person_lender"}
    return cast(
        Model, user_model.objects.create_user(email=email, status="active", **{**defaults, **extra})
    )


@pytest.fixture
def admin_user(db: None) -> Model:
    return _user("qa4-admin@example.test", account_type="admin", is_staff=True)


@pytest.fixture
def investor(db: None) -> Model:
    return _user("qa4-investor@example.test")


def _resale_rows(acceptance: Any) -> dict[str, str]:
    """The rows of the "Resale" box of an accepted-terms PDF."""
    summary = documents_services._secondary_market_summary(cast(Any, acceptance))
    assert summary is not None
    return dict(summary[1])


def _rows(investor: Model) -> list[dict[str, Any]]:
    page = portal.get_investor_transactions(
        actor=investor, filters=transactions.TransactionFilters(), limit=50
    )
    return cast(list[dict[str, Any]], page["entries"])


@pytest.mark.django_db
def test_a_subscription_shows_the_price_it_reserved_and_one_investment_row(
    admin_user: Model, investor: Model
) -> None:
    today = business_date(now_utc())
    result = _create(admin_user, today=today, suffix="Q7")
    profile = OriginatorLoanProfile.objects.get(pk=result.profile.pk)
    accrued = accrued_interest_for_principal(profile, 200_000)
    assert accrued > 0
    price = 200_000 + accrued
    _allocate_par_subscription(
        admin_user=admin_user,
        investor=investor,
        loan=result.loan,
        today=today,
        amount_minor=200_000,
        deposit_minor=250_000,
        suffix="Q7",
    )

    # The reservation row is the money that left the available balance.
    reservation = next(row for row in _rows(investor) if row["group"] == "reservation")
    assert reservation["amount_minor"] == price
    assert reservation["available_after_minor"] == 250_000 - price
    assert reservation["metadata"]["principal_minor"] == 200_000
    assert reservation["metadata"]["accrued_interest_minor"] == accrued
    order = portal.get_primary_orders(actor=investor)["orders"][0]
    assert order["allocated_amount_minor"] == 200_000
    assert order["accrued_interest_minor"] == accrued
    assert order["reserved_amount_minor"] == price
    notice = OutboxMessage.objects.get(topic="email.primary_investment_confirmation").payload
    reserved_text = documents_services._document_money_label(price, "CHF")
    assert reserved_text in notice["body_text"]
    rows = dict((label, value) for label, value in notice["data_rows"])
    assert rows["Amount reserved"] == reserved_text
    assert rows["Principal"] == documents_services._document_money_label(200_000, "CHF")
    assert rows["Accrued interest in the price"] == documents_services._document_money_label(
        accrued, "CHF"
    )

    _close_originator_at_as_of(
        CloseOriginatorSubscriptionRoundCommand(
            actor=admin_user,
            loan_id=str(result.loan.id),
            as_of_date=today + timedelta(days=6),
            close_reason="Funding deadline reached.",
            idempotency_key="qa4-Q7-close",
        )
    )
    # One "Investment" row, with the price; the claim purchase of the order is not a second one.
    page = portal.get_investor_transactions(
        actor=investor, filters=transactions.TransactionFilters(), limit=50
    )
    investments = [row for row in page["entries"] if row["group"] == "investment"]
    assert [row["activity_type"] for row in investments] == ["primary_investment"]
    assert investments[0]["amount_minor"] == price
    assert investments[0]["metadata"]["accrued_interest_minor"] == accrued
    assert page["summary"][0]["invested_minor"] == price
    # Investor GTC v3.37 clause 9.5: the Closing debit shows the IAA reference and the
    # Assignment Effective Time.
    closed_order = apps.get_model("marketplace_primary", "PrimaryInvestmentOrder").objects.get(
        pk=order["id"]
    )
    closing_event = apps.get_model(
        "marketplace_primary", "PrimaryInvestmentOrderEvent"
    ).objects.get(order_id=closed_order.pk, event_type="closed_invested")
    holding = apps.get_model("holdings", "InvestorLoanHolding").objects.get(
        pk=closing_event.metadata["holding_id"]
    )
    assert investments[0]["metadata"]["iaa_reference"] == str(closed_order.document_acceptance_id)
    assert investments[0]["metadata"]["assignment_effective_at"] == (
        holding.assignment_effective_at.isoformat()
    )


@pytest.mark.django_db
def test_released_subscription_shows_the_same_price_as_the_reservation(
    admin_user: Model, investor: Model
) -> None:
    primary = import_module("backend.apps.marketplace_primary.services")
    today = business_date(now_utc())
    loan = _create(admin_user, today=today, suffix="Q7R").loan
    order = _allocate_par_subscription(
        admin_user=admin_user, investor=investor, loan=loan, today=today,
        amount_minor=200_000, deposit_minor=250_000, suffix="Q7R",
    )
    primary.release_primary_order_balance(primary.ReleasePrimaryInvestmentOrderCommand(
        actor=admin_user, order_id=str(order.pk), reason="Release the reservation.",
        idempotency_key="qa4-Q7R-release",
    ))
    entries = {row["activity_type"]: row for row in _rows(investor)}
    reservation = entries["primary_reservation"]
    released = entries["primary_reservation_released"]
    assert released["amount_minor"] == reservation["amount_minor"] > 200_000
    assert released["metadata"]["principal_minor"] == 200_000
    assert released["metadata"]["accrued_interest_minor"] == released["amount_minor"] - 200_000
    assert released["available_after_minor"] == 250_000


@pytest.mark.django_db
def test_available_after_follows_the_posting_order_when_the_clock_is_pinned(
    admin_user: Model, investor: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A bank value date starts at Zurich midnight. Pin the whole business clock there,
    # not just model timestamps, so the deposit and reservation really have the same instant.
    pinned = datetime(2026, 12, 3, 23, 0, tzinfo=UTC)
    monkeypatch.setattr(
        "backend.apps.platform_core.domain.time._qa_dev_mode_time_override", lambda: pinned
    )
    today = business_date(now_utc())
    result = _create(admin_user, today=today, suffix="Q11")
    profile = OriginatorLoanProfile.objects.get(pk=result.profile.pk)
    price = 200_000 + accrued_interest_for_principal(profile, 200_000)
    _allocate_par_subscription(
        admin_user=admin_user,
        investor=investor,
        loan=result.loan,
        today=today,
        amount_minor=200_000,
        deposit_minor=250_000,
        suffix="Q11",
    )
    journal_model: Any = import_module("backend.apps.ledger.models").LedgerJournalEntry
    stamps = set(journal_model.objects.values_list("created_at", flat=True))
    assert stamps == {pinned}

    def money_rows() -> list[tuple[str, int]]:
        rows = [row for row in _rows(investor) if row["group"] in {"deposit", "reservation"}]
        assert {row["occurred_at"] for row in rows} == {pinned}
        return [(row["group"], row["available_after_minor"]) for row in rows]

    # Newest first: the reservation, then the deposit that paid for it.
    assert money_rows() == [("reservation", 250_000 - price), ("deposit", 250_000)]

    # Entries from before the ledger wrote its order mark: credits first, never a negative
    # balance that did not exist.
    monkeypatch.setattr(transactions, "_posted_order_marks", lambda _ids: {})
    assert money_rows() == [("reservation", 250_000 - price), ("deposit", 250_000)]


@pytest.mark.django_db
def test_the_newest_notice_is_first_when_several_have_the_same_instant(
    investor: Model, monkeypatch: pytest.MonkeyPatch
) -> None:
    _approve_financial_access(investor)
    pinned = datetime(2026, 12, 4, 9, 0, tzinfo=UTC)
    monkeypatch.setattr("backend.apps.platform_core.models.base.now_utc", lambda: pinned)
    for number in range(1, 8):
        enqueue_investor_notice(
            InvestorNotice(
                investor_user_id=str(investor.pk),
                topic="email.investor_notice",
                idempotency_key=f"qa4-notice-{number}",
                subject=f"Notice {number}",
                body_text=f"Body {number}",
                template_key="qa.notice.v1",
            )
        )
    payload = portal.get_investor_notifications(actor=investor, limit=5)
    # The bell shows the five most recent: the last one created is the first one listed.
    assert [item["title"] for item in payload["notifications"]] == [
        f"Notice {number}" for number in (7, 6, 5, 4, 3)
    ]
    assert payload["unread_count"] == 7
    assert all(item["unread"] for item in payload["notifications"])


@pytest.mark.django_db
def test_project_updates_of_a_public_loan_load_without_a_holding(
    admin_user: Model, investor: Model
) -> None:
    servicing: Any = import_module("backend.apps.servicing.services")
    _approve_financial_access(investor)
    today = business_date(now_utc())
    public = _create(admin_user, today=today, suffix="Q2A")
    draft = _create(admin_user, today=today, suffix="Q2B", publish=False)
    # The credit file of an opportunity: no holding, the loan is public, the list loads.
    assert servicing.list_public_loan_risk_notes(actor=investor, loan_id=str(public.loan.id)) == []
    # A suspended offer can retain its published loan status, but is no longer in the catalogue.
    OriginatorLoanProfile.objects.filter(pk=public.profile.pk).update(is_on_hold=True)
    with pytest.raises(servicing.ServicingAuthorizationError):
        servicing.list_public_loan_risk_notes(actor=investor, loan_id=str(public.loan.id))
    # The notes of a loan that is not public stay with its holders.
    with pytest.raises(servicing.ServicingAuthorizationError):
        servicing.list_public_loan_risk_notes(actor=investor, loan_id=str(draft.loan.id))
    type(draft.loan).objects.filter(pk=draft.loan.pk).update(coming_soon_at=now_utc())
    with pytest.raises(servicing.ServicingAuthorizationError):
        servicing.list_public_loan_risk_notes(actor=investor, loan_id=str(draft.loan.id))


def test_resale_terms_show_the_loan_the_currency_and_the_price() -> None:
    accepted_at = datetime(2026, 12, 4, 10, 30, tzinfo=UTC)
    listing = SimpleNamespace(
        category=DocumentCategory.SECONDARY_MARKET_LISTING,
        accepted_at=accepted_at,
        data_snapshot={
            "action": "create",
            "currency": "CHF",
            "loan": {"title": "Logistics fleet bridge"},
            "listing": {
                "price_bps": 9_800,
                "current_principal_minor": 1_000_000,
                "transfer_price_minor": 980_000,
                "accrued_interest_minor": 4_110,
                "maker_fee_minor": 9_800,
                "seller_net_proceeds_minor": 974_310,
                "currency": "CHF",
                "pricing_date": "2026-12-04",
            },
        },
    )
    summary = documents_services._secondary_market_summary(cast(Any, listing))
    assert summary is not None
    assert summary[0] == "Resale-market listing"
    assert dict(summary[1]) == {
        "Transaction": "Resale-market listing",
        "Loan": "Logistics fleet bridge",
        "Currency": "CHF",
        "Outstanding principal": "CHF 10'000.00",
        "Price": "CHF 9'800.00 (98.00% of the principal)",
        "Accrued interest": "CHF 41.10",
        "Seller fee": "CHF 98.00",
        "Net amount to the seller": "CHF 9'743.10",
        "Price date": "2026-12-04",
        "Accepted": "2026-12-04 11:30 CET",
    }
    purchase = SimpleNamespace(
        category=DocumentCategory.SECONDARY_MARKET_PURCHASE,
        accepted_at=accepted_at,
        data_snapshot={
            "loan": {"title": "Logistics fleet bridge"},
            "listing": {
                "currency": "CHF",
                "price_bps": 9_800,
                "current_principal_minor": 1_000_000,
                "transfer_price_minor": 980_000,
                "accrued_interest_minor": 4_110,
                "taker_fee_minor": 0,
                "buyer_total_cost_minor": 984_110,
                "pricing_date": "2026-12-04",
            },
        },
    )
    rows = _resale_rows(purchase)
    assert rows["Transaction"] == "Resale-market purchase"
    assert rows["Buyer fee"] == "CHF 0.00"
    assert rows["Total to pay"] == "CHF 9'841.10"
    # An investment agreement keeps its own box; other documents have none.
    registration = SimpleNamespace(category=DocumentCategory.RISK_DISCLOSURE, data_snapshot={})
    assert documents_services._secondary_market_summary(cast(Any, registration)) is None


@pytest.mark.django_db
def test_a_resale_shows_one_sale_row_with_its_parts_and_terms_with_the_price(
    admin_user: Model,
    investor: Model,
    freeze_secondary_market_clock: None,
) -> None:
    buyer = _user("qa4-buyer@example.test")
    resale_tests._approve_financial_access(investor)
    resale_tests._approve_financial_access(buyer)
    loan = resale_tests._create_funded_loan(admin_user)
    holding = resale_tests._create_holding(admin_user, investor, loan)
    holding_id = str(cast(Any, holding).id)

    # The terms that the investor accepts name the loan, the currency and the price.
    listing_snapshot = resale.listing_terms_acceptance_snapshot(
        actor=investor, holding_id=holding_id, price_bps=9500, listing_id=""
    )
    accepted = SimpleNamespace(
        category=DocumentCategory.SECONDARY_MARKET_LISTING,
        accepted_at=datetime(2026, 1, 16, 12, 0, tzinfo=UTC),
        data_snapshot=listing_snapshot,
    )
    listing_rows = _resale_rows(accepted)
    assert listing_rows["Loan"] == "Secondary bridge loan"
    assert listing_rows["Currency"] == "CHF"
    assert listing_rows["Price"] == "CHF 9'500.00 (95.00% of the principal)"
    assert listing_rows["Seller fee"] == "CHF 190.00"
    assert listing_rows["Accepted"] == "2026-01-16 13:00 CET"

    listing = resale.create_secondary_market_listing(
        resale.CreateSecondaryMarketListingCommand(
            actor=investor,
            holding_id=holding_id,
            price_bps=9500,
            document_acceptance_id=str(
                resale_tests._create_listing_acceptance(investor, holding).pk
            ),
            idempotency_key="qa4-listing",
            **resale_tests._sensitive_code_payload(investor, "secondary_market_listing"),
        )
    )
    purchase_snapshot = resale.purchase_terms_acceptance_snapshot(
        actor=buyer, listing_id=str(listing.id), reviewed={}
    )
    bought = SimpleNamespace(
        category=DocumentCategory.SECONDARY_MARKET_PURCHASE,
        accepted_at=datetime(2026, 1, 16, 12, 5, tzinfo=UTC),
        data_snapshot=purchase_snapshot,
    )
    purchase_rows = _resale_rows(bought)
    assert purchase_rows["Loan"] == "Secondary bridge loan"
    assert purchase_rows["Total to pay"] == "CHF 9'549.32"

    resale_tests._declare_deposit(
        admin_user, buyer, amount_minor=20_000_00, idempotency_key="qa4-buyer-deposit"
    )
    review = resale_tests._review_purchase(buyer, listing)
    resale.purchase_secondary_market_listing(
        resale.PurchaseSecondaryMarketListingCommand(
            actor=buyer,
            listing_id=str(listing.id),
            document_acceptance_id=str(
                resale_tests._create_purchase_acceptance(buyer, listing, review=review).pk
            ),
            idempotency_key="qa4-purchase",
            **resale_tests._expected_terms(review),
            **resale_tests._sensitive_code_payload(buyer, "secondary_market_purchase"),
        )
    )

    parts = {
        "transfer_price_minor": 950_000,
        "accrued_interest_minor": 4_932,
        "fee_minor": 19_000,
        "net_proceeds_minor": 935_932,
    }
    seller_rows = {row["activity_type"]: row for row in _rows(investor)}
    # One row for the money of the sale (no second row for the balance lot of the proceeds).
    assert sorted(seller_rows) == ["secondary_listing", "secondary_sale"]
    assert len(_rows(investor)) == 2
    assert seller_rows["secondary_sale"]["amount_minor"] == 935_932
    assert seller_rows["secondary_sale"]["available_after_minor"] == 935_932
    assert seller_rows["secondary_sale"]["metadata"] == parts
    assert seller_rows["secondary_listing"]["status"] == "sold"
    assert seller_rows["secondary_listing"]["metadata"] == parts
    buyer_purchase = next(
        row for row in _rows(buyer) if row["activity_type"] == "secondary_purchase"
    )
    assert buyer_purchase["amount_minor"] == 954_932
    assert buyer_purchase["metadata"] == {
        "transfer_price_minor": 950_000,
        "accrued_interest_minor": 4_932,
        "fee_minor": 0,
    }

"""IP of Webby-Soft SRL. Register 06.12 (owner, 10 December 2026): the sandbox confirmations.

Before an order in a loan of a borrower in sandbox mode, the investor confirms the sandbox notice
(the version shown); the order keeps the version and the time (E-03). This admin CSV export lists
those confirmations for one loan, as evidence for Garanta and the borrower.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from django.apps import apps
from django.db.models import Model

from backend.apps.marketplace_primary.models import (
    PrimaryInvestmentOrder,
    PrimaryInvestmentOrderEvent,
)
from backend.apps.platform_core.domain.access import is_admin_actor

SANDBOX_CONFIRMATION_COLUMNS = (
    "loan_id",
    "order_id",
    "investor_account_id",
    "investor_name",
    "order_status",
    "requested_amount_minor",
    "allocated_amount_minor",
    "currency",
    "sandbox_notice_version",
    "sandbox_notice_confirmed_at",
    "evidence_source",
    "sandbox_notice_text",
)


class SandboxExportError(Exception):
    pass


_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _safe_row(row: dict[str, Any]) -> dict[str, Any]:
    """A text cell cannot start a spreadsheet formula (names and references are user data)."""
    return {
        key: f"'{value}" if isinstance(value, str) and value.startswith(_FORMULA_START) else value
        for key, value in row.items()
    }


def export_sandbox_confirmations_csv(*, actor: Model, loan_id: str) -> str:
    if not is_admin_actor(actor):
        raise SandboxExportError("Only an admin can export the sandbox confirmations.")
    if not apps.get_model("loans", "Loan").objects.filter(id=loan_id).exists():
        raise SandboxExportError("Loan does not exist.")
    confirmed = {
        event.order_id: event.metadata["sandbox_confirmation"]
        for event in PrimaryInvestmentOrderEvent.objects.filter(
            order__loan_id=loan_id,
            event_type="balance_allocated",
            metadata__has_key="sandbox_confirmation",
        )
    }
    orders = PrimaryInvestmentOrder.objects.filter(loan_id=loan_id).order_by("created_at", "id")
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=SANDBOX_CONFIRMATION_COLUMNS, lineterminator="\n")
    writer.writeheader()
    for order in orders:
        snapshot = confirmed.get(order.pk)
        metadata = snapshot or order.metadata
        if not snapshot and not (
            order.allocated_at
            and metadata.get("sandbox_notice_version")
            and metadata.get("sandbox_notice_confirmed_at")
        ):
            continue
        writer.writerow(
            _safe_row(
                {
                    "loan_id": str(loan_id),
                    "order_id": str(order.id),
                    "investor_account_id": snapshot["investor_account_id"] if snapshot else "",
                    "investor_name": snapshot["investor_name"] if snapshot else "",
                    "evidence_source": "confirmed at allocation"
                    if snapshot
                    else "historical order metadata (unverified)",
                    "sandbox_notice_text": snapshot["sandbox_notice_text"] if snapshot else "",
                    "order_status": str(order.status),
                    "requested_amount_minor": int(order.requested_amount_minor),
                    "allocated_amount_minor": int(order.allocated_amount_minor),
                    "currency": str(order.currency_id),
                    "sandbox_notice_version": str(metadata.get("sandbox_notice_version", "")),
                    "sandbox_notice_confirmed_at": str(
                        metadata.get("sandbox_notice_confirmed_at", "")
                    ),
                }
            )
        )
    return buffer.getvalue()

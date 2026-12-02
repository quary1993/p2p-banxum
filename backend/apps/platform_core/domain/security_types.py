# IP of Webby-Soft SRL.
"""The security types open for new records (U33-DEC-21, 2026-12-02 design pass).

The investor design names seven security types. New securities, new loans and new originator
loans use only these seven. A record that already has another type keeps it: it stays valid, is
shown with its own name and can be edited without a change of type.
"""

from __future__ import annotations

# Value -> the design's name, in the design's order.
DESIGN_SECURITY_TYPES: dict[str, str] = {
    "real_estate": "Property mortgage",
    "equipment": "Equipment pledge",
    "vehicle": "Vehicle mortgage",
    "receivables": "Rights to payments",
    "share_pledge": "Company share pledge",
    "personal_guarantee": "Personal guarantee",
    "corporate_guarantee": "Company guarantee",
}

INVOICES_CLOSED_MESSAGE = (
    "Invoices are closed for new securities: record the pledged claim as Rights to payments "
    "and attach the invoice as a document."
)
PACKAGE_CLOSED_MESSAGE = (
    "Record each security of a mixed or asset-backed package on its own, with its type."
)


def closed_type_message(security_type: str, *, current: str | None = None) -> str | None:
    """Why ``security_type`` cannot be used for a new value, or ``None`` when it can.

    ``current`` is the type the record already has: keeping it is always allowed. The unsecured
    exception is checked by the callers (U33-DEC-38), because their message differs.
    """
    value = str(security_type)
    if value in DESIGN_SECURITY_TYPES or (current is not None and value == str(current)):
        return None
    if value == "invoices":
        return INVOICES_CLOSED_MESSAGE
    if value in {"mixed_collateral", "asset_backed"}:
        return PACKAGE_CLOSED_MESSAGE
    names = ", ".join(DESIGN_SECURITY_TYPES.values())
    return f"This security type is closed for new securities. Choose one of: {names}."

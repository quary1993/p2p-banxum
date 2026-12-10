# IP of Webby-Soft SRL.
"""The separately versioned statements used to confirm a new investment."""

CONSENT_REVISION = "2026-12-10"
_MANDATE = (
    ", including the mandate and special powers that I give to Garanta, the agreement on "
    "creditor solidarity where the loan has it and, for Swiss loans, collection in Garanta's name."
)
_RISK = ", and I understand that I can lose part or all of my investment."
STATEMENTS = {
    "primary_market_investment": (
        "I accept the Investment & Assignment Agreement" + _MANDATE,
        "I have read the risks in Clause 8.1" + _RISK,
    ),
    "secondary_market_purchase": (
        "I accept the Resale & Assignment Agreement" + _MANDATE,
        "I have read the risks in Clause 7.2" + _RISK,
    ),
}

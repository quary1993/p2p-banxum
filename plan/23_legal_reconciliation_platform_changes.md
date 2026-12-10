# 23. Legal reconciliation: platform changes (owner decisions of 10 December 2026)

Status on 10 December 2026. The release includes the contract controls below. The separate GTC and Fee Schedule publication is not part of this release.

The owner decided 147 differences between the Walder Wyss (WW) documents and the platform on 10 December 2026. The register is `tmp/BANXUM Legal Reconciliation.xlsx` (sheet DIFFERENCES, column "Row"). This file lists every decision that changes the platform, what this branch did, and what is still to do.

Words in this file:

- **IAA**: Investment & Assignment Agreement (primary order).
- **RAA**: Resale & Assignment Agreement (resale).
- **New Loan**: a Direct loan that Garanta arranges.
- **Existing Claim**: a Loan Originator (LO) claim, sold in a funding round (subscription).

## 1. Done on this branch

| Task | Register rows | What changed | Commit |
| --- | --- | --- | --- |
| L01 | 01.2 | Every public page has the footer line "Use of this website is subject to the Terms of Use", with a link to /legal/terms. | 79f546d |
| L15 | 05.5 | The resale price must be above 0% and in steps of 0.1 points (10 bps), at most 102%. The server refuses other prices at listing, edit and preview. The Sell dialog slider moves in 0.1-point steps from 0.1%; a typed amount goes to the nearest step. The help texts say so. | 0d2ee2b |
| L19 | 05.15 | Already true: rule C03 refuses a resale purchase from a due date until its payment is recorded, and today a resale completes at the purchase. A note at the rule says that the QES transfer (05.9) must check this again at the transfer. | 545d60e |
| L22 | 07.6 | `create_originator_loan` refuses a new legacy yield-priced offer. Only a controlled import of an older offer (`historical_legacy_offer`) can still create one. Existing offers keep their model. This also stops new immediate-assignment offers (04.19). | 545d60e |
| L07 | 04.11 | An order above the amount still open is refused, and the error states that amount. At allocation, an order that no longer fits closes as not invested; nothing is reserved; the order API returns `open_amount_minor`; the investor sees the open amount. No partial allocation. On an LO offer, a rest below the minimum investment closes the round at once and the LO keeps the rest. | caa4602 |
| L10 | 04.17, 06.4 | The campaign ends at 23:59 Europe/Zurich on the funding deadline. Count five settlement days after that date in the loan currency. The opportunity page, F01 balance eligibility, and the bank payout use the same deadline. A late bank transfer requires a reason in the bank and journal records. | 8f077ae |
| L12 | 04.22, 05.11 | The primary order shows the proposed IAA box 1 and box 2. The resale purchase shows the same two boxes for the RAA; the risk box is new there. | cb9aa09 |
| L24 | 07.18 | Two creditor solidarity particulars on each LO claim, "No" by default: admin create and replace forms, admin detail, IAA data snapshot (migration `originator_claims.0020`). | c9582d0 |
| L23 | 07.12 | Admin CSV "Assignment Register" for each LO loan (`admin/loans/<id>/assignment-register.csv`), with a link in the admin LO view. | 58b6d6e |
| L11 | 04.19, 07.3 | Before the LO is paid for a funding round, an admin records "Claim Purchase Annex signed, formalities done" with the reference and date (migration `originator_claims.0021`). The settlement refuses the purchases of a round without it; the settlement queue lists those loans. | bfbdc02 |
| L16 | 05.8 | Already true: an edit of the price needs a new acceptance of the listing terms, bound to the new price (audit A-36). No change. | - |
| L21 | 06.12 | Admin CSV of the sandbox notice confirmations of a loan (`admin/loans/<id>/sandbox-confirmations.csv`). The notice text stays configurable; it waits for WW (request 20). | b5daaec |
| - | Fee Schedule | Separate document release. No publication in this deployment. | 0d0131e |

## 2. Partly done

### L07 (04.11), New Loan part

The decision: when less than the minimum investment is open, the loan counts as funded at once, and for a New Loan the rest becomes Garanta's retained share (own money). This needs the retained portion (L04). Until then, a Direct loan behaves as before: it stays open until its deadline, and a partial close reduces the principal.

## 3. To do in a later run

Each item gives the decision, the design, and what it depends on.

### L04: Garanta retained portion (03.10, 04.28, 06.5, 07.5)

Decision (option A): a loan field "Garanta retained portion", paid from Garanta's operating bank account and kept apart in the ledger. It is not an investor holding (no resale, no vote). The project page shows "Banxum invests" when the share is above 0. The platform does not publish a Romanian loan with a share of 0.

Design:

1. Loan field `garanta_retained_principal_minor` (Direct and LO loans), set in Create and Edit loan, frozen at publication.
2. Investor capacity = principal minus the retained portion.
3. Ledger: a new account type for Garanta's own funding. At the funding close, Garanta's bank payment funds the retained portion together with the investors' money (one disbursement to the borrower).
4. Repayments: the distribution gives the retained portion its pro rata share of principal, interest, penalty and prepayment compensation (06.9), booked to Garanta, never to an investor balance.
5. Statements and reports: show the retained portion as a separate line (not an investor).
6. "Banxum invests": true when the retained portion is above 0 (in addition to the current rule for Garanta's investor accounts).
7. Publication check: a loan to a Romanian borrower needs a retained portion above 0.
8. 04.11 New Loan rest: when less than the minimum is open, the rest is added to the retained portion and the loan counts as funded.

Risk: this changes the funding close and the repayment distribution. It needs its own tests for the ledger balance, and a migration plan for open loans (retained portion 0).

### L20: Prepayment compensation (06.9, 07.7)

Decision: configurable on the loan (default 2%), stated in the contract, collected and distributed in full to the investors.

Design:

1. Loan field `prepayment_compensation_bps` (default 200), copied into the Special Conditions (Article 7) and IAA Clause 1.
2. In the repayment-in-advance flow (`servicing.services`, advance repayment plan), after the overdue items and the accrued interest: compensation = rate × principal prepaid, capped at the ordinary interest avoided under the remaining schedule. The borrower's payment must cover it before principal.
3. Distribution: a new component "prepayment compensation", shared pro rata to all holders (and the retained portion, L04). LO claims: as interest participation (07.7).
4. Transactions and tax report: a separate line.

Depends on: L04 for the retained portion's share.

### L06: Contract data with (i) help texts and tax option (04.5, 04.6, 04.8, 06.2)

Decision: the IAA Clause 1 data are fields in Create and Edit loan and in the LO import, with an (i) help text each; calculated values (interest rate) come from the platform; the admin enters the penalty rate and the prepayment compensation rate; the tax option is set for each loan. A publication check refuses a loan with a missing field.

Design: a "Contract data" part in the loan forms; the fields go into the IAA data snapshot; the publication check lists the missing fields.

### L03: Common particulars section (03.9, 04.29)

Waits for the WW template (request 3). Then: the particulars fields (with L06 and L24), a completeness check before publication, a frozen record at publication, and the section rendered inside each IAA. The particulars also state the round minimum ("none" allowed) for an Existing Claim (04.19).

### L05: IAA route templates and IAA data (04.1–04.4, 04.7, 04.9, 04.10)

Waits for the changed IAA from WW. Then: two templates (New Loan, Existing Claim) from v1.34 without the review notes; the party block from the GTC contract record; one IAA number = the order number (PIO-/LOQ-) in the PDF, Transactions, the email and Documents; the acceptance snapshot as the Project Information version, risk class "N.A."; the exact versions in the IAA PDF; the GTC version from the contract record. The template checkbox labels must be the texts of L12.

### L14: One RAA per route (05.1–05.4, 05.13)

Waits for the changed RAA from WW. Then: two RAA templates; the seller accepts the RAA at listing (today: the listing terms), the buyer at purchase; the executed RAA goes to both parties' Documents after the transfer; parties shown by name and Account ID only; versions in the RAA PDF.

### L08: Confirmation email contents (04.12)

The order confirmation email states the parties, the IAA number, the document versions, the amount, the time with the time zone, and a link to the IAA PDF. Depends on L05 (IAA number and PDF).

### L13: Transaction details and statement items (04.24, 05.14)

Investment entry details: borrower, loan and IAA references, rate, maturity. Portfolio statement: final loan principal and funded principal. Resale entries: loan, agreement references, transfer time, assignment reference.

### L18: Resale offer disclosures (05.12)

An "Arrears history" summary (installments paid on time, paid late, the longest delay) and the loan particulars (L06) on the resale offer page and in the final quote.

### L02: Identification file from Didit (02.1)

At approval, download the identification file (document images and check result) from Didit, store it encrypted on the platform, keep it 10 years after the account closes. Needs the Didit API for the file download and the encrypted file store.

### L09 and L17: QES-dependent items (04.13, 04.14, 05.9)

These depend on the Swisscom QES work on branch `feat/swisscom-qes-signing` (another agent). This branch does not change the signing code.

- 04.13: Assignment Effective Time = the later of the payout and Garanta's signature.
- 04.14: the signature page shows the IAA number and the verified identity.
- 05.9: the resale is reserved at the buyer's confirmation with a margin of two days' interest; the transfer happens when Garanta's signed document arrives; the reservation lapses after 2 business days. Rule C03 (05.15) must be checked again at the transfer.

## 4. Notes for the merge

- `originator_claims` has two new migrations (0020, 0021). If `main` has new migrations in that app, renumber or add a merge migration.
- The OpenAPI schema and the generated client changed (`open_amount_minor`, `campaign_expires_at`, `closing_deadline`, solidarity and Annex fields, two CSV endpoints). Run `make check-generated` after the merge.
- The owner confirmed five settlement days for the contract and the platform. This replaces three days in earlier F01 decisions.
- The admin records the Annex for the published round before any assignment, holding or originator payable is created. An unsigned round keeps its reservations in the failed-close process. Do not invent a signature for an older round.
- New primary and resale purchase acceptances record both statements displayed to the investor and their revision. A seller must accept the terms again for each price edit, even when returning to an earlier price. Invalid older prices cannot be bought.
- Closing a funding round does not end the originator's retained share. The Swiss notice export uses the name, account, text, version and time recorded at allocation. Older evidence without a snapshot is identified as unverified.

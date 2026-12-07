# Admin Console UI/UX TODO

## 2026-12-02 — Declaration decisions and settlement tasks

- The decision form clears when the officer changes investor or declaration version. An outdated decision offers a reload. Finance opens the originator and currency from the task. If the batch has closed, the settlement form is unavailable.
- Check keyboard focus after a declaration reload and after settlement. Focus should return to the new answers or the settlement result. Priority is important.

## 2026-12-02: Task view with the work of the task

- Screen or component: Tasks, the open task (`frontend/src/adminConsole/AdminTasksPanel.tsx`, `TaskActions.tsx`).
- Current first-version behavior: a wide view. Left: the work of the task with its record selected (declaration review, KYC case, payout IBAN, failed return, withdrawal, settlement calendar, Swiss creditor mode, account status for a closure request), or a link to the loan in Manage or to Finance ops. Right: the task record, its form and its history. A task of a declaration review, an IBAN request, a settlement calendar or a failed return does not close alone.
- Required admin-console improvement: put the loan actions that a task needs (retry of a funding close, resume or close a paused round, default decision) in the task instead of a link; show the name of the account, not only its links; hide "Resolve" for a task that closes with its record, instead of the server's refusal.
- Manual check (important): with an admin without the compliance role, open a "Compliance review" task. The task must say who decides. With the compliance role, close the review in the task: the task becomes Resolved, the investor can invest, and the investor's notification centre shows the notice.
- Priority: important.

## 2026-11-25: Authenticator setup

- The form identifies which code needs correction. An exhausted email code leads back to password entry for a new setup.
- Manual check (important): test a new admin on a phone with email-code autofill enabled. The email suggestion must not populate the authenticator field. A restart must not keep the previous QR code on screen.

## 2026-11-24: Forms during session and data checks

- Admin sign-in, open tasks, and loan status settings keep unsaved input during background checks.
- Regression check: leave the sign-in form open for more than one minute. In a task, type a note and refresh the task data. The note must stay; fields you did not edit must show the latest server values. Priority: important.

This file captures admin console UI/UX work owned by the Codex implementation agent. Claude Design is not responsible for admin console design or redesign; Claude Design should focus on user-facing/public/investor UX.

Entries are a dated implementation history. Earlier “no UI” entries describe the state of their original backend slice and are superseded by later completion entries; they must not be read as the current product state.

## Standing Instruction

### 2026-09-07: Funding Windows

- Current behavior: direct and LO funding dates allow at most 50 inclusive subscription dates; hints explain the cap and source coverage. Expired direct campaigns expose deterministic resolution rather than manual reservation release/cancellation.
- Follow-up: show a calculated last subscription date beside any future duration input, and keep actual failed-close incidents prominent without suggesting an admin choice of funding outcome.
- Priority: nice-to-have.

Admin console screens should be implemented as complete operational UI by Codex during the relevant implementation slices. The admin console should be dense, clear, restrained, auditable, and optimized for repeated operational work rather than marketing-style presentation.

When an implementation slice builds or touches admin console UI, record follow-up items here. Do not move admin console UI/UX work to `docs/claude-design/TODO.md`.

Each entry should include:

- Date.
- Screen or component.
- Current first-version behavior.
- Required admin-console improvement.
- Priority: blocking polish, important, or nice-to-have.

## 2026-06-01: Initial Admin Shell

- Screen or component: admin portal shell, layout, navigation, dashboard entry points.
- Current first-version behavior: simple root React scaffold shell with top bar, module navigation preview, and status summary.
- Required admin-console improvement: Codex should implement the final admin information architecture, dense navigation, dashboard/task entry point, responsive operational layout, component tokens, table/form states, and consistent admin status language as admin screens are built.
- Priority: important.

## 2026-06-02: Admin Authentication Foundation

- Screen or component: admin login, admin email-code confirmation, and superadmin admin-user creation screens.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, and tests exist.
- Required admin-console improvement: Codex should implement the full admin authentication journey, including password entry, email-code confirmation, locked/error states, resend/cooldown messaging, first superadmin bootstrap guidance, regular-admin creation form, and audit-friendly operational copy.
- Priority: important.

## 2026-06-02: KYC Manual Review And Account Controls

- Screen or component: KYC manual-review queue, KYC case decision panel, account restrict/lock/close/reactivate controls.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, append-only evidence models, and tests exist.
- Required admin-console improvement: Codex should implement the full admin compliance workflow, including queue filters, risk/status badges, provider-reference display, evidence summaries, decision forms, non-overridable sanctions/decline messaging, re-verification flow, account-control confirmation dialogs, closure clean-account confirmation copy, audit trail display, and clear distinction between Didit provider review and Garanta internal review.
- Priority: important.

## 2026-06-02: Admin Operations Task Queue

- Screen or component: admin task queue, task detail, task event history, audit-log search.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, append-only task-event evidence, and tests exist.
- Required admin-console improvement: Codex should implement the admin operational task workflow, including dashboard entry point, filters, saved views, SLA/due-date states, priority indicators, assignment controls, related-object links, empty states, task completion/cancellation copy, task event history display, and audit-log search ergonomics.
- Priority: important.

## 2026-06-02: Borrower Entity Foundation

- Screen or component: borrower list, borrower detail, KYB/compliance status controls, borrower document panel, investor-disclosure preview.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, borrower/document/event models, append-only borrower event evidence, and tests exist.
- Required admin-console improvement: Codex should implement the admin borrower workflow, including dense borrower search/filter table, create/edit forms, KYB status confirmation copy, compliance-hold indicators, optional financial disclosure inputs with currency/minor-unit formatting, operational fields, document linking/upload states, clean-scan visibility states, investor-disclosure preview, and borrower event history.
- Priority: important.

## 2026-06-02: Ledger Balance Ageing Operations

- Status (2026-11-20): historical entry. Penalty mode and the daily penalty are removed (U33-DEC-04) and the 56-day return rule with failed returns and settlement calendars is built (18.4; Finance: failed returns, record a returned transfer, verify a return account from a deposit, settlement calendars).
- Screen or component: investor payout-instruction management, balance-ageing scan, forced-withdrawal queue, penalty-mode review.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, payout-instruction model, ageing scan service, forced-withdrawal request generation, penalty-mode transition evidence, and tests exist.
- Required admin-console improvement: Codex should implement operational screens for registering verified payout IBANs, reviewing active payout instructions by investor/currency, running or inspecting balance-ageing scans, seeing due reminders, identifying forced-withdrawal requests, reviewing lots moved into penalty mode because no usable IBAN exists, and linking each item to ledger evidence/audit events.
- Priority: important.

## 2026-06-02: Document Templates And Clickwrap Evidence

- Screen or component: superadmin document-template/version editor, template publication workflow, clickwrap evidence viewer.
- Current first-version behavior: no UI was implemented in this slice; only backend API, OpenAPI schema, generated TypeScript client, immutable template versions, publication service, current-template lookup, clickwrap acceptance evidence, append-only guards, and tests exist.
- Required admin-console improvement: Codex should implement the superadmin template editor and publication flow, including category/key/language selection, body editor, checkbox-label editor, variable-scope helper panel, placeholder validation errors, legal-review reference fields, version history, current-published marker, acceptance evidence search, and links from transaction/admin workflows to accepted document evidence.
- Priority: important.

## 2026-06-05: Daily Operations Dashboard API

- Screen or component: admin daily operations dashboard.
- Current first-version behavior: backend-only dashboard API is available at `/api/v1/admin-ops/dashboard/`; it returns summary counters, currency-level operational buckets, and short queues for tasks, KYC review, bank-operation exceptions, withdrawals, balance ageing, funding loans, servicing due items, risk loans, secondary-market approvals, unsettled FX, failed email outbox messages, and reconciliation breaks.
- Required admin-console improvement: Codex should implement the full dashboard screen using this API, including dense KPI cards, currency bucket table, queue tabs, severity/status badges, due/overdue states, drill-through links to the owning operational screen, refresh controls, empty/error/loading states, and a compact responsive layout suitable for daily finance/compliance operations.
- Priority: important.

## 2026-06-05: Admin Shell And Daily Operations Dashboard

- Screen or component: `/admin` console shell, admin login entry, daily operations dashboard, queue detail drawer, currency operations table.
- Current first-version behavior: implemented a Codex-owned admin console route using the generated admin dashboard API. In preview/test mode it uses isolated dummy admin operations data; in live mode it fetches `/api/v1/admin-ops/dashboard/`. The shell includes dense left navigation, top status bar, KPI cards, queue selector, queue table with status/priority/due indicators, item detail drawer with metadata, refresh/error/loading/empty states, and currency-level operation summaries. Admin email/password plus email-code login UI is present and uses the generated admin auth mutations outside preview mode.
- Required admin-console improvement: implement module-specific drill-through workflows from each queue item, including task detail/update, KYC manual decision forms, bank-operation reconciliation screens, withdrawal finalization, ageing scan review, loan close/servicing/risk note actions, secondary-market approval, FX settlement declaration, failed-email handling, reconciliation snapshot investigation, audit timeline display, and permission-specific controls for superadmin-only surfaces. Add explicit admin role/permission labels when the backend exposes finer-grained roles.
- Priority: important.

## 2026-06-05: Admin Operations Task Queue UI

- Screen or component: `/admin` Tasks navigation item, operational task table, task filters, create-task modal, task detail/update drawer, task event history.
- Current first-version behavior: implemented the task queue with generated admin task list/create/patch/event APIs in live mode and isolated local preview updates in dummy mode. Admins can filter by status, priority, type and text; create internal tasks; inspect task metadata; update title/type/status/priority/due date/notes/completion note; use quick status actions; and view append-only task lifecycle events returned by the backend. Preview/test mode includes dummy tasks and event history without backend calls.
- Required admin-console improvement: add assignment controls once admin-user search/listing is exposed, richer saved task views, SLA color rules based on backend-provided current time, related-object deep links to each owning module screen, event metadata expansion, and bulk task operations if operations volume requires it.
- Priority: important.

## 2026-06-05: Admin Module Completion First Version

- Screen or component: `/admin` Compliance, Finance ops, Loans, Reports, and Superadmin settings navigation items.
- Current first-version behavior: implemented module-owned operational panels using the generated backend API client. Compliance shows the KYC manual-review queue, AML decision form, and account-access controls. Finance ops includes lender deposit declaration, payout IBAN registration, balance lookup, ageing scan, reconciliation snapshot, withdrawal finalize/cancel, borrower disbursement, FX delta/realized reports, and FX external settlement declaration. Loans includes borrower and loan tables, borrower creation, loan draft creation, publish/deterministic deadline resolution/cancel/release-order actions, servicing repayment/status/risk-note/recovery actions, and secondary-market approval/reject/remove forms. Reports includes report generation and audit-event search. Superadmin settings includes document template version listing, template create/publish, admin-user creation, and account-access controls. Preview mode uses dummy data and local action confirmations; live mode posts only through generated API hooks.
- Required admin-console improvement: replace ID-only action inputs with deep links and prefilled module context from dashboard/task rows once backend list/detail APIs expose the needed records. Add admin-user search/listing for assignment and access controls; evidence-file upload widgets for payment/servicing actions once storage endpoints are exposed; document acceptance evidence search; borrower document linking and investor-disclosure preview panels; report download helpers for base64 CSV/PDF/ZIP responses; richer validation for integer minor-unit fields; and permission labels if Garanta later adds more granular compliance/finance roles beyond admin/superadmin.
- Priority: important.

## 2026-06-05: Admin Console Audit Follow-Ups

- Screen or component: admin data tables on Compliance, Loans, Reports and other dense module screens.
- Current first-version behavior: added CSS containment so cards inside admin grids can shrink and wide tables scroll within their own table wrapper instead of causing page-level horizontal overflow on narrow screens.
- Required admin-console improvement: before launch, run a dedicated mobile/tablet pass for the admin console and decide whether the densest tables should remain horizontal-scroll tables or become stacked row cards below the mobile breakpoint. Admin is desktop-primary, so this is not blocking once page-level overflow is contained.
- Priority: nice-to-have.

- Screen or component: `/admin` route access UX.
- Current first-version behavior: live `/admin` renders the admin login flow, and all admin data/actions are backend-enforced through admin-only endpoints. There is no separate frontend role redirect because the SPA does not yet have a current-user role/session bootstrap endpoint for pre-routing.
- Required admin-console improvement: when a current-user/session endpoint exposes account type and admin status, add a route guard that redirects non-admin authenticated users away from `/admin` and shows a concise unauthorized state. This is defense-in-depth and UX polish, not the security boundary.
- Priority: nice-to-have.

- Screen or component: high-impact admin mutations, including admin-user creation, document-template publication, borrower disbursement, recovery, and FX settlement declaration.
- Current first-version behavior: forms are backend-gated, CSRF-safe, idempotent, and audited, but they submit directly from the form.
- Required admin-console improvement: add dedicated confirmation dialogs with operation summaries and typed confirmation phrases for irreversible, cash-moving, or legal-evidence mutations. Use module-specific copy rather than native browser confirm dialogs.
- Priority: important.

## 2026-06-05: Admin Console Drill-Through And Evidence Operations

- Screen or component: Compliance manual-review queue, Loans/Borrowers operations, primary-market and servicing actions.
- Current first-version behavior: KYC, borrower, and loan tables now support row selection and pass selected context into related action forms. Selected borrower/loan/case context is shown in compact context bars. Funding close, order balance release, recovery, secondary-market approval/rejection/removal, and template publication now use dedicated confirmation dialogs with operation summaries before submission.
- Required admin-console improvement: continue replacing ID-only inputs with backend-backed search/select controls once list/detail endpoints expose the required records, especially investor/user search, withdrawal request list/detail, primary-order list/detail, secondary listing search, and stored-file/evidence selection.
- Priority: important.

- Screen or component: Reports panel.
- Current first-version behavior: live generated report responses now expose artifact metadata, checksum, manifest, content preview, and a download button that handles plain-text and base64 CSV/PDF/ZIP responses. Preview mode still avoids generating dummy report artifacts.
- Required admin-console improvement: add saved report presets, report history browsing, object-storage artifact links once report persistence is implemented, and clearer superadmin-only labels for restricted KYC/audit/tax/full-export reports.
- Priority: important.

- Screen or component: high-impact cash-moving/legal-evidence forms.
- Current first-version behavior: confirmation dialogs cover several high-impact direct actions, but form-submit actions such as borrower disbursement, lender deposit declaration, withdrawal finalization/cancellation, FX settlement declaration, recovery fee/cost variants, admin-user creation, and account closure still rely on form review plus backend validation.
- Required admin-console improvement: extend the confirmation-dialog pattern to every irreversible, cash-moving, account-access, or legal-evidence mutation, preferably with backend-provided operation summaries where available.
- Priority: important.

## 2026-06-06: Reconciliation Break Task Sync

- Screen or component: admin daily dashboard reconciliation-breaks queue and operational task queue.
- Current first-version behavior: added a backend/API sync action that scans reconciliation snapshots with non-zero reconciliation differences, account-sign anomalies, or investor balance lot-vs-liability integrity breaks and creates idempotent `payment_reconciliation` admin tasks. The admin dashboard shows a `Create tasks` action when the reconciliation-breaks queue is selected; live mode posts to the generated sync endpoint and preview mode shows local explanatory feedback.
- Required admin-console improvement: add drill-through from each reconciliation-break task to the underlying snapshot, show the snapshot's detailed sign/investor-integrity metadata in a structured investigation panel, allow admins to mark the break as explained/corrected with evidence references, and add backend-backed saved views for unresolved reconciliation exceptions.
- Priority: important.

## 2026-06-06: Primary Campaign Cancellation Action

- Screen or component: Loans panel, primary-market loan detail/actions for published campaigns.
- Current first-version behavior: the Loans panel exposes manual pre-deadline cancellation and deterministic funding-deadline resolution through generated API hooks. Manual cancellation requires a reason, includes an investor message field, and uses a danger confirmation dialog that explains balance-reservation release and immutable evidence. For expired loans, the resolver uses the threshold frozen at publication: at/above it closes at the subscribed amount; below it cancels and refunds. A failed resolution becomes non-public, preserves reservations, and appears as an urgent operations task for targeted retry or cancellation. Selected loan context shows status, funding deadline, committed principal, and total principal.
- Required admin-console improvement: replace the current selected-loan-only context with a dedicated published-campaign detail drawer showing pending/allocated order counts, projected released principal, affected investor/order rows, and direct links to cancellation evidence, released order events, restored balance lots, and loan audit events. Add clearer post-action summaries from the cancellation/scan response, especially when multiple campaigns are cancelled or skipped.
- Priority: important.

## 2026-08-05: Deterministic Funding-Deadline Resolution

- Screen or component: Loans table Manage dialog, funding queues, and urgent task handling.
- Current first-version behavior: direct-loan drafts default to a 50% minimum subscription and allow a case-by-case override before publication. Publication freezes that disclosed threshold. Once the Europe/Zurich deadline passes, the same resolver used by the scheduler and admin compares committed principal with the exact rounded-up threshold under the loan row lock. It closes full/partial automatically when met and cancels/refunds below it; there is no discretionary close button. Routine KYB expiry does not block close, while explicit compliance holds and adverse/review states remain blocking controls. Processing failures remove the opportunity from investor browse, preserve all reservations, create/reopen one urgent task, and send the configured operations email.
- Required admin-console improvement: add a structured failure investigation view that surfaces the failure event, committed/order conservation summary, task timeline, retry result, and cancellation/refund evidence without asking operators to interpret raw metadata.
- Priority: important.

## 2026-06-06: Final Loss-Recognition Admin UX

- Screen or component: Loans panel, servicing/risk actions.
- Current first-version behavior: the backend exposes a strict final default loss-recognition endpoint for defaulted loans. It closes all remaining active holdings, records immutable per-investor loss lines, and moves the loan to written_off. The Loans panel still exposes the day-to-day servicing status, risk-note, and recovery-payment workflows; final loss recognition is not presented as a casual generic write-off action.
- Required admin-console improvement: if this workflow is exposed in the admin console, design it as a separate advisor-approved final-resolution flow with a clear policy checklist, investor impact summary, component-loss review, evidence reference, and explicit confirmation. It must not look like an ordinary edit/remove/write-off button.
- Priority: blocking polish.

## 2026-06-16: Admin Entity CRUD Tables

- Screen or component: Loans, Borrowers, Document templates, and Superadmin user-account directory.
- Current first-version behavior: added backend-searchable, dense entity tables with search/filter controls in the table header, a create action in the header, and row-level action columns. Borrowers and loans open edit modals backed by the existing PATCH endpoints. Document templates expose create-version and publish-version actions while preserving immutable version history. User accounts are searchable through the admin lookup endpoint and route status changes through the audited account-access workflow.
- Required admin-console improvement: add true detail drawers for each entity with event history, related documents/evidence, and linked operational queues. Physical remove/delete remains intentionally unsupported for borrowers, loans, template versions, and users because these are audit/evidence entities; future "remove" semantics must be explicit domain transitions such as loan cancellation, listing removal, account closure, or template supersession.
- Priority: important.

## 2026-06-23: Admin Manual And Launch Operations Update

- Screen or component: admin manual, Finance Ops deposit instructions, Superadmin document-template operations, Reports/document downloads.
- Current first-version behavior: the admin manual source now documents the current CHF/EUR collector accounts, the verified CHF QR-bill behavior, the generated lender user agreement and project investment confirmation PDFs, and the current CRUD/search/autocomplete admin flows. `docs/runbooks/go-live-checklist.md` now centralizes go-live, admin operations, provider validation, and before-real-money test checklists.
- Required admin-console improvement: keep the manual in sync after future changes to collection accounts, provider behavior, generated document delivery, or admin CRUD flows. Add screenshots/figures for any new detail drawers, object-storage artifact links, or final loss-recognition UI if those are introduced.
- Priority: important.

## 2026-06-25: Users Module And Read-Only Impersonation

- Screen or component: `/admin` Users module, account access controls, superadmin read-only investor view.
- Current first-version behavior: added a dedicated Users navigation item with backend-side search, filters, pagination, row-level account-access controls, admin-user creation, and a superadmin-only read-only view action for non-admin users. The read-only view opens the existing investor portal with a short-lived signed impersonation token, displays a support/audit banner, disables visible investor mutation entry points, and leaves the real authenticated session as the superadmin. Investor-portal read/download endpoints scope data to the selected investor while generated documents/reports are audit-attributed to the superadmin.
- Required admin-console improvement: update the visual admin manual screenshots and workflow chapters so user account actions are taught from the Users module rather than Superadmin Settings or Compliance. Add a future impersonation-audit drawer showing recent `admin.readonly_impersonation_started`, `document.artifact_rendered`, and report-generation audit events for the selected user, visible only to superadmins.
- Priority: important.

## 2026-06-25: QA Development Mode

- Screen or component: `/admin` QA mode section.
- Current first-version behavior: added a superadmin-only QA panel backed by guarded platform-core APIs. In non-production environments with `QA_DEV_MODE_ALLOWED=true`, superadmins can enable QA mode, capture a database snapshot, advance the simulated platform clock by whole days, replay daily scheduled jobs for crossed Europe/Zurich business dates, inspect the last replay result, and revert the database to the entry snapshot. The backend rejects QA mode in production regardless of UI state. Revert restores database state and may sign the operator out; file/object storage and external provider side effects are not rolled back.
- Required admin-console improvement: after QA has been exercised on staging, add a small history/diff drawer for recent QA advances, including failed scheduled-job summaries and links to the generated scheduled-job run evidence. Add a staging-only visual banner across the admin shell while QA mode is enabled so operators cannot miss that time is simulated.
- Priority: important.

## 2026-06-25: User Accepted-Document History

- Screen or component: `/admin` Users module, row-level Documents modal.
- Current first-version behavior: admins can open a selected user's accepted-document history from the Users table. The modal lists historical clickwrap acceptances with human-readable identifiers, template titles, accepted timestamps, context labels, and content-hash prefixes. PDF/CSV artifacts are generated on demand through admin-scoped endpoints, and the rendered artifact is audited to the admin actor rather than the user. Legal terms and transaction-agreement PDFs are not emailed by default.
- Required admin-console improvement: update the admin manual screenshots/workflows to include the Users document-history action. Add a future evidence drawer with recent `DocumentRenderedArtifact` rows, full checksum/manifest display, and links from related orders/listings/loans back to the accepted document.
- Priority: important.

## 2026-07-04: Borrower Selected-Public Disclosure Fields

- Screen or component: Loans module, Borrowers table and borrower create/edit modals.
- Current first-version behavior: borrower records now include selected-public business classification, registered address, and contact-info fields, plus internal-only ownership, bank-account, KYB/AML-observation, and financial-risk notes. The borrower table shows classification and whether it is public; create/edit modals expose per-field public checkboxes for the selected-public fields and internal-only text areas for the operational notes.
- Required admin-console improvement: add a borrower detail drawer with a side-by-side "internal record" and "investor disclosure preview" so admins can verify exactly what lenders will see before publishing loans. Add richer validation/copy for structured bank-account details if Garanta standardizes a schema beyond free-form notes/JSON.
- Priority: important.

## 2026-07-07: Publish-Time Schedule Review

- Screen or component: Loans module, row-level Manage dialog, draft-loan publish action.
- Current first-version behavior: choosing `Publish loan` now shows the contractual repayment schedule before the final publish button. The table lists instalment number, due date, paid-before-publication checkbox, instalment amount, principal, interest, outstanding principal after the instalment, and generated/manual source, with original principal, financeable principal, scheduled principal/interest/total, already-paid, and remaining-principal reconciliation summaries. Every admin loan-schedule table, including the original-loan preview, publish reviews, servicing schedule, and advance-repayment old/new comparison, ends with a bold totals row separated by a darker rule; running outstanding-after balances are intentionally not summed. Past due rows default to selected as paid before publication; toggling keeps the selection as a contiguous prefix. Live mode blocks final publish if the current server-generated schedule cannot be loaded or if original scheduled principal minus selected paid principal does not equal the financeable principal.
- Required admin-console improvement: when Garanta approves manual schedule changes, extend this same schedule review area into a controlled edit workflow with reason codes, validation against principal totals, schedule-version preview, audit evidence, and maker-checker if required. Add a clearer imported/ongoing-loan wizard if this becomes a frequent operational workflow. Do not allow arbitrary free-form schedule edits outside this audited workflow.
- Priority: important.

## 2026-07-08: Refinancing Fields And Original-Schedule Viewer In Loan Forms

- Screen or component: Loans module, loan create/edit modals, refinancing checkbox section.
- Current first-version behavior: the create/edit forms expose a "Refinancing loan" checkbox that reveals original principal/interest/term/repayment-type/interest-only/start-date inputs and renders a readonly client-side preview of the original schedule using the selected original repayment type. The first-payment-date input was removed; the backend derives it as loan start date + 1 month. Payloads only carry original fields when the checkbox is on. The Loans table shows each loan's canonical title together with its borrower legal name, UUID, status, and funding progress so operators do not have to infer the borrower from an identifier.
- Required admin-console improvement: the preview duplicates backend schedule math client-side and can drift from the authoritative computation. Add a draft-preview endpoint (or reuse the original-schedule endpoint pre-publication) so the form viewer always shows the server-computed original schedule, and surface backend validation errors inline per original field.
- Priority: nice-to-have.

## 2026-07-08: Refinancing Publish Wizard Step Gating

- Screen or component: Loans module, Manage dialog, publish action for refinancing loans.
- Current first-version behavior: publishing a refinancing loan is a two-tab review ("1. Original loan schedule" with the paid-before-publication checkboxes and remaining-outstanding reconciliation, "2. Loan schedule" readonly with the publish button). Step 1 is the default and a "Continue to loan schedule" button advances, but the step-2 tab can also be clicked directly, so "visited step 1" is implicit rather than enforced.
- Required admin-console improvement: add an explicit confirmation affordance on step 1 (for example a "reviewed original schedule" checkbox or disabling the step-2 tab until continue is pressed) and show a compact summary of the step-1 selections (paid count, remaining outstanding) next to the publish button on step 2.
- Priority: nice-to-have.

## 2026-07-08: Manage Borrower Repayment Prefill And Schedule Context

- Screen or component: Loans module, Manage dialog, "Record borrower repayment" action.
- Current first-version behavior: the schedule endpoint exposes immutable historical payment rows plus paid/outstanding state for the current schedule. The fixed regular-payment amount prefills from the true next outstanding installment; historical regular/advance payments are visibly separated from current future rows.
- Required admin-console improvement: add a compact "next due installment" summary above the form with due date, days early/late, outstanding principal, outstanding interest, and the source schedule version so the operator does not need to infer the payment target from a long table.
- Priority: important.

## 2026-07-08: Finance Ops Disbursement Form Has No Prefilled Defaults

- Screen or component: Finance ops module, Borrower disbursement card.
- Current first-version behavior: the form was minimally updated for the new contract (required BANXUM fee input plus optional override note) but the admin must type both amounts manually because the loan lookup payload does not carry principal and success-fee bps; the Manage-dialog disbursement action is the guided path with readonly defaults and override gating.
- Required admin-console improvement: either enrich the loan lookup payload with principal and success-fee bps so this card can prefill and mirror the same override rules, or reduce the card to a pointer at Loans -> Manage -> Borrower disbursement to avoid a second, less-guarded entry point for the same money movement.
- Priority: important.

## 2026-07-08: Admin Manual PDF And Figure Recapture After Refinancing-Loans Slice

- Screen or component: `docs/admin-manual/` rendered outputs (`BANXUM-Admin-Manual.pdf`, captured figures).
- Current first-version behavior: the manual content JSONs were updated for the refinancing-loans slice (refinancing checkbox + original loan data in loan create, two-step publish review, borrower disbursement in Manage with fee-at-disbursement defaults and override note, fixed-amount repayments plus repayment-in-advance with preview, Servicing operations card reduced to scan + risk notes). `manual.html` and `manual-print.html` were regenerated from the content JSONs with `node scripts/render.mjs` and `node scripts/build-print.mjs`. `BANXUM-Admin-Manual.pdf` was NOT regenerated because the PDF pipeline needs headless Chrome (`scripts/build.sh`), so the shipped PDF still contains the pre-refinancing text.
- Required admin-console improvement: re-run `docs/admin-manual/scripts/build.sh` on a machine with Chrome to regenerate the PDF, and recapture the affected screenshots/figures (loan create modal, publish wizard, Manage dialog, Servicing operations card, borrower disbursement form) since the UI changed; the annotated figure PNGs still show the old field layout.
- Priority: important.

## 2026-07-27: Finance Queue, Source-IBAN Verification, And Withdrawal Actions

- Status (2026-11-20, audit step 3, S3-1): a lender deposit does not verify its source IBAN any more. After a deposit the admin verifies the paying account in "Verify a return account from a deposit": the holder against the legal name from the identity check, no collecting or intermediary account, and an evidence reference. The text below about automatic verification is historical.
- Screen or component: Finance Operations, lender-deposit and payout-instruction forms, Daily Dashboard withdrawal drawers.
- Current first-version behavior: Finance Operations begins with a bounded pending-work table that combines unresolved finance tasks and actionable finance dashboard queues. Lender deposits require a checksum-valid source IBAN and automatically establish that exact investor/currency account as a verified payout instruction. Admin-entered payout instructions are additive and no longer disable verified deposit-source accounts. Investor requests for another IBAN create a linked payout-verification task automatically; verifying the exact instruction resolves that task. Requested and forced withdrawals can be finalized or cancelled directly from their dashboard drawer with the same backend-backed form used in Finance Operations; the old deferred-action message was removed.
- Required admin-console improvement: add a dedicated payout-instruction review drawer that shows the requesting investor, masked and full-on-demand IBAN, account name, prior verified accounts, task event history, and verification evidence checklist. Add an explicit external-bank payment confirmation summary before finalizing a withdrawal, and server-backed pagination if the combined finance work table outgrows its bounded launch view.
- Priority: important.

## 2026-07-27: Disbursement-Gated Servicing And Repayment Review

- Screen or component: Loans table, Manage loan dialog, borrower-disbursement and borrower-repayment actions.
- Current first-version behavior: funding close leaves the loan in `Funded`, which now means the lender money is committed but the borrower payout is still pending. A successful disbursement uses the configured currency collection account when the client leaves it blank, requires transfer plus BANXUM fee to clear borrower payable exactly, and moves the loan to `Active`. Repayment actions are unavailable until that transition. Regular repayments more than one day before due date require an explicit acknowledgment that the admin intends to collect the full contractual installment; the advance-repayment path previews exact ACT/365 accrued interest, interest-covered-through dates, elapsed days, principal allocation, and regenerated future schedule.
- Required admin-console improvement: add a compact immutable disbursement summary/timestamp to the loan context header, visually distinguish `Funded - payout pending` from `Active - servicing`, and keep the early-regular warning adjacent to the final confirmation. When evidence-file storage lands, attach the disbursement and repayment bank evidence directly from these actions.
- Priority: important.

## 2026-07-27: Canonical Loan Schedule History

- Screen or component: Loans Manage dialog schedule views and repayment previews.
- Current first-version behavior: full-loan schedules merge immutable historical regular/advance repayment rows with only the outstanding rows from the latest schedule version. Historical rows show the actual payment date and payment type; regenerated future rows preserve contractual due dates. Holding projections remain future-only and never duplicate paid history.
- Required admin-console improvement: review dense long-schedule ergonomics, add paid/advance/upcoming filters and sticky headers, and consider a collapsible audit-detail row that exposes schedule version, bank-operation evidence, and the interest accrual interval without putting internal IDs in the main table.
- Priority: important.

## Borrower document download path

- Borrower documents are metadata references to the shared stored-file foundation; no
  object-storage byte upload/download path exists yet anywhere in the platform (S3 Zurich
  integration pending, see admin_todo_tech.md "Object Storage and KYC Evidence Storage").
- Once file bytes are servable, wire an investor-scoped download for investor-visible,
  clean-scanned borrower documents (extend `download_investor_document` with a
  `borrower_document` kind) and replace the loan-detail Documents tab's copy-ID affordance
  with a real download button; add the matching admin-side download in the borrower
  documents workspace.

## Admin dashboard queue fixtures drift from the dashboard API (2026-07-27)

- Screen: Admin dashboard queues + Finance ops pending table (preview mode).
- Current first-version behavior: the withdrawal queue fixtures now mirror the API
  exactly (kind `withdrawal_request`, object_type `InvestorWithdrawalRequest`) after a
  drifted fixture masked a broken executable-withdrawal gate. Other queue fixtures still
  use lowercase object types (`kyc_case`, `loan`, `bank_operation`, ...) that do not match
  the dashboard serializer's model names (`KycVerificationCase`, `Loan`, ...).
- Required admin-console improvement: align all remaining queue fixtures with the
  dashboard API payload shapes so preview-mode tests exercise the same field values the
  live console receives; consider generating fixtures from the serializer.
- Priority: important.

## 2026-09-07: Loan Originator Administration And Settlement

- Screen or component: Loans, Loan Originators, originator-loan CSV import/manage
  dialog, Finance Operations originator settlement queue.
- Current first-version behavior: admins can search/create/update Loan Originators
  with optional off-platform KYB references, settlement instructions, active/blocked
  state and legacy premium-fee settings. Current LO loans are created separately
  with anonymized per-loan borrower disclosure, an explicit publish-legal-name toggle,
  coupon, interest/penalty participation, minimum investment, finite funding dates,
  post-boundary principal and a strict schedule/payment CSV. The
  combined loan table identifies the product and originator. Manage supports
  review/publish, hold, pre-deadline cancellation/refund, failed-close retry and replacement-import repayment recording. Subscribed expired or failed rounds cannot be cancelled instead of closing. Future resolution dates are rejected; operators must use the QA clock for staging time travel. Funding
  close activates holdings automatically without a separate admin activation step.
  Repayment confirmation shows investor credits, LO payable and Garanta costs; the
  admin schedule retains actual payment splits separately from future projections.
  The wide manage dialog uses the shared action-menu styling, waits for current
  evidence before showing actions, and keeps schedule scrolling inside the table
  at desktop, tablet and mobile widths. Finance Operations groups unsettled purchase and servicing payable by
  originator/currency and settles a complete batch with bank evidence; day-3/day-5
  states are visible and scheduler tasks are created.
- Required admin-console improvement: before production volume, add server-backed
  pagination to originator and settlement tables, an import-diff viewer that
  highlights changed future rows versus immutable prior payment rows, downloadable
  import validation evidence, and a maker-checker confirmation for external
  settlement. Keep originator legal name, public name, registration number, status,
  currency, oldest age, and payable totals visible; keep raw UUIDs behind copy
  controls rather than primary labels.
- Priority: important.

## 2026-08-04: Loan-Originator Retention Controls

- Screen or component: originator-claim create/edit form and Manage context bar.
- Current first-version behavior: admins may set an optional whole-number retention percentage in basis points while the claim is a draft. The Manage context separates total originator-owned principal from the ceiling-rounded required retained amount and the amount still available for sale. Published claims cannot change the declaration through the service, and the legacy Django admin field is read-only.
- Required admin-console improvement: replace the raw basis-point input with a percent/basis-point control that previews the retained and sellable amounts against the imported current outstanding principal before publication. Preserve the exact server values and do not duplicate the financial calculation as an authoritative client rule.
- Priority: important.

## 2026-09-09: Admin Loan Rate Comparison

- Screen or component: Loans table.
- Current first-version behavior: separate Loan interest rate and Investor yield columns show exact basis-point precision as annual percentages; values stay together within the existing horizontally scrollable table on narrow screens.
- Suggested improvement: consider sticky loan identity columns if more comparison fields are added, keeping both rates readable without losing row context.
- Priority: nice-to-have.

## 2026-09-09: QA Restore Controls

- Screen or component: Staging QA mode.
- Current first-version behavior: active regular admins can save a manual snapshot, restore it or restore the separate seed. Missing manual snapshots disable only that restore button. Production hides the section and rejects its endpoints. Successful restores refresh the session and page; changed restored credentials require login.
- Suggested improvement: show asynchronous restore progress if future baseline growth approaches the synchronous request timeout; keep the existing exclusive maintenance guard and transactional restore.
- Priority: nice-to-have.

## 2026-08-05: Universal Borrower-Payment Waterfall

- Screen or component: Loans > Manage > Record borrower repayment / Record recovery payment, plus Loan Originator replacement-import repayment review.
- Current first-version behavior: every direct and Loan Originator payment uses the server-owned order Garanta legal costs/recovery fee, penalty/default interest, contractual interest, then principal. Recovery admins enter evidence-backed obligations rather than a desired category split; the server derives current principal and the applied allocation. Loan Originator CSV `fee_minor` is treated as first-tier legal/recovery-cost evidence, and a replacement import is rejected when its split attempts to pay principal before a due higher tier.
- Required admin-console improvement: when legal-cost and penalty accrual evidence becomes structured data, replace manual recovery-obligation entry with an authoritative read-only obligation projection and evidence links. Until then, keep the four-tier preview and clearly distinguish amounts due from amounts applied.
- Priority: important.

## 2026-10-16: Platform Features Card (Superadmin Settings)

- Screen or component: Superadmin settings > "Platform features" card (`PlatformFeaturesCard` in `frontend/src/adminConsole/AdminModulePanels.tsx`), backed by `GET`/`POST /api/v1/admin/platform-features/` (superadmin only).
- Current first-version behavior: one row per platform switch; today only "Currency exchange (FX)" (`fx.enabled`, off by owner decision 2026-10-16). The row shows a switch, an On/Off tag, the description, and the last change (state, time, who, reason) from the setting history. Moving the switch shows a required "Reason for this change" field and a "Switch on"/"Switch off" button; the change goes through the audited settings service (new setting version with the reason and an audit event). Switching to the state it already has is refused ("... is already on. Nothing was changed.").
- Suggested improvement / required admin-console improvement: a "History" link with every version of the switch (the API keeps them in `PlatformSettingVersion`); a confirm dialog that says what investors will see before switching FX on; a link to the audit log filtered on `fx.enabled`.
- Priority: nice-to-have.

## 2026-11-10: Late and Default Days, Contract Termination (U33-DEC-09)

- Screen or component: loan Manage modal, actions "Late and default days" and "Record contract termination" (`frontend/src/adminConsole/AdminModulePanels.tsx`).
- Current first-version behavior: "Late and default days" shows the days in use (platform or contract) and lets the admin set the contract's own pair, or go back to the platform days, with a required reason; offered for draft, published, funded, active and late loans. "Record contract termination" takes the date (not in the future) and an internal note for a late or defaulted loan, recorded once; the status does not change. The loan list does not show the days or the termination date yet.
- Required admin-console improvement: none left from the first version (2026-11-10: the loan row shows contract days and the termination date; Superadmin settings has "Late and default days" with the pair check, a reason and the last change; loans follow new platform days at their next status check). Possible: re-check the open loans at once after a platform change.
- Priority: important.

## 2026-11-10: Account Closure Requests (U33-DEC-28)

- Screen or component: Tasks queue (`AdminTasksPanel`).
- Current first-version behavior: an investor's closure request opens an "Account access review" task titled "Account closure request CLS-YYYY-NNNN" with the checks to make (balances, investments, orders, listings, payments, KYC/compliance) and the investor's message. The request email goes to the support mailbox (`platform.support_email`, then `SUPPORT_EMAIL`). Closing the account stays the existing admin access action.
- Required admin-console improvement: none left from the first version (2026-11-10: the closure task opens the investor's account access and the investor's Help messages; Users has "Help messages" per user with the SUP-/CLS- references, topic, context, message and the team email status, and a closure request links back to its task). Possible: reply from the console instead of the support mailbox.
- Priority: important.

## 2026-11-10: Coming Soon (U33-DEC-17)

- Screen or component: loan Manage modal, action "Show as Coming soon" (`frontend/src/adminConsole/AdminModulePanels.tsx`).
- Current first-version behavior: for a draft loan, the admin sets the planned opening date (from today up to the funding deadline) and an optional internal note; the form refuses a past date, a date after the funding deadline, a loan that is not a draft Direct loan and an unsecured loan. When the loan is already shown, the form shows the dates, changes the date, and "Stop showing as Coming soon" hides it again (the opening alerts are then not sent). The opening alerts go out when the admin publishes the loan.
- Required admin-console improvement: none left from the first version (2026-11-10: the loan list shows "Coming soon · opens <date> · N investors wait for the email").
- Priority: important.

## 2026-11-10: Recovery Stages (U33-DEC-22)

- Screen or component: loan Manage modal, action "Recovery stages" (`frontend/src/adminConsole/AdminModulePanels.tsx`).
- Current first-version behavior: for a late, defaulted or written-off loan, the form lists the recorded stages and the next step, records a stage that happened (title, real date, note for lenders) or the next step (title, date when known, note), and removes a wrong entry with a reason (the number of removed entries is shown; they stay for the audit). Titles are free text; the field suggests examples only.
- Required admin-console improvement: none left from the first version (2026-11-10: removed entries are listed with when and by whom they were recorded and removed and why; after a recorded stage the form offers "Email the lenders with a loan note"; the Loan history shows the stages).
- Priority: important.

## 2026-11-10: Several Securities (U33-DEC-21)

- Screen or component: loan Manage modal, action "Securities" (`frontend/src/adminConsole/AdminModulePanels.tsx`).
- Current first-version behavior: the list of the loan's securities (type, holder, rank, status, value or guarantee limit) with Edit, and Remove for a draft with more than one security; the form shows the asset fields (value, valuation date, basis, appraiser, prior-ranking debt, insurance) or the guarantee fields (guarantor, scope, limit) by type; "mixed", "asset backed" and "unsecured" are not offered for new entries. The loan form's collateral fields still edit the first security.
- Required admin-console improvement: none left from the first version (2026-11-10: the form picks the borrower documents of each security and shows them in the list; a draft's securities move up or down, and the first one gives the loan's collateral and loan-to-value; the loan list shows the security types; the Loan history shows every security change). Possible: a document upload from the security form.
- Priority: important.

## 2026-11-10: Structured Credit File (U33-DEC-20)

- Screen or component: Borrowers table, action "Credit file" (financial years, existing debt, document details), and the loan Manage action "Checks & updates" (`frontend/src/adminConsole/AdminModulePanels.tsx`).
- Current first-version behavior: a financial year is entered as minor units by statement (profit & loss, balance sheet) with its year, period end, currency and source document; the server refuses details that do not add up. Facilities have a name, currency, balance, part due within a year, security and date. Document details (category, date, period, issuer, version, status) are edited per document. Loan checks have what was checked, the result, the source and the date; the monitoring text says how often and on what the loan is followed.
- Required admin-console improvement: show who changed the borrower's credit file (financial years, facilities, document details) in a borrower history like the Loan history. Done 2026-11-10: figures in currency units (no separators, strict) with the server's checks shown while typing and Save blocked while one fails; the previous year's figure next to each field; the facility's source document (kept on edit); facilities and checks move up or down.
- Priority: important.

## 2026-11-10: Loan History

- Screen or component: loan Manage modal, action "Loan history" (`frontend/src/adminConsole/AdminModulePanels.tsx`, `GET /api/v1/loans/admin/loans/<id>/history/`).
- Current first-version behavior: one table, newest first, of the loan's events (creation, changes, publication, funding, status changes, late and default days with the days now in use and their source, contract termination, Coming soon) and the audit entries about the loan that have no loan event (securities added, changed or removed; checks and monitoring; recovery stages recorded or removed). Each row shows when, what, the useful details (status change, reason or note, title, security type, dates) and the email of the person who acted. Audit entries that repeat a loan event are left out; the full audit stays in the audit log. Up to 500 rows.
- Required admin-console improvement: filter by kind (status, securities, credit file, recovery); page older rows; link a row to the record it changed.
- Priority: nice-to-have.

## 2026-12-04: Task assignee

- Screen or component: Tasks, the list and the open task (`frontend/src/adminConsole/AdminTasksPanel.tsx`).
- Current first-version behavior: the list has an "Assignee" column. The task shows "Assigned to" with the buttons "Assign to me" and "Remove assignee"; each saves at once. The history shows the assignee change and the name of the admin who made it.
- Required admin-console improvement: assign a task to another admin (a list of the active admins), and a filter "My tasks" in the list.
- Manual check (important): open a task, select "Assign to me". The list must show your name in "Assignee" and the history must show "Assigned to <your name>".
- Priority: normal.

## 2026-12-04: Cent fractions of an interest distribution (closed 2026-12-07)

- Screen or component: Loans > Manage > payment result and preview.
- Current first-version behavior: the screen shows the payment and the amounts credited to the investors. A difference of a few cents (the fractions that stay with the investors until they make a whole cent, 18.6) has no line.
- Required admin-console improvement, if the rule stays: a line "Kept as cent fractions for the investors" with the amount, in the preview and in the result.
- Closed 2026-12-07 (owner decision): no change. The rule stays and the screens get no extra line.
- Priority: none (closed).

## 2026-12-04: Borrower "Preview as investor", loan schedule, order search, withdrawal form

- Screen or component: Loans > Borrowers (`BorrowerInvestorPreview.tsx`), Manage loan (`AdminModulePanels.tsx`: "Repayment schedule", "Release an order's balance"), Finance ops > Withdrawal execution.
- Current first-version behavior: "Preview as investor" shows the saved public fields, the documents marked for investors and the story. "Repayment schedule" is a read-only table for every loan status. The order search of "Release an order's balance" searches all orders and shows the amount and the status first. The withdrawal form is empty again after Finalize or Cancel.
- The preview uses the saved record. Closing it preserves edits that are not saved. Order search covers all loans. Only an open order for the selected loan can be closed or released.
- Required admin-console improvement: make it possible to open an investor-visible document from the preview.
- Manual check (important): in Finance ops, select a different withdrawal. The bank reference and evidence must be empty. Finalize or cancel the request, then reload the page. The form must be empty and the address must not have `withdrawal=`.
- Priority: normal.

## 2026-12-04: Edit forms (borrower UID, loan terms), fields and dropdowns

- Screen or component: Loans > Borrowers > Edit, Loans > Edit loan (`AdminModulePanels.tsx`: `BorrowerEditForm`, `LoanEditForm`, `SelectInput`), all admin forms (`styles.css`: fields and dropdowns).
- Current first-version behavior: "Save borrower changes" stores every changed field (the Swiss UID was not stored before) and a borrower on compliance hold stays in the list. "Edit loan" shows payment frequency, grace business days, penalty X and the investors' share: editable for a draft, read-only after publication. A dropdown shows the stored value also when the value is not in its list. Text fields, date fields and text areas have the same look as the dropdowns.
- Required admin-console improvement: a visible "Saved" message after an Edit dialog closes (today the dialog only closes); open the record again from the server answer, so that "Edit" directly after "Save" cannot show the list row from before the save; edit the rows of a custom schedule in "Edit loan".
- Manual check: with a financing or an external debt open, try to replace or remove a saved Swiss UID, or change the country from Switzerland. The save must fail without changing any field. Adding a missing UID is still allowed.
- Manual check (important): create a borrower with no Swiss UID, save, open "Edit", enter a UID, save, open "Edit" again: the UID is there in its standard form (CHE-123.456.789). Put a borrower on compliance hold: it stays in Loans > Borrowers.
- Manual check: change only the city of a borrower with no country or financial currency. Both fields must stay empty. In a quarterly draft, change only the investor penalty share to 80.01%. The schedule version and dates must stay the same. A share of 80.019% must not save.
- Priority: normal.

## 2026-12-07: Credit file documents (upload, check, source of a year or a facility)

- Screen or component: Loans > Borrowers > Credit file > Documents (`AdminModulePanels.tsx`: `BorrowerCreditFileEditor`); server `backend/apps/entities/borrower_documents.py`.
- Current first-version behavior: "Upload document" takes a PDF, PNG or JPEG (at most 20 MB), a name, the document type, "Show to investors" and the details (category, document date, period, issuer, version, status). The row shows "Waiting for check" with the SHA-256 of the uploaded copy; "Confirm check" needs the SHA-256 of the scanned original and a note. A financial year and a facility can name a document as their source, and their tables show it.
- Required admin-console improvement: open a checked document from the credit file (today it opens only from a security proof); change "Show to investors" after the upload; replace a document with a new version and keep the old one in the history; remove a document that is not used by a year, a facility or a security.
- Manual check (important): upload a PDF with all details and "Show to investors". The row must show the details and "Waiting for check", and the investor preview of the borrower must not list it. Confirm the check with a wrong SHA-256 (refused), then with the right one: the row shows "Checked" and the investor preview lists it. Link it to a financial year and to a facility: both tables show it as the source.
- Priority: important.

## 2026-12-07: Borrower success fee in Create and Edit loan

- Screen or component: Loans > Create direct loan ("Create loan draft") and Edit loan (`AdminModulePanels.tsx`: `LoanCreateForm`, `LoanEditForm`).
- Current first-version behavior: "Borrower success fee (%)" with the standard 2%. The form accepts 0% to 10% with at most 2 decimals. Edit can change it while the loan is a draft; after publication it is read-only. The payout panel uses this fee by default (PAY-DEC-006).
- Required admin-console improvement: none known. The server accepts 0% to 100% for the loan record (owner decision: no server limit); only the form and the disbursement check limit the fee to 10%.
- Manual check: create a loan draft with 2.5%; Edit shows 2.5, and the payout panel shows a success fee of 2.5%. Enter 12: the form shows the message and "Create loan draft" or "Save loan changes" is disabled. Publish the loan: the field is read-only.
- Priority: normal.

## 2026-12-07: Official PDF of a document version, Terms of Use and Fee Schedule

- Screen or component: Superadmin settings > Document templates (`AdminModulePanels.tsx`: `SettingsPanel`, `DocumentTemplateForm`).
- Current first-version behavior: the category list has "platform_terms_of_use" and "fee_schedule". "Create version" has "Official PDF" (optional): the PDF is uploaded first, then the version names it. The list shows the PDF name and the start of its SHA-256 ("Made by the platform" when there is none). The publish confirmation shows the PDF and its full SHA-256. The Fee Schedule has no checkbox labels.
- Required admin-console improvement: an import from the `docs/legal/<folder>` files (today the superadmin copies the title, the text and the labels, or runs `publish_legal_document` on the server); a preview of the PDF before publication; the category names in plain words in the list.
- Manual check (important): publish the Terms of Use from `docs/legal/platform-terms-of-use` (Create version with the PDF and "Publish immediately"). Open `/legal/terms`: the page shows the title and the text with no version or date, and "Download PDF" gives the same file (compare the SHA-256). Register a new investor: the Terms of Use box is required and Documents lists the accepted Terms of Use by title.
- Priority: important.

## 2026-12-07: Investor GTC v3.37 (Swiss tax residents only, contract formation)

- Screen or component: Create loan draft and Edit loan, Loan Originator import (`AdminModulePanels.tsx`: `SwissTaxResidentsOnlyField`), Compliance > investor file (`ComplianceDeclarations.tsx`).
- Current first-version behavior: a checkbox "Swiss tax residents only (secured on Swiss real property)" under the loan terms; it is frozen at publication. The investor file shows "Tax residence" from the latest declaration ("Not given yet" for older declarations). The KYC approval records the contract formation; no screen shows the record yet (the investor's GTC copy in Documents shows it).
- Required admin-console improvement: the contract formation record (reference, Contract Effective Time) in the investor's file; a filter of Swiss-only loans in the loan list.
- Manual check (important): create a draft with the box ticked and publish it; an investor whose declaration says Germany sees the rule on the project page and cannot confirm the order (the server refuses it too); an investor with Switzerland can invest. Approve a new investor's KYC, then open Documents > the GTC: the PDF shows the verified name, the address, the times and the reference.
- Priority: important.
- Check (2026-12-08): after admission, repeated downloads must have the same SHA-256. Do not infer a verified address from nationality.

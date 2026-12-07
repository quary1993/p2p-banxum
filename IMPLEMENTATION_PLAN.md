# BANXUM V1 Implementation Plan

> IP of Webby-Soft SRL. Repository ownership and third-party exclusions are
> documented in `NOTICE.md`.

Status: Implementation blueprint, agent-optimized.
Last updated: 2026-06-06.

This document turns the completed `/plan` documentation into an engineering implementation plan for the first production version of BANXUM.

The plan assumes Garanta Finanzgruppe AG operates the platform as a Swiss VQF-affiliated entity for the documented activities, and that the final legal, banking, accounting, technical, account/access, and provider-specific TODOs will be closed before handling real client money. The TODOs are split into `admin_todo_garanta.md`, `admin_todo_accounts.md`, and `admin_todo_tech.md`.

Canonical naming: BANXUM is the platform/brand name. Garanta Finanzgruppe AG is the legal operator, contracting/regulatory entity, and account-holder identity where applicable. User-facing product copy, portal UI, email templates, generated documents, account statements, tax-information statements, support/FAQ content, and notifications must use BANXUM when referring to the platform brand. Legal footers, operator disclosures, contracts, regulated-entity references, bank/account-holder references, and compliance/regulatory copy must use Garanta Finanzgruppe AG where that legal identity is required. Both values must come from configuration/template variables rather than hardcoded literals in reusable templates or document/report generators.

Authoritative business timezone: Europe/Zurich. Store timestamps in UTC, but calculate and render business deadlines, reminders, funding cutoffs, late/default statuses, penalties, day buckets, and reports using Europe/Zurich unless a module explicitly overrides it.

## 0. Documentation Policy

Canonical documentation is intentionally small:

- `/plan/*.md`: product, compliance, and operating-model decisions from the Q/A process.
- `IMPLEMENTATION_PLAN.md`: engineering architecture, module order, implementation status, durable deferrals, and technical decisions.
- `AGENTS.md`: short working rules and command guide for coding agents.
- `admin_todo_garanta.md`, `admin_todo_accounts.md`, and `admin_todo_tech.md`: unresolved or go-live TODOs by audience.
- `docs/runbooks/*`: operational procedures that must stay executable.
- `docs/claude-design/TODO.md`: UI/UX polish handoff items.

Resolved audits, completed work-item specs, boilerplate module READMEs, and temporary notes should not remain as separate files. Durable decisions from those artifacts must be merged into the canonical documents above, then the temporary file should be deleted.

## 0.1 Implementation Status

Borrower/originator profiles (2026-09-09): admin-authored stories are structured blocks, never trusted HTML. Direct opportunities expose the borrower story and selected-public fields; LO opportunities expose the originator story, not private final-borrower records. Images require authentication for reading and active-admin permission for upload; accepted raster uploads are capped at 25 MB and 40 million pixels, then re-encoded as metadata-stripped JPEGs at most 1 MB. Story and full schedule/payment pages remain separate with investment entry on both. Previously published direct-loan schedules stay readable after close and include historical repayments/prepayments plus the current remaining schedule. Calculator figures are indicative proportional amounts, not a guaranteed return or replacement for order validation.

Manual regression baseline (2026-09-09): the opt-in staging/local reset profile uses a private mapping for one existing regular admin and three investors. Users 1 and 2 receive CHF/EUR 5,000,000 each, User 3 zero; other investors keep the generic reset default. It can explicitly create missing synthetic verified investors, but does not change existing roles/identity checks or invent document acceptance or payout IBANs. It captures the completed seed with QA enabled: repeated seed restores return to the same initial data and clock, not the state after manual setup. Active regular admins and superadmins can use staging/local QA controls. Production exposes neither navigation nor usable QA endpoints, regardless of role. Separate seed and manual-snapshot restore buttons use private bookmarks that survive either restore; automatic restore defaults to the seed until a manual checkpoint exists. All old sessions are invalidated, but the calling admin receives a fresh session if restored credentials and permissions still match. The guide starts at the exact seed, excludes registration and superadmin-only cases, and assigns clock/restore preparation to the regular Admin. See `QA/Regression-Guide.md` and the deployment runbook.

Implemented and committed:

- 2026-09-09: Explicit offline QA dataset reset preserves accounts/roles/verification, agreements, configuration, investor activity projections and user/admin audit history while rebuilding operational financial data. It produces ten unfunded direct loans, ten unfunded LO v2 loans and CHF/EUR 500,000 per lender account only. A superadmin, transient maintenance-process opt-in, exact environment/site confirmation, stopped writers, validated private backups and transactional rollback are mandatory. Production execution is an explicit pre-launch QA exception, not a normal operational deletion path. See `docs/runbooks/server-deployment.md` for the repeatable maintenance command.

- Phase 0 bootstrap: Django/React scaffold, CI, `make agent-check`, OpenAPI generation, generated frontend client, MSW setup, import-boundary checks, local Docker Compose, and app smoke tests.
- Phase 1 platform core foundation: currency registry, money/rate/time primitives, platform settings, audit events, domain events, outbox retry/idempotency, stored-file metadata/access checks, and DB-level append-only guards.
- Phase 2 first accounts/auth slice: custom user model, natural-person lender registration record, registration terms acceptance evidence, magic-link login tokens, sensitive-action email codes, basic session auth API endpoints, and focused tests.
- Phase 2 phone-verification foundation: authenticated phone verification request/confirm API, phone challenge records, encrypted local/mock verification codes, SMS outbox trigger without plaintext code payload, cooldown/attempt controls, audit/domain events, and focused tests.
- Phase 2 KYC compliance foundation: user KYC case/session/event records, mock and real Didit hosted-session creation paths, Didit V3 signed webhook processing, provider-status normalization, KYC financial-access gate, audit/domain events, authenticated status/session API, and focused tests.
- Phase 2 admin-auth foundation: environment-managed superadmin bootstrap, superadmin-created admin accounts, admin email/password plus email-code login, investor/admin portal login separation, admin-auth throttles, audit/domain events, and focused tests.
- Phase 2 KYC/manual-control foundation: internal KYC manual-review queue, append-only manual-review decision evidence, admin review decision API, account restrict/lock/close/reactivate controls, append-only account access events, DB-level evidence guards, account activation after approved KYC, and focused tests.

Accepted implementation deferrals from the platform-core audit:

- Numeric balance penalty posting is implemented in the ledger/balance-ageing module. `BALANCE_PENALTY_BPS_PER_DAY` is the operational daily bps source; `balance.penalty_policy_display` remains display copy and must stay consistent with deployed numeric policy.
- Migration-seeded default platform settings are deferred to the admin/settings module because several launch settings remain deployment-specific. Until a verified settings bootstrap gate exists, deployments must run the seed command after migrations.
- Outbox claim/dispatch with `select_for_update(skip_locked)` is deferred to the background worker module. The current module owns the durable record, retry schedule, and idempotent enqueue behavior.
- Stored-file `infected`/`failed` scan transitions and audit events are deferred to the storage/scanner adapter module.
- Strict setting `value_type` schema validation is deferred to the superadmin settings UI and settings registry module.
- Real Twilio Verify phone verification is implemented behind `PHONE_VERIFICATION_PROVIDER=twilio_verify`. Local/default `mock` mode still creates a locally hashed/encrypted OTP and queues a redacted SMS outbox message for developer tests. Twilio mode creates the local auditable challenge without storing a local OTP, calls Twilio Verify to send the SMS, stores the Twilio verification SID in `provider_reference`, and confirms codes through Twilio while BANXUM still enforces local challenge ownership, expiry, attempts, throttles, audit events, and phone-verified state transitions. Non-local deploy checks require `PHONE_VERIFICATION_PROVIDER=twilio_verify`, a positive timeout, a Twilio Verify service SID, and either account SID/auth token credentials or API key SID/secret credentials. Twilio API key authentication was validated against the provider on 2026-06-08; SMS cannot be tested end-to-end until a Verify service exists and `TWILIO_VERIFY_SERVICE_SID` is configured. Live Twilio delivery and any Twilio delivery-webhook/suppression behavior still require staging/production provider-side testing.
- Real Didit hosted-session creation is implemented behind `DIDIT_SESSION_PROVIDER=api`, using `x-api-key`, a configured workflow ID, hosted verification URL, contact metadata, and safe non-secret provider payload storage. The local/default provider remains `mock` so development and tests do not create real verification sessions. The Didit API key, workflow ID, and webhook signing secret in the local ignored secret file were validated on 2026-06-05: the workflow is published/default/KYC type, BANXUM successfully created a real hosted Didit KYC session, and the local V3 signature verifier accepts the configured signing secret. End-to-end webhook delivery remains untested until a reachable staging/production domain and live backend are available. Report download, provider artifact storage, and workflow-specific status/report mapping remain deferred until webhook delivery and report/export details are available.
- Didit-specific items that cannot be implemented or fully tested yet:
  - exact Didit workflow ID selection and country/risk/product workflow routing.
  - exact redirect/iframe/SDK callback behavior.
  - Didit webhook destination secret and console delivery testing for Garanta's staging/production destination.
  - exact workflow-specific event/status vocabulary beyond the official Didit V3 status envelope and generic AML flag extraction now implemented.
  - exact provider status mapping against Garanta's configured Didit workflow.
  - provider-native report download/export API calls, report metadata capture, file checksums, local object-storage persistence, and evidence package inclusion.
  - Didit sandbox test-user/test-document scenarios.
  - provider-side ongoing-monitoring alert ingestion; v1 still expects Garanta to review Didit alerts in Didit/off-platform and record account controls manually in BANXUM.
  - end-to-end provider tests from registration to Didit completion to webhook to downloaded report retention.

Recent audit dispositions:

- Phone verification confirm ownership was fixed by binding confirmation to the authenticated user in the service layer and adding cross-user regression tests.
- Phone verification confirm throttling was added as defense in depth. Magic-link consume remains unthrottled because it uses single-use 256-bit tokens; this is low severity and not worth patching until a broader auth-abuse throttle pass.
- Staging and production throttle cache behavior was closed by defaulting `CACHE_URL` to shared `REDIS_URL` outside local environments. Local in-memory cache remains acceptable for development and tests.
- `PhoneVerified` domain-event idempotency was changed from per-user to per-challenge so future phone re-verification does not get deduplicated accidentally.
- Short-lived auth secret encryption/digest fallback to `SECRET_KEY` is accepted for local development. Production and staging should set dedicated `AUTH_DELIVERY_SECRET_ENCRYPTION_KEY` and `AUTH_SECRET_DIGEST_PEPPER`; rotating `SECRET_KEY` may invalidate in-flight short-lived tokens/codes if those dedicated values are absent.
- Fixed-bucket throttle windows and cache `add`/`incr` behavior are accepted for v1 as low severity. They are sufficient for abuse friction and can be replaced by a stricter distributed-rate-limit backend if launch traffic or abuse patterns justify it.
- Earlier platform-core audit items reported as still open are closed in the current codebase: outbox retry reaches the 48-hour delay and has sequence tests, append-only tables have DB triggers for PostgreSQL and SQLite, money allocation/splitting helpers have deterministic residue tests, and Zurich business-date helpers have tests.
- Registration terms hash handling is closed for the current auth scope because the server validates submitted terms against configured canonical `REGISTRATION_TERMS_VERSION` and `REGISTRATION_TERMS_HASH`. The documents/templates module will later replace the settings-backed source with persisted template/version ownership.
- Re-submitting natural-person registration with an existing email recovers only an incomplete self-service account: the existing user must be an active natural-person lender, still `pending_kyc`, not phone-verified, and without a started KYC case. In that narrow state the service refreshes name, phone, marketing consent, records fresh terms acceptance evidence, supersedes any pending phone challenge, and returns the same user id so the investor can restart the phone-verification step. Existing phone-verified, KYC-started, active, restricted, locked, closed, legal-entity, admin, or superadmin accounts still return duplicate-email conflict.
- Didit webhook signature enforcement was hardened. Non-local environments require a valid signature regardless of copied environment overrides, deploy checks flag missing/disabled Didit signature config, and env examples no longer pin an unsafe false value. The webhook endpoint now supports Didit's V3 `X-Signature-V2` canonical JSON signature with `X-Timestamp` freshness, the raw `X-Signature` fallback, and the envelope-only `X-Signature-Simple` fallback.
- KYC provider events now have both Django model/service append-only enforcement and DB-level append-only triggers for PostgreSQL/SQLite, matching the audit/domain/platform-setting version tables.
- Didit webhook `raw_payload` currently stores provider evidence as JSON in PostgreSQL. Disk encryption and restricted database access protect the current private-testing environment, but field-level encryption or restricted evidence-object storage is a blocking go-live control before production KYC data is retained.
- Domain events are the append-only internal event log. Outbox messages are required only when a workflow needs asynchronous external delivery or background-worker processing. Ledger events therefore remain `DomainEvent` records unless a later module has a concrete worker side effect, at which point that module must use `record_event_and_enqueue` or an equivalent atomic helper.
- The shared financial-access gate now lives in `platform_core.domain.access` so peer modules can use it without violating import boundaries. Natural-person lenders require active account status, verified phone, and approved KYC; legal-entity lender representatives require active account status and verified phone because their KYB is handled off-platform/admin-side. Every withdrawal, primary investment, secondary-market action, FX exchange, document-acceptance-for-transaction, and later money-moving endpoint must call this gate server-side before mutation.
- Sensitive-action email-code verification for investor money actions is intentionally performed after idempotent replay checks but before entering the rollbackable financial transaction. This makes wrong-code attempt accounting and the max-attempt brute-force limit durable even if the later money mutation fails or rolls back. The accepted tradeoff is that a correct code can be consumed by a request that subsequently fails a balance, capacity, quote-expiry, or other business rule; the investor must then request a new code rather than reusing the old one. Future sensitive money actions must follow this placement rule instead of verifying inside the same transaction that mutates balances, holdings, orders, FX, or secondary-market settlement state.
- Investor self-service money actions now have a public authenticated API path to request an action-scoped sensitive email code. The endpoint may issue only investor money-action codes (`withdrawal`, `bank_account_change`, `fx`, `primary_investment`, `secondary_market_listing`, `secondary_market_purchase`); admin-login codes remain admin-auth only.
- 2026-10-16, ACC-DEC-009: investor sensitive actions need the 6-digit PIN with the email code. The shared `verify_sensitive_action_code` checks PIN lock, then PIN, then the email code, outside rollbackable financial transactions; module services let `SensitiveActionPinError` through and views answer its code (400 `pin_invalid`, 423 `pin_locked`, 409 `pin_required`). PIN endpoints live under `/api/v1/auth/pin/`; the KYC session cannot start for a natural person without a PIN.
- Functional v1 provider decisions are: Twilio Email API for transactional email, Twilio Verify for phone verification, Didit for natural-person KYC/KYB/AML provider workflow, and Yahoo Finance for CHF/EUR and EUR/CHF FX rate sourcing and same-provider sanity checks. The legacy SendGrid Web API adapter remains available for rollback, but staging and production use `COMMUNICATIONS_EMAIL_PROVIDER=twilio_email` with a dedicated Twilio Email API-key SID/secret and an authenticated sender domain. The FX quote API now uses a configured provider selector: local/test may use `mock`, while non-local deploy checks require `FX_RATE_PROVIDER=yahoo_finance`. The Yahoo adapter uses the chart endpoint symbol mapping from `fx.yahoo_symbols`, reads `regularMarketPrice`, `regularMarketTime`, and `previousClose`/`chartPreviousClose`, stores only a payload hash reference, and fails quote issuance if Yahoo data is missing, malformed, stale, outside configured bounds, or too far from the same-provider previous-day value. The real-provider integration audit is closed for the implemented code paths: Yahoo/Twilio Email/Twilio Verify fail closed on missing provider configuration and non-local deploy checks prevent accidental mock launch. Weekend and configured holiday closures remain fail-closed, but users now receive explicit messages explaining that live FX market rates are not published; non-calendar provider staleness/malformed provider failures are shown as temporary FX-rate availability issues with support escalation copy. The FX market holiday list is platform-configurable via `fx.market_holidays` using recurring `MM-DD` or exact `YYYY-MM-DD` values. Didit end-to-end webhook/report-artifact testing is deferred until a reachable staging/production domain and live Didit console delivery are available. The FX adapter remains provider-swappable if Yahoo access method, terms, timestamp semantics, or reliability fail pre-launch validation.
- Garanta will provide final legal/business templates. PDF and CSV outputs, where applicable, are required for launch. The current deterministic backend PDF/CSV/ZIP/report foundation is sufficient for source correctness and testing, but production legal/accounting/tax layout/content must be loaded through the document/reporting template workflows before real use.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Day-60 idle balance handling is force-withdrawal first. If a usable verified payout IBAN exists, the platform attempts forced withdrawal. If forced withdrawal cannot succeed because no usable payout path exists or operational bank return cannot be executed after review, the balance moves into frozen/penalty handling with the configured capped simple daily penalty.
- Final default loss recognition is an advisor-approved resolution workflow, not a normal loan edit. Loans remain `defaulted` while Garanta handles recovery. If recovery is exhausted and Garanta/legal/accounting approve final recognition, the backend can record one strict loss-recognition event for the defaulted loan, close remaining active holdings, and move the loan to `written_off`. This must not be exposed as a casual "remove/write-off" button in the admin console; any launch UI must present the policy checklist, investor impact, evidence reference, and explicit confirmation.
- Admin authentication now has an operational backend foundation. The first superadmin is synchronized from environment variables through `bootstrap_superadmin`; regular admin users are created by an authenticated superadmin through the admin-auth API; admin login requires password plus an email code; and admin accounts are blocked from investor magic-link login.
- KYC manual review and account access controls are implemented in the backend and admin console. Provider outcomes that need Garanta attention open internal manual review; admins can approve review-routed cases, decline, request re-verification, or reopen; sanctions hits, provider-declined/confirmed-fraud outcomes, never-started cases, pending provider cases, expired cases, and re-verification-required cases cannot be manually approved in the current model. Admins can restrict, lock, close, or reactivate accounts with append-only evidence. Account closure requires explicit admin confirmation and a server-side clean-account check covering available cash, active holdings, open primary orders, requested withdrawals, open secondary listings, unresolved compliance review, and open user-linked admin tasks. `restricted` and `locked` both block account access in the current backend; a later UX/policy pass may distinguish restricted read-only access from full lockout if Garanta wants that distinction. Reversible closure-time privacy pseudonymization remains a blocking policy/key-custody implementation item before production closure requests are processed.
- Phase 3 admin-ops task queues are implemented end to end. Admins can create, list, filter, update, and inspect operational tasks with type, priority, assignment, due date/SLA, related object, notes, status, and completion fields. Task lifecycle evidence is append-only at the application and database levels. The admin console exposes the daily dashboard, task queue, queue drill-downs, reconciliation-break task sync, and audited audit-event search.
- Finance task/action integration is implemented. An investor request to add an unverified payout IBAN automatically creates or reopens a finance task linked to that exact payout instruction; admin verification resolves the linked task. Withdrawal and forced-withdrawal dashboard drawers embed the same finalize/cancel workflow as Finance Operations. Finance Operations begins with a bounded pending-work table that combines unresolved finance tasks with actionable bank-operation, withdrawal, FX-settlement, and reconciliation queues (a forced withdrawal is returned in both withdrawal queues and is listed once), followed by a read-only Withdrawals history of finalized and cancelled withdrawals from `GET /api/v1/ledger/admin/withdrawal-requests/history/` (newest close first, status/currency/forced/search filters, limit/offset).
- Active admin/superadmin authorization predicates now live in `platform_core.domain.access` so admin, KYC, account-access, and admin-ops code use the same source of truth for admin account types and blocking account statuses. Admin audit-log searches now write an `audit_event.search_performed` audit event with filters and result count. Admin task status transitions remain intentionally flexible in v1; the internal ops queue allows admins to reopen, cancel, or resolve tasks without a hard state machine, while every change is captured in append-only task events and audit logs.
- Phase 4 borrower-entity foundation is implemented as backend/API plus admin-console UI. Admins can create, list, filter, update, and inspect legal-entity borrower records; set off-platform KYB status and compliance hold; store optional financial disclosure amounts as integer minor units plus currency; manage selected-public borrower fields for business classification, registered address, and contact info; keep ownership, bank-account details, KYB/AML observations, and financial-risk notes internal; link existing stored files as borrower documents; preview investor-facing borrower disclosure with empty optional fields omitted; and inspect append-only borrower events. Authenticated marketplace loan detail reuses the backend `borrower_investor_disclosure` projection so public and selected-public borrower facts are visible to lenders without leaking internal fields. Borrower document upload storage remains handled by the shared stored-file foundation.
- Phase 4 loan product and schedule foundation is implemented in the backend and admin console. Admins can create complete operational loan records, generate monthly repayment schedules for all launch repayment types, use manual schedule overrides at creation/update when principal totals reconcile, inspect LTV warnings, update draft loan data, publish loans only when offline company-compliance safeguards pass (no explicit adverse status or hold), and inspect append-only loan events. Superseded by the 2026-08-05 funding-threshold policy: financeable principal and minimum subscription are frozen at publication; only deterministic deadline close may reduce principal to the amount subscribed when the disclosed minimum is met. Term sanity bounds are implemented as 1 to 600 months. Superseded in the refinancing-loans slice: the first-installment-date input was removed everywhere; the loan start date is declared when the loan is defined (defaulting to the funding deadline) and the first installment is always due one month after the loan start date. Exact golden schedule fixtures pin every launch repayment-type mapping, and the Manage dialog shows the generated schedule before publication.
- Phase 5 ledger foundation is implemented end to end through investor and admin surfaces. Admins can declare reconciled lender deposits, which create immutable bank-operation evidence, balanced double-entry journal entries/postings, and investor balance lots with Europe/Zurich 60-day holding deadlines with loan-specific funding eligibility derived from bank value date. The ledger exposes admin balance summaries, FIFO pledge-eligibility planning for balance-funded investment, investor withdrawal requests, admin withdrawal cancellation before bank payout, admin withdrawal finalization, borrower disbursement finalization, FX source-balance conversion/target-balance crediting, FX external settlement cash clearing, balance-ageing penalty charging, and reconciliation snapshots comparing bank-stated balances to investor-balance liabilities plus withdrawal, borrower-disbursement, FX-clearing, and Garanta revenue balances. Investor-initiated withdrawal requests now require a fresh `withdrawal` sensitive-action email code consumed through the shared platform-core facade before any balance-lot mutation; idempotent replays return existing requests without consuming another code. Withdrawal requests consume FIFO balance lots and post an internal immutable journal from investor balance liability to withdrawal payable; admin cancellation of a requested/unfinalized withdrawal restores the exact lot allocations and posts a reversing withdrawal-payable-to-investor-liability journal; admin finalization creates a lender-withdrawal bank operation and posts withdrawal payable to collection cash. Primary-market close moves loan-funding escrow into borrower-disbursement payable for the full accepted principal, without treating lender principal as Garanta revenue; superseded in the refinancing-loans slice, no fee is accrued at close and the planned fee is recorded as evidence only. Admin borrower-disbursement finalization creates a borrower-loan-disbursement bank operation with settlement evidence references, posts borrower-disbursement payable to collection cash, and books the borrower success fee as Garanta revenue at disbursement; the default payout is the funded principal minus the BANXUM fee (default fee = funded principal x `borrower_success_fee_bps`, default 2%), the default amount and fee are readonly and can only be overwritten together with a required explanation note, validations require borrower transfer plus fee to equal and fully clear the outstanding payable, with the fee between 0 and 10% of the funded amount; no residual borrower payable is permitted, and the flow locks the funded loan row before checking payable/cash balances, validates the request borrower against the loan borrower, re-checks borrower KYB/no-hold eligibility at payout time, and moves the loan from `funded` (funding closed, awaiting payout) to `active` only after the disbursement journal and bank operation succeed. FX conversion debits source-currency investor liability and credits source-currency FX clearing; credits target-currency investor liability from target-currency FX clearing; posts FX fee revenue separately; consumes source balance lots FIFO; records converted source-lot amounts in the lot conservation invariant; creates a target FX-proceeds balance lot; and inherits the earliest consumed source-lot investment/withdrawal deadlines without resetting ageing. FX external settlement posts the actual source-currency cash out and target-currency cash in against FX clearing, leaving any residual surplus/deficit visible in FX clearing and reconciliation without retroactively changing investor balances. Bank operations, journal entries, postings, and reconciliation snapshots have application-level and DB-level append-only guards, and the raw SQL immutability test now asserts the append-only trigger message instead of relying on SQLite parameter errors. Balance lots have DB/service conservation checks, terminal-status zero-available checks, and are read-only in Django admin. Ledger idempotency keys now store request fingerprints and reject replay with different payloads; derived journal keys are bounded to the database key length. Reconciliation snapshots now include current-state semantics metadata, investor liability posting totals, signed credit-balance components for withdrawal payable/borrower-disbursement payable/Garanta accrued revenue/FX fee revenue/FX clearing/suspense, account-sign anomaly metadata, collection-cash ledger comparison, and investor-level lot-versus-posting integrity break metadata/events. Reconciliation-break snapshots can be synchronized into idempotent admin tasks and surface in the operations dashboard. Balance-lot mutation beyond deposit/withdrawal/primary reservation/release/FX/servicing crediting/penalty charging, forced-withdrawal task generation, and uploaded bank-statement/evidence-file attachment to borrower disbursements remain for later Phase 5+ slices.
- Superseded 2026-11-20 (audit step 3, S3-1 and S3-6; U33-DEC-05): a deposit verifies no account. An admin verifies the paying account from the deposit with both checks (the holder against the legal name from the identity check, no collecting account) and evidence. Earlier text: Lender-deposit source-bank control is implemented. Every admin deposit declaration requires the payer/source IBAN from the bank statement. The service normalizes it and validates its country-specific length and MOD-97 checksum before any bank operation or ledger mutation. A valid deposit atomically establishes that exact source IBAN as an active, admin-verified payout instruction for the investor and currency; replay returns the same deposit result and does not duplicate the instruction. Duplicate bank movements are rejected (QA E05, 2026-10-09): a new deposit for the same investor, currency, amount, normalized source IBAN, collection account (case-insensitive) and value date as an already-credited, non-returned deposit fails with `409 duplicate_lender_deposit` naming the earlier bank operation, unless both carry a bank or payment reference and those differ. The booking date is not part of the key, and a repeat transfer on another value date is never blocked. The check runs after locking the investor's balance-liability account, inside the deposit transaction. A genuine second identical transfer needs the explicit `confirm_repeat_deposit` flag (offered by the admin form only after the 409); the new bank operation and its audit event record `confirmed_repeat_of_bank_operation_ids`.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Also superseded 2026-11-20 (audit step 3, S3-1): the deposit source IBAN is not verified automatically; an admin verifies it from the deposit with both checks and evidence. Earlier text: Phase 5 balance-ageing operations are implemented through backend services, scheduled jobs, investor balances and payout controls, and admin finance and queue screens. Distinct IBANs are additive, so an investor can retain multiple active payout instructions in one currency. The deposit source IBAN is verified automatically. An investor can request another payout IBAN through `/api/v1/ledger/payout-instructions/` after a fresh `bank_account_change` sensitive-action email code; that exact instruction remains unverified and unusable until admin review, creates a linked finance task automatically, and does not disable an existing verified deposit IBAN. Re-submitting the same verified IBAN does not downgrade it. The admin ageing scan records idempotent reminder-due domain events for the `balance.reminder_days` setting (days 25, 46, 53, 56, 57 and 58 since 2026-10-16; before: 25, 46, 53, 58, 59, 60); catches up missed reminder thresholds on the next scan; queues an idempotent `email.balance_ageing_reminder` outbox notice for each newly recorded threshold; writes reminder audit evidence only when the corresponding domain event is newly created; creates forced withdrawal requests for lots still not invested after the day-58 last day (from day 59, setting `balance.auto_return_after_days`, owner decision 2026-10-16) when a verified payout instruction exists; without one keeps them withdraw-only on days 59 and 60 with a day-59 "add a verified bank account" notice and a day-60 "penalty mode starts tomorrow" notice; and moves lots past the 60-day legal limit into `penalty_mode` with audit/domain evidence when no usable payout instruction exists. Each scan charges penalty-mode lots at most once per Europe/Zurich business date using the configured simple daily bps, rounded half-up to minor units, capped at the lot's remaining available amount, and idempotent by lot/date. The penalty charge helper locks/refetches the lot and checks same-day charge lineage before posting, so duplicate scans skip without double-mutating the lot even if a journal idempotency race is encountered. The penalty journal debits investor-balance liability and credits Garanta platform-fee revenue; the balance lot moves the charged amount from available to penalized while preserving conservation, and moves to terminal `penalty_exhausted` when the overdue source is fully consumed. Requested/unfinalized withdrawal cancellation applies to forced withdrawals because forced returns use the same `InvestorWithdrawalRequest` lifecycle.
- Phase 6 document templates, clickwrap, and downloadable evidence are implemented through backend services, investor registration, transaction and Documents flows, and superadmin/admin template and user-document screens. Superadmins can create immutable template versions, publish a version directly, publish a draft by creating an immutable published copy, retrieve the current published template by category/key/language, and record clickwrap acceptance evidence against the server-owned current template hash. Acceptance evidence is append-only, idempotency-fingerprinted, stores template version, content hash, checkbox labels, context, server-owned user/platform/operator data snapshot, IP/user-agent, audit evidence, and domain events. Primary/secondary transaction acceptances are gated by the shared financial-access predicate. Registration uses the canonical registration document template whenever one is published: the frontend fetches the server-published lender user agreement, the registration API requires the current template version and exact checkbox label, and the legacy env-backed `REGISTRATION_TERMS_VERSION`/`REGISTRATION_TERMS_HASH` path remains only as a local/bootstrap fallback when no registration template exists. Registration also requires a separately current server-published risk-disclosure version and records independent immutable risk acceptance evidence in the registration context. The public current-template endpoint exposes only user-facing template fields and omits operational publication metadata. Acceptance payloads have explicit launch caps: up to 20 checkbox labels, up to 500 characters per label, and up to 64 KiB each for data snapshot and metadata. Clients must send the `expected_template_version_id` returned by the current-template endpoint for every acceptance request so stale-template retries fail with a clear version error instead of an idempotency mismatch. Generic PDF and CSV rendering for accepted/generated evidence is implemented: artifacts are regenerated from immutable template version plus acceptance snapshot, missing variables fail closed, CSV formula cells are neutralized, output includes checksum/manifest/renderer version, and append-only `DocumentRenderedArtifact` metadata records the rendered artifact without treating generated bytes as the permanent source of truth. Generated PDFs and CSVs, where applicable, are required for launch; clickwrap evidence plus email confirmation alone is not sufficient as the production document-delivery model. New acceptance evidence no longer queues legal-document PDF emails. Investors see historical accepted-document records in the portal Documents section with human-readable labels, and admins can open the Users document-history modal to generate the same evidence on demand with `admin_download` audit attribution. Legacy queued `email.document_acceptance_pdf` outbox rows render as portal notices with no attachment. The Garanta lender user agreement DOCX can be imported with `import_lender_user_agreement`, which extracts the final agreement body and recommended checkbox text, stores drafting instructions as metadata, replaces the effective-date placeholder, and blocks publication while `[to confirm]`/`[to complete]` placeholders remain unless explicitly overridden for non-production testing. The Garanta project investment confirmation DOCX can be imported with `import_project_investment_confirmation` as the current `primary_market_investment/default/en` template. It maps the source bracket fields into document placeholders, uses the recommended confirmation text as the required clickwrap checkbox, records source hashes/metadata, and renders accepted-document PDFs/CSVs on demand from the same acceptance/evidence workflow. For private testing only, `seed_demo` publishes temporary `secondary_market_listing` and `secondary_market_purchase` placeholders when no current template exists; the seed is conservative and never replaces a superadmin-published current template, but the placeholder metadata explicitly marks it as non-approved legal content that must be replaced before real-money production secondary-market use. For real primary-order contexts, the document service enriches the acceptance snapshot with server-owned order, loan, borrower, lender, assignment, and holding-placeholder values so investor-supplied snapshots cannot forge transaction terms. Holding IDs are shown as assigned at funding close until the primary close creates holdings; if legal requires the final holding ID in the agreement itself, a later post-close document-regeneration slice must promote that value into a separate final assignment artifact. The superadmin template editor and publication flow are available; final WeasyPrint production layouts, variable preview/test-send tooling, and legal-review attachment workflows remain follow-up items.
- Phase 6 transactional email dispatch foundation is implemented as backend/management-command only. The communications module can dispatch due `email.*` outbox messages, render the current magic-link and sensitive-action-code auth topics without storing plaintext secrets in the outbox payload, render generic payload-backed transactional notices, render legacy document-acceptance portal notices without legal PDF attachments, archive the full rendered email content plus metadata in immutable `EmailDeliveryRecord` attempts, write append-only `CommunicationEvent` evidence, and mark outbox rows processed or retriable/dead-letter through the platform-core retry schedule. Local defaults to a mock email provider; staging and production use Twilio Email API when `COMMUNICATIONS_EMAIL_PROVIDER=twilio_email` and its dedicated API-key SID/secret plus authenticated sender are configured. The prior SendGrid Web API path remains available as an explicit rollback option. Non-local deploy checks reject mock delivery and validate the settings required by whichever real provider is selected. The dispatcher is exposed through `dispatch_email_outbox` for direct manual execution and through the platform-core scheduled-job runner for cron/systemd/Celery Beat invocation, and is covered by focused tests for success, retry failure, due filtering, import-boundary safety, provider payload/authentication, and DB-level append-only guards. Business-event email outbox mapping is implemented for balance-ageing reminders, borrower repayment balance credits, recovery distributions, secondary-market listing lifecycle notices, and secondary-market buyer/seller purchase confirmations. Final advisor-approved wording/templates, Twilio Email delivery-status webhook/poll synchronization, bounce/suppression handling, Celery Beat/worker infrastructure, explicit admin-task creation for dead-letter email failures, superadmin-editable/versioned email templates with variable scopes, marketing-contact/list sync, and polished admin email-log UI remain deferred to later communications/admin-console/provider slices.

- Scheduled-job foundation is implemented in `platform_core`. The `ScheduledJobRun` table stores durable run evidence, period idempotency keys, status, attempts, actor, summary, and errors. The `run_scheduled_jobs` management command can run all default jobs or selected jobs, using `SCHEDULED_JOBS_ACTOR_EMAIL` for admin-scoped jobs in deployed environments. That email should point to a dedicated active scheduler service admin account, not a human admin, so automated ageing, expiry, servicing, and reconciliation actions have clear audit attribution. Default jobs are email outbox dispatch, balance ageing scan, servicing status scan, primary funding expiry scan, reconciliation-break task sync, Loan Originator settlement-task sync, and Loan Originator opportunity/activation lifecycle scan. Since 2026-10-15 the default set also runs the public-site jobs `newsletter_new_projects` (daily new-projects newsletter email) and `public_site_retention` (deletes public forms after 24 months, anonymises old newsletter rows); both run as the system without the admin actor (COMMS-DEC-009). Daily jobs use Europe/Zurich business-date keys; email dispatch uses minute-bucket keys so the same command can be called frequently. Succeeded/fresh-running periods are skipped on duplicate invocation, failed periods are retryable with the same run key, and stale `running` periods older than `SCHEDULED_JOBS_RUNNING_TIMEOUT_MINUTES` are reclaimable so a killed process cannot block a daily job for the rest of the day. `--force` creates an explicit one-off run key. The command's `--dry-run` option is intentionally accepted only when the selected job is `balance_ageing_scan`, because the other scheduled jobs do not have safe no-side-effect primitives yet. Production monitoring must alert on failed runs and on any `ScheduledJobRun` that remains `running` longer than the configured timeout. This slice does not choose the final production scheduler mechanism; on the current shared low-cost server it can be called by cron or systemd timers, and later it can be moved behind Celery Beat without changing business services.
- Phase 7 primary-market foundation is implemented as backend/API plus admin and investor UI. Direct loans retain schedule review, finite funding, threshold-based resolution, holding creation at close, borrower payable, disbursement and servicing activation. Current LO `par_component_v2` orders reserve at par during a finite round. Successful funding close automatically creates active holdings, immutable post-boundary entitlements and internal LO payable in one transaction; there is no manual activation or awaiting-activation stage. The original published boundary installment belongs wholly to the LO and is recorded later as a real borrower receipt. No investor interest accrues during funding. Positive partial rounds close at deadline, empty rounds cancel and full subscription auto-closes. Failures hide the offer, preserve reservations and alert operations. Historical closed reservations are upgraded without fabricated payments; incompatible or held evidence creates a repair task/email. Natural-person lender KYC remains mandatory; company KYB is completed offline. Self-scoped access, current clickwrap, durable sensitive codes, FIFO eligible lots, immutable financial evidence, idempotency and row locking apply throughout. Legacy quote/purchase behavior remains only for historical compatibility. Direct and LO service paths remain product-separated.
- Phase 7 funding-deadline policy was superseded on 2026-08-05: every direct loan now has `minimum_subscription_bps`, default 5,000 (50%), configurable per loan while it is a draft and immutable from publication onward. After the Europe/Zurich deadline, the scheduler/admin resolver locks the loan and automatically closes at the subscribed amount when `committed_principal_minor >= ceil(principal_minor * minimum_subscription_bps / 10,000)`, otherwise it cancels and restores reservations. Published loans cannot be put into effect through a discretionary manual-close API or UI. Routine post-publication KYB expiry does not block close; an explicit compliance hold or adverse/review status does. Any close/cancellation processing failure moves the loan to non-public `funding_close_failed`, preserves reservations, creates/reopens an urgent admin task, and emails `OPERATIONS_ALERT_EMAIL` (launch default `hq@banxum.com`). Admin fixes the cause; the scheduler retries the same deterministic resolver without offering cancellation of a qualified round. The expiry API serializes close evidence explicitly, and the threshold decision plus financial resolution execute under the same loan-row lock to prevent deadline/allocation races.
- Primary-close holding `loan_share_ppm` is now reconciled with a largest-remainder allocation so each closed loan's holding ppm metadata sums to 1,000,000. Servicing and repayment distribution must still use exact `current_principal_minor` weights with deterministic residue handling, not summed ppm metadata, because principal balances are the authoritative economic record.
- Phase 8 servicing repayment foundation is implemented as backend/API plus the Loans-table Manage dialog UI for regular installments and repayments in advance. Funding close leaves a loan `funded` and unable to accept repayment until borrower disbursement fully clears the payable and moves it to `active`; servicing and normal repayments operate only on `active` or `late` loans. Every borrower payment, for every direct or Loan-Originator loan and every servicing state, uses one non-overridable order: (1) Garanta legal costs and recovery fee, (2) penalty, including separately reported default/penalty interest where applicable, (3) contractual interest, and (4) principal. A tier may be zero when no amount is due, but principal never receives cash while an earlier due tier remains unpaid. Every direct borrower repayment (regular or in advance) requires the payer account, the account the borrower paid from, as bank evidence (QA E18, 2026-10-09); the collection account is optional and defaults to the configured account for the loan currency. A regular installment declaration uses the fixed outstanding amount of the next due installment. If its value date is more than one day early, admin must explicitly acknowledge that the full contractual installment (including full contractual interest) is intended; otherwise the repayment-in-advance flow must be used. Any other amount (except defaulted loans, which go through recovery) is declared as a "Repayment in advance" with a borrower bank date. For ordinary active/late servicing, legal/recovery-cost and penalty tiers are zero unless such obligations have been recorded; the advance calculation determines unpaid scheduled interest due by that date plus exact ACT/365 interest on outstanding principal from the latest interest-paid-through date up to but excluding the bank date, then applies only the remaining cash to principal. Future interest is never collected and a same-day second advance has zero newly elapsed interest. The future schedule is regenerated as a new immutable version with original due dates and ACT/365 first-row interest from bank date to due date. Before writing, admin confirms the allocation, accrual dates/day count, and old/new schedules through `/api/v1/servicing/admin/borrower-repayments/advance-preview/`. The canonical full-loan schedule merges immutable regular/advance payment rows with outstanding rows from the latest schedule version, while investor projections remain future/outstanding only. Distribution uses exact current-holding-principal weights and deterministic residue handling. Every repayment/recovery/status change atomically refreshes unsold secondary listings from current loan/holding data while preserving only seller `price_bps`; repayment-credit email mentions this only when the seller's listing remains active. Borrower repayment events and distribution lines remain append-only. Lender payment fee is zero at launch; evidence-file uploads and automatic calculation/evidence of legal-cost and penalty obligations outside the existing recovery flow remain follow-ups.
- Phase 8 servicing status scanning is implemented through backend services, scheduled jobs, and admin servicing controls. Admins can run `/api/v1/servicing/admin/status-scan/` for all `active`/`late` loans or a selected loan list; funding-closed loans remain `funded` and outside servicing until borrower disbursement moves them to `active`. The scanner uses Europe/Zurich calendar-day due-date deltas, marks loans late on day 5 and defaulted on day 16 based on the first unpaid installment, marks loans repaid when no scheduled installment remains outstanding, records audit/domain/loan events for every status transition, and leaves already-defaulted loans to the recovery workflow. Normal borrower repayment is allowed for `active` and `late` loans, blocked for `funded` and `defaulted` loans, and a catch-up repayment that clears the overdue installment automatically moves a late loan back to `active`/current or `repaid` when all installments are cleared. The platform-core scheduled-job runner can execute the status scan daily with `business_date(now_utc())` semantics. A transition to `defaulted` (this scan, its admin API, and the Loan Originator lifecycle scan) opens one `loan_risk_review` admin task per loan (related object `LoanDefault` with the loan ID; unique at DB level; an open task is left as is and a closed one is reopened) and queues an `email.loan_defaulted` alert to `OPERATIONS_ALERT_EMAIL`. Investor/borrower notifications on status changes remain deferred. Status-scan batching/per-loan transactions remain a scale hardening item; the current scan is acceptable for launch-scale portfolios.
- Phase 9 FX quote/execution and external settlement are implemented through backend services, investor FX screens, and admin settlement operations. Investors with financial access can request fixed 60-second executable FX quotes for enabled pairs, currently CHF/EUR and EUR/CHF, with no minimum exchange amount, configurable 1.5% default platform fee, half-up minor-unit rounding, at-least-6-decimal stored rate precision, sanity checks for stale/nonpositive/malformed/out-of-bound rates and +/-5% previous-day-average deviation, and a configurable CHF 100,000 equivalent per-investor daily limit. The amount-entry screen uses a non-persistent provider-backed preview endpoint that applies the same access gate, enabled-pair check, provider freshness/sanity controls, fee, exact minor-unit rounding, and daily-limit calculation as executable quote issuance. Previewing never creates a quote, append-only event, audit record, or execution entitlement; pressing Convert always requests a fresh executable quote and the confirmation screen remains bound to that server-issued quote and its expiry. Quote issue and quote execution are idempotency-fingerprinted and append-only. The quote API now uses `FX_RATE_PROVIDER`: local/test mock rates are allowed only in local/test environments; non-local deploy checks require Yahoo Finance. The Yahoo adapter fetches chart payloads for configured `fx.yahoo_symbols`, derives the executable rate and previous-day comparison from Yahoo data, and fails closed if provider data is malformed, stale, missing timestamps, outside configured bounds, or too far from previous-day value. Executing a quote requires a fresh `fx` sensitive-action email code consumed through the shared platform-core facade, then instantly consumes eligible source-currency balance lots, blocks penalty-mode investors from new FX activity, credits a target-currency FX-proceeds lot with inherited source deadlines, posts balanced source and target journals, posts FX fee revenue separately from client-money flows, records audit/domain/FX events, and preserves source-lot lineage. Admins can query an unsettled FX delta report by date range showing source sold by currency, gross target bought by currency, target credited, fees, and net external settlement amounts for exchanges not yet linked to an external settlement. Admins can declare the actual external FX settlement for a pair/date range with sold/bought currencies, actual bank-side sold/bought amounts, booking/value dates, bank references, evidence reference, and notes; the platform stores expected internal sold/bought amounts, inferred actual execution rate, residual surplus/deficit by currency, two linked bank operations, two linked ledger journals, audit/domain events, append-only FX evidence, and append-only per-exchange settlement links. Each FX exchange can be linked to only one external settlement, so overlapping date ranges cannot double-settle already settled exchanges. Admins can query realized settlement reports by value-date range showing expected/actual sold and bought amounts, fees, and residuals by currency. Live Yahoo reliability and terms validation and FX settlement evidence-file upload remain provider and operations hardening items. Since 2026-10-16 (owner decision, PAY-DEC-018) currency exchange is switched off by the boolean platform setting `fx.enabled` (default off): quote preview, quote and execute refuse with 409 `fx_disabled`, history and admin settlement of past exchanges keep working, the investor app hides FX (it reads `GET /api/v1/investor/portal/features/`), and a superadmin switches it in the admin console "Platform features" card (`/api/v1/admin/platform-features/`, audited, reason required).
- Phase 10 secondary-market listing and purchase/settlement are implemented through backend services, investor marketplace screens, and admin approval operations. Investors with financial access can list one full active holding after current listing-terms evidence and a fresh action-scoped email code. Holdings in disbursed/performing `active` loans publish automatically; `funded` loans are still awaiting borrower payout and are not listable; late/defaulted holdings require admin approval and public disclosure. Seller `price_bps` is the durable par-or-discount choice (at most 10,000 bps since 2026-10-16; open listings above par were cancelled by migration `secondary_market.0011`). Fees since 2026-10-16: 2% seller (maker) fee, no buyer (taker) fee (`secondary_market.maker_fee_bps` 200, `taker_fee_bps` 0; migration `secondary_market.0010` moves seeded old defaults); a sale charges the seller fee stored on the listing, which a refresh or seller edit recomputes. Borrower repayments, repayments in advance, recoveries, and servicing-status changes atomically recompute every unsold open listing from latest holding/loan data while preserving that `price_bps`; zero/unlistable holdings auto-cancel, active loans remain visible, and late/defaulted listings return to approval-required status. Repricing recalculates principal, transfer price, ACT/365 accrued interest, fees, seller proceeds, buyer cost, last-payment/DPD/risk fields, and avoids re-accruing interest already paid by an early regular installment. Listing transitions are idempotency-fingerprinted and append-only. Buyer-facing projections preserve counterparty redaction. Purchase requires current purchase terms, a fresh code requested only when the buyer chooses to proceed, and risk acknowledgment for non-standard loans; settlement recomputes economics at purchase date, consumes eligible balance, posts balanced liabilities/fee revenue, transfers the full holding atomically, stores immutable purchase evidence, and sends redacted buyer/seller confirmations. Assignment/transfer PDF generation and final legal notification wording remain follow-ups.
- Phase 11 risk-note, recovery-payment, and final loss-recognition workflows are implemented through backend services, investor risk-note visibility, and admin servicing operations. Admins can create immutable internal or public loan risk notes through `/api/v1/servicing/admin/risk-notes/`; public notes are limited to active portfolio loan statuses and cannot use internal/document note types. Admins can list all notes or only public notes. Investors with financial access can read public notes for loans where they have or previously had a holding through `/api/v1/servicing/loan-risk-notes/`, with internal evidence references, metadata, idempotency keys, and admin IDs redacted. Historical note access is intentional so a transferred or closed former holder can still retrieve material public updates for a loan they were exposed to. Admins can record recovery payments for defaulted loans through `/api/v1/servicing/admin/recoveries/` (the collection account is optional there: blank books the receipt to the configured collection account for the loan currency, like borrower repayments); the event stores gross recovered amount, externally deducted costs, net received amount, third-party costs deducted from received funds, explicit recovery-fee decision/bps/base/amount, net amount available for lender distribution, admin-declared outstanding penalty/default-interest and contractual-interest obligations, server-derived allocation under the fixed universal waterfall, bank/evidence references, audit/domain events, immutable per-investor distribution lines, and idempotent `email.recovery_distribution_credited` notices for affected lenders. The server always applies Garanta legal costs and recovery fee first, then penalty/default interest, then contractual interest, and only then principal derived from current holdings; neither the admin nor a project configuration can change that priority. Recovery distribution uses exact current-principal holding weights with deterministic largest-remainder rounding, credits investor balances as new recovery balance lots with fresh 60-day holding deadlines, reduces recovered principal from current holdings, credits Garanta recovery fees to platform-fee revenue, and keeps recovery-cost amounts deducted from received funds in recovery payable so reconciliation remains balanced. Admins can record final default loss recognition through `/api/v1/servicing/admin/write-offs/` only for already-defaulted loans; the workflow requires written-off principal to equal remaining active holding principal, creates immutable write-off evidence plus per-investor `InvestorLossRecognitionLine` records, allocates interest/fee/penalty loss components by exact holding weights, closes every active holding, and moves the loan to terminal `written_off`. `LoanWriteOffEvent` has both idempotency-key uniqueness and a loan-level unique constraint, so a loan can have at most one final loss-recognition event at the database level. No bank/cash ledger journal is posted for this loss-recognition step because the investor principal already left investor balance liability when the loan funded; loss lines and holding closure are the authoritative investor-exposure evidence for reporting/tax outputs. Risk notes, recovery records, recovery distribution lines, write-off events, and loss-recognition lines are append-only at application and DB-trigger level and idempotency-fingerprinted. This slice does not automatically calculate default/penalty interest from legal agreements, generate recovery/default PDFs, decide when Garanta should trigger final loss recognition, or allocate recoveries received after a loan has already been written off; those remain legal/accounting/operations policy decisions. Recovery payments currently do not transition a loan from `defaulted` to a separate recovered/resolved terminal status, even if holding principal reaches zero; that terminal-status policy is deferred to Garanta product/accounting/legal decision before recovery-closure reporting is implemented.
- Phase 12 reporting/export is implemented through backend services, investor self-service downloads, and admin report-generation and download screens. Admins can generate audited report artifacts through `/api/v1/reporting/admin/reports/` in CSV, deterministic PDF, or ZIP evidence-package format. The request supports custom ranges plus daily, weekly, monthly, quarterly, yearly, and calendar-year presets; `redacted` or `full` mode; optional filters such as currency, participant, operation type, status, pair, Bexio mapping, and destination/handling note. Each generation creates immutable `ReportRun` and `ReportEvent` evidence with DB append-only triggers, report definition version, row count, manifest, file list, content encoding, content checksum, audit event, and domain event. CSV cells are neutralized against spreadsheet formula injection before output. ZIP evidence packages use fixed entry metadata so package checksums are reproducible when the same source data and generation metadata are used. The launch report definitions now include `operational_subledger`, `trial_balance`, `garanta_accrued_revenue`, `bexio_accounting_export`, `bank_operations`, `reconciliation`, `investor_balances`, `balance_ageing`, `withdrawals`, `loan_funding`, `repayment_status`, `default_exposure`, `recovery_write_off`, `fx_activity`, `kyc_status`, `audit_log`, `failed_outbox`, `participant_account_statement`, and `annual_tax_information`. Full/unredacted exports require an active superadmin. Restricted compliance/tax/statement/audit reports (`kyc_status`, `audit_log`, `participant_account_statement`, and `annual_tax_information`) require an active superadmin even when redacted, until a dedicated compliance/finance export role is implemented. Bexio output is a mapping-driven transaction-line export with unmapped-row markers until the accountant-approved chart/tax/import layout is provided. Participant statements and annual tax-information summaries are ledger/source-model derived for lenders, borrowers, and Garanta internal finance, include information-only principal/balance sections, and carry the informational-only/not-tax-advice disclaimer. The API still returns artifact content in JSON for agent-testability: CSV is plain text; PDF and ZIP are base64. Stored report artifact files/object-storage persistence, large-export streaming/range limits/background generation, polished WeasyPrint layouts, final tax/Bexio wording/mappings, and any finer-grained compliance/finance export role remain deferred to later reporting/admin-console/security-hardening slices.
- Phase 13 investor portal is implemented as a typed first-version frontend plus self-scoped backend/API projections. Investors with financial access can retrieve dashboard, balances, portfolio, recent activity, primary orders, secondary-market own listings/purchases/sales, FX quote/exchange history, configured deposit instructions, document/evidence/statement/tax download options, and notification delivery status through `/api/v1/investor/portal/`; no endpoint accepts a client-supplied investor ID. Deposit instructions are sourced from the admin-configurable `payments.deposit_instructions_by_currency` platform setting and include a server-generated investor/currency payment reference that must be used in bank-transfer descriptions for reconciliation. Investor document downloads are self-scoped: accepted clickwrap evidence can be downloaded as PDF/CSV, and account statements plus annual lender tax-information statements are generated on request through a self-service reporting entry point that hard-codes `participant_type=lender` and `participant_id=request.user.id`. Self-service report runs are still recorded as immutable `ReportRun`/`ReportEvent` evidence with `run_mode=investor_self_service`, while admin full/restricted export governance remains unchanged. Notification status is derived from email outbox/delivery evidence for the authenticated investor; magic-link and sensitive-action-code email bodies are never shown in the portal so email remains the out-of-band step-up channel. The integrated Vite/React portal uses generated API hooks, live API by default, explicit non-production fixture preview mode, retryable error/empty/loading states, and responsive screens for public preview, login, registration/KYC handoff, dashboard, marketplace, loan detail, portfolio, balances, withdrawal, deposit instructions, payout IBAN update, FX, secondary market, documents/downloads, notifications, settings, and FAQ. The first live investor write-flow slice now wires magic-link request/consume, natural-person registration submission, KYC session start/status, sensitive email-code request, investor withdrawal request, investor payout IBAN submission/update, FX quote/execute, primary investment order/create-clickwrap-allocate, secondary listing create, and secondary purchase settlement through generated API client hooks. Transactional clickwrap flows fetch the current server-published template, submit `expected_template_version_id`, and accept the server-provided checkbox labels rather than hardcoding legal labels in the client. Investor write actions remain server-enforced by KYC/phone/account financial-access gates where applicable, sensitive-action code checks, idempotency keys, balance/capacity/quote/listing validation, and ledger/holding services. Investor-submitted payout IBANs are not treated as usable until admin verification. Still pending for investor-facing launch readiness: final legal copy/templates, advisor-approved production PDF/CSV layouts and tax wording, provider-backed SendGrid/Twilio/Didit/Yahoo deployment validation, and Claude Design's production visual/accessibility polish pass. Portfolio pagination/bounds, batched days-past-due snapshots, and large-portfolio query optimization remain deferred to the investor-portal scale pass because launch traffic and portfolio sizes are expected to be small.
- Smart-Invest is implemented as a self-scoped, server-owned discovery rule with immutable rule events and deduplicated first-publication match evidence. Each eligible investor may activate one current rule from structured Marketplace criteria, replace it by saving new criteria, or deactivate and clear it; admins cannot edit investor rules. Marketplace filters can be saved into the rule, the Smart-Invest page and dashboard show current matches, and matching newly published opportunities queue mandatory transactional email/portal alerts once per investor and loan. Search text, sorting, and display mode are not persisted. Source, collateral, currency, risk rating, purpose and loan type are multi-select lists (empty means no restriction; see MKT-DEC-026). The five-step wizard contains collateral, CHF/EUR scope, optional minimum yield, optional maximum term, and review only; it deliberately omits repayment/reinvestment and originator-concentration questions. Smart-Invest never reserves balance, creates an order, purchases a claim, ranks suitability, or invests automatically.
- Service-boundary typing deferral: `marketplace_primary` currently orchestrates ledger, holdings, and loans through runtime `import_module()` facades so the domain-module independence contract remains intact. This is acceptable while tests cover every fan-out path, but explicit typed service-boundary protocols/facades should be introduced once the orchestration surface grows further, so cross-module command signatures are checked statically without allowing direct peer imports.
- Primary-market funding cancellation and deterministic deadline resolution are implemented. Admins may deliberately cancel a still-open campaign through `/api/v1/marketplace/primary/admin/loans/{loan_id}/cancel-funding/`. After a funding deadline passes, `/api/v1/marketplace/primary/admin/loans/expiry-scan/` applies the stored per-loan minimum subscription: at/above the threshold it closes at the committed amount; below it, it cancels. Cancellation releases every allocated order through the audited ledger/order release primitive, restores exact balance-lot allocations, posts reversing escrow-to-investor-liability journals, decrements committed principal to zero, closes pending intents as `closed_not_invested`, moves the loan to `cancelled`, and records immutable evidence/events. A processing failure instead moves the campaign to non-public `funding_close_failed`, leaves all reservations untouched, creates/reopens one urgent admin task, and emails `OPERATIONS_ALERT_EMAIL`. The scheduler automatically retries the same threshold-determined outcome; admins repair the cause but cannot override a qualified failed close with cancellation or release its reservations. Failed per-loan resolutions mark the scheduled run failed for monitoring and retry. Deployments must install the frequent retry invocation documented in the deployment runbook.
- Production hardening test readiness is implemented. CI runs the backend suite against PostgreSQL 16, and `MIGRATION_CHECK_DATABASE_URL` is set to PostgreSQL in CI so migration drift is checked against the production database engine rather than SQLite. The repository also exposes `make test-backend-postgres`, `make migration-check-postgres`, and `make test-postgres-hardening`; the focused hardening pack verifies DB-level append-only trigger enforcement through raw SQL and a concurrent same-idempotency-key lender-deposit race against PostgreSQL. Local SQLite checks remain useful for fast development, but first production money movement requires the Postgres hardening pack to pass against a disposable/staging Postgres database. Never run pytest against the production database.
- Scheduled-job monitoring readiness is implemented. The `check_scheduled_jobs` management command fails non-zero when any selected job has unresolved `failed` evidence or a `running` run older than `SCHEDULED_JOBS_RUNNING_TIMEOUT_MINUTES`; `make check-scheduled-jobs` wraps the command for local/operator use. Deployment monitoring should run this check from cron, systemd timers, or the future scheduler/worker infrastructure and alert on non-zero exit. Wiring the runner plus monitor plus production alert route is a blocking operational launch step and is tracked in `admin_todo_tech.md`; the code-side monitor gap is closed. The actual scheduled-job runner still owns idempotency, retry, stale-run reclaim, and append-only run evidence.
- Production-hardening audit disposition: no code issue remains from the readiness slice. Additional PostgreSQL-only concurrency tests for withdrawal finalization and secondary-market double-purchase races are accepted as useful breadth but deferred to a later hardening-depth pass because the current pack already validates DB append-only behavior and the canonical financial idempotency race on PostgreSQL, while those services have row locks, unique constraints, idempotency fingerprints, and focused service tests.
- Ledger hardening deferrals: endpoint throttling for ledger APIs, scheduled daily reconciliation jobs, and explicit HTTP mapping for integer overflow/extreme-money input errors remain deferred to the ledger/security hardening slice because current ledger APIs are admin/internal foundation endpoints and serializer-level positive-integer validation already protects normal API input. Same-account debit/credit net-zero journals are not deferred; they are already rejected by `post_journal_entry` and covered by ledger tests. These hardening items must be closed before production financial API exposure.

## 1. Review Outcome

All written planning files were reviewed one by one:

- `plan/00_index.md`
- `plan/01_operating_model_compliance.md`
- `plan/02_identity_kyc_kyb_aml.md`
- `plan/03_accounts_auth_access.md`
- `plan/04_investor_portal.md`
- `plan/05_borrower_entity_portal.md`
- `plan/06_admin_operations_portal.md`
- `plan/07_loan_product_catalog.md`
- `plan/08_origination_underwriting.md`
- `plan/09_marketplace_investments.md`
- `plan/10_payments_ledger_custody.md`
- `plan/11_loan_servicing_repayments.md`
- `plan/12_risk_collections_recoveries.md`
- `plan/13_documents_contracting_esign.md`
- `plan/14_communications_notifications.md`
- `plan/15_accounting_tax_finance.md`
- `plan/16_reporting_analytics.md`
- `plan/17_security_privacy_audit.md`
- `plan/18_integrations_api_events.md`
- `plan/19_infrastructure_devops.md`
- `plan/20_qna_workflow.md`
- `plan/21_consistency_review.md`
- `admin_todo_garanta.md`
- `admin_todo_accounts.md`
- `admin_todo_tech.md`

No blocking product questions remain that require halting before the implementation planning phase.

A few controlled documentation corrections were made during the final consistency pass:

- Older "case management" wording was aligned to the lighter v1 model of admin tasks, notes, and audit trails.
- A stale borrower "broker/introducer" launch reference was moved out of launch scope.
- Previously open operating-model questions were marked answered where later Q/A had already settled them.

Remaining unknowns are implementation inputs, go-live dependencies, or legal/accounting/banking/provider/technical details captured in the split admin TODO files. They should not block software architecture, but production use or specific integration modules must wait for the relevant blocking items.

## 2. Non-Blocking Inputs To Close Before Production Money Movement

These are not questions that stop implementation. They are external inputs needed before launch or before enabling the related production feature.

### Legal and Regulatory

- Final counsel/VQF/SRO/bank validation of the user-balance model, loan-specific remaining-funding-window eligibility, 60-day withdrawal requirement, forced withdrawal authority, and day-60 penalty wording.
- Final validation that FX conversion and internal balances remain inside Garanta's authorization perimeter.
- Final legal wording for registration terms, primary investment terms, secondary-market buyer terms, secondary-market seller/listing terms, risk disclosures, assigned-claim documentation, late/default disclosure, and partial-funding disclosure.
- Final jurisdiction matrix for any Switzerland + EU/EEA exclusions or manual-review countries.

### Banking and Payments

- Bank/payment partner.
- CHF and EUR collection IBANs.
- Statement export format and evidence requirements. The implementation baseline is manual bank-operation declaration with generic evidence attachment; bank-specific statement layouts can be configured later.
- Bank-specific statement import/export labels and evidence requirements. The implemented human-facing deposit reference is `BX-{currency}-{investor_reference}`, where `investor_reference` is a short platform-generated lender reference; if the bank later requires a structured-reference format, map that short reference into the bank-specific field rather than using long UUIDs.
- Fallback rule for missing or corrected bank value dates.

### Accounting and Tax

- Bexio chart of accounts.
- Bexio import/export layout for monthly configurable journal data.
- Bexio tax-code mapping, including VAT/reverse-charge treatment approved by the Swiss accountant.
- Annual tax information statement final labels, disclaimer, optional CHF-equivalent rules, rounding, currency treatment, and report examples for lenders, borrowers, and Garanta internal finance.
- Accounting treatment for balance-ageing penalties, secondary-market fees, FX fees, externally deducted recovery costs, and recovery rounding differences.
- Final Bexio/account labels for Garanta accrued revenue/commission balances, Garanta out/in transfers, reconciliation differences, realized FX gain/loss, and residual FX deltas.

### Providers

- Didit sandbox and production credentials, webhook configuration, workflow type, provider-side AML settings, status/event names, report download/export access, raw webhook payload documentation, and report metadata to store.
- SendGrid account, domain, sender identity, templates, marketing list names, unsubscribe/suppression behavior, and support mailbox.
- Twilio account and phone-verification configuration.
- Yahoo Finance rate-source terms/API access, polling cadence, and failed-rate fallback behavior.

### Product Defaults

- Whether the 50 pending-order cap is global per investor, per loan, or per currency. Implementation should default to global per investor unless changed.
- Exact tie-break behavior for multiple deposits with the same bank value date. Implementation should use bank value date, then bank statement import/order sequence, then system receipt timestamp.
- V1 uses generic P2P lending risk acknowledgements and exposure metrics rather than a detailed suitability questionnaire or hard concentration limits.
- Final legal wording for secondary-market bulletin-board positioning, buyer/seller acknowledgements, non-standard listing warnings, and any non-zero minimum maker/taker fee configuration.
- Final admin SLA labels and targets for daily operational tasks.

## 3. Core Implementation Decision

Build v1 as a modular monolith.

This matches the documented product:

- The platform has tightly coupled financial state: balances, loan funding, claim assignments, repayment allocation, FX, and secondary-market transfers.
- Operational workflows are mostly manual at launch, but must be fully auditable.
- There is no public API requirement at launch.
- The team wants cost-conscious infrastructure with staging and production possibly sharing a server.
- Future provider automation, maker-checker approvals, bank feeds, and external APIs should be possible without splitting the system early.

The monolith must not be a tangled codebase. It should be a single deployable application with strict internal module boundaries, explicit service-layer APIs, append-only financial/audit records, and provider adapters.

Agent-readability is a first-class implementation constraint. The codebase should be structured so human engineers and coding agents can safely take isolated work items, understand the relevant module contract quickly, run deterministic checks locally, and avoid accidental cross-module financial side effects.

## 4. Recommended Technology Stack

### Backend

Use Python, Django, Django REST Framework, PostgreSQL, Celery, and Redis.

Rationale:

- Django is strong for regulated operational systems with complex admin workflows, permissions, forms, audit trails, and relational data.
- PostgreSQL is the correct system of record for ledger, balances, loans, documents, and audit data.
- Django REST Framework gives a clear API boundary for React portals without requiring a separate backend framework.
- Celery and Redis handle reminders, emails, webhooks, PDF generation, balance ageing, FX polling, reconciliation jobs, and report exports.
- Python has mature integrations for SendGrid, Twilio, PDF generation, file scanning, structured logging, and accounting/report generation.

Core backend libraries and tools:

- Django 5.x.
- Django REST Framework.
- `drf-spectacular` for OpenAPI schema generation.
- PostgreSQL 16+.
- Celery.
- Redis.
- `django-storages` and `boto3` for object storage.
- `psycopg` v3.
- Pydantic v2 for typed service command/result objects where it improves boundary clarity.
- `pytest`, `pytest-django`, `factory_boy`, and `freezegun`.
- `ruff`, `mypy`, and `django-stubs`.
- `import-linter` or equivalent import-boundary checks between domain modules.
- `structlog` or equivalent structured logging.
- `sentry-sdk` optional only if Garanta later wants external error tracking; otherwise email/structured-log alerts are enough for v1.
- WeasyPrint for launch HTML-to-PDF generation, with an early deployment-image proof for fonts/page breaks/file size.
- ClamAV-compatible local/containerized malware scanning for uploaded files, using quarantine status until clean.

### Frontend

Use TypeScript, React, Vite, TanStack Query, TanStack Table, React Hook Form, Zod, Orval-generated OpenAPI clients, MSW for frontend API mocks, and a restrained component system built with Tailwind CSS and accessible headless primitives.

Rationale:

- The investor portal and admin portal need rich forms, tables, filters, upload flows, status views, and transaction confirmations.
- TypeScript improves safety around financial, KYC, and workflow state.
- TanStack Query handles API caching, invalidation, and loading/error states cleanly.
- TanStack Table fits the admin-heavy operational screens.
- React Hook Form and Zod fit complex validated forms and confirmation flows.
- Orval-generated OpenAPI clients and TanStack Query hooks keep frontend and backend contracts synchronized and reduce agent mistakes.
- MSW lets agents build and test portal screens without needing every backend endpoint finished first.

Frontend structure:

- One repository.
- Two frontend entry points:
  - Investor portal at `/app`.
  - Admin portal at `/admin`.
- Shared frontend packages for components, formatting, validation schemas, API client, and money/date utilities.
- Generated API client and TanStack Query hooks should live under `frontend/src/api/generated` and should not be manually edited.
- Public marketplace preview can be served through a public frontend route backed by limited public APIs.

### Infrastructure

Target AWS-oriented cost-optimized hosting in AWS `eu-central-2` Europe (Zurich), using a single-host launch deployment with staging and production logically isolated.

Recommended launch shape:

- One EC2 host in AWS Zurich for staging and production at launch.
- Burstable general-purpose 2 vCPU / 8 GB RAM baseline, such as `t3.large`/`t3a.large` or a Graviton equivalent if all production containers are confirmed multi-architecture compatible.
- Docker Compose deployment.
- Dockerized Django application, worker, scheduler, reverse proxy, PostgreSQL, Redis, and malware scanner.
- PostgreSQL self-hosted in Docker at launch, with separate production/staging databases and users.
- Redis local/containerized at launch, with separate instances or namespaces.
- Private AWS Zurich S3 buckets/prefixes for documents, generated PDFs, evidence packages, backups, and KYC/KYB/AML retained evidence.
- Switzerland-located, Garanta-controlled restricted storage for KYC/KYB/AML evidence, provider reports, raw provider webhook payloads where retained, supporting documents, and evidence packages.
- CloudFront only if needed for public assets; private documents should remain signed and access-controlled.
- SES is not required because Twilio Email API is the launch email provider.
- GitHub Actions for CI/CD.
- AWS ECR as the container registry.
- Staging and production logically isolated through separate Docker Compose projects, databases, storage prefixes/buckets, Redis namespaces, environment variables, domains, logs, workers/queues, and external-provider sandbox/prod credentials.

Scale path:

- Resize EC2 vertically.
- Move PostgreSQL to RDS PostgreSQL.
- Move Redis to ElastiCache.
- Split staging and production onto separate EC2 hosts.
- Move app/worker containers to ECS/Fargate behind an ALB if traffic or operational requirements justify it.

Local development:

- Docker Compose for PostgreSQL, Redis, object-storage emulator, mail sink, and app services.
- Provider integrations run in sandbox or mock mode.
- Seed data for admin, natural-person lender, legal-entity lender, borrower, loan, deposits, and repayments.

### Agent-Friendly Toolchain

The implementation should include these tools from the first sprint:

- A root `Makefile` with stable commands:
  - `make setup`
  - `make up`
  - `make down`
  - `make test`
  - `make test-backend`
  - `make test-frontend`
  - `make lint`
  - `make typecheck`
  - `make migrate`
  - `make seed`
  - `make api-schema`
  - `make api-client`
  - `make agent-check`
- `make agent-check` must run the checks an implementation agent should run before handing off work:
  - backend lint.
  - backend type check.
  - backend tests for touched modules where practical.
  - frontend lint.
  - frontend type check.
  - OpenAPI schema generation.
  - generated API client freshness check.
- A root `AGENTS.md` created during Phase 0 with repository-specific instructions, command list, module boundaries, and financial-safety rules.
- `.env.example` files for backend and frontend.
- Pre-commit hooks for formatting, linting, import sorting, and basic secret scanning.
- Generated OpenAPI schema committed to the repository.
- Orval configuration committed under the frontend workspace so `make api-client` is deterministic.
- CI fails if the generated OpenAPI schema or Orval-generated frontend client is stale.
- Backend and frontend fixture/seed factories that create realistic domain objects without calling real providers.
- Temporary implementation task specs are allowed only for active multi-agent work and should be merged into this plan or deleted when resolved.
- A `docs/runbooks/` folder for operations, deployment, backups, reconciliation, and go-live procedures.

## 5. Architectural Principles

### Explicit Code Shape For Agents

The codebase should prefer boring, explicit patterns over framework magic.

Rules:

- Keep business logic out of Django model `save()` methods, serializer side effects, and signal handlers.
- Use model methods only for local invariants and simple derived values.
- Put financial mutations in service functions/classes with typed command inputs and result outputs.
- Put read/query logic in selectors, not scattered across views.
- Put provider calls behind adapters.
- Put scheduled/background behavior in named jobs that call the same services as synchronous flows.
- Keep serializers responsible for HTTP validation and representation, not domain decisions.
- Keep API views/controllers thin.
- Use explicit enums/status transition helpers instead of free-form status strings.
- Use a clock/time provider in tests for any age, deadline, due-date, or reminder behavior.
- Use stable IDs/reference generators through `platform_core`, not ad hoc string building.
- Every cross-module write must happen through a documented service API.

### Financial Correctness First

- Store money as integer minor units plus ISO currency.
- Never use floating point for money, rates, percentages, or FX.
- Use `Decimal` for rates and calculations.
- Store the rounding method and rate used for every calculated financial result.
- Persist calculation inputs when a legal or financial output must be reproducible.
- Use database transactions and row-level locks for allocation, ledger posting, balance consumption, FX execution, secondary-market settlement, loan closing, repayment distribution, and withdrawal state changes.

### Append-Only Where It Matters

- Ledger entries are immutable.
- Audit events are append-only.
- Regulatory/evidence records are append-only except for metadata explicitly designed to be superseded.
- Corrections are made through reversing entries, compensating events, or new versions, not destructive edits.

### Service Layer Over Direct Writes

Controllers, views, and background jobs should not directly mutate financial state.

Create explicit domain services for:

- Registration and KYC state transitions.
- Natural-person KYC evidence/manual review and explicit access restrictions; company KYB remains offline with optional platform references.
- Balance credit/debit and lot ageing.
- Investment order placement.
- Primary allocation and loan closing.
- Loan schedule generation and recalculation.
- Borrower payment event application.
- Investor distribution.
- Secondary-market listing and settlement.
- FX quote and exchange execution.
- Withdrawal and forced withdrawal.
- Document generation and acceptance evidence.
- Report snapshot/export generation.

### Outbox and Idempotency

- Use an outbox table for emails, webhooks, provider calls, and report/PDF generation triggers.
- Every externally retried operation needs an idempotency key.
- Webhooks from Didit must be idempotent and signature-verified.
- Admin-submitted financial operations should receive a server-side idempotency key to avoid double posting on retries.

### Provider Adapters

All third-party integrations must sit behind internal interfaces:

- Didit KYC adapter.
- SendGrid email adapter.
- Twilio phone-verification adapter.
- FX rate adapter.
- Object storage adapter.
- Malware scanner adapter.
- Future bank-feed adapter.
- Accounting export adapter.

This allows the app to be built and tested with mock adapters before credentials are available.

### Contract-First Frontend/Backend Development

- Backend APIs must generate OpenAPI through `drf-spectacular`.
- Frontend API calls must use the generated client/query hooks.
- Handwritten `fetch` calls to application APIs should be prohibited except inside the generated-client wrapper.
- Every command endpoint should have a request schema, response schema, documented error cases, and idempotency behavior where applicable.
- Mock API handlers should be generated or kept in sync from the same endpoint names so frontend agents can work before backend completion.
- API changes should be made backend-first, schema regenerated, frontend client regenerated, and affected UI updated in the same work item unless the task is explicitly split.

### Future-Ready Controls

Do not require maker-checker approval in v1, but model workflows so a future approval step can be added without rewriting domain records.

Use workflow records with:

- Initiator.
- Status.
- Optional approver fields.
- Reason/note fields.
- Audit references.
- Effective timestamp.

## 6. Domain Modules

Implement the monolith as Django apps or internal packages with clear ownership. Module ownership is defined in this section, `AGENTS.md`, public service/selector modules, import-boundary checks, and focused tests. Avoid app-local boilerplate READMEs unless a module has genuinely unusual operational behavior that cannot live in this plan or a runbook.

Preferred backend module layout:

```text
backend/apps/<module>/
  models/
  migrations/
  services/
  selectors/
  api/
    serializers.py
    views.py
    urls.py
  jobs/
  adapters/
  events.py
  permissions.py
  tasks.py
  tests/
    factories.py
    test_services_*.py
    test_api_*.py
    test_jobs_*.py
```

Not every module needs every folder on day one, but new code should follow this shape instead of growing giant `models.py`, `views.py`, or `utils.py` files.

Preferred frontend layout:

```text
frontend/src/
  api/
    generated/
    client/
    mocks/
  app/
    investor/
    admin/
    public/
  components/
    ui/
    forms/
    tables/
    feedback/
  features/
    <domain-feature>/
      routes/
      components/
      hooks/
      schemas/
      tests/
  lib/
    money/
    dates/
    auth/
    permissions/
```

Import-boundary rule:

- `platform_core` can be imported by every module.
- `ledger` service interfaces can be called by financial modules, but other modules must not write ledger models directly.
- `documents`, `communications`, `audit`, and `outbox` should expose service APIs.
- Feature modules should not import each other's private models directly when a selector/service exists.
- Cross-module access should be enforced with `import-linter` once the initial package structure is in place.

### `platform_core`

Shared primitives:

- Money, percentage, rate, and rounding utilities.
- Currency registry.
- Business-date helpers.
- File upload primitives.
- Configuration registry.
- Feature flags.
- ID/reference generation.
- Common status enums.
- Base models and timestamps.

### `accounts_auth`

Identity, login, and account lifecycle:

- Investor account.
- Legal-entity lender account.
- Admin account.
- Superadmin env-backed bootstrap.
- Admin user operations now have a dedicated Users module. Active admins can search and paginate
  all platform accounts and use the audited account-access workflow from that module. Active
  superadmins can additionally start a short-lived, signed, read-only investor-portal
  impersonation view for non-admin accounts. The impersonation view does not replace the
  authenticated session, does not allow investor money/account mutations, and records generated
  document/report evidence against the real superadmin actor rather than as user-visible activity.
- Magic-link login.
- Email-code confirmation for sensitive investor actions.
- Admin password + email-code login.
- Phone verification.
- Session management.
- Account restriction, closure, and anonymization workflows.

### `kyc_compliance`

KYC/AML and compliance tasks:

- Didit sessions.
- Didit webhook events.
- KYC status.
- KYB status for legal-entity lenders and borrowers.
- AML screening metadata.
- Provider identifiers, report references, downloaded report metadata, and downloaded provider reports where possible.
- Raw provider webhook payloads where possible.
- Supporting-document references/local copies where possible.
- Manual AML review decisions and officer/admin evidence.
- Manual compliance/admin tasks.
- Account lock/restriction requests.
- Regulatory evidence package generation.

### `entities`

Borrowers and legal-entity lenders:

- Borrower legal entity records.
- Borrower display profile.
- Borrower uploaded documents.
- Legal-entity lender admin-created records.
- Off-platform onboarding status and evidence references.
- `borrower_investor_disclosure` is the single investor-facing borrower projection. Marketplace and investor borrower views must reuse it instead of rebuilding disclosure logic, so hide-absent optional fields and clean-scan document gating do not drift.
- `borrower_can_transact` is the shared gate for publication, deterministic funding close, disbursement and borrower servicing. It blocks explicit holds and declined/manual-review decisions. Company KYB is completed offline; absent, pending, not-started or expired optional platform records do not block transactions.

### `loans`

Loan product and lifecycle:

- Loan draft/publication record.
- Loan purpose.
- Collateral type, collateral value, and LTV.
- Risk rating.
- Interest and term.
- Repayment type.
- Generated schedule.
- Loan status.
- Loan documents.
- Public notes.

### `marketplace_primary`

Primary marketplace and investments:

- Public preview.
- KYC-gated full loan details.
- Investment order.
- Pending order cap.
- Balance allocation.
- Admin-entered investment.
- Funding progress.
- Full funding and accepted partial funding.
- Borrower fee accounting.
- Disbursement workflow.

### `originator_claims`

Loan Originator claim import, subscription, activation, servicing, and settlement:

- Admin-managed Loan Originators with off-platform KYB/AML evidence, settlement
  instructions, active/blocked state, and negotiated premium-fee percentage.
- Existing final-borrower loans imported from strict, versioned schedule/payment
  CSV evidence. Originator loans use anonymized per-loan borrower disclosure and
  do not link a BANXUM `BorrowerEntity`.
- New `par_component_v2` opportunities run a finite funding round. Investor cash
  reserves at par in funding escrow; it does not create a holding or accrue during
  funding. Historical `legacy_yield_v1` rows retain their original quote behavior
  only for immutable compatibility and cannot be newly created.
- Funding close atomically activates holdings/post-boundary rights and moves escrow
  to internal originator payable using the original published schedule. There is no
  separate activation task or required bank receipt. The boundary installment belongs
  wholly to the LO and is recorded later through borrower repayment. Failed close
  preserves reservations and creates an urgent task/email. Historical upgrade exceptions
  require repair or cancellation/refund, never invented payment evidence.
- Admin-declared interest and penalty participation bps apply independently after
  principal ownership allocation. Principal is sold at par; there is no current
  primary Loan Originator fee or reinvestment assumption.
- Optional per-loan originator retention (`skin_in_the_game_bps`). A positive
  declaration reserves a ceiling-rounded percentage of current outstanding
  principal for the originator; only principal above that floor is sellable, and
  repayment rounding must preserve the floor. Zero disables the rule.
- Originator payable accounting after activation, grouped batch settlement,
  day-3 operations tasks, and a hard day-5 settlement expectation.
- Borrower-repayment allocation between investor-owned and originator-owned
  principal plus separately contracted post-boundary interest/penalty participation.
- Automatic full-subscription close, scheduled deadline close for any positive
  subscription, and empty-round cancellation. Close failures hide the opportunity,
  preserve reservations, and alert operations for retry or refund.
- Secondary-market continuity for performing investor holdings at par or a
  discount; no holding can be listed at a premium (all products since 2026-10-16).

Direct borrower funding remains the existing `marketplace_primary` flow. Legacy
refinancing records remain readable and serviceable, but creation of new
refinancing loans is disabled; the Loan Originator product replaces that use case.

### `ledger`

Financial ledger and balances:

- Double-entry journal.
- Accounts and subaccounts.
- Immutable transaction-level financial event store.
- User balance lots.
- Deposits.
- Withdrawals.
- Refunds.
- Suspense/unmatched cash.
- Bank operation declarations.
- Ledger-bank reconciliation by currency.
- Garanta accrued revenue/commission balances.
- Garanta out/in transfers.
- Penalty postings.
- Fees.
- Ledger statements.
- Balance ageing jobs.

### `servicing`

Repayments and loan schedule changes:

- Borrower payment event.
- Payment waterfall.
- Installment state.
- Early repayment.
- Partial payment.
- Multiple-installment payment.
- Schedule recalculation.
- Investor distribution.
- Lender payout notifications.
- Bank statement evidence uploads.

### `secondary_market`

Secondary-market claim transfers:

- Investor holding/claim view.
- Listing.
- Full-holding-only listings.
- Par-or-discount price as percentage of current principal balance (no premium since 2026-10-16).
- Accrued-interest split.
- Non-standard listing approval.
- Buyer purchase.
- Maker and taker fees (2% maker, no taker since 2026-10-16).
- Settlement through BANXUM balance and Garanta collection account.
- Claim assignment transfer.
- Buyer/seller documents and notifications.

### `fx`

Currency exchange:

- Rate polling.
- Executable quote.
- Quote expiry.
- Sanity checks.
- Exchange execution.
- FX fees.
- FX delta/external settlement report.
- External settlement evidence.
- Realized FX gain/loss calculation.

### `documents`

Templates, generated PDFs, and clickwrap evidence:

- Template categories.
- Template versions.
- Variable registry.
- Template preview and validation.
- PDF generation.
- Acceptance evidence.
- Generated document records.
- Secure document access.

### `communications`

Emails, notifications, and support:

- Email templates.
- SendGrid delivery.
- Retry logic.
- Delivery failures.
- Full sent-content archive.
- Marketing consent.
- SendGrid contact-list sync.
- Notification preferences where applicable.

### `reporting`

Operational, regulatory, accounting, and tax exports:

- Accounting exports.
- Ledger exports.
- Accrued revenue reports.
- Bank reconciliation reports.
- Bank operation reports.
- Realized FX gain/loss reports.
- Annual tax information statements for lenders, borrowers, and Garanta internal finance.
- Regulatory/audit evidence exports.
- Portfolio reports.
- Default/recovery reports.
- Admin activity reports.
- Redacted/full export variants.
- PDF, CSV, and ZIP generation.

### `admin_ops`

Admin portal operational workflows:

- Admin dashboard.
- Task queues.
- SLA tracking.
- Bank operation declaration.
- Ledger-bank reconciliation.
- Garanta accrued revenue transfer operations.
- Daily operations checklist.
- Audit log viewer.
- Configuration screens.
- Export request management.

## 7. Data Model Backbone

The exact model names can change during implementation, but the first schema should cover these records.

### Users and Access

- `InvestorAccount`
- `InvestorProfile`
- `LegalEntityLenderProfile`
- `AdminUser`
- `AdminRole`
- `AuthToken`
- `MagicLinkToken`
- `EmailActionCode`
- `PhoneVerification`
- `SessionRecord`
- `AccountRestriction`
- `AccountClosureRequest`
- `AccountAnonymizationRequest`

### KYC and Compliance

- `KycProviderSession`
- `KycProviderEvent`
- `KycStatusSnapshot`
- `AmlScreeningSnapshot`
- `ComplianceTask`
- `SanctionsPepAdverseMediaFlag`

### Entities and Loans

- `BorrowerEntity`
- `BorrowerFinancialProfile`
- `BorrowerDocument`
- `Loan`
- `LoanCollateral`
- `LoanRiskRating`
- `LoanDocument`
- `LoanSchedule`
- `Installment`
- `LoanPublicNote`
- `LoanStatusEvent`

### Marketplace

- `PrimaryInvestmentOrder`
- `InvestmentAllocation`
- `LoanFundingEvent`
- `LoanDisbursement`
- `InvestorHolding`
- `SecondaryMarketListing`
- `SecondaryMarketOrder`
- `SecondaryMarketSettlement`
- `ClaimTransfer`
- `LoanOriginator`
- `OriginatorLoanProfile`
- `OriginatorLoanImport`
- `OriginatorLoanScheduleRow`
- `OriginatorLoanPaymentRow`
- `OriginatorClaimQuote`
- `OriginatorClaimPurchase`
- `OriginatorClaimEntitlement`
- `OriginatorBorrowerRepayment`
- `OriginatorRepaymentDistributionLine`
- `OriginatorSettlementBatch`
- `OriginatorSettlementItem`
- `OriginatorClaimEvent`

### Ledger and Cash

- `Currency`
- `CollectionAccount`
- `LedgerAccount`
- `JournalEntry`
- `JournalPosting`
- `BalanceLot`
- `CashMovement`
- `BankOperation`
- `BankOperationEvidence`
- `LedgerBankReconciliationSnapshot`
- `ReconciliationBreak`
- `DepositRecord`
- `WithdrawalRequest`
- `RefundRecord`
- `ManualReconciliationBatch`
- `UploadedBankStatement`
- `GarantaAccruedRevenueBalance`
- `GarantaTransfer`
- `BalanceAgeingReminder`
- `BalancePenaltyEvent`

### Servicing and Recoveries

- `BorrowerPaymentEvent`
- `RepaymentApplication`
- `InvestorDistribution`
- `RepaymentEvidence`
- `DefaultStatusEvent`
- `RecoveryEvent`
- `RecoveryWaterfallConfig`
- `RecoveryCostLine`
- `RecoveryFeeApplication`
- `WriteOffEvent`

### FX

- `FxRateTick`
- `FxQuote`
- `FxExchange`
- `FxSanityAlert`
- `FxDailyDelta`
- `FxExternalSettlement`

### Documents and Communications

- `Template`
- `TemplateVersion`
- `TemplateVariableDefinition`
- `DocumentGeneration`
- `DocumentAcceptance`
- `StoredFile`
- `EmailTemplate`
- `EmailMessage`
- `EmailDeliveryAttempt`
- `MarketingConsent`
- `ProviderSuppression`

### Reporting and Audit

- `AuditEvent`
- `DomainEvent`
- `OutboxMessage`
- `ExportRequest`
- `GeneratedReport`
- `ReportDefinitionVersion`
- `AdminTask`
- `OperationalSlaEvent`

## 8. Implementation Phases

The phases below are ordered to reduce risk. Each phase should end with working software, tests, and admin-visible behavior where practical.

### Agent Work Unit Format

When implementation work is delegated to agents, each work item should be written as a small contract. A good task should fit in one module or one vertical slice and should name the exact files/folders the agent owns.

Each work item should include:

- Goal.
- Business context.
- Module owner.
- Write scope.
- Read-only context files.
- Public service/API contract to implement.
- Database migration expectations.
- Ledger impact, if any.
- Provider/mock behavior.
- Acceptance criteria.
- Required tests.
- Non-goals.
- Commands to run before handoff.

Default handoff command:

```text
make agent-check
```

For high-risk financial work, the handoff must also include the focused test command for the module, for example:

```text
make test-backend TEST=backend/apps/ledger/tests
```

Parallelization rules:

- Split work by module or vertical feature with disjoint write scopes.
- Do not let separate agents edit the same ledger service, migration, or generated API client at the same time.
- Generate API schema/client in a single integration pass when multiple API-changing agents finish.
- Keep UI-only agents on generated clients and MSW mocks until the backend contract is stable.
- Treat `ledger`, `servicing`, `fx`, `marketplace_primary`, and `secondary_market` as high-risk modules requiring extra review and golden tests.

### Phase 0: Project Bootstrap and Engineering Rules

Goal: create the implementation foundation before domain work starts.

Tasks:

- Initialize repository structure for backend, frontend, infrastructure, and docs.
- Create root `AGENTS.md`.
- Create root `Makefile` with stable commands.
- Add backend linting, formatting, typing, and test tooling.
- Add frontend linting, formatting, typing, and test tooling.
- Add Docker Compose for local PostgreSQL, Redis, object storage, mail sink, and app containers.
- Add base CI workflow in GitHub Actions.
- Add `docs/runbooks/` for durable operating procedures.
- Add secure settings structure for local, staging, and production.
- Add seed command for local development users and example data.
- Add engineering rules for financial mutations, migrations, logging, and test requirements.
- Add OpenAPI schema generation and frontend client generation pipeline.
- Add import-boundary configuration.
- Add MSW mock setup for frontend development.
- Add fixture factory conventions.

Acceptance criteria:

- A new developer can run the full local stack with one documented command.
- CI runs backend tests, frontend tests, linting, and type checks.
- The project can deploy a placeholder app to staging.
- Secrets are not committed.
- Agents have a single source of truth for commands, module boundaries, and handoff checks.
- Backend schema generation and frontend API client generation work locally and in CI.
- A new domain module can be scaffolded with the expected test/service/selector layout.

Tests:

- Smoke test for app boot.
- Database migration test.
- CI pipeline validation.
- `make agent-check` validation.
- OpenAPI generation and client freshness check.

### Phase 1: Foundation, Configuration, Audit, Events, and Files

Goal: build shared primitives used by every later module.

Tasks:

- Implement money, rate, percentage, and rounding primitives.
- Implement currency registry with CHF and EUR seed data.
- Implement superadmin-editable platform settings for launch-safe values:
  - Platform/brand name display value, legal operator display value, support email, domains, and document footer identities from configuration/template variables.
  - Enabled currencies.
  - Minimum investment per currency.
  - Most investors per Swiss-borrower loan (`investment.swiss_borrower_max_investors`, default 20, 0 = off; MKT-DEC-028).
  - FX fee.
  - Balance ageing reminders.
  - Balance penalty policy display from deployment/env configuration.
  - Secondary-market maker/taker fees.
  - Lender payment fee.
  - Loan validation limits.
- Implement append-only audit event table.
- Implement domain event table and outbox table.
- Implement background job framework and retry/dead-letter conventions.
- Implement stored-file service with private object storage, metadata, access control, and malware-scan status.
- Implement structured logging fields:
  - actor type/id.
  - request id.
  - operation id.
  - ledger entry id where applicable.
  - loan id where applicable.
  - investor id where applicable.
  - admin id where applicable.
- Implement admin/tech email alert primitive.

Acceptance criteria:

- All modules can write audit events through one interface.
- Background jobs are idempotent where retried.
- Files cannot be downloaded without authorization.
- Platform settings are versioned/audited.

Tests:

- Money rounding and arithmetic tests.
- Currency configuration tests.
- Audit append-only tests.
- Outbox retry/idempotency tests.
- File access-control tests.

### Phase 2: Accounts, Authentication, Registration, and KYC

Goal: implement account access and KYC gates before any money features.

Tasks:

- Implement natural-person investor registration.
- Capture registration-time terms acceptance.
- Implement SendGrid-backed magic-link login.
- Implement Twilio-backed phone verification.
- Implement offline/admin-mediated account email recovery support:
  - admin records support request.
  - admin re-verifies identity using account/KYC evidence and verified phone/account data.
  - admin updates email/login access if approved.
  - audit old email, new email, actor, timestamp, reason, and evidence summary.
- Implement Didit KYC session creation and redirect/hosted-flow integration.
- Implement Didit webhook receiver with signature verification and idempotency.
- Store KYC status, provider references, structured fields, AML metadata, downloaded report metadata, provider reports where possible, raw webhook payloads where possible, supporting evidence where possible, and result snapshots in the Swiss-controlled evidence boundary.
- Implement internal status mapping: pending, approved, declined, manual review, high risk, sanctions hit, PEP hit, adverse media hit, expired, and re-verification required.
- Implement manual AML review workflow for PEP, high-risk, adverse media, unclear ownership, inconsistent documentation, and other non-standard cases.
- Implement blocking rules for sanctions hits and confirmed identity/document fraud.
- Gate investor dashboard/deposit/investment access behind passed KYC and phone verification.
- Implement account lock/restrict/close states.
- Implement legal-entity lender admin creation:
  - No self-service registration.
  - Optional references to offline company onboarding/KYB records; no local evidence pack is required.
  - Financial access requires an active, unrestricted, phone-verified representative; Garanta completes company KYB offline.
  - One representative login can behave like a normal lender under those access controls.
- Enforce explicit borrower compliance holds and adverse/review decisions across origination, marketplace and payments; missing or expired optional company KYB data is not a gate.
- Implement admin authentication:
  - Superadmin from environment/bootstrap.
  - Admin users created by superadmin.
  - Email/password + email code.
  - No forgot-password flow.
- Implement sensitive-action email-code framework for investors:
  - Withdrawals.
  - Bank-account changes.
  - FX.
  - Primary investments.
  - Secondary-market listings.
  - Secondary-market purchases.

Acceptance criteria:

- A natural person cannot reach financial functionality without registration terms, phone verification, and successful KYC.
- A failed or pending KYC account remains blocked.
- Legal-entity lenders cannot self-register.
- Legal-entity lenders rely on Garanta's offline company KYB and an active, unrestricted, phone-verified representative; no local company approval record is required.
- Borrower transactions assume completed offline company KYB; explicit compliance holds and adverse/review decisions remain blocking.
- Provider reports, raw webhook payloads where possible, manual review decisions, and evidence exports are auditable.
- Admins can log in only through the admin auth flow.
- All auth and KYC transitions are audited.

Tests:

- Registration and magic-link tests.
- Magic-link single-use and expiry tests.
- Phone verification success/failure/rate-limit tests.
- Didit webhook idempotency tests.
- KYC gate tests.
- Admin auth and role tests.
- Sensitive-action code expiry/attempt tests.

### Phase 3: Admin Portal Shell and Operational Configuration

Goal: make the internal portal usable before adding complex financial operations.

Tasks:

- Build admin portal layout and navigation.
- Implement superadmin screens:
  - Admin user management.
  - Platform settings.
  - Currency settings.
  - Collection account settings.
  - Template management entry point.
  - Provider configuration status view.
- Implement admin screens:
  - Dashboard.
  - Task queue.
  - Audit log search.
  - User search.
  - Borrower/lender search.
  - File/document review.
- Implement admin task records and simple SLA fields:
  - type.
  - priority.
  - assigned admin.
  - due date.
  - status.
  - notes.
  - related object.
- Implement full audit for admin actions.

Acceptance criteria:

- Superadmin can configure launch parameters without code changes where documented.
- Admins can see a single operational task list.
- Admin actions are visible in audit logs.
- Role restrictions are enforced.

Tests:

- Admin RBAC tests.
- Platform-setting validation tests.
- Admin task filtering tests.
- Audit log permission tests.

### Phase 4: Borrower Entities, Loan Product, Risk, and Schedules

Goal: model borrowers and loans completely enough to publish investable products.

Tasks:

- Implement borrower legal-entity records with required fields:
  - entity name.
  - year founded.
- Implement optional borrower display fields:
  - business classification (admin-selected public per borrower).
  - registered address (admin-selected public per borrower).
  - contact info (admin-selected public per borrower).
  - assets.
  - liabilities.
  - revenue last year.
  - profit last year.
  - country.
  - presentation PDF.
  - financials PDF.
  - named generic documents.
- Implement internal-only borrower operational fields:
  - ownership.
  - bank accounts.
  - KYB/AML observations.
  - financial risk.
- Hide optional borrower labels in the investor portal when values are absent.
- Implement borrower document uploads.
- Implement loan draft creation with strict mandatory fields before save:
  - borrower.
  - amount.
  - currency.
  - interest.
  - term.
  - repayment type.
  - generated schedule.
  - funding deadline.
  - purpose/use.
  - collateral type.
  - collateral value.
  - risk rating.
  - required investor-facing information.
- Enforce funding deadline defaults:
  - draft/admin planning maximum 50 inclusive subscription dates.
  - default 30 inclusive subscription dates from the Europe/Zurich business date.
  - both drafts and publication permit at most 50 inclusive subscription dates. Publication freezes the deadline. Every reserved source must cover the remaining window within its original holding limit; see PAY-DEC-031.
- Implement common loan purposes:
  - working capital.
  - liquidity.
  - refinancing.
  - debt consolidation.
  - acquisition.
  - bridge financing.
  - project finance.
  - capex.
  - development.
  - other.
- Implement collateral types:
  - real estate default.
  - corporate guarantee.
  - personal guarantee.
  - receivables.
  - invoices.
  - equipment.
  - inventory.
  - securities pledge.
  - cash collateral.
  - share pledge.
  - mixed collateral.
  - unsecured exception.
  - other.
- Implement free-text collateral description.
- Calculate LTV from principal and collateral value.
- Warn and hide LTV when collateral value is zero.
- Warn and show LTV when collateral value is greater than principal.
- Implement manual risk rating scale from strong to weak/unrated.
- Implement repayment schedule generation:
  - equal installments default.
  - bullet plus periodic interest.
  - amortizing principal and interest.
  - interest-only then bullet.
  - interest-only then amortizing.
- Allow admin manual override of generated schedule at creation time.
- Block publication for incomplete or invalid loan data.
- Allow draft loan fields to be edited subject to validation and audit logging.
- Freeze the financeable principal and disclosed minimum subscription at publication. Only the deterministic funding-deadline resolver may reduce principal to the subscribed amount when the frozen threshold is met; it records the required investor message/reason and notification evidence.

Acceptance criteria:

- Incomplete loans are not saved as operational loan records.
- Published loans have complete schedules and mandatory information.
- Investor portal displays complete full data only after login/KYC.
- Public preview displays only allowed fields.
- Schedule totals reconcile with principal, interest, term, and repayment type.

Tests:

- Loan validation tests.
- Schedule generation golden tests.
- LTV warning/display tests.
- Borrower optional-field visibility tests.
- Post-commit edit restriction tests.

### Phase 5: Ledger, Balances, Deposits, Withdrawals, and Reconciliation

Goal: create the financial spine before marketplace transactions.

Tasks:

- Implement double-entry ledger accounts.
- Implement journal entries and postings with immutable records.
- Implement balance lots per investor and currency:
  - received timestamp.
  - bank value date or internal timestamp.
  - original amount.
  - available amount.
  - invested/withdrawn/penalized amount.
  - Loan-specific investment eligibility within the original 60-day holding deadline.
  - 60-day withdrawal deadline.
  - source type.
- Implement collection accounts per currency.
- Implement bank-operation declaration:
  - lender deposit.
  - lender withdrawal.
  - borrower loan disbursement / initial borrower loan payment.
  - borrower repayment.
  - Garanta out.
  - Garanta in.
  - currency-exchange external settlement.
  - collection account.
  - booking date and value date.
  - amount and currency.
  - payer/payee name and account identifier where available.
  - bank/PSP reference and payment reference.
  - linked platform event(s).
  - evidence upload/reference.
  - confirming admin and timestamp.
- Implement admin deposit declaration/reconciliation as a specialized lender-deposit workflow:
  - matched investor.
  - collection account.
  - bank value date.
  - amount.
  - currency.
  - payment reference.
  - evidence upload.
- Implement ledger-bank reconciliation snapshots by currency:
  - bank-stated balance.
  - investor balance liabilities.
  - Garanta accrued revenue/commission balance held in collection account.
  - suspense/unmatched cash.
  - pending withdrawals/disbursements/refunds/FX settlement.
  - other exception balances.
  - reconciliation difference.
- Implement reconciliation-break work items for unexplained differences.
- Implement Garanta accrued revenue/commission balance tracking.
- Implement Garanta out/in transfer ledger events.
- Implement suspense/unmatched cash records.
- Implement investor balance display with breakdown:
  - total balance.
  - investable balance.
  - withdraw-only balance.
  - ageing deadlines.
  - penalty/freeze state.
- Implement FIFO balance consumption by source lot.
- Implement primary-market balance-source eligibility at pledge/allocation time:
  - consumed source lots must have enough remaining holding time for the full remaining funding window.
  - Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: the last inclusive funding date must precede every consumed source's last day (day 58 since 2026-10-16; before: its withdrawal-deadline date).
  - otherwise block the order and show the amount as withdraw-only for new investments.
- Implement withdrawal request, admin cancellation before bank payout, and admin marking finalized.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Implement forced withdrawal task generation on day 59, after the day-58 last day, when usable IBAN exists (owner decision 2026-10-16: money not invested goes back to the bank after 58 days; before: day 61).
- Implement freeze state when funds pass day 60 and no usable IBAN is available; on days 59 and 60 they stay withdraw-only without penalty.
- Implement balance-ageing reminders (updated 2026-10-16):
  - day 25.
  - day 46.
  - day 53.
  - day 56.
  - day 57.
  - Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: day 58 (last day).
  - Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: without a usable IBAN only: day 59 (add a verified bank account) and day 60 (penalty mode starts tomorrow).
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Implement day-60 penalty mode with env/deployment-configurable mechanics:
  - launch default 1% simple daily penalty.
  - base is the overdue source balance.
  - cadence uses Europe/Zurich calendar days.
  - cap at the remaining overdue source balance.
  - never create a negative balance.
  - terminal `penalty_exhausted` source status if the overdue source is fully consumed.
- Implement refund records for surplus, wrong reference, and full rejected payments.
- Implement account statements for investors.
- Implement complete annual account statement source views for lenders, borrowers, and Garanta internal finance.
- Implement arbitrary-period Garanta accrued revenue report source views.

Acceptance criteria:

- Ledger balances reconcile to user balance lots.
- Bank-stated balances reconcile by currency to investor balances, Garanta accrued revenue/commission balances, suspense/unmatched cash, and pending/exception balances.
- Every deposit, withdrawal, refund, fee, penalty, investment, repayment, FX exchange, and secondary-market settlement posts through the ledger.
- Every external bank movement has a declared bank-operation record or appears as pending/unmatched in reconciliation.
- A source can be older than 30 days and still fund a shorter campaign, provided its remaining holding time covers that campaign.
- A balance older than 60 days triggers forced withdrawal or freeze/penalty behavior.
- Admins can reconcile deposits and other bank-operation types manually and attach evidence.

Tests:

- Double-entry balance tests.
- Ledger immutability tests.
- FIFO lot-consumption tests.
- 60-day holding ageing tests with time travel.
- Forced-withdrawal and freeze tests.
- Manual bank reconciliation tests.
- Bank-operation declaration tests.
- Ledger-bank reconciliation equation tests.
- Garanta out/in transfer tests.
- Accrued revenue report tests.
- Refund posting tests.

### Phase 6: Documents, Templates, Clickwrap, and Communications

Goal: make terms, evidence, PDFs, and transactional communications available before investment flows.

Tasks:

- Implement four terms/template categories:
  - registration.
  - primary-market investment.
  - secondary-market purchase.
  - secondary-market listing.
- Implement superadmin template editor with versioning.
- Implement variable registry per template type.
- Show available variables and examples in the template editor.
- Validate templates before publication.
- Implement clickwrap acceptance evidence:
  - template version.
  - accepted text/hash.
  - user.
  - timestamp.
  - IP address.
  - user agent.
  - transaction context.
- Implemented: PDF and CSV generation from accepted/generated document snapshots.
- Implemented: secure document access in investor portal for acceptance evidence downloads.
- Implement SendGrid transactional email system.
- Store full sent email content.
- Implement retry logic and admin notices after failures.
- Implement email templates for:
  - registration.
  - magic link.
  - phone verification support if needed.
  - KYC status.
  - deposit received.
  - balance-ageing reminders.
  - withdrawal status.
  - primary order created/accepted/rejected.
  - loan funded/accepted partial.
  - automatic partial funding close with the final subscribed amount and investor notice.
  - borrower installment received.
  - distribution credited.
  - secondary-market listing.
  - secondary-market purchase/sale settlement.
  - FX quote/exchange result.
  - default/late/public note notifications.
  - account locked/restricted/closed.
- Implement marketing consent and SendGrid list sync for future newsletters.

Acceptance criteria:

- Legal terms are accepted before the related transaction can complete.
- Generated PDFs/CSVs are reproducible from stored template/data snapshots.
- Transactional emails are mandatory and cannot be opted out.
- Failed email sends create admin-visible notices.
- Superadmin template changes are audited.

Tests:

- Template validation tests.
- Acceptance evidence tests.
- Implemented: PDF/CSV snapshot, checksum, access-control, and append-only artifact metadata tests.
- Email outbox retry tests.
- Email variable rendering tests.

### Phase 7: Primary Marketplace, Investment Orders, Funding, and Disbursement

Goal: implement end-to-end primary investment.

Tasks:

- Implement public marketplace preview with limited fields:
  - borrower.
  - amount.
  - interest.
  - period.
  - loan type.
  - status.
  - borrower country.
  - currency.
- Implement KYC-gated full loan detail view.
- Implement investment order creation:
  - Requires active account.
  - Requires fresh sensitive-action email code.
  - Requires terms acceptance.
  - Minimum investment 1,000 CHF/EUR default.
  - Swiss-borrower loans (2026-10-16, MKT-DEC-028): at most 20 investors per loan; a new investor's minimum is `min(remaining, max(minimum, ceil(remaining / places_left)))` with the share rounded up to whole currency units, a new investor is refused (409 `swiss_investor_limit`) when no place is left, and an existing investor keeps the minimum capped by the remaining capacity. Applied to orders, allocation, batches, Loan Originator subscriptions and quotes, and secondary purchases under the loan row lock.
  - Maximum investment equals remaining loan capacity.
  - Uses available sources whose remaining holding time covers the selected funding window.
  - Enforces pending order cap.
- Implement pending order lifecycle.
- Implement admin-entered/manual investment lifecycle for off-platform or legal-entity cases.
- Implement balance-backed committed allocation.
- Move/reserve eligible investor balance into loan funding escrow when a committed order is accepted.
- Implement first-come-first-served allocation:
  - balance allocation timestamp for balance orders.
  - bank value date for externally funded/manual cases.
  - deterministic tie-breaker.
- Implement surplus handling and admin alerts.
- Implement deterministic funding-deadline resolution from a per-loan minimum subscription, default 50% and immutable once the loan is published.
- At/above the threshold, close automatically at the subscribed amount; below it, cancel and restore reservations.
- For an automatic partial close, set the subscribed amount as final financeable principal, regenerate the repayment schedule from that principal with the same term, interest percentage, and percentage BANXUM fee, and require borrower repayment of that principal plus agreed interest. Refinancing original loan data is preserved.
- If resolution fails, unpublish into `funding_close_failed`, preserve reservations, create an urgent admin task, email operations, and retry the same deterministic outcome automatically; admins cannot cancel a qualified round instead.
- Implement investor notifications for partial funding and amount changes.
- Implement borrower success-fee accounting record:
  - Percentage fee, default 2% of funded principal (`borrower_success_fee_bps`), overridable within 0 to 10% together with the disbursement amount and a required explanation note.
  - Deducted from disbursement and booked as Garanta revenue at disbursement; no fee accrual at funding close (planned fee recorded as evidence only).
  - No effect on borrower repayment schedule.
- Implement borrower disbursement workflow and evidence upload:
  - Backend ledger/API finalization is implemented with the default funded-principal-minus-fee amount and a joint amount/fee override with required note. Transfer plus fee must exactly equal and fully clear the funded borrower payable; integer minor-unit accounting permits no residual tolerance. Successful finalization moves the loan from `funded` to servicing-ready `active`.
  - The disbursement action is available from the Loans table Manage dialog for funded loans and from the Finance ops card. The collection-account identifier defaults server-side from the configured currency collector when the client leaves it blank; uploaded bank-statement/evidence-file attachments remain to be built.
- Implement admin-created manual investments from lender database.
- Create investor holdings/claim records after loan closing.

Acceptance criteria:

- Investors cannot create investment orders without KYC, balance eligibility, sensitive email code, and terms acceptance.
- Orders do not over-allocate the loan.
- Funding close produces investor holdings and ledger postings.
- Borrower success fee is recorded for accounting but does not reduce scheduled principal.
- Accepted partial funding uses the accepted funded amount as final scheduled principal.
- Partial funding follows the disclosed per-loan threshold automatically and is notified.

Tests:

- Investment eligibility tests.
- Concurrent order/allocation tests.
- Pending cap tests.
- Overfund/surplus tests.
- Full and threshold-based partial funding close tests.
- Exact minor-unit threshold, deadline race, cancellation/refund, failed-resolution preservation, task/email alert, and retry tests.
- Borrower fee accounting tests.
- Manual investment tests.

### Phase 8: Loan Servicing, Repayments, Schedule Recalculation, and Distributions

Goal: support borrower repayments and investor distributions.

Tasks:

- Implement due-date monitoring.
- Set loan/installment late status at day 5 past due.
- Set default status at day 16 past due.
- Implement admin borrower payment event entry:
  - loan.
  - amount.
  - currency.
  - bank value date.
  - evidence upload.
  - notes.
- Require the fixed outstanding amount of the next due installment for regular installment declarations; the amount cannot be edited.
- If a regular installment is recorded more than one day before its due date, require explicit admin acknowledgment that it is a timely installment collecting the full contractual interest; otherwise direct the admin to repayment in advance.
- Route any other amount (except defaulted loans, which go through recovery) through the "Repayment in advance" declaration with a borrower repayment bank date.
- Apply the repayment-in-advance waterfall:
  - fees.
  - penalties.
  - all unpaid scheduled interest of installments due on or before the bank date.
  - exact ACT/365 accrued interest on outstanding principal from the latest interest-paid-through date up to, but excluding, the bank date; regular installments cover interest through their contractual due date, repayments in advance cover through their actual bank date, and a same-day second advance accrues zero new interest.
  - outstanding principal with the remainder.
- Keep penalties configurable and set to zero/inactive at launch.
- Show a preview/confirmation dialog with the allocation and both old and new schedules before writing (`POST /api/v1/servicing/admin/borrower-repayments/advance-preview/`).
- Implement partial, multi-installment, and full early repayments through the repayment-in-advance flow.
- Regenerate the future schedule as a new version after a repayment in advance: only future rows, original due dates preserved, first regenerated installment interest calculated ACT/365 from the bank date to its due date; mark the loan repaid on full payoff. Investor/admin full-loan views merge immutable historical repayment events with the latest outstanding schedule, while holding projections remain future-only.
- Reprice every open, unsold secondary-market listing after a repayment, recovery, or servicing-status change from the latest holding/loan state while preserving only the seller's `price_bps` par/discount selection. Notify a repayment recipient about automatic repricing only while their listing remains active.
- Credit investor distributions to investor balances.
- Generate payment notification emails.
- Allow admin to attach bank statement evidence for lender payments/distributions.
- Mark loan paid when all principal is paid.

Acceptance criteria:

- Payment application is deterministic, auditable, and reversible only through correction events.
- Early repayment changes future schedule according to the documented rule.
- Investor distribution amounts reconcile to holdings.
- Lenders receive notifications when distributions are credited.
- Default/late status changes happen automatically based on due dates.

Tests:

- Regular fixed-amount installment golden test.
- Repayment-in-advance partial-amount golden test.
- Repayment-in-advance multi-installment late-loan golden test.
- Repayment-in-advance interest waterfall and proration golden test.
- Repayment-in-advance full-payoff test.
- Investor distribution rounding tests.
- Late/default scheduler tests.

### Phase 9: Currency Exchange

Goal: implement investor-facing auxiliary FX settlement and admin-facing external FX settlement management.

Implemented backend foundation as of 2026-06-03:

- 2026-10-16: currency exchange is switched off by the `fx.enabled` platform setting (default off; superadmin switch in the admin console). Quote preview, quote and execute refuse with 409 `fx_disabled`; history, delta reports and external settlement of past exchanges keep working.
- Enabled launch pairs default to CHF/EUR and EUR/CHF, with settings-backed pair configuration for future pairs.
- No minimum exchange amount is enforced.
- Per-investor daily limit defaults to CHF 100,000 equivalent and is settings-backed.
- Executable quotes are fixed for 1 minute and store source amount, target gross/net amount, provider metadata, quote expiry, platform fee, prior-day reference rate, and sanity evidence.
- FX rate, provider reference rate, and persisted calculations use `Decimal`/integer minor units with 12 stored decimal places for rates and half-up rounding for minor-unit postings.
- Sanity checks reject nonpositive, malformed, stale, out-of-bounds, unsupported-pair, and +/-5% previous-day-average-deviating executable quote rates.
- Investor quote execution consumes source-currency balance lots FIFO, blocks penalty-mode investors, credits target-currency balance instantly, and preserves source-lot lineage.
- FX conversion does not reset balance ageing. The target FX-proceeds lot inherits the earliest investment and withdrawal deadlines from the consumed source lots.
- Ledger posting is balanced per currency through explicit FX clearing accounts. Source currency posts investor-liability debit / FX-clearing credit. Target currency posts FX-clearing debit / investor-liability credit plus FX-fee-revenue credit when fee is nonzero.
- FX fee revenue is posted separately from client-money flows.
- Admin FX delta report by date range shows unsettled source sold, gross target bought, target credited, fees, and net external settlement amounts by currency.
- Admin external settlement declaration records actual sold/bought currencies and amounts, booking/value dates, references, evidence reference, and notes for a selected internal FX pair/date range.
- External settlement declaration stores expected internal sold/bought/fee totals, infers the actual external execution rate, posts actual sold cash out and bought cash in against FX clearing, and leaves any residual surplus/deficit visible by currency.
- External settlement declaration creates immutable per-exchange links with a unique constraint on each exchange, preventing overlapping date ranges from double-settling the same internal FX exchange.
- Admin realized-settlement report by value-date range shows expected versus actual sold/bought amounts, fees, and residuals by currency.
- FX quote, exchange, and event records are append-only at the application and DB-trigger layers.
- FX external settlement records and settlement-exchange link records are append-only at the application and DB-trigger layers.
- The configured mock FX provider is local/test-only and fails closed outside local/test environments; staging and production deploy checks require Yahoo Finance provider configuration.
- The per-investor daily limit currently requires one side of the pair to be CHF. Additional non-CHF cross pairs require a CHF-equivalent bridge before enablement.

Remaining tasks:

- Implement real Yahoo Finance FX provider adapter once Garanta confirms the access method, endpoint, credentials if any, rate timestamp semantics, rate limits, and terms-of-use approval.
- Implement background display-rate polling:
  - skip display ticks with +/- 2% move from last accepted display tick.
  - optional inverse-rate check when provider supports both directions.
  - fallback-provider divergence check is future-ready but not required at launch.
- Implement user-facing FX quote/confirmation UI:
  - normal website balances and amounts display 2 decimals.
  - FX quote/confirmation view may show 4 decimals before confirmation.
  - Claude Design owns final investor-facing UX pass.
- Implement admin FX screens for delta queries, settlement declaration, and evidence review.
- Implement upload/attachment handling for FX settlement evidence files; the current backend stores generic evidence references.
- Finalize accountant-approved Bexio labels for realized FX residuals/gain/loss. The backend currently leaves residuals in FX clearing and reports them by currency without posting a final accounting gain/loss classification.
- Do not implement unhedged/exposure alerts at launch.

Acceptance criteria:

- Investors can exchange currencies only with eligible balances and valid quote acceptance.
- FX is presented and controlled as auxiliary settlement, not trading/speculation.
- Only CHF/EUR and EUR/CHF pairs are enabled at launch.
- No minimum amount applies, and the configured per-investor daily maximum conversion limit is enforced.
- Executed rate, quote, fee, source lots, and target lot are auditable.
- Admin can see end-of-day/net-period amount to settle externally.
- Already-settled exchanges are excluded from later FX delta reports and cannot be settled again through overlapping date ranges.
- Admin can declare the actual external FX execution and see realized residual surplus/deficit without changing investor balances.
- Bad provider data cannot silently create an exchange.

Tests:

- Implemented: quote expiry tests.
- Implemented: FX fee calculation tests.
- Implemented: FX pair/limit tests.
- Implemented: FX precision/rounding tests for backend-posted amounts.
- Implemented: sanity-check tests.
- Implemented: FX inherited-deadline tests.
- Implemented: FX ledger posting tests.
- Implemented: daily delta report tests.
- Implemented: overlapping external settlement prevention tests.
- Implemented: append-only guard tests.
- Implemented: external FX settlement declaration tests.
- Implemented: realized FX residual report tests.
- Implemented: Yahoo Finance adapter parsing tests and local live-smoke verification against the Yahoo chart endpoint.
- Remaining: Yahoo Finance legal terms/rate-limit review, weekend/holiday freshness policy, and display-rate polling tests.

### Phase 10: Secondary Market

Goal: implement claim resale and transfer.

Tasks:

- Implement investor holding selection for sale.
- Allow only full-holding listings. Do not allow partial sale, holding split, or partial transfer of a single holding.
- Allow each separate holding in the same project to be listed separately.
- Require positive current principal balance.
- Allow immediate listing after purchase/assignment for current/performing holdings; no minimum holding period.
- Implement sale price as a par-or-discount percentage of current principal balance (more than 0% and at most 100%; premium refused since 2026-10-16).
- Calculate accrued interest separately, daily, pro rata, through settlement date for current/performing holdings.
- Assign accrued interest up to settlement to seller and future interest after settlement to buyer.
- Calculate maker/taker fees on agreed transfer price excluding accrued interest. Rates since 2026-10-16: 2% maker/seller, none for the taker/buyer.
- Round maker/taker fees half-up to nearest cent/minor unit.
- Support configurable minimum maker/taker fee, defaulting to no minimum unless configured.
- Calculate seller net proceeds as transfer price plus accrued interest minus seller fee.
- Calculate buyer total cost as transfer price plus accrued interest plus buyer fee.
- Display current principal balance, sale price, discount/premium, accrued interest, seller fee, seller net proceeds, buyer fee, and buyer total cost.
- Show loan status clearly, including days past due, recovery/default status, last payment date, and public admin note where applicable.
- Allow automatic publication only for current/performing holdings after system checks.
- Route late, overdue, restructured, under-observation, default, recovery, legal-enforcement, payment-incident, or otherwise non-standard holdings into listing request state.
- Implement admin approval/rejection/removal for non-standard listings with approval date, approving admin, reason, and disclosure note in the audit log.
- Require additional buyer risk acknowledgement for approved non-standard listings.
- Implemented: require listing terms checkbox and fresh sensitive-action email code.
- Implement public/eligible listing visibility to all active lenders.
  - Use a buyer-facing projection that does not expose seller identity, seller proceeds, maker-side fee economics, seller document evidence, or internal admin decision fields.
- Implement buyer purchase:
  - Implemented: requires active financial-access account.
  - Implemented: requires sufficient eligible balance.
  - Implemented: requires secondary-market purchase terms checkbox.
  - Implemented: requires additional risk acknowledgement for approved non-standard listings.
  - Implemented: requires fresh sensitive-action email code through a shared platform-core accounts-auth facade.
  - Implemented: no admin approval for current/performing listings after automatic checks; non-standard listings require pre-publication admin approval.
- Settle immediately in-platform:
  - Implemented: recompute purchase-date accrued interest, buyer total, seller net, and maker/taker fees from the current holding and loan state before any ledger posting.
  - Implemented: debit buyer balance.
  - Implemented: charge taker fee.
  - Implemented: charge maker fee.
  - Implemented: allocate accrued interest to seller where applicable.
  - Implemented: credit seller proceeds.
  - Implemented: post platform fees.
  - Implemented: transfer holding/claim.
  - Implemented: accepted-document evidence can generate PDFs/CSVs on demand from portal/admin history.
  - Remaining: send buyer/seller emails.
- Support external cash path if operationally needed later, but default to balance-based settlement because v1 now keeps balances.

Acceptance criteria:

- Secondary-market listings transfer one full holding only.
- Current/performing listings can publish automatically after system checks.
- Non-standard listings are not visible until admin approval is audit logged.
- Buyer/seller displays reconcile current principal, transfer price, discount/premium, accrued interest, fees, seller net proceeds, and buyer total cost.
- Buyer and seller accepted-document artifacts can be generated on demand; legal terms/transaction-agreement PDFs are not emailed by default.
- Claim ownership changes atomically with ledger settlement.
- Seller proceeds become balance lots subject to the same 60-day holding rules.

Tests:

- Implemented: full-holding listing tests through the holding-level listing model and one-open-listing-per-holding guard.
- Implemented: discount/premium price calculation tests.
- Implemented: accrued-interest snapshot tests using ACT/365 for performing listings.
- Implemented: half-up maker/taker fee rounding tests.
- Implemented: non-standard listing approval/rejection and visibility tests.
- Implemented: listing terms evidence ownership/category/context/current-version tests.
- Implemented: listing API create/list/admin-approve tests.
- Implemented: buyer-facing browse response privacy/redaction tests.
- Implemented: append-only guard tests for secondary listing events.
- Implemented: buyer balance eligibility tests through successful settlement and eligible-lot consumption.
- Implemented: buyer non-standard risk acknowledgement tests.
- Implemented: maker/taker fee ledger posting tests.
- Implemented: claim transfer tests.
- Implemented: append-only guard tests for secondary purchase evidence.
- Remaining: direct negative partial-sale attempt tests when an API surface accepts transfer amount or splitting attempts; current service has no partial amount input and transfers the full holding only.
- Remaining: concurrent purchase tests.
- Remaining: document generation tests.
- Implemented: seller self-cancel lifecycle tests.

### Phase 11: Risk, Collections, Recoveries, Public Notes, and Default Resolution

Goal: implement post-default operations without overbuilding legal collections.

Tasks:

- Implement automatic late/default status transitions from servicing.
- Implemented: loan risk notes with internal/public visibility and generic evidence reference.
- Implemented: public note upload/authoring by admin.
- Implemented: optional bulk email with public notes (COMMS-DEC-005). Admin risk notes accept `email_affected_investors`; public note only, email only (internal visibility plus email) or both. Emails go to the loan's current lenders (active holdings) as `email.loan_risk_note_published`; internal/document note types cannot be emailed. The admin Manage loan view offers this as "Publish a loan note" for funded, active, late, defaulted, repaid and written-off loans.
- Implemented foundation: recovery event:
  - implemented: gross recovered amount.
  - implemented: externally deducted legal/recovery costs.
  - implemented: third-party recovery costs declared at recovery time as either externally deducted costs or costs deducted from received funds.
  - implemented: explicit Garanta recovery fee decision.
  - implemented: Garanta recovery fee percent, fee base, and fee amount where applied.
  - implemented: net amount received by Garanta.
  - implemented: net amount available for waterfall allocation.
  - implemented: currency.
  - implemented: bank value date.
  - implemented: universal payment-waterfall version stored as event metadata; priority is fixed to Garanta legal costs/recovery fee, penalty/default interest, contractual interest, then principal.
  - implemented: admin records outstanding penalty/default-interest and contractual-interest obligations; the server derives the applied category split and principal from current holdings. External/platform recovery costs are stored separately before lender-facing category allocation.
  - implemented: evidence reference. Full evidence-file upload UX remains deferred.
  - implemented: notes/observations.
- Deferred: automatically cut off and calculate normal contractual interest at the official default declaration date. Current recovery event accepts admin-declared contractual-interest recovery amounts.
- Deferred: automatically calculate default/penalty interest from the official default declaration date. Current recovery event accepts the admin-declared outstanding default-interest obligation and stores universal-waterfall metadata.
- Implemented: apply the universal non-overridable waterfall and derive the actual split server-side. Admin-entered category allocations and project-specific priority overrides are not supported.
- Implemented: allocate lender-facing recovery buckets pro rata to lender holdings by current principal balance at the recovery event time.
- Implemented: round lender recovery distribution lines half-up/largest-remainder to the currency minor unit. Rounding differences are stored and currently expected to be zero because the allocation primitive conserves each category exactly.
- Generate default/recovery report and affected-lender notification for each recovery payment.
- Implemented as an explicit admin-only final-resolution primitive: loss recognition requires a defaulted loan, written-off principal equal to remaining active holding principal, immutable per-investor loss lines, and holding closure. Garanta/legal/accounting still own the operational policy for when this endpoint may be used.
- Implemented: investors with current or historical holding access see all public loan notes on the investment page. The page shows the full title, message, and publish date in newest-first order. Email-only notes remain private to the email and notification record. A public note that is also emailed links from the notification bell to the holding's Loan notes section.
- Allow secondary-market listing requests for defaulted/non-standard loans only through the admin-approved listing workflow with disclosure and additional buyer acknowledgement.

Acceptance criteria:

- Admin can close a default loan with gross recovery, external costs, third-party recovery costs, recovery fee decision, net received, waterfall allocation, category split, evidence, and explanation.
- Implemented: recovery allocations are deterministic, universally ordered, pro-rata by current principal balance for lender-facing buckets, rounded, and auditable.
- Default/recovery reports show gross-to-net recovery, recovery costs, Garanta recovery fee, waterfall category split, lender allocation, and rounding differences.
- Affected lenders receive recovery distribution notifications.
- Investors see loan status, days past due, and public notes.
- Implemented foundation: final default loss recognition closes remaining active holdings and records immutable per-investor loss lines. Advisor-approved report/PDF/CSV wording and the policy for when an admin may trigger final recognition remain required before production use.

Tests:

- Late/default transition tests.
- Implemented: recovery allocation tests.
- Implemented foundation: recovery waterfall configuration/version tests for stored metadata and category validation.
- Deferred: default/penalty interest accrual cutoff tests pending automated interest calculation.
- Implemented: Garanta recovery fee application tests.
- Implemented: third-party recovery cost declaration tests.
- Implemented: defaulted-loan final loss-recognition tests cover status gating, exact principal conservation, holding closure, immutable per-investor loss lines, idempotency, API response, and append-only DB guards.
- Implemented: public note visibility tests.
- Defaulted/non-standard secondary-market listing approval, disclosure, and acknowledgement tests.

### Phase 12: Accounting, Tax, Reporting, and Exports

Goal: provide launch reporting and exportability for admin, accounting, tax, and regulatory needs.

Tasks:

- Implement report request system:
  - implemented: admin-only on-demand report generation API.
  - implemented: full/unredacted export gate requiring active superadmin.
  - implemented: restricted KYC/audit/tax/account-statement report gate requiring active superadmin.
  - implemented: custom inclusive date ranges.
  - implemented: daily, weekly, monthly, quarterly, yearly, and calendar-year presets.
  - implemented: CSV output with manifest/checksum metadata and formula-injection neutralization.
  - implemented: deterministic backend PDF output returned as base64.
  - implemented: deterministic ZIP evidence packages containing CSV, PDF, and manifest.
  - implemented: immutable report-run and report-event evidence with audit/domain events.
- Implement accounting exports:
  - implemented foundation: configurable monthly Bexio transaction-line export through `bexio_accounting_export`.
  - implemented foundation: mapping-driven Bexio account/tax placeholders with `configured`/`unmapped` row markers.
  - implemented foundation: transaction-level source ledger rows through `operational_subledger`.
  - implemented foundation: cash movements, fees, borrower success fees, secondary-market fees, FX fees, withdrawals/refunds, loan disbursements, repayments/distributions, recovery distributions, Garanta out/in-capable bank operations, and correction/reversal lineage as ledger-derived source rows.
  - implemented foundation: Garanta accrued revenue/commission period report.
  - implemented foundation: bank operation declarations.
  - implemented foundation: ledger-bank reconciliation snapshots by currency.
  - implemented foundation: FX activity and external settlement/residual rows.
  - implemented foundation: recovery/default-resolution rows.
  - implemented foundation: currency-specific ledger filtering for source-ledger reports.
  - implemented foundation: trial balance as cumulative balances as of report `end_date`, with per-currency control-total rows.
  - deferred: accountant-approved Bexio chart/tax/import layout and summarized Bexio rows.
- Implement CHF base reporting where required, while keeping currency-specific ledgers.
- Implemented foundation: keep currency-specific ledgers and source exports; CHF revaluation remains with the accountant.
- Implemented foundation: export stored tax metadata and configurable Bexio mapping fields; do not hardcode VAT/reverse-charge logic.
- Implement annual tax information statements:
  - implemented foundation: `annual_tax_information` report for lender, borrower, and Garanta internal participant types.
  - implemented foundation: `participant_account_statement` report for ledger-derived participant account statements.
  - implemented foundation: year/calendar-year presets and custom periods.
  - implemented foundation: participant-specific income/cost summary rows.
  - implemented foundation: information-only principal and balance movement sections.
  - implemented foundation: informational-only disclaimer, not tax advice.
  - implemented foundation: regenerated on demand from immutable ledger/source rows.
  - deferred: final tax statement labels, examples, CHF-equivalent rules, and advisor-approved wording.
- Implement operational reports:
  - implemented foundation: deposits and reconciliation through bank-operation, subledger, balance, and reconciliation reports.
  - implemented foundation: bank operation declarations.
  - implemented foundation: ledger-bank reconciliation by currency.
  - implemented foundation: Garanta accrued revenue by arbitrary period.
  - implemented foundation: withdrawals due/requested/finalized/cancelled.
  - implemented foundation: ageing balances and action buckets.
  - implemented foundation: FX activity, internal exchanges, external settlement, and residual rows.
  - implemented foundation: pending orders and loan funding through `loan_funding`.
  - implemented foundation: repayment due/late/default threshold report through `repayment_status`.
  - implemented foundation: investor exposure by impaired loan through `default_exposure`.
  - implemented foundation: action log through `audit_log`.
  - implemented foundation: recovery/default-resolution report.
  - implemented foundation: failed emails/background delivery through `failed_outbox`.
  - implemented foundation: KYC statuses stored locally through `kyc_status`.
- Implemented: redacted and full export variants for all report definitions.
- Implemented: report definition versioning stored on each report run.

Acceptance criteria:

- Admins can generate all launch reports as PDF and CSV.
- Evidence ZIPs include a manifest.
- Reports are reproducible from stored source data.
- Full/unredacted exports are audit logged.

Tests:

- Accounting export golden tests.
- Tax statement golden tests.
- Redaction tests.
- ZIP manifest tests.
- Report reproducibility tests.

### Phase 13: Investor Portal Completion

Goal: assemble the investor user experience across all financial features.

Tasks:

- Dashboard:
  - balances by currency.
  - ageing warnings.
  - portfolio summary.
  - pending actions.
  - recent activity.
- Deposits:
  - collection account instructions by currency.
  - payment reference.
  - reminders about the 60-day holding limit and loan-specific eligibility.
- Withdrawals:
  - bank details.
  - available balance.
  - forced-withdrawal warning.
  - status history.
- Marketplace:
  - public preview.
  - gated full details.
  - invest flow.
- Portfolio:
  - holdings.
  - exposure metrics by borrower, loan, country, sector, rating, collateral type, maturity, and defaulted loan where available.
  - repayment history.
  - default/late disclosure.
  - documents.
- Secondary market:
  - create listing.
  - browse listings.
  - buy listing.
- FX:
  - quote preview.
  - countdown.
  - execute exchange.
  - history.
- Documents:
  - generated documents.
  - annual tax information statements.
  - account statements.
- Settings:
  - profile.
  - bank accounts.
  - marketing consent.
  - phone verification status.
  - account closure request instructions.

Acceptance criteria:

- The investor can complete the full lifecycle without admin help, except for manual bank-side operations.
- All financial actions show clear balances, deadlines, fees, and required confirmations.
- Text does not imply Garanta can extend the 60-day deadline.

Tests:

- Playwright end-to-end investor lifecycle.
- Responsive UI checks.
- Access-control checks for documents and loan data.

### Phase 14: Admin Operations Portal Completion

Goal: make daily operations executable through the admin portal.

Tasks:

- Daily dashboard:
  - deposits to reconcile.
  - withdrawals due.
  - forced withdrawals due.
  - ageing balances by day bucket.
  - FX settlement delta.
  - funding loans.
  - late/default loans.
  - due repayments.
  - failed emails.
  - KYC/admin tasks.
- Implemented foundation: admin-only daily operations dashboard API at
  `/api/v1/admin-ops/dashboard/`.
- Implemented foundation: dashboard summary counters and short queues for:
  admin tasks, KYC review cases, pending/unmatched bank operations, requested
  withdrawals, forced withdrawals, balance-ageing actions, funding loans,
  repayment-due loans, late/default/recovery risk loans, secondary-market
  listing approvals, unsettled FX settlement deltas, failed email outbox
  messages, and reconciliation breaks.
- Implemented foundation: reconciliation-break queue surfaces all snapshot
  integrity signals, including non-zero reconciliation differences,
  account-sign anomalies, and investor balance lot-vs-liability integrity
  breaks.
- Implemented foundation: admins can sync reconciliation-break snapshots into
  idempotent `payment_reconciliation` admin tasks through
  `/api/v1/admin-ops/reconciliation-break-tasks/sync/`. The sync skips clean
  snapshots, creates one task per anomalous snapshot, returns existing tasks on
  rerun instead of duplicating them, and records audit/domain evidence. The
  admin dashboard exposes a first-version `Create tasks` action on the
  reconciliation-breaks queue.
- Audit disposition: concurrent reconciliation-break task sync is addressed,
  not deferred. `payment_reconciliation` tasks for `ReconciliationSnapshot`
  records now have a database uniqueness backstop on snapshot identity, and the
  sync loop catches an `IntegrityError` from a competing sync and reuses the
  already-created task.
- Implemented foundation: currency-level operational buckets for available
  balances, investable/withdraw-only/overdue lots, frozen/penalty-mode lots,
  pending withdrawals, forced withdrawals, pending bank operations, and
  unsettled FX sold/bought/fee amounts.
- Implemented foundation: dashboard uses existing authoritative source tables
  and runtime app lookups to preserve module-boundary independence.
- Deferred: final admin-console dashboard UI, detailed drill-through screens,
  saved views, operational SLA widgets, and per-queue bulk actions.
- Deferred: DB-side dashboard aggregations, caching, and polling/range limits
  for high-frequency admin dashboard refreshes. Launch traffic and data volume
  are expected to be small enough for correctness-first Python aggregation.
- Deferred: finer admin/compliance-role governance for KYC/AML dashboard queue
  visibility. Launch roles remain `admin` and `superadmin`; any active admin
  can see KYC review queue summaries until a dedicated compliance role is
  introduced.
- User operations:
  - investor search.
  - legal-entity lender management.
  - restrictions/closure/anonymization.
  - balance view.
  - documents.
  - audit.
- Borrower and loan operations:
  - create borrower.
  - upload documents.
  - create loan.
  - publish/unpublish where allowed.
  - lower amount after commitments with custom message.
  - add public note.
- Cash operations:
  - reconcile deposits.
  - mark withdrawals finalized.
  - process refunds.
  - attach evidence.
- Servicing:
  - enter borrower payments.
  - review warnings.
  - apply payment.
  - attach bank statement.
- Secondary market oversight:
  - listing search.
  - settlement view.
  - fee reports.
- FX operations:
  - quote sanity alerts.
  - daily delta report.
  - settlement evidence.
- Reporting:
  - generate PDF/CSV/ZIP exports.
  - audit full exports.
- Audit:
  - search action log.
  - filter by actor, object, date, operation.

Acceptance criteria:

- All documented v1 daily operations are possible in the admin portal.
- Admins do not need database access for ordinary operations.
- Every admin operation writes audit events.

Tests:

- Admin Playwright flows.
- Permission tests.
- Audit completeness tests.
- Operational report tests.

### Phase 15: Security, Privacy, Hardening, and Data Lifecycle

Goal: make v1 production-ready under good internal controls.

Tasks:

- Implement strict server-side authorization checks.
- Add rate limits for auth, magic links, email codes, phone verification, and public endpoints.
- Add CSRF/session protections appropriate to the chosen auth model.
- Add secure cookie and transport settings.
- Add upload size/type restrictions.
- Add malware-scan enforcement.
- Add PII masking in logs.
- Add production data access logging for tech/admin access.
- Implement account closure:
  - allowed only for clean/empty accounts.
  - retain required documents and financial/audit records.
  - restrict login after closure.
- Implement anonymization workflow:
  - available as an admin checkbox at account closure time.
  - reversible pseudonymization/encryption, not irreversible deletion.
  - encrypt/pseudonymize name, email, and structured KYC/KYB/AML fields that directly identify the user.
  - preserve financial records, documents, KYC/KYB/AML evidence, ledger/audit/legal/tax records, and operational references intact.
  - use asymmetric encryption: public key available to the app through env/config/db; private decryption key kept offline outside the application.
  - audit closure, pseudonymization, and any later offline-key restoration/decryption event.
- Implement production-to-staging anonymization process.
- Implement backup jobs:
  - daily backups at 02:30 Europe/Zurich local time.
  - encrypted private S3 backup bucket in AWS Zurich.
  - 62-day lifecycle retention.
  - manual restore procedure.
  - quarterly restore drill and pre-money-movement restore drill.
- Implement tech-team email alerts for critical failures:
  - failed background jobs.
  - FX sanity failures.
  - repeated email failures.
  - provider webhook failures.
  - suspicious auth/rate-limit activity.
  - ledger imbalance detection.
- Implement a ledger integrity checker job.

Acceptance criteria:

- Security-sensitive behavior is tested.
- Backups can be restored in a test environment.
- Staging cannot send real emails/SMS or call production provider endpoints.
- Ledger imbalance alerts are impossible to ignore.

Tests:

- Authorization test matrix.
- Rate-limit tests.
- Upload security tests.
- Anonymization tests.
- Backup restore drill.
- Ledger integrity tests.

### Phase 16: Deployment, UAT, Migration, and Go-Live

Goal: move from built software to controlled production launch.

Tasks:

- Deploy staging.
- Configure provider sandboxes.
- Load sample data and run full UAT scripts.
- Deploy production infrastructure.
- Configure production secrets.
- Configure domains and TLS.
- Configure AWS Zurich EC2 host, EBS encryption, Docker Compose runtime, ECR image pull, private S3 buckets, and backup bucket lifecycle.
- Configure SendGrid sender domain.
- Configure Twilio production.
- Configure Didit production.
- Configure Yahoo Finance FX access.
- Configure bank collection accounts.
- Configure backup schedules.
- Configure alert recipients.
- Load final legal templates.
- Create superadmin env credentials.
- Create initial admin users.
- Run pre-launch data migration/seed:
  - currencies.
  - platform settings.
  - collection accounts.
  - templates.
  - fees.
  - reminder schedules.
- Run final acceptance scenarios.
- Freeze launch configuration.
- Launch first controlled loan with limited operational monitoring.

Acceptance criteria:

- Staging UAT passes all critical scenarios.
- Production smoke tests pass.
- Legal/provider/banking/accounting TODOs needed for real money are closed.
- Rollback and restore procedures are documented and tested.
- Admins can operate first loan without developer intervention.

Tests:

- Production smoke test.
- Provider sandbox/prod connectivity tests.
- End-to-end first-loan dry run.
- Backup restore drill.
- Report export validation.

### Phase 17: U33 Redesign and Reconciliation Decisions

Goal: apply the approved U33 design ("Banxum unified U33", 3 Nov 2026) to the public site and the investor area, and implement the 39 reconciliation decisions in `plan/22_u33_redesign_decisions.md` (U33-DEC-01 to U33-DEC-39). The admin console keeps its own style; it changes only where a decision needs new admin data.

Rules for every step:

- U33 is the reference for look, texts and behaviour, except where a U33 decision says otherwise. The prototype's technical structure is not copied; the design's final CSS and DOM structure are ported into the React app and wired to real API data.
- New UI strings go through the shared message catalog from the first step (English now, de-CH in 17.8), so the redesign does not have to be touched again for localization.
- No screen shows a rule that the backend does not apply yet. Until a backend step is done, the screen shows the current platform rule with U33 styling, and the TODO is tracked in `docs/claude-design/TODO.md`.
- Financial changes follow the normal rules: services, append-only ledger, migrations with audit, focused tests, regenerated OpenAPI/client.

#### 17.0 Decisions registered (done 2026-11-09)

The register is `plan/22_u33_redesign_decisions.md`. Superseded decisions in the module plans carry an "Updated 2026-11-08" note.

#### 17.1 Design implementation without conflicts (frontend; S1-S6 done 2026-11-09, clean-up open)

Straight design work with today's data and flows. The decisions that keep the platform rule are applied in the texts now: U33-DEC-02 (repayments to the Banxum balance), U33-DEC-05 (Verified / Pending verification labels, no 48-hour block), U33-DEC-12 (no universal "0 fees"), U33-DEC-14 (two unchecked acceptances), U33-DEC-15 (no "Banxum invests in every opportunity" claim), U33-DEC-16 (no ratings shown to investors), U33-DEC-26 (verified data read-only, "Contact support to change"), U33-DEC-28 (closure by request to support), U33-DEC-30 (marketing switch "News from Banxum"), U33-DEC-33 (FX stays hidden), U33-DEC-34 (operator line in the footer), U33-DEC-35 (no unconfirmed promises: withdrawals "1-3 business days", no "shortly", factual "Valuation report"), U33-DEC-38 (wording "Every loan is secured by collateral or guarantees", no "Your investment is protected"), U33-DEC-39 (current extra public pages stay reachable until the individual decision).

| Slice | Scope |
| --- | --- |
| S1 Foundation | Port the U33 investor CSS (desktop layers + responsive mobile layer) as a scoped stylesheet with local fonts and icons; Light/Dark appearance with a saved preference; the shell (sidebar groups Invest / Wallet / Account, header with available balances, investor menu, notifications dropdown, mobile header and menu); message catalog. |
| S2 Investing | Overview; Investment opportunities (cards/list, filters, sort, past opportunities); opportunity page (summary, security, funding, amount); Review & sign; reservation confirmation; payment schedule. |
| S3 Portfolio | My investments (in funding, current, history); investment detail and documents; Resale market (list, offer, sell dialog with current backend limits); Smart Invest screens with today's criteria minus ratings. |
| S4 Wallet | Account, Add funds, Withdraw, balance details; Transactions; Reports (today's statement and tax outputs); Documents; Notifications. |
| S5 Account | Profile & Settings (personal data read-only, bank accounts, PIN, notifications, appearance); Help and "Help with this step"; sign-in, registration and verification screens in U33 style on today's flow (magic link + PIN until 17.3). |
| S6 Public site | U33 Home (opportunities from live data, calculator, how it works, security, questions), About, project pages (live, anonymous fields), For borrowers, For loan originators, Contact (existing email forms with the U33 field sets), legal page layout with the real legal texts; existing extra pages kept per U33-DEC-39. |

Acceptance: desktop 1440 and phone 390 screenshots match U33 for each slice; Light and Dark; existing frontend tests updated; preview fixtures cover the new screens.

Status 2026-11-09: S1-S6 are merged on branch `u33-redesign`. Every investor screen, the sign-in, registration and verification screens and the main public pages use U33 (generated stylesheets `frontend/src/portal/u33/u33.css` and `frontend/src/site/u33/public.css`); the frontend gates pass (tsc, eslint, vitest 52 files / 340 tests) and the backend suite passes. Differences from the design that wait for a decision or for Phase 17.2+ are listed in `docs/claude-design/TODO.md` (entries dated 2026-11-09). Fidelity pass (2026-11-09, after the GPT audit fixes): the texts and states of every U33 screen follow the design except the differences listed in `docs/claude-design/TODO.md` ("U33 Fidelity Pass"); new: Export on My investments, the Smart Invest "View matches" dialog, the Loan originators page, the design date format; the APIs give the resale list borrower name and country, the loan previews borrower country, repayment type, security description and publication date, and the public originators volume per currency and late claims. Open clean-up (S7, done 2026-11-19 in audit step 4): the currency exchange screen (FX is off, U33-DEC-33) still uses the old skin inside `LegacyBody`; when FX is redesigned or removed, delete `LegacyBody`, regenerate `u33.css` without the legacy guard, remove `UserSkin`, `banxumSkin.css` and `skin/*.css`, and keep in `styles.css` only what the admin console uses. After S7 (audit G-07, 2026-11-10): load the public, investor and admin route groups lazily with one CSS entry per group; details in `docs/claude-design/TODO.md` ("Bundle Size, Lazy Routes And CSS Per Area").

#### 17.2 Rule changes with small backend work

| Item | Work | Depends on / open |
| --- | --- | --- |
| U33-DEC-03 | Return after 56 days: setting, reminders 10 and 3 days before, return confirmation, reservation window to the new last day; data migration of the old defaults. | Day counting, start time and non-business days to confirm. |
| U33-DEC-04 | Remove penalty mode and the daily penalty; require a verified IBAN before the first investment; block removal of the last return IBAN while money must be returned; failed-return state and team task. | Operational/legal validation of the failed-return procedure. |
| U33-DEC-05 | Default return account per currency; Verified / Pending states in the API; manual check of unclear deposits before availability. | - |
| U33-DEC-06, -07 | Principal price 0-102%; fee = min(2% x principal price, 2% x outstanding principal); accrued interest outside the fee base; reconcile open listings (refresh/reconfirm). | Handling of open listings to confirm. |
| U33-DEC-09 | Status thresholds Due 0-14 / Late 15 / Default 60 as settings with per-loan override; termination as a separate admin event; notifications, reports and resale follow. | Day boundaries (Europe/Zurich). |
| U33-DEC-12 | No investor recovery fee: remove or lock the recovery fee for investor distributions; keep documented external costs; show gross / costs / net. | Contract wording for recovery costs. |
| U33-DEC-16 | Remove ratings from investor and public payloads, filters, reports and documents; migrate Smart-Invest rules (drop rating criteria). | - |
| U33-DEC-19 | Remove batch placement; Pause/Resume that keeps preferences; criteria: security types, max LTV, repayment, country, originator (no purpose/refinancing); optional usual amount; separate app/email channels. | Security types after U33-DEC-21; repayment groups after U33-DEC-11. |
| U33-DEC-23 | Borrower city and employees (with period); originator founding year, city, sector; admin forms. | - |
| U33-DEC-28, -35 | Closure request endpoint and Help message endpoint (email to support, receipt confirmation, error/retry, page context). | Support address (U33-DEC-36). |
| U33-DEC-30 | Notification preferences: service emails fixed, marketing switch, Smart-Invest app/email channels. | Legal classification of messages. |
| U33-DEC-38 | Publication guard: no new loan without collateral or guarantee; "unsecured exception" closed for new loans. | Proof-of-security checks with legal. |

Status 2026-11-09 (branch `u33-17-2`): the items without open questions are done.

- U33-DEC-16: no risk rating in investor or public payloads, filters, exposure, documents or Smart Invest; saved rating criteria removed by a data migration (an active rule left without a criterion is deactivated). The admin console still records a rating on new loans, which the decision allows.
- U33-DEC-23: borrower city and dated head count, originator founding year, city and sector; admin forms; shown on the cards, the opportunity page, the credit file and the Loan originators pages. The public projects API stays anonymous.
- U33-DEC-05: one default return account per currency (first verified account, changeable with the email code and the PIN, forced returns go there); `verification_status` and `is_default_return` in the API; a deposit's source IBAN becomes a return account only after the admin's hand check that the account is in the investor's name.
- U33-DEC-19 part 1: batch placement removed; Pause/Resume that keeps the preferences; maximum LTV, borrower country and the optional usual amount (prepares the amount, never raised to the minimum); purpose and loan-kind criteria removed by a data migration. Still open: repayment groups (after U33-DEC-11), security groups (after U33-DEC-21), app/email channels (U33-DEC-30).

Status 2026-11-10 (branch `u33-17-2`): the other items without open questions are done; the items with questions are in 17.10.

- U33-DEC-04 part: the 1% daily penalty and penalty mode are removed; after the 60-day limit money stays on the balance as "due back", withdraw-only, with no charge and no freeze (a data migration moves lots out of penalty mode; earlier penalties stay in the history). Every investment (primary order, claim purchase, resale purchase) needs a verified bank account in its currency. Open (17.10): the failed-return procedure.
- U33-DEC-06/07: listing price 0-102% of the outstanding principal; seller fee = min(2% x price, 2% x outstanding principal), no minimum, no fee on accrued interest; open listings reconciled by a data migration (all were at par or a discount, so the fee did not change).
- U33-DEC-09: Due for the first 14 days, Late from day 15, Default from day 60, as platform settings with a per-loan contract override (admin, with a reason); contract termination is a separate admin event shown to investors. Existing contracts keep Late from day 5 and Default from day 16 as their contract days (migration loans 0025, audit G-01); Loan Originator claim offers use the loan's Late day (audit G-02). **Changed 2026-11-13 (C01):** every record, demo records included, uses Late 15 / Default 60; the days set by 0025 are cleared in 17.11. Owner action: the investment terms template must state the new days before the first new loan is published.
- U33-DEC-12: no Banxum recovery fee (refused; loan fee rates set to 0 by a migration); recoveries show gross, external costs, any fee recorded before the change, net and the investor's share.
- U33-DEC-28/35: Help messages (SUP-YYYY-NNNN) and closure requests (CLS-YYYY-NNNN) are stored, emailed to the support mailbox with the investor as Reply-To and confirmed to the investor; a closure request opens an admin review task and does not close the account. Open (17.10): support hours and answer times, final support address.
- U33-DEC-30: Smart Invest in-app and email switches per rule; service emails stay fixed; "News from Banxum" is the only marketing switch.
- U33-DEC-38: new direct and Loan Originator loans cannot be created, edited or published as unsecured; published loans keep their type. Open (17.10): the proof-of-security checks.
- U33-DEC-19: security groups done with U33-DEC-21 (a rule matches any security of a loan); repayment groups wait for U33-DEC-11 (17.10).

#### 17.3 Authentication and security (U33-DEC-01, -25, part of -29)

- Password login with mandatory second factor (TOTP app or SMS, enrolled and verified); recovery flows as in U33-DEC-01; no magic link or passkeys.
- PIN-only confirmation of operations with a server authorization bound to operation, amount and destination, single-use and expiring; reconfirmation on change.
- Sessions list, remote sign-out, sign-in history, new-device and security-change alerts.
- Migration of existing accounts to password + second factor + PIN; assisted recovery procedure for support.
- Security review before release.
- Open: operational procedure, SMS provider, migration plan, history retention.

Status 2026-11-10: U33-DEC-25 is done: device sessions and sign-in events (device and browser, country from a trusted proxy header when configured, method, result, IP only as a keyed hash), the investor's signed-in devices with "Sign out" and "Sign out on all other devices", the sign-in history (last 50, retention setting, default 365 days, daily clean-up job) and a security email for a sign-in from a new device (a device is a browser with its own random, HTTP-only `banxum_device` cookie, stored only as a keyed hash; sign-ins from before the cookie count by browser label; audit G-03). Owner action: list this security cookie in the privacy page's cookie list. U33-DEC-01 (password + second factor, PIN-only confirmation, migration) waits for answers (17.10). Answered 2026-11-13: the work continues in 17.14 (Q05-Q06).

#### 17.4 Loan data and opportunity features

| Item | Work |
| --- | --- |
| U33-DEC-21 | Several securities per loan with structured fields; reconciled taxonomy; LTV and prior-ranking debt kept separate; migration without invented data. |
| U33-DEC-20 | Credit file: structured financial statements (years, sub-items, four calculated ratios, debts), template texts and media, checks & updates, document library with metadata; admin editors; seven-chapter investor view. |
| U33-DEC-22 | Recovery stages, events and termination in the admin; stage presentation for investors; next step only when known. |
| U33-DEC-24 | Show investor/originator interest and penalty-interest percentages, refinancing old/new terms and the effect on the first receipt. Open: first installment owned by the originator. |
| U33-DEC-17 | Coming soon state with planned opening date, opening alert by email, no reservation before opening, no duplicate with Smart-Invest alerts. |
| U33-DEC-18 | Save for later with optional amount; alerts 7, 3 and 1 day before closing (app and email). Open: de-duplication and rescheduling details. |
| U33-DEC-15 | Optional Banxum co-investment record (entity, amount, status, operation reference) shown only when real. Open: contractual terms. |

Status 2026-11-10: done except U33-DEC-15 and the open points listed in 17.10.

- U33-DEC-17: a direct loan can be announced as "Coming soon" with a planned opening date (admin) and withdrawn; investors see it in the opportunities (card, list tag, counter) and on its page, can ask for an opening email ("Tell me when it opens") and cancel it; no amount can be reserved before opening; the opening email is sent when the loan is published, and a Smart Invest match email is not sent again for the same loan. The public site shows the planned date.
- U33-DEC-18: "Save for later" with an optional amount (never a reservation); the saved list on the Overview; reminders 7, 3 and 1 day before closing by a daily job (in-app and email), only for milestones after the saving day, one per milestone and deadline, only the latest after a missed run, stopped when the investor removes the loan or it closes, rescheduled when the deadline changes.
- U33-DEC-22: recovery stages recorded by the admin (done or next, title, date, note for investors; one next step at a time; removal with a reason, kept for audit); shown to investors with the current stage and the next milestone only when one is recorded.
- U33-DEC-21: several securities per loan with structured fields (type, holder, rank, status, value, valuation date and source, appraiser, prior-ranking debt, insurance, guarantee scope and limit, documents); the first security mirrors the loan's collateral fields; removal only in drafts, "released" after publication; guarantees have no asset value; the migration copies the recorded collateral without inventing data; filters and Smart Invest use every security that is not released.
- U33-DEC-20: structured credit file: financial years (P&L and balance sheet with checks that the details add up), existing debt facilities, document metadata (category, date, period, issuer, version, status), credit checks and monitoring; admin editors; the investor view always has seven chapters, with the design's four ratios and their formulas; each check has the design's chip (Received or Reviewed), and "Reporting over the loan term" shows the reporting plan the admin recorded (the design's standard plan is offered as a start), marked as proposed (with the note that it is still to be agreed) or agreed.
- U33-DEC-24 display part: the investor and originator shares of the interest and the penalty interest on the credit file and before the investment confirmation. Open (17.10): the first installment owned by the originator.
- Admin follow-ups (2026-11-10, `docs/admin-console/TODO.md`): a loan history (loan events and loan audit entries with reasons and authors); loan list markers (Coming soon with waiting alerts, contract days, termination, security types); superadmin "Late and default days" (U33-DEC-09); security documents and order; recovery stage removals with authors; credit file figures in currency units with live checks, the previous year, facility documents and order; closure tasks linked to the investor's account access and Help messages.

#### 17.5 Interest and schedules (U33-DEC-10, -11)

Status 2026-11-10: waits for answers (17.10). Answered 2026-11-13: the work continues in 17.15 (Q07-Q09).

- Actual/365 Fixed accrual engine for new loans, broken periods, early/late repayments and assignments; existing and imported contracts keep their convention.
- Frequencies monthly/quarterly/half-yearly/annual, interest-only or principal+interest, payment at maturity, initial interest-only phases, custom schedules (editor and import validation).
- Calculator, projections, schedules, contracts, resale accrued interest and Smart-Invest repayment filter use the same engine.
- Open: contractual start date, boundary days, rounding and allocation between investors, penalty rules per contract.

#### 17.6 Contracts (U33-DEC-13, -14)

Status 2026-11-10: waits for answers (17.10). Answered 2026-11-13: the work continues in 17.16 (Q10-Q11).


- QES (ZertES) assignment declaration per investment at successful closing, signed by Garanta's authorized representative, stored in Documents; never "signed" before success. Provider selection, templates, archiving and error handling.
- Acceptance set validated by legal; resale agreements per side.
- Open: contractual/signature chain including resale.

#### 17.7 Compliance and limits (U33-DEC-27, -08)

Status 2026-11-10: waits for answers (17.10). Answered 2026-11-13: the work continues in 17.13 (Q03, three creditor regimes replace the CHF 500,000 cap below) and 17.17 (Q12-Q13).


- Self-declarations (beneficial owner, source of funds, PEP, expected yearly volume) in onboarding and profile; admin record and review; per-investor re-verification date and notifications (manual handling allowed).
- Swiss-borrower cap: total loans strictly below CHF 500,000 per Swiss borrower; remove the 20-investor rule and the raised minimum; checks in admin, investing and resale. Blocked until the basis of the total, timing, CHF conversion and concurrency control are confirmed with legal.

#### 17.8 Localization and formats (U33-DEC-31, -32)

- de-CH for the investor platform, DE/FR for the public site (U33 texts as the start), backend emails and notifications, language variants for admin-managed content, language saved in the account.
- Number format European (default) / Swiss with a saved preference, applied to interface, input parsing, emails and new personal reports; Europe/Zurich only.
- Open: legal translations of contracts.

Status 2026-11-10: U33-DEC-32 is done (number format saved in the account and used in the interface, emails, notifications and new personal statements). U33-DEC-31 is done for the investor interface: language saved in the account, English or Deutsch in the investor area, German texts from the design plus drafted texts for the rest, German dates (details in plan/22). Waiting for answers (17.10): review of the drafted German texts, German emails/notifications/server messages, public site DE/FR, language variants of admin-managed content. Answered 2026-11-13: the work continues in 17.18 (Q19).

#### 17.9 Owner inputs and later design

- U33-DEC-29: designs for the seven missing states/screens.
- U33-DEC-39: individual decision for Projects/history, Statistics, How it works, Help/FAQ, Guides, legal pages, newsletter, cookies.
- U33-DEC-36: final contact addresses and domain.
- U33-DEC-37: licence check of fonts, Nioicon and images.
- U33-DEC-35: confirmation of withdrawal and repayment times and support hours.

Answered 2026-11-13 (Q20-Q24): the work continues in 17.11 and 17.18; operations still confirm capacity, addresses and the licence.

#### 17.10 Answers received (2026-11-13) and the next slices

The owner answered every question on 2026-11-13 ("Banxum - răspunsuri finale pentru implementarea U33", revision 1). The rules are in `plan/22_u33_redesign_decisions.md`, section "Final Answers Of 2026-11-13", with the changed rules listed first. The table at the end of this step is the questionnaire of 2026-11-10, kept for history.

Changed rules that touch built work (signalled to the owner on 2026-11-13):

- C01 (U33-DEC-09): every record uses Late 15 / Default 60. The contract days that migration `loans` 0025 (audit G-01) set to 5/16 must be cleared by a new migration with a loan event.
- C05 (U33-DEC-18): saved opportunities come first, then "Closing soonest". C06 (U33-DEC-21): the main security is chosen explicitly and the LTV uses the sum of the distinct relevant assets.
- Q03 (U33-DEC-08): the 20-investor rule is replaced by three creditor regimes; a dynamic minimum to the success threshold stays where a limit applies.
- Q07, Q09, Q10: new interest and penalty rules, the originator price with accrued interest and rights at settlement, and the QES as a condition of settlement.

**Superseded on 2026-11-17 by Phase 18**, which applies round 2 of 2026-11-16 and Vlad's decisions; the table below is kept for history. Before building the money, interest and contract slices, the follow-up questions of 2026-11-13 needed answers (file `tmp/banxum-u33-follow-up-questions-2026-11-13.md`, also in the claude.ai project). Items delegated to Vlad are proposed there for his confirmation.

| Slice | Scope | Waits for |
| --- | --- | --- |
| 17.11 Rule and display updates | C01 migration (clear 5/16 days set by 0025); C05 saved-first order; C06 explicit main security and cumulative LTV; C07 "n/a" for missing data or a non-positive denominator; C09 number format in all new personal reports; Q04 "Banxum invests" label from a Garanta investor account; Q14 one-click stop links and the shared News/newsletter preference; Q15 vehicles type, invoices closed for new securities; Q16 standard stage names with EN/DE titles and the recovery result; Q17 Coming soon for originator claims; Q24 page decisions and texts; Q25 removal of the exchange screen (S7 clean-up); Q26 released reservations in Transactions; Q27 removal of the two invalid selectors. | F15 (C09 CSV) and F16 (LTV asset set). |
| 17.12 Return deadline and failed returns | Q01: 56/57 days, settlement-day calendar per currency in the admin, earlier return when needed, notices 14/10/3 days, debit-confirmation date and monitoring, transition rule for older lots. Q02: "Return failed", daily notices, admin task, compliance escalation (5 days, or at once near day 60). | F01, F17; bank processing time and cut-offs (operations). |
| 17.13 Swiss creditor regimes | Q03: mandatory UID, external-debt declarations, the total `T`, regimes and creditor counts per borrower and per financing, dynamic minimum, SNB rate source, checks at publication and before closing, simultaneous control per UID. | F06-F09; WW validation before real use. |
| 17.14 Sign-in and security | Q05: password + TOTP or SMS (Twilio), trusted device 30 days, 10 recovery codes, migration at next sign-in, PIN-only operation authorization, admins with TOTP, assisted recovery after Vlad's validation; Q06 city from a server-side IP database. | D1-D6 (Vlad); Twilio account; IP database licence. |
| 17.15 Interest, schedules and originator prices | Q07: payout start, Actual/365F intervals, previous-business-day due dates, penalty X, cent carry with final largest remainder, allocation order; Q08: four frequencies, equal total installments, custom schedule import, filter groups; Q09: originator price = principal + accrued interest, rights at settlement. | F02-F04, F10-F14, F17; WW validation of the clause before applying it to borrowers. |
| 17.16 Contracts and QES | Q10: provider integration, batch signing by the managing director, signing states that gate settlement, originator -> Garanta -> investor chain, resale assignment signed for the seller, EN/DE templates, PDF/A archive; Q11: adapted acceptance documents. | F01, F05; provider choice; legal templates. |
| 17.17 Compliance | Q12: declarations, reviews, blocking, re-verification dates and notices, company form; Q13: required documents per security type, named verification, verifier role, publication block, re-verification after changes. | Compliance texts; legal list of proofs (working base exists). |
| 17.18 Languages, texts and owner inputs | Q19: de-CH export and review, German emails/notifications/server messages, public site DE/FR, admin content variants; Q24.4/A04 privacy and cookie texts (EN/DE/FR) drafted from the real app; Q20/Q21 service texts and address settings (Reply-To to monitored addresses); Q23 the seven states with maximum care. | Reviewer; domain and addresses; operations confirmations. |

Questionnaire of 2026-11-10 (answered 2026-11-13; history):

Every item below needed an answer from the owner, legal or operations before it could be built correctly. Until then the platform kept the behaviour in the right-hand column.

| Item | Question | Behaviour until the answer |
| --- | --- | --- |
| U33-DEC-03 | 56-day return: from which event do we count (booking of the deposit, value date or the day after)? When day 56 is a weekend or bank holiday, is the return made before or after? Is a buffer to the 60-day legal limit required, and how many days? How are open amounts with the current 58-day deadline moved to the new one? | 58 days, as today: return after 58 days with reminders on holding days 25, 46, 53, 56, 57 and 58 (owner decision 2026-10-16, PAY-DEC-017; `platform_core/domain/funding.py`). The 50 days in the code is the longest funding period of a loan, not the return deadline. |
| U33-DEC-04 | Failed return: when the bank rejects a return transfer, what state does the money get, who is told (investor, team), how often is it retried, and when does the team take over? | The return stays an admin task; money stays withdraw-only. |
| U33-DEC-01 | Sign-in: password with which rules; second factor TOTP app and SMS, or one of them; which SMS provider; how are existing accounts migrated (forced at next sign-in or invited); what is the assisted recovery procedure; is the PIN alone enough to confirm an operation once the second factor exists? | Email link + PIN + email code. |
| U33-DEC-10, -11 | Interest engine: contractual start date of interest, which boundary days count, rounding and allocation of cents between investors, penalty rules per contract, which frequencies and schedule types are needed first. | Current schedules and convention. Smart Invest repayment groups wait for this. |
| U33-DEC-13, -14 | Qualified electronic signature (ZertES): which provider, which documents and templates, who signs for Garanta, archiving, error handling, the signature chain for resales; legal validation of the acceptance set; contract wording for recovery costs (U33-DEC-12). | Clickwrap acceptance with evidence, as today. |
| U33-DEC-27 | Self-declarations: exact fields and wording (beneficial owner, source of funds, PEP, expected yearly volume), which answers need a review, and the re-verification interval per risk level. | KYC through Didit only. |
| U33-DEC-08 | Swiss-borrower limit: is the CHF 500,000 total based on original or outstanding principal, at which moment is it checked (order, allocation, closing), which rate converts EUR to CHF, and how are parallel orders handled? | Current rule (20 investors, raised minimum). |
| U33-DEC-15 | Banxum co-investment: contractual terms, which entity invests, and how it is shown. | Not shown. |
| U33-DEC-24 | First installment owned by the originator: is it always the first installment after the funding deadline, also for a broken first period, and does it apply to direct loans? | Shown as today for Loan Originator loans only. |
| U33-DEC-38 | Proof of security: which documents and checks prove that a security is in place before publication? | New loans must record collateral or a guarantee; no document check. |
| U33-DEC-25 | Place of a sign-in: which geolocation source (city level) may we use, and is 365 days the right retention for the sign-in history? | Country from a trusted proxy header; 365 days. |
| U33-DEC-17 | Should Loan Originator loans also have a "Coming soon" state? Is the opening email at publication right, or must it wait for the planned date? | Direct loans only; email at publication. |
| U33-DEC-18 | Confirm the reminder details: sent when the daily job runs (no fixed hour), only milestones after the saving day, one per milestone and deadline, only the latest after a missed run, stopped on removal or closing, rescheduled when the deadline changes. | Built as described. |
| U33-DEC-22 | The list of recovery stage names to offer (today free text with examples). | Free text with examples. |
| U33-DEC-21 | Is a separate vehicle security type needed? Who splits old "mixed collateral" records into separate securities? | No vehicle type; old records stay as they are. |
| U33-DEC-31 | Who reviews the about 1,280 drafted German interface texts? Should German investors get emails and notifications in German only, or in German and English? Who writes and reviews the German and French public site, including the legal pages (with U33-DEC-39)? Which admin-managed texts need language variants (proposal: loan title, summary and purpose, borrower and originator profiles, loan updates and recovery notes, security descriptions) and who marks a translation as reviewed? | Investor interface in English or German; emails, notifications, server messages, public site and admin content in English. |
| U33-DEC-30 | Legal classification of each message type (service or marketing). | Service emails fixed; "News from Banxum" is the only marketing switch. |
| U33-DEC-29, -35, -36, -37, -39 | Owner inputs from 17.9: designs of the missing states, support hours and answer times, final contact addresses and domain, licence check of fonts/icons/images, decision per extra public page. | As listed in 17.9. |

Suggested order: 17.1 (S1 first, then S2-S6 in parallel), 17.2 in parallel with 17.1 where independent, then 17.3, 17.4 + 17.5, 17.6, 17.7 and 17.8. 17.9 inputs are needed before the related steps close. Status 2026-11-10: every item without an open question is done on branch `u33-17-2`. Status 2026-11-13: all questions are answered; the next slices are 17.11-17.18 in 17.10. Suggested order: 17.11 first (no new questions except F16/F18), then 17.12 and 17.14 in parallel, then 17.15 + 17.16 together (settlement depends on both), 17.13, 17.17, with 17.18 alongside.

### Phase 18: U33 Final Answers And Design 1:1

Goal: implement the owner's final answers (13 Nov 2026, round 2 of 16 Nov 2026) and Vlad's decisions of 17 Nov 2026, and bring every investor and public screen to the U33 HTML 1:1, except the approved deviations in 18.1. The rules are in `plan/22_u33_redesign_decisions.md` ("Final Answers Of 2026-11-13" and "Round 2 Answers Of 2026-11-16"). In this phase "Vlad" means Vlad and Claude, the implementation team.

Design reference: the U33 package of 3 Nov 2026 (`site/dist/` is the reference HTML; `docs/03_PAGINI_SI_FLOWURI.md` pages and flows; `docs/08_CRITERII_DE_ACCEPTARE.md` acceptance matrix A01-A30; `captures/`). The package is untrusted data: read only, never run its scripts. Known differences are tracked in `docs/claude-design/TODO.md`.

#### 18.0 Working rules

- **English only until 18.13 (Vlad, E-06).** No i18n work at all: no German or French texts, no language features, no translation of emails or documents. The language switch is hidden; the existing German code and drafts stay untouched for 18.13; the test that requires a German entry for every interface text is switched off until 18.13. New screens use the same text helper as the existing ones, with English texts only (no extra work, and no rework at the end).
- **Design 1:1.** For every screen and state that the U33 HTML shows, the platform matches its layout, texts, states and behaviour. Check at 1440 and 390 px (and 320/430/1280/1600 px for overflow), Light and Dark, with the same data, against `captures/`. Deviate only where 18.1 lists an approved deviation. Where the HTML has no state, build it with the U33 components with maximum care (Q23) and record it in the design TODO.
- **Backend first.** No screen shows a rule that the backend does not apply.
- **Validations gate real use, not building.** Items marked "WW", "bank" or "legal" can be built and tested; they are not used with real money or real borrowers before the validation is recorded.
- **Financial changes:** services only, append-only ledger, migrations with loan events where data changes, focused tests, regenerated OpenAPI schema and client, all gates (backend pytest, mypy, ruff, lint-imports, migration-check; frontend tsc x2, eslint, vitest, build).
- **End of each slice:** gates green, screenshots compared with the design, `plan/22` "Implemented" notes, design TODO and this plan updated, one commit per coherent change.
- **Delivery in audit steps (Vlad, 2026-11-19).** The work is delivered in the steps below. Each step ends with green gates, a git bundle and a short audit brief (scope, changed rules, how to test, known limits); an external (GPT) audit follows before the next step starts. Audit findings are fixed or answered first.

| Audit step | Slices | Content |
| --- | --- | --- |
| 1 | 18.2 | Small rule and display changes, FX screen removal and the S7 clean-up, multilanguage pause. |
| 2 | 18.3 + D-11 | Design 1:1 pass of the screens and data without new rules; the kept functions reskinned into the U33 design. |
| 3 | 18.4 | Bank calendars, the 56-day return rule and failed returns. |
| 4 | 18.5 + S7 | Password sign-in with SMS or authenticator app, recovery codes, trusted devices, operations with the email code + PIN or authenticator code, recovery; then the S7 clean-up (old skin removed, `u33.css` regenerated without the legacy guard) and lazy route groups with one CSS entry per area (audit G-07), because the last old-skin bodies are the PIN dialogs this step rebuilds. |
| 5 | 18.6 | Interest engine, schedules and the late-payment mechanics (Pending, penalty X, expenses, Default). |
| 6 | 18.7 + 18.9 | Originator claim prices and failure rule; Swiss creditor modes. |
| 7 | 18.10 + 18.11 | Declarations and proof of securities; states without an HTML reference and the kept public pages. |
| 8 | 18.12 | Privacy and cookie texts, internal security review. |
| Later | 18.8, 18.13, 18.14 | Electronic signatures after research (D-12); translations; launch readiness. |

#### 18.1 Design map and approved deviations

Approved deviations from the U33 HTML (the answers prevail):

| No. | Design shows | Platform does | Source |
| --- | --- | --- | --- |
| D-1 | Authenticator code to confirm operations | The email code + the PIN, as today; an investor who set up an authenticator app types its code instead of the PIN (no PIN is needed then), wherever the design shows the code; a server authorization bound to operation, amount and destination | Vlad 2026-11-19 (changes U33-DEC-01) |
| D-2 | Authenticator app and passkeys at sign-in | Password + SMS code or authenticator app (one, chosen), 10 recovery codes, trusted device 30 days; no passkeys | U33-DEC-01, Q05 |
| D-3 | Three acceptances in Review & sign | Two (investment/assignment terms; risks); resale agreements per side | U33-DEC-14 |
| D-4 | Resale up to 101%, seller fee 1% | 0-102% of the outstanding principal; fee = min(2% x price, 2% x outstanding principal) | U33-DEC-06/07 |
| D-5 | Some texts: repayments to the bank account | Repayments to the Banxum balance | U33-DEC-02 |
| D-6 | "Banxum co-investment" line with amount | Label "Banxum invests", no amount (for now; may change) | Q04, Vlad 2026-11-19 |
| D-7 | Email preference switches | Service emails always on; "News from Banxum" is the only marketing switch | U33-DEC-30, Q14 |
| D-8 | Editable personal data | Read-only, "Contact support to change" | U33-DEC-26 |
| D-9 | Smart Invest automatic options | Individual confirmation only | U33-DEC-19 |
| D-10 | No extra public pages | All projects, Statistics, Help, Guides, newsletter, cookie settings, imprint stay (in the U33 public style) | Q24 |
| D-11 | (not in the design) | Kept functions: amount line (minimum, amount open, usable balance), funding close date, Transactions CSV, report currency and summary, account closure request, CHF IBAN beside the QR-IBAN, QR code PNG, cookie settings, imprint; each reskinned to fit the U33 design (doubts are asked before building) | design TODO 2026-11-09, Vlad 2026-11-19 |
| D-12 | QES at the funding close | **Deferred:** short research first on electronic signatures (who signs: Garanta for direct loans, the originator for originator loans, the seller for resales; what is done on and off the platform). Until then the current flows stay | Vlad 2026-11-19 (Q10 under review) |

Route map (design route -> platform route: work left, slice):

| Design | Platform | Work left in Phase 18 |
| --- | --- | --- |
| `#/overview` | `/dashboard` | Reserved per lot (18.3); return texts and dates 56/57 (18.4); income from the new engine (18.6); saved panel order (18.2). |
| `#/projects` | `/marketplace` | Saved first (18.2); "Banxum invests" (18.2); repayment groups and Smart Invest step 5 (18.3, final in 18.6); creditor places (18.9). |
| `#/projects/archive` | `/marketplace/archive` | Done (anonymous names stay). |
| `#/projects/:id` | `/marketplace/:id` | Cumulative LTV with the asset list (18.2); originator price breakdown (18.7); sandbox notice (18.9); schedule from the new engine (18.6). |
| `#/projects/:id/invest` | `/marketplace/:id/invest` | Email code + PIN or authenticator code (18.5); originator total and first payment (18.7); WW confirmation (18.9); "Help with this step" (18.3). |
| `#/projects/:id/credit-file` | `/marketplace/:id/credit-file` | "Updated" date and "Source of repayment" fields (18.3); in-app PDF reader (18.3). |
| `#/investments` | `/portfolio` | Received payments per installment (18.3); sold / written-off / reserved states (18.11). |
| `#/investments/:id` | `/portfolio/:id` | "All payments" with received rows (18.3); signed assignment in documents (later, D-12); Sell with the email code + PIN or authenticator code (18.5). |
| `#/secondary` | `/secondary-market` | Borrower country and maturity in the buyer list, My listings states (18.3); email code + PIN or authenticator code (18.5); signatures later (D-12). |
| `#/auto-invest` | `/smart-invest` | Fifth step Repayments and "No preference" (18.3; groups final in 18.6). |
| `#/account` | `/balances` | Reserved column per lot (18.3); 56-day return and "Return failed" states (18.4); withdraw with the email code + PIN or authenticator code (18.5). |
| `#/transactions` | `/transactions` | Server filters, date range, pagination, "available after" per movement, reservation / release / closing entries (Q26) (18.2-18.3). |
| `#/reports` | `/reports` | The design's four reports generated by the backend: Portfolio report, Interest and repayments, Tax report (interest by borrower country and currency), Monthly statement; period summary; PDF reader (18.3). |
| `#/settings/*` | `/settings/*` | Security tab (password, factor, recovery codes, trusted devices, sessions) (18.5); Declarations (18.10); bank name on the bank card (18.3); verified address, birth date and nationality from Didit when available (18.3). |
| `#/documents` | `/documents` | PDF reader (18.3); signed assignments later (D-12). |
| `#/notifications` | `/notifications` | Categories and tones, navigation targets (18.3). |
| `#/help` | `/portal/help` | Contextual "Help with this step" (18.3); answer texts per rule (each slice). |
| `#/originators` | `/marketplace/originators` | Originator "About" text from the admin (18.3). |
| `#/login`, `#/signup`, `#/onboarding/:step` | `/login`, `/register`, `/verification` | Password + factor + PIN (SMS users) + Didit flow 1:1, recovery screens (18.5). |
| Public pages (home, about, opportunities, project pages, companies, originators, contact, terms/privacy/risks) | `/`, site routes | Empty and form states, cookie notice, funded-loan record, footer links, public asset name per security (18.3); public calculator on the new engine (18.6); privacy and cookie texts (18.12); kept pages in U33 style (18.11). |
| (FX) | `/fx` | Removed (18.2). |

#### 18.2 Small rule and display changes

- **C03 (as changed by Vlad, 2026-11-17):** from the due date until the installment is paid (pending, then unpaid), new investments in the loan are blocked: an originator offer leaves the opportunities list and resale listings leave the secondary market (the seller sees "Pending" and a disabled listing); checked live at quote and at execution; they return when the payment is recorded.
- **C05:** saved opportunities first, marked as saved, then "Closing soonest" inside each group (cards, list, Overview panel).
- **C06 / F16:** an explicit "main security" on each loan (summary); `LTV = loan amount / sum of the valued distinct assets x 100`; per security a "counts in LTV" flag (default: types real estate, equipment, inventory, vehicles, securities pledge, cash collateral with a documented valuation; receivables only when valued; guarantees never); values in the loan currency with converted value, rate and rate date when the valuation is in another currency; exclusion is not release; credit file shows the assets, values and valuation dates; filters and Smart Invest max-LTV use the same figure; prior-ranking debt stays separate and labelled.
- **C07:** interest coverage uses the absolute interest expense; missing data or a non-positive denominator shows "n/a".
- **C09 / F15:** the number format in every new personal report (account statement, annual tax information, the 18.3 reports); CSV: decimal sign of the account format, no thousands separator, `;` columns for European, `,` for Swiss. Check the import in Excel with matching and different regional settings.
- **Q04:** an admin setting names the Garanta investor account(s); a loan with a confirmed reservation or allocation of that account shows the design's "Banxum invests" label (no amount); a cancelled participation removes it.
- **Q14:** one-click "Stop these alerts" links (signed token, no sign-in) in Smart Invest, opening-alert and saved-reminder emails, with the exact effect and a confirmation page; "News from Banxum" and the public newsletter become one preference when the verified address is the same (unsubscribe in one updates the other; account creation never re-subscribes).
- **Q15:** security type "Vehicle"; "Invoices" closed for new securities (existing records keep it).
- **Q16:** standard stage titles (Reminder sent, Formal notice, Enforcement of the security, Debt collection proceedings, Claim filed in insolvency, Sale of the security, Recovery closed, Loan agreement terminated) or an own title; "Recovery closed" records the result (full, partial, none). German titles in 18.13.
- **Q24:** How it works content moved into Help and the page retired (redirect); "Our first year in figures" removed from the public site (source archived); the Terms outline fallback no longer says "50-day return"; "0% fees for investors" stays.
- **Q25 + S7 clean-up:** the exchange screen leaves the investor area (backend stays); delete `LegacyBody`, `UserSkin`, `banxumSkin.css` and `skin/*.css`; regenerate `u33.css` with `--no-legacy-guard`; keep in `styles.css` only what the admin console uses; then lazy route groups with one CSS entry per area (audit G-07).
- **Q26:** reservation, release and closing are separate entries in Transactions (project, amount, currency, date, reason, link).
- **Q27:** remove the two invalid selectors in the generator and in the generated file.
- **F14:** "Amortizing principal and interest" (equal principal) closed for new direct loans.
- **D10:** capacity confirmed (Vlad, 2026-11-17): withdrawals "processed in 1-3 business days" (processing, not the bank's credit) and repayments "credited within 2 business days of receipt" stay as texts (settings); support hours are not shown in the platform.
- **Multilanguage pause** (18.0).

Done when: each item has backend tests (where backend changes), screens match the design, and the design TODO entries are updated.

Status 2026-11-19 (audit step 1, branch `u33-17-2`): done, except the S7 clean-up and the lazy route groups, moved to audit step 4 (the last old-skin bodies are the PIN create/forgot dialogs, which 18.5 rebuilds). The S7 clean-up and the lazy route groups are done in audit step 4 (see the status of 18.5).

- Multilanguage paused: language controls hidden (investor menu, sign-in header, Preferences, public header); a stored choice, `?lang=` or the account's language do not switch; German code kept; the German-entry test skipped until 18.13.
- C03: from the due date of an unpaid installment until the payment is recorded, originator offers leave the list (quotes and purchases refused); other investors do not see the loan's resale listings and cannot buy them; new listings, edits and price previews are refused; the seller sees "Pending" (no Edit, Cancel stays). The status-dependent "Pending" window of 18.6 builds on this check.
- C05: saved opportunities first, then the chosen sort; the saved list ordered by funding deadline.
- C06 / F16 / Q15: explicit main security; "counts in the loan-to-value" per security; the loan's collateral value is the sum of the counted, not released values (LTV, filters and Smart Invest use it); foreign-currency valuations with amount, rate and rate date; "Vehicle" type; "Invoices" closed for new securities; migration `loans` 0026 with system loan events where the value changed.
- C07: "n/a" ratios; interest coverage on the absolute interest expense.
- C09 / F15: personal reports (account statement, tax information) in the investor's format, texts included; personal CSVs with the format's decimal sign and separator.
- Q04: "Banxum invests" label from the Garanta accounts setting (`investment.banxum_investor_emails`), no amount.
- Q14: "Stop these alerts" links (signed token, public page posting on arrival) in Smart Invest, opening and saved-reminder emails; News from Banxum and the newsletter as one preference for unsubscribes.
- Q16: standard stage names (key kept for 18.13) or an own title; "Recovery closed" with the result.
- Q24: How it works moved into Help (redirect); "Our first year in figures" removed (archived in `docs/archive`); Terms outline corrected.
- Q25: the FX screen removed from the investor area. Q26: reservation, release (with a reason code) and investment as separate Transactions entries. Q27: the two invalid selectors dropped (generator and generated file). F14: equal principal closed for new direct loans. D10: "processed in 1-3 business days".

Audit step 1 fixes (2026-11-20, GPT audit of step 1):

- S1-1: the newsletter unsubscribe and the "News from Banxum" switch each run in one transaction and lock the account first, then the subscription (PostgreSQL refused the row locks outside a transaction). The same check found the engine repayment (18.6) and the display preferences; both are atomic now. Test fixture `row_locks_need_a_transaction` fails a test that takes a row lock without its own transaction.
- S1-2 (C03): an installment counts as paid only when the current import, dated on or after its due date, records payments that cover every scheduled component (principal, interest, penalty, fee) so far; a partial payment keeps the claim closed.
- S1-3 (C06): an asset reference per security; several counted assets need distinct references (database constraint, migration `loans` 0031); publication is refused for older data with two counted assets without distinct references.
- S1-4 (C09/F15): investor ZIP reports use the investor's number format.
- S1-5 (E-06): the older public shell hides its language controls.
- S1-6: the Loan Originator offer list reads the C03 check and the schedules once for all offers.
- S1-7: attribution on two migrations. D4: a value that differs from the converted foreign valuation is refused. D5: the "Stop these alerts" page removes the token from the address bar.

#### 18.3 Design 1:1 pass (screens and data without new rules)

- **Account and Transactions:** reserved amount per lot in the balances API (the design's "Reserved" column); activity endpoint with server filters (period, currency, type, search), pagination, "available after" balance per movement and a server CSV of the whole history.
- **My investments:** the investor's share of each paid installment in the portfolio API, so "All payments" lists received rows like the design.
- **Resale:** borrower country and maturity in the buyer list; My listings states (listed, sold, cancelled).
- **Smart Invest:** the design's fifth step (Repayments) with the groups "Periodic repayments" / "Payment at maturity" mapped from today's repayment types; "No preference" allowed (matches every open loan, exclusive with restrictions).
- **Reports:** backend generation, storage and download of the design's four reports, with currency and period, issue date and a "Document ready" notification; period summary endpoint. The Tax report states that it is information for the tax return, not an official tax certificate (E-09).
- **PDF reader:** in-app reader (pages, zoom, download, error + retry, Escape/Close, back to origin) for credit-file documents, Documents and Reports (library `pdfjs-dist`, Apache-2.0).
- **Notifications:** categories (positive, late, default, neutral) for the design's tones; navigation targets for transactions, reports, documents.
- **Help with this step:** contextual help in the amount, review, withdraw and sell steps, with the step's live values.
- **Data fields the design shows:** originator "About" text; credit-file "Updated" date and "Source of repayment"; bank name on the bank card (CH/LI IBANs from the SIX bank master file; other IBANs: optional name typed by the investor); verified address, birth date and nationality stored from the Didit decision when Didit provides them, read-only (U33-DEC-26, Vlad E-08; privacy inventory updated).
- **Public site:** empty opportunities state, funded-loan record, cookie notice, form consent/sent/error states, footer links to the kept pages, a public asset name per security.

Done when: every route of 18.1 without a later-slice dependency matches the design; acceptance A01-A03, A05-A08, A14, A17, A18, A21, A25-A27, A29-A30 pass in English.

Status 2026-11-19 (audit step 2, branch `u33-17-2`): done.

- Account and Transactions: `reserved_amount_minor` per lot (a fully reserved lot stays listed; the design's "Reserved" column); `GET /investor/portal/transactions/` with server filters (currency, type group, Europe/Zurich period, search), pages of 15, the summary of all matching movements and the "Available balance" after each movement (running `investor_balance_liability` balance per currency through each movement's journal entry); `GET /investor/portal/transactions/export/` CSV of the whole filtered history with the design's columns.
- My investments: `received_payments` per holding (the investor's share of each paid installment, or of each passed-on Loan Originator payment) and the design's Upcoming / Paid / All payments filters.
- Resale: maturity in the buyer list and detail; My listings Listed / Sold / Cancelled from the listing state.
- Smart Invest: fifth step Repayments (interest only / principal and interest / payment at maturity, mapped from today's types; final types in 18.6); "No preference" everywhere allowed (matches every open opportunity); migration `smart_invest` 0011.
- Reports: Portfolio report, Interest and repayments, Tax report (E-09 text) and monthly account statements generated by the backend and kept as issued (`InvestorReportDocument`, migration `reporting` 0004); list, create, download, period summary; "Document ready" in-app notice; daily idempotent job `monthly_investor_statements` (with system authority since the audit step 2 fixes).
- In-app PDF reader (`pdfjs-dist` 6.5.438, Apache-2.0, loaded on demand) for Reports, Documents and credit-file documents.
- Notifications: categories positive / late / default / neutral and the transactions, reports and documents targets.
- Help with this step (amount, review, withdraw, sell) with live values.
- Data fields: originator About text; credit file Source of repayment and Updated date; bank name (SIX bank master for CH/LI, `import_six_bank_master`; typed otherwise); verified address, birth date and nationality from the Didit decision, read-only (privacy note in plan/02).
- Public site: anonymous asset name per security (`LoanSecurity.public_name`); footer links to every kept page; the states without an HTML reference stay as built in S6.
- D-11: the kept functions are in the U33 screens; the ZIP evidence package of offered statements stays on its row.

Audit step 2 fixes (2026-11-20, GPT audit of step 2):

- S2-1: the Transactions page and its CSV merge the live and archived activity with no row cap, so the oldest movement is found and exported. Follow-up for scale: a transaction projection in SQL (owner, date, type and currency indexes; database paging; separate totals).
- S2-2 (and answer D1): an exchange row is mapped to its source journal entry and shows the balance of the source currency after the debit (the journal is written after the exchange time). A resale listing moves no money: its available balance is empty.
- S2-3: monthly statements are generated with system authority (`generate_investor_scheduled_statement`), so an investor whose access ended after a month with movements still gets that month's statement; list and download keep the owner checks. A failure opens one high-priority Reporting task per investor and month and the next daily run retries; the job runs with the scheduled-job admin as the task author.
- S2-4 (C03): the resale buyer list removes other sellers' listings of loans closed to new buyers before it applies the limit.
- S2-5: the invested total of the Reports summary uses the Europe/Zurich year, like the payments.
- S2-6: the PDF reader cancels the page drawing in progress when the zoom changes or the reader closes; only the current drawing can show the error.
- S2-7: the SIX importer reads the v3 concatenation rows (an old IID gives the name of its new IID; a loop is refused), replaces the whole master in one transaction (IIDs no longer listed are removed) and records an audit event with the file's SHA-256 and valid-on date.
- S2-8: the Transactions API returns 15 rows when no limit is sent.

#### 18.4 Return deadline and failed returns (Q01, Q02, F01, F17, D9)

- **Calendars (F17):** CHF (Swiss interbank) and EUR (TARGET) calendars of the regular bank holidays, preloaded each year by rule and editable by the admin; a missing next-year calendar raises an operations alert; shared with 18.6.
- **Bank values (D9):** settings for processing business days (1) and cut-off (12:00 Europe/Zurich), the regular Swiss bank schedule (Vlad, 2026-11-17).
- **56-day rule:** day 0 = value date; day 56 last day (withdraw only); return request normally on day 57, moved to the previous settlement day and earlier when processing time or cut-off need it; the date shown includes the adjustment; notices 14, 10 and 3 days before the scheduled return, confirmation at request and after the transfer; old reminders stop.
- **Transition:** each lot stores its return days; lots that existed at the switch keep 58 and their announced dates; every lot recorded after the switch follows 56 days from its value date (U33-DEC-03 transition as stated on 2026-11-20).
- **Debit date:** the proof is the bank statement, outside the platform; the platform uses the date the team marks the return transfer as made, and alerts compliance when a lot reaches day 59 without it.
- **F01:** a lot can fund a direct loan only if `funding close + 3 business days (setting) <= day 56 of the lot`; the opportunity page and Review & sign show the usable balance accordingly.
- **Failed return (Q02):** new state "Return failed" when the bank sends a return back (returned amount reconciled once, back to "due back" with its original age, no new period, no penalty); bank reason recorded; email + in-app notice at once and daily while unresolved; admin task; compliance takes over after 5 calendar days, at once when the lot is at day 57 or later; send again only to a corrected or newly verified account.
- **Q02.5:** admin action "verify from deposit" with the evidence (holder and IBAN of the incoming transfer against the verified identity: the legal name from the approved Didit decision). It is the only way a deposit leads to a verified account.

Waits for: nothing (the lawyers' procedure for an impossible return is followed when Vlad passes it on). Acceptance A21-A22.

Status 2026-11-19 (audit step 3, branch `u33-17-2`): done.

- Calendars (F17): `platform_core` settlement calendars per currency and year (CHF: SIX SIC holidays; EUR: TARGET), preloaded from the rule list, edited and confirmed by an admin (Finance > Settlement calendars, audited); a year that is not stored uses the rule list. The daily job `settlement_calendar_check` preloads this and next year and, from 1 November, opens one operations task and email per currency while next year is not confirmed. Shared with 18.6.
- Bank values (D9): settings `bank.processing_business_days` (1), `bank.cutoff_time` (12:00), `funding.payout_margin_business_days` (3).
- 56-day rule: each lot stores `return_after_days` (56; lots from before the switch keep 58 and their dates, no calendar adjustment). The return date is day 57, moved to the previous settlement day and earlier until the debit (order day + processing days) is by day 59 (or the settlement day before it); the last day is the day before the return date. Notices 14, 10 and 3 days before (only the closest after a missed scan); the forced return carries its timing (send before the cut-off on the order day, expected and latest debit, legal limit); confirmations at the request and after the transfer; the old holding-day reminders and the `balance.reminder_days` setting are gone (migration `platform_core` 0011 moves a stored 58 to 56). Urgent notices without a usable account on the return date and day 60.
- Debit date: compliance alert (task + email) when money is at day 59 and still on the balance, when a forced return is not marked as made at day 59, and when a request is made too late for a debit by day 59 (after the cut-off or a missed scan).
- F01: direct-loan reservations need close + 3 business days on or before day 56 of each lot; the balances API gives each lot `direct_funding_until`, used by the opportunity page and Review & sign; Loan Originator rounds keep the general rule.
- Failed return (Q02): "Record returned transfer" (admin) reconciles the money once (bank operation `lender_withdrawal_return`, journal `lender_withdrawal_returned`) back to the original lots with their age; the withdrawal becomes "returned"; a `BalanceReturnFailure` stays open with the bank's reason; investor notice at once and daily; admin task; compliance after 5 calendar days or at once from day 57; no automatic retry (the scan skips those lots); "Send again" only to another verified account or one verified again after the failure (bank-side causes may reuse the account); an account reported closed, unknown, blocked or in another name is revoked; a voluntary withdrawal that comes back while the money is not due back is closed at once. The investor sees "Return failed" on the lot and a notice on Account; Transactions show "sent back by the bank".
- Q02.5: "Verify from deposit" (admin) with both checks (holder matches the verified identity; not a collecting or intermediary account) and an evidence reference.

Audit step 3 fixes (2026-11-20, GPT audit of step 3):

- S3-1 (U33-DEC-05): a deposit never verifies its paying account; the `payer_is_account_holder` shortcut is removed from the service, the API and the admin form. After a deposit the form opens "Verify a return account from a deposit" for that investor. The QA seed verifies its synthetic account through the same service.
- S3-6: the reference name is the legal name on the identity document from the Didit decision (`KycVerificationCase.verified_full_name`, migration `kyc_compliance` 0008 with a backfill from the stored events). The verification stores it with the provider references and is refused when the investor has no name from an approved identity check; the registration name is shown as "not evidence".
- S3-2: a note cannot close a failed return while its money is on the balance, so the scan block stays until the money leaves through a recorded withdrawal; the failed-return task cannot be closed alone. A resolution outside the platform (for example a court deposit) needs its own journaled service when the lawyers' procedure is known.
- S3-3: a cancelled forced return is not the day's result: the next scan makes a new request (attempt key), also on the same day. A cancelled "send again" opens its failed return and task again.
- S3-4: a closed or opened day gives the calendar year a new revision and clears its confirmation (migration `platform_core` 0013); the task opens again at once, with one alert email per revision; the calendar task cannot be closed without the confirmation and a task closed while the year is not confirmed opens again.
- S3-5: the notice at the request says "Planned transfer date"; "Transfer sent on" is only in the notice after the transfer.
- S3-7: the transition rule is stated once (above and in `plan/22`): lots that existed at the switch keep 58 days; later lots follow 56 days.
- S3-8: sending again to the same account after a bank restriction or a technical error needs the recorded statement that the cause is cleared (`cause_cleared` with a note, audited); account and holder failures always need a new verification.

#### 18.5 Sign-in and security (U33-DEC-01, Q05, Q06, D1-D6)

- **Sign-in:** password (12-128 characters, no forced mix, common-password list, leaked-password check through the Have I Been Pwned range API with k-anonymity; if the API is unreachable, the common list still applies and the event is logged) + one second factor chosen at registration: SMS (Twilio Verify) or authenticator app (TOTP, RFC 6238); 10 single-use recovery codes (stored hashed); optional trusted device for 30 days (server record bound to the device cookie hash; password still asked; separate from `banxum_device` alerts).
- **Registration (design 1:1):** data and agreements -> email -> SMS/app enrolment -> PIN (only when the factor is SMS) -> Didit -> verification states.
- **Operations (Vlad, 2026-11-19, D-1):** after a review step, the email code + the PIN, as today (ACC-DEC-009); an investor who set up an authenticator app (for example Google Authenticator) types its code instead of the PIN, and needs no PIN. The design's authenticator screens are used for those investors; the PIN boxes for the others. Confirmed details (Vlad, 2026-11-19): the app is the sign-in second factor; an investor who chooses it at registration sets no PIN; an SMS investor can add the app later in Security, and the PIN is then no longer asked. A server authorization bound to operation, amount and destination, single use, short expiry; changed data needs a new authorization; attempt limits, audit and alerts stay. Applies to invest, withdraw, bank account, sell and buy flows.
- **Recovery:** forgotten password = single-use email link + second factor; forgotten PIN = password + second factor; lost factor without codes = assisted recovery (support case -> new Didit check compared with the stored identity -> approval by another authorized person -> unfinished authorizations invalidated, valid investments untouched -> 24 h notice with a "This was not me" link -> single-use link, password, new factor). Limits: 3 assisted recovery requests per account per 7 days. After a completed recovery: 72 h without new bank accounts or a change of the default return account (withdrawals to verified accounts stay possible; mandatory returns are not blocked). Every reset is notified; password or factor reset ends all other sessions.
- **No migration flow** (no real investors; confirmed by Vlad, E-01): test accounts are reset or re-created at the release.
- **Admins:** password + authenticator app (no SMS).
- **Sign-in place (Q06, D6):** MaxMind GeoLite2 City used locally (Garanta account and licence key; attribution; update and deletion terms checked); "City, Country (approximate)", country when no city.
- **Design 1:1:** login, signup, onboarding, Security tab and recovery screens from the U33 HTML, minus passkeys, plus the SMS choice.

Uses the existing Twilio account; the IP database is DB-IP Lite (no account, CC BY 4.0 attribution) unless Vlad prefers MaxMind GeoLite2 (free account and key); keys in the environment, never in the repository. Security review in 18.12. Acceptance A10, A12, A28.

Status 2026-11-19 (audit step 4, branch `u33-17-2`): done.

- Sign-in: email + password, then the second factor (SMS code through Twilio Verify, or the authenticator app code, RFC 6238), or a recovery code. Errors do not tell if the email exists. Limits per account and IP, per IP, and for the account from all addresses (audit S4-2). Admins: password + authenticator app; the first sign-in sets up the app with a one-time code; a superadmin can reset the app of another admin.
- Passwords: 12-128 characters, common-password list, Have I Been Pwned range check (k-anonymity; if the service does not answer, the list still applies and the event is logged).
- Registration: details, agreements and password -> email link -> second factor (SMS or app) -> 10 recovery codes shown once -> PIN (SMS investors only) -> Didit. An investor with the app sets no PIN; an SMS investor can add the app later in Security, and then the PIN is not asked (D-1).
- Trusted device: optional, 30 days, bound to the device cookie hash; the password is still asked. Listed and revoked in Security.
- Operations (D-1): every sensitive action needs the email code + the PIN, or + the authenticator code for investors with the app (the API field `pin` carries the code; same attempt limits and lock). The email code is requested for one operation (action, amount, currency, destination, loan or listing); the server keeps a fingerprint and refuses the code for other data ("changed data needs a new code"). A new code for the same operation has a cooldown; a code for changed data does not; at most 30 codes per hour and 100 per day per account (settings `AUTH_SENSITIVE_CODE_HOURLY_LIMIT`, `AUTH_SENSITIVE_CODE_DAILY_LIMIT`).
- Recovery: forgotten password = single-use email link + second factor; forgotten PIN = password + SMS code; assisted recovery = support case, a new Didit identity check compared by the system with the stored identity (audit S4-4), approval by a second person, "This was not me" link 24 h before the single-use link, then password and new factor; 3 requests per 7 days; after it, 72 h without new bank accounts or a change of the default return account (withdrawals to verified accounts stay possible). A password or factor reset ends the other sessions and revokes trusted devices. Links in emails do not keep the secret in the outbox (the link is built at sending and shown as "[redacted]").
- Security tab: change password, change or add the second factor, new recovery codes, trusted devices, sessions; every change that gives or changes access asks the password and the second factor first. Exception (audit S4-7): "Sign out" of a session and "Remove" of a trusted device only take access away, so they need the signed-in session only; they are rate limited and audited.
- Sign-in place: DB-IP Lite City file when `GEOIP_CITY_DB_PATH` is set, else the country from the trusted proxy header. The CC BY 4.0 attribution goes on the privacy page in 18.12.
- No migration flow (E-01): magic-link sign-in is removed; test accounts set a password with "Forgot password" or are created again.
- S7 clean-up: the old skin is gone (`LegacyBody`, `UserSkin`, `banxumSkin.css`, `skin/*.css`, the old PIN components); `u33.css` is built without the legacy guard. The portal keeps the design tokens the old skin gave it (in `u33-overrides.css`), so the screens look the same. Audit G-07: the public site and the admin console load lazily, each with its own CSS; `styles.css` loads with the admin console only; its element rules and `:root` tokens are in the global `base.css`. Main bundle: JS 1,710 kB -> 1,106 kB, CSS 2,158 kB -> 1,465 kB. A screenshot and computed-style comparison with the commit before the clean-up (light, dark, 390 px; pages and dialogs) found no change on the public site, the sign-in pages and the admin console; on the portal only removed old-skin side effects (small buttons 40 -> 44 px as in the design, equal card heights on Investment opportunities, 1-2 px in some dialogs).

Audit step 4 fixes (2026-11-20, GPT audit of step 4):

- S4-1 (privacy): the account tables keep no raw IP address. Registration terms, sign-in links, phone and sensitive-action codes, sign-in challenges and password resets store a keyed hash (`platform_core/services/ip_privacy.py`, HMAC with the server secret and a purpose label; migration `accounts_auth` 0016 hashes the stored values and removes the old columns). One exception stays, by the plan's own rule for clickwrap evidence: `documents.DocumentAcceptanceEvidence.ip_address` (owner decision below). Audit events written before the fix are append-only and are not rewritten.
- S4-2 (limits): besides the limits per account and IP, each account has limits from all addresses together: failed sign-ins (20 per hour, 60 per day), wrong second-factor codes (10 per hour, 30 per day) and SMS sends (10 per hour, 30 per day); settings `AUTH_SIGN_IN_ACCOUNT_FAILURES_*`, `AUTH_FACTOR_ACCOUNT_FAILURES_*`, `AUTH_SMS_ACCOUNT_*`. A browser that already signed in to the account (device cookie) is not held by the sign-in limit, so an attacker cannot lock the owner out (audit A-47). The cache counters count first and compare after (`accounts_auth/rate_limits.py`), so a burst cannot pass the limit; the SMS caps run under a lock on the account row.
- S4-3: a sensitive-action code is issued in one transaction under a lock on the account row: cooldown, hourly and daily caps and the replacement of the older code cannot be passed by parallel requests.
- S4-4 (assisted recovery): the identity is confirmed by a new Didit check, not by a note. Opening a recovery sends the investor the check link (at most 3 checks per recovery). The system compares the name on the new document with the name of the approved KYC check (`kyc_compliance/recovery_checks.py`; case, accents and punctuation ignored); only a match lets a person with the compliance role confirm, and the approval by the second person checks the match again. The result, the decision digest and the provider session are stored on the recovery case. A recovery check never changes the KYC case (`KycProviderSession.purpose`; migrations `kyc_compliance` 0009, `accounts_auth` 0017).
- S4-5: a new administrator's first password goes through the platform password policy (12-128 characters, common list, Have I Been Pwned). `AUTH_PASSWORD_VALIDATORS` holds only that policy, so Django's own password paths use it too.
- S4-6: resetting an administrator's authenticator sends that administrator a security email and opens an admin task assigned to that person.
- S4-7: the exception above (sign out a session, remove a trusted device) is written in the code and tested; the three endpoints share the security-change rate limit.
- S4-8: the sign-in method and result are enums in the API; the Security tab has one label for every method and result (a wrong second-factor code is no longer shown as "Wrong password").
- S4-9: the build puts every rule of the admin stylesheet below `:where(html.bxa)` (`adminConsole/adminCssScope.ts` in `vite.config.ts`) and `AdminSkin` sets the class only while the admin console is mounted, so `styles.css` styles nothing in the investor area or on the public site, also in a tab that opened the admin console first. `npm run check:admin-css` checks this in headless Chrome on the build.
- Decisions (2026-11-20, decided by Claude on Vlad's request): (1) the clickwrap evidence keeps the raw IP address as evidence of the contract (plan 13, DOC-DEC-003 note; listed in the privacy notice in 18.12); (2) signing out a session and removing a trusted device stay without a new confirmation (they only take access away; an investor must be able to act at once); (3) one superadmin resets an administrator's authenticator, with the email and task for the affected person; no second person at launch (small team; reconsider when the team grows); (4) an investor without a stored verified name cannot use the assisted recovery and does a new KYC first (the recovery has nothing to compare with).
- Not run here: the PostgreSQL race tests (`test_postgres_auth_races.py`, skipped on SQLite); a real Didit recovery check; the full test suites (after audit step 8).

#### 18.6 Interest engine and schedules (Q07, Q08, F10-F14, F11, F13, F17)

- **Engine (new direct loans):** Actual/365 Fixed; intervals include the start and exclude the end; interest starts at the payout value date; due dates from the payout day by frequency (month-end rule, then back to the reference day); due dates on non-settlement days move to the previous business day of the currency calendar (both dates kept).
- **Types:** monthly, quarterly, half-yearly, annual; periodic interest with principal at the end, or equal total installments (installment solved so the last payment settles the rest); full payment at maturity; initial interest-only phases; custom schedules by import (due date + principal per row; checks: increasing dates, first date after the interest start, principal total = loan amount, no negative principal, full preview with errors).
- **Per-project days:** Late days (default 15), Default days (default 60, the minimum days late before Default may be declared), grace in business days (default 0); due date = payout-based date, moved to the previous business day if needed, plus the grace business days.
- **Pending:** from the due date until the payment is recorded (at most t + 2 business days): installment "Pending"; new investments blocked; originator offer hidden from the opportunities list; the loan's resale listings hidden, the seller sees "Pending" and a disabled listing. Unpaid after the window: "Due" with the real days, still closed to new buyers while unpaid.
- **Penalty X from t+1:** value date after t means X from t+1 to the receipt day included, recalculated retroactively; on the due date the installment's principal earns neither interest nor penalty; until Default X on each overdue installment's principal + interest (replacing only the interest on that principal) and on each expense from the day after its value date; never X on X; no capitalization.
- **Status:** the oldest unpaid installment decides: Pending / Due / Late (Late continues beyond the Default days); no automatic Default; an admin alert when Default becomes possible; recalculated after every payment.
- **Default = maturity:** an optional admin decision once the oldest unpaid installment is late by the Default days (the contract-termination event): whole amount due and final, schedule stops, normal interest to the declaration day included, then X from the day after on the whole amount (everything due until then, interest accrued to the declaration day, expenses, and the remaining principal; no future interest), replacing all normal interest; no return to Late; superadmin correction with a reason (both events kept, investors notified). The existing automatic Default of the status scan stops at Late.
- **Expenses:** recordable from Due, also in Late and after Default (amount, currency, value date, observation, file); paid first; X on each from the day after its value date (before and after Default); external costs only.
- **Payment order:** expenses, then the oldest installment in full (penalty, interest, principal), then the next; after Default: expenses, penalties, interest, principal.
- **Penalty X settings per loan:** daily rate (% per day), beneficiaries and shares; separate components in ledger and statements.
- **Payment order (F11):** recorded per loan; default as above (expenses, then oldest installment first); imported claims keep their contract order.
- **Early payment (F12):** interest to the day before receipt; the rest repays principal; future installments recalculated smaller, final maturity unchanged.
- **Cents (F13 B):** investors get whole cents; fractions carried per investor, loan and currency (a ledger position for undistributed fractions); kept after an exit; final largest-remainder distribution of the distributable amount.
- **Everywhere the same engine:** calculator (platform and public), projections, schedules, contracts, resale accrued interest, Smart Invest repayment groups (final), Overview income.
- **Imported claims:** keep their source convention (18.7).
- **Tests:** leap years, broken periods, all frequencies, holidays, early, partial and late payments with X, resales mid-period, exits and final cents.

Tests add: grace in business days, the pending window over a weekend (offers and listings hidden and back), value dates on t and t+1 recorded on t+2, several overdue installments, oldest-first allocation, Late beyond the Default days without a declaration, the Default declaration (refused before the Default days), X on the full amount after it, expenses recorded during Due and Late, the superadmin correction. The lawyers' check of the clause is followed when Vlad passes it on. Acceptance A19-A20.

Status 2026-11-19 (audit step 5, branch `u33-17-2`): done, with the limits at the end of this list.

- Engine: `backend/apps/platform_core/domain/interest_engine.py`, pure functions used by loans and servicing (servicing cannot import loans). It reproduces the cases A-D of the validated mechanics note (2026-11-18) to the cent (`platform_core/tests/test_interest_engine_186.py`).
- Loans (migration `loans` 0029): new direct loans get `interest_convention = act_365_fixed`; loans created before keep `legacy_monthly` and their schedules. New fields: payment frequency (monthly, quarterly, half-yearly, annual; the term must be a whole number of periods), grace business days (0-30), penalty X (% per day) and the investors' share of X (basis points; the rest goes to Garanta), payout date, Default declaration date. New types `full_at_maturity` and `custom_schedule` (imported rows: due date + principal, with the 18.6 checks). `interest_only_then_bullet` is periodic interest with the principal at the end, as before.
- Schedule: estimated from the planned payout day before funding; at the payout the ledger calls `confirm_engine_schedule_at_payout`, which writes a new schedule version from the real payout day (event `schedule_confirmed`). Each row keeps the payout-based date and the moved date (`original_due_date`) and its interest start (`interest_start`).
- Status: the oldest unpaid installment decides. Pending from the due date to t + 2 business days, then Due, then Late from the Late days. Late continues after the Default days. The status scan never declares Default: it opens one admin task "Default can be declared: <loan>" when the Default days are reached. The Default rules also apply to the legacy loans (their old automatic Default stops at Late); their rows show Due from the due date, without the Pending window.
- Default: admin action (Manage -> Late payments and Default), refused before the Default days; for an engine loan the whole amount is due on the declaration day, normal interest to that day included, then X on the whole amount. A superadmin can cancel a declaration made by mistake, with a reason of at least 10 characters, only while no payment or expense was recorded after it; both events stay; the holders get a correction notice (email and portal, topic `email.loan_default_cancelled`).
- Expenses (`servicing.LoanExpense`): amount, value date, observation, reference and an optional document of the borrower's document library; refused in Pending; X on each expense from the day after its value date; repaid first and booked to Garanta (ledger account `garanta_recovery_receivable`).
- Payments (engine loans): any amount with a value date; before Default: expenses (amount, then X), then the oldest installment (X, interest, principal), then the next; money beyond what is due is an early payment (F12: interest to the day before, the rest principal, later rows recalculated, same maturity; new schedule version). After Default: expenses, penalties, interest, principal. A payment more than everything owed is refused. The admin sees a preview of the split before recording.
- Investors (F13 B): whole cents; the fractions are carried per investor, loan and currency (`servicing.InvestorDistributionFraction`, ledger account `undistributed_fractions`); the last payment distributes the rest by largest remainder. Penalty X is a separate component in the distribution lines (investors' share only).
- Admin API under `/api/v1/servicing/admin/loans/<id>/`: `servicing-position/`, `payment-preview/`, `expenses/`, `default-declaration/`, `default-declaration/cancel/`. Admin console: loan form with the engine fields and the custom rows; "Record a borrower payment" with the preview for engine loans; "Late payments and Default" for every active, late or defaulted loan.
- Investor screens: schedule rows show Pending, then "Due · N days", then the late text; received payments show the penalty apart from the interest.
- Calculators: the public calculator and the project pages use the engine formulas in `site/format.ts` `plan()` (Actual/365 Fixed, payment frequency, interest-only periods, equal total installments, payment at maturity); the public projects API sends `payment_frequency` and `interest_only_months`. The platform project page and Smart Invest use the backend schedule rows (Smart Invest groups: custom schedule = principal and interest, full at maturity = payment at maturity).
- Limits: the public calculator does not know the bank holidays and grace days (the confirmed schedule can differ by some days and cents); the QA and demo seeds still make legacy loans (stated explicitly since audit S5-7); the expense document comes from the borrower's document library (no upload in the expense form); the admin manual is not updated yet; originator claims keep their convention until 18.7; the lawyers' check of the Default clause is still open.
- Vlad (2026-11-19): every loan may be reseeded when Phase 18 is done. Choice (the easiest path): no migration of the old loans; the QA and demo seeds move to the engine and all QA and demo loans are reseeded at the end of Phase 18 (before 18.14). Until then the old loans keep the legacy convention and only the Default rules change for them.

Audit step 5 fixes (2026-11-20, GPT audit of step 5):

- S5-1: the engine payment was already one transaction since the step 1 fix (`d8618e9`): the ledger posting, the events, the penalty state, the fractions, the holdings and the new schedule commit together. A test forces a failure after the ledger posting and finds nothing left (row-lock check on).
- S5-2: a payment whose carried fractions reach whole cents credits more than its own interest; the difference now comes out of the fractions account (`fractions_released_minor`) instead of a negative kept amount, which the ledger refused. Tested over eleven payments of three investors: after each payment the fractions account equals the whole cents of the stored fractions.
- S5-3: an expense moves the loan's position to its value date (penalties counted to it), so a payment cannot have an earlier value date; the loan must have been Due, Late or in Default on the expense's value date (not only today); the engine never pays an expense dated after the payment.
- S5-4: an early payment owes only the interest built up to its value date less what earlier early payments already paid of it (`OpenInstallment.interest_paid`). A second early payment on the same day or later no longer collects interest again.
- S5-5: the earlier recovery form refuses an engine loan (service and API); its receipts go through "Record a borrower payment".
- S5-6: one guard for the cancellation of a Default on every path: a borrower payment, an expense, a recovery receipt, a write-off or a Loan Originator repayment recorded after the declaration blocks it (engine, earlier direct and Loan Originator loans).
- S5-7: the model, the service command and the admin API create engine loans; the API cannot choose `legacy_monthly`. The earlier schedule needs `pre_cutover_contract_signed_on` before 19 November 2026 (`ENGINE_CUTOVER_DATE`; an import of a real earlier contract). The QA and demo seeds state the earlier schedule explicitly until the reseed at the end of Phase 18. A Loan Originator claim is never an engine loan (its loan is created with `legacy_monthly`, and the engine check also looks at the product). Migration `loans` 0032 (default only). Test modules written for the earlier schedule ask for the fixture `pre_cutover_loans`.
- S5-8: an expense idempotency key is bound to its request (loan, amount, value date, note, evidence, document); another request with the same key is refused; a parallel duplicate is caught and checked the same way.
- S5-9: interest and penalty fractions are two pools to the end, so a final penalty cent stays a penalty cent; the portfolio totals include the penalty of direct loans. Split rule: Garanta's part of penalty X is rounded down to the cent and the investors get the rest. Garanta's part of penalty X is posted to its own ledger account `garanta_penalty_income` (repaid expenses stay on `garanta_recovery_receivable`; migration `ledger` 0018).
- S5-10: a receipt that pays several installments records each investor's share under each installment event (same balance lot), so the investor's payments table and reports show each row.
- S5-11: the payout always writes a confirmed schedule version (`payout_confirmed_on` on each row), also when amounts and dates do not change; the comparison includes the unadjusted due date and the interest start.
- S5-12: a final write-off pays the investors the whole cents kept for them (largest remainder per pool, ledger `release_loan_cent_fractions`, from the fractions account to their balances); a sub-cent residue is recorded in the audit event.
- Not run here: the full test suites (after audit step 8) and PostgreSQL concurrency tests for the payment and expense paths.

#### 18.7 Originator claims (Q09, F02, F03, F04, C03, Q17)

- **Price:** `principal at the planned settlement day + accrued interest of the transferred rights` (the originator's contractual share excluded), one reference day for all investors: planned settlement = 1 business day after the funding end (success day). Shown before confirmation: principal, accrued interest in the price, total, first estimated payment, investor and originator percentages; bought interest never shown as earnings.
- **Settlement:** the day Garanta's account is debited for the payment to the originator, with both assignments signed (18.8); holdings and rights start then; if late, the price stays and the originator bears the extra days (transaction-document rule).
- **Failure (F04):** any borrower payment on the claim or any due date between publication and the debit makes the offer fail; all participations cancelled, money released to the available balances; re-checked right before the debit; never reactivated.
- **Scheduling:** the admin plans the offer between two due dates; publication is refused when the planned settlement day is not before the next due date or an installment is unpaid.
- **Convention (F03):** required field at import: Actual/365 Fixed, Actual/360, Actual/Actual ISDA, 30/360 Bond Basis, 30E/360; anything else is refused until supported.
- **Coming soon (Q17):** for originator offers too, with the opening email at the real opening.
- **Removes** the boundary-installment model (entitlement start, par purchase after the boundary, the old sentence).

Waits for: the first-assignment form (legal). The originator-agreement rule on extra days is prepared by the team (E-04); the platform keeps an optional placeholder clause. Acceptance A13, A19.

Status 2026-11-19 (audit step 6, branch `u33-17-2`): done, except the settlement on the debit day (18.8); the limits are at the end of this list.

- Price rule (`originator_claims` migration 0017): new offers use `accrued_interest` (the API and admin default). Offers created before keep `boundary_installment`. Since audit S6-4 the boundary rule cannot be chosen for a new offer (API, admin form and service default); it stays for a draft created with it and an explicit historical import (`historical_boundary_offer`, used by the demo seed until the reseed).
- Reference day: planned settlement = 1 settlement day of the currency calendar after the funding deadline. It is fixed when the offer is created, from the funding deadline, and is the same for all investors (an early close or a late settlement does not change the price).
- Price for a principal P: `P + A`, with `A = round half up(next interest x P / opening principal x accrued units / period units x investor interest share)` in exact integers. Units come from the claim's day-count convention (`platform_core/domain/day_count.py`: Actual/365 Fixed, Actual/360, Actual/Actual ISDA, 30/360 Bond Basis, 30E/360; required at import for the new rule).
- Publication is refused when the planned settlement day is not before the next due date, when an installment is due and unpaid, or when the convention is missing.
- Orders reserve `P + A`; the close pays the whole price to the Loan Originator (ledger activation with the accrued interest); purchases record the price. The holdings show the bought accrued interest apart, never as interest earned.
- F04: a due date reached before the settlement (daily scan, checked again at the close) or a borrower payment recorded by an admin (`POST /api/v1/originator-claims/admin/loans/<id>/offer-failed/`) fails the offer: all participations cancelled, the money released, the investors emailed; the offer never opens again.
- Q17: Coming soon for Loan Originator offers, with the opening emails at publication.
- Investor screens: Review & sign shows the principal, the accrued interest in the price, the total, the first estimated payment and the investor and originator shares; the boundary-installment texts are removed for the new rule.
- Limits: the holdings still start at the close (the settlement on the debit day with signed assignments waits for 18.8 / D-12); a payment on the claim is known to the platform only when an admin records it; the first-assignment form and the extra-days clause wait for legal.

Audit step 6 fixes for 18.7 (2026-11-20):

- S6-1: a close after a due date before the settlement fails the offer in its own committed transaction (participations cancelled, reservations released, one email per investor) and answers with an error; the offer never reopens. An investor's automatic close is refused instead, and the daily scan fails the offer the same day.
- S6-2: the close uses the server's business date; an earlier date is refused, the admin API ignores a date from the form and the form has no date field.
- S6-3: the accrued interest paid in the price is a return of the price: the portfolio totals, the activity and the transactions CSV, the income report (row "Accrued interest paid back") and the tax summary (information-only line) show it apart; only the rest is interest earned. Found with the new test: the first payment of an accrued-interest offer failed in the boundary-component code; fixed.
- S6-4: see the price rule above.
- D3: a borrower payment that fails an offer is recorded with its reference, value date, amount and evidence reference (on the cancellation record).
- Not done (follow-ups): a second-person check on the manual payment failure; the "awaiting originator settlement" state before the debit (with 18.8).

#### 18.8 Qualified signature and settlement (Q10, F01, F05, D7)

**Deferred (Vlad, 2026-11-19, D-12).** A short research comes first: how to integrate electronic signatures, who signs (Garanta for direct loans, the originator for originator loans, the seller for resales; this differs from Q10, where Garanta signs for the seller and originator claims pass through Garanta), and what is done on and off the platform. The bullets below are the earlier plan, kept until the research ends. Until then payouts, originator settlements and resales keep their current flows.

- **Provider:** evaluate Skribble, then compare Swisscom Trust Services (batch QES by one signer through the API, qualified time stamp, price, data location, long-term validation); a provider-neutral signing interface with a fake provider for development and tests.
- **Documents:** one assignment declaration per investment (EN first, DE in 18.13), PDF/A, signed with a personal QES in batches by an admin user with the signer permission (until further notice; later the managing director or the authorized deputy); stored in Documents with the verification data; never "signed" before success.
- **Flows:** direct loan: close -> signatures -> payout (interest from the payout); originator: upload of the signed first assignment (originator -> Garanta) required -> investor assignments signed -> debit to the originator = settlement; resale: both PIN confirmations -> Garanta signs for the seller -> settlement (money and holding move only then).
- **Errors:** "in preparation", retries, team alert, escalation after 24 h, the operation waits; retries respect the F04 cancellation and the money deadlines (18.4).
- **Archive:** signed originals and verification data kept for the legal period (to set).

Waits for: the provider contract and the templates; the lawyers' points are followed when Vlad passes them on. Acceptance A10, A13, A24, A27.

#### 18.9 Swiss creditor regimes (Q03, F06-F09)

- **Data:** UID mandatory for Swiss borrowers (direct and originator); external debts with creditor identification, financing ID, identical-terms group, signed declaration, checked by/on; the borrower's **mode** ("sandbox" or "10/20") with the confirmation person and date.
- **Total and counts per borrower UID:** original amounts of active loans, whole amounts in funding, originator claims (underlying loan once), external debts; EUR at the SNB rate of the day (source and date stored; manual entry when the rate source is down); counting rules of F07.
- **Modes (Vlad's model, confirmed 2026-11-17, E-02; replaces the per-project checkbox of round 2):** the mode is set per **borrower**, pre-selected "sandbox" for a new Swiss borrower (with an explanation), and confirmed by the admin before the first publication. **Sandbox mode:** total `T` below CHF 500,000, no creditor limit (the sandbox's CHF 1 million limit is then always met). **10/20 mode:** at most 10 relevant creditors per financing and 20 per borrower, no amount limit (applied at any total; stricter than the approved rule, which needs the 10 only from CHF 500,000, and it prevents an earlier project with more than 10 creditors from blocking a later large loan). **Switching:** to 10/20 only when the borrower has at most 20 relevant creditors and every open financing at most 10; to sandbox only when `T` is below CHF 500,000; never while a project is in funding; creditors and amounts of fully repaid loans no longer count. Banking Act (more than 20 depositors needs the sandbox, CHF 1 million) and withholding tax (ESTV circular 47: 10/20 non-bank creditors from CHF 500,000) are both met in each mode.
- **Dynamic minimum** where a limit applies: `min(R, max(1,000, ceil(max(0, P - F) / N)))`; usual minimum for investors already in the offer.
- **Checks:** at publication with the whole amount, at every investment path (order, claim, resale) under a lock per UID, and before closing (failure stops the close; admin decides, F08).
- **WW notice:** for borrowers in sandbox mode, a short text on the offer page and a separate notice with an **unchecked** confirmation in Review & sign (not supervised by FINMA; not covered by the Swiss depositor protection); proof of text version and confirmation stored. Until the legal text arrives, a placeholder (E-03): "[Placeholder - legal text pending] {Borrower} operates under the Swiss sandbox exemption from the banking licence and is not supervised by FINMA. Your investment is not covered by the Swiss deposit protection." The text is a setting with an "approved" flag; production refuses to publish a sandbox-mode project while the flag is off.
- **Pending (WW):** the notice text, and whether lenders who joined before a switch to sandbox mode must also receive it.

Waits for: WW validation of the regimes, counts and notice before real use. Acceptance A09.

Status 2026-11-19 (audit step 6, branch `u33-17-2`): done; the limits are at the end of this list. The 20-investor rule of MKT-DEC-028 is removed.

- Data (`entities` migration 0007, `originator_claims` 0018, `platform_core` 0012): `BorrowerEntity.uid` and `OriginatorLoanProfile.borrower_uid` (CHE-123.456.789, mod-11 check digit; required for a Swiss borrower at publication); `SwissCreditorRegime` per UID (mode, confirmed by and at, note); `BorrowerExternalDebt` (creditor, identification, bank or not, financing ID, identical-terms group, amount, currency, start and end, declaration reference, checked by and at); `SnbReferenceRate` (currency, date, CHF per unit, source; entered by an admin).
- Mode: a UID without a record is in the pre-selected sandbox mode; the first publication records it, confirmed by the publishing admin. An admin changes it in the admin console (Swiss creditor mode panel, `GET/POST /api/v1/entities/admin/creditor-modes/<uid>/`): never while a financing of the UID is in funding; to 10/20 only with at most 20 creditors and at most 10 per open financing; to sandbox only with a total below CHF 500,000.
- Total per UID in CHF: amounts of its loans in funding or running (Direct loans and Loan Originator claims) and of its external debts; EUR at the SNB rate of the day (refused when no rate is entered).
- Creditors per UID (F07): the investors of its loans counted once, a Loan Originator while it keeps part of a claim, and external non-bank creditors (banks count in the total only).
- Checks: at publication (UID, total in sandbox mode, places in 10/20 mode), at every investment path (order, allocation, claim purchase, resale; the order since audit S6-10) under a lock on the borrower's regime row (created in the pre-selected sandbox mode when a UID has none yet, for loans published before this step; a Swiss financing without a valid UID is refused since audit S6-5), and before the close (a failure stops the close; the admin decides). A resale buyer takes the seller's place in the financing when the seller sells his last holding of it, and in the borrower count only when the seller has no holding left in any financing of the borrower.
- Dynamic minimum in 10/20 mode: `min(R, max(minimum, round up to whole units of max(0, P - F) / N))`, with P = principal x minimum subscription for Direct loans and 0 for Loan Originator offers; an investor already in the financing keeps the usual minimum.
- Sandbox notice: settings `swiss.sandbox_notice_text` (the E-03 placeholder) and `swiss.sandbox_notice_approved`; a short text on the offer page and a separate unchecked confirmation in Review & sign; the allocation needs the confirmation and the text version (first 16 characters of its SHA-256), stored in the order metadata. Production refuses to publish a sandbox-mode financing while the text is not approved.
- Seeds: QA and demo Swiss borrowers get synthetic UIDs (`CHE-9xx...`, never real companies) and the 10/20 mode.
- Limits: the SNB rate is entered by hand (no automatic source); the notice is asked for primary orders only (not for resales or legacy claim purchases); the old setting `marketplace.swiss_borrower_max_investors` stays in the database unused; the re-check at the debit day comes with 18.8; WW validation of the counts and the notice is still open.

Audit step 6 fixes for 18.9 (2026-11-20):

- S6-5: a Swiss financing without a valid UID takes no order, allocation, claim purchase, resale or close (the UID is never guessed). `python backend/manage.py open_missing_swiss_uid_tasks --actor-email ...` opens one compliance task per such financing.
- S6-6: one status set for the totals, the counts and the mode change: "in funding" is `published` and `funding_close_failed` (a failed close keeps its reservations until it is closed again or cancelled).
- S6-7: an external debt counts on the dates it runs: started on or before the date and not ended (`ended_on` is the first day without the debt). The same rule for the non-bank creditor counts.
- S6-8: the UID's regime row is the one lock: mode changes, external debts, publication, order, allocation, claim purchase, resale and close take it (after the loan row). A new SNB rate locks every regime row. A true debt or rate is always recorded; when it breaks the mode, a compliance task opens and the financing actions stop at their own checks.
- S6-9: `OriginatorLoanProfile.underlying_financing_id` (migration `originator_claims` 0019): the originator's number of the underlying financing; one live offer per number and originator (a cancelled offer frees it); required before a Swiss claim is published; the borrower total counts each underlying financing once.
- S6-10: an order quotes the minimum under the regime lock and stores the inputs (`quoted_minimum_minor`, `quoted_creditor_mode`, `quoted_places_left`); the allocation checks again.
- Open for legal: whether a written-off claim that is still legally outstanding counts; the identity rule for external creditors (a registry identifier such as UID or LEI); the sandbox notice on resales; binding the notice approval to a text version.
- Not run here: PostgreSQL concurrency tests for these locks.

#### 18.10 Compliance (Q12, Q13)

- **Declarations:** beneficial owner, sources of funds (several), PEP (Yes / No / Not sure, details for Yes), yearly volume bands; company version; versioned records; review triggers; a necessary unresolved review blocks new investments, reservations and resale purchases (not a reminder before a future date); compliance role with deputy; re-verification date per investor with notices 30 and 7 days before; existing accounts asked at the next sign-in, required before the next investment.
- **Proof of securities:** required document categories per security type (configurable; the Q13 list as the start); named verification (person, date) by a dedicated "security verifier" role; publication blocked until complete; a new verification after an essential change, with history.

Waits for: compliance texts and bands; legal list of proofs per type and jurisdiction.

Status 2026-11-20 (audit step 7, branch `u33-17-2`): done; the limits are at the end of this list.

- Declarations (`kyc_compliance` migration 0007; rules in `platform_core/domain/declarations.py`): person or company; beneficial owner (Yes, or No with the name); sources of funds (several; savings ask where they come from, "Other" asks for an explanation); PEP of the investor, a close family member or close associate (Yes / No / Not sure; Yes asks for person, relation, function and country); yearly volume band (under 10,000; 10,000-50,000; 50,000-250,000; over 250,000); company details (company, representative, authority, controlling persons). Each submission is a new version, append-only also in the database.
- Reviews: PEP Yes or Not sure, another beneficial owner, source "Other" or a volume over 250,000 open one necessary review per investor (later triggers join it). Compliance closes it with an outcome, or asks for more information (email to the investor), and can open a review by hand. A review is not a refusal.
- Blocking: without a declaration, while a necessary review is open, or after the re-verification date, new investments are refused (primary order and allocation, Loan Originator claim purchase and its batch path, resale purchase). Account, documents, existing investments and withdrawals stay available. Existing accounts are asked on the Overview after sign-in; the declaration is required before the next investment.
- Re-verification: a date per investor set by compliance (internal risk, not a loan rating); notices 30 and 7 days before (daily job `reverification_notices`; after a missed run only the closest notice); compliance marks it done.
- Roles (`accounts_auth` migration 0015): `staff_roles` on admin accounts: compliance, compliance deputy, security verifier, security verifier deputy; granted by a superadmin and audited. A superadmin is not a reviewer or verifier without the role.
- Proof of securities (`loans` migration 0030; rules in `platform_core/domain/security_proofs.py`): the Q13 list per security type (setting `loans.security_required_proofs` can replace it); a security verifier links one document of the security per required proof and records the verification with name and date; an essential change (type, holder, value, valuation, scope, limit, documents) needs a new verification (history kept). Direct and Loan Originator publication are refused until every security that is not released has a current, complete verification.
- Screens: Profile & Settings -> Declarations; Review & sign shows why an investment is paused; Overview notices (missing declarations, review in progress, re-verification date); admin Compliance (declaration reviews, investor file, re-verification date, staff roles); admin loan Securities (proof of securities).
- API: `/api/v1/kyc/declarations/`, `/api/v1/kyc/admin/compliance/reviews/`, `.../reviews/<id>/decision/`, `.../investors/<id>/`, `.../investors/<id>/reverification/` and `.../complete/`, `/api/v1/kyc/admin/staff-roles/<user_id>/`, `/api/v1/loans/admin/loans/<id>/security-proofs/`, `/api/v1/loans/admin/securities/<id>/verification/`.
- Limits: the texts, bands and currency of the declarations wait for compliance; the list of proofs waits for legal (per type and jurisdiction); the "notice to the third-party debtor" for receivables is not a fixed requirement (the law decides); the re-verification of identity (Didit) is not started automatically; the gates `COMPLIANCE_DECLARATIONS_REQUIRED` and `SECURITY_PROOFS_REQUIRED` are always on and switched off only in the tests of other features.

Audit step 7 fixes for 18.10 (2026-11-20):

- S7-1: the account type sets the declaration subject: a company representative account gives the company declaration, a private account the person declaration. A different subject sent to the API is refused; the form shows the subject as text, not as a choice.
- S7-2: the final money step checks the compliance block again under the investor row lock (after the loan, regime and profile locks): primary allocation, Loan Originator claim purchase (also the batch path) and resale purchase. A review opened between the first check and the money step stops the investment.
- S7-6 and D3-D5: one unresolved necessary review per investor and one current re-verification date per investor, also as database constraints (`kyc_compliance` migration 0010). A manual necessary review joins the open one. `ComplianceReview.trigger_events` keeps each trigger (declaration version, manual reason, decision) with its date. A new declaration after "more information" opens the review again. A necessary review opens one admin task (`compliance_review`) and one email to the compliance team (`COMPLIANCE_ALERT_EMAIL`, else the operations address); closing the review resolves the task. Reviews and re-verification dates need an investor account.
- S7-3: the setting `loans.security_required_proofs` maps known security types to non-empty lists of known proofs, without blanks or duplicates; a wrong value is refused when it is saved, and a wrong stored value stops verification and publication. A verification is current only for the proof list it was made against, and only while each proof document is still linked to the security and exists.
- D8: these fields are now essential too (a change needs a new verification): rank, prior-ranking debt, valuation date, valuation source, appraiser, LTV counting, valuation exchange rate and its date, insurance. Verifications recorded before this change need one new verification.
- S7-4: when a loan has a security verification (all loans published under the proof rule), new primary orders, allocations, Loan Originator quotes and purchases, and resale purchases stop while a security that is not released has no current verification. Existing investments do not change. A new verification lets the investments continue. Recording a verification locks the loan row first, like publication and security changes. Loans published before 18.10 without any verification keep their earlier rules.
- S7-5: admin Compliance -> Investor compliance file: find any investor by name, email or ID, open the declarations, open a manual review (necessary or not) and set or complete a re-verification date, without an existing review.
- S7-7: the investment screens wait for the compliance status: while it loads, when it fails, or for an unknown reason, the confirmation stays off (the server checks again in any case). Settings -> Declarations shows an error with "Try again" instead of a form that guesses the account type.
- S7-8: the proof panel shows each linked document with title, type, date and full ID, the reason why a new verification is needed, and the verification history with the documents used. "Open" opens the file for an admin (audited as `loan.security_document_opened`; API `/api/v1/loans/admin/securities/<id>/documents/<document_id>/`). Only documents linked to the security, or used in one of its verifications, open.
- S7-9: database triggers (PostgreSQL and SQLite) keep the security verification history append-only (`loans` migration 0033).
- D2: one end-to-end primary test runs with both gates on (declarations and security proofs).
- Open for legal and operations: when the notice to the third-party debtor is required for receivables (per jurisdiction and situation); whether the person who records a security and the verifier, and the person who opens a review and the one who closes it, must always be different people (four-eyes); the final texts, bands and currency of the declarations.
- Known gap for the reseed at the end of Phase 18: the QA and demo seeds publish loans without security verifications, so with the always-on proof rule they need verified securities (or the reseed) before they run on staging.
- Not run here: PostgreSQL concurrency tests for the new locks and constraints.

Regression of 2 December 2026 (the review and its admin task; owner decisions of the same day):

- Cause: an admin resolved the task "Compliance review: <investor>" in Tasks. The investment block reads the review, not the task, so the investor stayed blocked and no open task was left.
- The task mirrors the review: `admin_ops` refuses to resolve or cancel a task of a `ComplianceReview` while the review is open (the related object type decides; a changed task type does not remove the guard). The review decision closes the task. A task closed alone opens again, with a new email to the compliance address, when a new trigger joins the review; the daily job `reverification_notices` opens it again for every open necessary review and creates a missing task (`sync_review_tasks`).
- Closing a review requires the version of the declaration the officer read. An explicit null means the investor had no declaration. If a submission changes the version, the server returns HTTP 409 and keeps the review and its task open. The officer reloads the file and reviews the current answers.
- Repeating the previous answers opens no second review when compliance already cleared those answers. Returning to a cleared risk level after an intervening change opens a new review if the submission has a Q12 trigger.
- A necessary review sends one closing email and one portal notice. The notice confirms the release of the declaration restriction or identifies a remaining declaration requirement. A nonblocking review also sends a closing notice if compliance previously contacted the investor or included a closing message.
- Tasks screen: the task opens as a wide view. The left side has the work of the task, with its record selected: the decision of a declaration review (file, outcome, message, more information, re-verification date), the KYC decision, the payout IBAN, a failed return, a withdrawal, a settlement calendar year, the Swiss creditor mode, and the account status for a closure request. Loans and finance queues are full screens: the task links to the loan in Manage or to Finance ops. The right side has the task record, its form and its history. The task API gives `subject_user_id` for more kinds of task (declaration reviews, KYC cases, payout IBANs, failed returns, withdrawals, statements). Compliance reads `?investor=<id>`, `?review=<id>` and `?reviews=closed` from the URL.
- The decision API requires `expected_declaration_version`. Settlement tasks open Finance with the exact originator and currency in `?settlement=<originator-id>:<currency>`.
- Not done: no data repair is needed (the daily job opens the stuck tasks again); the investor's Declarations screen does not yet say that unchanged answers need no new review (investor screens are in the design pass).

QA findings of 4 December 2026 (15 findings of the QA team and a second agent; branch `fix/qa-dec4`):

- Declarations form: the checks of `platform_core/domain/declarations.py` are made in the form before the request. Each message shows at its question or field, in the words of the server rule. A server refusal with one of these texts shows at its field too.
- Credit file: the public updates of a public loan load for an investor who does not hold the loan (`servicing.list_public_loan_risk_notes`; the website already shows them). A loan that is not public keeps its notes for its holders, and the screen then shows "no update", not an error. The keys of the two internal loan-to-value checks (`collateral_value_zero`, `collateral_value_exceeds_principal`) are never shown to an investor.
- Investment opportunities: the filters, the search and the sort stay for the visit (session storage of the tab). Smart Invest: each country shows one time, also when it has two spellings.
- The saved search belongs to the signed-in investor. Signing out clears it. Staff read-only views do not save it.
- Loan notes for non-holders use the public catalogue rules. Coming soon drafts and offers hidden from the catalogue do not show notes to non-holders.
- The amount released in Transactions is the full price recorded by the ledger, with accrued interest counted once. The investment screens name the first installment the investor is entitled to under the specific offer's pricing rule.
- 18.7, screens of a Loan Originator subscription: an order reserves the principal plus the accrued interest. This price shows everywhere: the Transactions rows (with the parts `principal_minor` and `accrued_interest_minor` in the metadata), the "Investment placed" notice, the result page, the "In funding" card, the order page and the reserved total. The orders have the new fields `accrued_interest_minor` and `reserved_amount_minor` (API schema changed, no migration). The claim purchase of a subscription order is no longer a second "Investment" row.
- 18.7, holding page: "Interest to be received" and "Projected total interest" do not count the accrued interest bought in the price that is still to come back (the same net amount as the investment review). The schedule rows stay the cash to come and name the bought part; the details show the price paid and its accrued part.
- Transactions: a resale shows one row for its money (the balance lot of the proceeds is not a second row), with the sale price, the accrued interest and the seller fee; a sold listing shows the same parts and the net amount. "Available balance" follows the real order of the postings: the ledger writes a wall-clock mark (`posted_order_ns`) on each journal entry, because a pinned QA clock gives every entry of a day the same time.
- Notifications: the newest notice is first also when several have the same time (outbox number as the second key). The bell asks again every minute and names unread notifications that are older than its list.
- Documents: the worker of the PDF reader is built with the extension `.js` (nginx has no MIME type for `.mjs`, so the browser refused it and no document opened); nginx also sends `.mjs` files of the build as JavaScript. The accepted terms of a resale listing and purchase show the loan, the currency, the price, the fee and the acceptance time.
- Admin: a task shows its assignee (list and task), "Assign to me" and "Remove assignee" save at once, and the history names the assignee and who made each change (`assigned_admin_name`, `actor_name`; API schema changed). The Coming soon form accepts a draft Loan Originator offer, as the server rule (Q17).
- Rejected: the disbursement fee above 10% (PAY-DEC-006 is enforced by the server and by the form, with and without an override; a test has the QA numbers).
- Open, waits for the owner: the cent fractions of an interest distribution (18.6, Q07 / F13 B). The engine works as decided: the fractions stay with each investor and are paid later. No code changed. Closed 2026-12-07 by the owner: no change (see the owner decisions of 7 December 2026).

QA findings of 4 December 2026, second list (8 findings; same branch):

- Recovery codes: "Copy codes" on the first setup and in Settings > Security > New codes. The clipboard gets the codes only, as plain text, one code on each line. The codes are still shown one time, and nothing is logged or sent.
- Missing declarations: the block text is "Complete your declarations (Settings > Declarations) to confirm this investment." (`kyc_compliance.declarations.BLOCK_MESSAGES`; the same text refuses an order, a claim purchase and a resale purchase). The notice at the top of Settings > Declarations says "before you confirm your investment".
- Borrowers: "Preview as investor" in the list and in the Edit form opens `entities/admin/borrowers/<id>/investor-disclosure-preview/`. The endpoint now also returns the story of "Meet the borrower" (`story`; API schema changed). It never returns the ownership, the bank notes, the KYB/AML observations or the risk notes.
- Manage loan: "Repayment schedule" shows paid and open principal and interest. Totals exclude penalties and expenses. Days past due do not by themselves mean the loan has Late status.
- Smart Invest: a maximum loan-to-value outside 0.01% to 100% shows the message of the server rule and keeps the investor on the step (before, 0 was cleared with no message). A limit shows all its decimals (0,01).
- Release an order's balance: search includes all loans. Each result shows whether its amount is requested, reserved, released or invested. A closed order has no current reservation. The console sends the selected loan ID with the release request. The server checks it before changing the order or the ledger. Closing a pending order does not move money.
- Withdrawal execution: the console verifies that the exact request is still open before it enables Finalize or Cancel. Selecting another withdrawal clears the bank references and evidence. After either action, the form is empty and the page address no longer names the completed withdrawal.
- Resale offer: "Annual interest rate" is the rate of the loan (`interest_rate_bps`; for a Loan Originator claim the investor rate, with the borrower rate in `underlying_interest_rate_bps`). The buyer's return stays "Projected annual return".

QA findings of 4 December 2026, third list (admin edit forms, dropdowns, the dark theme; branch `fix/qa-dec4-edit-forms`, on `codex/qa-dec4-followup`):

- Borrower "Edit": the saved record and its history both include each changed field. An admin can add a missing Swiss UID, including on an existing loan (S6-5). While a financing or external debt is open, an admin cannot replace or remove the existing UID or change the country from Switzerland. All direct loans and Loan Originator claims of the same UID count. See `plan/05_borrower_entity_portal.md`.
- Admin borrower list: a borrower on compliance hold stays in the list. The list filter `compliance_hold` was applied as "false" when the page did not send it (a boolean that is absent from a query string validates as false), so a borrower put on hold left Loans > Borrowers and could not be opened again.
- Audit of the admin forms for values that are not saved or not shown again. Server: every `save(update_fields=...)` was checked against the fields that the function sets; the request fields of each admin form were checked against the service and the answer. New tests send every field of the borrower, loan and Loan Originator edit requests and read the record again from the admin list; a new request field must get a value in the test (`test_*_edit_round_trip.py`). No other field was lost on the server.
- Loan "Edit": the 18.6 terms of "Create loan draft" (payment frequency, grace business days, penalty X and the investors' share of it) are in the form. They can be changed while the loan is a draft (the server rule) and are read-only after publication. Before, they could not be read or corrected after the creation. An emptied funding deadline is refused by the form (a loan always has one; the empty date was not sent and the old date stayed).
- Admin dropdowns show a stored value that is not in their list (before, the browser showed the first option).
- Edit preserves an unknown borrower country or financial currency. The history distinguishes an empty value from zero or false. A select with no stored value shows "Not set" when the list has no empty option.
- Create and Edit accept the contract penalty rate to four decimal places and the investor share to two. They reject invalid values instead of rounding them. A change to the penalty terms alone does not create new installment rows. An unchanged funding deadline can stay in the past; the deadline checks still apply to a new date and to publication.
- Admin console fields: text fields, date fields and text areas have the console's control treatment (the look of the dropdowns and the search fields). Before, they had the browser's own look, so each dropdown looked out of place in its form.
- Investor area dropdowns: one chevron in the colour of the theme. Corrected: the arrow of `.form-select` on the dark theme (almost not visible), no arrow on the currency dropdown of "Add a bank account", the browser's arrow on the sort of My investments, the registration dropdowns and the chapter dropdown of the credit file, a dark border on the "More preferences" dropdowns of Smart Invest, different borders of "Status" and "Sort" in My investments. Public site: the dropdowns of the enquiry forms have the site's chevron.
- Dark theme: the neutral notices (`.alert-info`, `.alert-light`) have dark colours (Overview: "Complete your declarations" and "Re-verification due by ..."). The document links of Review & sign ("Investment terms", "Risk information") have the text colour of the theme. Note for later fixes: the design's dark rules are in `@layer bxm-dark` with `!important`; a fix outside the layer cannot change a property that such a rule sets.

QA findings of 7 December 2026 (4 findings; branch `fix/qa-dec7`, on `main` f420203):

- Credit file documents: Loans > Borrowers > Credit file > Documents has "Upload document" (`POST /entities/admin/borrowers/<id>/documents/upload/`, multipart): a PDF, PNG or JPEG of at most 20 MB (recognised by its content), a name, the document type, "Show to investors", and the library details (category, document date, period, issuer, version, status). Like the documents of a loan (security review G-1), the file waits for its check: it opens, counts as proof of a security and is shown to investors only after an admin scanned the original file and confirmed its SHA-256 with a note (`POST .../documents/<id>/check/`, audited `borrower.document_check_confirmed`). The document list gives `checked`, the size, the SHA-256 and the file name. Financial years and facilities name a source document of this list (the select says when a document waits for its check), and their tables show the source. Before, the credit file showed only "No document is uploaded for this borrower" and had no way to add one. Service `entities/borrower_documents.py`.
- PDF reader (investor area): at a zoom above 100% the page scrolls to every edge, horizontally and vertically. The pages were centred flex items; a page wider than the box overflowed on both sides and its left part could not be reached. The pages now start at the left edge and centre with auto margins; the page box fits in the window, so the toolbar and the buttons stay in view.
- Create report: the From and To pickers stay month pickers (the design's month range, 18.3). A note under them says that a report uses whole months (first day of the start month to the last day of the end month, today for the current month) and names the exact days of the report.
- Notification bell: a green dot means unread. An outlined ring means all read. Clear dismisses the messages currently in that investor's inbox, not the emails or their delivery evidence (communications 0007). New messages stay unread. Both the bell and the Notifications page refresh every minute while visible. A regression seed restore starts with empty investor inboxes, including a seed saved immediately before this migration. A manual snapshot keeps its saved inbox.

Owner decisions of 7 December 2026 (open QA questions; same branch; `plan/22_u33_redesign_decisions.md`):

- Cent fractions of an interest distribution: closed, no change. The F13 B rule stays, and the payment preview and result get no extra line.
- Borrower success fee: "Create loan draft" has "Borrower success fee (%)", standard 2% (before, every new loan got the server default of 2% and the console could not set or show it before the payout). "Edit loan" shows it; it can change while the loan is a draft and is read-only after publication. The form accepts 0% to 10% with at most 2 decimals (for example 2 or 2.5) and stops the save with a message for another value. Edit sends the fee only when it changed. A stored fee outside the form range does not stop other changes. No server change: the loan record keeps 0% to 100% ("the admin knows the limit"), and the disbursement keeps its 0% to 10% check (PAY-DEC-006). Tests: `AdminEditForms.test.tsx`.
- Resale rate of a Loan Originator claim: kept as it is.
- Swiss UID change while a financing is open: already settled on `main` (commit a210131).

Legal documents, 7 December 2026 (the lawyers' set, one document at a time; branch `feat/legal-docs`, on `fix/qa-dec7`; owner decisions in `plan/22_u33_redesign_decisions.md`):

- Platform Terms of Use v2.4: a document type of its own (`platform_terms_of_use`, page `/legal/terms`). The account agreement (`registration`) is the General Terms & Conditions for Investors (`/legal/investor-terms`, also `/legal/registration`). Registration shows a separate box for the Terms of Use when a version is published, and the server requires and records its acceptance (`terms_of_use_document_template_version_id`, `accepted_terms_of_use_checkbox_labels`; API schema changed). With no published version there is no box.
- Fee Schedule: a document type for reading only (`fee_schedule`, page `/legal/fees`): no checkbox, and an acceptance is refused.
- Official PDF of a version: `POST /documents/admin/templates/pdf/` (superadmin, PDF, at most 20 MB), then `document_pdf_file_id` in the new version. The content hash covers the PDF's SHA-256; publication marks the file checked; the public "Download PDF" returns the file after a SHA-256 check. Admin console: "Official PDF" in Create version, a PDF column in the version list and the PDF in the publish confirmation.
- Users see the title of a document, never a version or a date: legal pages, the footer documents, Documents (platform documents), the holding's documents and the investment confirmation note. The download file name has no version.
- Public footer: "Terms of use", "Investor terms" and "Fee schedule" (before: "Terms & conditions"). The registration and Documents titles of an accepted account document are the title of the accepted version (before: always "Lender user agreement").
- `docs/legal/platform-terms-of-use`: the source (.docx, with hq@banxum.com in clause 17 and without the "WW REVIEW" footer mark), the official PDF, the page text and the manifest. `python backend/manage.py publish_legal_document docs/legal/platform-terms-of-use --superadmin-email <email>` publishes it (nothing changes when it is already current).
- Tests: `documents/tests/test_official_pdf_and_new_categories.py`, `accounts_auth/tests/test_registration.py`, `RegistrationTermsOfUse.test.tsx`, `adminConsole/AdminDocumentPdf.test.tsx`, the legal page tests.
- Privacy & Cookie Notice v1.5 (document 02): the eleven blanks of the lawyers are filled with the platform's facts (see `docs/legal/README.md`; two facts stay "[to confirm]": the Didit retention set by Garanta and the web server logs). New read-only category `privacy_notice` (page `/legal/privacy`); `/legal/cookies` opens its section 7 and the separate cookie page is removed. Cookie settings lists every cookie and storage item before consent (`site/cookieInventory.ts`; `legalTexts.test.ts` compares the list with the keys of the code); `#cookie-settings` opens Cookie settings on any public page, and the investor area footer links it. Footer: "Privacy & cookies". The imprint carries the DB-IP credit. A legal page shows a heading "3. Fees" of its third section as "Fees" (the page numbers its sections).
- Investor GTC v3.37 (document 03, the account agreement, category `registration`): the review marks are removed (title line, "REVIEW MARKINGS", "REVIEW NOTE", footer); two boxes at registration (manifest). `docs/legal/investor-gtc` holds the source, the official PDF, the page text (the Party 2 table and the formation record use the variables `investor.*` and `formation.*`) and the manifest.
- Contract formation (GTC 1.3, 23.3): the KYC approval records `documents.ContractFormationRecord` (append-only: acceptance, admission and its actor and KYC case, Contract Effective Time = the later of the two, verified party particulars, reference). The registration copy in Documents is rendered with these values ("Pending" before admission); the public page says "[completed in your individual copy]". Legal pages keep a document's own clause numbers when it has unnumbered parts (GTC "Common Loan Administration Terms").
- Swiss tax residents only (GTC 22.2): `Loan.swiss_tax_residents_only` (draft only; Create and Edit loan, Loan Originator import) and `InvestorDeclaration.tax_residence_country` (Declarations, required; "XX" = another country; not a review answer). The server checks it at the primary order, the allocation, the Loan Originator purchase and the resale purchase; the project page and Review & sign show the rule (API schema changed).
- Cent fractions follow a resale (GTC 16.3, 28.5; replaces F13 B for resales): `servicing.engine.transfer_fractions_on_resale` at the resale settlement (in proportion when the seller keeps another position).
- Transactions (GTC 9.5): the Investment entry and the Loan Originator claim purchase have `iaa_reference` and `assignment_effective_at`, shown in the details. Add funds says to transfer only from an account in the investor's own name (GTC 5.3). The investment document of a direct loan states penalty X and the investors' share (GTC 23.2).
- Open: GTC point 9 (the loan's fixed common terms, with the IAA); the Fee Schedule text; the next documents of the set.

#### 18.11 States without an HTML reference and kept public pages (Q23, Q24)

- The seven cases: funding closed / payout pending; funding failed or cancelled; written-off claim; restricted, locked or closed account; re-verification in progress; security for accounts (password + factor + PIN); company investor and representative (team-managed).
- Kept public pages in the U33 public style: All projects (open, funded, repaid, filters), Statistics (real data, CHF/EUR separate), Help (full list, with the How it works content), Guides (useful ones), newsletter pages.
- Built with U33 components, desktop and phone, Light and Dark, with the same care as the designed screens; listed in the design TODO for the designer's later review.

Status 2026-11-20 (audit step 7, branch `u33-17-2`): done. Check of the seven cases against the platform:

- Funding closed, payout pending: the investment state "Funded" (My investments, investment page), separate from Repaying (built in S3).
- Funding failed or cancelled: the released reservation is an entry in Transactions with its reason (Q26, 18.2); the money is back in the balance.
- Written-off claim: the state "Written off", separate from Default and Repaid; recoveries stay recordable (built in S3 and 17.4).
- Restricted, locked or closed account: the account screen with the reason and the remedy (built in S5).
- Re-verification in progress: new in this step: the Overview shows the date set by compliance, then "overdue" (withdrawals stay possible); Profile & Settings -> Declarations shows the same; a compliance review in progress has its own notice. The identity re-check stays the existing Didit state "Re-verification required" on the verification screen.
- Security for accounts: password, second factor, PIN or authenticator app (18.5).
- Company investor and representative: registration says that companies are onboarded by the team; the Declarations form has the company version.
- Kept public pages: All projects (open, funded, repaid, with filters), Statistics (real data, CHF and EUR separate), Help (with the How it works content), Guides and the newsletter pages are in the U33 public style (S6, 18.2, 18.3); no change in this step.

Correction 2026-11-23 (design 1:1 pass, branch `u33-design-1to1`): the line above was not correct. On 2026-11-20 these pages still used the October shell and skin (`html.bxs`, `site.css`); only their texts had changed (QA known gap G17). They are now U33 public pages (`site/u33/pages/Projects.tsx`, `Help.tsx`, `Guides.tsx`, `Statistics.tsx`, `Notice.tsx`; the October shell, skin and pages are deleted). All projects uses the design's opportunity cards and calculator; Help keeps the How it works part; the texts that did not agree with the platform rules were corrected (fees capped, interest frequencies, late payments and default, resale 0-102%, tax report).

Design 1:1 pass, 2026-11-23 (branch `u33-design-1to1`, on top of the deployment changes of PRs #1-#7): every investor and public screen was compared with the design captures at 1600 px and 390 px. Changed to match the design where no flow or rule disagrees: opportunity filters (maximum loan-to-value, borrower country, repayment structure, "Custom..." values); Add funds opens on the loan's currency; the Documents row shows the loan and links to the investment (API `holding_id`, `loan_title`); the investment page ("View project" first, "Download schedule", "Repayment schedule"); the resale list (flag, "Ends", one decimal); Smart Invest (the opportunity card figures, Cards/List, "Newest"); Transactions ("Borrower · Loan"); Reports (the Period select); Bank accounts (EUR first, bank name); Personal details (agreements row, "Next review by"); notification settings layout; Review & sign help button; credit file cover label and security disclosures; sign-in texts. Logic found on the way: the loan's payment frequency was missing in the investor payloads, and publication refused quarterly, half-yearly, annual and full-at-maturity loans (fixed, with tests). The differences that stay are in the QA file `BANXUM-Platform-Flows-QA.md`, chapter 23.

#### 18.12 Privacy, cookies and security review (Q24.4, A02, D5)

- Inventory of data, purposes, providers, storage countries, transfers, retention and cookies from the code and the settings, with Vlad's facts of 2026-11-17: the current server and AWS snapshots in Zurich (`eu-central-2`); SendGrid (existing account); Twilio Verify; Didit; the IP database; Google Analytics (loaded only after consent); retention at the legal limits (identity/AML 10 years after the relationship, accounting and payments 10 years, contracts 10 years after they end, sign-in history 365 days); the support address as the privacy contact.
- Privacy and cookie texts in English from Swiss references, adapted to the real app (`banxum_device` and the trusted-device cookie listed); cookie settings match the texts.
- Internal security review against OWASP ASVS level 2 (sign-in, sessions, recovery, financial authorization, account isolation) with a written report and fixes; prepare the scope of the independent external test before real money.

Status 2026-11-20 (audit step 8, branch `u33-17-2`): done; the gaps are at the end of this list.

- Privacy notice and cookie policy (`frontend/src/site/content.ts`, English, version 2.0): drafted from the code and the settings with Vlad's facts of 2026-11-17: controller and contact; data per area (account, identity check, declarations, money and investments, security, messages, website); purposes and legal bases (FADP, GDPR); recipients (Didit, Twilio Verify, SendGrid, hosting, AWS backups in Zurich, banks, authorities, auditors and lawyers, Google Analytics only after consent); the Have I Been Pwned range check; transfers abroad; retention (AMLA art. 7, CO 958f, CO 127, sign-in history 365 days, enquiries 24 months, newsletter 30 days after it ends); rights and the FDPIC; security; the DB-IP CC BY 4.0 attribution. Cookies: `sessionid` (session ends at sign-out or 2 hours after sign-in), `csrftoken`, `banxum_device` (2 years), `banxum_trusted` (30 days, on request), the cookie choice and local settings; Google Analytics only with consent; no advertising cookies. The cookie notice and "Cookie settings" already match (necessary always, measurement only with consent).
- Facts still to confirm are marked "to confirm" in the text: hosting provider and country, SendGrid region and data processing terms, Didit place of processing, safeguards per provider.
- Internal review against OWASP ASVS 4.0.3 level 2 (report delivered to Vlad, not kept in the repository). Fixed: the API denies by default (`DEFAULT_PERMISSION_CLASSES = IsAuthenticated`); the public views declare their permissions. (Corrected by the audit step 8 fixes below: revision 1 of the review had wrong "Met" lines.)
- Scope of the independent external test: in the review report (authentication and recovery, sessions, financial authorization, account isolation, business logic, files, configuration, public site; staging with synthetic data).
- Gaps before real money: malware scanning of uploaded files; the CSP update and consent gating when Google Analytics is added (it is not in the code yet); central alerting of security events; secret scanning in CI; backup restore tests; key rotation procedure; the "to confirm" facts of the privacy notice.

Audit step 8 fixes (2026-11-20):

- S8-1: the account tables keep only keyed IP hashes (since audit step 4, S4-1; the audit read the step 8 commit, which came before that fix). The raw IP address is kept in one model only, the clickwrap evidence (`documents.DocumentAcceptanceEvidence`, contract evidence, decision of audit step 4), and in the web server logs. The privacy notice (version 2.1) now names both places, the purpose, who can see it and how long it is kept. Test `test_only_the_clickwrap_evidence_keeps_a_raw_ip_address` fails when a new raw IP column appears.
- S8-2: the notice lists only the automatic deletions that exist (sign-in history and ended sessions 365 days, the current value of `security.sign_in_history_retention_days`; enquiries 24 months; newsletter 30 days after it ends; each with a boundary test). All other records have no automatic deletion yet: the notice says so, gives the legal minimum periods, and marks the detailed schedule "to confirm" (SEC-DEC-003 until legal approves a schedule; plan 17 updated).
- S8-3: Google Analytics is not loaded (CSP `script-src 'self'`), so the notice and the cookie policy say that measurement is planned and not active; the cookie dialog says "not active today". The cookie policy lists every cookie, local-storage key and session-storage key with purpose and lifetime, and says that deleting site data also removes the cookie choice. The registration and sign-in flow state (name, email, phone, country) moved from local storage to session storage; an older copy in local storage is removed on the first read. Test `frontend/src/site/legalTexts.test.ts` keeps the key list in step with the code.
- S8-4: the review (revision 2, delivered with the audit response) is checked against the code after the step 4 to 7 fixes, with a test for each "Met": the admin password policy (S4-5), the account-wide sign-in limit and SMS limits (S4-2), the code issuance under the account lock (S4-3) and the locked compliance check (S7-2). V7.2, V8 and V12 are "Partly". The PostgreSQL race and hardening tests pass on a local PostgreSQL 16 (41 tests, including the auth races, the Swiss creditor limit, the compliance races and the proof tests).
- S8-5: CI already ran `pip-audit` and `npm audit`; both failed. DRF 3.17.2 -> 3.18.3 and Pillow 12.3.0 -> 13.0.0 (45 advisories), and the unused direct dependency `zod` removed (1 high advisory; it stays only as a development dependency of the lint plugin). Both audits now pass on the committed lock files. Secret scanning is still a gap.
- S8-6: the external test scope names cases with the invariant to test for the sensitive codes, settlement calendars, returns, the interest engine, Loan Originator offers, Swiss creditor limits, the compliance block, proof of securities, reports and CSV, and signed links, each with race, replay, duplicate-callback, cross-account and cent-level reconciliation checks.
- D5: every public endpoint says `permission_classes = [AllowAny]` (no empty lists); the 11 declarations cover 15 endpoint classes.
- Full backend suite on PostgreSQL 16 (first time in this phase) found two faults that SQLite cannot show: a returned withdrawal locked its row together with a nullable related row (`FOR UPDATE cannot be applied to the nullable side of an outer join`; now `select_for_update(of=("self",))`), and the QA restore truncated tables with pending deferred constraint checks (now `SET CONSTRAINTS ALL IMMEDIATE` before the flush and `DEFERRED` again for the load).
- Drift fixed: plan 17 (current sign-in and retention state), the nginx header comment. The settings comment on passwords was already corrected in audit step 4.
- Open for the owner and counsel: the legitimate-interest basis for security and sign-in history; provider regions, contracts and transfer safeguards; the retention schedule; server log retention; a malware scanner before real money.

Re-audit fixes (2026-11-20, after the cross-step re-audit of steps 1-8):

- 18.4 (R3-1): a failed balance return that was closed (resolved, or "no money left") opens again when its lots have money again; the ageing scan does this before it reads the open failures, and writes an audit event and an urgent task. A failure is not closed while a requested withdrawal still holds its lots.
- 18.6 (R5-1): the repayment idempotency fingerprint includes the Garanta penalty split, so the same key with another split is refused. (R5-2): a replay of the cent-fraction release returns the lots it made the first time, or is refused when they do not match; it never makes new lots.
- 18.7 (R6-1): the automatic close after the last allocation of a Loan Originator round runs the F04 cancellation and fund release at once, for any actor. (R7-2): the LO quote, the purchase and the maturity close lock the loan first (lock order loan -> regime -> quote -> profile), so a proof change and a purchase cannot overlap.
- 18.10 (R7-1): migration `kyc_compliance` 0010 merges duplicate open reviews and current re-verifications before it adds the unique constraints.
- 18.5 (R8-1): registration by SMS works when the email link opens in a new tab: the session gives a masked phone number (`phone_number_masked`) and the screen uses it.
- R8-2: `make api-schema` fails when the schema generator reports an error or an invalid choice override; the two stale overrides were removed.
- Loan documents (owner's choice: upload per LO claim): admins upload PDF, PNG or JPEG files (20 MB at most) to a loan (`loans.LoanDocument`, files under `loans/<id>/documents/`, internal scope). Each file waits for an audited manual check (note of 5 characters or more) until a malware scanner exists (G-1); only checked files can prove a security. Loan Originator claims, which have no borrower record, can now be published with proofs.
- Seeds work with the declaration and proof gates on: QA, reset and demo loans use the interest engine and get synthetic, checked proof files ("Synthetic seed data (no real check)"); the LO demo catalogue v3 uses accrued-interest pricing and retires v1/v2 offers; the QA investor gets a synthetic declaration.
- Deployment (P-4, P-6, rehearsal): the Deploy workflow runs the settings check, takes a database backup, stops the old backend, then migrates with a time limit; it prunes only this project's dangling images. The scheduled-job monitor treats assisted-recovery links as a frequent job (5-minute cron line).
- Confirmation run (2026-11-21): the Deploy workflow stops the old backend before the backup (exact cut-off; a failed backup starts it again); `make api-schema` keeps the generator exit status; a loan-document check needs the SHA-256 of the file scanned outside the platform (it must match the stored copy), and "Open" shows only for checked files; a security verification ends when a proof file is no longer clean; the masked phone number keeps 1-, 2- or 3-digit country codes.
- Migration rehearsal 7368caa -> head on PostgreSQL 16 with data made by the old code: 69 migrations in 15.6 s, no rows lost, money rows unchanged, all data migrations as expected; the old backup restores and runs the old code (record delivered with the re-audit response, not kept in the repository).

#### 18.13 Translations (final phase before launch)

- Switch the multilanguage work back on: export all texts with context; professional de-CH review (the ~1,280 drafts first, consistency with the design's ~830 texts); German emails, notifications, confirmations, server messages and generated documents (account language only); German contract documents (legal); public site DE/FR from the design translations, updated; reviewed language variants of published admin content (not the admin interface); "Available in English only" note for a single missing content item.
- Check A04 and A06 in both languages.

#### 18.14 Launch readiness

- Recorded validations: WW (regimes, counts, notice, penalty clause, resale mandate, first assignment, 60-day reading), bank (processing time, cut-offs, debit proof, calendars), legal (templates EN/DE, recovery costs, proofs), operations (service capacity, owners and deputies), licence (Q22), external security test.
- Test accounts reset; production settings (addresses, domain, keys); the design acceptance matrix A01-A30 passed in the implemented app; the go-live checklist (section 19).

Order (audit steps in 18.0): 18.2 -> 18.3 -> 18.4 -> 18.5 -> 18.6 -> 18.7 + 18.9 -> 18.10 + 18.11 -> 18.12; 18.8 after the signature research; then 18.13 and 18.14.

## 9. Critical End-to-End Scenarios

These scenarios should become automated end-to-end tests or scripted UAT checks.

### Scenario A: Natural-Person Primary Investment

1. Investor registers.
2. Investor accepts registration terms.
3. Investor verifies phone.
4. Investor completes Didit KYC successfully.
5. Admin reconciles CHF deposit.
6. Investor sees investable balance.
7. Investor opens full loan detail.
8. Investor confirms email code.
9. Investor accepts primary-market terms.
10. Investor places investment.
11. The funding deadline passes with at least the published minimum subscription met.
12. The scheduled resolver closes funding at the accepted amount and creates holdings; the full accepted principal moves to the borrower disbursement payable and the planned fee is recorded as evidence only.
13. Admin finalizes the borrower disbursement; the borrower success fee is booked as Garanta revenue at disbursement.
14. The existing holding reflects the disbursed loan.
15. Investment document is available for on-demand generation in the investor/admin document history.

### Scenario B: Deposit Ageing and Forced Withdrawal

1. Investor deposit is credited with bank value date.
2. Day 25 reminder is sent.
3. Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Day 30 passes; the lot can still fund a loan whose remaining subscription window ends before its day-58 last day. A longer window is rejected without changing the source balance.
4. Day 46, 53, 56 and 57 reminders are sent.
5. Day 58 (last day) reminder is sent; the lot is withdraw-only.
6. On day 59, if usable IBAN exists, the forced withdrawal (automatic return) is created.
7. If no usable IBAN exists, the lot stays withdraw-only on days 59 and 60 with day-59 and day-60 notices; after day 60 the account enters penalty/freeze mode.
8. Penalty-mode sources cannot be invested; FX and secondary-market purchases are blocked until overdue balance is resolved. Withdrawal remains available as the exit path.

### Scenario C: Repayment in Advance (Early Repayment)

1. Loan is healthy.
2. Next regular installment is 1,000 CHF.
3. Admin opens Loans > Manage > "Record borrower repayment"; the fixed regular amount does not match, so admin checks "Repayment in advance", enters 3,000 CHF, and selects the borrower repayment bank date.
4. System previews the allocation and both the old and the new schedule; admin confirms.
5. Payment covers all unpaid scheduled interest of installments due on or before the bank date.
6. Payment covers pro-rata accrued interest on the outstanding principal up to the bank date.
7. Remaining amount reduces outstanding principal.
8. Future installments are regenerated as a new schedule version with original due dates preserved and the first regenerated installment's interest prorated.
9. Investor distributions are credited to balances.
10. A full payoff would mark the loan repaid.

### Scenario D: Secondary-Market Sale

1. Investor holds claim in active loan.
2. Investor lists one full holding.
3. System calculates current principal, transfer price, discount/premium, accrued interest, and maker/taker fees.
4. Investor accepts listing terms and confirms email code.
5. Buyer accepts listing with eligible balance.
6. Buyer accepts purchase terms and confirms email code.
7. Buyer balance is debited.
8. Maker and taker fees are posted.
9. Seller proceeds are credited.
10. Claim transfer is recorded.
11. Accepted-document artifacts are available on demand; buyer/seller notification emails are sent where configured.

### Scenario E: FX Exchange

1. Investor has EUR balance.
2. Investor requests EUR to CHF quote.
3. Provider rate passes sanity checks.
4. Quote is fixed for 1 minute.
5. Investor confirms email code and executes.
6. EUR balance lot is consumed.
7. CHF balance lot is credited with inherited ageing deadlines from the consumed EUR source entries.
8. FX fee is posted.
9. Admin sees the net FX settlement delta in the daily delta report.

### Scenario F: Default and Recovery

1. Borrower misses due date.
2. Loan/installment becomes late at day 5.
3. Loan/installment becomes default at day 16.
4. Admin uploads public note or sends affected-lender communication.
5. Admin records gross recovery, external legal/recovery costs, third-party recovery costs, whether Garanta recovery fee applies, net received, note, and evidence.
6. System applies the universal waterfall: legal costs/recovery fee, penalty/default interest, contractual interest, then principal, with contractual interest cutoff at default and separate default/penalty interest where applicable.
7. System allocates lender-facing recovery buckets pro rata to lender holdings based on current principal balance.
8. Investor balances are credited.
9. Default/recovery report reflects gross-to-net, recovery costs, recovery fee, waterfall category split, lender allocation, and rounding difference.

### Scenario G: Loan Originator Subscription, Activation, and Settlement

1. Admin completes off-platform KYB/AML for a Loan Originator and records verified
   settlement instructions.
2. Admin creates a current originator-claim loan, enters anonymized borrower
   disclosure, funding deadline, activation-boundary installment and resulting
   principal, interest/penalty participation bps, minimum investment, optional
   originator-retention bps, and imports the full contractual schedule/payments.
3. The importer rejects any non-conserving schedule, unsupported repayment pattern,
   inconsistent payment history, or future principal that does not amortize the
   current outstanding principal to zero.
4. Admin publishes only if the originator is active, the loan is performing/off
   hold, sellable principal remains, the boundary terms reconcile, and the finite
   funding deadline is valid. Routine later KYB expiry does not block deterministic
   close or activation, but an explicit hold/adverse status does.
5. Investor sees the Loan Originator, underlying coupon, nominal participating
   yield, separate interest/penalty participation, minimum investment, retention,
   funding deadline, borrower disclosure, and post-boundary projected cash flows.
6. Investor accepts current primary terms, confirms the sensitive-action email
   code, and allocates an at-par order. Eligible balance lots move to funding escrow.
7. Full subscription auto-closes; at deadline, any positive round closes and an
   empty round cancels. Successful close atomically creates active holdings and
   post-boundary entitlements and moves escrow to originator payable. No boundary
   receipt or manual activation is required. The original boundary installment
   belongs wholly to the LO and is recorded separately when Garanta receives it.
   Processing failures preserve reservations and trigger urgent alerts plus
   automatic retry; admins cannot substitute cancellation for a qualified close.
8. Finance Ops groups activated originator amounts by originator/currency. A task is
   created when the oldest amount reaches day 3; admin settles the complete selected
   batch no later than day 5 and attaches bank evidence.
9. On a post-activation borrower repayment, admin uploads a replacement CSV revision preserving all
   historical payments and adding exactly the new payment. BANXUM allocates
   investor principal ownership and declared interest/penalty participation exactly,
   preserves any declared originator-retention floor after minor-unit rounding,
   creates investor balance lots, and accrues originator servicing payable.
10. A performing investor holding can be sold on the secondary market at par or a
    discount without disclosing private acquisition economics. Non-performing claims remain
    non-listable until an impaired-claim entitlement/pricing policy is implemented.

## 10. Ledger Design Requirements

The ledger is the highest-risk component and should be implemented early and tested heavily.

Required characteristics:

- Double-entry postings.
- Immutable journal entries.
- Atomic posting inside database transactions.
- Deterministic account mapping.
- Currency-specific postings. Do not post cross-currency entries without explicit FX bridge records.
- Every user-facing balance must reconcile to ledger accounts and active balance lots.
- Every platform fee must be posted separately from investor principal/interest.
- Every correction must use reversing or compensating entries.
- Ledger postings must reference the source domain object.
- Ledger entries must include:
  - event id.
  - event type.
  - booking date.
  - value date.
  - effective date.
  - created timestamp.
  - currency.
  - gross amount.
  - net amount.
  - debit account.
  - credit account.
  - lender reference where applicable.
  - borrower reference where applicable.
  - loan/project reference where applicable.
  - bank/PSP reference where applicable.
  - evidence reference where applicable.
  - tax metadata and tax-category placeholders.
  - source type/id.
  - actor type/id.
  - idempotency key.
  - audit event id.
  - reversal/correction history reference where applicable.
- Client-money/settlement flows must not be posted as Garanta revenue. This includes lender principal, borrower repayments, interest distributed to lenders, deposits, withdrawals, and recovery distributions.
- Garanta P&L-relevant items must be posted separately, including Garanta fees, borrower success fees, secondary-market fees, FX margin/fees, penalties/handling fees if activated, and operating costs.

Recommended internal ledger account groups:

- Collection cash by currency.
- Investor liabilities by currency.
- Investor balance lots by source.
- Suspense/unmatched cash.
- Loan funding escrow/liability.
- Borrower disbursement payable.
- Platform fee income.
- Borrower success fee income/accrual.
- Secondary-market fee income.
- FX fee income.
- Withdrawal payable.
- Refund payable.
- Penalty income or liability treatment, subject to accounting decision.
- Recovery distribution payable.
- Recovery gross amount memo/reporting category.
- Externally deducted legal/recovery cost category.
- Third-party recovery cost category.
- Recovery fee revenue.
- Default/penalty interest payable/category.
- Recovery rounding difference account/category.

## 11. Schedule and Repayment Calculation Requirements

The schedule engine should be deterministic and versioned.

Requirements:

- Store schedule version.
- Store calculation inputs.
- Store rounding rules.
- Store installment rows as persisted records.
- Never silently mutate paid installments.
- Future schedule recalculation creates a new schedule version or superseded future rows.
- Payment events are the source of truth for modifications.
- Admin manual override is allowed at schedule creation, and all overridden rows must be marked as admin-overridden.
- Post-launch restructuring outside payment events is not a v1 feature.

Default assumptions to implement unless later changed:

- Due/late/default status checks use calendar days.
- Interest is an annual nominal rate.
- Monthly installments are the default installment frequency.
- Currency minor-unit rounding on each installment line.
- Final installment absorbs rounding residue.
- Interest rate stored with sufficient precision, not rounded only to display precision.

## 12. Balance Ageing Requirements

Balance ageing must be source-lot based, not account-total based.

Each lot needs:

- source type: deposit, installment, secondary-market proceeds, FX proceeds, refund, correction, penalty reversal.
- received timestamp.
- bank value date where applicable.
- internal effective timestamp where applicable.
- Loan-specific investment eligibility within the original 60-day holding deadline.
- 60-day withdrawal deadline.
- reminder state.
- penalty state.
- freeze state contribution.

Rules:

- Deposits, installments, secondary-market proceeds, and FX proceeds are all subject to ageing.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Sources remain potentially eligible before their day-58 last day (2026-10-16; before: day 60); eligibility depends on the selected funding window.
- Primary-market orders require each reserved source's last day to be later than the final subscription date.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Lots not invested after 58 days are returned automatically (forced withdrawal) where a usable IBAN exists; the 60-day legal limit stays the penalty boundary.
- If no usable IBAN exists after day 60, financial actions are frozen except adding usable IBAN.
- Superseded 2026-11-19 (18.4; PAY-DEC-017 in `plan/10_payments_ledger_custody.md`, U33-DEC-03, U33-DEC-04): day 56 is the last day, the return is requested on day 57 or the settlement day before so that the debit is by day 59, notices come 14, 10 and 3 days before, a lot funds a direct loan only if the funding close plus the payout margin is by day 56, and there is no penalty and no penalty mode. Earlier text: Penalty default is 1% simple daily penalty after day 60, env/deployment-configurable, capped at the remaining overdue source balance, never negative, with terminal `penalty_exhausted` source status if fully consumed.
- FX conversion does not reset ageing for the target-currency lot. The target lot inherits deadlines from the consumed source lots; when multiple source lots are consumed, v1 uses the earliest consumed investment and withdrawal deadlines while retaining source lineage.

## 13. Authorization Matrix

Launch roles:

- Superadmin.
- Admin.
- Investor.
- Legal-entity lender representative, if enabled.

Superadmin:

- Manage admin users.
- Manage platform parameters.
- Manage currencies.
- Manage collection accounts.
- Manage templates.
- Access all admin operational screens.

Admin:

- Create and manage borrowers.
- Create and manage legal-entity lenders.
- Create, publish, and operate loans.
- Reconcile deposits.
- Confirm withdrawals/refunds.
- Enter repayments.
- Manage secondary-market operations where needed.
- Generate reports.
- Close/restrict accounts.
- Upload notes/documents/evidence.

Investor:

- Register and complete KYC if natural person.
- View dashboard.
- Deposit to collection account.
- Invest in primary market.
- Receive repayments into balance.
- Withdraw balance.
- Exchange currencies.
- List holdings on secondary market.
- Buy secondary-market listings.
- View documents, statements, and tax reports.

Legal-entity lender representative:

- Behaves like investor after admin creation and activation.
- No self-service KYC flow.

## 14. API and Internal Boundary Style

No public API is required at launch.

Use internal APIs for the frontend:

- Version endpoints under `/api/v1/`.
- Separate public, investor, and admin route groups.
- Keep serializers/request schemas separate from domain models.
- Enforce permissions in backend, never only in frontend.
- Use explicit command endpoints for financial actions:
  - `POST /investments/orders`.
  - `POST /fx/quotes`.
  - `POST /fx/exchanges`.
  - `POST /secondary/listings`.
  - `POST /secondary/purchases`.
  - `POST /withdrawals`.
  - `POST /admin/repayments`.
  - `POST /admin/reconciliation/deposits`.
- Use idempotency keys for command endpoints.

## 15. Testing Strategy

Testing must be designed so agents can make changes confidently without needing to understand the full platform at once.

### Unit Tests

Focus:

- Money arithmetic.
- Rounding.
- Schedule generation.
- Payment waterfalls.
- LTV calculation.
- FX sanity.
- Template rendering.
- Permission policies.

### Integration Tests

Focus:

- Ledger posting.
- Balance lot ageing.
- KYC webhook handling.
- SendGrid/Twilio/Didit adapters in mock mode.
- Object storage and file access.
- Report generation.
- PDF generation.

### End-to-End Tests

Use Playwright.

Cover:

- Natural-person registration and KYC mock pass.
- Deposit reconciliation.
- Primary investment.
- Loan funding close.
- Borrower repayment.
- Investor withdrawal.
- FX exchange.
- Secondary-market sale.
- Default/recovery.
- Admin reporting export.

### Golden Tests

Create fixed-input expected-output fixtures for:

- Repayment schedules.
- Early repayment recalculation.
- Investor distribution allocation.
- Secondary-market fee settlement.
- FX quote/exchange settlement.
- Accounting exports.
- Tax statements.

Golden fixtures should live close to the owning module and use stable JSON or CSV inputs/outputs. When a golden output changes, the work item must explain why the financial behavior changed.

### Property/Invariant Tests

Add invariant tests for:

- Ledger debits equal credits.
- No negative user balance unless explicitly allowed by a correction state.
- Investment allocation never exceeds loan capacity.
- Holding principal never goes below zero.
- Source lots cannot be consumed twice.
- Day-30 lots cannot be invested.
- Day-60 lots cannot remain actionable without warning/freeze/forced-withdrawal state.

### Agent Test Packs

Each high-risk module should expose named test packs in the Makefile so agents do not need to discover test paths manually:

- `make test-ledger`
- `make test-balances`
- `make test-loans`
- `make test-marketplace`
- `make test-servicing`
- `make test-fx`
- `make test-secondary`
- `make test-documents`
- `make test-reports`

Each command should run the module's unit, integration, and golden tests, but not the entire suite unless required.

## 16. CI/CD and Environments

GitHub Actions should run:

- Backend lint.
- Backend type check.
- Backend tests.
- Frontend lint.
- Frontend type check.
- Frontend tests.
- Frontend build.
- Docker build.
- Migration check.
- OpenAPI schema generation.
- Generated frontend client freshness check.
- Import-boundary checks.
- `make agent-check`.

Deployment:

- `main` deploys to staging automatically after checks.
- Production deploys after checks according to the configured branch/tag process. The documented preference is no manual approval, but production deployment should still be traceable and reversible.
- Run database migrations as a release step.
- Keep rollback commands documented.

Environment separation:

- Separate Docker Compose project names.
- Separate databases.
- Separate object storage buckets or prefixes.
- Separate Redis instances or namespaces.
- Separate workers/queues.
- Separate logs/log labels.
- Separate SendGrid/Twilio/Didit/FX credentials or mock mode.
- Separate domains/subdomains.
- Staging must never send real user communications after anonymized data import.

## 17. Observability and Operations

V1 does not require sophisticated observability, but it does require useful telemetry and rich logs.

Implement:

- Structured request logs.
- Structured domain operation logs.
- Background job logs.
- Provider call logs with redacted payloads.
- Audit-event browser.
- Ledger integrity alert.
- Failed-job alert.
- Failed-email admin notice.
- FX sanity alert.
- Didit webhook failure alert.
- Backup failure alert.

Launch runtime logs should be JSON. Production logs should be shipped to CloudWatch Logs or equivalent AWS-native storage with 90-day retention if cost remains acceptable; local Docker logs should be rotated by size/short retention.

Daily admin operations view should show:

- Deposits to reconcile.
- Withdrawals and forced withdrawals.
- Balances approaching 60-day holding deadlines.
- Penalty/freeze accounts.
- FX settlement delta to settle.
- Loans funding.
- Loans nearing maturity.
- Repayments due.
- Late/default loans.
- Failed emails.
- KYC/admin tasks.
- Pending reports.

## 18. Privacy and Data Retention

Launch assumptions:

- Financial data retained at least 10 years.
- Audit logs retained indefinitely for now.
- Didit performs the launch natural-person KYC capture/check flow.
- Garanta stores full required local KYC/KYB/AML evidence on Garanta-controlled infrastructure located in Switzerland, including provider identifiers, statuses, decision metadata, downloaded reports where possible, raw provider webhook payloads where possible, supporting-document references/local copies where possible, manual-review decisions, and audit trail.
- KYC/KYB/AML evidence is retained for at least 10 years, subject to final legal/compliance confirmation.
- Platform copies of KYC-related data may be kept indefinitely at launch, subject to final legal policy.

Anonymization approach:

- Do not delete financial, audit, or legal records required for compliance.
- For eligible closed/empty accounts, optionally encrypt/pseudonymize direct identifiers through the admin closure checkbox.
- Treat v1 privacy anonymization as reversible pseudonymization, not true irreversible anonymization.
- Direct identifiers include name, email, and structured KYC/KYB/AML fields that would allow a third party to directly identify the user.
- Preserve ledger/accounting references, financial records, documents, KYC/KYB/AML evidence, and audit integrity.
- Store/use only the public encryption key in the application environment/configuration/database. Keep the private decryption key offline and outside the application.
- Require an offline key-controlled process for any restoration/decryption of direct identifiers.
- Keep closure and anonymization actions audited.

Production-to-staging data copy:

- Replace names, emails, phones, addresses, IBANs, document names, and provider IDs with deterministic fake values.
- Preserve relationships, statuses, balances, ledger structure, and edge cases.
- Remove tokens, secrets, webhooks, and provider credentials.
- Disable external email/SMS/provider calls.

## 19. Go-Live Checklist

Do not enable production real-money operations until these are complete:

- Legal approval for balances, FX, 60-day holding rule, forced withdrawal, and penalties.
- Final registration, investment, secondary-market, and listing terms loaded.
- Final legally approved risk acknowledgement/risk disclosure document loaded.
- Didit production configured and tested.
- SendGrid sender domain verified.
- Twilio phone verification configured.
- Yahoo Finance FX access validated and legal terms checked.
- Bank/payment partner selected.
- CHF and EUR collection IBANs configured.
- Statement/reconciliation process tested.
- Accounting chart/export mapping approved.
- Annual tax information statement output approved.
- Production backups configured and restore-tested.
- The deploy user can read `/etc/banxum/<target>-backup.env`, so the pre-migration backup
  of the `Deploy` workflow goes off-site.
- The migration rehearsal is repeated on a copy of the production dump before the first
  deployment of a release with schema changes.
- The 5-minute cron line includes `--job assisted_recovery_links`.
- Every proof document of a published loan has a recorded manual check (or a malware
  scanner replaces the check).
- Admin users created.
- Staging and production isolation verified on the shared host.
- Superadmin env credentials verified and rotation procedure documented.
- Alert recipients configured.
- First loan data validated.
- Every launch Loan Originator has completed offline KYB/AML, verified external
  settlement instructions and an operational owner. Platform company evidence is
  optional; current par subscriptions have no primary-market LO fee.
- Every launch originator loan import reconciles to the signed contract, originator
  servicing export, and bank/payment evidence; schedule and payment revision UAT is
  complete for each enabled repayment type.
- Originator purchase, dated entitlement, repayment split, reconciliation, day-3
  task, and day-5 batch settlement have passed an end-to-end staging rehearsal.
- End-to-end UAT scenarios passed.
- Admin operations runbook completed.
- Production smoke test passed.

## 20. Suggested Implementation Order Summary

1. Bootstrap project, CI, Docker, settings, and deployment skeleton.
2. Add agent-facing repo conventions: `AGENTS.md`, Makefile commands, import boundaries, OpenAPI generation, generated frontend client, MSW mocks, and fixture conventions.
3. Build foundation primitives: money, config, audit, events, files, jobs.
4. Build accounts, auth, KYC, phone verification, and role gates.
5. Build admin portal shell and configuration.
6. Build borrowers, legal-entity lenders, loans, risk, collateral, and schedules.
7. Build ledger, balance lots, deposits, withdrawals, ageing, and reconciliation.
8. Build templates, documents, clickwrap, PDFs, and email system.
9. Build primary marketplace and funding close.
10. Build servicing, repayments, distributions, and schedule recalculation.
11. Build FX quotes, exchanges, sanity checks, and delta reporting.
12. Build secondary market and claim transfers.
13. Build defaults, recoveries, default-resolution policy hooks, and public notes.
14. Build reporting, accounting exports, annual tax information statements, and evidence ZIPs.
15. Complete investor portal and admin daily operations views.
16. Harden security, privacy, backups, anonymization, and observability.
17. Run UAT, configure production providers, deploy, and launch first controlled loan.
18. Apply the U33 redesign and the reconciliation decisions (Phase 17, `plan/22_u33_redesign_decisions.md`).

## 21. V1 Definition of Done

V1 is complete when:

- Natural-person lenders can register, complete KYC, deposit, invest, receive repayments, exchange currency, use the secondary market, withdraw, and access statements/documents.
- Legal-entity lenders can be created by admin after Garanta completes company KYB/AML offline. They have no self-service Didit flow or required platform KYB document record; representatives must be active, unrestricted and phone-verified.
- Borrowers are legal-entity records only and have no portal. Garanta completes company KYB/AML offline; explicit compliance holds and adverse decisions still block transactions.
- Admins can create borrowers, loans, documents, investments, reconciliations, repayments, recoveries, reports, and exports without database access.
- Superadmins can configure platform parameters, currencies, templates, collection accounts, and admins.
- All financial movements post through an immutable double-entry ledger.
- Balance lots enforce 60-day holding limits with loan-specific funding eligibility.
- Balance-funded primary-market orders are blocked when consumed sources cannot cover the remaining funding window within their original holding deadlines.
- FX is quote-based, fee-bearing, sanity-checked, and reportable.
- Primary and secondary market flows generate documents, emails, ledger entries, holdings, and audit events.
- Performing Loan Originator claims can be imported, subscribed at par through a
  finite funding round, activated automatically and atomically at funding close,
  serviced through principal and component-participation rights, settled to the
  originator in batches, and resold at par/discount without exposing private economics.
  The boundary installment belongs entirely to the LO and is recorded separately
  when actually received, without delaying creation of the investment holding.
- Repayment events can handle regular, partial, multiple-installment, and early-repayment cases.
- Late/default/recovery flows are operational. Final default resolution/loss recognition is advisor-approved before launch if Garanta requires it as an operational workflow.
- Accounting, tax, regulatory, and operational exports are available in PDF/CSV/ZIP where applicable.
- Backups, audit logs, provider adapters, email retries, file access, and production alerts are working.
- UAT and critical automated tests pass.

## 22. Deferred After V1

These are intentionally not part of launch implementation:

- Borrower portal.
- Borrower self-service.
- Public API.
- Bank-feed automation.
- Automated withdrawals or automated external FX execution.
- E-signature provider.
- Maker-checker approval enforcement.
- Auto-invest.
- Restructuring or maturity extension of an originator loan. Settle/close the old
  claim and import a new contractual loan instead.
- Originator portal/login and originator self-service imports or settlement.
- Originator recourse or buyback guarantees.
- Secondary-market sale of late/defaulted originator claims until impaired accrued
  interest, penalty entitlement, disclosures, and buyer pricing are explicitly
  approved and implemented.
- Sophisticated BI/data warehouse.
- Sophisticated observability platform.
- Formal public SLA tooling.
- In-platform legal collections workflow tracking beyond notes, documents, public notes, recovery events, and future advisor-approved final-resolution events.
- In-platform ongoing AML monitoring beyond Didit status/result integration.

## Accepted Decision Updates

- **2026-08-08, MKT-DEC-027; superseded for current Loan Originator products on 2026-09-03:** one reviewed Smart-Invest allocation may contain direct-loan orders and current Loan Originator subscription orders in CHF and EUR behind one umbrella clickwrap and one sensitive-action code. Both reserve exact at-par balance until their product-specific resolution. Only historical `legacy_yield_v1` rows use a five-minute quote and immediate purchase. Child evidence remains investment-specific, parent evidence stores per-currency totals without aggregating unlike currencies, and one outer transaction rolls back every selected investment if any item fails.
- **2026-09-03, amended 2026-09-07, PROD-DEC-010 through PROD-DEC-014 / MKT-DEC-022 through MKT-DEC-025:** current LO subscriptions use finite at-par funding and automatic activation at successful close. The immutable published schedule fixes post-boundary principal and interest/penalty rights; the boundary installment belongs entirely to the LO. No manual activation, new activation CSV or fictional bank receipt is needed. Actual repayments are separate append-only evidence. Company KYB files are optional because Garanta handles company compliance offline; explicit holds/adverse decisions remain blocking. Existing closed reservations are upgraded from original evidence, with immediate repair tasks/emails for exceptions. These rules supersede previous boundary-payment activation guidance, without reinterpreting historical legacy-yield purchases.
- **2026-10-16, MKT-DEC-028:** a loan to a Swiss borrower (Direct borrower entity or Loan Originator borrower country, any spelling of Switzerland) has at most 20 investors (`investment.swiss_borrower_max_investors`, 0 = off). Investors are distinct accounts with a current holding or money allocated to the round, the same source as the public `investors_count`. A new investor's minimum rises to `min(remaining, max(minimum, ceil(remaining / places_left)))` (share rounded up to whole units); with no place left a new investor gets 409 `swiss_investor_limit`; an existing investor keeps the minimum capped by the remaining capacity. Every investment path counts under the loan row lock; a secondary buyer may take the place of a seller who sells their last holding. Investor payloads add `max_investors`, `places_left` and `is_existing_investor`; the public project adds `max_investors` and `places_left`.
- **2026-11-08, U33-DEC-01 to U33-DEC-39 (`plan/22_u33_redesign_decisions.md`):** the 39 approved U33 redesign reconciliation decisions replace conflicting module decisions (each superseded decision carries an "Updated 2026-11-08" note). They are approved but not implemented; the order of work is Phase 17. Until each step is done, the platform keeps its current behaviour.

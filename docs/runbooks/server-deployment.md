# BANXUM Server Deployment

> IP of Webby-Soft SRL. See `NOTICE.md` at the repository root.

This runbook covers the first shared-server deployment for BANXUM staging and production.

The server also runs unrelated trading bots. BANXUM deployment must remain isolated:

- Use only BANXUM-specific directories under `/opt/banxum`.
- Use Docker Compose project names `banxum_staging` and `banxum_prod`.
- Do not run global Docker cleanup commands such as `docker system prune`. The `Deploy`
  workflow removes only dangling images of the BANXUM project it deploys (label
  `com.docker.compose.project`). When the host disk fills up, an operator checks the inventory
  (`docker system df`, images per project) and removes BANXUM images or build cache by hand.
- The `Deploy` workflow does these steps in this order, and shows the output of each one:
  1. It builds the images.
  2. It runs `check --deploy` of the new release in a one-shot `backend` container. The
     previous release keeps serving. If the check fails, nothing changes.
  3. It stops the previous `backend` container. The backend is the only writer (the cron
     jobs run inside it), so the backup that follows is the exact cut-off, and old code never
     runs on the new schema. The API is not available from here until the new release starts
     (about 20 seconds of migrations in the rehearsal of 2026-11-20, plus the backup time).
  4. It takes a database backup with `infra/deploy/backup_postgres.sh`. The off-site settings
     come from `/etc/banxum/<target>-backup.env` when that file exists and the deploy user can
     read it. Otherwise the dump stays in `/opt/banxum/<environment>/backups`. If the backup
     fails, the workflow starts the previous backend again and stops; nothing changed.
     Then it runs `migrate` in a one-shot container (`MIGRATION_TIMEOUT_SECONDS`, default
     1800).
  5. Only after a successful migration does it start the new release and wait up to five
     minutes for the health check.
- If the migration fails before it applies any migration, the workflow starts the previous
  `backend` container again. If it fails after it applied some migrations, the backend stays
  stopped and the log names the backup to restore. Then restore that backup and deploy the
  previous release.
- Do not stop containers or processes that are not labeled with the BANXUM Compose project.
- Do not bind common bot or development ports unless they are confirmed unused.

## Current Topology

The first shared-server deployment keeps each BANXUM environment behind a local frontend nginx
container:

- Staging internal HTTP: `http://127.0.0.1:8081`
- Production internal HTTP: `http://127.0.0.1:8082`

These HTTP ports are for server-local smoke checks and SSH-tunneled testing only. They must not be
opened to the public internet for any environment that contains real credentials, real sessions,
personal data, KYC data, or financial data.

Public browser access must go through a host-level TLS reverse proxy on `80/443`, using real domains
and certificates. `infra/deploy/Caddyfile.example` shows the intended launch pattern:

- production domain -> `127.0.0.1:8082`
- staging domain -> `127.0.0.1:8081`

On the first deployment, both environments were healthy from inside the server, but public access to
`80`, `443`, `8081`, and `8082` was blocked externally. Keep `8081` and `8082` blocked externally.
Open only `80` and `443` once DNS and TLS are ready.

Each environment has its own:

- Postgres container and volume.
- Redis container and volume.
- Backend container.
- Frontend nginx container.
- Media volume.

The frontend nginx container serves the built React app and proxies:

- `/api/` to the backend.
- `/admin/django/` to the backend only at the proxy layer; Django returns 404 unless `DJANGO_ADMIN_ENABLED=true` (local-only by default).
- `/static/` to the backend/WhiteNoise.

Django's framework admin and interactive OpenAPI/schema routes are local-only by default. Keep
`DJANGO_ADMIN_ENABLED=false` and `API_DOCS_ENABLED=false` in staging and production; the supported
operator interface is the BANXUM `/admin` SPA.

## Mandatory HTTPS And Cookie Security

Plain HTTP is not acceptable for production or for any staging environment that contains real user
data, provider credentials, KYC evidence, financial data, or real admin credentials. Cookie-based auth,
CSRF protection, KYC workflows, admin login, and financial data all depend on encrypted transport.

Before using any non-local environment with real credentials or data:

- Point DNS to the server.
- Open inbound `80` and `443` in the AWS security group.
- Keep inbound `8081` and `8082` closed publicly.
- Put the app behind HTTPS with a real certificate.
- Enable `SESSION_COOKIE_SECURE=true`.
- Enable `CSRF_COOKIE_SECURE=true`.
- Enable `SECURE_SSL_REDIRECT=true`.
- Set `DJANGO_USE_X_FORWARDED_PROTO=true`.
- Restrict allowed hosts to the final domains.
- Set `PUBLIC_APP_BASE_URL` to the HTTPS app URL for each environment.

If raw-IP HTTP was used to test a superadmin/admin login, rotate those credentials before treating the
environment as production. Do not keep production superadmin passwords in local notes or repository
files; store them in a password manager or secrets manager and use environment-managed password hashes.

## Deployment Files

- `infra/deploy/docker-compose.yml`: isolated staging/prod Compose stack.
- `backend/Dockerfile.deploy`: production backend image with Gunicorn.
- `frontend/Dockerfile.deploy`: production React build served by nginx.
- `infra/deploy/nginx.conf`: frontend/static/API reverse proxy routing.
- `infra/deploy/Caddyfile.example`: example host-level TLS reverse proxy routing.
- `infra/deploy/backup_postgres.sh`: locked, validated PostgreSQL backup with optional encrypted S3 upload.
- `infra/deploy/check_backup_freshness.sh`: checksum and age monitor for the latest environment backup.

## Server Directories

The first deployment uses:

- `/opt/banxum/staging/app`
- `/opt/banxum/production/app`

Each directory contains a copy of the app source and `infra/deploy/.env` for that environment.

## Standard Commands

The preferred deployment path is the manual GitHub Actions workflow:

```text
Actions -> Deploy -> Run workflow -> environment: staging | production | both
```

Deploying the same commit again uses its existing successful push CI run. A redeploy
does not start a new test suite. Select one environment and leave both seed options off
unless a separate data change is intended.

**Temporary test reuse.** By default, both the pull request and the merge run the full
test suite. To enable reuse, set the repository Actions variable
`BANXUM_CI_REUSE_PR_TESTS_UNTIL` to a UTC date (`YYYY-MM-DD`), at most seven days
ahead. The last date is included. Remove the variable to turn reuse off immediately.
For a merge to `main`, CI can reuse a successful same-repository PR run from the past
six hours only if its tested files and both parent commits match. The main run links
to that PR run in its summary. The remaining checks, including dependency audits and
the Docker build, still run. If the evidence is missing, GitHub is unavailable, the
date is invalid, or the test workflow or deployment tools changed, CI runs all tests.
The deployment still requires a successful push CI run for the exact release commit.

The workflow uploads the checked-out commit as a release archive, preserves the target
environment's existing `infra/deploy/.env`, rebuilds only the BANXUM Compose project, and runs the
server-local health check. It must use only the configured BANXUM SSH secrets and the directories /
Compose project names listed below.

Twilio Email credentials are environment-owned secrets. When both
`BANXUM_TWILIO_EMAIL_API_KEY_SID` and `BANXUM_TWILIO_EMAIL_API_KEY_SECRET` exist as GitHub Actions
secrets, the workflow treats them as an explicit credential-rotation override and writes them to
the preserved target environment. When both are absent, it preserves the target's existing Twilio
Email settings and fails closed unless the provider, SID, secret, and sender are all non-empty. A
single configured Actions credential is always rejected; deployment must never overwrite a working
pair with a partial or empty value.

`seed_marketplace_demo_loans` is an explicit workflow option for private QA only. When selected, the
workflow runs `seed_marketplace_demo_loans` after the environment is healthy. The command uses the
configured environment-managed superadmin for audit attribution, cycles through existing approved
borrowers without compliance holds, and publishes eight clearly labelled `Demo - ...` loans with
complete schedules and zero committed principal. The command is idempotent, requires an explicit
production acknowledgement, and is never part of container startup. Leave the option disabled for
ordinary deployments.

`seed_originator_demo_loans` is a separate private-QA workflow option. It creates three clearly
labelled demo Loan Originators and publishes ten `Demo LO - ...` par-component subscriptions
through the same strict CSV import, reconciliation, funding-round, and publication services used by
the admin workflow. The catalogue spans CHF/EUR, all supported repayment structures, varied
investor minimums, interest/penalty participation rates, originator retention, and 30-calendar-day
funding windows. The command places any still-open v1 seed opportunity on hold instead of deleting
immutable history. It is idempotent, requires explicit production acknowledgement, and is never
part of container startup. Leave it disabled for ordinary deployments.

Container startup applies migrations, collects static files, runs `seed_reference_data`, and
synchronizes the environment-managed superadmin. `seed_reference_data` creates only currencies and
platform settings. Never put `seed_demo` in a deployed startup command: it is an explicit local/private
QA command and may create temporary, non-approved legal templates.

Neither marketplace demo catalogue is production reference data. Before accepting real lender
money, cancel direct-loan demo campaigns through the normal funding-cancellation flow, place demo
originator subscriptions on hold, and verify that no open opportunity title starts with `Demo - ` or
`Demo LO - `. Do not delete loan, originator, import, or append-only evidence rows directly from the
database. Rebuild a private-QA environment when a completely clean data set is required.

Use the direct server commands below only for emergency or diagnostic work.

From the relevant environment app directory on the server:

```bash
docker compose \
  --project-name banxum_staging \
  --env-file infra/deploy/.env \
  -f infra/deploy/docker-compose.yml \
  up -d --build
```

For production, use `--project-name banxum_prod`.

Health check:

```bash
curl -fsS http://127.0.0.1:8081/api/v1/health/
curl -fsS http://127.0.0.1:8082/api/v1/health/
```

Public check after DNS/TLS:

```bash
curl -fsS https://staging.example.com/api/v1/health/
curl -fsS https://banxum.example.com/api/v1/health/
```

Logs:

```bash
docker compose --project-name banxum_staging -f infra/deploy/docker-compose.yml logs -f backend
docker compose --project-name banxum_prod -f infra/deploy/docker-compose.yml logs -f backend
```

## Postgres Readiness And Hardening Checks

Staging and production each run their own PostgreSQL container and volume through the isolated
Compose project. Confirm the target environment has a healthy Postgres before running migrations or
smoke checks:

```bash
docker compose \
  --project-name banxum_staging \
  --env-file infra/deploy/.env \
  -f infra/deploy/docker-compose.yml \
  ps postgres
```

The full test suite must be run against PostgreSQL before first production money movement and after
any migration or financial-service change. Use CI, a local disposable Postgres container, or a staging
test database. Do not run `pytest` against the production database or any database containing real
client data.

Local/disposable Postgres commands:

```bash
docker compose up -d postgres redis
make migration-check-postgres
make test-backend-postgres
make test-postgres-hardening
```

If the disposable database uses non-default credentials, override:

```bash
POSTGRES_TEST_DATABASE_URL=postgres://user:password@host:5432/dbname make test-backend-postgres
POSTGRES_TEST_DATABASE_URL=postgres://user:password@host:5432/dbname make test-postgres-hardening
```

The focused hardening pack verifies production-engine behavior that SQLite cannot prove:

- DB-level append-only triggers reject raw SQL mutation.
- Financial idempotency/concurrency collapses duplicate lender-deposit declarations into one bank
  operation, journal entry, and balance lot.

CI also runs with PostgreSQL 16 and Redis. `MIGRATION_CHECK_DATABASE_URL` is set to Postgres in CI so
the migration drift gate uses the production database engine.

## PostgreSQL Backups

Backups must be environment-scoped, encrypted off-host, and monitored. The backup helper acquires a
per-environment lock, creates a compressed custom-format `pg_dump`, validates it with `pg_restore
--list`, writes a SHA-256 checksum, uploads both files with S3 server-side encryption, and retains a
short local recovery window. It never touches another Compose project. The `.offsite`
completion marker is published only after both remote uploads succeed. When off-site
storage is configured or required, freshness checks require that marker, the exact
configured destination, a matching remote archive size and the remote checksum file.
Missing credentials, failed upload or unavailable remote evidence fails the monitor
even if a recent valid local dump exists. This is evidence of transfer, not a substitute
for a restore drill or for verifying bucket encryption, region and access policies.

Example production environment file consumed by the cron wrapper (store outside Git):

```env
BANXUM_APP_DIR=/opt/banxum/production/app
BANXUM_ENV_FILE=/opt/banxum/production/app/infra/deploy/.env
BANXUM_COMPOSE_PROJECT=banxum_prod
BANXUM_BACKUP_DIR=/opt/banxum/production/backups
BANXUM_BACKUP_S3_URI=s3://REPLACE-WITH-PRIVATE-ZURICH-BUCKET/production/postgres
BANXUM_BACKUP_KMS_KEY_ID=REPLACE-WITH-KMS-KEY-ID
BANXUM_BACKUP_REQUIRE_OFFSITE=true
BANXUM_BACKUP_LOCAL_RETENTION_DAYS=7
BANXUM_BACKUP_MAX_AGE_HOURS=30
```

Run once manually and verify the destination before installing cron:

```bash
set -a; source /etc/banxum/production-backup.env; set +a
/opt/banxum/production/app/infra/deploy/backup_postgres.sh
/opt/banxum/production/app/infra/deploy/check_backup_freshness.sh
```

Recommended schedule (02:30 Europe/Zurich plus freshness monitoring):

```cron
30 2 * * * set -a; . /etc/banxum/production-backup.env; set +a; /opt/banxum/production/app/infra/deploy/backup_postgres.sh >> /var/log/banxum-production-backup.log 2>&1
15 8 * * * set -a; . /etc/banxum/production-backup.env; set +a; /opt/banxum/production/app/infra/deploy/check_backup_freshness.sh >> /var/log/banxum-production-backup-monitor.log 2>&1
```

Use distinct staging paths, prefixes, and credentials. Configure S3 lifecycle expiration at 62 days.
A successful dump is not a completed backup program: before real money, restore a selected archive
into a disposable PostgreSQL database, run integrity counts/checks, document the result, and alert on
any backup or freshness-check non-zero exit.

## Scheduled Jobs And Monitoring

Default scheduled jobs are run by the backend management command:

```bash
docker compose \
  --project-name banxum_staging \
  --env-file infra/deploy/.env \
  -f infra/deploy/docker-compose.yml \
  exec -T backend .venv/bin/python backend/manage.py run_scheduled_jobs
```

Use `--job <name>` to run a subset, and `--force` only for an explicit operator-triggered one-off.
In staging and production, `SCHEDULED_JOBS_ACTOR_EMAIL` must point to a dedicated active scheduler
service admin account, not a human admin account.

Set `OPERATIONS_ALERT_EMAIL` to the monitored operations mailbox (`hq@banxum.com` at launch).
The primary-funding resolver uses this address when a deadline close/cancellation fails. Such
a failure removes the loan from public listings, preserves investor reservations, and creates an
urgent admin task. Alerting must page on the email/outbox failure as well as on open
`LoanFundingCloseFailure` tasks; operators repair the cause while the deterministic resolver retries
automatically. A qualified failed close cannot be replaced by discretionary cancellation/refund.

Monitoring should call the read-only check command and alert on any non-zero exit:

```bash
docker compose \
  --project-name banxum_staging \
  --env-file infra/deploy/.env \
  -f infra/deploy/docker-compose.yml \
  exec -T backend .venv/bin/python backend/manage.py check_scheduled_jobs
```

The monitor fails when it finds:

- a scheduled-job run still marked `failed`;
- a `running` scheduled-job run older than `SCHEDULED_JOBS_RUNNING_TIMEOUT_MINUTES`;
- any required default job without a successful non-dry-run execution; or
- success evidence older than `SCHEDULED_JOBS_EMAIL_MAX_AGE_MINUTES` for email
  dispatch or `SCHEDULED_JOBS_DAILY_MAX_AGE_MINUTES` for daily jobs, or dated in the future.

Daily coverage defaults to 30 hours; email coverage defaults to five minutes; the
assisted-recovery links (`assisted_recovery_links`, every five minutes with the email job since
Phase 18.5) default to 15 minutes (`SCHEDULED_JOBS_FREQUENT_MAX_AGE_MINUTES`). Choose
the email threshold with enough headroom for the installed cadence and runtime. A
monitor failure is expected on a fresh environment until all required jobs have run.
Dry runs use separate execution keys and neither satisfy coverage nor occupy the
corresponding real-run slot. Do not delete financial or scheduler evidence to silence alerts.

Separately monitor open urgent admin tasks whose related object type is
`LoanFundingCloseFailure`. A scan with an individual funding-resolution failure is recorded as
failed, retaining its partial-success summary, and is eligible for retry on the next scheduler
invocation. Alert emails are limited to one per loan/business date; financial retry evidence remains
append-only. Repair persistent failures urgently; no admin choice overrides the published threshold.

Example cron shape for the current shared-server launch, using only BANXUM project names and paths.
The daily run must execute at 00:10 Europe/Zurich; translate that to the host cron timezone (including
DST) or configure the host accordingly. Verify the timezone before installation. The combined run
resolves funding before balance ageing. Failed keys are retried without waiting for another day.
Successful daily keys normally skip repeat invocations, but funding jobs reopen if a new failed round
appears later that day (for example, a fully subscribed LO round fails in the purchase request).
Each attempt has distinct audit/domain evidence. Apply and verify these schedules in each
deployment; editing this runbook alone does not change installed server cron entries.

```cron
*/5 * * * * cd /opt/banxum/staging/app && docker compose --project-name banxum_staging --env-file infra/deploy/.env -f infra/deploy/docker-compose.yml exec -T backend .venv/bin/python backend/manage.py run_scheduled_jobs --job email_outbox_dispatch --job assisted_recovery_links >> /var/log/banxum-staging-jobs.log 2>&1
*/5 * * * * cd /opt/banxum/staging/app && docker compose --project-name banxum_staging --env-file infra/deploy/.env -f infra/deploy/docker-compose.yml exec -T backend .venv/bin/python backend/manage.py run_scheduled_jobs --job primary_funding_expiry_scan --job originator_opportunity_lifecycle_scan >> /var/log/banxum-staging-jobs.log 2>&1
10 0 * * * cd /opt/banxum/staging/app && docker compose --project-name banxum_staging --env-file infra/deploy/.env -f infra/deploy/docker-compose.yml exec -T backend .venv/bin/python backend/manage.py run_scheduled_jobs >> /var/log/banxum-staging-jobs.log 2>&1
*/15 * * * * cd /opt/banxum/staging/app && docker compose --project-name banxum_staging --env-file infra/deploy/.env -f infra/deploy/docker-compose.yml exec -T backend .venv/bin/python backend/manage.py check_scheduled_jobs >> /var/log/banxum-staging-job-monitor.log 2>&1
```

Use equivalent production paths and the `banxum_prod` project name for production. Do not install
global cron tasks that run Docker cleanup, stop unrelated containers, or touch the trading-bot
project.

Stop one BANXUM environment:

```bash
docker compose --project-name banxum_staging -f infra/deploy/docker-compose.yml down
```

Do not add `-v` unless deliberately deleting that environment's database volumes.

## QA Development Mode

QA development mode is a temporary admin-only staging/local tool for end-to-end testing of
time-based workflows. It must never be enabled in production.

Enable it only in a non-production environment by setting:

```env
QA_DEV_MODE_ALLOWED=true
QA_DEV_MODE_SNAPSHOT_DIR=/opt/banxum/staging/qa-snapshots
QA_DEV_MODE_MAX_ADVANCE_DAYS=120
```

The admin console exposes `/admin` -> `QA mode` to active regular admins and superadmins only
when the server advertises `qa_controls_available`. Production hides the navigation completely.
The backend independently rejects the feature when `ENVIRONMENT=production` (or `prod`) /
`IS_PRODUCTION=true`, even if the env flag is set incorrectly.

Behavior:

- Enabling QA mode creates a private Django fixture plus a SHA-256/schema manifest
  before any QA-time changes. Retain both files and restrict their access.
- While QA mode is enabled, the platform's `now_utc()` helper returns the simulated QA time.
- Advancing time is day-based. For each crossed Europe/Zurich business date, the system runs the
  daily scheduled jobs: balance ageing and penalty charging, loan servicing status scan, primary
  funding-expiry scan, reconciliation-break task sync, Loan Originator settlement-task sync,
  Loan Originator opportunity/activation lifecycle scan, and due email dispatch.
- **Create snapshot** saves a manual checkpoint without replacing the original seed.
- **Restore seed** returns to the exact regression seed, including its saved clock. **Restore
  snapshot** returns to the latest manual checkpoint and its saved clock. Without a manual
  checkpoint, an API restore with no target defaults to the seed. The manual button is disabled.
  A seed/checkpoint captured with QA enabled keeps QA enabled; an ordinary pre-QA entry snapshot
  restores the original disabled state.
- The private `restore-points.json` registry keeps seed and manual bookmarks outside the database,
  so either remains available after restoring the other. Creating a NEW regression seed deliberately
  clears the previous manual bookmark. Compose bind-mounts `QA_DEV_MODE_SNAPSHOT_DIR` into both the
  serving backend and maintenance containers. Retain the fixture, manifest and registry together.
- Restore invalidates all old sessions. The calling admin receives a fresh session only if that
  same account remains an active admin with unchanged credentials in the restored data; otherwise
  the UI requests login. It clears cached data and shows a restore confirmation, not a stale-session
  API error. Other testers must sign in again. Login metadata may reflect this fresh sign-in.
- Snapshot checksum and migration compatibility are checked before mutation. Flush
  and load run in one database transaction: a failed load restores the pre-attempt
  database. PostgreSQL table locks also exclude uncoordinated table writes during
  restoration. Never alter a manifest to force an incompatible snapshot to load.
- Enable, snapshot, advance and revert acquire an environment-wide exclusive QA guard.
  Ordinary HTTP requests and scheduled jobs acquire shared guards; overlapping work
  is rejected for retry rather than racing a restore. PostgreSQL advisory locks cover
  workers on multiple hosts; SQLite's local file lock is for single-host local QA.

Important limits:

- QA mode restores database state, not file/object storage. Uploaded files, generated files already
  written to disk, and external provider side effects are not rolled back by the DB snapshot.
- Do not use QA mode against real customer data, real-money provider flows, or production
  credentials.
- Do not schedule normal crons against the same environment while a manual QA time-travel run is in
  progress; the QA panel already invokes the scheduled-job service for crossed business dates.
- After schema migrations, either explicitly create a new baseline or upgrade the existing one
  in an isolated database: restore it using its original release, run the actual new migrations,
  verify original records/balances/IDs/clock, then capture and validate a new fixture/manifest and
  register it as the seed. Never relabel an incompatible manifest. This must not reset the serving
  database or affect production. Older snapshots without a valid matching manifest are not loadable
  through the QA panel. Arbitrary external scripts
  must opt into the QA guard; the application cannot rewind external services.

### Repeatable Synthetic Starting Point

Use only a disposable local/staging database with `COMMUNICATIONS_EMAIL_PROVIDER=mock`,
an active superadmin and no real customer data. The command refuses production and
real email providers; it is never part of container startup or ordinary deployment.

```bash
.venv/bin/python backend/manage.py seed_qa_starting_point --actor-email YOUR-QA-SUPERADMIN-EMAIL
```

It creates a synthetic verified investor with an unusable password, CHF/EUR deposits,
eight direct opportunities, ten LO v2 opportunities, pending/allocated orders,
an automatically activated LO holding and clearly marked QA acceptance evidence.
No LO login/wallet or external bank transfer is created. Repeating the command with
the same baseline is idempotent; it does not refresh an aged or modified scenario.
Use superadmin read-only view to inspect the investor, or mock login for interactive
QA. Enable QA mode after seeding to capture that state, advance time and then revert
to repeat it. Do not mistake the temporary templates for approved legal terms.

### Clean QA Rebuild Preserving Accounts And History

#### Manual Regression Profile

For the three-account regression guide in `QA/`, use the following opt-in profile on
**staging only**. It preserves the generic reset safeguards and ten-direct/ten-LO
catalogue, but gives User 1 and User 2 CHF/EUR 5,000,000 each and User 3 zero. Other
investors retain the generic CHF/EUR 500,000 default. No admin receives a wallet.

Create a private 0600 JSON file outside the release/Git with the four string keys
`admin`, `user1`, `user2`, `user3`, containing the controlled test email addresses.
Optionally add `investor_password`: the reset then gives User 1, User 2 and User 3 this
sign-in password (existing and created accounts; the admin is not changed). It is set after
the protected-account check and before the seed snapshot, so **Restore seed** keeps it. The
value stays in this private file (and in the encrypted workflow payload); it is never printed,
logged or stored in the reset summary, and the audit event names only the user IDs. The
platform's password rules are not applied to it.

```json
{"admin": "admin@example.test", "user1": "tester+1@example.test",
 "user2": "tester+2@example.test", "user3": "tester+3@example.test",
 "investor_password": "a password the testers chose"}
```
The named admin must already be an active regular admin; the execution actor is the
separate existing superadmin. `--create-missing-investors` explicitly creates missing
synthetic active, phone-verified, manually KYC-approved staging test investors with
unusable passwords. These are labelled synthetic decisions, not provider verification.
It does not fabricate legal acceptances, phone numbers, payout IBANs or send seed emails.
The staging regression seed gives the named regular admin all four staff roles: **Compliance**,
**Compliance deputy**, **Security verifier** and **Security verifier deputy**.
It keeps that admin's other roles, password and authenticator. It does not change any other
admin. The grant is audited. **Restore seed** restores the roles saved in that seed;
a snapshot made before this change keeps its original roles. To grant the roles on a running
staging site without a reset, a superadmin can use **Compliance > Staff roles**.
The production seed does not grant these roles.

To update sign-in access on **staging** without resetting the dataset, use the existing
private account mapping with its `investor_password`. From the staging release directory:

```bash
docker compose --project-name banxum_staging --env-file infra/deploy/.env \
  -f infra/deploy/docker-compose.yml run --rm --no-deps -T -e QA_DATA_RESET_ALLOWED=true \
  backend .venv/bin/python backend/manage.py configure_qa_seed_access \
  --actor-email "$SUPERADMIN_EMAIL" --confirm "CONFIGURE STAGING QA SEED ACCESS" \
  < /PRIVATE/PATH/regression-accounts.json
```

The command checks the registered seed and the five existing account IDs. It stores
only the tester password hashes, account IDs and mapping fingerprint in a private file
in the staging snapshot volume. It does not replace the seed or manual checkpoint.
With this profile installed, **Restore seed** keeps the current authenticator, verified
phone, PIN and recovery-code state of the five accounts. It uses the configured staging
superadmin password hash, the three tester password hashes and the regular admin's current
password. The regular admin receives the four staff roles and does not become a superadmin.
Sign in again after a restore. **Restore snapshot** still restores its own saved state.
Production does not load the profile. Keep the private access file with the snapshot
volume backups. Re-run the command to change the tester passwords.

```bash
python3 infra/deploy/reset_qa_environment.py --environment staging \
  --regression-accounts /PRIVATE/PATH/regression-accounts.json \
  --create-missing-investors

python3 infra/deploy/reset_qa_environment.py --environment staging --execute \
  --regression-accounts /PRIVATE/PATH/regression-accounts.json \
  --create-missing-investors --actor-email "$SUPERADMIN_EMAIL" \
  --run-id "$RESET_UUID" \
  --confirm "RESET QA DATA staging https://staging.nxnarena.com"
```

`QA_DEV_MODE_ALLOWED` and durable `QA_DEV_MODE_SNAPSHOT_DIR` must already be configured.
The reset automatically captures the completed seed inside its transaction, including
the QA clock and its snapshot pointer. **Restore seed** in QA development restores
this exact seed and keeps QA enabled, so repeated resets use the SAME baseline and date.
It does not capture a later test state or reseed with new dates/IDs. Sessions may be
invalidated. Seed clock/ledger/calendar comparisons must match after two consecutive
mutate/revert cycles. Files, sent emails, external providers and real transfers are not
rewound. A schema change requires an isolated, verified baseline migration or a new
approved reset and matching dated CSV pack. There is one tested exception: if only
`communications.0007_notification_clear_mark` was added, the previous restore point
still fits. **Restore seed** starts the regression investors with empty inboxes.
**Restore snapshot** keeps the inbox as saved. Neither action removes email evidence.
A pre-QA entry snapshot exits QA on restore;
manual checkpoints captured while QA is enabled keep their captured clock enabled.
Snapshots preserve full timestamp precision. Restore batch-inserts the preserved audit,
domain-event and scheduled-job history, without changing timestamps or running model
hooks; other records use the normal fixture loader. Both loaders share the same atomic
restore, so any failure rolls back the whole operation. This avoids tens of thousands of
individual history updates/inserts exhausting the admin request timeout. Verify restore
duration against the deployed request timeout when a baseline becomes substantially larger.
Normal email-dispatch cron runs and job
runtime monitoring use real time, so frozen QA financial dates do not stop email retries.
Explicit `--as-of` job runs still honor their supplied business date.
The maintenance wrapper verifies the seed fixture, manifest, checksum and migration
signature through a second container before it restarts the application. A failed
verification fails the maintenance run, while the wrapper still restarts the application
to avoid an extended outage. Do not start regression testing until verification succeeds.
The wrapper also creates and restore-tests a private PostgreSQL dump before the reset.
The offline reset records that host backup path and SHA-256 digest directly; it does not
write a duplicate database export through the non-root application container.
The `Rebuild staging QA seed` workflow runs this wrapper after an approved schema
change. It is staging-only and requires the exact dispatch phrase
`REBUILD STAGING QA SEED`. Create its encrypted one-time input locally. Use the
existing deployment key, the active superadmin email and the private four-account
JSON mapping described above:

```bash
python3 infra/deploy/encrypt_qa_seed_workflow_payload.py encrypt \
  --actor-email "$SUPERADMIN_EMAIL" \
  --regression-accounts /PRIVATE/PATH/regression-accounts.json \
  --deployment-public-key infra/deploy/banxum-actions-deploy.pub
```

Pass the command output as `encrypted_seed_payload` when you dispatch the workflow.
The tracked deployment public key encrypts the payload. Only the private key in GitHub
Actions can decrypt it. GitHub receives only ciphertext. Do not put the account mapping
or actor email in workflow inputs, logs, tracked files or command history.

Regular admins receive QA controls only in the enabled staging/local environment and
can perform clock advances and seed/snapshot restores; registration and superadmin-only tests are
excluded from the distributed regression cases. Completed UUID retries do not add money;
reusing a UUID with a different account profile is rejected. Preserve the private pre-reset
backups as a separate recovery route, not as the tester's clean seed snapshot.

#### Generic Reset

This separate, destructive operation is for explicitly approved pre-launch testing,
including the current nxnarena production-labelled test deployment. Do not use after
real-money launch. It is **not** the additive seed above or the QA clock rollback.

Run on the deployment host, from the target release directory. Preview first:

```bash
python3 infra/deploy/reset_qa_environment.py --environment staging
```

The preview shows the exact confirmation string, affected row counts and investor count.
Provide the existing superadmin email, a new UUID and the exact preview confirmation:

```bash
python3 infra/deploy/reset_qa_environment.py \
  --environment staging --execute \
  --actor-email "$SUPERADMIN_EMAIL" \
  --run-id "$RESET_UUID" \
  --confirm "RESET QA DATA staging https://staging.nxnarena.com"
```

For the approved production-labelled QA target, use `--environment production`, the
production URL from its preview, and the additional `--allow-production` flag. Execute
staging first, verify the result, then execute production with a different UUID.

The wrapper stops only that environment's backend/frontend, takes a private PostgreSQL
dump under `/opt/banxum/<environment>/backups`, restores it into an isolated temporary
database on the same instance, compares protected-table counts, and removes only that
temporary verification database. It then runs the maintenance command in a one-off
container with `QA_DATA_RESET_ALLOWED=true`; this flag must never be saved in the serving
backend's `.env`. Backend/frontend restart and JSON health verification run even if the
reset fails. Expect brief downtime; users may need to sign in again.

The reset command also creates a private full Django fixture and checksum manifest
before changing rows. It requires no other connected database clients, locks all tables,
archives uncapped investor activity, and clears/reseeds in one transaction. An error rolls
back the database; backup files remain. Reusing a completed UUID is a no-op, not a second
credit or reset. After an interrupted command, inspect `QaDatasetReset` and retry with
the **same UUID**; never assume an ambiguous response means the database did not commit.
The wrapper detects completed runs before stopping the application. If a failed attempt
has a backup but no committed reset record, it refuses to overwrite/reuse that backup;
confirm rollback in the logs and use a new UUID for a fresh, fully backed-up attempt.

Result and preservation contract:

- Exactly ten direct loans and ten LO v2 loans, published, with zero subscriptions.
- CHF 500,000 and EUR 500,000 per existing natural-person or legal-entity lender account.
  Admin and superadmin accounts receive no balances. Restricted/closed/pending-KYC
  accounts keep their access restrictions; the reset never approves their KYC.
- Accounts, password hashes, roles, identity verification, registration/accepted
  agreements, user/admin audit events, communication evidence, scheduler evidence,
  platform/collector settings and stored files are retained.
- Portfolio activity, secondary-market activity and FX exchange history remain readable
  as "Before QA reset" entries. Historical source IDs remain evidence references, not
  live loans/holdings. These archived projections never feed new balances or settlements.
- Operational loans/borrowers/originators, balances, orders, holdings, repayments,
  listings, quotes, payout instructions, tasks, reports and Smart Invest rules are cleared.
  Their complete original records remain in the private backup, not active operation tables.
- New balances use balanced synthetic opening journals, **not fabricated bank deposits**;
  no dummy IBAN is verified and no external bank transfer is made.
- Old pending outbox work and seed-generated messages are suppressed with an explicit
  reason, not marked as successfully delivered. No seed email/SMS/provider call is made.
- The QA clock is disabled, its previous rollback state is removed, and cached state is
  cleared. Provider credentials and deployment configuration are not changed.

Validate both currencies, exactly 20 unfunded opportunities, no old holdings/orders,
unchanged account/role/KYC data, archived activity visibility, and admin audit access before
resuming QA. Never delete or modify append-only evidence through ordinary admin commands.

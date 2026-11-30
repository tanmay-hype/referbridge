# Runbook

## Local development and smoke checks

- Start the development stack: `make dev`
- Start optional malware/object-storage services: `docker compose --profile support up --build`
- Stop services: `make down`
- Liveness: `GET http://localhost:8000/api/v1/health`
- Dependency readiness: `GET http://localhost:8000/api/v1/health/ready`
- Web: `http://localhost:3000`
- Run API tests/lint/type checks: `make test` and the backend commands in CI.
- Create example candidates, referrers, and moderator accounts locally with
  `make seed`. Generated passwords are printed once; the seed refuses existing
  seed addresses and is restricted to development plus a loopback DB.
- Run a low-volume readiness load smoke test: `make load-smoke`.
- Run the browser smoke suite: from `frontend`, run
  `npx playwright install --with-deps chromium && npm run test:e2e`.

The local Compose stack is not a production deployment. `docker-compose.prod.yml`
intentionally remains unwired: it does not provision TLS, a secret manager,
network policy, durable production object storage, monitoring, or managed
backups. Do not expose local Compose ports to the Internet or use its default
credentials with real data.

## Encrypted PostgreSQL backup

Install the `age` command-line utility and create a public recipient/private
identity pair outside this repository. Keep the private identity in a secrets
manager or offline recovery store; do not copy it to the backup host.

```sh
export AGE_RECIPIENT='age1...'
BACKUP_DIR=/secure/backups make backup
```

`infra/scripts/backup-postgres.sh` streams a custom-format `pg_dump` directly
into age encryption; it does not write an unencrypted dump to disk. It creates
a mode-0600 encrypted backup and SHA-256 checksum. Protect the backup directory,
replicate encrypted files to a separate failure domain, monitor backup age and
size, and test that the recipient can decrypt from the recovery environment.

This script covers PostgreSQL only. Configure the selected object-storage
provider's versioned/encrypted bucket replication or consistent snapshot
separately. Database and object backups must use compatible timestamps; a
database-only restore does not restore resume objects.

## Isolated restore drill

Do not restore over a serving database. Verify the checksum and restore into a
new database with a `referbridge_restore_` prefix:

```sh
export AGE_IDENTITY_FILE=/secure/recovery/age-identity.txt
make restore BACKUP_FILE=/secure/backups/referbridge-YYYYMMDDTHHMMSSZ.dump.age
```

The restore script refuses existing/non-prefixed database names and uses
`pg_restore --exit-on-error`. Apply migrations and `alembic check` against the
restored copy, then verify table counts, account/profile joins, report/audit
rows, and a known sanitized resume object using the matching object-store
snapshot. Record backup age, restore duration, checksum, revision, row checks,
operator, and outcome in the organization's change/incident system. Rehearse
the complete database and object restore before launch and after material
infrastructure changes.

Agree and document RPO/RTO with the service owner before launch; the repository
does not assume those business objectives. Backups can contain data deleted
after the backup was taken. Keep restores isolated until deletion/retention
requirements have been reconciled.

## Secrets and key rotation

Store production values in a managed secret store, not `.env`, Compose files,
logs, CI output, or this repository. The production API requires:

- a unique `APP_SECRET_KEY` of at least 32 characters;
- authenticated TLS SMTP;
- PostgreSQL with `postgresql+asyncpg://` and TLS certificate/hostname
  verification enabled by the application; the provider CA chain must be in
  the API and worker system trust stores;
- Redis with a `rediss://` URL;
- exact HTTPS frontend origins;
- HTTPS private/public object-storage endpoints and unique storage credentials.

For `APP_SECRET_KEY` rotation, prepare one new random value in the secret store,
schedule a coordinated deployment, update every API and worker replica, then
restart them together. Existing passwords and hashed session records continue
to work; email codes, Redis rate-limit buckets, and signed discovery cursors
using the old key do not. Users can request fresh codes and cursors. Do not
revoke user sessions just to rotate this key. For SMTP, database, Redis,
object-storage, or backup-encryption credentials, rotate at the provider,
update all consumers, verify readiness and delivery/storage operations, then
revoke the old credential. Test recovery using the retained backup identity
before retiring an encryption key.

## Release checklist

Run this checklist against the exact release candidate and target-like
environment. Attach the command output and named operator/approver to the
release record; a checked source-code item alone is not evidence.

- [ ] Security review completed; threat model and vulnerability contacts current.
- [ ] `make scan` passes; CodeQL, secret scanning, and dependency workflows
  have successful hosted runs; high-risk findings are resolved or approved.
- [ ] Production settings reject development secrets/plaintext dependencies;
  DB/cache/storage TLS, cookies, origins, CORS, proxy headers, and CSP are
  reviewed from outside the deployment.
- [ ] Alembic upgrade and schema check pass on a disposable production-like DB.
- [ ] Encrypted database backup and corresponding object snapshot are created,
  checksummed, and restored into an isolated environment; application smoke
  checks and deletion/retention reconciliation pass.
- [ ] `APP_SECRET_KEY` and provider credential rotation drills complete without
  unintended data loss or exposure; recovery identities are independently held.
- [ ] `node infra/scripts/load-smoke.mjs` passes at an agreed target and bounded
  concurrency; run broader capacity tests only with written authorization.
- [ ] The Playwright public signup/keyboard smoke suite passes, and browser
  end-to-end account, onboarding, referral, private-resume, report,
  notifications, and account export/deletion journeys pass in production-like
  configuration.
- [ ] Keyboard/screen-reader, focus order, zoom/reflow, contrast, reduced-motion,
  localization, and WCAG 2.2 AA checks are completed and recorded.
- [ ] Retention periods, backup deletion replay, verified-domain lifecycle,
  audit/report retention, legal holds, privacy notice, and incident process are
  approved for each launch jurisdiction.
- [ ] Monitoring, alert routing, worker failure recovery, database/object
  restore ownership, incident contacts, and rollback procedure are exercised.

Until every applicable item has evidence and the open data-retention decisions
are approved, production deployment remains blocked.

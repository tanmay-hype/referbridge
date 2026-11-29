# ReferBridge Development Progress

Work is delivered in phases. Each phase should leave a usable, tested system;
do not mark a phase complete until its acceptance checks pass.

## Phase 1 — Runnable project foundation

**Status: Complete**

Deliver a repository scaffold, local development services, a health-check API,
and a minimal web landing page.

- [x] Establish project memory and phased delivery log.
- [x] Add backend and frontend starter applications.
- [x] Add local Compose services and container definitions.
- [x] Add backend/frontend CI and dependency/secret scanning workflows.
- [x] Document setup and the initial architecture.
- [x] Generate and check in pinned dependency lockfiles.
- [x] Run backend tests, lint, and type checks.
- [x] Run frontend lint, production build, and dependency audit.
- [x] Smoke-test the API and web app locally.
- [x] Build and start the local Compose stack; verify services and API/web endpoints.

**Acceptance:** backend health endpoint and frontend landing page run in the
local Compose stack; database and cache become healthy; backend/frontend checks
pass; setup steps are documented.

## Phase 2 — Identity, sessions, and account lifecycle

**Status: Complete**

Implement registration, login, email verification/OTP, password reset, session
management, consent capture, and secure account deletion. Add migrations,
rate-limits, CSRF protections, and authentication/security tests.

- [x] Add account persistence, Alembic migration, email-code delivery, and Redis rate limits.
- [x] Implement registration, verification, login/logout, session management,
  password recovery, consent capture, and confirmed account deletion.
- [x] Add CSRF/origin protections and authentication security tests.
- [x] Deliver account registration, verification, login, recovery, and settings UI.
- [x] Verify backend tests, lint, type checks, dependency audit, and Postgres/Redis integration.
- [x] Verify frontend lint, production build, dependency audit, and browser account lifecycle.
- [x] Apply migration in Compose and confirm no schema drift.

**Acceptance:** user can create and verify an account, sign in/out, manage
sessions, and exercise account recovery; abuse and authorization tests pass.

## Phase 3 — Candidate and referrer onboarding

**Status: Complete**

Implement role-specific profiles, company and work-email verification,
referrer verification and quotas, candidate completeness, pause mode, and
consented privacy settings.

- [x] Add candidate/referrer profiles and company-domain persistence/migration.
- [x] Add candidate profile completion and separate discovery/identity-sharing
  preferences.
- [x] Add referrer work-email code verification, server-assigned monthly quota,
  and pause mode.
- [x] Add authenticated onboarding APIs and candidate/referrer UI.
- [x] Verify CSRF, code-target binding, profile updates, and verified/paused
  eligibility behavior.
- [x] Verify backend tests, lint, formatting, type checks, dependency audit,
  frontend lint/build/audit, Compose migration, and browser onboarding flows.

**Acceptance:** candidates and referrers can complete and update their profiles;
unverified or paused referrers cannot accept new requests.

## Phase 4 — Blind discovery and referral workflow

Implement allowlist-based blind profiles, search/filtering, keyset pagination,
referral request state machine, review/decision flow, and IDOR coverage.

**Acceptance:** candidates can discover eligible referrers without identity
leaks, submit requests, and track valid state transitions; referrers can review
and respond.

## Phase 5 — Documents and profile integrations

Implement safe upload, malware scanning, document sanitization, private signed
downloads, and opt-in integrations for supported coding/profile platforms.

**Acceptance:** uploads remain private until authorized, unsafe files are
rejected, and external integration failures do not corrupt profiles.

## Phase 6 — Notifications, moderation, and audit

Implement in-app/email notifications, live updates, reporting, moderation
queues, bans, append-only audit events, expiry jobs, and operational metrics.

**Acceptance:** workflow events notify the right users; moderation and audit
actions are traceable and protected.

## Phase 7 — Production readiness

Complete threat-model mitigations, privacy/retention workflows, accessibility
and localization review, deployment/backup/restore procedures, load and
end-to-end testing, and dependency/security automation.

**Acceptance:** documented release checklist passes in a production-like
environment, including restore, key rotation, security, and accessibility
checks.

## Update log

- **2026-11-29:** Completed Phase 1. Added initial project memory, delivery
  phases, runnable API/web foundation, local Compose stack, CI/security
  workflows, and dependency lockfiles. Backend tests, lint, type checks, and
  dependency audit pass; frontend lint, production build, and dependency audit
  pass. `docker compose up --build -d` succeeded; PostgreSQL and Redis reported
  healthy, and API/web smoke tests returned successfully. The documented
  `make test lint scan migrate seed` targets also passed using a temporary
  user-local Make binary. Compose/workflow YAML parses successfully. GitHub
  Actions workflows still need their first hosted CI run.
- **2026-11-29:** Completed Phase 2. Added account persistence and migration;
  verified registration, email verification, login/logout, session revocation,
  password reset, consent capture, and confirmed account deletion. Added
  Redis-backed auth throttles, CSRF/origin protections, email delivery, and
  account lifecycle pages. Backend tests (10), lint, type checks, Postgres/
  Redis integration checks, frontend lint/build/audit, browser lifecycle
  testing, and live Compose API/web checks passed. Alembic reports no schema
  drift. A browser test exposed and verified a fix for the CSRF cookie path.
  GitHub-hosted CI still needs its first run.
- **2026-11-29:** Completed Phase 3. Added candidate/referrer profile tables,
  verified company-domain records, consent timestamps, completeness scoring,
  work-email OTP verification, a server-set monthly quota of five, and
  referrer pause/eligibility logic. Added authenticated onboarding APIs and
  `/onboarding` UI. Verified candidate and referrer flows in the browser,
  including work-email verification and pause mode; deleted the synthetic
  browser account afterward. Backend tests (12), Ruff, mypy, pip-audit,
  frontend lint/build/npm audit, Compose migration/schema check, and API/web
  smoke checks passed. Work-email verification proves mailbox/domain control,
  not employment; actual quota usage enforcement is part of Phase 4 alongside
  referral requests. Hosted GitHub Actions CI remains unverified.

# ReferBridge Project Memory

## Product

ReferBridge is a privacy-first referral platform connecting job candidates with
verified employee referrers. Candidates request referrals; referrers review and
choose whether to refer them. Protect candidate identity during discovery and
reveal personal information only at the appropriate, consented workflow step.

## Engineering invariants

- Deny access by default; enforce authorization in backend policy/service code,
  not only in the frontend.
- Treat blind-view serialization as an explicit allowlist. Never serialize a
  full user/profile model and remove sensitive fields afterward.
- Validate and normalize all external input; do not expose internal exception
  details in API responses.
- Store secrets only in environment/secret-management systems. `.env.example`
  contains names and safe placeholders, never usable credentials.
- Keep personal data collection, consent, retention, deletion, and auditability
  explicit in designs and implementation.
- Treat onboarding identity-sharing preferences as non-authorizing defaults;
  require fresh, specific consent before each later identity disclosure.
- Work-email verification proves mailbox/domain control, not employment.
- Add focused unit/integration/security tests for each feature and preserve
  working behavior when expanding the scaffold.
- Keep this document to stable project context and conventions. Record phase
  status and next actions in `progress.md`.

## Current implementation state

The runnable foundation, account lifecycle, and candidate/referrer onboarding
are implemented, including profile consent, work-email verification, quotas,
and referrer pause mode. Blind discovery and referral workflows remain future
phases; quota usage will be enforced when requests are introduced. Production
deployment is intentionally unwired. Check `progress.md` for current
verification and blockers before building on this state.

## Planned architecture

- `backend/`: Python API and background work, organized by product module.
- `frontend/`: Next.js App Router UI and shared components.
- `infra/`: container images, reverse proxy, and operational scripts.
- `docs/`: architecture, security, privacy, API, design, and operational
  decisions.
- `docker-compose.yml`: local development dependencies and app services;
  optional heavy/support services use Compose profiles.

## Working agreements

- Make each milestone independently runnable and verifiable before proceeding.
- Update `progress.md` when a milestone changes state or a deliverable lands.
- Prefer small, end-to-end increments over broad placeholder implementations.
- Update relevant docs and tests with behavior changes.

# Architecture

## Initial shape

- **Web:** Next.js App Router in `frontend/`.
- **API:** FastAPI in `backend/`, organized by product domain under
  `backend/app/modules/`.
- **Persistence:** PostgreSQL is the planned system of record; Redis is planned
  for rate limits, ephemeral state, and background work. The initial health
  endpoint does not claim either dependency is ready.
- **Files:** private object storage with malware scanning and sanitized
  downloads is planned. MinIO and ClamAV are optional local support services.
- **Background work:** worker jobs will be added alongside the feature that
  needs them.

## Implemented product modules

- **Auth:** account registration, email verification, sessions, password
  recovery, consent capture, and account deletion.
- **Onboarding:** owner-scoped candidate/referrer profiles, candidate
  completeness and consent preferences, work-email verification, verified
  domains, referrer pause mode, and a server-assigned monthly request limit.
- Referral discovery, request workflows, document handling, moderation, and
  background jobs remain future phases; see the project progress log.

## Boundaries

The browser is an untrusted client. Authorization, validation, privacy
filtering, and workflow transitions belong in the API. Domain modules should
own their schemas, services, routes, and persistence models; cross-cutting
security and configuration belong under `app/core/`.

The blind-view module will define explicit output allowlists. Search results
must not be created by exposing full profile records and deleting sensitive
fields afterward.

## Delivery strategy

Follow the independently verifiable milestones in [../progress.md](../progress.md).
The first increment is only a runnable foundation; it is not a production-ready
referral service.

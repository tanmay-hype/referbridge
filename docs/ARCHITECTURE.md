# Architecture

## Initial shape

- **Web:** Next.js App Router in `frontend/`.
- **API:** FastAPI in `backend/`, organized by product domain under
  `backend/app/modules/`.
- **Persistence:** PostgreSQL is the system of record; Redis provides
  distributed rate limiting. Liveness and dependency readiness are separate
  endpoints.
- **Files:** private object storage with malware scanning and sanitized
  downloads is planned. MinIO and ClamAV are optional local support services.
- **Background work:** the Phase 6 worker delivers notification emails and
  expires old sessions, email codes, and notifications.

## Implemented product modules

- **Auth:** account registration, email verification, sessions, password
  recovery, consent capture, and account deletion.
- **Onboarding:** owner-scoped candidate/referrer profiles, candidate
  completeness and consent preferences, work-email verification, verified
  domains, referrer pause mode, and a server-assigned monthly request limit.
- **Search and blind view:** verified/unpaused referrer discovery with
  allowlisted cards, aliases, and signed keyset cursors.
- **Referrals:** candidate requests, quota checks, referrer decisions, request
  withdrawal, and consent-gated identity disclosure.
- **Files and integrations:** private scanned/sanitized candidate resumes and
  candidate-owned public-profile snapshots from fixed provider endpoints.
- **Notifications, moderation, and audit:** in-app/email events, authenticated
  SSE, participant reports, moderator actions, operational counts, and
  append-only security events.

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
The system has production safeguards and tested operations procedures, but
deployment is not enabled by default. Choose and validate managed TLS,
secret-management, object-storage, backup, monitoring, and legal-retention
providers before launch.

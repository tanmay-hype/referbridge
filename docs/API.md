# API

## Baseline

- `GET /api/v1/health` — process-level health check, returning
  `{"status":"ok"}`.
- `GET /api/v1/health/ready` — checks PostgreSQL and Redis and returns HTTP
  `503` without dependency details if either is unavailable.
- `GET /docs` — FastAPI's development API documentation.

Use `/health` for liveness and `/health/ready` for dependency readiness. Neither
endpoint establishes that the notification worker, email provider, malware
scanner, or object storage is healthy.

## Account lifecycle

All authentication routes are under `/api/v1/auth`. JSON requests use the
standard FastAPI error shape (`{"detail":"..."}`). Auth responses are marked
`Cache-Control: no-store`.

| Method and path | Behavior |
|---|---|
| `POST /register` | Create an account and send an email-verification code. Requires a valid `email`, an 8–128 character password with an uppercase letter, a number, and a special character, and `terms_accepted: true` plus `privacy_accepted: true`. Returns a generic `202` response to avoid account enumeration. |
| `POST /email-verification/request` | Send or resend verification code; returns the same generic response for eligible and unknown addresses. |
| `POST /email-verification/confirm` | Verify an address with `email` and six-digit `code`. Codes expire after 15 minutes, allow at most five guesses, and can be consumed once. |
| `POST /login` | Authenticate verified account with `email` and `password`; sets session and CSRF cookies. |
| `POST /logout` | Revoke the current session. Requires CSRF token. |
| `GET /me` | Return the authenticated account and recorded consent timestamps/version. |
| `GET /data-export` | Download a private JSON export of account/profile data, referral participation, resume metadata, integrations, notifications, reports, and the caller's audit events. Password hashes, session tokens, CSRF values, and private object-storage keys are excluded. |

`POST /api/v1/auth/register` accepts `signup_role` (`candidate` or `referrer`,
defaulting to `candidate` for existing API clients). Candidate registration
accepts any valid email. Referrer registration rejects common personal-mail
providers and requires email verification; company-issued email access is also
verified during referrer onboarding. Referrer profile creation also rejects
accounts registered with common personal-mail providers.
| `GET /sessions` | List the current account's unexpired sessions. |
| `DELETE /sessions/{session_id}` | Revoke one of the current account's sessions. Requires CSRF token. |
| `POST /password-reset/request` | Send a reset code when the account exists; returns a generic `202` response either way. |
| `POST /password-reset/confirm` | Consume a reset code and set a password meeting the registration requirements. Revokes all active sessions. |
| `DELETE /me` | Permanently delete the account after password confirmation. Requires CSRF token. |

Session cookies are opaque, randomly generated, stored only as SHA-256 hashes,
HTTP-only, and expire after 30 days. The separate `rb_csrf` cookie must be
copied into the `X-CSRF-Token` header for state-changing authenticated requests.
The session cookie is scoped to `/api/v1` so it can authenticate all API
modules, but it is not sent to frontend page routes. The readable CSRF cookie
is scoped to `/` so same-origin application pages can attach its value to API
requests.
Production cookies are `Secure`; production also requires a unique
`APP_SECRET_KEY` of at least 32 characters. Browser origins are restricted by
`ALLOWED_ORIGINS`.

Authentication routes have Redis sliding-window limits: registration and
verification/reset requests allow five requests per hour per client address;
login allows ten per 15 minutes; code confirmation allows ten per 15 minutes.
Email codes are keyed hashes in the database and are never logged.

Local verification/reset messages are captured by Mailpit at
<http://localhost:8025>. The health endpoint remains a process-level check and
does not indicate database/cache readiness. Data exports are audited and marked
`Cache-Control: no-store`; download and store them securely.

## Candidate and referrer onboarding

Onboarding routes require a verified account. Profile reads are scoped to the
current account; profile writes and work-email verification require the CSRF
cookie/header pair. Responses are `Cache-Control: no-store`.

| Method and path | Behavior |
|---|---|
| `GET /api/v1/onboarding` | Return only the signed-in user's candidate and referrer profiles, if present. |
| `PUT /api/v1/onboarding/candidate` | Create or update candidate profile fields and explicit discovery/identity-sharing preferences. Returns a completeness percentage. |
| `PUT /api/v1/onboarding/referrer` | Create or update referrer details, work email, and pause mode. The server sets a monthly request quota of five; clients cannot choose it. |
| `POST /api/v1/onboarding/referrer/work-email/request` | Send a one-time code to the profile's work email. Uses the verification rate limit. |
| `POST /api/v1/onboarding/referrer/work-email/confirm` | Verify the exact work email with its six-digit code. Codes expire after 15 minutes and allow at most five guesses. |

Verifying a work email proves access to that mailbox and creates a verified
company-domain record; it does not independently prove employment. Referrers
are eligible to receive requests only while the work email/domain are verified
and pause mode is off. Each referrer's server-assigned monthly quota is five
requests; quota usage is enforced by the referral request endpoint.

## Blind discovery and referral requests

Discovery and referral routes require a verified account and return
`Cache-Control: no-store`. Discovery additionally requires a candidate profile
with discovery consent. Outputs use explicit allowlists and random stable
aliases; profile UUIDs, names, email addresses, and work emails are not
included in discovery cards or the blind candidate view.

| Method and path | Behavior |
|---|---|
| `GET /api/v1/discovery/referrers` | Search eligible verified, unpaused referrers by optional company/job title. Uses signed UUID keyset cursors (`limit` 1–50; default 20). |
| `POST /api/v1/referrals` | Submit a request using a discovered `referrer_alias`, target role, optional HTTPS job URL, and a 20–1200 character note. Requires CSRF and discovery consent. Duplicate pending requests are rejected; creation is limited to 10 attempts per hour per client IP. |
| `GET /api/v1/referrals` | List the signed-in candidate's requests and blind referrer cards. |
| `GET /api/v1/referrals/inbox` | List the signed-in referrer's requests and blind candidate profiles. Candidate name/email are included only after per-request identity consent. |
| `POST /api/v1/referrals/{id}/decision` | Referrer accepts or declines a pending request. Only the owning referrer can decide; acceptance also requires current verified, unpaused eligibility. Terminal requests cannot be decided again. |
| `POST /api/v1/referrals/{id}/withdraw` | Candidate withdraws their own pending request. |
| `POST /api/v1/referrals/{id}/identity-consent` | Candidate explicitly shares their name and account email for an accepted request. This is separate from the onboarding preference and cannot recall information already seen. |

Requests transition from `pending` to exactly one terminal state:
`accepted`, `declined`, or `withdrawn`. Each submitted request counts toward
the referrer's UTC calendar-month quota, regardless of its later state. The
referrer row is locked during submission to serialize quota checks, and the
candidate profile is locked while consent is checked. Accepting a request
rechecks eligibility while locking the referrer profile. Request notes are
visible to the selected referrer; candidates are warned not to put identifying
details there. A user-provided note is not automatically identity-scrubbed.

The onboarding identity-sharing preference does not authorize disclosure for
any specific referral. A candidate must provide explicit, request-specific
consent after acceptance before the referrer can access candidate name/email.
Work-email verification proves mailbox/domain control, not employment.

## Private resumes

Resume routes require a verified account and return `Cache-Control: no-store`.
They manage one resume owned by the signed-in candidate.

| Method and path | Behavior |
|---|---|
| `GET /api/v1/files/resume` | Return the owner's resume metadata, or 404 when none exists. |
| `POST /api/v1/files/resume` | CSRF-protected multipart PDF upload; 6 MiB maximum and five attempts per hour per client IP. Uploads are rejected unless both malware scans succeed. |
| `GET /api/v1/files/resume/download-url` | Return a private object-storage URL valid for five minutes. Only the owner can request it. |
| `DELETE /api/v1/files/resume` | Remove the owner's resume and private object. |

The service scans the original PDF and stores only an image-only sanitized
PDF. Rasterization strips searchable text, metadata, annotations, and active
PDF content. Processing is bounded to 20 pages, 24 million rendered pixels,
and 24 million source-image pixels; embedded files are not copied into the
sanitized output. A resume is not disclosed when candidate identity is shared with
a referrer; that requires a separate explicit document-sharing workflow.
Account deletion removes the stored object first and is refused when storage
cleanup cannot be completed. Enable the Compose `support` profile for local
ClamAV and S3-compatible storage.

## Public profile integrations

These routes require a verified account and a saved candidate profile. They
return `Cache-Control: no-store`; writes require CSRF and are limited to 12
attempts per hour per client IP.

| Method and path | Behavior |
|---|---|
| `GET /api/v1/candidate/integrations` | List the signed-in candidate's connected public profiles. |
| `PUT /api/v1/candidate/integrations/{provider}` | Fetch and save a public GitHub, LeetCode, HackerRank, or HackerEarth profile by username. A failed fetch leaves an existing saved profile unchanged. |
| `DELETE /api/v1/candidate/integrations/{provider}` | Remove the signed-in candidate's connected profile. |

Only provider hostnames and provider-specific usernames are accepted; requests
use HTTPS, do not follow redirects, and enforce time and response-size limits.
GitHub and LeetCode responses contribute a small public summary. HackerRank and
HackerEarth are checked for public reachability. These links do not prove
profile ownership and are private to the candidate; they are not included in
discovery, referral, or identity-consent responses.

## Notifications, reports, moderation, and audit

Notifications are created transactionally for referral receipt, decision,
withdrawal, identity sharing, and account bans. In-app records are retained for
90 days. The phase6 worker sends email notifications with bounded exponential
retries, removes expired notifications and authentication records, and logs
delivery failures without logging notification contents. Authenticated event
streams reconnect every 60 seconds; clients may reconnect using the last event
ID.

| Method and path | Behavior |
|---|---|
| `GET /api/v1/notifications` | List the signed-in user's unexpired notifications. |
| `POST /api/v1/notifications/{id}/read` | Mark one owned notification as read. Requires CSRF. |
| `GET /api/v1/notifications/stream` | Authenticated Server-Sent Events stream of new notifications. |
| `POST /api/v1/reports` | Report the other participant in one of the caller's referral requests; accepts a reason (`abuse`, `spam`, `privacy`, `other`) and 20–2000 character details. Requires CSRF and is rate-limited to five reports per hour. |
| `GET /api/v1/moderation/reports` | Moderator-only queue; filter by `status` (`open`, `resolved`, `dismissed`). |
| `POST /api/v1/moderation/reports/{id}/decision` | Moderator-only resolution or dismissal. Requires CSRF. |
| `POST /api/v1/moderation/users/{id}/ban` | Moderator-only account restriction with reason and optional future expiry. Requires CSRF. |
| `POST /api/v1/moderation/users/{id}/unban` | Moderator-only removal of an account restriction. Requires CSRF. |
| `GET /api/v1/moderation/audit` | Moderator-only paginated, append-only audit events. |
| `GET /api/v1/moderation/metrics` | Moderator-only aggregate operational counters; no user email or report text is included. |

Users cannot report referral requests they do not participate in. Moderators
are provisioned directly by an authorized database operator; accounts default
to non-moderator. Banning an account revokes its active sessions; unbanning
requires the user to sign in again. Audit rows have no update/delete API and
PostgreSQL rejects updates and deletes at the database layer. The local worker
runs as a Compose service; use `make worker` when running the API outside
Compose.

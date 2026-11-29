# API

## Baseline

- `GET /api/v1/health` — process-level health check, returning
  `{"status":"ok"}`.
- `GET /docs` — FastAPI's development API documentation.

The health endpoint currently does not check database, cache, or worker
connectivity. Do not use it as a production readiness signal until dependency
checks are implemented.

## Account lifecycle

All authentication routes are under `/api/v1/auth`. JSON requests use the
standard FastAPI error shape (`{"detail":"..."}`). Auth responses are marked
`Cache-Control: no-store`.

| Method and path | Behavior |
|---|---|
| `POST /register` | Create an account and send an email-verification code. Requires `email`, a 12–128 character `password`, and `terms_accepted: true` plus `privacy_accepted: true`. Returns a generic `202` response to avoid account enumeration. |
| `POST /email-verification/request` | Send or resend verification code; returns the same generic response for eligible and unknown addresses. |
| `POST /email-verification/confirm` | Verify an address with `email` and six-digit `code`. Codes expire after 15 minutes, allow at most five guesses, and can be consumed once. |
| `POST /login` | Authenticate verified account with `email` and `password`; sets session and CSRF cookies. |
| `POST /logout` | Revoke the current session. Requires CSRF token. |
| `GET /me` | Return the authenticated account and recorded consent timestamps/version. |
| `GET /sessions` | List the current account's unexpired sessions. |
| `DELETE /sessions/{session_id}` | Revoke one of the current account's sessions. Requires CSRF token. |
| `POST /password-reset/request` | Send a reset code when the account exists; returns a generic `202` response either way. |
| `POST /password-reset/confirm` | Consume a reset code and set a new password. Revokes all active sessions. |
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
does not indicate database/cache readiness.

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
and pause mode is off. Phase 4 will enforce quota usage when referral requests
are introduced. Candidate discovery requires recorded discovery consent; the
onboarding identity-sharing preference is not authorization to reveal identity
for any particular referral. Each later disclosure must collect its own
explicit consent.

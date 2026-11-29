# Security

## Current status

Account registration, Argon2id password hashing, verified-email login, opaque
revocable sessions, one-time email verification/reset codes, password reset,
CSRF protection, origin checks, auth rate limits, consent timestamps, and
account deletion are implemented. Onboarding profile writes are authenticated,
CSRF-protected, scoped to the current account, and returned with no-store
headers. Referrer email codes are bound to the exact target address and
verification status is invalidated when the work email or claimed company
changes. Work-email verification proves mailbox/domain control, not employment.
The service is still under active
development; it has not received an independent security review and must not
be deployed with real user data yet.

## Development rules

- Never commit usable secrets; use environment variables and a managed secret
  store for deployed environments.
- Enforce authorization in backend code and default to denying access.
- Use explicit allowlists for privacy-sensitive responses.
- Add tests for abuse cases and security boundaries with each feature.
- Use `APP_SECRET_KEY` with a unique random value of at least 32 characters in
  production; never use the local development fallback.
- Configure production SMTP with authenticated TLS and set `ALLOWED_ORIGINS` to
  the exact HTTPS frontend origins.
- Run `make scan` and review findings before releases.

To report a vulnerability, contact the project maintainers privately. Do not
include exploit details in public issues.

# Security

## Current status

Account registration, Argon2id password hashing, verified-email login, opaque
revocable sessions, one-time email verification/reset codes, password reset,
CSRF protection, origin checks, auth rate limits, consent timestamps, and
account deletion are implemented. Onboarding profile writes are authenticated,
CSRF-protected, scoped to the current account, and returned with no-store
headers. Referrer email codes are bound to the exact target address and
verification status is invalidated when the work email or claimed company
changes. Discovery and referral routes use owner-scoped queries and allowlist
serializers; request decisions, withdrawals, and per-request identity consent
are tested against cross-account access. Referral creation is rate-limited;
monthly quota checks lock the referrer profile row, and accepting a request
rechecks verified/unpaused eligibility under that row lock. Work-email
verification proves mailbox/domain control, not employment. Resume uploads are
size-limited and PDF-only, scanned before and after rasterization, stored in a
private S3-compatible bucket, and downloaded only through short-lived
owner-authorized links. Scanner and storage failures fail closed.
Candidate profile integrations use provider-specific usernames and fixed HTTPS
hosts, disable redirects and environment proxies, and bound request time and
response size. A provider failure does not overwrite previously saved profile
data, and integration data is excluded from all referrer-facing serializers.
Production configuration rejects plaintext Redis, non-PostgreSQL database
URLs, development database defaults, HTTP browser origins, and non-HTTPS
storage endpoints; the API requires certificate-verified TLS for PostgreSQL
and sets secure cookies and HSTS. API and web responses include baseline
clickjacking, MIME-sniffing, referrer, permissions, and Content Security Policy
headers. `/health/ready` checks PostgreSQL and Redis; `/health` remains liveness
only.

This is not a security certification. The service has not received an
independent security review. Do not deploy real user data until the release
checklist is completed in the target environment and the open retention,
backup, key-management, and incident-response decisions are approved.

## Development rules

- Never commit usable secrets; use environment variables and a managed secret
  store for deployed environments.
- Enforce authorization in backend code and default to denying access.
- Use explicit allowlists for privacy-sensitive responses.
- Add tests for abuse cases and security boundaries with each feature.
- Keep outbound profile fetches restricted to fixed provider hosts; do not
  accept arbitrary URLs, follow redirects, or persist a failed refresh.
- Use `APP_SECRET_KEY` with a unique random value of at least 32 characters in
  production; never use the local development fallback.
- Configure production SMTP with authenticated TLS and set `ALLOWED_ORIGINS` to
  the exact HTTPS frontend origins.
- Use certificate-verified TLS PostgreSQL (`postgresql+asyncpg://`) and TLS
  Redis (`rediss://`).
- Terminate browser TLS at a managed/reviewed ingress; keep the API, database,
  Redis, object storage, malware scanner, and worker on private networks.
- Rotate credentials through the secret manager. Changing `APP_SECRET_KEY`
  invalidates OTP hashes, rate-limit keys, and signed discovery cursors but
  does not rehash passwords or invalidate session tokens. Schedule rotation,
  restart every API/worker replica with the same new key, and expect outstanding
  email codes and cursors to require renewal.
- Use encrypted backups with a separately controlled age identity; never store
  the private identity alongside the backup.
- Run `make scan` and review findings before releases.

To report a vulnerability, contact the project maintainers privately. Do not
include exploit details in public issues.

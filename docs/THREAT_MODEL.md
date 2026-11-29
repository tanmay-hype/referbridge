# Threat model

This is the initial scope inventory. Threats and mitigations must be expanded
with each product phase; this document is not a security certification.

| Component | Initial concerns | Planned controls |
|---|---|---|
| Browser and API | Forged requests, account enumeration, IDOR | Validation, rate limits, deny-by-default authorization, security tests |
| Candidate profiles | Identity leaks during discovery | Explicit blind-view allowlists and leak tests |
| Uploaded files | Malware, parser abuse, unintended disclosure | Size/type limits, scanning, sanitization, private storage, short-lived URLs |
| Integrations | Untrusted remote responses and credentials | Opt-in, scoped credentials, timeouts, response validation |
| Operations | Secret exposure, unauthorized access, data loss | Secret management, audit logs, backups, restore drills, key rotation |

Refer to [SECURITY.md](./SECURITY.md) for reporting and handling security issues.

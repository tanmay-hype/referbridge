# Threat model

This is the initial scope inventory. Threats and mitigations must be expanded
with each product phase; this document is not a security certification.

| Asset/trust boundary | Threat and impact | Implemented/pre-release control | Residual risk / owner |
|---|---|---|---|
| Browser → API | CSRF, XSS, account enumeration, brute force, IDOR | SameSite cookies plus CSRF/origin checks; CSP/security headers; generic auth responses; Redis rate limits; owner-scoped reads/writes; no-store PII responses | CSP includes inline scripts for Next.js compatibility; independently review policy and run browser security tests. |
| Identity and profiles | Candidate identity or consent leakage | Blind-view allowlists; per-request identity consent; explicit data export; deletion endpoint; privacy regression tests | Audit actor IDs and account deletion records need an approved retention/pseudonymization policy. |
| Uploaded documents | Malware, parser exhaustion, accidental public access | PDF/size/page/pixel limits; ClamAV before and after rasterization; image-only output; private storage; short signed links | Scanner and object storage availability; storage backup and deletion replay must be tested with chosen provider. |
| External profile fetches | SSRF, redirects, oversized/malicious responses | Fixed provider hosts, HTTPS, no redirects/proxies, time/size bounds, output validation | Provider availability and policy changes remain external dependencies. |
| User reports/moderation | Report abuse, unauthorized bans, staff misuse | Participant-only reports, report rate limits, moderator role checked server-side, session revocation on bans, append-only PostgreSQL audit trigger | Moderator MFA, staff provisioning process, and response SLAs are deployment responsibilities. |
| Database/cache/object storage | Credential theft, plaintext transport, data loss | Production config enforces TLS database/cache/storage URLs and unique secrets; encrypted DB backup/restore scripts; private object storage | Production provider, network segmentation, KMS/age identity custody, RPO/RTO, and object backup need environment-specific approval. |
| CI and dependencies | Vulnerable package or leaked credentials | Lockfiles, scheduled dependency audits, Dependabot, secret scanning; CodeQL workflow | Hosted CI results and supply-chain review must be required checks on the protected default branch. |
| Localization/accessibility | Exclusion, keyboard barriers, motion sensitivity | `lang="en"`, semantic landmarks, visible focus, labels, reduced-motion support, skip links, manual keyboard review | English is the only supported locale; complete WCAG 2.2 AA audit with assistive technology before launch. |

Refer to [SECURITY.md](./SECURITY.md) for reporting and handling security
issues. This is a working threat inventory, not an independent security
assessment.

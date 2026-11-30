# Data protection

The product handles candidate and referrer personal data. It implements
purpose-specific discovery and identity consent, access controls, an account
data export, and account deletion. Retention and deletion rules below are the
current engineering behavior, not a legal determination. Confirm applicable
law, retention periods, lawful bases, and user notices with qualified counsel
for every launch jurisdiction; this document is not legal advice.

Discovery must use privacy-preserving response schemas. A candidate's identity
or documents must not be disclosed to a referrer until the candidate has
consented to the applicable workflow step.

Account creation records the accepted terms/privacy timestamps and consent
version. Account deletion currently hard-deletes the user and cascades to its
candidate/referrer profiles, authentication sessions, and email codes.
Verified company-domain records are shared business data and may remain after
the last profile is deleted. Define the product's retention, export, and
legal-hold policy before launch.

`GET /api/v1/auth/data-export` requires an authenticated session and downloads
an explicit allowlist of the caller's account and profile fields, referral
participation, integrations, resume metadata, notifications, reports, and
audit events. It excludes password hashes, session/CSRF secrets, internal
storage keys, and another participant's identity unless that identity was
already disclosed with request-specific consent. The PDF itself is not part of
the JSON export; the user can download it separately using the owner-scoped
five-minute link.

Candidate onboarding stores profile fields and separate timestamps for
discovery and future identity-sharing preferences. Discovery consent is required
before a profile may be included in discovery; a saved identity-sharing
preference does not replace consent for a specific referral disclosure.
Referrer onboarding stores a work email and verifies access to that mailbox
using a short-lived, single-use code. The associated company name/domain is
shared domain data and is retained in the verified-domain registry; mailbox
verification alone is not independent proof of employment. These features are
development-only until the retention and deletion policy is finalized.

Signup lets a person choose candidate or referrer. Candidate signup accepts any
valid email; referrer signup requires email and work-mailbox verification and
rejects common consumer-mail providers. This provider list cannot prove
employment or enumerate every personal mail service. Referrer profile creation
also rejects accounts registered with common consumer-mail providers.

Discovery and referral responses use allowlisted fields and stable random
aliases rather than profile/user IDs or account emails. Candidate names and
account emails remain unavailable to referrers until the candidate separately
consents for a particular accepted request. Request notes are user-provided
and visible to their selected referrer; the interface warns candidates not to
include identifying details, but notes are not automatically scrubbed.

Resume uploads are one PDF per candidate. The original is scanned and
rasterized (maximum 6 MiB, 20 pages, 24 million rendered pixels, and 24 million
source-image pixels); only the image-only sanitized output is stored in private
S3-compatible storage. The filename is normalized to `resume.pdf`, while the
object key and content hash are not exposed through the API. Only the candidate
can request a five-minute signed download link. A resume is not shared with a
referrer during identity reveal; an explicit document-specific consent step is
required before that behavior is implemented. Resume objects are removed on
replacement, explicit deletion, and account deletion. Uploads fail closed when
the malware scanner or private storage is unavailable.

Candidates may explicitly connect public GitHub, LeetCode, HackerRank, and
HackerEarth profiles. The integration stores the username, public profile URL,
limited public metrics where available, and last successful fetch time. These
links are candidate-owned, are not proof of profile ownership, and are not
shared with referrers by discovery or identity consent. Removing a connection
deletes its saved summary; account deletion cascades to all connections.

## Current retention behavior and unresolved launch policy

| Data | Current behavior |
|---|---|
| Email verification/reset/work-email codes | Expire after 15 minutes; the worker deletes expired rows. |
| Authentication sessions | Expire after 30 days; the worker deletes expired sessions and revoked sessions after 30 days. |
| In-app notifications | Expire and are deleted after 90 days. |
| Candidate/referrer profiles, referrals, integrations, and resume metadata | Retained until owner deletion or the feature's explicit removal action. |
| Private resume objects | Deleted during replacement, explicit removal, and account deletion; deletion fails closed if object storage is unavailable. |
| Reports and append-only audit events | No automatic expiry is currently configured. Details and actor/entity UUIDs may be personal data and require a documented retention/legal-hold policy before real-user launch. |
| Verified company/domain registry | May outlive the account because it is shared business-domain data; it is not an employment verification record. |
| Encrypted database backups | Retained according to the operator's backup policy. Restored backups may contain data deleted after the backup was taken; isolate restores and reapply deletion requests from the separately maintained deletion/incident records before serving traffic. |

Account deletion writes an audit event and cascades user-owned relational
records. The audit trail intentionally retains security events; exact
pseudonymization and expiry policy is unresolved. Backups and shared verified
domain records are not synchronously erased by account deletion. Do not claim
complete erasure from backups until the chosen backup retention and deletion
replay process has been approved and exercised.

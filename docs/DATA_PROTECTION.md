# Data protection

The product is intended to handle candidate and referrer personal data. Before
collecting real user data, implement and document purpose limitation, explicit
consent, access controls, retention schedules, account export/deletion, and
auditable deletion outcomes. Confirm legal obligations for each launch
jurisdiction with qualified counsel; this document is not legal advice.

Discovery must use privacy-preserving response schemas. A candidate's identity
or documents must not be disclosed to a referrer until the candidate has
consented to the applicable workflow step.

Account creation records the accepted terms/privacy timestamps and consent
version. Account deletion currently hard-deletes the user and cascades to its
candidate/referrer profiles, authentication sessions, and email codes.
Verified company-domain records are shared business data and may remain after
the last profile is deleted. Define the product's retention, export, and
legal-hold policy before launch.

Candidate onboarding stores profile fields and separate timestamps for
discovery and future identity-sharing preferences. Discovery consent is required
before a profile may be included in discovery; a saved identity-sharing
preference does not replace consent for a specific referral disclosure.
Referrer onboarding stores a work email and verifies access to that mailbox
using a short-lived, single-use code. The associated company name/domain is
shared domain data and is retained in the verified-domain registry; mailbox
verification alone is not independent proof of employment. These features are
development-only until the retention and deletion policy is finalized.

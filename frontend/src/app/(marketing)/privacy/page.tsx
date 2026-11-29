import Link from "next/link";

export default function PrivacyPage() {
  return (
    <main className="legal-page">
      <Link className="brand" href="/">
        refer<span>bridge</span>
      </Link>
      <p className="eyebrow">Draft for development</p>
      <h1 className="legal-title">Privacy Notice</h1>
      <p className="legal-warning">
        This draft has not been legally reviewed. Do not submit real personal
        data until a final notice and production safeguards are in place.
      </p>
      <h2>Account information</h2>
      <p>
        Account creation stores your email address, an Argon2id password hash,
        account timestamps, and the versions and timestamps of the terms and
        privacy consent you accepted. Candidate profiles store the fields you
        provide and separate discovery and future identity-sharing preferences.
        Referrer profiles store company details and a work email used for
        mailbox verification. Verification and password-reset codes are
        short-lived and stored as keyed hashes.
      </p>
      <h2>Sessions and security</h2>
      <p>
        Signed-in sessions use opaque random tokens stored as hashes. Session
        records include creation and expiry times and may include the browser
        user-agent string to help you recognize your sessions.
      </p>
      <h2>Deletion and retention</h2>
      <p>
        Deleting your account currently removes its account, session, and
        authentication-code records. A complete retention schedule, backups
        policy, and data-export process remain to be defined before launch.
        Verified company-domain records may remain as shared company data.
      </p>
    </main>
  );
}

import Link from "next/link";

export default function TermsPage() {
  return (
    <main className="legal-page">
      <Link className="brand" href="/">
        refer<span>bridge</span>
      </Link>
      <p className="eyebrow">Draft for development</p>
      <h1 className="legal-title">Terms of Service</h1>
      <p className="legal-warning">
        These draft terms have not been legally reviewed and are not suitable for
        operating a public service. Final terms must be approved before launch.
      </p>
      <h2>Using the service</h2>
      <p>
        ReferBridge is being developed to help candidates and employee referrers
        connect. Do not submit real personal data while the service is in
        development. Do not impersonate others, misuse referral requests, or
        attempt to access another person’s account.
      </p>
      <h2>Availability and outcomes</h2>
      <p>
        The service is experimental. A referral request does not guarantee a
        response, referral, interview, or employment outcome.
      </p>
      <h2>Account control</h2>
      <p>
        Accounts can be deleted from account settings. More complete usage,
        retention, and dispute terms must be defined before public launch.
      </p>
    </main>
  );
}

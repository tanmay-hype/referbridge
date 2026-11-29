import Link from "next/link";

export default function Home() {
  return (
    <main className="page">
      <nav className="nav" aria-label="Main navigation">
        <Link className="brand" href="/" aria-label="ReferBridge home">
          refer<span>bridge</span>
        </Link>
        <div className="nav-actions">
          <a className="nav-link" href="#how-it-works">
            How it works
          </a>
          <Link className="nav-login" href="/login">
            Sign in
          </Link>
        </div>
      </nav>

      <section className="hero" aria-labelledby="hero-title">
        <p className="eyebrow">Good work deserves a way in</p>
        <h1 id="hero-title">
          Find your next role
          <br />
          <span>through people.</span>
        </h1>
        <p className="intro">
          Meet verified employees who can help your application get the
          attention it deserves. Your identity stays private while you explore.
        </p>
        <Link className="button" href="/register">
          Get started <span aria-hidden="true">→</span>
        </Link>
        <p className="privacy-note">
          Built around your consent. Shared only when you choose.
        </p>
      </section>

      <section className="steps" id="how-it-works" aria-label="How it works">
        <article>
          <span className="step-number">01</span>
          <h2>Explore privately</h2>
          <p>Discover verified referrers without putting your identity out there.</p>
        </article>
        <article>
          <span className="step-number">02</span>
          <h2>Make a thoughtful ask</h2>
          <p>Share the role and context so a referrer can make an informed choice.</p>
        </article>
        <article>
          <span className="step-number">03</span>
          <h2>Move forward together</h2>
          <p>You stay in control of what you share at every step.</p>
        </article>
      </section>

      <footer>
        <span>ReferBridge</span>
        <span>
          <Link href="/privacy">Privacy</Link> ·{" "}
          <Link href="/terms">Terms</Link> · Privacy first, people always.
        </span>
      </footer>
    </main>
  );
}

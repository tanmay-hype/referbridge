import Link from "next/link";

export default function AppLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="app-nav">
        <Link className="brand" href="/">
          refer<span>bridge</span>
        </Link>
        <nav className="app-links" aria-label="Account navigation">
          <Link className="nav-link" href="/candidate">
            Discover
          </Link>
          <Link className="nav-link" href="/referrer">
            Inbox
          </Link>
          <Link className="nav-link" href="/notifications">
            Notifications
          </Link>
          <Link className="nav-link" href="/onboarding">
            Your profile
          </Link>
          <Link className="nav-link" href="/settings/account">
            Account settings
          </Link>
        </nav>
      </header>
      <div id="main-content" tabIndex={-1}>
        {children}
      </div>
    </>
  );
}

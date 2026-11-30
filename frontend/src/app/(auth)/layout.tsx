import Link from "next/link";

export default function AuthLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      <a className="skip-link" href="#auth-content">
        Skip to content
      </a>
      <main className="auth-shell" id="auth-content" tabIndex={-1}>
        <Link className="brand auth-brand" href="/">
          refer<span>bridge</span>
        </Link>
        {children}
      </main>
    </>
  );
}

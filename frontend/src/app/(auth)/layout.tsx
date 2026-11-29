import Link from "next/link";

export default function AuthLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <main className="auth-shell">
      <Link className="brand auth-brand" href="/">
        refer<span>bridge</span>
      </Link>
      {children}
    </main>
  );
}

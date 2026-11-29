import Link from "next/link";

import { LoginForm } from "@/components/features/auth-forms";

export default function LoginPage() {
  return (
    <section className="auth-card">
      <p className="eyebrow">Welcome back</p>
      <h1 className="auth-title">Sign in</h1>
      <p className="auth-description">
        Sign in to manage your private ReferBridge account.
      </p>
      <LoginForm />
      <p className="auth-switch">
        New to ReferBridge? <Link href="/register">Create an account</Link>
      </p>
    </section>
  );
}

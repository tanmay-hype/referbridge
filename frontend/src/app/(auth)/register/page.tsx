import Link from "next/link";

import { RegisterForm } from "@/components/features/auth-forms";

export default function RegisterPage() {
  return (
    <section className="auth-card">
      <p className="eyebrow">A thoughtful first step</p>
      <h1 className="auth-title">Create your account</h1>
      <p className="auth-description">
        Your email stays private while you get started. We’ll ask you to verify it.
      </p>
      <RegisterForm />
      <p className="auth-switch">
        Already have an account? <Link href="/login">Sign in</Link>
      </p>
    </section>
  );
}

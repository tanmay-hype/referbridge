import Link from "next/link";

import { VerifyForm } from "@/components/features/auth-forms";

export default function VerifyPage() {
  return (
    <section className="auth-card">
      <p className="eyebrow">One quick check</p>
      <h1 className="auth-title">Verify your email</h1>
      <p className="auth-description">
        Enter the six-digit code we emailed you. Codes expire after 15 minutes.
      </p>
      <VerifyForm />
      <p className="auth-switch">
        Need to start again? <Link href="/register">Create an account</Link>
      </p>
    </section>
  );
}

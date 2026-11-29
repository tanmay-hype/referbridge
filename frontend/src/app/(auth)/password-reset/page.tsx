import Link from "next/link";

import { PasswordResetForm } from "@/components/features/auth-forms";

export default function PasswordResetPage() {
  return (
    <section className="auth-card">
      <p className="eyebrow">Account recovery</p>
      <h1 className="auth-title">Reset your password</h1>
      <p className="auth-description">
        We’ll send a short-lived code if the address is eligible for recovery.
      </p>
      <PasswordResetForm />
      <p className="auth-switch">
        Remembered it? <Link href="/login">Back to sign in</Link>
      </p>
    </section>
  );
}

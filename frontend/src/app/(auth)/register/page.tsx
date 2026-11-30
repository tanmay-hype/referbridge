"use client";

import Link from "next/link";
import { useState } from "react";

import { RegisterForm } from "@/components/features/auth-forms";

type SignupRole = "candidate" | "referrer";

export default function RegisterPage() {
  const [signupRole, setSignupRole] = useState<SignupRole>();

  return (
    <section className="auth-card">
      <p className="eyebrow">A thoughtful first step</p>
      {!signupRole ? (
        <>
          <h1 className="auth-title">Get started as a</h1>
          <p className="auth-description">
            Choose how you’d like to use ReferBridge.
          </p>
          <div className="auth-form">
            <button
              className="secondary-button role-choice"
              type="button"
              onClick={() => setSignupRole("candidate")}
            >
              <span className="role-choice-label">Candidate</span>
              <span className="field-hint">
                Explore opportunities. Any email address is welcome.
              </span>
            </button>
            <button
              className="secondary-button role-choice"
              type="button"
              onClick={() => setSignupRole("referrer")}
            >
              <span className="role-choice-label">Referrer</span>
              <span className="field-hint">
                Help candidates. Sign up with your company email.
              </span>
            </button>
          </div>
        </>
      ) : (
        <>
          <h1 className="auth-title">
            Create your {signupRole} account
          </h1>
          <p className="auth-description">
            {signupRole === "referrer"
              ? "Use your company-issued email address. We’ll send a verification code to confirm access."
              : "Use any email address you can access. We’ll send a verification code to confirm it."}
          </p>
          <RegisterForm signupRole={signupRole} />
          <button
            className="text-link account-type-switch"
            type="button"
            onClick={() => setSignupRole(undefined)}
          >
            Choose a different account type
          </button>
        </>
      )}
      <p className="auth-switch">
        Already have an account? <Link href="/login">Sign in</Link>
      </p>
    </section>
  );
}

"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { FormEvent } from "react";

import { apiRequest } from "@/lib/api";

type Message = { message: string };
type SignupRole = "candidate" | "referrer";

const PASSWORD_PATTERN =
  "(?=.*[A-Z])(?=.*[0-9])(?=.*[^A-Za-z0-9\\s]).{8,128}";
const PASSWORD_TITLE =
  "Use at least 8 characters, including an uppercase letter, a number, and a special character.";

function useFormStatus() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function submit(
    event: FormEvent<HTMLFormElement>,
    action: () => Promise<void>,
  ) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "The request could not be completed.",
      );
    } finally {
      setBusy(false);
    }
  }

  return { busy, error, notice, setBusy, setError, setNotice, submit };
}

export function RegisterForm({ signupRole }: { signupRole: SignupRole }) {
  const { busy, error, notice, setNotice, submit } = useFormStatus();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    const form = event.currentTarget;
    const data = new FormData(form);
    await submit(event, async () => {
      const response = await apiRequest<Message>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify({
          email: data.get("email"),
          password: data.get("password"),
          signup_role: signupRole,
          terms_accepted: data.get("terms") === "on",
          privacy_accepted: data.get("privacy") === "on",
        }),
      });
      setNotice(response?.message ?? "If your account can be created, a code will be sent.");
    });
  }

  return (
    <form className="auth-form signup-form" onSubmit={handleSubmit}>
      <label>
        {signupRole === "referrer" ? "Company email address" : "Email address"}
        <input
          name="email"
          type="email"
          autoComplete="email"
          placeholder={
            signupRole === "referrer" ? "you@company.com" : undefined
          }
          required
        />
      </label>
      <label>
        Password
        <input
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={8}
          maxLength={128}
          pattern={PASSWORD_PATTERN}
          title={PASSWORD_TITLE}
          required
        />
      </label>
      <label className="check-row">
        <input name="terms" type="checkbox" required />
        <span>
          I agree to the <Link href="/terms">Terms</Link>.
        </span>
      </label>
      <label className="check-row">
        <input name="privacy" type="checkbox" required />
        <span>
          I have read the <Link href="/privacy">Privacy Notice</Link>.
        </span>
      </label>
      <FormFeedback error={error} notice={notice} />
      <button className="button form-button" type="submit" disabled={busy}>
        {busy ? "Creating account…" : "Create account"}
      </button>
      {notice && (
        <Link className="text-link" href="/verify">
          Continue to email verification
        </Link>
      )}
    </form>
  );
}

export function LoginForm() {
  const router = useRouter();
  const { busy, error, submit } = useFormStatus();

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    const form = event.currentTarget;
    const data = new FormData(form);
    await submit(event, async () => {
      await apiRequest("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: data.get("email"),
          password: data.get("password"),
        }),
      });
      const next = new URLSearchParams(window.location.search).get("next");
      router.push(
        next?.startsWith("/") && !next.startsWith("//")
          ? next
          : "/settings/account",
      );
      router.refresh();
    });
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
      <label>
        Email address
        <input name="email" type="email" autoComplete="email" required />
      </label>
      <label>
        Password
        <input
          name="password"
          type="password"
          autoComplete="current-password"
          maxLength={128}
          required
        />
      </label>
      <FormFeedback error={error} />
      <button className="button form-button" type="submit" disabled={busy}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
      <Link className="text-link" href="/password-reset">
        Forgot your password?
      </Link>
    </form>
  );
}

export function VerifyForm() {
  const { busy, error, notice, setBusy, setError, setNotice, submit } =
    useFormStatus();
  const [verified, setVerified] = useState(false);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    const data = new FormData(event.currentTarget);
    await submit(event, async () => {
      const response = await apiRequest<Message>(
        "/api/v1/auth/email-verification/confirm",
        {
          method: "POST",
          body: JSON.stringify({
            email: data.get("email"),
            code: data.get("code"),
          }),
        },
      );
      setNotice(response?.message ?? "Email verified.");
      setVerified(true);
    });
  }

  async function resend(email: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const response = await apiRequest<Message>(
        "/api/v1/auth/email-verification/request",
        {
          method: "POST",
          body: JSON.stringify({ email }),
        },
      );
      setNotice(response?.message ?? "If eligible, a new code will be sent.");
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not request another code.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (verified) {
    return (
      <div className="auth-form">
        <FormFeedback error={error} notice={notice} />
        <Link className="button form-button" href="/login">
          Continue to sign in
        </Link>
      </div>
    );
  }

  return (
    <form className="auth-form" onSubmit={handleSubmit}>
      <label>
        Email address
        <input name="email" type="email" autoComplete="email" required />
      </label>
      <label>
        Six-digit code
        <input
          name="code"
          inputMode="numeric"
          pattern="[0-9]{6}"
          minLength={6}
          maxLength={6}
          autoComplete="one-time-code"
          required
        />
      </label>
      <FormFeedback error={error} notice={notice} />
      <button className="button form-button" type="submit" disabled={busy}>
        {busy ? "Verifying…" : "Verify email"}
      </button>
      <button
        className="text-button"
        type="button"
        disabled={busy}
        onClick={(event) => {
          const form = event.currentTarget.form;
          if (form) {
            void resend(String(new FormData(form).get("email") ?? ""));
          }
        }}
      >
        Resend code
      </button>
    </form>
  );
}

export function PasswordResetForm() {
  const { busy, error, notice, setNotice, submit } = useFormStatus();
  const [requested, setRequested] = useState(false);
  const [completed, setCompleted] = useState(false);

  async function requestCode(event: FormEvent<HTMLFormElement>) {
    const data = new FormData(event.currentTarget);
    await submit(event, async () => {
      const response = await apiRequest<Message>(
        "/api/v1/auth/password-reset/request",
        {
          method: "POST",
          body: JSON.stringify({ email: data.get("email") }),
        },
      );
      setNotice(response?.message ?? "If eligible, a code will be sent.");
      setRequested(true);
    });
  }

  async function confirmReset(event: FormEvent<HTMLFormElement>) {
    const data = new FormData(event.currentTarget);
    await submit(event, async () => {
      const response = await apiRequest<Message>(
        "/api/v1/auth/password-reset/confirm",
        {
          method: "POST",
          body: JSON.stringify({
            email: data.get("email"),
            code: data.get("code"),
            new_password: data.get("password"),
          }),
        },
      );
      setNotice(response?.message ?? "Password updated. Sign in with your new password.");
      setCompleted(true);
    });
  }

  if (completed) {
    return (
      <div className="auth-form">
        <FormFeedback error={error} notice={notice} />
        <Link className="button form-button" href="/login">
          Continue to sign in
        </Link>
      </div>
    );
  }

  return (
    <form
      className="auth-form"
      onSubmit={requested ? confirmReset : requestCode}
    >
      <label>
        Email address
        <input name="email" type="email" autoComplete="email" required />
      </label>
      {requested && (
        <>
          <label>
            Six-digit reset code
            <input
              name="code"
              inputMode="numeric"
              pattern="[0-9]{6}"
              minLength={6}
              maxLength={6}
              autoComplete="one-time-code"
              required
            />
          </label>
          <label>
            New password
            <input
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              maxLength={128}
              pattern={PASSWORD_PATTERN}
              title={PASSWORD_TITLE}
              required
            />
          </label>
        </>
      )}
      <FormFeedback error={error} notice={notice} />
      <button className="button form-button" type="submit" disabled={busy}>
        {busy
          ? "Please wait…"
          : requested
            ? "Update password"
            : "Email me a reset code"}
      </button>
    </form>
  );
}

function FormFeedback({ error, notice }: { error?: string; notice?: string }) {
  if (!error && !notice) {
    return null;
  }
  return (
    <p
      className={error ? "form-feedback error" : "form-feedback success"}
      role={error ? "alert" : "status"}
    >
      {error || notice}
    </p>
  );
}

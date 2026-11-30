"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { apiRequest, ApiRequestError } from "@/lib/api";

type Account = {
  id: string;
  email: string;
  email_verified_at: string;
  terms_accepted_at: string;
  privacy_accepted_at: string;
  consent_version: string;
  created_at: string;
};

type AccountSession = {
  id: string;
  created_at: string;
  expires_at: string;
  user_agent: string | null;
  current: boolean;
};

export function AccountPanel() {
  const router = useRouter();
  const [account, setAccount] = useState<Account>();
  const [sessions, setSessions] = useState<AccountSession[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadAccount() {
    const user = await apiRequest<Account>("/api/v1/auth/me");
    if (!user) {
      throw new Error("The account response was empty.");
    }
    const activeSessions = await apiRequest<AccountSession[]>(
      "/api/v1/auth/sessions",
    );
    setAccount(user);
    setSessions(activeSessions ?? []);
  }

  useEffect(() => {
    let active = true;
    void apiRequest<Account>("/api/v1/auth/me")
      .then(async (user) => {
        if (!user) {
          throw new Error("The account response was empty.");
        }
        const activeSessions = await apiRequest<AccountSession[]>(
          "/api/v1/auth/sessions",
        );
        if (active) {
          setAccount(user);
          setSessions(activeSessions ?? []);
        }
      })
      .catch((reason: unknown) => {
        if (!active) {
          return;
        }
        if (reason instanceof ApiRequestError && reason.status === 401) {
          router.push("/login?next=%2Fsettings%2Faccount");
          return;
        }
        setError(
          reason instanceof Error ? reason.message : "Could not load account settings.",
        );
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function revokeSession(id: string, current: boolean) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/auth/sessions/${id}`, { method: "DELETE" });
      if (current) {
        router.push("/login");
        return;
      }
      await loadAccount();
      setNotice("Session signed out.");
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not revoke that session.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    setBusy(true);
    setError("");
    try {
      await apiRequest("/api/v1/auth/logout", { method: "POST" });
      router.push("/login");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not sign out.");
      setBusy(false);
    }
  }

  async function downloadDataExport() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const data = await apiRequest<Record<string, unknown>>(
        "/api/v1/auth/data-export",
      );
      if (!data) {
        throw new Error("The data export was empty.");
      }
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], {
          type: "application/json",
        }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = "referbridge-data-export.json";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice("Your account data export has been downloaded.");
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not export account data.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function deleteAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/api/v1/auth/me", {
        method: "DELETE",
        body: JSON.stringify({
          email: data.get("email"),
          password: data.get("password"),
        }),
      });
      router.push("/");
    } catch (reason) {
      setError(
        reason instanceof Error ? reason.message : "Could not delete the account.",
      );
      setBusy(false);
    }
  }

  if (!account) {
    return (
      <section className="account-card" aria-live="polite">
        {error ? <p className="form-feedback error">{error}</p> : <p>Loading account…</p>}
      </section>
    );
  }

  return (
    <div className="account-grid">
      <section className="account-card">
        <div className="account-card-heading">
          <div>
            <p className="eyebrow">Your account</p>
            <h2>{account.email}</h2>
          </div>
          <span className="verified-badge">Email verified</span>
        </div>
        <p className="account-meta">
          Account created {new Date(account.created_at).toLocaleDateString()}
        </p>
        <p className="account-meta">
          Privacy and terms accepted under {account.consent_version}.
        </p>
        <button
          className="secondary-button"
          type="button"
          disabled={busy}
          onClick={logout}
        >
          Sign out
        </button>
        <button
          className="secondary-button"
          type="button"
          disabled={busy}
          onClick={() => void downloadDataExport()}
        >
          Download my data
        </button>
        {error && <p className="form-feedback error" role="alert">{error}</p>}
        {notice && <p className="form-feedback success" role="status">{notice}</p>}
      </section>

      <section className="account-card">
        <p className="eyebrow">Security</p>
        <h2>Active sessions</h2>
        <p className="account-meta">
          Sign out of browsers you no longer use. Password resets end all sessions.
        </p>
        <ul className="session-list">
          {sessions.map((session) => (
            <li className="session-item" key={session.id}>
              <div>
                <strong>{session.current ? "This browser" : "Other session"}</strong>
                <span>{session.user_agent || "Browser details unavailable"}</span>
                <span>
                  Expires {new Date(session.expires_at).toLocaleDateString()}
                </span>
              </div>
              <button
                className="text-button"
                type="button"
                disabled={busy}
                onClick={() => void revokeSession(session.id, session.current)}
              >
                {session.current ? "Sign out" : "Revoke"}
              </button>
            </li>
          ))}
        </ul>
      </section>

      <section className="account-card danger-card">
        <p className="eyebrow">Account control</p>
        <h2>Delete your account</h2>
        <p className="account-meta">
          This permanently removes your account, sessions, and authentication codes.
        </p>
        <form className="auth-form" onSubmit={deleteAccount}>
          <label>
            Confirm email
            <input
              name="email"
              type="email"
              autoComplete="email"
              defaultValue={account.email}
              required
            />
          </label>
          <label>
            Confirm password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          {error && <p className="form-feedback error" role="alert">{error}</p>}
          {notice && <p className="form-feedback success" role="status">{notice}</p>}
          <button className="danger-button" type="submit" disabled={busy}>
            Permanently delete account
          </button>
        </form>
      </section>
      <p className="account-footnote">
        Need help? <Link href="/privacy">Review the privacy notice</Link>.
      </p>
    </div>
  );
}

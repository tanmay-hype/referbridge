"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";

import { apiRequest, ApiRequestError } from "@/lib/api";

type ReferrerCard = {
  alias: string;
  job_title: string;
  company_name: string;
};

type CandidateProfile = {
  target_roles: string[];
  discovery_consent_at: string | null;
};

type Onboarding = {
  candidate: CandidateProfile | null;
};

type DiscoveryPage = {
  items: ReferrerCard[];
  next_cursor: string | null;
};

type Referral = {
  id: string;
  state: "pending" | "accepted" | "declined" | "withdrawn";
  target_role: string;
  job_url: string | null;
  message: string;
  created_at: string;
  referrer: ReferrerCard;
  can_withdraw: boolean;
  can_share_identity: boolean;
  identity_reveal_consented_at: string | null;
};

function messageFrom(reason: unknown): string {
  return reason instanceof Error ? reason.message : "The request failed.";
}

export default function CandidatePage() {
  const router = useRouter();
  const [results, setResults] = useState<ReferrerCard[]>([]);
  const [requests, setRequests] = useState<Referral[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [targetRoles, setTargetRoles] = useState<string[]>([]);
  const [selected, setSelected] = useState<ReferrerCard>();
  const [company, setCompany] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [targetRole, setTargetRole] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);

  const loadRequests = useCallback(async () => {
    const data = await apiRequest<Referral[]>("/api/v1/referrals");
    setRequests(data ?? []);
  }, []);

  const search = useCallback(
    async (cursor?: string, append = false) => {
      setError("");
      const params = new URLSearchParams({ limit: "20" });
      if (company.trim()) params.set("company", company.trim());
      if (jobTitle.trim()) params.set("job_title", jobTitle.trim());
      if (cursor) params.set("cursor", cursor);
      const data = await apiRequest<DiscoveryPage>(
        `/api/v1/discovery/referrers?${params.toString()}`,
      );
      if (!data) {
        throw new Error("The discovery response was empty.");
      }
      setResults((current) => (append ? [...current, ...data.items] : data.items));
      setNextCursor(data.next_cursor);
    },
    [company, jobTitle],
  );

  useEffect(() => {
    let active = true;
    void Promise.all([
      apiRequest<Onboarding>("/api/v1/onboarding"),
      apiRequest<Referral[]>("/api/v1/referrals"),
    ])
      .then(async ([onboarding, referralData]) => {
        if (!active) return;
        if (!onboarding?.candidate) {
          setError("Create a candidate profile before exploring referrers.");
          setLoading(false);
          return;
        }
        setTargetRoles(onboarding.candidate.target_roles);
        setTargetRole(onboarding.candidate.target_roles[0] ?? "");
        setRequests(referralData ?? []);
        const discovery = await apiRequest<DiscoveryPage>(
          "/api/v1/discovery/referrers?limit=20",
        );
        if (!discovery) {
          throw new Error("The discovery response was empty.");
        }
        setResults(discovery.items);
        setNextCursor(discovery.next_cursor);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiRequestError && reason.status === 401) {
          router.push("/login?next=%2Fcandidate");
          return;
        }
        setError(messageFrom(reason));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function submitRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/api/v1/referrals", {
        method: "POST",
        body: JSON.stringify({
          referrer_alias: selected.alias,
          target_role: targetRole,
          job_url: jobUrl || null,
          message: note,
        }),
      });
      setSelected(undefined);
      setJobUrl("");
      setNote("");
      setNotice("Referral request sent. Your name and email remain private.");
      await loadRequests();
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function updateRequest(
    id: string,
    action: "withdraw" | "identity-consent",
  ) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/referrals/${id}/${action}`, {
        method: "POST",
        ...(action === "identity-consent"
          ? { body: JSON.stringify({ consent: true }) }
          : {}),
      });
      await loadRequests();
      setNotice(
        action === "withdraw"
          ? "Request withdrawn."
          : "Your name and email were shared with this referrer.",
      );
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function runSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setLoading(true);
    try {
      await search();
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="account-page">
      <div className="account-page-heading">
        <p className="eyebrow">Candidate</p>
        <h1 className="account-page-title">Explore verified referrers</h1>
        <p className="account-meta">
          Your name and email are hidden. Share no identifying details in a
          request note.
        </p>
      </div>
      {error && <p className="form-feedback error" role="alert">{error}</p>}
      {notice && <p className="form-feedback success" role="status">{notice}</p>}

      <section className="account-card">
        <form className="discovery-filters" onSubmit={runSearch}>
          <label>
            Company
            <input
              value={company}
              maxLength={160}
              onChange={(event) => setCompany(event.target.value)}
            />
          </label>
          <label>
            Job title
            <input
              value={jobTitle}
              maxLength={120}
              onChange={(event) => setJobTitle(event.target.value)}
            />
          </label>
          <button className="button form-button" type="submit" disabled={busy}>
            Search
          </button>
        </form>
      </section>

      {selected && (
        <section className="account-card">
          <div className="account-card-heading">
            <div>
              <p className="eyebrow">New request</p>
              <h2>{selected.job_title} at {selected.company_name}</h2>
            </div>
            <button
              className="text-button"
              type="button"
              onClick={() => setSelected(undefined)}
            >
              Cancel
            </button>
          </div>
          <form className="auth-form" onSubmit={submitRequest}>
            <label>
              Target role
              {targetRoles.length ? (
                <select
                  required
                  value={targetRole}
                  onChange={(event) => setTargetRole(event.target.value)}
                >
                  {targetRoles.map((role) => (
                    <option key={role} value={role}>{role}</option>
                  ))}
                </select>
              ) : (
                <input
                  required
                  minLength={2}
                  maxLength={120}
                  value={targetRole}
                  onChange={(event) => setTargetRole(event.target.value)}
                />
              )}
            </label>
            <label>
              Job posting URL (optional)
              <input
                type="url"
                placeholder="https://"
                value={jobUrl}
                onChange={(event) => setJobUrl(event.target.value)}
              />
            </label>
            <label>
              Note to the referrer
              <textarea
                required
                minLength={20}
                maxLength={1200}
                rows={4}
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
              <span className="field-hint">
                The referrer sees this note. Do not include your name, email,
                phone, or links to personal profiles.
              </span>
            </label>
            <button className="button form-button" type="submit" disabled={busy}>
              Send referral request
            </button>
          </form>
        </section>
      )}

      <section className="account-card">
        <p className="eyebrow">Discovery</p>
        <h2>Verified referrers</h2>
        {loading && <p className="account-meta">Loading…</p>}
        {!loading && results.length === 0 && (
          <p className="account-meta">No eligible referrers match this search.</p>
        )}
        <ul className="workflow-list">
          {results.map((referrer) => (
            <li className="workflow-card" key={referrer.alias}>
              <div>
                <span className="eyebrow">{referrer.alias}</span>
                <h3>{referrer.job_title}</h3>
                <p className="account-meta">{referrer.company_name}</p>
              </div>
              <button
                className="secondary-button"
                type="button"
                disabled={busy}
                onClick={() => {
                  setSelected(referrer);
                  setError("");
                  setNotice("");
                }}
              >
                Request referral
              </button>
            </li>
          ))}
        </ul>
        {nextCursor && (
          <button
            className="secondary-button"
            type="button"
            disabled={loading}
            onClick={() => {
              setLoading(true);
              void search(nextCursor, true)
                .catch((reason: unknown) => setError(messageFrom(reason)))
                .finally(() => setLoading(false));
            }}
          >
            Load more
          </button>
        )}
      </section>

      <section className="account-card">
        <p className="eyebrow">Your activity</p>
        <h2>Referral requests</h2>
        {requests.length === 0 && (
          <p className="account-meta">Your requests and decisions will appear here.</p>
        )}
        <ul className="workflow-list">
          {requests.map((referral) => (
            <li className="workflow-card" key={referral.id}>
              <div className="workflow-content">
                <span className={`state-badge state-${referral.state}`}>
                  {referral.state}
                </span>
                <h3>{referral.target_role}</h3>
                <p className="account-meta">
                  {referral.referrer.job_title} at {referral.referrer.company_name}
                </p>
                {referral.can_withdraw && (
                  <button
                    className="text-button"
                    type="button"
                    disabled={busy}
                    onClick={() => void updateRequest(referral.id, "withdraw")}
                  >
                    Withdraw request
                  </button>
                )}
                {referral.can_share_identity && (
                  <button
                    className="secondary-button"
                    type="button"
                    disabled={busy}
                    onClick={() => {
                      if (
                        window.confirm(
                          "Share your name and account email with this referrer? Information already seen cannot be recalled.",
                        )
                      ) {
                        void updateRequest(referral.id, "identity-consent");
                      }
                    }}
                  >
                    Share my identity
                  </button>
                )}
                {referral.identity_reveal_consented_at && (
                  <p className="account-meta">
                    Your identity was shared for this request.
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}

"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { apiRequest, ApiRequestError } from "@/lib/api";

type InboxItem = {
  id: string;
  state: "pending" | "accepted" | "declined" | "withdrawn";
  target_role: string;
  job_url: string | null;
  message: string;
  created_at: string;
  candidate: {
    alias: string;
    headline: string;
    location: string | null;
    years_experience: number | null;
    target_roles: string[];
    skills: string[];
  };
  candidate_name: string | null;
  candidate_email: string | null;
  can_decide: boolean;
};

function messageFrom(reason: unknown): string {
  return reason instanceof Error ? reason.message : "The request failed.";
}

export default function ReferrerPage() {
  const router = useRouter();
  const [items, setItems] = useState<InboxItem[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState("");
  const [loading, setLoading] = useState(true);

  const loadInbox = useCallback(async () => {
    const data = await apiRequest<InboxItem[]>("/api/v1/referrals/inbox");
    setItems(data ?? []);
  }, []);

  useEffect(() => {
    let active = true;
    void apiRequest<InboxItem[]>("/api/v1/referrals/inbox")
      .then((data) => {
        if (active) setItems(data ?? []);
      })
      .catch((reason: unknown) => {
        if (!active) return;
        if (reason instanceof ApiRequestError && reason.status === 401) {
          router.push("/login?next=%2Freferrer");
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
  }, [loadInbox, router]);

  async function decide(id: string, decision: "accept" | "decline") {
    setBusyId(id);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/referrals/${id}/decision`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      await loadInbox();
      setNotice(
        decision === "accept" ? "Request accepted." : "Request declined.",
      );
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusyId("");
    }
  }

  return (
    <main className="account-page">
      <div className="account-page-heading">
        <p className="eyebrow">Referrer</p>
        <h1 className="account-page-title">Referral inbox</h1>
        <p className="account-meta">
          Candidate identity stays hidden unless they explicitly share it for an
          accepted request.
        </p>
      </div>
      {error && <p className="form-feedback error" role="alert">{error}</p>}
      {notice && <p className="form-feedback success" role="status">{notice}</p>}
      <section className="account-card">
        <p className="eyebrow">Requests</p>
        <h2>Review candidate requests</h2>
        {loading && <p className="account-meta">Loading inbox…</p>}
        {!loading && items.length === 0 && (
          <p className="account-meta">
            No requests yet. Complete and verify your profile in onboarding.
          </p>
        )}
        <ul className="workflow-list">
          {items.map((item) => (
            <li className="workflow-card" key={item.id}>
              <div className="workflow-content">
                <span className={`state-badge state-${item.state}`}>
                  {item.state}
                </span>
                <h3>{item.target_role}</h3>
                <p className="account-meta">
                  Candidate {item.candidate.alias} · {item.candidate.headline}
                </p>
                <p className="account-meta">
                  {item.candidate.location ?? "Location not provided"}
                  {item.candidate.years_experience !== null
                    ? ` · ${item.candidate.years_experience} years’ experience`
                    : ""}
                </p>
                <p className="account-meta">
                  Roles: {item.candidate.target_roles.join(", ") || "Not specified"}
                </p>
                <p className="account-meta">
                  Skills: {item.candidate.skills.join(", ") || "Not specified"}
                </p>
                <p className="workflow-message">{item.message}</p>
                {item.job_url && (
                  <a
                    className="text-link"
                    href={item.job_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    View job posting
                  </a>
                )}
                {item.candidate_name && item.candidate_email && (
                  <p className="identity-revealed">
                    Identity shared: {item.candidate_name} · {item.candidate_email}
                  </p>
                )}
              </div>
              {item.can_decide && (
                <div className="decision-actions">
                  <button
                    className="secondary-button"
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => void decide(item.id, "accept")}
                  >
                    Accept
                  </button>
                  <button
                    className="text-button"
                    type="button"
                    disabled={busyId === item.id}
                    onClick={() => void decide(item.id, "decline")}
                  >
                    Decline
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}

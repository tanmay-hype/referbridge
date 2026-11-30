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

type Resume = {
  id: string;
  file_name: string;
  file_size: number;
  created_at: string;
  updated_at: string;
};

type ResumeDownload = {
  url: string;
  expires_in: number;
};

type IntegrationProvider = "github" | "leetcode" | "hackerrank" | "hackerearth";

type ProfileIntegration = {
  provider: IntegrationProvider;
  username: string;
  profile_url: string;
  public_repositories: number | null;
  followers: number | null;
  ranking: number | null;
  solved_count: number | null;
  synced_at: string;
};

const MAX_RESUME_BYTES = 6 * 1024 * 1024;

const integrationProviders: Record<IntegrationProvider, string> = {
  github: "GitHub",
  leetcode: "LeetCode",
  hackerrank: "HackerRank",
  hackerearth: "HackerEarth",
};

function isIntegrationProvider(value: string): value is IntegrationProvider {
  return Object.hasOwn(integrationProviders, value);
}

function messageFrom(reason: unknown): string {
  return reason instanceof Error ? reason.message : "The request failed.";
}

export default function CandidatePage() {
  const router = useRouter();
  const [results, setResults] = useState<ReferrerCard[]>([]);
  const [requests, setRequests] = useState<Referral[]>([]);
  const [resume, setResume] = useState<Resume | null>(null);
  const [resumeDownloadUrl, setResumeDownloadUrl] = useState("");
  const [integrations, setIntegrations] = useState<ProfileIntegration[]>([]);
  const [integrationProvider, setIntegrationProvider] =
    useState<IntegrationProvider>("github");
  const [integrationUsername, setIntegrationUsername] = useState("");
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

  const loadResume = useCallback(async () => {
    try {
      const data = await apiRequest<Resume>("/api/v1/files/resume");
      setResume(data ?? null);
    } catch (reason) {
      if (reason instanceof ApiRequestError && reason.status === 404) {
        setResume(null);
        return;
      }
      throw reason;
    }
  }, []);

  const loadIntegrations = useCallback(async () => {
    const data = await apiRequest<ProfileIntegration[]>(
      "/api/v1/candidate/integrations",
    );
    setIntegrations(data ?? []);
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
        await Promise.all([loadResume(), loadIntegrations()]);
        if (!active) return;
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
  }, [loadIntegrations, loadResume, router]);

  async function uploadResume(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const file = data.get("file");
    if (!(file instanceof File)) {
      setError("Choose a PDF resume to upload.");
      return;
    }
    if (file.size > MAX_RESUME_BYTES) {
      setError("Resume exceeds the 6 MiB upload limit.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await apiRequest<Resume>("/api/v1/files/resume", {
        method: "POST",
        body: data,
      });
      setResume(saved ?? null);
      setResumeDownloadUrl("");
      setNotice("Your resume was scanned, sanitized, and stored privately.");
      form.reset();
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function createResumeDownloadUrl() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await apiRequest<ResumeDownload>(
        "/api/v1/files/resume/download-url",
      );
      setResumeDownloadUrl(result?.url ?? "");
      setNotice("Private download link created. It expires in five minutes.");
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function removeResume() {
    if (!window.confirm("Permanently remove your resume?")) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/api/v1/files/resume", { method: "DELETE" });
      setResume(null);
      setResumeDownloadUrl("");
      setNotice("Your resume was removed.");
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function connectIntegration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const saved = await apiRequest<ProfileIntegration>(
        `/api/v1/candidate/integrations/${integrationProvider}`,
        {
          method: "PUT",
          body: JSON.stringify({ username: integrationUsername }),
        },
      );
      if (!saved) throw new Error("The integration response was empty.");
      setIntegrations((current) => [
        ...current.filter((item) => item.provider !== saved.provider),
        saved,
      ]);
      setIntegrationUsername("");
      setNotice(`${integrationProviders[saved.provider]} public profile saved.`);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

  async function removeIntegration(provider: IntegrationProvider) {
    if (!window.confirm(`Remove your ${integrationProviders[provider]} profile?`)) {
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/candidate/integrations/${provider}`, {
        method: "DELETE",
      });
      setIntegrations((current) =>
        current.filter((item) => item.provider !== provider),
      );
      setNotice(`${integrationProviders[provider]} profile removed.`);
    } catch (reason) {
      setError(messageFrom(reason));
    } finally {
      setBusy(false);
    }
  }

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
        <p className="eyebrow">Private document</p>
        <h2>Your resume</h2>
        <p className="account-meta">
          Only you can access this file. It is malware-scanned and flattened
          into an image-only PDF before storage, so its text will not be
          searchable or selectable.
        </p>
        {resume ? (
          <div className="workflow-content">
            <p className="account-meta">
              {resume.file_name} · {(resume.file_size / 1024).toFixed(0)} KB
            </p>
            <div className="workflow-actions">
              <button
                className="secondary-button"
                type="button"
                disabled={busy}
                onClick={() => void createResumeDownloadUrl()}
              >
                Create private download link
              </button>
              {resumeDownloadUrl && (
                <a
                  className="secondary-button"
                  href={resumeDownloadUrl}
                  rel="noreferrer"
                  target="_blank"
                >
                  Download sanitized resume
                </a>
              )}
              <button
                className="text-button"
                type="button"
                disabled={busy}
                onClick={() => void removeResume()}
              >
                Remove resume
              </button>
            </div>
          </div>
        ) : (
          <p className="account-meta">No resume uploaded.</p>
        )}
        <form className="auth-form" onSubmit={uploadResume}>
          <label>
            Upload or replace resume (PDF, max 6 MiB)
            <input
              accept="application/pdf,.pdf"
              name="file"
              required
              type="file"
            />
          </label>
          <button className="button form-button" type="submit" disabled={busy}>
            {resume ? "Replace resume" : "Upload resume"}
          </button>
        </form>
      </section>

      <section className="account-card">
        <p className="eyebrow">Optional connections</p>
        <h2>Public coding profiles</h2>
        <p className="account-meta">
          We check that a public profile can be reached and save only its
          username and a small public summary. This does not verify ownership or
          share the profile with referrers.
        </p>
        <form className="auth-form" onSubmit={connectIntegration}>
          <label>
            Platform
            <select
              value={integrationProvider}
              onChange={(event) => {
                if (isIntegrationProvider(event.target.value)) {
                  setIntegrationProvider(event.target.value);
                }
              }}
            >
              {Object.entries(integrationProviders).map(([provider, label]) => (
                <option key={provider} value={provider}>{label}</option>
              ))}
            </select>
          </label>
          <label>
            Username
            <input
              required
              minLength={1}
              maxLength={40}
              autoComplete="off"
              value={integrationUsername}
              onChange={(event) => setIntegrationUsername(event.target.value)}
            />
          </label>
          <button className="button form-button" type="submit" disabled={busy}>
            Save public profile
          </button>
        </form>
        {integrations.length === 0 ? (
          <p className="account-meta">No public profiles connected.</p>
        ) : (
          <ul className="workflow-list">
            {integrations.map((integration) => (
              <li className="workflow-card" key={integration.provider}>
                <div>
                  <a
                    href={integration.profile_url}
                    rel="noreferrer"
                    target="_blank"
                  >
                    {integrationProviders[integration.provider]} ·{" "}
                    {integration.username}
                  </a>
                  <p className="account-meta">
                    {integration.public_repositories !== null &&
                      `${integration.public_repositories} public repositories`}
                    {integration.followers !== null &&
                      ` · ${integration.followers} followers`}
                    {integration.ranking !== null &&
                      ` · rank ${integration.ranking}`}
                    {integration.solved_count !== null &&
                      ` · ${integration.solved_count} solved`}
                  </p>
                </div>
                <button
                  className="text-button"
                  type="button"
                  disabled={busy}
                  onClick={() => void removeIntegration(integration.provider)}
                >
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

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

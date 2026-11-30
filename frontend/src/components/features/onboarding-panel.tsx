"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";

import { apiRequest, ApiRequestError } from "@/lib/api";

type CandidateProfile = {
  id: string;
  full_name: string;
  headline: string;
  location: string | null;
  years_experience: number | null;
  target_roles: string[];
  skills: string[];
  discovery_consent_at: string | null;
  identity_reveal_consent_at: string | null;
  completeness: number;
};

type ReferrerProfile = {
  id: string;
  full_name: string;
  job_title: string;
  company_name: string;
  company_domain: string;
  work_email: string;
  work_email_verified_at: string | null;
  company_domain_verified: boolean;
  paused: boolean;
  monthly_request_quota: number;
  can_accept_requests: boolean;
};

type Onboarding = {
  signup_role: Role;
  candidate: CandidateProfile | null;
  referrer: ReferrerProfile | null;
};

type Role = "candidate" | "referrer";

function splitList(value: string): string[] {
  return [...new Set(value.split(",").map((item) => item.trim()).filter(Boolean))];
}

function errorMessage(reason: unknown, fallback: string): string {
  return reason instanceof Error ? reason.message : fallback;
}

export function OnboardingPanel() {
  const router = useRouter();
  const [role, setRole] = useState<Role>("candidate");
  const [candidate, setCandidate] = useState<CandidateProfile | null>(null);
  const [referrer, setReferrer] = useState<ReferrerProfile | null>(null);
  const [candidateName, setCandidateName] = useState("");
  const [headline, setHeadline] = useState("");
  const [location, setLocation] = useState("");
  const [yearsExperience, setYearsExperience] = useState("");
  const [targetRoles, setTargetRoles] = useState("");
  const [skills, setSkills] = useState("");
  const [discoveryConsent, setDiscoveryConsent] = useState(false);
  const [identityConsent, setIdentityConsent] = useState(false);
  const [referrerName, setReferrerName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [workEmail, setWorkEmail] = useState("");
  const [paused, setPaused] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    let active = true;
    void apiRequest<Onboarding>("/api/v1/onboarding")
      .then((data) => {
        if (!data || !active) {
          return;
        }
        setRole(data.referrer ? "referrer" : data.signup_role);
        setCandidate(data.candidate);
        setReferrer(data.referrer);
        if (data.candidate) {
          setCandidateName(data.candidate.full_name);
          setHeadline(data.candidate.headline);
          setLocation(data.candidate.location ?? "");
          setYearsExperience(
            data.candidate.years_experience?.toString() ?? "",
          );
          setTargetRoles(data.candidate.target_roles.join(", "));
          setSkills(data.candidate.skills.join(", "));
          setDiscoveryConsent(Boolean(data.candidate.discovery_consent_at));
          setIdentityConsent(Boolean(data.candidate.identity_reveal_consent_at));
        }
        if (data.referrer) {
          setReferrerName(data.referrer.full_name);
          setJobTitle(data.referrer.job_title);
          setCompanyName(data.referrer.company_name);
          setWorkEmail(data.referrer.work_email);
          setPaused(data.referrer.paused);
        }
        setLoaded(true);
      })
      .catch((reason: unknown) => {
        if (!active) {
          return;
        }
        if (reason instanceof ApiRequestError && reason.status === 401) {
          router.push("/login?next=%2Fonboarding");
          return;
        }
        setError(errorMessage(reason, "Could not load onboarding."));
        setLoaded(true);
      });
    return () => {
      active = false;
    };
  }, [router]);

  async function saveCandidate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const profile = await apiRequest<CandidateProfile>(
        "/api/v1/onboarding/candidate",
        {
          method: "PUT",
          body: JSON.stringify({
            full_name: candidateName,
            headline,
            location: location || null,
            years_experience: yearsExperience ? Number(yearsExperience) : null,
            target_roles: splitList(targetRoles),
            skills: splitList(skills),
            discovery_consent: discoveryConsent,
            identity_reveal_consent: identityConsent,
          }),
        },
      );
      if (!profile) {
        throw new Error("The candidate profile response was empty.");
      }
      setCandidate(profile);
      setNotice("Candidate profile saved.");
    } catch (reason) {
      setError(errorMessage(reason, "Could not save your candidate profile."));
    } finally {
      setBusy(false);
    }
  }

  async function saveReferrer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const profile = await apiRequest<ReferrerProfile>(
        "/api/v1/onboarding/referrer",
        {
          method: "PUT",
          body: JSON.stringify({
            full_name: referrerName,
            job_title: jobTitle,
            company_name: companyName,
            work_email: workEmail,
            paused,
          }),
        },
      );
      if (!profile) {
        throw new Error("The referrer profile response was empty.");
      }
      setReferrer(profile);
      setNotice("Referrer profile saved.");
    } catch (reason) {
      setError(errorMessage(reason, "Could not save your referrer profile."));
    } finally {
      setBusy(false);
    }
  }

  async function requestWorkCode() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await apiRequest("/api/v1/onboarding/referrer/work-email/request", {
        method: "POST",
      });
      setNotice(`If eligible, a verification code was sent to ${workEmail}.`);
    } catch (reason) {
      setError(errorMessage(reason, "Could not request an email code."));
    } finally {
      setBusy(false);
    }
  }

  async function confirmWorkEmail(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const profile = await apiRequest<ReferrerProfile>(
        "/api/v1/onboarding/referrer/work-email/confirm",
        {
          method: "POST",
          body: JSON.stringify({ work_email: workEmail, code }),
        },
      );
      if (!profile) {
        throw new Error("The verification response was empty.");
      }
      setReferrer(profile);
      setCode("");
      setNotice("Work email verified.");
    } catch (reason) {
      setError(errorMessage(reason, "Could not verify the work email."));
    } finally {
      setBusy(false);
    }
  }

  if (!loaded) {
    return (
      <section className="account-card" aria-live="polite">
        {error ? <p className="form-feedback error">{error}</p> : <p>Loading profile…</p>}
      </section>
    );
  }

  return (
    <div className="account-grid">
      <section className="account-card">
        <p className="eyebrow">Choose a profile</p>
        <div className="onboarding-tabs" role="group" aria-label="Profile type">
          <button
            type="button"
            aria-pressed={role === "candidate"}
            className={role === "candidate" ? "onboarding-tab selected" : "onboarding-tab"}
            onClick={() => {
              setRole("candidate");
              setError("");
              setNotice("");
            }}
          >
            Candidate
          </button>
          <button
            type="button"
            aria-pressed={role === "referrer"}
            className={role === "referrer" ? "onboarding-tab selected" : "onboarding-tab"}
            onClick={() => {
              setRole("referrer");
              setError("");
              setNotice("");
            }}
          >
            Referrer
          </button>
        </div>
      </section>

      {role === "candidate" ? (
        <section className="account-card">
          <div className="account-card-heading">
            <div>
              <p className="eyebrow">Candidate profile</p>
              <h2>Tell us what you’re looking for</h2>
            </div>
            {candidate && (
              <span className="verified-badge">
                {candidate.completeness}% complete
              </span>
            )}
          </div>
          <p className="account-meta">
            Your identity stays private during discovery. Consent for any later
            identity sharing is separate.
          </p>
          <form className="auth-form" onSubmit={saveCandidate}>
            <label>
              Name
              <input
                autoComplete="name"
                required
                maxLength={120}
                value={candidateName}
                onChange={(event) => setCandidateName(event.target.value)}
              />
            </label>
            <label>
              Professional headline
              <input
                required
                maxLength={180}
                value={headline}
                onChange={(event) => setHeadline(event.target.value)}
              />
            </label>
            <label>
              Location
              <input
                maxLength={120}
                value={location}
                onChange={(event) => setLocation(event.target.value)}
              />
            </label>
            <label>
              Years of experience
              <input
                type="number"
                min={0}
                max={70}
                value={yearsExperience}
                onChange={(event) => setYearsExperience(event.target.value)}
              />
            </label>
            <label>
              Roles you’re targeting
              <input
                value={targetRoles}
                onChange={(event) => setTargetRoles(event.target.value)}
                aria-describedby="roles-hint"
              />
              <span className="field-hint" id="roles-hint">
                Separate up to five roles with commas.
              </span>
            </label>
            <label>
              Skills
              <input
                value={skills}
                onChange={(event) => setSkills(event.target.value)}
                aria-describedby="skills-hint"
              />
              <span className="field-hint" id="skills-hint">
                Separate up to twelve skills with commas.
              </span>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={discoveryConsent}
                onChange={(event) => setDiscoveryConsent(event.target.checked)}
              />
              <span>Allow my privacy-protected profile to appear in discovery.</span>
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={identityConsent}
                onChange={(event) => setIdentityConsent(event.target.checked)}
              />
              <span>
                I consent to identity sharing at a later, explicitly confirmed
                referral step.
              </span>
            </label>
            {error && <p className="form-feedback error" role="alert">{error}</p>}
            {notice && <p className="form-feedback success" role="status">{notice}</p>}
            <button className="button form-button" type="submit" disabled={busy}>
              Save candidate profile
            </button>
          </form>
        </section>
      ) : (
        <section className="account-card">
          <div className="account-card-heading">
            <div>
              <p className="eyebrow">Referrer profile</p>
              <h2>Verify your work email</h2>
            </div>
            {referrer?.can_accept_requests && (
              <span className="verified-badge">Work email verified</span>
            )}
          </div>
          <p className="account-meta">
            We verify access to the work-email domain. This confirms domain
            control, not employment independently. Your work email is not shown
            in candidate discovery.
          </p>
          <form className="auth-form" onSubmit={saveReferrer}>
            <label>
              Name
              <input
                autoComplete="name"
                required
                maxLength={120}
                value={referrerName}
                onChange={(event) => setReferrerName(event.target.value)}
              />
            </label>
            <label>
              Job title
              <input
                required
                maxLength={120}
                value={jobTitle}
                onChange={(event) => setJobTitle(event.target.value)}
              />
            </label>
            <label>
              Company name
              <input
                required
                minLength={2}
                maxLength={160}
                value={companyName}
                onChange={(event) => setCompanyName(event.target.value)}
              />
            </label>
            <label>
              Work email
              <input
                type="email"
                autoComplete="email"
                required
                value={workEmail}
                onChange={(event) => setWorkEmail(event.target.value)}
              />
            </label>
            <label className="check-row">
              <input
                type="checkbox"
                checked={paused}
                onChange={(event) => setPaused(event.target.checked)}
              />
              <span>Pause my profile and stop receiving new requests.</span>
            </label>
            {referrer && (
              <p className="account-meta">
                Monthly request limit: {referrer.monthly_request_quota}.{" "}
                {referrer.can_accept_requests
                  ? "Your profile can receive requests."
                  : "Your profile cannot receive requests until verification is complete and pause mode is off."}
              </p>
            )}
            {error && <p className="form-feedback error" role="alert">{error}</p>}
            {notice && <p className="form-feedback success" role="status">{notice}</p>}
            <button className="button form-button" type="submit" disabled={busy}>
              Save referrer profile
            </button>
          </form>
          {referrer && !referrer.work_email_verified_at && (
            <div className="verification-actions">
              <button
                className="secondary-button"
                type="button"
                disabled={busy}
                onClick={() => void requestWorkCode()}
              >
                Send work-email code
              </button>
              <form className="auth-form" onSubmit={confirmWorkEmail}>
                <label>
                  Six-digit code
                  <input
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    pattern="[0-9]{6}"
                    maxLength={6}
                    required
                    value={code}
                    onChange={(event) => setCode(event.target.value)}
                  />
                </label>
                <button className="secondary-button" type="submit" disabled={busy}>
                  Verify work email
                </button>
              </form>
            </div>
          )}
        </section>
      )}
    </div>
  );
}

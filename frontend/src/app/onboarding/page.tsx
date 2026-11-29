import { OnboardingPanel } from "@/components/features/onboarding-panel";

export default function OnboardingPage() {
  return (
    <main className="account-page">
      <div className="account-page-heading">
        <p className="eyebrow">Get started</p>
        <h1 className="account-page-title">Your ReferBridge profile</h1>
      </div>
      <OnboardingPanel />
    </main>
  );
}

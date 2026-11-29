import { AccountPanel } from "@/components/features/account-panel";

export default function AccountSettingsPage() {
  return (
    <main className="account-page">
      <div className="account-page-heading">
        <p className="eyebrow">Settings</p>
        <h1 className="account-page-title">Account and privacy</h1>
      </div>
      <AccountPanel />
    </main>
  );
}

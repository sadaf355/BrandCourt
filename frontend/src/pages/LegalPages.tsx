import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

function LegalFrame({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="legal-page">
      <Link to="/" className="legal-page__back">← BrandCourt</Link>
      <h1>{title}</h1>
      <p className="legal-page__notice" role="note">
        Starter text written by the project team. It is not legal advice. Have a qualified lawyer review and adapt it
        before you rely on it with real customers.
      </p>
      {children}
    </main>
  )
}

export function PrivacyPage() {
  return (
    <LegalFrame title="Privacy notice">
      <h2>What BrandCourt stores</h2>
      <p>Your account (name, work email, role), the brand guidelines, rules and approved facts you add, the content you submit for review, the findings and decisions, and an audit log of who did what.</p>
      <h2>What leaves the server</h2>
      <p>Personal data and secret terms are masked before any language-model or embedding call. If masking fails, no call is made. Optional email (invitations, password resets, fact-expiry alerts) is sent through the provider the operator configures. Webhooks send review events to the addresses an admin registers.</p>
      <h2>Your choices</h2>
      <p>A workspace admin can export all workspace data as JSON, deactivate members, revoke API keys and webhooks. To delete a workspace or a person's data, contact the operator of this deployment.</p>
      <h2>Retention</h2>
      <p>Data is kept while the workspace exists. The audit log is append-only by design. The operator should set and publish a retention period.</p>
      <h2>Contact</h2>
      <p>Add the operator's contact and grievance-officer details here before launch.</p>
    </LegalFrame>
  )
}

export function TermsPage() {
  return (
    <LegalFrame title="Terms of use">
      <h2>What the service does</h2>
      <p>BrandCourt checks content against rules and approved facts you provide and shows its evidence. A person always makes the final decision. Findings are decision support, not legal, regulatory or professional advice.</p>
      <h2>Your responsibilities</h2>
      <p>You are responsible for the guidelines, facts and content you upload, for keeping your credentials and API keys secret, and for what you publish.</p>
      <h2>Accuracy</h2>
      <p>The checks can miss problems and can flag content that is fine. The built-in India rules pack is starter guidance only.</p>
      <h2>Demo workspace</h2>
      <p>The demo workspace is shared and public. Do not enter real data in it.</p>
      <h2>Changes and contact</h2>
      <p>The operator may update these terms. Add the operator's name, address and contact details here before launch.</p>
    </LegalFrame>
  )
}

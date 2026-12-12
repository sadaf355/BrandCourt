import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ShieldCheck } from 'lucide-react'
import { setToken } from '../lib/api'
import { teamApi, type InvitationPreview, type SignedInResult } from '../lib/teamApi'

function AuthCard({ title, intro, children }: { title: string; intro?: string; children: ReactNode }) {
  return (
    <div className="auth-card-page">
      <div className="auth-card">
        <Link to="/" className="auth-card__brand" aria-label="BrandCourt home">
          <span className="brand-mark"><ShieldCheck size={20} /></span>
          <b>BrandCourt<span className="brand-period">.</span></b>
        </Link>
        <h1>{title}</h1>
        {intro && <p className="muted-copy">{intro}</p>}
        {children}
      </div>
    </div>
  )
}

function errorText(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback
}

export function AcceptInvitePage({ onSignedIn }: { onSignedIn: (user: SignedInResult['user']) => void }) {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const navigate = useNavigate()
  const [preview, setPreview] = useState<InvitationPreview | null>(null)
  const [loading, setLoading] = useState(Boolean(token))
  const [error, setError] = useState(token ? '' : 'This invitation link is missing its token.')
  const [fullName, setFullName] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!token) return
    let alive = true
    teamApi
      .previewInvitation(token)
      .then((data) => { if (alive) setPreview(data) })
      .catch((err) => { if (alive) setError(errorText(err, 'This invitation is invalid, expired or already used.')) })
      .finally(() => { if (alive) setLoading(false) })
    return () => { alive = false }
  }, [token])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await teamApi.acceptInvitation(token, fullName, password)
      setToken(result.access_token)
      onSignedIn(result.user)
      navigate('/app/dashboard', { replace: true })
    } catch (err) {
      setError(errorText(err, 'Could not accept the invitation.'))
    } finally {
      setBusy(false)
    }
  }

  if (loading) return <AuthCard title="Checking your invitation…"><div role="status" className="skeleton skeleton--block" /></AuthCard>
  if (!preview) {
    return (
      <AuthCard title="Invitation not available">
        <div role="alert" className="form-error">{error || 'This invitation is invalid, expired or already used.'}</div>
        <p className="auth-card__foot">Ask your workspace owner to send a new invitation, or <Link to="/login">sign in</Link>.</p>
      </AuthCard>
    )
  }
  return (
    <AuthCard title={`Join ${preview.workspace_name}`} intro={`You were invited as ${preview.role}. Choose how you appear and set a password.`}>
      <form onSubmit={submit} className="auth-card__form">
        <label className="field-label">Email<input value={preview.email} readOnly aria-readonly="true" /></label>
        <label className="field-label">Your full name<input required minLength={2} maxLength={160} value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" /></label>
        <label className="field-label">Password<input required minLength={8} maxLength={128} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" placeholder="At least 8 characters" /></label>
        <div className="form-error-wrapper">{error && <div role="alert" className="form-error">{error}</div>}</div>
        <button className="primary-button" disabled={busy}>{busy ? 'Joining…' : 'Join workspace'}</button>
      </form>
    </AuthCard>
  )
}

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      const result = await teamApi.forgotPassword(email)
      setMessage(result.message)
    } catch (err) {
      setError(errorText(err, 'Could not send the reset link. Please try again.'))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthCard title="Reset your password" intro="Enter your work email and we will send a link that works once for one hour.">
      {message ? (
        <div role="status" className="auth-card__notice">{message}</div>
      ) : (
        <form onSubmit={submit} className="auth-card__form">
          <label className="field-label">Work email<input required type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></label>
          <div className="form-error-wrapper">{error && <div role="alert" className="form-error">{error}</div>}</div>
          <button className="primary-button" disabled={busy}>{busy ? 'Sending…' : 'Send reset link'}</button>
        </form>
      )}
      <p className="auth-card__foot"><Link to="/login">Back to sign in</Link></p>
    </AuthCard>
  )
}

export function ResetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState(token ? '' : 'This reset link is missing its token.')

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await teamApi.resetPassword(token, password)
      setDone(true)
    } catch (err) {
      setError(errorText(err, 'This reset link is invalid or has expired.'))
    } finally {
      setBusy(false)
    }
  }

  if (done) {
    return (
      <AuthCard title="Password updated">
        <div role="status" className="auth-card__notice">Your password was changed and other sessions were signed out.</div>
        <p className="auth-card__foot"><Link to="/login">Sign in</Link></p>
      </AuthCard>
    )
  }
  return (
    <AuthCard title="Choose a new password">
      <form onSubmit={submit} className="auth-card__form">
        <label className="field-label">New password<input required minLength={8} maxLength={128} type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" placeholder="At least 8 characters" /></label>
        <div className="form-error-wrapper">{error && <div role="alert" className="form-error">{error}</div>}</div>
        <button className="primary-button" disabled={busy || !token}>{busy ? 'Saving…' : 'Update password'}</button>
      </form>
      <p className="auth-card__foot"><Link to="/forgot-password">Need a new link?</Link></p>
    </AuthCard>
  )
}

/**
 * OnboardingChecklist – shows a new workspace owner the five steps that make BrandCourt useful.
 * Hides itself when every step is done, when dismissed, or for people who are not workspace admins.
 */
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Check, Circle, X } from 'lucide-react'
import { api } from '../../lib/api'

const DISMISS_KEY = 'brandcourt-onboarding-dismissed'

interface Step {
  id: string
  label: string
  hint: string
  to: string
  done: boolean
}

async function count(path: string, keep?: (row: Record<string, unknown>) => boolean): Promise<number | null> {
  try {
    const rows = await api<Record<string, unknown>[]>(path)
    if (!Array.isArray(rows)) return null
    return keep ? rows.filter(keep).length : rows.length
  } catch {
    return null
  }
}

export function OnboardingChecklist() {
  const [steps, setSteps] = useState<Step[] | null>(null)
  const [dismissed, setDismissed] = useState(() => {
    try {
      return localStorage.getItem(DISMISS_KEY) === '1'
    } catch {
      return false
    }
  })

  useEffect(() => {
    if (dismissed) return
    let alive = true
    async function load() {
      try {
        const me = await api<{ role: string }>('/me')
        if (me.role !== 'admin') return
      } catch {
        return
      }
      const [guidelines, rules, facts, content, members] = await Promise.all([
        count('/guidelines'),
        count('/rules', (r) => r.status === undefined || r.status === 'active'),
        count('/facts'),
        count('/content'),
        count('/users'),
      ])
      if (!alive) return
      const known = [guidelines, rules, facts, content, members].some((value) => value !== null)
      if (!known) return
      setSteps([
        { id: 'guidelines', label: 'Upload your brand guidelines', hint: 'PDF, Word or text. We draft rules for you to confirm.', to: '/app/brand/guidelines', done: (guidelines ?? 0) > 0 },
        { id: 'rules', label: 'Confirm your rules', hint: 'No rule is active until you confirm it.', to: '/app/brand/rules', done: (rules ?? 0) > 0 },
        { id: 'facts', label: 'Add approved facts', hint: 'Prices, durations and claims, with start and end dates.', to: '/app/brand/facts', done: (facts ?? 0) > 0 },
        { id: 'check', label: 'Run your first check', hint: 'Paste a draft post and see the evidence behind each flag.', to: '/app/reviews/new', done: (content ?? 0) > 0 },
        { id: 'team', label: 'Invite a teammate', hint: 'Reviewers and managers make the final call.', to: '/app/settings/members', done: (members ?? 0) > 1 },
      ])
    }
    void load()
    return () => {
      alive = false
    }
  }, [dismissed])

  if (dismissed || !steps || steps.every((step) => step.done)) return null
  const doneCount = steps.filter((step) => step.done).length
  const nextId = steps.find((step) => !step.done)?.id

  function dismiss() {
    try {
      localStorage.setItem(DISMISS_KEY, '1')
    } catch {
      // Storage might be disabled
    }
    setDismissed(true)
  }

  return (
    <section className="onboarding" aria-labelledby="onboarding-title" data-testid="onboarding-checklist">
      <div className="onboarding__head">
        <div>
          <p className="eyebrow">GET STARTED</p>
          <h2 id="onboarding-title">Set up your workspace</h2>
          <p className="muted-copy">{doneCount} of {steps.length} steps done</p>
        </div>
        <button type="button" className="onboarding__dismiss" onClick={dismiss} aria-label="Dismiss setup checklist">
          <X size={16} aria-hidden="true" />
        </button>
      </div>
      <div className="onboarding__bar" role="progressbar" aria-valuemin={0} aria-valuemax={steps.length} aria-valuenow={doneCount} aria-label="Setup progress">
        <span style={{ width: `${(doneCount / steps.length) * 100}%` }} />
      </div>
      <ol className="onboarding__list">
        {steps.map((step) => (
          <li key={step.id} className={step.done ? 'is-done' : step.id === nextId ? 'is-next' : ''}>
            <span className="onboarding__icon" aria-hidden="true">{step.done ? <Check size={14} /> : <Circle size={14} />}</span>
            <div>
              <Link to={step.to}>{step.label}</Link>
              <small>{step.hint}</small>
            </div>
            <span className="sr-only">{step.done ? 'Done' : 'Not done yet'}</span>
          </li>
        ))}
      </ol>
    </section>
  )
}

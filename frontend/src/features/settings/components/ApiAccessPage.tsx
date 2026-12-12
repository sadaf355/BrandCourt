/**
 * ApiAccessPage – API keys, webhooks and data export (admin only).
 * Lets other tools (CMS, scheduling tools, AI agents) call BrandCourt before they publish.
 */
import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, KeyRound, Webhook } from 'lucide-react'
import { PermissionDeniedState } from '../../../components/common/FeedbackStates'
import { useToast } from '../../../components/common/Toast'
import { teamApi, type WebhookSummary } from '../../../lib/teamApi'
import type { Role } from '../../../types/api'

export function ApiAccessPage({ currentUserRole }: { currentUserRole: Role }) {
  if (currentUserRole !== 'admin') {
    return <PermissionDeniedState requiredRole="admin" />
  }
  return <ApiAccessContent />
}

function ApiAccessContent() {
  const qc = useQueryClient()
  const { showToast } = useToast()
  const [keyName, setKeyName] = useState('')
  const [newKey, setNewKey] = useState<string | null>(null)
  const [hookUrl, setHookUrl] = useState('')
  const [hookEvents, setHookEvents] = useState<string[]>(['review.completed', 'content.approved'])
  const [newSecret, setNewSecret] = useState<string | null>(null)
  const [openHook, setOpenHook] = useState<string | null>(null)

  const keys = useQuery({ queryKey: ['api-keys'], queryFn: () => teamApi.listApiKeys() })
  const hooks = useQuery({ queryKey: ['webhooks'], queryFn: () => teamApi.listWebhooks() })
  const events = useQuery({ queryKey: ['webhook-events'], queryFn: () => teamApi.webhookEvents() })
  const deliveries = useQuery({
    queryKey: ['webhook-deliveries', openHook],
    queryFn: () => teamApi.webhookDeliveries(openHook as string),
    enabled: Boolean(openHook),
  })

  const createKey = useMutation({
    mutationFn: () => teamApi.createApiKey(keyName.trim()),
    onSuccess: (result) => {
      setNewKey(result.api_key)
      setKeyName('')
      qc.invalidateQueries({ queryKey: ['api-keys'] })
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })
  const revokeKey = useMutation({
    mutationFn: (id: string) => teamApi.revokeApiKey(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['api-keys'] })
      showToast('API key revoked.', 'success')
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })
  const createHook = useMutation({
    mutationFn: () => teamApi.createWebhook(hookUrl.trim(), hookEvents),
    onSuccess: (result) => {
      setNewSecret(result.signing_secret)
      setHookUrl('')
      qc.invalidateQueries({ queryKey: ['webhooks'] })
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })
  const deleteHook = useMutation({
    mutationFn: (id: string) => teamApi.deleteWebhook(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['webhooks'] })
      showToast('Webhook deleted.', 'success')
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })
  const testHook = useMutation({
    mutationFn: (id: string) => teamApi.testWebhook(id),
    onSuccess: () => showToast('Test event queued. It is sent within a few seconds.', 'success'),
    onError: (err: Error) => showToast(err.message, 'error'),
  })

  async function exportData() {
    try {
      const data = await teamApi.exportWorkspace()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `brandcourt-export-${new Date().toISOString().slice(0, 10)}.json`
      link.click()
      URL.revokeObjectURL(url)
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Export failed.', 'error')
    }
  }

  const toggleEvent = (name: string) =>
    setHookEvents((current) => (current.includes(name) ? current.filter((e) => e !== name) : [...current, name]))

  return (
    <div className="page-container" data-testid="api-access-page">
      <div className="page-header">
        <h1 className="page-header__title">API &amp; data</h1>
        <p className="page-header__subtitle">Let other tools check content before they publish, and take your data with you.</p>
      </div>

      <section className="team-card" aria-labelledby="keys-heading">
        <h2 id="keys-heading" className="team-card__title"><KeyRound size={16} aria-hidden="true" /> API keys</h2>
        <p className="muted-copy">Send a post to <code>POST /api/v1/check</code> with the header <code>X-API-Key</code>, then poll <code>GET /api/v1/check/&#123;id&#125;</code>. Publish only when <code>can_publish</code> is true.</p>
        <form className="invite-form" onSubmit={(e: FormEvent) => { e.preventDefault(); if (keyName.trim().length >= 2) createKey.mutate() }}>
          <label className="field-label">Key name<input value={keyName} onChange={(e) => setKeyName(e.target.value)} placeholder="e.g. Scheduling tool" minLength={2} maxLength={120} /></label>
          <button className="primary-button" disabled={createKey.isPending || keyName.trim().length < 2}>Create key</button>
        </form>
        {newKey && (
          <div className="secret-box" role="status">
            <strong>Copy this key now. It is shown only once.</strong>
            <code>{newKey}</code>
            <button type="button" className="member-action" onClick={() => setNewKey(null)}>I saved it</button>
          </div>
        )}
        <ul className="invite-list" aria-label="API keys">
          {(keys.data ?? []).map((key) => (
            <li key={key.id}>
              <span><strong>{key.name}</strong> · <code>{key.prefix}…</code> · {key.revoked_at ? 'revoked' : key.last_used_at ? `last used ${new Date(key.last_used_at).toLocaleDateString()}` : 'never used'}</span>
              {!key.revoked_at && <button type="button" className="member-action" onClick={() => revokeKey.mutate(key.id)} disabled={revokeKey.isPending}>Revoke</button>}
            </li>
          ))}
          {keys.data && keys.data.length === 0 && <li className="muted-copy">No API keys yet.</li>}
        </ul>
      </section>

      <section className="team-card" aria-labelledby="hooks-heading">
        <h2 id="hooks-heading" className="team-card__title"><Webhook size={16} aria-hidden="true" /> Webhooks</h2>
        <p className="muted-copy">We POST a signed JSON event to your HTTPS address. Verify the <code>X-BrandCourt-Signature</code> header (HMAC-SHA256 of <code>timestamp.body</code> with your signing secret). Failed deliveries retry for about 14 hours.</p>
        <form className="invite-form" onSubmit={(e: FormEvent) => { e.preventDefault(); if (hookUrl.trim() && hookEvents.length) createHook.mutate() }}>
          <label className="field-label">Endpoint URL<input type="url" required value={hookUrl} onChange={(e) => setHookUrl(e.target.value)} placeholder="https://example.com/brandcourt-webhook" /></label>
          <fieldset className="event-picker">
            <legend>Events</legend>
            {(events.data ?? []).map((name) => (
              <label key={name}><input type="checkbox" checked={hookEvents.includes(name)} onChange={() => toggleEvent(name)} /> {name}</label>
            ))}
          </fieldset>
          <button className="primary-button" disabled={createHook.isPending || !hookUrl.trim() || hookEvents.length === 0}>Add webhook</button>
        </form>
        {newSecret && (
          <div className="secret-box" role="status">
            <strong>Signing secret. Shown only once.</strong>
            <code>{newSecret}</code>
            <button type="button" className="member-action" onClick={() => setNewSecret(null)}>I saved it</button>
          </div>
        )}
        <ul className="invite-list" aria-label="Webhooks">
          {(hooks.data ?? []).filter((h: WebhookSummary) => h.is_active).map((hook: WebhookSummary) => (
            <li key={hook.id} className="invite-list__stack">
              <div className="invite-list__row">
                <span><strong>{hook.url}</strong> · {hook.events.join(', ')}</span>
                <span className="invite-list__actions">
                  <button type="button" className="member-action" onClick={() => testHook.mutate(hook.id)}>Send test</button>
                  <button type="button" className="member-action" onClick={() => setOpenHook(openHook === hook.id ? null : hook.id)}>{openHook === hook.id ? 'Hide log' : 'Delivery log'}</button>
                  <button type="button" className="member-action" onClick={() => deleteHook.mutate(hook.id)}>Delete</button>
                </span>
              </div>
              {openHook === hook.id && (
                <ul className="delivery-log" aria-label="Recent deliveries">
                  {(deliveries.data ?? []).map((d) => (
                    <li key={d.id}>{d.event_type} · {d.status} · {d.attempts} attempt{d.attempts === 1 ? '' : 's'}{d.last_error ? ` · ${d.last_error}` : ''}</li>
                  ))}
                  {deliveries.data && deliveries.data.length === 0 && <li>No deliveries yet.</li>}
                </ul>
              )}
            </li>
          ))}
          {hooks.data && hooks.data.filter((h) => h.is_active).length === 0 && <li className="muted-copy">No webhooks yet.</li>}
        </ul>
      </section>

      <section className="team-card" aria-labelledby="export-heading">
        <h2 id="export-heading" className="team-card__title"><Download size={16} aria-hidden="true" /> Data export</h2>
        <p className="muted-copy">Download this workspace's members, rules, facts, content, findings, decisions, comments and audit log as JSON. Passwords and tokens are never included.</p>
        <button type="button" className="secondary-button" onClick={exportData}>Download workspace data</button>
      </section>
    </div>
  )
}

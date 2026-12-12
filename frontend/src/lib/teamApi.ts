/** Team, integration and data endpoints added in phase 3. */
import { api } from './api'
import type { Role, WorkspaceMember } from '../types/api'

export type InvitationStatus = 'pending' | 'accepted' | 'revoked' | 'expired'

export interface Invitation {
  id: string
  email: string
  role: Role
  status: InvitationStatus
  expires_at: string
  created_at: string
  /** Only present when the server does not send email (console provider). */
  invite_url?: string
}

export interface InvitationPreview {
  email: string
  role: Role
  workspace_name: string
}

export interface SignedInResult {
  access_token: string
  user: { id: string; workspace_id: string; email: string; full_name: string; role: Role }
}

export interface ApiKeySummary {
  id: string
  name: string
  prefix: string
  created_at: string | null
  last_used_at: string | null
  revoked_at: string | null
}

export interface WebhookSummary {
  id: string
  url: string
  events: string[]
  is_active: boolean
  created_at: string | null
}

export interface WebhookDeliverySummary {
  id: string
  event_type: string
  status: 'pending' | 'delivered' | 'failed'
  attempts: number
  last_error: string | null
  created_at: string | null
  delivered_at: string | null
}

const json = (value: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(value) })

export const teamApi = {
  listInvitations: () => api<Invitation[]>('/team/invitations'),
  invite: (email: string, role: Role) => api<Invitation>('/team/invitations', json({ email, role })),
  revokeInvitation: (id: string) => api<{ revoked: boolean }>(`/team/invitations/${id}`, { method: 'DELETE' }),
  deactivateMember: (id: string) => api<WorkspaceMember>(`/users/${id}/deactivate`, { method: 'POST' }),
  reactivateMember: (id: string) => api<WorkspaceMember>(`/users/${id}/reactivate`, { method: 'POST' }),

  previewInvitation: (token: string) =>
    api<InvitationPreview>(`/auth/invitation?token=${encodeURIComponent(token)}`),
  acceptInvitation: (token: string, full_name: string, password: string) =>
    api<SignedInResult>('/auth/accept-invite', json({ token, full_name, password })),
  forgotPassword: (email: string) => api<{ message: string }>('/auth/forgot-password', json({ email })),
  resetPassword: (token: string, new_password: string) =>
    api<{ status: string }>('/auth/reset-password', json({ token, new_password })),

  resolveComment: (id: string) => api<{ id: string; resolved: boolean }>(`/comments/${id}/resolve`, { method: 'POST' }),
  reopenComment: (id: string) => api<{ id: string; resolved: boolean }>(`/comments/${id}/reopen`, { method: 'POST' }),

  listApiKeys: () => api<ApiKeySummary[]>('/api-keys'),
  createApiKey: (name: string) => api<ApiKeySummary & { api_key: string }>('/api-keys', json({ name })),
  revokeApiKey: (id: string) => api<{ revoked: boolean }>(`/api-keys/${id}`, { method: 'DELETE' }),

  webhookEvents: () => api<string[]>('/webhooks/events'),
  listWebhooks: () => api<WebhookSummary[]>('/webhooks'),
  createWebhook: (url: string, events: string[]) =>
    api<WebhookSummary & { signing_secret: string }>('/webhooks', json({ url, events })),
  deleteWebhook: (id: string) => api<{ deleted: boolean }>(`/webhooks/${id}`, { method: 'DELETE' }),
  testWebhook: (id: string) => api<{ queued: boolean }>(`/webhooks/${id}/test`, { method: 'POST' }),
  webhookDeliveries: (id: string) => api<WebhookDeliverySummary[]>(`/webhooks/${id}/deliveries`),

  exportWorkspace: () => api<Record<string, unknown>>('/workspace/export'),

  importDocument: (file: File, fields: { title?: string; channel: string; campaign?: string }) => {
    const form = new FormData()
    form.append('file', file)
    form.append('channel', fields.channel)
    if (fields.title) form.append('title', fields.title)
    if (fields.campaign) form.append('campaign', fields.campaign)
    return api<{ id: string; title: string; characters: number }>('/content/from-document', {
      method: 'POST',
      body: form,
    })
  },
}

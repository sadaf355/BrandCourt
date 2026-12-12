/**
 * MemberManagementPage – B3 Requirement 8
 * Workspace member directory with role management, invitations and deactivation.
 */
import { useState, type FormEvent } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Copy, MailPlus, Shield } from 'lucide-react'
import { apiClient } from '../../../lib/api'
import { teamApi } from '../../../lib/teamApi'
import { EmptyState, ErrorState } from '../../../components/common/FeedbackStates'
import { useToast } from '../../../components/common/Toast'
import type { Role } from '../../../types/api'

const ROLE_COLORS: Record<Role, string> = {
  admin: 'bg-purple-100 text-purple-800 dark:bg-purple-900/30 dark:text-purple-300',
  manager: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
  reviewer: 'bg-green-100 text-green-800 dark:bg-green-900/30 dark:text-green-300',
  creator: 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300',
}

export function MemberManagementPage({ currentUserId, currentUserRole }: {
  currentUserId: string
  currentUserRole: Role
}) {
  const qc = useQueryClient()
  const { showToast } = useToast()

  const isAdmin = currentUserRole === 'admin'
  const [inviteEmail, setInviteEmail] = useState('')
  const [inviteRole, setInviteRole] = useState<Role>('creator')

  const { data: invitations = [] } = useQuery({
    queryKey: ['invitations'],
    queryFn: () => teamApi.listInvitations(),
    enabled: isAdmin,
  })

  const inviteMutation = useMutation({
    mutationFn: () => teamApi.invite(inviteEmail.trim(), inviteRole),
    onSuccess: (invite) => {
      qc.invalidateQueries({ queryKey: ['invitations'] })
      setInviteEmail('')
      showToast(
        invite.invite_url ? 'Invitation created. Copy the link below and share it.' : `Invitation sent to ${invite.email}.`,
        'success',
      )
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })

  const revokeMutation = useMutation({
    mutationFn: (id: string) => teamApi.revokeInvitation(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['invitations'] })
      showToast('Invitation revoked.', 'success')
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })

  const activeMutation = useMutation({
    mutationFn: ({ id, active }: { id: string; active: boolean }) =>
      active ? teamApi.reactivateMember(id) : teamApi.deactivateMember(id),
    onSuccess: (m) => {
      qc.invalidateQueries({ queryKey: ['members'] })
      showToast(`${m.full_name} is now ${m.is_active ? 'active' : 'deactivated'}.`, 'success')
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })

  function sendInvite(event: FormEvent) {
    event.preventDefault()
    if (inviteEmail.trim()) inviteMutation.mutate()
  }

  async function copyLink(url: string) {
    try {
      await navigator.clipboard.writeText(url)
      showToast('Invitation link copied.', 'success')
    } catch {
      showToast('Could not copy automatically. Select the link and copy it.', 'error')
    }
  }

  const { data: members = [], isLoading, isError, refetch } = useQuery({
    queryKey: ['members'],
    queryFn: () => apiClient.listMembers(),
  })

  const roleMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: Role }) =>
      apiClient.changeMemberRole(userId, role),
    onSuccess: (m) => {
      qc.invalidateQueries({ queryKey: ['members'] })
      showToast(`${m.full_name} is now ${m.role}.`, 'success')
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  })

  if (isLoading) {
    return (
      <div className="p-8 space-y-3" role="status" aria-label="Loading members">
        {[...Array(4)].map((_, i) => (
          <div key={i} className="h-14 rounded-lg bg-gray-100 dark:bg-gray-800 animate-pulse" />
        ))}
      </div>
    )
  }

  if (isError) {
    return <ErrorState title="Could not load members" action={{ label: 'Retry', onClick: () => refetch() }} />
  }

  return (
    <div className="page-container" data-testid="member-management-page">
      <div className="page-header">
        <h1 className="page-header__title">Members</h1>
        <p className="page-header__subtitle">
          {members.length} workspace member{members.length !== 1 ? 's' : ''}
        </p>
      </div>

      {isAdmin && (
        <section className="team-card" aria-labelledby="invite-heading">
          <h2 id="invite-heading" className="team-card__title"><MailPlus size={16} aria-hidden="true" /> Invite a teammate</h2>
          <form onSubmit={sendInvite} className="invite-form">
            <label className="field-label">Work email
              <input type="email" required value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} placeholder="teammate@company.com" autoComplete="off" />
            </label>
            <label className="field-label">Role
              <select value={inviteRole} onChange={(e) => setInviteRole(e.target.value as Role)}>
                <option value="creator">Creator</option>
                <option value="reviewer">Reviewer</option>
                <option value="manager">Manager</option>
                <option value="admin">Admin</option>
              </select>
            </label>
            <button className="primary-button" disabled={inviteMutation.isPending || !inviteEmail.trim()}>
              {inviteMutation.isPending ? 'Sending…' : 'Send invitation'}
            </button>
          </form>
          {invitations.filter((i) => i.status === 'pending').length > 0 && (
            <ul className="invite-list" aria-label="Pending invitations">
              {invitations.filter((i) => i.status === 'pending').map((invite) => (
                <li key={invite.id}>
                  <span><strong>{invite.email}</strong> · {invite.role} · expires {new Date(invite.expires_at).toLocaleDateString()}</span>
                  <span className="invite-list__actions">
                    {invite.invite_url && (
                      <button type="button" className="member-action" onClick={() => copyLink(invite.invite_url as string)}>
                        <Copy size={13} aria-hidden="true" /> Copy link
                      </button>
                    )}
                    <button type="button" className="member-action" onClick={() => revokeMutation.mutate(invite.id)} disabled={revokeMutation.isPending}>Revoke</button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {members.length === 0 ? (
        <EmptyState title="No members yet" message="No workspace members have been added yet." />
      ) : (
        <div className="border border-gray-200 dark:border-gray-700 rounded-xl overflow-hidden">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-gray-50 dark:bg-gray-800/60 text-left">
                <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Name</th>
                <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Email</th>
                <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Role</th>
                <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400">Status</th>
                {isAdmin && <th className="px-4 py-3 font-medium text-gray-600 dark:text-gray-400"><span className="sr-only">Actions</span></th>}
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <tr
                  key={m.id}
                  className="border-t border-gray-100 dark:border-gray-800
                             hover:bg-gray-50 dark:hover:bg-gray-800/50 transition-colors"
                >
                  <td className="px-4 py-3">
                    <div className="font-medium text-gray-900 dark:text-white">{m.full_name}</div>
                    {m.id === currentUserId && (
                      <span className="text-xs text-purple-500">(you)</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-gray-600 dark:text-gray-400">{m.email}</td>
                  <td className="px-4 py-3">
                    {isAdmin && m.id !== currentUserId ? (
                      <select
                        value={m.role}
                        onChange={(e) =>
                          roleMutation.mutate({ userId: m.id, role: e.target.value as Role })
                        }
                        disabled={roleMutation.isPending}
                        aria-label={`Change role for ${m.full_name}`}
                        className="text-xs px-2 py-1 rounded-lg border border-gray-200
                                   dark:border-gray-600 bg-white dark:bg-gray-700
                                   text-gray-900 dark:text-white focus:ring-2
                                   focus:ring-purple-500 outline-none"
                      >
                        <option value="creator">Creator</option>
                        <option value="reviewer">Reviewer</option>
                        <option value="manager">Manager</option>
                        <option value="admin">Admin</option>
                      </select>
                    ) : (
                      <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 text-xs
                                       rounded-full font-medium ${ROLE_COLORS[m.role]}`}>
                        <Shield className="w-3 h-3" aria-hidden="true" />
                        {m.role}
                      </span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {m.is_active ? (
                      <span className="text-xs text-green-600 dark:text-green-400">Active</span>
                    ) : (
                      <span className="text-xs text-gray-400">Deactivated</span>
                    )}
                  </td>
                  {isAdmin && (
                    <td className="px-4 py-3 text-right">
                      {m.id !== currentUserId && (
                        <button
                          type="button"
                          className="member-action"
                          disabled={activeMutation.isPending}
                          onClick={() => activeMutation.mutate({ id: m.id, active: !m.is_active })}
                          aria-label={`${m.is_active ? 'Deactivate' : 'Reactivate'} ${m.full_name}`}
                        >
                          {m.is_active ? 'Deactivate' : 'Reactivate'}
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

    </div>
  )
}


import type { ClaimFinding } from '../types/api'

/**
 * Matches backend `claim_policy.is_approval_blocker` and `decision_clears_approval_block`:
 * advisories never block, unresolved major/critical findings (including needs_human_review)
 * block until explicitly resolved or overridden.
 */
export function isApprovalBlocker(finding: ClaimFinding): boolean {
  if (finding.state === 'overridden' || finding.state === 'resolved') return false
  if (finding.severity === 'advisory') return false
  return (
    finding.severity === 'critical' ||
    finding.severity === 'major' ||
    finding.verdict === 'contradicted' ||
    finding.verdict === 'outdated' ||
    finding.verdict === 'unsupported' ||
    finding.verdict === 'needs_human_review'
  )
}

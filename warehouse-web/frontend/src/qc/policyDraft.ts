import type { Drafts, Policy } from './types.ts'

export function clearPolicyDraft(draft: Drafts): Drafts {
  return Object.fromEntries(Object.entries(draft).filter(([key]) => !key.startsWith('policy-')))
}

export function policyAcknowledged(result: Record<string, unknown>) {
  return result.action === 'create_policy' && Number.isSafeInteger(result.id) && Number(result.id) > 0
}

export function existingPolicy(policies: Policy[], payload: Record<string, unknown>) {
  const scope = String(payload.sku || payload.group_code).trim().toUpperCase()
  return policies.find(row => row.effective_from === payload.effective_from &&
    (payload.sku ? row.sku : row.group_code)?.toUpperCase() === scope)
}

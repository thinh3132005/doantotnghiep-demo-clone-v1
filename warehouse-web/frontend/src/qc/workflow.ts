import { documentLabel } from './documents.ts'
import type { CheckResult, Drafts, Lot, Part, QCData } from './types.ts'

export const criterionLabels: Record<string, string> = { SKU: 'SKU và tên hàng', QUANTITY: 'Số lượng thực nhận', PACKAGING: 'Bao bì', SEAL: 'Niêm phong', EXTERIOR: 'Tình trạng bên ngoài', LABEL: 'Nhãn hàng hóa', LOT_CODE: 'Mã lô', EXPIRY: 'Hạn sử dụng', DOCUMENT: 'Chứng từ liên quan' }
export const resultLabels = { PASS: 'Đạt', FAIL: 'Không đạt', NA: 'Không áp dụng' }
export const partLabels: Record<string, string> = { PENDING: 'Chờ kiểm tra', RELEASED: 'Đã giải phóng', REJECTED: 'Không đạt · cách ly' }
export const discrepancyLabels: Record<string, string> = { SHORTAGE: 'Thiếu hàng', EXCESS: 'Thừa ngoài PO', WRONG_SKU: 'Sai SKU', DOCUMENT: 'Vấn đề chứng từ', IDENTITY: 'Nhận diện lô', EXPIRY: 'Hạn dùng', QUALITY: 'Lỗi chất lượng' }
export const lotStates: Record<string, string> = { missing: 'Đã xác nhận thiếu toàn bộ', waiting: 'Chưa kiểm tra', checking: 'Đang kiểm tra', review: 'Chờ quyết định', discrepancy: 'Cần đối soát', partial: 'Đạt một phần', released: 'Đã hoàn tất', rejected: 'Có phần không đạt' }

export function units(value: string): bigint {
  const match = /^(-?)(\d+)(?:\.(\d{1,6}))?$/.exec(value.trim())
  if (!match) throw new Error('Số lượng không hợp lệ.')
  return (BigInt(match[2]) * 1000000n + BigInt((match[3] || '').padEnd(6, '0'))) * (match[1] ? -1n : 1n)
}
export function decimal(value: bigint): string {
  const absolute = value < 0n ? -value : value
  const fraction = String(absolute % 1000000n).padStart(6, '0').replace(/0+$/, '')
  return `${value < 0n ? '-' : ''}${absolute / 1000000n}${fraction ? `.${fraction}` : ''}`
}
export function quantity(value: string): string {
  const [whole, fraction] = decimal(units(value)).split('.')
  return `${whole.replace(/\B(?=(\d{3})+(?!\d))/g, '.')}${fraction ? `,${fraction}` : ''}`
}
export function dateLabel(value: string | null): string {
  if (!value) return 'Chưa xác minh'
  const parts = value.split('-')
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : value
}
export function unallocated(lot: Lot): string {
  return decimal(units(lot.net_received ?? lot.received_quantity) - lot.parts.reduce((sum, part) => sum + units(part.quantity), 0n))
}
export function lotState(lot: Lot, data: QCData): string {
  if (data.discrepancies.some(item => item.lot_id === lot.lot_id && !item.resolved_by)) return 'discrepancy'
  if (lot.parts.some(part => part.status === 'REJECTED')) return 'rejected'
  const released = lot.parts.filter(part => part.status === 'RELEASED').reduce((sum, part) => sum + units(part.quantity), 0n)
  if (lot.net_received && units(lot.net_received) === 0n) return 'missing'
  if (released >= units(lot.net_received ?? lot.received_quantity) && released > 0n) return 'released'
  if (released > 0n) return 'partial'
  if (lot.parts.some(part => part.status === 'PENDING' && data.criteria.every(code => part.checks.some(check => check.criterion === code)))) return 'review'
  return lot.parts.length ? 'checking' : 'waiting'
}
export function evidenceLabel(purpose: string): string {
  const names: Record<string, string> = { RECOUNT: 'Biên bản kiểm đếm', DEFECT: 'Lỗi chất lượng', LOT_VERIFICATION: 'Xác minh lô / nhãn', EXCEPTION: 'Ngoại lệ hạn dùng', DISCREPANCY: 'Đối soát sai lệch' }
  return purpose.startsWith('DOCUMENT:') ? documentLabel(purpose.slice(9)) : names[purpose] || purpose
}

export class QCRequestError extends Error {
  status: number
  constructor(message: string, status: number) { super(message); this.status = status }
}
export async function responseBody(response: Response): Promise<Record<string, unknown>> {
  const parsed = await response.json().catch(() => ({}))
  const body = parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed as Record<string, unknown> : {}
  if (!response.ok) throw new QCRequestError(typeof body.detail === 'string' ? body.detail : response.status === 403 ? 'Bạn không có quyền thực hiện thao tác này.' : `Yêu cầu chưa thành công (${response.status}).`, response.status)
  return body
}
export async function readQC(signal?: AbortSignal, query = ''): Promise<QCData> {
  const endpoint = '/api/inventory/qc/'
  const url = query ? endpoint + '?' + new URLSearchParams({ q: query }) : endpoint
  const body = await responseBody(await fetch(url, { credentials: 'same-origin', signal }))
  if (typeof body.location_code !== 'string' || ['actions', 'criteria', 'policies', 'orders', 'lots', 'discrepancies', 'evidence', 'verifications', 'exceptions'].some(key => !Array.isArray(body[key]))) throw new Error('Phản hồi hồ sơ QC chưa hợp lệ. Hãy thử tải lại.')
  return body as unknown as QCData
}
export async function postQC(action: string, payload: Record<string, unknown>, csrfToken: string) {
  return responseBody(await fetch('/api/inventory/qc/', { method: 'POST', signal: action === 'create_policy' && !payload.replaces_policy_id ? AbortSignal.timeout(30000) : undefined, credentials: 'same-origin', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken }, body: JSON.stringify({ action, ...payload }) }))
}

export type CheckChange = { criterion: string; result: CheckResult; note: string }
export function checkChanges(part: Part, criteria: string[], drafts: Drafts): CheckChange[] {
  return criteria.flatMap(code => {
    const saved = part.checks.find(item => item.criterion === code)
    const key = `check-${part.id}-${code}`
    const result = drafts[`${key}-result`] ?? saved?.result
    if (!result) return [] // Blank criteria stay unchecked; never infer PASS.
    const specific = drafts[`${key}-note`] ?? saved?.note ?? ''
    const note = (specific.trim() || (result === 'PASS' ? drafts[`common-${part.id}`] : '') || '').trim()
    if (result === saved?.result && note === saved.note) return []
    if (!['PASS', 'FAIL', 'NA'].includes(result)) throw new Error(`Kết quả ${criterionLabels[code] || code} không hợp lệ.`)
    if (!note) throw new Error(`Cần ghi chú cho ${criterionLabels[code] || code}. Bạn có thể dùng ghi chú chung cho các mục Đạt.`)
    return [{ criterion: code, result: result as CheckResult, note }]
  })
}
export async function saveChecksSequentially(changes: CheckChange[], send: (change: CheckChange) => Promise<void>, saved: (change: CheckChange, count: number) => void) {
  const confirmed: string[] = []
  for (const change of changes) {
    try { await send(change) }
    catch (error) { return { confirmed, failed: change.criterion, error: error instanceof Error ? error.message : 'Không lưu được tiêu chí.' } }
    confirmed.push(change.criterion)
    saved(change, confirmed.length)
  }
  return { confirmed, failed: null, error: null }
}

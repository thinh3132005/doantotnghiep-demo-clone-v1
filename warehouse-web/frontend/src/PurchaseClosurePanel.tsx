import { useRef, useState, type FormEvent } from 'react'

type ClosureRecord = {
  id: number
  status: 'PENDING' | 'APPROVED' | 'REJECTED'
  evidence_reference: string
  request_reason: string
  requested_by: string
  requested_at: string
  decision_reason: string
  decided_by: string | null
  decided_at: string | null
  lines: { sku: string; quantity: string }[]
}

export type PurchaseClosure = { can_request: boolean; can_decide: boolean; latest: ClosureRecord | null }

export default function PurchaseClosurePanel({ code, closure, csrfToken, onSaved }: {
  code: string; closure: PurchaseClosure; csrfToken: string; onSaved: () => Promise<void>
}) {
  const [evidence, setEvidence] = useState('')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const retry = useRef<{ content: string; event: string } | null>(null)
  const item = closure.latest

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value')
    if (busy || !reason.trim() || !action) return
    if (action === 'request' && !evidence.trim()) return
    const data = action === 'request'
      ? { action, reason: reason.trim(), evidence_reference: evidence.trim() }
      : { action, reason: reason.trim(), request_id: item?.id }
    const content = JSON.stringify(data)
    if (retry.current?.content !== content) retry.current = { content, event: crypto.randomUUID() }
    setBusy(true)
    setError('')
    try {
      const response = await fetch(`/api/inventory/purchase-orders/${encodeURIComponent(code)}/closure/`, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ ...data, event_id: retry.current.event }),
      })
      if (!response.ok) {
        const payload = await response.json().catch(() => ({})) as { detail?: string }
        throw new Error(payload.detail || 'Không thể xử lý đóng PO.')
      }
      await onSaved()
      retry.current = null
      setEvidence('')
      setReason('')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không thể xử lý đóng PO.')
    } finally {
      setBusy(false)
    }
  }

  if (!item && !closure.can_request) return null
  const statusLabel = { PENDING: 'Chờ duyệt đóng', APPROVED: 'Đã đóng phần chưa nhận', REJECTED: 'Đã từ chối yêu cầu đóng' }
  return <section className="po-history" aria-label={`Đóng phần chưa nhận của ${code}`}>
    {item && <>
      <strong>{statusLabel[item.status]}</strong>
      <p>Tham chiếu xác nhận của nhà cung cấp: {item.evidence_reference}</p>
      <p>Yêu cầu bởi {item.requested_by} · {new Date(item.requested_at).toLocaleString('vi-VN')} · {item.request_reason}</p>
      {item.decided_by && item.decided_at && <p>Quyết định bởi {item.decided_by} · {new Date(item.decided_at).toLocaleString('vi-VN')} · {item.decision_reason}</p>}
      {item.lines.length > 0 && <ul>{item.lines.map(line => <li key={line.sku}>{line.sku} · Đã đóng {line.quantity}</li>)}</ul>}
    </>}
    {error && <p role="alert" className="alert-message">{error}</p>}
    {(closure.can_request || closure.can_decide) && <form className="po-response-form" onSubmit={submit}>
      {closure.can_request && <label>Tham chiếu chứng từ hoặc phản hồi xác nhận không giao phần còn lại
        <input required maxLength={128} disabled={busy} value={evidence} onChange={event => setEvidence(event.target.value)} />
      </label>}
      <label>{closure.can_request ? 'Lý do yêu cầu đóng' : 'Lý do quyết định'}
        <textarea required maxLength={2000} disabled={busy} rows={2} value={reason} onChange={event => setReason(event.target.value)} />
      </label>
      <div className="po-card-actions">
        {closure.can_request ? <button type="submit" value="request" className="po-secondary-button" disabled={busy}>Yêu cầu đóng phần chưa nhận</button> : <>
          <button type="submit" value="approve" className="primary-button" disabled={busy}>Duyệt đóng toàn bộ phần chưa nhận</button>
          <button type="submit" value="reject" className="po-secondary-button warehouse-danger-outline" disabled={busy}>Từ chối yêu cầu đóng</button>
        </>}
      </div>
    </form>}
  </section>
}

import { showDay } from './calendarDay'
import { useEffect, useRef, useState } from 'react'
import { Badge, ConfirmDialog, Empty, Field } from './qc/Controls'
import { quantity } from './qc/workflow'

const endpoint = '/api/inventory/replenishment/proposals/'
const statuses = { PENDING: 'Chờ xem xét', ACCEPTED: 'Đã chấp nhận', REJECTED: 'Đã từ chối', SUPERSEDED: 'Đã thay phiên bản' }
type ProposalSummary = { id: number; sku: string; status: keyof typeof statuses; as_of: string }
type ProposalPage = { results: ProposalSummary[]; page: number; pages: number }
type Proposal = Omit<ProposalSummary, 'sku' | 'as_of'> & {
  created_by: string; reviewed_by: string | null; reviewed_at: string | null; previous_id: number | null;
  reason: string; accepted: Record<string, string>; remaining: Record<string, string>; drafts: Record<string, { id: number; code: string }>;
  can_review: boolean; can_refresh: boolean; can_draft: boolean;
  snapshot: {
    sku: string; as_of: string; unit: string; quantity_step: string;
    source: { location: string; plan_id: number; calculation: { surplus: string } };
    basis: { store: string; location: string; policy: { id: number } | null;
      forecast: { run_id: number } | null }[];
    allocations: { store: string; location: string; priority: number; projected_stockout: string | null;
      shortfall: string; allocated: string }[];
  };
}

async function fetchJson<T>(params: string, init?: RequestInit): Promise<T> {
  const response = await fetch(endpoint + params, init)
  const result = await response.json().catch(() => null)
  if (!response.ok || !result) throw new Error([result?.detail || `Không tải được hồ sơ (${response.status}).`,
    ...(Array.isArray(result?.changes) ? result.changes : [])].join(' '))
  return result as T
}

export default function ReplenishmentProposals({ csrfToken, createSku }: { csrfToken: string; createSku: string }) {
  const [id, setId] = useState<number | null>(null)
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [list, setList] = useState<ProposalPage | null>(null)
  const [proposal, setProposal] = useState<Proposal | null>(null)
  const [reason, setReason] = useState('')
  const [reductions, setReductions] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [listError, setListError] = useState('')
  const [detailError, setDetailError] = useState('')
  const [created, setCreated] = useState(false)
  const [confirmation, setConfirmation] = useState<{ action: string; data: Record<string, unknown>; description: string } | null>(null)
  const pending = useRef<{ payload: string; id: string } | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    void fetchJson<ProposalPage>(`?page=${page}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) { setList(value); setListError('') } })
      .catch(cause => { if (!controller.signal.aborted) setListError(cause.message) })
    return () => controller.abort()
  }, [page, revision])

  useEffect(() => {
    if (id === null) return
    const controller = new AbortController()
    void fetchJson<Proposal>(`?id=${id}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) { setProposal(value); setDetailError('') } })
      .catch(cause => { if (!controller.signal.aborted) { setProposal(null); setDetailError(cause.message) } })
    return () => controller.abort()
  }, [id, revision])

  function submit(action: string, data: Record<string, unknown>, description: string) {
    setError('')
    setConfirmation({ action, data, description })
  }

  async function run(action: string, data: Record<string, unknown>) {
    if (busy) return
    const payload = JSON.stringify({ action, data })
    if (pending.current?.payload !== payload) pending.current = { payload, id: crypto.randomUUID() }
    setBusy(true)
    setError('')
    try {
      const result = await fetchJson<{ id: number }>('', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ action, data, event_id: pending.current.id }),
      })
      pending.current = null
      setConfirmation(null)
      setProposal(null)
      setId(result.id)
      setReason('')
      setReductions({})
      setRevision(value => value + 1)
      if (action === 'create') setCreated(true)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không thể lưu thao tác.') }
    finally { setBusy(false) }
  }

  return <section className="qcw-panel">
    <div className="qcw-section-heading"><h2>Hồ sơ đề xuất điều chuyển</h2></div>
    {createSku && !created && <div className="qcw-toolbar"><span>SKU {createSku}</span>
      <button className="qcw-button qcw-button--primary" disabled={busy}
        onClick={() => void submit('create', { sku: createSku }, 'Tính lại căn cứ và lưu hồ sơ chờ xem xét?')}>Lưu hồ sơ chờ xem xét</button>
    </div>}
    {error && !confirmation && <p className="qcw-message qcw-message--error" role="alert">{error}</p>}
    {listError ? <p role="alert">{listError} <button className="qcw-button" onClick={() => setRevision(value => value + 1)}>Thử lại</button></p> :
      !list ? <p role="status">Đang tải hồ sơ…</p> : list.results.length === 0 ?
        <Empty title="Chưa có hồ sơ">Các hồ sơ thuộc phạm vi của bạn sẽ xuất hiện tại đây.</Empty> :
        <div className="qcw-table-wrap"><table className="qcw-table">
          <thead><tr><th>Hồ sơ</th><th>SKU</th><th>Ngày đánh giá</th><th>Trạng thái</th></tr></thead>
          <tbody>{list.results.map(item => <tr key={item.id}>
            <td><button className="qcw-button qcw-button--quiet" disabled={busy}
              onClick={() => {
                if (id === item.id) return
                setId(item.id); setProposal(null); setReason(''); setReductions({}); setError(''); setDetailError('')
              }}>#{item.id}</button></td>
            <td>{item.sku}</td><td>{showDay(item.as_of)}</td><td>{statuses[item.status]}</td>
          </tr>)}</tbody>
        </table></div>}
    {list && list.pages > 1 && <div className="qcw-toolbar">
      <button className="qcw-button" disabled={page <= 1 || busy} onClick={() => setPage(page - 1)}>Trang trước</button>
      <span>{page} / {list.pages}</span>
      <button className="qcw-button" disabled={page >= list.pages || busy} onClick={() => setPage(page + 1)}>Trang sau</button>
    </div>}
    {detailError ? <p role="alert">{detailError}</p> : id !== null && !proposal ? <p role="status">Đang tải chi tiết…</p> : null}
    {proposal && <section aria-label="Chi tiết đề xuất">
      <div className="qcw-section-heading">
        <h3>#{proposal.id} · {proposal.snapshot.sku}</h3>
        <Badge tone={proposal.status === 'ACCEPTED' ? 'success' : 'warning'}>{statuses[proposal.status]}</Badge>
      </div>
      <p>Người lập {proposal.created_by}{proposal.previous_id && ` · Phiên bản trước #${proposal.previous_id}`}</p>
      {proposal.reviewed_by && <p>Người quyết định {proposal.reviewed_by} · {proposal.reviewed_at && new Date(proposal.reviewed_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })} · {proposal.reason}</p>}
      <p>{proposal.snapshot.source.location} · Kế hoạch #{proposal.snapshot.source.plan_id} · Dư {quantity(proposal.snapshot.source.calculation.surplus)} {proposal.snapshot.unit} · Bước lượng {quantity(proposal.snapshot.quantity_step)}</p>
      <details><summary>Căn cứ tại các cửa hàng</summary>
        <ul>{proposal.snapshot.basis.map(row => <li key={row.store}>{row.store} · {row.location} · {row.policy ? `Cấu hình #${row.policy.id}` : 'Thiếu cấu hình'} · {row.forecast ? `Dự báo #${row.forecast.run_id}` : 'Thiếu dự báo'}</li>)}</ul>
      </details>
      <div className="qcw-table-wrap"><table className="qcw-table">
        <thead><tr><th>Cửa hàng</th><th>Ưu tiên</th><th>Thiếu</th><th>Đề xuất</th><th>Lượng quyết định</th><th>Còn thiếu</th><th>Phiếu điều chuyển</th></tr></thead>
        <tbody>{proposal.snapshot.allocations.map(row => {
          const accepted = Object.hasOwn(proposal.accepted, row.store) ? proposal.accepted[row.store] : undefined
          const draft = Object.hasOwn(proposal.drafts, row.location) ? proposal.drafts[row.location] : undefined
          const reduction = Object.hasOwn(reductions, row.store) ? reductions[row.store] : row.allocated
          return <tr key={row.store}><th scope="row">{row.store}</th><td>{row.priority}</td><td>{quantity(row.shortfall)}</td>
            <td>{quantity(row.allocated)}</td><td>{proposal.can_review && Number(row.allocated) > 0 ?
              <Field label={`Lượng duyệt ${row.store}`} value={reduction}
                inputMode="decimal" disabled={busy} onChange={event => setReductions({ ...reductions, [row.store]: event.target.value.replace(',', '.') })} /> :
              accepted === undefined ? '—' : quantity(accepted)}</td>
            <td>{accepted === undefined ? '—' : quantity(proposal.remaining[row.store])}</td>
            <td>{draft ? draft.code : proposal.can_draft && Number(accepted) > 0 ?
              <button className="qcw-button" disabled={busy} onClick={() => void submit('draft',
                { id: proposal.id, destination: row.location }, `Tạo phiếu điều chuyển nháp đến ${row.store}?`)}>Tạo phiếu nháp</button> : '—'}</td>
          </tr>
        })}</tbody>
      </table></div>
      {proposal.can_review && <div className="qcw-toolbar">
        <Field label="Lý do quyết định" value={reason} maxLength={4000} disabled={busy} onChange={event => setReason(event.target.value)} />
        <button className="qcw-button qcw-button--primary" disabled={busy || !reason.trim()}
          onClick={() => void submit('accept', { id: proposal.id, reason, quantities: reductions }, 'Xác nhận lượng chấp nhận theo bảng?')}>Chấp nhận</button>
        <button className="qcw-button qcw-button--danger-outline" disabled={busy || !reason.trim()}
          onClick={() => void submit('reject', { id: proposal.id, reason }, 'Từ chối hồ sơ đề xuất này?')}>Từ chối</button>
      </div>}
      {proposal.can_refresh && <button className="qcw-button" disabled={busy}
        onClick={() => void submit('refresh', { id: proposal.id }, 'Tính lại và lưu phiên bản mới nếu căn cứ đã đổi?')}>Tính lại căn cứ</button>}
    </section>}
    {confirmation && <ConfirmDialog confirmation={{ title: 'Xác nhận thao tác đề xuất', label: 'Xác nhận',
      description: confirmation.description, action: confirmation.action, payload: confirmation.data,
      danger: confirmation.action === 'reject' }} busy={busy} error={error}
      onCancel={() => { setConfirmation(null); setError('') }}
      onConfirm={() => void run(confirmation.action, confirmation.data)} />}
  </section>
}

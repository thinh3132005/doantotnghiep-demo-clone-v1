import { showDay } from './calendarDay'
import CatalogLookup from './catalog/CatalogLookup'
import { lookupReplenishmentProducts, type Product } from './catalog/productDirectory'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Badge, ConfirmDialog, Empty, Field } from './qc/Controls'
import type { Confirmation } from './qc/types'
import { quantity } from './qc/workflow'

const endpoint = '/api/inventory/replenishment/proposals/?kind=PURCHASE'
const metrics = {
  store_shortfall: 'Thiếu hụt tại cửa hàng',
  allocated: 'Trung tâm có thể phân bổ',
  after_allocation: 'Thiếu sau phân bổ',
  central_safety_gap: 'Thiếu tồn an toàn trung tâm',
  confirmed_po: 'PO đến trong kỳ',
  shortage: 'Cần mua trước khi làm tròn',
  proposed: 'Đề xuất mua',
}
const states: Record<string, string> = {
  PENDING: 'Chờ xem xét', ACCEPTED: 'Đã chấp nhận', REJECTED: 'Đã từ chối', SUPERSEDED: 'Đã thay phiên bản',
}
const dateTime = (value: string) => new Date(value).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })
type BasisRow = {
  store: string; location: string; status: string;
  forecast: { source: string; source_version: string; model_version: string; cutoff: string; window_end?: string } | null;
  policy: { safety_stock: string; lead_time_days: number } | null;
  stock: { physical: string; reserved: string; quarantined: string; expired_available: string } | null;
  calculation: { lead_time_demand: string; available: string; confirmed_incoming: string; shortfall: string } | null;
  transfer_commitments: { id: number; code: string; quantity: string; counted: boolean; estimated_arrival: string | null }[];
}
type Preview = {
  sku: string; product_name: string; unit: string; location: string; as_of: string; purchase_due?: string;
  status: 'READY' | 'BLOCKED' | 'NO_SHORTAGE'; blockers: string[]; can_create?: boolean;
  policy?: { lead_time_days: number; minimum_order: string | null; pack_multiple: string | null };
  source?: { stock?: { physical: string; reserved: string; quarantined: string; ineligible_available: string };
    calculation?: { planned_demand: string; safety_stock: string; eligible_available: string } };
  basis: BasisRow[]; calculation?: Record<keyof typeof metrics, string>;
  orders?: { line_id: number; code: string; eta: string | null; remaining: string; counted: boolean }[];
}
type Row = { id: number; sku: string; status: string; as_of: string }
type Detail = {
  id: number; status: string; previous_id: number | null; created_at: string; created_by: string;
  reviewed_by: string | null; reviewed_at: string | null; reason: string; accepted: { quantity?: string };
  snapshot: Preview; can_review: boolean; can_refresh: boolean;
  purchase_allocation: { approved: string; allocated: string; remaining: string; draft: string;
    committed: string; received: string; released?: string; needs_verification: boolean; planning_note: string | null;
    lines: { code: string; status: 'DRAFT' | 'APPROVED'; quantity: string; received: string }[] } | null;
  purchase_conflicts: string[];
}
type Listing = { page: number; pages: number; results: Row[] }

async function api<T>(query = '', options?: RequestInit) {
  const response = await fetch(endpoint + query, options)
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    const extra = data?.changes || data?.blockers || []
    throw new Error([data?.detail || `Không tải được dữ liệu (${response.status}).`, ...extra].join(' '))
  }
  return data as T
}

function Basis({ result }: { result: Preview }) {
  return <>
    <div className="qcw-section-heading"><div><h3>{result.sku} · {result.product_name}</h3>
      <p>{result.location} · {showDay(result.as_of)} · Đơn vị {result.unit}</p></div><Badge tone="warning">Yêu cầu nguồn POS đã xác minh</Badge></div>
    {result.blockers.length > 0 && <div className="qcw-message qcw-message--error" role="alert">
      <strong>Chưa thể lập đề xuất mua</strong><ul>{result.blockers.map(message => <li key={message}>{message}</li>)}</ul>
    </div>}
    {result.status === 'NO_SHORTAGE' && <p role="status">Đủ hàng trong kỳ. Không phát sinh đề xuất mua.</p>}
    {result.policy && <p>Kỳ mua {result.policy.lead_time_days} ngày, đến {showDay(result.purchase_due)} · MOQ lập kế hoạch {result.policy.minimum_order ? quantity(result.policy.minimum_order) : 'Chưa cấu hình'} · Bội lập kế hoạch {result.policy.pack_multiple ? quantity(result.policy.pack_multiple) : 'Theo bước lượng SKU'}</p>}
    {result.calculation && <dl className="qcw-metrics">{Object.entries(metrics).map(([key, label]) =>
      <div key={key}><dt>{label}</dt><dd>{quantity(result.calculation![key as keyof typeof metrics])} {result.unit}</dd></div>
    )}</dl>}
    {result.source?.stock && result.source.calculation && <p>Kho trung tâm có {quantity(result.source.stock.physical)} vật lý,
      { ' '}{quantity(result.source.stock.reserved)} giữ, {quantity(result.source.stock.quarantined)} cách ly,
      { ' '}{quantity(result.source.stock.ineligible_available)} khả dụng không đủ điều kiện,
      { ' '}{quantity(result.source.calculation.safety_stock)} tồn an toàn và {quantity(result.source.calculation.planned_demand)} nhu cầu kế hoạch.</p>}
    {result.basis.length > 0 && <div className="qcw-table-wrap"><table className="qcw-table">
      <thead><tr><th>Cửa hàng</th><th>Nguồn và kỳ dự báo</th><th>Nhu cầu</th><th>Tồn an toàn</th><th>Đủ hạn</th><th>Đang về trong kỳ</th><th>Thiếu hụt</th></tr></thead>
      <tbody>{result.basis.map(row => <tr key={row.store}><td>{row.store} · {row.location}</td>
        <td>{row.forecast ? `${row.forecast.source} · ${row.forecast.source_version} · đến ${row.forecast.window_end || 'chưa đủ kỳ'}` : 'Chưa có dự báo phù hợp'}</td>
        <td>{row.calculation ? quantity(row.calculation.lead_time_demand) : '—'}</td>
        <td>{row.policy ? quantity(row.policy.safety_stock) : '—'}</td>
        <td>{row.calculation ? quantity(row.calculation.available) : '—'}</td>
        <td>{row.calculation ? quantity(row.calculation.confirmed_incoming) : '—'}</td>
        <td>{row.calculation ? quantity(row.calculation.shortfall) : '—'}</td>
      </tr>)}</tbody></table></div>}
    <details><summary>Căn cứ và cách tính</summary>
      <p>Lượng cần mua = thiếu sau phân bổ + thiếu tồn an toàn trung tâm − PO đến trong kỳ, tối thiểu bằng 0. Lượng dương làm tròn lên theo MOQ và bội đóng gói hoặc bước lượng SKU.</p>
      {result.basis.flatMap(row => row.transfer_commitments.map(transfer => <p key={transfer.id}>
        {row.store} · {transfer.code} · {quantity(transfer.quantity)} · {transfer.estimated_arrival ? `Ngày đến ước tính ${showDay(transfer.estimated_arrival)}` : 'Chưa có ngày đến'} · {transfer.counted ? 'Được tính' : 'Không tính'}
      </p>))}
      {result.orders?.map(order => <p key={order.line_id}>
        PO {order.code} · {quantity(order.remaining)} còn về · {showDay(order.eta) || 'Chưa xác nhận ngày giao'} · {order.counted ? 'Được tính' : 'Không tính'}
      </p>)}
    </details>
  </>
}

export default function PurchaseReplenishment({ csrfToken }: { csrfToken: string }) {
  const [product, setProduct] = useState<Product | null>(null)
  const [list, setList] = useState<Listing | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [reason, setReason] = useState('')
  const [adjusted, setAdjusted] = useState('')
  const eventId = useRef('')
  const running = useRef(false)

  useEffect(() => {
    const controller = new AbortController()
    void api<Listing>('', { signal: controller.signal }).then(setList).catch(cause => {
      if (!controller.signal.aborted) setError(cause.message)
    })
    return () => controller.abort()
  }, [])

  async function run(work: () => Promise<void>) {
    if (running.current) return
    running.current = true
    setBusy(true); setError(''); setNotice('')
    try { await work() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không xử lý được yêu cầu.') }
    finally { running.current = false; setBusy(false) }
  }

  async function open(id: number) {
    const value = await api<Detail>(`&id=${id}`)
    setDetail(value); setReason(''); setAdjusted(value.snapshot.calculation?.proposed || '')
  }

  function confirm(value: Confirmation) {
    setError('')
    eventId.current = crypto.randomUUID()
    setConfirmation(value)
  }

  async function submit() {
    if (!confirmation) return
    await run(async () => {
      const result = await api<{ id: number }>('', {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ action: confirmation.action, event_id: eventId.current, data: confirmation.payload }),
      })
      setConfirmation(null); setPreview(null); setDetail(null)
      setNotice(`Đã ghi nhận thao tác cho đề xuất mua #${result.id}.`)
      await open(result.id)
      setList(await api<Listing>())
    })
  }

  function calculate(event: FormEvent) {
    event.preventDefault()
    if (!product) return
    setDetail(null); setPreview(null)
    void run(async () => setPreview(await api<Preview>('&' + new URLSearchParams({ preview: '1', sku: product.sku }))))
  }

  return <>
    <section className="qcw-panel">
      <h2>Đề xuất mua bổ sung</h2>
      <form className="qcw-toolbar" onSubmit={calculate}>
        <CatalogLookup label="SKU cần mua bổ sung" load={lookupReplenishmentProducts('')} value={product} disabled={busy} onChange={item => {
          if (item?.id !== product?.id) { setPreview(null); setError('') }
          setProduct(item)
        }} />
        <button className="qcw-button qcw-button--primary" disabled={busy || !product}>Xem trước lượng mua</button>
      </form>
      {busy && <p role="status">Đang xử lý…</p>}
      {error && !confirmation && <p className="qcw-message qcw-message--error" role="alert">{error}</p>}
      {notice && <p className="qcw-message qcw-message--success" role="status">{notice}</p>}
      {preview && <><Basis result={preview} />{preview.can_create ? <button className="qcw-button qcw-button--primary"
        disabled={busy} onClick={() => confirm({ title: 'Lập đề xuất mua?', label: 'Lưu đề xuất mua', action: 'create',
          description: 'Lưu căn cứ để quản lý xem xét. Chưa lập đơn mua.', payload: { sku: preview.sku } })}>Lập đề xuất mua</button>
        : preview.status === 'READY' && <p>Chưa có quyền lập đề xuất tại toàn bộ phạm vi.</p>}</>}
    </section>
    <section className="qcw-panel">
      <h2>{detail ? `Đề xuất mua #${detail.id}` : 'Hồ sơ đề xuất mua'}</h2>
      {detail ? <>
        <button className="qcw-button" disabled={busy} onClick={() => setDetail(null)}>Về danh sách mua bổ sung</button>
        <p><Badge>{states[detail.status]}</Badge> · {detail.created_by} lập lúc {dateTime(detail.created_at)}</p>
        {detail.previous_id && <button className="qcw-button" disabled={busy} onClick={() => void run(() => open(detail.previous_id!))}>
          Xem căn cứ trước #{detail.previous_id}</button>}
        <Basis result={detail.snapshot} />
        {detail.reviewed_by && detail.reviewed_at && <p>{detail.reviewed_by} quyết định lúc {dateTime(detail.reviewed_at)} ·
          {detail.accepted.quantity && ` Duyệt ${quantity(detail.accepted.quantity)} ${detail.snapshot.unit} ·`} {detail.reason}</p>}
        {detail.purchase_allocation && <div>
          <dl>
            <dt>Đã chấp nhận</dt><dd>{quantity(detail.purchase_allocation.approved)} {detail.snapshot.unit}</dd>
            <dt>Giữ trong PO chờ duyệt</dt><dd>{quantity(detail.purchase_allocation.draft)} {detail.snapshot.unit}</dd>
            <dt>Trong PO đã duyệt</dt><dd>{quantity(detail.purchase_allocation.committed)} {detail.snapshot.unit}</dd>
            <dt>Đã nhận (thuộc PO đã duyệt)</dt><dd>{quantity(detail.purchase_allocation.received)} {detail.snapshot.unit}</dd>
            {Number(detail.purchase_allocation.released) > 0 && <><dt>Hạn mức đã hoàn do đóng PO</dt><dd>{quantity(detail.purchase_allocation.released ?? '0')} {detail.snapshot.unit}</dd></>}
            <dt>Hạn mức còn lại</dt><dd>{quantity(detail.purchase_allocation.remaining)} {detail.snapshot.unit}</dd>
          </dl>
          {detail.purchase_allocation.needs_verification && <p role="status">Kỳ nhu cầu đã hết. Cần xác minh lại căn cứ trước khi lập PO mới.</p>}
          {detail.purchase_allocation.planning_note && <p role="status">{detail.purchase_allocation.planning_note}
            {' '}Cần xem xét lại phương án mua phần còn lại và đối chiếu điều kiện đặt hàng của nhà cung cấp.</p>}
          {detail.purchase_allocation.lines.length > 0 && <ul>{detail.purchase_allocation.lines.map(line =>
            <li key={line.code}>{line.code} · {quantity(line.quantity)} {detail.snapshot.unit} · {line.status === 'APPROVED' ? 'Đã duyệt' : 'Chờ duyệt'}
              {' · '}Đã nhận {quantity(line.received)} {detail.snapshot.unit}</li>
          )}</ul>}
        </div>}
        {detail.purchase_conflicts.length > 0 && <ul aria-label="Đề xuất có nhu cầu giao nhau">
          {detail.purchase_conflicts.map(reason => <li key={reason}>{reason}</li>)}</ul>}
        {detail.can_review ? <form className="qcw-form" onSubmit={event => {
          event.preventDefault()
          confirm({ title: 'Chấp nhận đề xuất mua?', label: 'Xác nhận lượng mua', action: 'accept',
            description: 'Ghi quyết định quản lý. Quy trình lập và duyệt PO thực hiện riêng.',
            payload: { id: detail.id, quantity: adjusted, reason } })
        }}>
          <Field label="Lượng mua chấp nhận" required value={adjusted} inputMode="decimal" onChange={event => setAdjusted(event.target.value)} />
          <Field label="Lý do quyết định" required maxLength={4000} value={reason} onChange={event => setReason(event.target.value)} />
          <div className="qcw-actions"><button className="qcw-button qcw-button--primary" disabled={busy || detail.purchase_conflicts.length > 0}>Chấp nhận đề xuất mua</button>
            <button type="button" className="qcw-button" disabled={busy || !reason.trim()} onClick={() => confirm({
              title: 'Từ chối đề xuất mua?', label: 'Xác nhận từ chối', action: 'reject', danger: true,
              description: 'Lưu quyết định từ chối và căn cứ trong hồ sơ.', payload: { id: detail.id, reason },
            })}>Từ chối đề xuất mua</button></div>
        </form> : detail.status === 'PENDING' && <p>Cần quản lý có quyền, khác người lập, để quyết định.</p>}
        {detail.can_refresh && <button className="qcw-button" disabled={busy} onClick={() => confirm({
          title: 'Tính lại căn cứ mua?', label: 'Tính lại đề xuất mua', action: 'refresh',
          description: 'Khi căn cứ thay đổi và vẫn còn thiếu, hệ thống lưu phiên bản mới để review.',
          payload: { id: detail.id },
        })}>Tính lại căn cứ</button>}
      </> : !list ? <p role="status">{error ? 'Chưa tải được danh sách.' : 'Đang tải hồ sơ…'}</p>
        : list.results.length ? <>
          <div className="qcw-table-wrap"><table className="qcw-table">
            <thead><tr><th>Mã</th><th>SKU</th><th>Ngày tính</th><th>Trạng thái</th><th>Chi tiết</th></tr></thead>
            <tbody>{list.results.map(row => <tr key={row.id}><td>#{row.id}</td><td>{row.sku}</td><td>{showDay(row.as_of)}</td>
              <td>{states[row.status]}</td><td><button className="qcw-button" disabled={busy}
                onClick={() => void run(() => open(row.id))}>Mở đề xuất mua #{row.id}</button></td></tr>)}</tbody>
          </table></div>
          <div className="qcw-actions">{[-1, 1].map(delta => <button key={delta} className="qcw-button"
            disabled={busy || list.page + delta < 1 || list.page + delta > list.pages}
            onClick={() => void run(async () => setList(await api<Listing>(`&page=${list.page + delta}`)))}>
            {delta < 0 ? 'Trang trước' : 'Trang sau'}</button>)}</div>
        </> : <Empty title="Chưa có đề xuất mua">Hồ sơ chỉ xuất hiện sau khi người có quyền lập đề xuất.</Empty>}
    </section>
    {confirmation && <ConfirmDialog confirmation={confirmation} busy={busy} error={error}
      onCancel={() => setConfirmation(null)} onConfirm={() => void submit()} />}
  </>
}

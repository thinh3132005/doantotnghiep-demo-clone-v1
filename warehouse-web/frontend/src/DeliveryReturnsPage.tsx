import { showDay } from './calendarDay'
import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ConfirmDialog, Empty, Field } from './qc/Controls'
import type { Confirmation } from './qc/types'
import { quantity, units } from './qc/workflow'
import './qc/qc.css'
import './transfers.css'

const endpoint = '/api/inventory/delivery-returns/'
const criteria = {
  sku: 'Đúng SKU', quantity: 'Đúng số lượng phần hàng', lot: 'Đúng mã lô', expiry: 'Hạn sử dụng',
  product_condition: 'Tình trạng sản phẩm', packaging: 'Bao bì / niêm phong',
}
type Row = { reference: string; order_ref: string; location: string; created_at: string }
type Listing = { results: Row[]; page: number; pages: number; count: number }
type Allocation = { lot_id: number; lot_code: string; expires_on: string | null; remaining: string }
type Line = { order_line_ref: string; sku: string; name: string; unit: string; expected: string; received: string;
  pending: string; reserved_for_qc: string; closed_shortage: string; allocations: Allocation[] }
type Receipt = { receipt_id: number; event_id: string; received_at: string; lines: { order_line_ref: string; lot_id: number;
  received: string; available: string; quarantined: string; discrepancy_ref: string | null }[] }
type Audit = { actor_id: number; recorded_at: string; reason: string; event_id: string }
type Decision = Audit & { line_ref?: string; lot_id?: number; verified_quantity?: string; outside_quantity?: string }
type Discrepancy = Audit & { kind: keyof typeof discrepancyKinds; observed_sku: string; observed_lot: string;
  quantity: string; unit: string; holding_location: string; status: keyof typeof discrepancyStates;
  can_verify: boolean; decision: Decision | null }
type Closure = Audit & { line_ref: string; received: string; closed_shortage: string }
type Detail = Row & { can_receive: boolean; can_reconcile: boolean; lines: Line[]; receipts: Receipt[];
  discrepancies: Discrepancy[]; closures: Closure[]; reconciliation_events: string[] }
const discrepancyKinds = { EXCESS: 'Thừa hàng', WRONG_SKU: 'Sai SKU', UNKNOWN_LOT: 'Chưa rõ lô' }
const discrepancyStates = { PENDING_REVIEW: 'Giữ ngoài sổ · Chờ xác minh', READY_FOR_QC: 'Giữ ngoài sổ · Chờ QC',
  RESOLVED_OUTSIDE: 'Đã xử lý ngoài sổ', RECEIVED: 'Đã kiểm tra và ghi nhận tồn' }
const dateTime = (value: string) => new Date(value).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })
type Portion = { key: number; allocation_id: string; quantity: string; checks: Record<string, string>; packaging_na_reason: string }
const blankPortion = (key: number): Portion => ({ key, allocation_id: '', quantity: '', checks: {}, packaging_na_reason: '' })

class RequestError extends Error {
  readonly status: number

  constructor(message: string, status: number) {
    super(message)
    this.status = status
  }
}

type PendingReceipt = { digest: string; eventId: string }
const pendingKey = (reference: string) => `inventory.counterReceipt:${reference}`

function readPending(reference: string): PendingReceipt | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(pendingKey(reference)) ?? 'null')
    return typeof value?.digest === 'string' && typeof value?.eventId === 'string' ? value : null
  } catch {
    return null
  }
}

function clearPending(reference: string) {
  try { sessionStorage.removeItem(pendingKey(reference)) } catch { /* Receipt history remains authoritative. */ }
}

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const response = await fetch(url, options)
  const body = await response.json().catch(() => null)
  if (!response.ok) throw new RequestError(body?.detail || `Không thể thực hiện yêu cầu (${response.status}).`, response.status)
  if (body === null) throw new Error('Phản hồi máy chủ không hợp lệ.')
  return body as T
}

function ReceiptForm({ detail, onAction, busy, version }: {
  detail: Detail; onAction: (action: Confirmation) => void; busy: boolean; version: number
}) {
  const [portions, setPortions] = useState([blankPortion(0)])
  const nextKey = useRef(1)
  const [reason, setReason] = useState('')
  const previousVersion = useRef(version)
  useEffect(() => {
    if (previousVersion.current === version) return
    previousVersion.current = version
    setPortions([blankPortion(nextKey.current++)])
    setReason('')
  }, [version])
  const normalChoices = detail.lines.filter(line => units(line.pending) > units(line.reserved_for_qc)).flatMap(line =>
    line.allocations.filter(lot => units(lot.remaining) > 0n).map(lot => ({
      ...lot, line, key: JSON.stringify([line.order_line_ref, lot.lot_id]), verified: undefined,
    })))
  const verifiedChoices = detail.discrepancies.flatMap(record => {
    const decision = record.decision
    if (record.status !== 'READY_FOR_QC' || !decision) return []
    const line = detail.lines.find(row => row.order_line_ref === decision.line_ref)
    const lot = line?.allocations.find(row => row.lot_id === decision.lot_id)
    return line && lot ? [{ ...lot, line, key: record.event_id, verified: record }] : []
  })
  const choices = [...normalChoices, ...verifiedChoices]
  if (!choices.length) return <p className="qcw-muted">Không còn lượng chờ để thực nhận theo lô đã xuất.</p>
  function update(key: number, change: Partial<Portion>) {
    setPortions(old => old.map(portion => portion.key === key ? { ...portion, ...change } : portion))
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    const selected = portions.map(portion => {
      const lot = choices.find(choice => choice.key === portion.allocation_id)
      if (!lot) return null
      return { line_ref: lot.line.order_line_ref, lot_id: lot.lot_id, quantity: portion.quantity,
        checks: portion.checks, packaging_na_reason: portion.packaging_na_reason,
        ...(lot.verified ? { discrepancy_ref: lot.verified.event_id } : {}) }
    })
    if (selected.some(row => row === null)) return
    onAction({ title: 'Ghi đợt nhận trả?', description: 'Máy chủ đối chiếu giao dịch gốc, lượng và checklist. Hàng không đạt vào tồn cách ly.',
      action: 'receive_counter', label: 'Ghi thực nhận', payload: { reason, portions: selected } })
  }
  return <form className="qcw-form" onSubmit={submit}>
    {portions.map((portion, index) => {
      const verified = choices.find(choice => choice.key === portion.allocation_id)?.verified
      return <fieldset className="qcw-form qcw-record-detail" key={portion.key} disabled={busy}>
      <legend>Phần hàng {index + 1}</legend>
      <div className="qcw-form qcw-form--columns">
        <label className="qcw-field"><span>Lô đã xuất</span><select required value={portion.allocation_id}
          onChange={event => {
            const selected = choices.find(choice => choice.key === event.target.value)
            update(portion.key, { allocation_id: event.target.value, quantity: selected?.verified?.decision?.verified_quantity ?? '',
              checks: {}, packaging_na_reason: '' })
          }}>
          <option value="">Chọn lô</option>{choices.filter(choice => !choice.verified || choice.key === portion.allocation_id ||
            !portions.some(row => row.allocation_id === choice.key)).map(lot => <option key={lot.key} value={lot.key}>
            {lot.verified ? `Sai lệch đã xác minh · ${discrepancyKinds[lot.verified.kind]} · ` : ''}
            {lot.line.order_line_ref} · {lot.line.sku} · {lot.lot_code || `#${lot.lot_id}`} · {showDay(lot.expires_on) || 'Chưa có ngày hạn'} · {quantity(lot.verified?.decision?.verified_quantity ?? lot.remaining)} {lot.line.unit}
          </option>)}
        </select></label>
        <Field label="Lượng thực nhận" required inputMode="decimal" value={portion.quantity} disabled={!!verified}
          onChange={event => update(portion.key, { quantity: event.target.value })} />
        {Object.entries(criteria).map(([key, label]) => <label className="qcw-field" key={key}><span>{label}</span>
          <select required value={portion.checks[key] || ''} onChange={event => update(portion.key, { checks: { ...portion.checks, [key]: event.target.value } })}>
            <option value="">Chưa kiểm tra</option><option value="PASS">Đạt</option><option value="FAIL">Không đạt</option>
            {(key === 'expiry' || key === 'packaging') && <option value="NA">Không áp dụng</option>}
          </select></label>)}
        {portion.checks.packaging === 'NA' && <Field label="Lý do không áp dụng bao bì" required value={portion.packaging_na_reason}
          onChange={event => update(portion.key, { packaging_na_reason: event.target.value })} />}
      </div>
      {portions.length > 1 && <button type="button" className="qcw-button" onClick={() => setPortions(old => old.filter(row => row.key !== portion.key))}>Bỏ phần này</button>}
    </fieldset>})}
    <Field label="Căn cứ kiểm tra" required disabled={busy} value={reason} onChange={event => setReason(event.target.value)} />
    <div className="qcw-actions"><button type="button" className="qcw-button" disabled={busy}
      onClick={() => { const portion = blankPortion(nextKey.current++); setPortions(old => [...old, portion]) }}>Thêm phần hàng</button>
    <button className="qcw-button qcw-button--primary" disabled={busy}>Ghi đợt nhận</button></div>
  </form>
}

function ObservationForm({ onAction, busy }: { onAction: (action: Confirmation) => void; busy: boolean }) {
  return <details className="qcw-record-detail">
    <summary>Ghi nhận hàng giữ ngoài sổ</summary>
    <form className="qcw-form" onSubmit={event => {
      event.preventDefault()
      onAction({ action: 'record_discrepancy', title: 'Ghi nhận sai lệch?', label: 'Ghi sai lệch',
        description: 'Hàng tiếp tục giữ tại vị trí đã nhập, chờ quản lý xác minh. Số dư kho giữ nguyên.',
        payload: Object.fromEntries(new FormData(event.currentTarget)) })
    }}>
      <fieldset className="qcw-form qcw-form--columns" disabled={busy}>
        <label className="qcw-field"><span>Loại sai lệch</span><select name="kind" required defaultValue="">
          <option value="">Chọn loại sai lệch</option>
          {Object.entries(discrepancyKinds).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
        <Field label="SKU hoặc nhãn quan sát" name="observed_sku" required maxLength={128} />
        <Field label="Mã lô quan sát" name="observed_lot" maxLength={128} />
        <Field label="Lượng giữ ngoài sổ" name="quantity" required inputMode="decimal" />
        <Field label="Đơn vị quan sát" name="unit" required maxLength={64} />
        <Field label="Vị trí giữ hàng" name="holding_location" required maxLength={255} />
        <Field label="Căn cứ sai lệch" name="reason" required maxLength={4000} />
      </fieldset>
      <button className="qcw-button qcw-button--primary" disabled={busy}>Tiếp tục ghi sai lệch</button>
    </form>
  </details>
}

function DiscrepancyReview({ record, lines, busy, onAction }: {
  record: Discrepancy; lines: Line[]; busy: boolean; onAction: (action: Confirmation) => void
}) {
  const [decision, setDecision] = useState('VERIFY')
  const choices = lines.filter(line => units(line.pending) > units(line.reserved_for_qc)).flatMap(line =>
    line.allocations.filter(lot => units(lot.remaining) > 0n).map(lot => ({
      line, lot, value: JSON.stringify([line.order_line_ref, lot.lot_id]),
    })))
  return <details>
    <summary>Xác minh sai lệch</summary>
    <form className="qcw-form" onSubmit={event => {
      event.preventDefault()
      const form = new FormData(event.currentTarget)
      const choice = choices.find(row => row.value === form.get('allocation'))
      if (decision === 'VERIFY' && !choice) return
      const payload = { discrepancy_ref: record.event_id, decision, reason: form.get('reason'),
        ...(decision === 'VERIFY' && choice ? {
          line_ref: choice.line.order_line_ref, lot_id: choice.lot.lot_id, quantity: form.get('quantity'),
        } : {}) }
      onAction({ action: 'verify_discrepancy', title: 'Ghi kết quả xác minh?', label: 'Xác nhận kết quả',
        description: 'Phần được xác minh tiếp tục giữ ngoài sổ cho đến khi thực nhận có checklist QC.',
        payload })
    }}>
      <fieldset className="qcw-form qcw-form--columns" disabled={busy}>
        <label className="qcw-field"><span>Kết quả xác minh</span><select value={decision} onChange={event => setDecision(event.target.value)}>
          <option value="VERIFY">Xác minh phần hàng để kiểm tra QC</option>
          <option value="KEEP_OUTSIDE">Kết thúc xử lý ngoài sổ</option>
        </select></label>
        {decision === 'VERIFY' && <>
          <label className="qcw-field"><span>Dòng và lô đối chiếu</span><select required name="allocation" defaultValue="">
            <option value="">Chọn lô đã bán</option>
            {choices.map(({ line, lot, value }) => <option key={value} value={value}>
              {line.order_line_ref} · {line.sku} · {lot.lot_code || `#${lot.lot_id}`} · {quantity(lot.remaining)} {line.unit}
            </option>)}
          </select></label>
          <Field label="Lượng xác minh" name="quantity" required inputMode="decimal" defaultValue={quantity(record.quantity)} />
        </>}
        <Field label="Căn cứ xác minh và cách xử lý phần còn lại" name="reason" required maxLength={4000} />
      </fieldset>
      <button className="qcw-button qcw-button--primary" disabled={busy}>Tiếp tục xác minh</button>
    </form>
  </details>
}

export default function DeliveryReturnsPage({ csrfToken }: { csrfToken: string }) {
  const [listing, setListing] = useState<Listing | null>(null)
  const [detail, setDetail] = useState<Detail | null>(null)
  const [search, setSearch] = useState('')
  const [activeSearch, setActiveSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [unsynced, setUnsynced] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [confirmation, setConfirmation] = useState<Confirmation | null>(null)
  const [initialLoading, setInitialLoading] = useState(true)
  const [receiptVersion, setReceiptVersion] = useState(0)
  const running = useRef(false)

  useEffect(() => {
    const abort = new AbortController()
    void request<Listing>(endpoint, { signal: abort.signal }).then(setListing).catch(cause => {
      if (!abort.signal.aborted) setError(String(cause.message))
    }).finally(() => { if (!abort.signal.aborted) setInitialLoading(false) })
    return () => abort.abort()
  }, [])

  async function load(query: string, page = 1, ref?: string) {
    if (running.current) return
    running.current = true
    setError(''); setNotice(''); setBusy(true)
    try {
      if (ref) {
        const updated = await request<Detail>(endpoint + '?' + new URLSearchParams({ ref }))
        const pending = readPending(ref)
        if (pending && (updated.receipts.some(receipt => receipt.event_id === pending.eventId) ||
          updated.reconciliation_events.includes(pending.eventId))) {
          clearPending(ref)
          setNotice('Đã tìm thấy thao tác ghi trước đó trong lịch sử.')
        }
        setDetail(updated)
      } else {
        setListing(await request<Listing>(endpoint + '?' + new URLSearchParams({ q: query, page: String(page) })))
        setActiveSearch(query); setDetail(null)
      }
      setUnsynced(false)
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Không tải được hồ sơ.')
    } finally { running.current = false; setBusy(false) }
  }

  async function confirm() {
    if (running.current || !confirmation || !detail || unsynced) return
    running.current = true
    setBusy(true); setError(''); setNotice('')
    const { action, payload } = confirmation
    const data = { return_ref: detail.reference, stock_location_code: detail.location, ...payload }
    try {
      const bytes = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify({ action, data })))
      const digest = Array.from(new Uint8Array(bytes), value => value.toString(16).padStart(2, '0')).join('')
      const pending = readPending(detail.reference)
      if (pending && pending.digest !== digest) {
        throw new Error('Còn yêu cầu chưa rõ kết quả. Làm mới để đối chiếu lịch sử hoặc gửi lại đúng nội dung trước đó.')
      }
      const eventId = pending?.eventId ?? crypto.randomUUID()
      sessionStorage.setItem(pendingKey(detail.reference), JSON.stringify({ digest, eventId }))
      await request(endpoint, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ action, event_id: eventId, data }) })
      clearPending(detail.reference)
      setConfirmation(null); setNotice('Máy chủ đã ghi nhận thao tác.')
      setReceiptVersion(old => old + 1)
      try {
        setDetail(await request<Detail>(endpoint + '?' + new URLSearchParams({ ref: detail.reference })))
      } catch {
        setUnsynced(true)
        setError('Thao tác đã được ghi. Tải lại hồ sơ trước khi ghi tiếp.')
      }
    } catch (cause) {
      if (cause instanceof RequestError && [400, 403, 404, 409, 410].includes(cause.status)) {
        clearPending(detail.reference)
      }
      setError(cause instanceof Error ? cause.message : 'Không ghi được thao tác.')
    } finally { running.current = false; setBusy(false) }
  }

  function propose(value: Confirmation) { setError(''); setConfirmation(value) }
  const disabled = busy || unsynced
  return <div className="qc-workspace transfers-workspace">
    <header className="qcw-header"><div><div className="qcw-eyebrow">KHO / HÀNG TRẢ</div><h1>Hàng trả tại quầy</h1>
      <p>Đối chiếu giao dịch bán, thực nhận theo lô và kiểm tra hàng trả.</p></div>
      <button className="qcw-button" disabled={busy || initialLoading} onClick={() => void load(activeSearch, listing?.page, detail?.reference)}>Làm mới</button>
    </header>
    {error && <div className="qcw-message qcw-message--error" role="alert">{error}</div>}
    {notice && <div className="qcw-message qcw-message--success" role="status">{notice}</div>}
    {!detail ? <section className="qcw-panel">
      <form className="qcw-toolbar" onSubmit={event => { event.preventDefault(); void load(search) }}>
        <Field label="Mã hồ sơ hoặc giao dịch bán" value={search} onChange={event => setSearch(event.target.value)} />
        <button className="qcw-button" disabled={busy || initialLoading}>Tìm kiếm</button>
      </form>
      {!listing ? <p role="status">{error ? 'Chưa tải được danh sách.' : 'Đang tải danh sách…'}</p> : !listing.results.length ?
        <Empty title="Chưa có hồ sơ phù hợp">Hồ sơ xuất hiện sau khi Bán hàng gửi sự kiện chờ nhận.</Empty> : <>
        <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Hồ sơ</th><th>Giao dịch bán</th><th>Điểm nhận</th><th>Ngày mở</th><th>Chi tiết</th></tr></thead>
          <tbody>{listing.results.map(row => <tr key={row.reference}><td>{row.reference}</td><td>{row.order_ref}</td><td>{row.location}</td>
            <td>{new Date(row.created_at).toLocaleDateString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</td>
            <td><button className="qcw-button" disabled={busy} onClick={() => void load(activeSearch, listing.page, row.reference)}>Mở hồ sơ</button></td>
          </tr>)}</tbody></table></div>
        <div className="qcw-pagination"><span>{listing.count} hồ sơ · Trang {listing.page}/{listing.pages}</span>
          <button className="qcw-button" disabled={busy || listing.page <= 1} onClick={() => void load(activeSearch, listing.page - 1)}>← Trước</button>
          <button className="qcw-button" disabled={busy || listing.page >= listing.pages} onClick={() => void load(activeSearch, listing.page + 1)}>Sau →</button>
        </div></>}
    </section> : <>
      <section className="qcw-panel">
        <div className="qcw-section-heading"><div><h2>{detail.reference}</h2><p>Giao dịch {detail.order_ref} · {detail.location}</p></div>
          <button className="qcw-button" disabled={busy} onClick={() => { setDetail(null); setError(''); setNotice('') }}>← Danh sách</button></div>
        <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Dòng / SKU</th><th>Dự kiến</th><th>Đã nhận</th><th>Còn chờ</th><th>Đã đóng thiếu</th></tr></thead>
          <tbody>{detail.lines.map(line => <tr key={line.order_line_ref}><td><strong>{line.sku} · {line.name}</strong><small>{line.order_line_ref} · {line.unit}</small></td>
            <td>{quantity(line.expected)}</td><td>{quantity(line.received)}</td><td>{quantity(line.pending)}
              {units(line.reserved_for_qc) > 0n && <small>{quantity(line.reserved_for_qc)} chờ QC ngoài sổ</small>}</td>
            <td>{quantity(line.closed_shortage)}</td>
          </tr>)}</tbody></table></div>
      </section>
      {detail.can_receive && <section className="qcw-panel"><h2>Thực nhận và kiểm tra</h2>
        <ReceiptForm key={detail.reference} detail={detail} onAction={propose} busy={disabled} version={receiptVersion} /></section>}
      <section className="qcw-panel"><h2>Sai lệch hàng trả</h2>
        <p className="qcw-muted">Hàng giữ ngoài sổ chỉ vào khả dụng hoặc cách ly sau khi xác minh và hoàn tất QC.</p>
        {detail.can_receive && <ObservationForm key={`${detail.reference}:${receiptVersion}`} onAction={propose} busy={disabled} />}
        {!detail.discrepancies.length && <p className="qcw-muted">Chưa có sai lệch được ghi nhận.</p>}
        {detail.discrepancies.map(record => <div key={record.event_id} className="qcw-record-detail">
          <strong>{discrepancyKinds[record.kind]} · {discrepancyStates[record.status]}</strong>
          <p>{record.observed_sku}{record.observed_lot && ` · Lô ${record.observed_lot}`} · {quantity(record.quantity)} {record.unit} · {record.holding_location}</p>
          <small>{dateTime(record.recorded_at)} · Người ghi #{record.actor_id} · {record.reason}</small>
          {record.decision && <p>{dateTime(record.decision.recorded_at)} · Người xác minh #{record.decision.actor_id}
            {record.decision.verified_quantity && ` · Xác minh ${quantity(record.decision.verified_quantity)} ${record.unit} · Còn ngoài sổ ${quantity(record.decision.outside_quantity ?? '0')} ${record.unit}`}
            {' · '}{record.decision.reason}</p>}
          {record.can_verify && <DiscrepancyReview record={record} lines={detail.lines} onAction={propose} busy={disabled} />}
        </div>)}
      </section>
      {(detail.can_reconcile || detail.closures.length > 0) && <section className="qcw-panel"><h2>Đóng phần chưa nhận</h2>
        {detail.can_reconcile && detail.lines.filter(line => units(line.pending) > 0n).map(line =>
          <form className="qcw-record-detail qcw-form" key={line.order_line_ref} onSubmit={event => {
            event.preventDefault()
            const reason = new FormData(event.currentTarget).get('reason')
            propose({ action: 'close_shortage', title: 'Đóng phần chưa nhận?', label: 'Duyệt đóng thiếu',
              description: `Đóng ${quantity(line.pending)} ${line.unit} còn chờ của dòng ${line.order_line_ref}. Số dư kho giữ nguyên.`,
              payload: { line_ref: line.order_line_ref, quantity: line.pending, reason } })
          }}>
            <strong>{line.order_line_ref} · {line.sku} · {quantity(line.pending)} {line.unit} còn chờ</strong>
            {units(line.reserved_for_qc) > 0n ? <p className="qcw-muted">Hoàn tất QC phần đã xác minh trước khi đóng thiếu.</p> :
              <><Field label={`Lý do đóng thiếu dòng ${line.order_line_ref}`} name="reason" required maxLength={4000} disabled={disabled} />
                <button className="qcw-button" disabled={disabled}>Đóng thiếu dòng {line.order_line_ref}</button></>}
          </form>)}
        {!detail.closures.length && <p className="qcw-muted">Chưa có dòng đóng thiếu.</p>}
        {detail.closures.map(row => <div className="qcw-record-detail" key={row.event_id}>
          <strong>{row.line_ref} · Đã nhận {quantity(row.received)} · Đã đóng thiếu {quantity(row.closed_shortage)}</strong>
          <p>{dateTime(row.recorded_at)} · Người duyệt #{row.actor_id} · {row.reason}</p>
        </div>)}
      </section>}
      <section className="qcw-panel"><h2>Lịch sử thực nhận</h2>
        {!detail.receipts.length && <p className="qcw-muted">Chưa có đợt nhận.</p>}
        {detail.receipts.map(receipt => <div key={receipt.receipt_id} className="qcw-record-detail"><strong>Đợt #{receipt.receipt_id} · {dateTime(receipt.received_at)}</strong>
          <ul>{receipt.lines.map((line, index) => <li key={index}>{line.order_line_ref} · Lô #{line.lot_id} · Nhận {quantity(line.received)} · Khả dụng {quantity(line.available)} · Cách ly {quantity(line.quarantined)}{line.discrepancy_ref && ' · Từ sai lệch đã xác minh'}</li>)}</ul></div>)}
      </section>
    </>}
    {confirmation && <ConfirmDialog confirmation={confirmation} busy={busy} error={error} onCancel={() => setConfirmation(null)} onConfirm={() => void confirm()} />}
  </div>
}

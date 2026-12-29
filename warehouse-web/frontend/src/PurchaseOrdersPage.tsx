import { WarehouseDate } from './WarehouseDate'
import { showDay } from './calendarDay'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import PurchaseClosurePanel, { type PurchaseClosure } from './PurchaseClosurePanel'
import SupplierPriceManagement from './SupplierPriceManagement'
import CatalogLookup from './catalog/CatalogLookup'
import { lookupSuppliers, type Supplier } from './catalog/suppliers'
import { productUnitLabel, selectPurchaseProduct, updatePurchaseLine } from './catalog/lookup'
import { lookupPurchaseProducts, type Product } from './catalog/productDirectory'

type OrderLine = { sku: string; product_name: string; unit: string; quantity: string; unit_price: string; line_total: string; price_version_id: number; purchase_proposal_id: number | null }
type SendAttempt = { attempt_number: number; status: 'SENDING' | 'SENT' | 'FAILED' | 'UNKNOWN'; recipient_email: string; sent_by: string; started_at: string; completed_at: string | null; failure_detail: string; message_id: string }
type SupplierResponse = { response_text: string; expected_delivery_date: string | null; recorded_by: string; recorded_at: string }
type Order = { code: string; supplier_code: string; supplier_name: string; supplier_email: string; supplier_phone: string; supplier_address: string; destination_code: string; destination_name: string; destination_address: string; status: 'DRAFT' | 'APPROVED'; created_by: string; created_at: string; approved_by: string | null; approved_at: string | null; requested_delivery_date: string | null; notes: string; total_value: string; send_status: 'NOT_SENT' | SendAttempt['status']; send_attempts: SendAttempt[]; supplier_responses: SupplierResponse[]; lines: OrderLine[] }
type Data = { can_create: boolean; can_approve: boolean; can_send: boolean; can_create_price: boolean; can_approve_price: boolean; results: (Order & { closure?: PurchaseClosure })[] }
type DraftLine = { id: number; product: Product | null; priceId: string; quantity: string; proposalId: string }
const emptyLine: DraftLine = { id: 0, product: null, priceId: '', quantity: '', proposalId: '' }

async function readError(response: Response) {
  const payload = await response.json().catch(() => ({})) as { detail?: string }
  return payload.detail || `Yêu cầu thất bại (${response.status}).`
}

async function loadOrders(signal: AbortSignal): Promise<Data> {
  const response = await fetch('/api/inventory/purchase-orders/?include_options=0', { credentials: 'same-origin', signal })
  if (!response.ok) throw new Error(await readError(response))
  return response.json() as Promise<Data>
}

export default function PurchaseOrdersPage({ csrfToken, username }: { csrfToken: string; username: string }) {
  const [data, setData] = useState<Data | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [code, setCode] = useState('')
  const [supplier, setSupplier] = useState<Supplier | null>(null)
  const supplierCode = supplier?.code
  const productLookup = useMemo(() => lookupPurchaseProducts(supplierCode ?? ''), [supplierCode])
  const nextLine = useRef(1)
  const [reason, setReason] = useState('')
  const [requestedDeliveryDate, setRequestedDeliveryDate] = useState('')
  const [notes, setNotes] = useState('')
  const [approvalReason, setApprovalReason] = useState('')
  const [responseCode, setResponseCode] = useState('')
  const [responseText, setResponseText] = useState('')
  const [expectedDeliveryDate, setExpectedDeliveryDate] = useState('')
  const [lines, setLines] = useState<DraftLine[]>([emptyLine])
  const lineSupplier = useRef<string | undefined>(undefined)
  const [activeTab, setActiveTab] = useState<'orders' | 'prices'>('orders')
  const draftDirty = Boolean(code || reason || requestedDeliveryDate || notes
    || lines.some(line => line.priceId || line.quantity || line.proposalId))

  useEffect(() => {
    if (!draftDirty) return
    function preventDiscard(event: BeforeUnloadEvent) {
      event.preventDefault()
    }
    window.addEventListener('beforeunload', preventDiscard)
    return () => window.removeEventListener('beforeunload', preventDiscard)
  }, [draftDirty])

  useEffect(() => {
    const controller = new AbortController()
    loadOrders(controller.signal)
      .then(result => {
        setData(result)
        if (!result.can_create && !result.can_approve && !result.can_send) setActiveTab('prices')
      })
      .catch(cause => { if (cause.name !== 'AbortError') setError(cause instanceof Error ? cause.message : 'Không tải được PO.') })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [])

  function supplierChanged(item: Supplier | null) {
    setSupplier(item)
    if (item && item.code !== lineSupplier.current) {
      setLines([emptyLine])
      lineSupplier.current = item.code
    }
  }

  function updateLine(id: number, values: Partial<DraftLine>) {
    setLines(current => updatePurchaseLine(current, id, () => values))
  }

  function setLineProduct(id: number, product: Product | null) {
    setLines(current => updatePurchaseLine(current, id, line => selectPurchaseProduct(product, line.product, line.proposalId)))
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!data || !supplierCode) return
    setBusy(true); setError(''); setNotice('')
    try {
      const orderLines = lines.map(line => {
        const price = line.product?.prices?.find(candidate => candidate.id === Number(line.priceId))
        if (!line.product || !price) throw new Error('Chọn SKU và phiên bản giá cho mỗi dòng.')
        const proposalId = line.proposalId.trim()
        if (proposalId && (!/^[1-9][0-9]*$/.test(proposalId) || !Number.isSafeInteger(Number(proposalId)))) {
          throw new Error('Nhập mã đề xuất mua hợp lệ, chỉ gồm chữ số.')
        }
        return {
          sku: line.product.sku, quantity: line.quantity, price_version_id: price.id,
          purchase_proposal_id: proposalId ? Number(proposalId) : null,
        }
      })
      const response = await fetch('/api/inventory/purchase-orders/', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ code: code.trim(), supplier_code: supplierCode, lines: orderLines, reason: reason.trim(), requested_delivery_date: requestedDeliveryDate || null, notes: notes.trim() }),
      })
      if (!response.ok) throw new Error(await readError(response))
      const created = await response.json() as Order
      setData(current => current ? { ...current, results: [created, ...current.results.filter(order => order.code !== created.code)].slice(0, 50) } : current)
      setCode(''); setReason(''); setNotes(''); setRequestedDeliveryDate(''); setLines([emptyLine])
      setNotice('Đã lập PO chờ duyệt và ghi nhật ký.')
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không lập được PO.') }
    finally { setBusy(false) }
  }

  async function approve(orderCode: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch(`/api/inventory/purchase-orders/${encodeURIComponent(orderCode)}/approve/`, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ reason: approvalReason.trim() }),
      })
      if (!response.ok) throw new Error(await readError(response))
      const approved = await response.json() as Order
      setData(current => current ? { ...current, results: current.results.map(order => order.code === approved.code ? approved : order) } : current)
      setApprovalReason('')
      setNotice(`Đã duyệt PO ${orderCode} và ghi nhật ký.`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không duyệt được PO.') }
    finally { setBusy(false) }
  }

  async function send(orderCode: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch(`/api/inventory/purchase-orders/${encodeURIComponent(orderCode)}/send/`, {
        method: 'POST', credentials: 'same-origin', headers: { 'X-CSRFToken': csrfToken },
      })
      if (!response.ok) throw new Error(await readError(response))
      const result = await response.json() as Order
      setData(current => current ? { ...current, results: current.results.map(order => order.code === result.code ? result : order) } : current)
      setNotice(result.send_status === 'SENT' ? `Đã gửi PO ${orderCode} vào hộp thư thử nghiệm.` : `Lần gửi PO ${orderCode} chưa thành công; xem trạng thái và lịch sử bên dưới.`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không gửi được PO.') }
    finally { setBusy(false) }
  }

  async function recordResponse(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!responseCode) return
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch(`/api/inventory/purchase-orders/${encodeURIComponent(responseCode)}/supplier-responses/`, {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ response_text: responseText.trim(), expected_delivery_date: expectedDeliveryDate || null }),
      })
      if (!response.ok) throw new Error(await readError(response))
      const result = await response.json() as Order
      setData(current => current ? { ...current, results: current.results.map(order => order.code === result.code ? result : order) } : current)
      setResponseCode(''); setResponseText(''); setExpectedDeliveryDate('')
      setNotice(`Đã ghi nhận phản hồi nhà cung cấp cho PO ${result.code}.`)
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không ghi nhận được phản hồi.') }
    finally { setBusy(false) }
  }

  function focusResponseForm(orderCode: string) {
    if (responseCode !== orderCode) {
      setResponseCode(orderCode)
      setResponseText('')
      setExpectedDeliveryDate('')
    }
  }

  const formatMoney = (value: string) => `${new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 6 }).format(Number(value))} ₫`
  const statusLabel = (status: SendAttempt['status'] | 'NOT_SENT') => ({
    NOT_SENT: 'Chưa gửi', SENDING: 'Đang gửi', SENT: 'Đã gửi', FAILED: 'Gửi thất bại', UNKNOWN: 'Chưa xác định kết quả',
  })[status]

  const canViewSuppliers = Boolean(data?.can_create || data?.can_approve || data?.can_create_price || data?.can_approve_price)
  return <>
    <div className="content-heading"><div><p className="page-eyebrow">VẬN HÀNH KHO</p><h1>Mua hàng cấp chuỗi</h1><p className="page-description">Quản lý nhà cung cấp, phiên bản bảng giá đã duyệt và đơn mua hàng có dấu vết người lập/người duyệt.</p></div></div>
    {(data?.can_create || data?.can_approve || data?.can_send || data?.can_create_price || data?.can_approve_price) && <div className="purchase-tabs" role="tablist" aria-label="Nghiệp vụ mua hàng">
      {(data.can_create || data.can_approve || data.can_send) && <button type="button" role="tab" aria-selected={activeTab === 'orders'} className={activeTab === 'orders' ? 'is-active' : ''} onClick={() => setActiveTab('orders')}>Đơn mua hàng</button>}
      {(data.can_create_price || data.can_approve_price) && <button type="button" role="tab" aria-selected={activeTab === 'prices'} className={activeTab === 'prices' ? 'is-active' : ''} onClick={() => setActiveTab('prices')}>Bảng giá</button>}
    </div>}
    {canViewSuppliers && <p><a className="secondary-button" href="/warehouse/catalog/suppliers">Danh mục nhà cung cấp</a></p>}
    {error && <p className="alert-message" role="alert">{error}</p>}
    {notice && <p className="access-success" role="status">{notice}</p>}
    {busy && <p className="ledger-status" role="status">Đang xử lý dữ liệu PO…</p>}
    {activeTab === 'prices' && data && (data.can_create_price || data.can_approve_price)
      ? <SupplierPriceManagement csrfToken={csrfToken} username={username} />
      : <>
    {data?.can_create && <section className="surface-panel access-panel" aria-label="Lập PO"><div className="panel-title"><div><p className="section-kicker">MUA HÀNG CẤP CHUỖI</p><h2>Lập PO chờ duyệt</h2></div></div>
      <form className="po-form" onSubmit={create}>
        <label>Mã PO<input required disabled={busy} value={code} onChange={event => setCode(event.target.value)} placeholder="Ví dụ: PO-2026-01" /></label>
        <CatalogLookup label="Nhà cung cấp" load={lookupSuppliers} value={supplier} onChange={supplierChanged} disabled={busy}
          details={item => <span>{[item.contact_name, item.email, item.phone].filter(Boolean).join(' · ')}</span>} />
        <WarehouseDate label="Ngày giao yêu cầu" disabled={busy} value={requestedDeliveryDate} onValue={day => setRequestedDeliveryDate(day)} />
        <label className="po-reason">Ghi chú gửi nhà cung cấp<textarea disabled={busy} rows={2} value={notes} onChange={event => setNotes(event.target.value)} maxLength={4000} /></label>
        {!supplierCode && lines.some(line => line.priceId || line.quantity || line.proposalId) && <p className="po-reason">Chọn lại nhà cung cấp trước để tiếp tục các dòng đang nhập. Chọn nhà cung cấp khác sẽ bỏ các dòng đó.</p>}
        {supplierCode && <p className="po-reason">Gõ mã hoặc tên SKU rồi nhấn Enter, hoặc bấm Tra cứu. Chỉ hiện SKU có bước số lượng và giá đã duyệt còn hiệu lực của nhà cung cấp này vào ngày lập đơn. Giá chờ duyệt chưa dùng được.</p>}
        {supplierCode && lines.map((line, index) => <div className="po-line" key={`${supplierCode}:${line.id}`}>
          <CatalogLookup label={`SKU dòng ${index + 1}`} load={productLookup} value={line.product} disabled={busy}
            details={productUnitLabel} onChange={product => setLineProduct(line.id, product)} />
          <label>Phiên bản giá<select required disabled={busy || !line.product}
            value={line.priceId} onChange={event => updateLine(line.id, { priceId: event.target.value })}>
            <option value="">Chọn giá nguồn</option>
            {line.product?.prices?.map(price => <option key={price.id} value={price.id}>{price.version} · {formatMoney(price.unit_price)}</option>)}
          </select></label>
          <label>Số lượng cơ sở<input required inputMode="decimal" disabled={busy} value={line.quantity}
            onChange={event => updateLine(line.id, { quantity: event.target.value })} placeholder="Ví dụ: 10" /></label>
          {lines.length > 1 && <button type="button" disabled={busy} className="po-remove"
            onClick={() => setLines(current => current.filter(item => item.id !== line.id))}>Bỏ dòng</button>}
          <label className="po-reason">Mã đề xuất mua đã chấp nhận (nếu có)<input inputMode="numeric" pattern="[1-9][0-9]*"
            disabled={busy || !line.priceId} value={line.proposalId} onChange={event => updateLine(line.id, { proposalId: event.target.value })} /></label>
        </div>)}
        <button className="po-add" type="button" disabled={busy || !supplierCode}
          onClick={() => { const id = nextLine.current++; setLines(current => [...current, { ...emptyLine, id }]) }}>+ Thêm dòng</button>
        <label className="po-reason">Lý do lập PO<textarea required disabled={busy} rows={2} value={reason} onChange={event => setReason(event.target.value)} /></label>
        <button className="primary-button" type="submit" disabled={busy || !supplierCode || lines.some(line => !line.priceId)}>Lập PO</button>
      </form>
    </section>}
      {data && (data.can_create || data.can_approve || data.can_send) && <section className="surface-panel access-panel" aria-label="Danh sách PO"><div className="panel-title"><div><p className="section-kicker">THEO DÕI</p><h2>Đơn mua gần đây</h2></div></div>
      {data.can_approve && <label className="po-approval-reason">Lý do duyệt<input value={approvalReason} onChange={event => setApprovalReason(event.target.value)} placeholder="Nhập lý do trước khi duyệt" /></label>}
      {data.results.length === 0 ? <p className="lot-empty">Chưa có PO.</p> : <div className="po-orders">{data.results.map(order => <article className="po-card" key={order.code}>
        <div><strong>{order.code}</strong><span className="soft-badge" data-purchase-status={order.status}>{order.status === 'APPROVED' ? 'Đã duyệt' : 'Chờ duyệt'}</span></div>
        <p><b>{order.supplier_name}</b> · {order.supplier_code} → {order.destination_code} · Người lập: {order.created_by}{order.approved_by ? ` · Người duyệt: ${order.approved_by}` : ''}</p>
        <p>Email nhà cung cấp: {order.supplier_email || 'Chưa cấu hình'} · Địa chỉ nhận: {order.destination_address || 'Chưa cấu hình'}</p>
        {order.requested_delivery_date && <p>Ngày giao yêu cầu: {showDay(order.requested_delivery_date)}</p>}{order.notes && <p>Ghi chú: {order.notes}</p>}
        <div className="po-table-wrap"><table className="po-detail-table"><thead><tr><th>SKU / sản phẩm</th><th>Số lượng</th><th>Đơn giá snapshot</th><th>Thành tiền</th></tr></thead><tbody>{order.lines.map(line => <tr key={line.sku}><td><b>{line.sku}</b> · {line.product_name} ({line.unit}){line.purchase_proposal_id && <small> · Đề xuất mua #{line.purchase_proposal_id}</small>}</td><td>{line.quantity}</td><td>{formatMoney(line.unit_price)}</td><td>{formatMoney(line.line_total)}</td></tr>)}</tbody><tfoot><tr><th colSpan={3}>Tổng giá trị PO</th><th>{formatMoney(order.total_value)}</th></tr></tfoot></table></div>
        <div className="po-card-actions">
          {order.status === 'APPROVED' && <a className="po-secondary-button" href={`/api/inventory/purchase-orders/${encodeURIComponent(order.code)}/pdf/`} target="_blank" rel="noreferrer">Xem / tải PDF</a>}
          {order.status === 'APPROVED' && data.can_send && <><span className={`po-send-status po-send-${order.send_status.toLowerCase()}`}>Email: {statusLabel(order.send_status)}</span><button type="button" className="primary-button" disabled={busy || ['SENDING', 'SENT', 'UNKNOWN'].includes(order.send_status)} onClick={() => send(order.code)}>{order.send_status === 'FAILED' ? 'Gửi lại' : 'Gửi nhà cung cấp'}</button></>}
          {order.status === 'DRAFT' && data.can_approve && order.created_by !== username && <button type="button" className="primary-button" disabled={busy || !approvalReason.trim()} onClick={() => approve(order.code)}>Duyệt PO</button>}
        </div>
        {order.send_attempts.length > 0 && <details className="po-history"><summary>Lịch sử gửi ({order.send_attempts.length})</summary><ul>{order.send_attempts.map(attempt => <li key={attempt.attempt_number}>Lần {attempt.attempt_number}: {statusLabel(attempt.status)} · {attempt.recipient_email} · {attempt.sent_by} · {new Date(attempt.started_at).toLocaleString('vi-VN')}{attempt.failure_detail && <span className="po-failure"> · {attempt.failure_detail}</span>}</li>)}</ul></details>}
        {order.closure && <PurchaseClosurePanel code={order.code} closure={order.closure} csrfToken={csrfToken} onSaved={async () => {
          setData(await loadOrders(new AbortController().signal))
        }} />}
        {order.supplier_responses.length > 0 && <details className="po-history" open><summary>Phản hồi nhà cung cấp ({order.supplier_responses.length})</summary><ul>{order.supplier_responses.map((reply, index) => <li key={`${reply.recorded_at}-${index}`}>{reply.response_text}{reply.expected_delivery_date && ` · Ngày giao xác nhận: ${showDay(reply.expected_delivery_date)}`} · Ghi nhận bởi {reply.recorded_by}, {new Date(reply.recorded_at).toLocaleString('vi-VN')}</li>)}</ul></details>}
        {order.status === 'APPROVED' && data.can_send && order.send_attempts.length > 0 && <form className="po-response-form" onSubmit={recordResponse}>
          <label>Ghi nhận phản hồi<textarea required maxLength={4000} value={responseCode === order.code ? responseText : ''} onFocus={() => focusResponseForm(order.code)} onChange={event => { setResponseCode(order.code); setResponseText(event.target.value) }} rows={2} /></label>
          <WarehouseDate label="Ngày giao nhà cung cấp xác nhận" value={responseCode === order.code ? expectedDeliveryDate : ''} onFocus={() => focusResponseForm(order.code)} onValue={day => { setResponseCode(order.code); setExpectedDeliveryDate(day) }} />
          <button className="po-secondary-button" type="submit" disabled={busy || responseCode !== order.code || !responseText.trim()}>Lưu phản hồi</button>
        </form>}
      </article>)}</div>}
    </section>}
        </>}
  </>
}

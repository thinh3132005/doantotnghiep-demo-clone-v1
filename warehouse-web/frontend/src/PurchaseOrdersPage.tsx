import { useEffect, useRef, useState, type FormEvent } from 'react'
import SupplierManagement from './SupplierManagement'
import SupplierPriceManagement from './SupplierPriceManagement'
import CatalogLookup from './catalog/CatalogLookup'
import { pricesForSupplier } from './catalog/lookup'
import { lookupSuppliers, supplierRequest, SupplierRequestError, type Supplier } from './catalog/suppliers'

type Price = { id: number; supplier_code: string; sku: string; version: string; unit_price: string }
type OrderLine = { sku: string; product_name: string; unit: string; quantity: string; unit_price: string; line_total: string; price_version_id: number; purchase_proposal_id: number | null }
type SendAttempt = { attempt_number: number; status: 'SENDING' | 'SENT' | 'FAILED' | 'UNKNOWN'; recipient_email: string; sent_by: string; started_at: string; completed_at: string | null; failure_detail: string; message_id: string }
type SupplierResponse = { response_text: string; expected_delivery_date: string | null; recorded_by: string; recorded_at: string }
type Order = { code: string; supplier_code: string; supplier_name: string; supplier_email: string; supplier_phone: string; supplier_address: string; destination_code: string; destination_name: string; destination_address: string; status: 'DRAFT' | 'APPROVED'; created_by: string; created_at: string; approved_by: string | null; approved_at: string | null; requested_delivery_date: string | null; notes: string; total_value: string; send_status: 'NOT_SENT' | SendAttempt['status']; send_attempts: SendAttempt[]; supplier_responses: SupplierResponse[]; lines: OrderLine[] }
type Data = { can_create: boolean; can_approve: boolean; can_send: boolean; can_create_price: boolean; can_approve_price: boolean; prices: Price[]; results: Order[] }
type DraftLine = { priceId: string; quantity: string; proposalId: string }
const emptyLine: DraftLine = { priceId: '', quantity: '', proposalId: '' }

async function readError(response: Response) {
  const payload = await response.json().catch(() => ({})) as { detail?: string }
  return payload.detail || `Yêu cầu thất bại (${response.status}).`
}

async function loadOrders(signal: AbortSignal): Promise<Data> {
  const response = await fetch('/api/inventory/purchase-orders/', { credentials: 'same-origin', signal })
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
  const [supplierPrices, setSupplierPrices] = useState<Price[]>([])
  const [priceError, setPriceError] = useState('')
  const [priceBusy, setPriceBusy] = useState(false)
  const [priceRetry, setPriceRetry] = useState(0)
  const supplierCode = supplier?.code
  const [reason, setReason] = useState('')
  const [requestedDeliveryDate, setRequestedDeliveryDate] = useState('')
  const [notes, setNotes] = useState('')
  const [approvalReason, setApprovalReason] = useState('')
  const [responseCode, setResponseCode] = useState('')
  const [responseText, setResponseText] = useState('')
  const [expectedDeliveryDate, setExpectedDeliveryDate] = useState('')
  const [lines, setLines] = useState<DraftLine[]>([emptyLine])
  const lineSupplier = useRef<string | undefined>(undefined)
  const [activeTab, setActiveTab] = useState<'orders' | 'suppliers' | 'prices'>(() => window.location.hash === '#danh-muc' ? 'suppliers' : 'orders')
  const [openedDirectory, setOpenedDirectory] = useState(activeTab === 'suppliers')

  useEffect(() => {
    const controller = new AbortController()
    loadOrders(controller.signal)
      .then(result => {
        setData(result)
        if (!result.can_create && !result.can_approve && !result.can_send) setActiveTab(current => current === 'suppliers' ? current : 'prices')
      })
      .catch(cause => { if (cause.name !== 'AbortError') setError(cause instanceof Error ? cause.message : 'Không tải được PO.') })
      .finally(() => { if (!controller.signal.aborted) setBusy(false) })
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!supplierCode || activeTab !== 'orders') return
    const controller = new AbortController()
    const query = new URLSearchParams({ supplier_code: supplierCode })
    supplierRequest<{ prices: Price[] }>(`/api/inventory/purchase-orders/?${query}`, { signal: controller.signal })
      .then(result => {
        if (controller.signal.aborted) return
        setSupplierPrices(pricesForSupplier(result.prices, supplierCode))
      })
      .catch(cause => {
        if (controller.signal.aborted) return
        if (cause instanceof SupplierRequestError && cause.status === 404) {
          setSupplier(null)
          setSupplierPrices([])
        }
        setPriceError(cause instanceof Error ? cause.message : 'Không tải được bảng giá.')
      })
      .finally(() => { if (!controller.signal.aborted) setPriceBusy(false) })
    return () => controller.abort()
  }, [supplierCode, priceRetry, activeTab])

  function supplierChanged(item: Supplier | null) {
    setSupplier(item)
    setSupplierPrices([])
    setPriceError('')
    setPriceBusy(Boolean(item))
    if (item) setPriceRetry(value => value + 1)
    if (item && item.code !== lineSupplier.current) {
      setLines([emptyLine])
      lineSupplier.current = item.code
    }
  }

  function updateLine(index: number, values: Partial<DraftLine>) {
    setLines(current => current.map((line, offset) => offset === index ? { ...line, ...values } : line))
  }

  function openOrders() {
    if (activeTab !== 'orders' && supplierCode) {
      setPriceBusy(true)
      setPriceError('')
    }
    setActiveTab('orders')
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!data || !supplierCode || priceBusy || priceError) return
    setBusy(true); setError(''); setNotice('')
    try {
      const orderLines = lines.map(line => {
        const price = availablePrices.find(candidate => candidate.id === Number(line.priceId))
        if (!price) throw new Error('Chọn phiên bản giá cho mỗi dòng.')
        const proposalId = line.proposalId.trim()
        if (proposalId && (!/^[1-9][0-9]*$/.test(proposalId) || !Number.isSafeInteger(Number(proposalId)))) {
          throw new Error('Nhập mã đề xuất mua hợp lệ, chỉ gồm chữ số.')
        }
        return {
          sku: price.sku, quantity: line.quantity, price_version_id: price.id,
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

  const availablePrices = supplierPrices
  const canViewSuppliers = Boolean(data?.can_create || data?.can_approve || data?.can_create_price || data?.can_approve_price)
  return <>
    <div className="content-heading"><div><p className="page-eyebrow">VẬN HÀNH KHO</p><h1>Mua hàng cấp chuỗi</h1><p className="page-description">Quản lý nhà cung cấp, phiên bản bảng giá đã duyệt và đơn mua hàng có dấu vết người lập/người duyệt.</p></div></div>
    {(data?.can_create || data?.can_approve || data?.can_send || data?.can_create_price || data?.can_approve_price) && <div className="purchase-tabs" role="tablist" aria-label="Nghiệp vụ mua hàng">
      {(data.can_create || data.can_approve || data.can_send) && <button type="button" role="tab" aria-selected={activeTab === 'orders'} className={activeTab === 'orders' ? 'is-active' : ''} onClick={openOrders}>Đơn mua hàng</button>}
      {canViewSuppliers && <button type="button" role="tab" aria-selected={activeTab === 'suppliers'} className={activeTab === 'suppliers' ? 'is-active' : ''} onClick={() => { setOpenedDirectory(true); setActiveTab('suppliers') }}>Danh mục</button>}
      {(data.can_create_price || data.can_approve_price) && <button type="button" role="tab" aria-selected={activeTab === 'prices'} className={activeTab === 'prices' ? 'is-active' : ''} onClick={() => setActiveTab('prices')}>Bảng giá</button>}
    </div>}
    {error && <p className="alert-message" role="alert">{error}</p>}
    {notice && <p className="access-success" role="status">{notice}</p>}
    {busy && <p className="ledger-status" role="status">Đang xử lý dữ liệu PO…</p>}
    {openedDirectory && canViewSuppliers && <div hidden={activeTab !== 'suppliers'}><SupplierManagement csrfToken={csrfToken} /></div>}
    {activeTab === 'prices' && data && (data.can_create_price || data.can_approve_price)
      ? <SupplierPriceManagement csrfToken={csrfToken} username={username} />
      : activeTab === 'suppliers' && canViewSuppliers
        ? null
        : <>
    {data?.can_create && <section className="surface-panel access-panel" aria-label="Lập PO"><div className="panel-title"><div><p className="section-kicker">MUA HÀNG CẤP CHUỖI</p><h2>Lập PO chờ duyệt</h2></div></div>
      {data.prices.length === 0 && <p className="panel-intro">Chưa có phiên bản giá nhà cung cấp đã duyệt và còn hiệu lực để lập PO.</p>}
      <form className="po-form" onSubmit={create}>
        <label>Mã PO<input required disabled={busy} value={code} onChange={event => setCode(event.target.value)} placeholder="Ví dụ: PO-2026-01" /></label>
        <CatalogLookup label="Nhà cung cấp" load={lookupSuppliers} value={supplier} onChange={supplierChanged} disabled={busy}
          details={item => <span>{[item.contact_name, item.email, item.phone].filter(Boolean).join(' · ')}</span>} />
        {priceBusy && <p className="po-reason" role="status">Đang tải bảng giá…</p>}
        {priceError && <div className="po-reason"><p role="alert">{priceError}</p>{supplierCode && <button type="button" className="secondary-button"
          onClick={() => { setPriceError(''); setPriceBusy(true); setPriceRetry(value => value + 1) }}>Tải lại bảng giá</button>}</div>}
        {supplierCode && !priceBusy && !priceError && availablePrices.length === 0 && <p className="po-reason">Nhà cung cấp chưa có phiên bản giá đang hiệu lực.</p>}
        <label>Ngày giao yêu cầu<input disabled={busy} type="date" value={requestedDeliveryDate} onChange={event => setRequestedDeliveryDate(event.target.value)} /></label>
        <label className="po-reason">Ghi chú gửi nhà cung cấp<textarea disabled={busy} rows={2} value={notes} onChange={event => setNotes(event.target.value)} maxLength={4000} /></label>
        {!supplierCode && lines.some(line => line.priceId || line.quantity || line.proposalId) && <p className="po-reason">Chọn lại nhà cung cấp trước để tiếp tục các dòng đang nhập. Chọn nhà cung cấp khác sẽ bỏ các dòng đó.</p>}
        {supplierCode && lines.map((line, index) => <div className="po-line" key={index}>
          <label>SKU và phiên bản giá<select required disabled={busy || priceBusy || Boolean(priceError)}
            value={line.priceId} onChange={event => {
              const priceId = event.target.value
              const sku = availablePrices.find(price => price.id === Number(priceId))?.sku
              const previousSku = availablePrices.find(price => price.id === Number(line.priceId))?.sku
              updateLine(index, { priceId, proposalId: sku === previousSku ? line.proposalId : '' })
            }}>
            <option value="">Chọn giá nguồn</option>
            {availablePrices.map(price => <option key={price.id} value={price.id}>{price.sku} · {price.version} · {price.unit_price}</option>)}
          </select></label>
          <label>Số lượng cơ sở<input required disabled={busy} value={line.quantity}
            onChange={event => updateLine(index, { quantity: event.target.value })} placeholder="Ví dụ: 10" /></label>
          {lines.length > 1 && <button type="button" disabled={busy} className="po-remove"
            onClick={() => setLines(lines.filter((_, offset) => offset !== index))}>Bỏ dòng</button>}
          <label className="po-reason">Mã đề xuất mua đã chấp nhận (nếu có)<input inputMode="numeric" pattern="[1-9][0-9]*"
            disabled={busy || !line.priceId} value={line.proposalId} onChange={event => updateLine(index, { proposalId: event.target.value })} /></label>
        </div>)}
        <button className="po-add" type="button" disabled={busy || !supplierCode || priceBusy || Boolean(priceError)} onClick={() => setLines([...lines, emptyLine])}>+ Thêm dòng</button>
        <label className="po-reason">Lý do lập PO<textarea required disabled={busy} rows={2} value={reason} onChange={event => setReason(event.target.value)} /></label>
        <button className="primary-button" type="submit" disabled={busy || priceBusy || Boolean(priceError) || !supplierCode || availablePrices.length === 0}>Lập PO</button>
      </form>
    </section>}
      {data && (data.can_create || data.can_approve || data.can_send) && <section className="surface-panel access-panel" aria-label="Danh sách PO"><div className="panel-title"><div><p className="section-kicker">THEO DÕI</p><h2>Đơn mua gần đây</h2></div></div>
      {data.can_approve && <label className="po-approval-reason">Lý do duyệt<input value={approvalReason} onChange={event => setApprovalReason(event.target.value)} placeholder="Nhập lý do trước khi duyệt" /></label>}
      {data.results.length === 0 ? <p className="lot-empty">Chưa có PO.</p> : <div className="po-orders">{data.results.map(order => <article className="po-card" key={order.code}>
        <div><strong>{order.code}</strong><span className="soft-badge">{order.status === 'APPROVED' ? 'Đã duyệt' : 'Chờ duyệt'}</span></div>
        <p><b>{order.supplier_name}</b> · {order.supplier_code} → {order.destination_code} · Người lập: {order.created_by}{order.approved_by ? ` · Người duyệt: ${order.approved_by}` : ''}</p>
        <p>Email nhà cung cấp: {order.supplier_email || 'Chưa cấu hình'} · Địa chỉ nhận: {order.destination_address || 'Chưa cấu hình'}</p>
        {order.requested_delivery_date && <p>Ngày giao yêu cầu: {order.requested_delivery_date}</p>}{order.notes && <p>Ghi chú: {order.notes}</p>}
        <div className="po-table-wrap"><table className="po-detail-table"><thead><tr><th>SKU / sản phẩm</th><th>Số lượng</th><th>Đơn giá snapshot</th><th>Thành tiền</th></tr></thead><tbody>{order.lines.map(line => <tr key={line.sku}><td><b>{line.sku}</b> · {line.product_name} ({line.unit}){line.purchase_proposal_id && <small> · Đề xuất mua #{line.purchase_proposal_id}</small>}</td><td>{line.quantity}</td><td>{formatMoney(line.unit_price)}</td><td>{formatMoney(line.line_total)}</td></tr>)}</tbody><tfoot><tr><th colSpan={3}>Tổng giá trị PO</th><th>{formatMoney(order.total_value)}</th></tr></tfoot></table></div>
        <div className="po-card-actions">
          {order.status === 'APPROVED' && <a className="po-secondary-button" href={`/api/inventory/purchase-orders/${encodeURIComponent(order.code)}/pdf/`} target="_blank" rel="noreferrer">Xem / tải PDF</a>}
          {order.status === 'APPROVED' && data.can_send && <><span className={`po-send-status po-send-${order.send_status.toLowerCase()}`}>Email: {statusLabel(order.send_status)}</span><button type="button" className="primary-button" disabled={busy || ['SENDING', 'SENT', 'UNKNOWN'].includes(order.send_status)} onClick={() => send(order.code)}>{order.send_status === 'FAILED' ? 'Gửi lại' : 'Gửi nhà cung cấp'}</button></>}
          {order.status === 'DRAFT' && data.can_approve && order.created_by !== username && <button type="button" className="primary-button" disabled={busy || !approvalReason.trim()} onClick={() => approve(order.code)}>Duyệt PO</button>}
        </div>
        {order.send_attempts.length > 0 && <details className="po-history"><summary>Lịch sử gửi ({order.send_attempts.length})</summary><ul>{order.send_attempts.map(attempt => <li key={attempt.attempt_number}>Lần {attempt.attempt_number}: {statusLabel(attempt.status)} · {attempt.recipient_email} · {attempt.sent_by} · {new Date(attempt.started_at).toLocaleString('vi-VN')}{attempt.failure_detail && <span className="po-failure"> · {attempt.failure_detail}</span>}</li>)}</ul></details>}
        {order.supplier_responses.length > 0 && <details className="po-history" open><summary>Phản hồi nhà cung cấp ({order.supplier_responses.length})</summary><ul>{order.supplier_responses.map((reply, index) => <li key={`${reply.recorded_at}-${index}`}>{reply.response_text}{reply.expected_delivery_date && ` · Ngày giao xác nhận: ${reply.expected_delivery_date}`} · Ghi nhận bởi {reply.recorded_by}, {new Date(reply.recorded_at).toLocaleString('vi-VN')}</li>)}</ul></details>}
        {order.status === 'APPROVED' && data.can_send && order.send_attempts.length > 0 && <form className="po-response-form" onSubmit={recordResponse}>
          <label>Ghi nhận phản hồi<textarea required maxLength={4000} value={responseCode === order.code ? responseText : ''} onFocus={() => focusResponseForm(order.code)} onChange={event => { setResponseCode(order.code); setResponseText(event.target.value) }} rows={2} /></label>
          <label>Ngày giao nhà cung cấp xác nhận<input type="date" value={responseCode === order.code ? expectedDeliveryDate : ''} onFocus={() => focusResponseForm(order.code)} onChange={event => { setResponseCode(order.code); setExpectedDeliveryDate(event.target.value) }} /></label>
          <button className="po-secondary-button" type="submit" disabled={busy || responseCode !== order.code || !responseText.trim()}>Lưu phản hồi</button>
        </form>}
      </article>)}</div>}
    </section>}
        </>}
  </>
}

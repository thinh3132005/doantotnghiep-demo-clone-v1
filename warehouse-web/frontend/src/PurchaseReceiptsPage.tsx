import { WarehouseDate } from './WarehouseDate'
import { showDay } from './calendarDay'
import { useEffect, useRef, useState, type FormEvent } from 'react'

type OrderLine = { sku: string; product_name: string; unit: string; ordered_quantity: string; received_quantity: string; remaining_quantity: string }
type Order = { suggested_code: string; code: string; supplier_code: string; supplier_name: string; destination_code: string; lines: OrderLine[] }
type ReceiptLine = { sku: string; document_quantity: string; received_quantity: string; discrepancy: string; lot_id: number | null; supplier_lot_code: string; expires_on: string | null }
type Receipt = { code: string; po_code: string; supplier_code: string; destination_code: string; supplier_document_number: string; supplier_document_date: string; received_by: string; received_at: string; lines: ReceiptLine[] }
type Data = { location_code: string; can_receive: boolean; orders: Order[]; receipts: Receipt[] }
type DraftLine = { id: number; sku: string; additional: boolean; document_quantity: string; received_quantity: string; supplier_lot_code: string; expires_on: string }

async function readError(response: Response) {
  const payload = await response.json().catch(() => ({})) as { detail?: string }
  return payload.detail || `Yêu cầu thất bại (${response.status}).`
}

async function loadReceipts(): Promise<Data> {
  const response = await fetch('/api/inventory/purchase-receipts/', { credentials: 'same-origin' })
  if (!response.ok) throw new Error(await readError(response))
  return response.json() as Promise<Data>
}

export default function PurchaseReceiptsPage({ csrfToken }: { csrfToken: string }) {
  const nextLineId = useRef(0)
  const [data, setData] = useState<Data | null>(null)
  const [busy, setBusy] = useState(true)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [poCode, setPoCode] = useState('')
  const [retryBody, setRetryBody] = useState('')
  const pending = useRef(false)
  const [documentNumber, setDocumentNumber] = useState('')
  const [documentDate, setDocumentDate] = useState('')
  const [lines, setLines] = useState<DraftLine[]>([])

  useEffect(() => {
    let mounted = true
    loadReceipts()
      .then(result => { if (mounted) setData(result) })
      .catch(cause => { if (mounted) setError(cause instanceof Error ? cause.message : 'Không tải được phiếu nhận.') })
      .finally(() => { if (mounted) setBusy(false) })
    return () => { mounted = false }
  }, [])

  const order = data?.orders.find(candidate => candidate.code === poCode)
  const openOrders = data?.orders.filter(candidate => candidate.lines.some(line => Number(line.remaining_quantity) > 0)) || []

  function newLine(sku: string, additional = false): DraftLine {
    return { id: ++nextLineId.current, sku, additional, document_quantity: '', received_quantity: '', supplier_lot_code: '', expires_on: '' }
  }

  function chooseOrder(nextCode: string) {
    if (nextCode !== poCode && (documentNumber || documentDate || lines.some(line =>
      line.document_quantity || line.received_quantity || line.supplier_lot_code || line.expires_on))) {
      if (!window.confirm('Đổi PO sẽ xóa thông tin giao hàng chưa ghi. Tiếp tục?')) return
      setDocumentNumber(''); setDocumentDate('')
    }
    setPoCode(nextCode)
    const selected = data?.orders.find(candidate => candidate.code === nextCode)
    setLines(selected?.lines.filter(line => Number(line.remaining_quantity) > 0).map(line => newLine(line.sku)) || [])
  }

  function updateLine(id: number, key: 'document_quantity' | 'received_quantity' | 'supplier_lot_code' | 'expires_on', value: string) {
    setLines(current => current.map(line => line.id === id ? { ...line, [key]: value } : line))
  }

  function addLot(sku: string) {
    setLines(current => {
      const lastIndex = current.findLastIndex(line => line.sku === sku)
      const next = [...current]
      next.splice(lastIndex + 1, 0, newLine(sku, true))
      return next
    })
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!order || pending.current) return
    if (lines.some(line => (line.supplier_lot_code || line.expires_on) && line.document_quantity === '' && line.received_quantity === '')) {
      setError('Dòng có mã lô hoặc hạn dùng phải ghi lượng chứng từ và lượng thực nhận.'); return
    }
    const submittedLines = lines.filter(line => line.document_quantity !== '' || line.received_quantity !== '')
    if (!submittedLines.length || submittedLines.some(line => line.document_quantity === '' || line.received_quantity === '')) {
      setError('Nhập cả lượng chứng từ và lượng thực nhận cho ít nhất một dòng.'); return
    }
    const body = retryBody || JSON.stringify({
      request_id: crypto.randomUUID(), po_code: order.code, supplier_code: order.supplier_code,
      supplier_document_number: documentNumber.trim(), supplier_document_date: documentDate,
      lines: submittedLines.map(({ sku, document_quantity, received_quantity, supplier_lot_code, expires_on }) => ({
        sku, document_quantity, received_quantity, supplier_lot_code, expires_on,
      })),
    })
    pending.current = true
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch('/api/inventory/purchase-receipts/', {
        method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body,
      })
      if (response.status === 400 || response.status === 403) {
        setError(await readError(response))
        return
      }
      if (!response.ok) throw new Error()
      const receipt = await response.json() as Receipt
      setRetryBody(''); setDocumentNumber(''); setDocumentDate(''); setPoCode(''); setLines([])
      setNotice(`Đã ghi phiếu ${receipt.code}. Hàng thực nhận đang cách ly chờ QC.`)
      try { setData(await loadReceipts()) }
      catch { setError('Phiếu đã ghi thành công nhưng chưa tải lại danh sách. Hãy làm mới trang để xem số dư mới.') }
    } catch {
      setRetryBody(body)
      setError('Chưa xác nhận được kết quả. Thử lại cùng yêu cầu để kiểm tra và ghi một lần. Nếu rời trang, hãy đối chiếu lịch sử trước khi lập lại.')
    }
    finally { pending.current = false; setBusy(false) }
  }

  return <>
    <div className="content-heading"><div><p className="page-eyebrow">VẬN HÀNH KHO</p><h1>Nhận hàng từ nhà cung cấp</h1><p className="page-description">Đối chiếu từng đợt giao với PO đã duyệt tại kho trung tâm. Hàng thực nhận được cách ly để chờ QC.</p></div></div>
    {error && <p className="alert-message" role="alert">{error}</p>}
    {notice && <p className="access-success" role="status">{notice}</p>}
    {busy && <p className="ledger-status" role="status">Đang xử lý phiếu nhận…</p>}
    {data?.can_receive && <section className="surface-panel access-panel" aria-label="Lập phiếu nhận"><div className="panel-title"><div><p className="section-kicker">KHO TRUNG TÂM {data.location_code}</p><h2>Ghi nhận đợt giao hàng</h2></div></div>
      {openOrders.length === 0 ? <p className="panel-intro">Chưa có PO đã duyệt còn lượng chờ nhận.</p> : <form className="po-form" onSubmit={create}>
        <fieldset disabled={busy || !!retryBody} style={{ display: 'contents' }}>
        <label>PO đã duyệt<select required value={poCode} onChange={event => chooseOrder(event.target.value)}><option value="">Chọn PO</option>{openOrders.map(item => <option key={item.code} value={item.code}>{item.code} · {item.supplier_name}</option>)}</select></label>
        <label>Mã phiếu nhận dự kiến<input readOnly value={order?.suggested_code ?? ''} placeholder="Tự cấp khi chọn PO" /></label>
        {order && <p className="po-reason">Kho chốt mã khi ghi phiếu. Số chứng từ bên dưới lấy từ nhà cung cấp.</p>}
        {order && <p className="po-reason">Nhà cung cấp: <strong>{order.supplier_name} ({order.supplier_code})</strong> · Điểm nhận: <strong>{order.destination_code}</strong></p>}
        <label>Số chứng từ giao hàng<input required maxLength={128} value={documentNumber} onChange={event => setDocumentNumber(event.target.value)} /></label>
        <WarehouseDate label="Ngày giao trên chứng từ" required value={documentDate} onValue={day => setDocumentDate(day)} />
        {order && <div className="po-table-wrap receipt-line-table"><table className="po-detail-table"><thead><tr><th>SKU / lô</th><th>Còn chờ nhận</th><th>Lượng chứng từ</th><th>Thực nhận</th><th>Mã lô NCC</th><th>Hạn dùng</th><th>Thao tác</th></tr></thead><tbody>{lines.map(line => <tr key={line.id}><td><strong>{line.sku}</strong><br />{order.lines.find(item => item.sku === line.sku)?.product_name}</td><td>{order.lines.find(item => item.sku === line.sku)?.remaining_quantity} {order.lines.find(item => item.sku === line.sku)?.unit}</td><td><input aria-label={`Lượng chứng từ ${line.sku} dòng ${line.id}`} inputMode="decimal" value={line.document_quantity} onChange={event => updateLine(line.id, 'document_quantity', event.target.value)} placeholder="0" /></td><td><input aria-label={`Lượng thực nhận ${line.sku} dòng ${line.id}`} inputMode="decimal" value={line.received_quantity} onChange={event => updateLine(line.id, 'received_quantity', event.target.value)} placeholder="0" /></td><td><input aria-label={`Mã lô ${line.sku} dòng ${line.id}`} maxLength={128} value={line.supplier_lot_code} onChange={event => updateLine(line.id, 'supplier_lot_code', event.target.value)} /></td><td><WarehouseDate compact label={`Hạn dùng ${line.sku} dòng ${line.id}`} value={line.expires_on} onValue={day => updateLine(line.id, 'expires_on', day)} /></td><td>{line.additional ? <button className="po-remove" type="button" onClick={() => setLines(current => current.filter(item => item.id !== line.id))}>Xóa lô</button> : <button className="po-add" type="button" onClick={() => addLot(line.sku)}>Thêm lô</button>}</td></tr>)}</tbody></table></div>}
        <p className="po-reason">Mỗi dòng là một lô; có thể thêm lô cùng SKU trong một phiếu. Tổng lượng thực nhận theo SKU không được vượt phần PO còn lại. Để trống cả hai lượng nếu SKU không giao đợt này; nhập 0 nếu chứng từ có SKU nhưng không thực nhận. Lô/hạn chưa rõ vẫn cách ly.</p>
        </fieldset>
        <button className="primary-button" type="submit" disabled={busy || !order}>{retryBody ? 'Thử lại cùng yêu cầu' : 'Ghi phiếu nhận'}</button>
      </form>}
    </section>}
    <section className="surface-panel access-panel" aria-label="PO còn chờ nhận"><div className="panel-title"><div><p className="section-kicker">ĐANG VỀ</p><h2>PO đã duyệt</h2></div></div>
      {!data?.orders.length ? <p className="panel-intro">Chưa có PO đã duyệt tại kho trung tâm.</p> : <div className="po-orders">{data.orders.map(item => <article className="po-card" key={item.code}><strong>{item.code}</strong><p>{item.supplier_name} · {item.destination_code}</p><div className="po-table-wrap"><table className="po-detail-table"><thead><tr><th>SKU</th><th>Đặt mua</th><th>Đã nhận sau điều chỉnh QC</th><th>Còn đang về</th></tr></thead><tbody>{item.lines.map(line => <tr key={line.sku}><td>{line.sku}</td><td>{line.ordered_quantity}</td><td>{line.received_quantity}</td><td>{line.remaining_quantity}</td></tr>)}</tbody></table></div></article>)}</div>}
    </section>
    <section className="surface-panel access-panel" aria-label="Lịch sử phiếu nhận"><div className="panel-title"><div><p className="section-kicker">ĐỐI SOÁT</p><h2>Phiếu nhận gần đây</h2></div></div>
      {!data?.receipts.length ? <p className="panel-intro">Chưa có phiếu nhận.</p> : <div className="po-orders">{data.receipts.map(receipt => <article className="po-card" key={receipt.code}><strong>{receipt.code}</strong>{receipt.lines.some(line => Number(line.discrepancy) !== 0) && <span className="po-send-status po-send-failed">Có sai lệch cần đối soát</span>}<p>PO {receipt.po_code} · Chứng từ {receipt.supplier_document_number} ngày {showDay(receipt.supplier_document_date)} · {receipt.received_by}</p><div className="po-table-wrap"><table className="po-detail-table"><thead><tr><th>SKU</th><th>Chứng từ</th><th>Thực nhận trên phiếu gốc</th><th>Sai lệch khi nhận</th><th>Lô nội bộ</th></tr></thead><tbody>{receipt.lines.map(line => <tr key={line.sku}><td>{line.sku}</td><td>{line.document_quantity}</td><td>{line.received_quantity}</td><td>{line.discrepancy}</td><td>{line.lot_id ? `#${line.lot_id}` : 'Không nhận'}</td></tr>)}</tbody></table></div></article>)}</div>}
    </section>
  </>
}

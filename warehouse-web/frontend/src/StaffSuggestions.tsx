import { useEffect, useState } from 'react'
import CatalogLookup from './catalog/CatalogLookup'
import { lookupProducts, type Product } from './catalog/productDirectory'
import './qc/qc.css'

type Preview = { sku: string; routes: string[]; quantity: string; unit: string }
const names: Record<string,string> = { TRANSFER: 'Điều chuyển theo tuyến', PURCHASE: 'Mua bổ sung về trung tâm' }

export default function StaffSuggestions({ kinds, csrfToken }: { kinds: string[]; csrfToken: string }) {
  const [kind, setKind] = useState(kinds[0])
  const [product, setProduct] = useState<Product | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [eventId, setEventId] = useState('')
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [revision, setRevision] = useState(0)
  const [pending, setPending] = useState(false)
  if (!kind) return null

  function clear() {
    setPreview(null)
    setMessage('')
    setEventId('')
  }

  async function request(save: boolean) {
    if (!product || busy || pending || (save && !preview)) return
    const url = '/api/inventory/replenishment/proposals/?kind=' + kind
    setBusy(true)
    setMessage('')
    try {
      const response = await fetch(save && preview ? url : url + '&prepare=1&sku=' + encodeURIComponent(product.sku), save && preview ? {
        method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({action:'create', event_id:eventId, data:{sku:preview.sku, quantity:preview.quantity, routes:preview.routes}})
      } : {})
      const result = await response.json()
      if (!response.ok) {
        if (response.status < 500) clear()
        setMessage(result.detail || 'Không thể xử lý đề xuất.')
      } else if (save) {
        clear()
        setProduct(null)
        setRevision(v => v + 1)
        setMessage('Đã lưu đề xuất #' + result.id + ' chờ quản lý xét duyệt.')
      } else if (!result.routes?.length) {
        setMessage('Chưa được phân tuyến. Liên hệ quản trị Kho.')
      } else {
        setEventId(crypto.randomUUID())
        setPreview(result)
      }
    } catch {
      setMessage(save ? 'Chưa xác nhận lưu. Gửi lại tại đây để dùng cùng mã yêu cầu.' : 'Không tải được đề xuất.')
    } finally { setBusy(false) }
  }

  return <section className="qcw-panel">
    <h2>Lập đề xuất từ dự báo POS</h2>
    <div className="po-form">
      <label>Loại đề xuất<select disabled={busy} value={kind} onChange={e => { clear(); setKind(e.target.value) }}>
        {kinds.map(k => <option key={k} value={k}>{names[k]}</option>)}
      </select></label>
      <CatalogLookup label="SKU đề xuất" value={product} disabled={busy} load={lookupProducts} onPendingChange={setPending}
        onChange={p => {clear(); setProduct(p)}} />
      {!preview && <button className="secondary-button" disabled={!product || busy || pending} onClick={() => void request(false)}>Tính lượng đề xuất</button>}
    </div>
    {preview && <div>
      <p>{preview.sku} · {preview.routes.join(', ')} · <strong>{Number(preview.quantity).toLocaleString('vi-VN',{maximumFractionDigits:6})} {preview.unit}</strong></p>
      <p>Dựa trên nhu cầu dự báo, hàng đang về đủ điều kiện và mức bảo vệ nguồn. Chỉ lưu đề xuất chờ duyệt.</p>
      <button className="primary-button" disabled={busy || pending} onClick={() => void request(true)}>Lưu đề xuất chờ duyệt</button>
    </div>}
    <p role="status">{busy ? 'Đang xử lý…' : message}</p>
    <OwnRequests key={kind + revision} kind={kind} csrfToken={csrfToken} />
  </section>
}

type OwnRequest = {
  id: number; sku: string; unit: string; status: string; quantity?: string; can_link?: boolean
  routes?: { destination: string; quantity: string | null; draft: string | null; can_draft: boolean }[]
}
const statusNames: Record<string,string> = {
  PENDING: 'Chờ duyệt', ACCEPTED: 'Đã duyệt', REJECTED: 'Từ chối', SUPERSEDED: 'Đã thay thế',
}
function OwnRequests({kind, csrfToken}: {kind: string; csrfToken: string}) {
  const [list, setList] = useState<{results: OwnRequest[]; page: number; pages: number} | null>(null)
  const [page, setPage] = useState(1)
  const [reload, setReload] = useState(0)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const url = '/api/inventory/replenishment/proposals/?kind=' + kind
  useEffect(() => {
    const ctrl = new AbortController()
    fetch(url + '&page=' + page, {signal: ctrl.signal, cache: 'no-store'}).then(async res => {
      if (!res.ok) throw new Error()
      const data = await res.json()
      if (!ctrl.signal.aborted) setList(data)
    }).catch(() => { if (!ctrl.signal.aborted) setError('Không tải được hồ sơ của bạn.') })
    return () => ctrl.abort()
  }, [url, page, reload])

  function refresh(next = page) {
    setList(null)
    setError('')
    setPage(next)
    setReload(n => n + 1)
  }

  async function draft(id: number, destination: string) {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const response = await fetch(url, {
        method:'POST', headers:{'X-CSRFToken':csrfToken,'Content-Type':'application/json'},
        body: JSON.stringify({action:'draft',event_id:crypto.randomUUID(),data:{id,destination}}),
      })
      const result = await response.json()
      if (!response.ok) { setError(result.detail || 'Không thể lập nháp.'); setList(null); return }
      refresh()
    } catch {
      setList(null)
      setError('Chưa xác nhận kết quả. Hãy tải lại danh sách trước khi thử lại.')
    } finally { setBusy(false) }
  }

  return <section aria-label="Đề xuất của tôi">
    <div className="qcw-toolbar"><h3>Đề xuất của tôi</h3>
      <button className="qcw-button" disabled={busy} onClick={() => refresh()}>Tải lại đề xuất</button>
    </div>
    {error ? <p role="alert">{error}</p> : !list ? <p role="status">Đang tải…</p> :
      !list.results.length ? <p>Chưa có đề xuất trong phạm vi hiện tại.</p> :
      list.results.map(item => <article key={item.id} className="qcw-panel">
        <strong>#{item.id} · {item.sku} · {statusNames[item.status] || item.status}</strong>
        {item.quantity && <p>Đã duyệt {item.quantity} {item.unit}. {item.can_link &&
          <a href="/warehouse/purchase-orders">Lập đơn mua và nhập mã đề xuất {item.id}</a>}</p>}
        {item.routes?.map(r => <div className="qcw-toolbar" key={r.destination}>
          <span>{r.destination}{r.quantity && ' · Đã duyệt ' + r.quantity + ' ' + item.unit}</span>
          {r.draft ? <a href="/warehouse/transfers">Mở danh sách phiếu · {r.draft}</a> :
            r.can_draft && <button className="qcw-button qcw-button--primary" disabled={busy}
              onClick={() => void draft(item.id,r.destination)}>Lập phiếu nháp đến {r.destination}</button>}
        </div>)}
      </article>)}
    {list && list.pages > 1 && <div className="qcw-toolbar">
      <button disabled={busy || page <= 1} onClick={()=>refresh(page-1)}>Trang trước</button>
      {list.page} / {list.pages}
      <button disabled={busy || page >= list.pages} onClick={()=>refresh(page+1)}>Trang sau</button>
    </div>}
  </section>
}

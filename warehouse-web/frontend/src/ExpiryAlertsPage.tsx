import { showDay } from './calendarDay'
import { useEffect, useState, type FormEvent } from 'react'
import CatalogLookup, { CatalogPagination } from './catalog/CatalogLookup'
import { lookupStockLocation, type Item } from './catalog/locationDirectory'
import { lookupPolicyProducts, type Product } from './catalog/productDirectory'

import { expiryLabel, levels } from './expiryLevels'
type Row = { lot_id: number; supplier_lot_code: string; sku: string; product_name: string; location_code: string; expires_on: string; remaining_days: number; level: string; physical: string; reserved: string; available: string; quarantined: string; sellable_available: string; warning_days: number; urgent_days: number; policy_id: number | null }
type Data = { business_date: string; timezone: string; defaults: { warning_days: number; urgent_days: number }; locations: { code: string; name: string }[]; can_configure: boolean; count: number; page: number; pages: number; results: Row[] }

export default function ExpiryAlertsPage({ csrfToken }: { csrfToken: string }) {
  const [data, setData] = useState<Data | null>(null)
  const [error, setError] = useState('')
  const [readError, setReadError] = useState('')
  const [loading, setLoading] = useState(true)
  const [point, setPoint] = useState<Item | null>(null)
  const [pendingPoint, setPendingPoint] = useState(false)
  const [scope, setScope] = useState('sku')
  const [product, setProduct] = useState<Product | null>(null)
  const [notice, setNotice] = useState('')
  const [query, setQuery] = useState('')
  const [refresh, setRefresh] = useState(0)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const controller = new AbortController()
    fetch(`/api/inventory/expiry-alerts/?${query}`, { credentials: 'same-origin', signal: controller.signal })
      .then(async response => { const body = await response.json(); if (!response.ok) throw new Error(body.detail || 'Không tải được cảnh báo.'); return body as Data })
      .then(result => { if (!controller.signal.aborted) setData(result) })
      .catch(cause => {
        if (controller.signal.aborted) return
        setReadError(cause instanceof Error ? cause.message : 'Không tải được cảnh báo.')
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [query, refresh])

  function load(nextQuery: string) {
    setLoading(true)
    setReadError('')
    setQuery(nextQuery)
    setRefresh(current => current + 1)
  }

  function refreshFirstPage() {
    const params = new URLSearchParams(query)
    params.delete('page')
    load(params.toString())
  }

  async function configure(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    if (scope === 'sku' && !product) return
    setBusy(true); setError(''); setNotice('')
    try {
      const response = await fetch('/api/inventory/expiry-alerts/', { method: 'POST', credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken },
        body: JSON.stringify({ sku: scope === 'sku' ? product?.sku : '', group_code: scope === 'group' ? fields.get('code') : '',
          warning_days: Number(fields.get('warning')), urgent_days: Number(fields.get('urgent')) }) })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'Không lưu được cấu hình.')
      setNotice(`Đã lưu phiên bản cấu hình #${body.id}.`)
      refreshFirstPage()
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không lưu được cấu hình.') }
    finally { setBusy(false) }
  }

  return <>
    <div className="content-heading"><div><h1>Cảnh báo hạn dùng</h1>{data && <p>Ngày tính: <time dateTime={data.business_date}>{showDay(data.business_date)}</time></p>}</div></div>
    {readError && <p className="alert-message" role="alert">{readError}</p>}
    {error && <p className="alert-message" role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <section className="surface-panel access-panel">
      <form className="po-form" aria-busy={loading} onSubmit={event => {
        event.preventDefault()
        if (pendingPoint) return
        const params = new URLSearchParams()
        new FormData(event.currentTarget).forEach((value, key) => {
          const text = String(value).trim()
          if (text) params.set(key, text)
        })
        if (point) params.set('location', point.code)
        load(params.toString())
      }}>
        {data && data.locations.length > 0 && <CatalogLookup label="Điểm tồn (để trống nếu xem tất cả)" load={lookupStockLocation}
          value={point} onChange={setPoint} onPendingChange={setPendingPoint} />}
        <label>Tìm theo SKU, tên hàng hoặc mã lô<input name="q" type="search" maxLength={255} /></label>
        <label>Mức cảnh báo<select name="level"><option value="">Tất cả mức</option>{Object.entries(levels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <div className="po-card-actions">
          <button className="primary-button" type="submit" disabled={loading || pendingPoint}>Áp dụng bộ lọc</button>
          <button className="secondary-button" type="button" disabled={loading} onClick={refreshFirstPage}>Làm mới dữ liệu</button>
        </div>
      </form>
      {loading && <p role="status">Đang đọc dữ liệu lô từ Kho…</p>}
      {data && !loading && !readError && <><p>{data.count} lô · trang {data.page}/{data.pages}</p>
        <div className="table-wrap"><table><thead><tr>{['SKU / tên hàng', 'Lô', 'Điểm tồn', 'Hạn dùng', 'Ngày còn lại', 'Mức', 'Vật lý', 'Giữ chỗ', 'Cách ly', 'Khả dụng sổ', 'Khả dụng theo hạn', 'Ngưỡng sắp/khẩn'].map(title => <th key={title}>{title}</th>)}</tr></thead><tbody>
          {data.results.map(row => <tr key={`${row.location_code}-${row.lot_id}`}><td>{row.sku}<br />{row.product_name}</td><td>#{row.lot_id}<br />{row.supplier_lot_code || 'Chưa có mã NCC'}</td><td>{row.location_code}</td><td>{showDay(row.expires_on)}</td><td>{row.remaining_days}</td><td><strong className="expiry-level" data-level={row.level}>{expiryLabel(row.level)}</strong></td><td>{row.physical}</td><td>{row.reserved}</td><td>{row.quarantined}</td><td>{row.available}</td><td>{row.sellable_available}</td><td>{row.warning_days}/{row.urgent_days}<br />{row.policy_id ? `#${row.policy_id}` : 'Mặc định'}</td></tr>)}
        </tbody></table></div>
        {data.results.length === 0 && <p>Không có lô phù hợp trong phạm vi được cấp quyền.</p>}
        <CatalogPagination {...data} onPage={page => {
          const params = new URLSearchParams(query)
          params.set('page', String(page))
          load(params.toString())
        }} />
      </>}
    </section>
    {data?.can_configure && <section className="surface-panel access-panel"><h2>Cấu hình cảnh báo theo SKU/nhóm</h2><p>Mỗi lần lưu tạo phiên bản mới và audit. Không thay chính sách QC. Nhóm chỉ dùng khi Bán hàng đã cung cấp mã nhóm chuẩn.</p>
      <form className="po-form" onSubmit={event => void configure(event)}>
        <label>Phạm vi<select value={scope} onChange={event => { setScope(event.target.value); setProduct(null) }}><option value="sku">SKU</option><option value="group">Nhóm hàng chuẩn</option></select></label>
        {scope === 'sku' ? <CatalogLookup label="SKU cấu hình" load={lookupPolicyProducts} value={product} onChange={setProduct} disabled={busy} />
          : <label>Mã nhóm chuẩn từ Bán hàng<input name="code" required maxLength={128} /></label>}
        <label>Sắp hết hạn (ngày)<input name="warning" type="number" min="2" required defaultValue={data.defaults.warning_days} /></label>
        <label>Khẩn (ngày)<input name="urgent" type="number" min="1" required defaultValue={data.defaults.urgent_days} /></label>
        <button className="primary-button" disabled={busy || (scope === 'sku' && !product)}>Lưu cấu hình cảnh báo</button>
      </form>
    </section>}
  </>
}

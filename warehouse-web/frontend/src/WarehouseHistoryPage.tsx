import { useEffect, useState, type FormEvent } from 'react'
import CatalogLookup from './catalog/CatalogLookup'
import { productUnitLabel } from './catalog/lookup'
import { lookupHistoryProducts, type Product } from './catalog/productDirectory'

type LedgerRow = {
  id: number
  occurred_at: string
  location_code: string
  sku: string
  lot_id: number
  supplier_lot_code: string
  physical_delta: string
  reserved_delta: string
  quarantined_delta: string
  actor: string
  reason: string
  reference: string
}
type LedgerPage = { count: number; page: number; page_size: number; pages: number; results: LedgerRow[] }
type Filters = { location: string; sku: string; lot_id: string; movement: string; from: string; to: string; ordering: string }

const initialFilters: Filters = { location: '', sku: '', lot_id: '', movement: '', from: '', to: '', ordering: 'desc' }

function delta(value: string) {
  const number = Number(value)
  return <span className={number > 0 ? 'ledger-positive' : number < 0 ? 'ledger-negative' : 'ledger-zero'}>{number > 0 ? '+' : ''}{value}</span>
}

export default function WarehouseHistoryPage() {
  const [locations, setLocations] = useState<{ code: string; name: string; is_central?: boolean }[]>([])
  const [filters, setFilters] = useState<Filters>(initialFilters)
  const [product, setProduct] = useState<Product | null>(null)
  const [unresolvedSku, setUnresolvedSku] = useState(false)
  const [query, setQuery] = useState<{ filters: Filters; page: number } | null>(null)
  const [result, setResult] = useState<LedgerPage | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const controller = new AbortController()
    fetch('/api/inventory/location-catalog/locations/?page=1', { credentials: 'same-origin', signal: controller.signal })
      .then(async response => {
        if (!response.ok) return
        const payload = await response.json() as { results?: { code: string; name: string; is_central?: boolean }[] }
        const list = payload.results || []
        if (!controller.signal.aborted && list.length > 0) {
          const ordered = [...list].sort((a, b) => Number(Boolean(b.is_central)) - Number(Boolean(a.is_central)) || a.code.localeCompare(b.code))
          setLocations(ordered)
          setFilters(current => current.location ? current : { ...current, location: ordered[0].code })
        }
      })
      .catch(() => {})
    return () => controller.abort()
  }, [])

  useEffect(() => {
    if (!query) return
    let activeController: AbortController | null = null

    const runFetch = (silent: boolean) => {
      if (silent && document.visibilityState !== 'visible') return
      activeController?.abort()
      const controller = new AbortController()
      activeController = controller
      const params = new URLSearchParams({ location: query.filters.location, page: String(query.page), ordering: query.filters.ordering })
      for (const key of ['sku', 'lot_id', 'movement', 'from', 'to'] as const) {
        if (query.filters[key]) params.set(key, query.filters[key])
      }
      fetch(`/api/inventory/ledger/?${params}`, { credentials: 'same-origin', signal: controller.signal })
        .then(async response => {
          if (!response.ok) {
            const payload = await response.json().catch(() => ({})) as { detail?: string }
            throw new Error(payload.detail || `Không thể đọc lịch sử (${response.status}).`)
          }
          return response.json() as Promise<LedgerPage>
        })
        .then(setResult)
        .catch(cause => { if (!silent && cause.name !== 'AbortError') setError(cause instanceof Error ? cause.message : 'Không thể đọc lịch sử giao dịch.') })
        .finally(() => { if (!silent && !controller.signal.aborted) setBusy(false) })
    }

    runFetch(false)
    const timer = window.setInterval(() => runFetch(true), 6000)
    const onVisible = () => runFetch(true)
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('focus', onVisible)

    return () => {
      activeController?.abort()
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('focus', onVisible)
    }
  }, [query])

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (unresolvedSku) return
    if (filters.from && filters.to && filters.from > filters.to) {
      setError('Ngày bắt đầu (Từ ngày) không được lớn hơn ngày kết thúc (Đến ngày).')
      return
    }
    setBusy(true)
    setError('')
    setResult(null)
    setQuery({ filters: { ...filters, location: filters.location.trim(), sku: product?.sku ?? '', lot_id: filters.lot_id.trim() }, page: 1 })
  }

  function goToPage(page: number) {
    if (!query) return
    setBusy(true)
    setError('')
    setResult(null)
    setQuery({ filters: query.filters, page })
  }

  return <>
    <div className="content-heading"><div><p className="page-eyebrow">VẬN HÀNH KHO</p><h1>Lịch sử giao dịch kho</h1><p className="page-description">Tra cứu biến động số dư tại điểm tồn được phân công. Thời gian lọc theo ngày UTC; mỗi dòng là một bản ghi trong sổ kho.</p></div></div>
    <section className="surface-panel filter-panel" aria-label="Bộ lọc lịch sử giao dịch">
      <div className="panel-title"><div><p className="section-kicker">BỘ LỌC</p><h2>Tìm giao dịch</h2></div></div>
      <form className="ledger-form" onSubmit={submit}>
        <label>Mã điểm tồn {locations.length > 0 ? (
          <select required value={filters.location} onChange={event => {
            setFilters({ ...filters, location: event.target.value }); setProduct(null); setUnresolvedSku(false)
          }}>
            {locations.map(item => <option key={item.code} value={item.code}>{item.code} — {item.name}</option>)}
          </select>
        ) : (
          <input required value={filters.location} placeholder="Ví dụ: KHO-TT, CH01-LOC" onChange={event => {
            setFilters({ ...filters, location: event.target.value }); setProduct(null); setUnresolvedSku(false)
          }} />
        )}</label>
        <CatalogLookup key={filters.location} label="SKU" load={lookupHistoryProducts(filters.location.trim())} value={product}
          onChange={setProduct} onPendingChange={setUnresolvedSku} disabled={!filters.location.trim()} details={productUnitLabel} />
        <label>Lô nội bộ <input type="number" min="1" step="1" value={filters.lot_id} placeholder="Tất cả lô" onChange={event => setFilters({ ...filters, lot_id: event.target.value })} /></label>
        <label>Loại biến động <select value={filters.movement} onChange={event => setFilters({ ...filters, movement: event.target.value })}>
          <option value="">Tất cả</option><option value="physical_in">Tồn thực tế tăng</option><option value="physical_out">Tồn thực tế giảm</option><option value="reserved_in">Giữ chỗ tăng</option><option value="reserved_out">Giữ chỗ giảm</option><option value="quarantined_in">Cách ly tăng</option><option value="quarantined_out">Cách ly giảm</option>
        </select></label>
        <label>Từ ngày (UTC) <input type="date" max={filters.to || undefined} value={filters.from} onChange={event => { const val = event.target.value; setFilters({ ...filters, from: val }); if (val && filters.to && val > filters.to) setError('Ngày bắt đầu (Từ ngày) không được lớn hơn ngày kết thúc (Đến ngày).'); else setError('') }} /></label>
        <label>Đến ngày (UTC) <input type="date" min={filters.from || undefined} value={filters.to} onChange={event => { const val = event.target.value; setFilters({ ...filters, to: val }); if (filters.from && val && filters.from > val) setError('Ngày bắt đầu (Từ ngày) không được lớn hơn ngày kết thúc (Đến ngày).'); else setError('') }} /></label>
        <label>Thứ tự <select value={filters.ordering} onChange={event => setFilters({ ...filters, ordering: event.target.value })}><option value="desc">Mới nhất trước</option><option value="asc">Cũ nhất trước</option></select></label>
        <button className="primary-button" type="submit" disabled={busy || unresolvedSku}>{busy ? 'Đang tra cứu…' : 'Tra cứu'}</button>
      </form>
      <p className="ledger-note">Loại biến động dựa trên lượng tăng/giảm đã ghi; một giao dịch có thể đổi nhiều loại số dư.</p>
    </section>
    {error && <p className="alert-message" role="alert">{error}</p>}
    {busy && <p className="ledger-status" role="status">Đang tải lịch sử giao dịch…</p>}
    {!query && <section className="stock-empty"><h2>Chưa tra cứu lịch sử</h2><p>Nhập mã điểm tồn và chọn bộ lọc để xem các giao dịch đã ghi.</p></section>}
    {result && <section className="surface-panel ledger-results" aria-label="Kết quả lịch sử giao dịch">
      <div className="panel-title"><div><p className="section-kicker">KẾT QUẢ TRA CỨU</p><h2>{result.count} giao dịch tại {query?.filters.location}</h2></div><span className="lot-count">Trang {result.page}/{result.pages}</span></div>
      {result.results.length === 0 ? <p className="lot-empty">Không có giao dịch phù hợp với bộ lọc.</p> : <div className="table-wrap"><table className="ledger-table"><thead><tr><th>Thời gian</th><th>Điểm tồn</th><th>SKU / lô</th><th>Thực tế</th><th>Đã giữ</th><th>Cách ly</th><th>Chứng từ</th><th>Lý do / tác nhân</th></tr></thead><tbody>
        {result.results.map(row => <tr key={row.id}><td>{new Date(row.occurred_at).toLocaleString('vi-VN', { timeZone: 'UTC' })} UTC</td><td>{row.location_code}</td><td><strong>{row.sku}</strong><small>#{row.lot_id}{row.supplier_lot_code ? ` · ${row.supplier_lot_code}` : ''}</small></td><td>{delta(row.physical_delta)}</td><td>{delta(row.reserved_delta)}</td><td>{delta(row.quarantined_delta)}</td><td>{row.reference}</td><td><strong>{row.reason}</strong><small>{row.actor}</small></td></tr>)}
      </tbody></table></div>}
      <div className="ledger-pagination"><span>{result.count === 0 ? '0' : (result.page - 1) * result.page_size + 1}–{Math.min(result.page * result.page_size, result.count)} / {result.count}</span><div><button type="button" disabled={busy || result.page <= 1} onClick={() => goToPage(result.page - 1)}>Trang trước</button><button type="button" disabled={busy || result.page >= result.pages} onClick={() => goToPage(result.page + 1)}>Trang sau</button></div></div>
    </section>}
  </>
}

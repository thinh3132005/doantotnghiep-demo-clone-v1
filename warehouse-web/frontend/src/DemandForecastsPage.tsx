import { useEffect, useState } from 'react'
import { Badge, Empty, Field } from './qc/Controls'
import { quantity } from './qc/workflow'
import './qc/qc.css'
import './transfers.css'

const endpoint = '/api/inventory/demand-forecasts/'
const horizons = ['7', '14', '30'] as const
type Forecast = {
  id: number; run_id: number; sku: string; product_name: string; unit: string; store: string; location: string;
  source: string; source_version: string; source_kind: string; model_version: string; created_at: string;
  cutoff: string; history_start: string; quality: string; totals: Record<(typeof horizons)[number], string> | null;
}
type ForecastDetail = Forecast & { days: { date: string; quantity: string }[] }
type ForecastList = { results: Forecast[]; count: number; page: number; pages: number }

async function fetchForecast<T>(parameters: Record<string, string>, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${endpoint}?${new URLSearchParams(parameters)}`, { signal })
  const payload = await response.json().catch(() => null)
  if (!response.ok) throw new Error(payload?.detail || `Không tải được dự báo (${response.status}).`)
  if (!payload) throw new Error('Phản hồi dự báo không hợp lệ.')
  return payload as T
}

function displayDate(day: string) {
  return day.split('-').reverse().join('/')
}

function Quality({ row }: { row: Forecast }) {
  return <Badge tone={row.quality === 'READY' ? 'success' : 'warning'}>
    {row.quality === 'READY' ? 'Có dự báo' : 'Thiếu lịch sử gần đây'}
  </Badge>
}

export default function DemandForecastsPage() {
  const [sku, setSku] = useState('')
  const [store, setStore] = useState('')
  const [filters, setFilters] = useState({ sku: '', store: '', page: '1' })
  const [list, setList] = useState<ForecastList | null>(null)
  const [listError, setListError] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [detail, setDetail] = useState<ForecastDetail | null>(null)
  const [detailError, setDetailError] = useState('')
  const [retry, setRetry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    void fetchForecast<ForecastList>(filters, controller.signal).then(value => {
      if (!controller.signal.aborted) setList(value)
    }).catch(error => { if (!controller.signal.aborted) setListError(error.message) })
    return () => controller.abort()
  }, [filters])

  useEffect(() => {
    if (selected === null) return
    const controller = new AbortController()
    void fetchForecast<ForecastDetail>({ id: String(selected) }, controller.signal).then(value => {
      if (!controller.signal.aborted) setDetail(value)
    }).catch(error => { if (!controller.signal.aborted) setDetailError(error.message) })
    return () => controller.abort()
  }, [selected, retry])

  function readList(next: typeof filters) {
    setList(null)
    setListError('')
    setFilters(next)
  }

  function openDetail(id: number) {
    setDetail(null)
    setDetailError('')
    setSelected(id)
  }

  return <div className="qc-workspace transfers-workspace">
    <header className="qcw-header"><div><div className="qcw-eyebrow">KHO / DỰ BÁO</div><h1>Dự báo nhu cầu</h1>
      <p>Dự báo 30 ngày theo SKU, cửa hàng và nguồn dữ liệu.</p></div></header>
    {selected === null ? <section className="qcw-panel">
      <form className="qcw-toolbar" onSubmit={event => { event.preventDefault(); readList({ sku, store, page: '1' }) }}>
        <Field label="Mã SKU" value={sku} onChange={event => setSku(event.target.value)} />
        <Field label="Mã cửa hàng" value={store} onChange={event => setStore(event.target.value)} />
        <button className="qcw-button">Tìm dự báo</button>
      </form>
      {listError ? <p role="alert">{listError}</p> : !list ? <p role="status">Đang tải dự báo…</p> : !list.results.length ?
        <Empty title="Chưa có dự báo phù hợp">Kiểm tra bộ lọc hoặc phạm vi điểm tồn.</Empty> : <>
        <div className="qcw-table-wrap"><table className="qcw-table">
          <thead><tr><th>SKU</th><th>Cửa hàng / điểm tồn</th><th>Ngày chốt</th><th>Trạng thái</th>
            {horizons.map(days => <th key={days}>{days} ngày</th>)}<th>Chi tiết</th></tr></thead>
          <tbody>{list.results.map(row => <tr key={row.id}>
            <td><strong>{row.sku}</strong><small>{row.product_name} · {row.unit}</small></td>
            <td>{row.store}<small>{row.location}</small></td><td>{displayDate(row.cutoff)}</td>
            <td><Quality row={row} /><small>{sourceLabel(row.source_kind)}</small></td>
            {horizons.map(days => <td key={days}>{row.totals ? quantity(row.totals[days]) : '—'}</td>)}
            <td><button className="qcw-button" onClick={() => openDetail(row.id)}>Xem dự báo</button></td>
          </tr>)}</tbody></table></div>
        <div className="qcw-pagination"><span>{list.count} kết quả · Trang {list.page}/{list.pages}</span>
          <button className="qcw-button" disabled={list.page <= 1} onClick={() => readList({ ...filters, page: String(list.page - 1) })}>← Trước</button>
          <button className="qcw-button" disabled={list.page >= list.pages} onClick={() => readList({ ...filters, page: String(list.page + 1) })}>Sau →</button></div>
      </>}
    </section> : <section className="qcw-panel">
      <div className="qcw-section-heading"><h2>{detail ? `${detail.sku} · ${detail.store}` : 'Chi tiết dự báo'}</h2>
        <button className="qcw-button" onClick={() => setSelected(null)}>← Danh sách</button></div>
      {detailError ? <div role="alert"><p>{detailError}</p><button className="qcw-button" onClick={() => {
        setDetailError(''); setRetry(value => value + 1)
      }}>Thử lại</button></div> : !detail ? <p role="status">Đang tải chi tiết…</p> : <>
        <Quality row={detail} />
        <dl>
          <dt>Nguồn</dt><dd>{sourceLabel(detail.source_kind)} · {detail.source} · {detail.source_version}</dd>
          <dt>Mô hình</dt><dd>{detail.model_version}</dd>
          <dt>Khoảng lịch sử yêu cầu</dt><dd>{displayDate(detail.history_start)} đến {displayDate(detail.cutoff)}</dd>
          <dt>Lần dự báo #{detail.run_id}</dt><dd>{new Date(detail.created_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</dd>
        </dl>
        {detail.totals && <p>{horizons.map(days => `${days} ngày: ${quantity(detail.totals![days])} ${detail.unit}`).join(' · ')}</p>}
        {detail.days.length ? <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Ngày</th><th>Dự báo ({detail.unit})</th></tr></thead>
          <tbody>{detail.days.map(day => <tr key={day.date}><td>{displayDate(day.date)}</td><td>{quantity(day.quantity)}</td></tr>)}</tbody></table></div> :
          <p>Chuỗi này chưa có đủ 28 ngày lịch sử liên tục tại ngày chốt.</p>}
      </>}
    </section>}
  </div>
}

function sourceLabel(kind: string) {
  if (kind === 'synthetic') return 'Giả lập'
  if (kind === 'operational') return 'Bán tại quầy'
  return kind
}

import { ForecastStudy } from './ForecastStudy'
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

async function fetchJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(url, { signal, credentials: 'same-origin' })
  const payload = await response.json().catch(() => null)
  if (!response.ok) throw new Error(payload?.detail || `Không tải được dự báo (${response.status}).`)
  if (!payload) throw new Error('Phản hồi dự báo không hợp lệ.')
  return payload as T
}

function displayDate(day: string) {
  return day.split('-').reverse().join('/')
}

function modelLabel(version: string) {
  if (version.startsWith('ai-')) return 'Mô hình dự báo ML'
  if (version === 'daily-mean-28d-v1') return 'Trung bình 28 ngày'
  return version
}

function sourceLabel(kind: string) {
  return kind === 'operational' ? 'Dữ liệu vận hành' : kind === 'synthetic' ? 'Dữ liệu giả lập' : 'Chưa xác minh · chỉ xem'
}

function Quality({ row }: { row: Forecast }) {
  return <Badge tone={row.quality === 'READY' ? 'success' : 'warning'}>
    {row.quality === 'READY' ? 'Có dự báo' : 'Thiếu lịch sử gần đây'}
  </Badge>
}

function DailyChart({ row }: { row: ForecastDetail }) {
  if (!row.days.length) return null
  const peak = Math.max(...row.days.map(day => Number(day.quantity)))
  if (!peak) return <p role="status">Dự báo bằng 0 trong cả kỳ. Cần xem lại lịch sử bán và tình trạng hết hàng trước khi duyệt.</p>
  return <figure style={{ margin: '1rem 0' }}>
    <figcaption>Lượng dự báo mỗi ngày · Cao nhất {peak.toLocaleString('vi-VN', {maximumFractionDigits:6})} {row.unit}</figcaption>
    <svg viewBox="0 0 600 100" style={{width:'100%', maxWidth:720}} role="img" aria-label="Lượng dự báo theo ngày, chi tiết trong bảng bên dưới">
      {row.days.map((day,i) => {
        const height = 90 * Number(day.quantity) / peak
        return <rect key={day.date} x={20*i+1} y={92-height} height={height} width={17} fill="#156b77">
          <title>{displayDate(day.date)} · {quantity(day.quantity)} {row.unit}</title>
        </rect>
      })}
    </svg>
    <div style={{display:'flex', justifyContent:'space-between',maxWidth:720}}>
      <span>{displayDate(row.days[0].date)}</span><span>{displayDate(row.days[row.days.length-1].date)}</span>
    </div>
  </figure>
}

export default function DemandForecastsPage(_props: { csrfToken?: string }) {
  const [sku, setSku] = useState('')
  const [store, setStore] = useState('')
  const [filters, setFilters] = useState({ sku: '', store: '', page: '1' })
  const [list, setList] = useState<ForecastList | null>(null)
  const [listError, setListError] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [detail, setDetail] = useState<ForecastDetail | null>(null)

  const [detailError, setDetailError] = useState('')
  const [retry, setRetry] = useState(0)


  const [reloadTick, setReloadTick] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    void fetchJson<ForecastList>(`${endpoint}?${new URLSearchParams(filters)}`, controller.signal).then(value => {
      if (!controller.signal.aborted) setList(value)
    }).catch(error => { if (!controller.signal.aborted) setListError(error.message) })
    return () => controller.abort()
  }, [filters, reloadTick])

  useEffect(() => {
    if (selected === null) return
    const controller = new AbortController()
    void fetchJson<ForecastDetail>(`${endpoint}?id=${selected}`, controller.signal).then(value => {
      if (!controller.signal.aborted) setDetail(value)
    }).catch(error => { if (!controller.signal.aborted) setDetailError(error.message) })
    return () => controller.abort()
  }, [selected, retry, reloadTick])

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
    <header className="qcw-header">
      <div>
        <h1>Dự báo nhu cầu (30 ngày)</h1>
        <p>Dự báo nhu cầu bán hàng 30 ngày theo SKU và cửa hàng, chỉ dùng nguồn POS đã xác minh để lập đề xuất.</p>
      </div>
      <button
        type="button"
        className="qcw-button qcw-button--primary"
        onClick={() => setReloadTick(t => t + 1)}
      >
        Tải lại dự báo
      </button>
    </header>


    <ForecastStudy />
    {selected === null ? <section className="qcw-panel">
      <form className="qcw-toolbar" onSubmit={event => { event.preventDefault(); readList({ sku, store, page: '1' }) }}>
        <Field label="Mã SKU" value={sku} onChange={event => setSku(event.target.value)} />
        <Field label="Mã cửa hàng" value={store} onChange={event => setStore(event.target.value)} />
        <button className="qcw-button">Tìm dự báo</button>
      </form>
      {listError ? <p role="alert">{listError}</p> : !list ? <p role="status">Đang tải dự báo…</p> : !list.results.length ?
        <Empty title="Chưa có dự báo phù hợp">Kiểm tra bộ lọc và nguồn bán tại quầy đã xác nhận đủ 28 ngày.</Empty> : <>
        <div className="qcw-table-wrap"><table className="qcw-table">
          <thead><tr><th>SKU</th><th>Cửa hàng / điểm tồn</th><th>Mô hình &amp; Ngày chốt</th><th>Trạng thái</th>
            {horizons.map(days => <th key={days}>{days} ngày</th>)}<th>Chi tiết</th></tr></thead>
          <tbody>{list.results.map(row => <tr key={row.id}>
            <td><strong>{row.sku}</strong><small>{row.product_name} · {row.unit}</small></td>
            <td>{row.store}<small>{row.location}</small></td>
            <td><strong>{modelLabel(row.model_version)}</strong><small>{displayDate(row.cutoff)} · Run #{row.run_id}</small></td>
            <td><Quality row={row} /><small>{sourceLabel(row.source_kind)}</small></td>
            {horizons.map(days => <td key={days}>{row.totals ? quantity(row.totals[days]) : '—'}</td>)}
            <td><button className="qcw-button" onClick={() => openDetail(row.id)}>Xem biểu đồ</button></td>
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
        <DailyChart row={detail} />
        <dl>
          <dt>Nguồn</dt><dd>{sourceLabel(detail.source_kind)} · {detail.source} · {detail.source_version}</dd>
          <dt>Mô hình</dt><dd>{modelLabel(detail.model_version)} ({detail.model_version})</dd>
          <dt>Kỳ dữ liệu nguồn</dt><dd>{displayDate(detail.history_start)} đến {displayDate(detail.cutoff)}</dd>
          <dt>Lần dự báo #{detail.run_id}</dt><dd>{new Date(detail.created_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</dd>
        </dl>
        {detail.totals && <p>{horizons.map(days => `${days} ngày: ${quantity(detail.totals![days])} ${detail.unit}`).join(' · ')}</p>}
        {detail.days.length ? <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Ngày</th><th>Dự báo ({detail.unit})</th></tr></thead>
          <tbody>{detail.days.map(day => <tr key={day.date}><td>{displayDate(day.date)}</td><td>{quantity(day.quantity)}</td></tr>)}</tbody></table></div> :
          <p>Chuỗi này chưa có đủ lịch sử liên tục tại ngày chốt.</p>}
      </>}
    </section>}
  </div>
}

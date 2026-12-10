import { useEffect, useState } from 'react'
import { Badge, Empty, Field } from './qc/Controls'
import { quantity } from './qc/workflow'
import './qc/qc.css'
import './transfers.css'

const endpoint = '/api/inventory/demand-forecasts/'
const aiAnalyticsEndpoint = '/api/inventory/ai/demand-forecasts/'
const aiRunEndpoint = '/api/inventory/ai/demand-forecasts/run/'
const horizons = ['7', '14', '30'] as const

type Forecast = {
  id: number; run_id: number; sku: string; product_name: string; unit: string; store: string; location: string;
  source: string; source_version: string; source_kind: string; model_version: string; created_at: string;
  cutoff: string; history_start: string; quality: string; totals: Record<(typeof horizons)[number], string> | null;
}
type ForecastDetail = Forecast & { days: { date: string; quantity: string }[] }
type ForecastList = { results: Forecast[]; count: number; page: number; pages: number }

type BacktestMetrics = { mae: number; rmse: number; mape: number }
type AiSummary = {
  has_ai_run: boolean
  latest_ai_run_id: number | null
  latest_ai_cutoff?: string | null
  model_version: string
  algorithm: string
  series_evaluated: number
  total_pairs?: number
  backtest: {
    window_days: number
    ai: BacktestMetrics
    baseline_28d: BacktestMetrics
    mae_improvement_pct: number
    rmse_improvement_pct: number
  } | null
}

type SeriesChartData = {
  series_id: number
  sku: string
  product_name: string
  unit: string
  store: string
  model_version: string
  algorithm: string
  cutoff: string
  trend_pct: number
  error_std: number
  ai_metrics: BacktestMetrics
  baseline_metrics: BacktestMetrics
  history: { date: string; quantity: number }[]
  forecast: { date: string; quantity: number; lower: number; upper: number }[]
}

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

function shortDate(day: string) {
  const parts = day.split('-')
  return parts.length === 3 ? `${parts[2]}/${parts[1]}` : day
}

function modelLabel(version: string) {
  if (version.startsWith('ai-')) return 'AI Ensemble (GBR + Ridge)'
  if (version === 'daily-mean-28d-v1') return 'Trung bình 28 ngày'
  return version
}

function sourceLabel(kind: string) {
  return kind === 'operational' ? 'Dữ liệu vận hành' : kind === 'synthetic' ? 'Dữ liệu giả lập' : kind
}

function Quality({ row }: { row: Forecast }) {
  return <Badge tone={row.quality === 'READY' ? 'success' : 'warning'}>
    {row.quality === 'READY' ? 'Có dự báo' : 'Thiếu lịch sử gần đây'}
  </Badge>
}

function ForecastSvgChart({ chart }: { chart: SeriesChartData }) {
  const hist = chart.history
  const fc = chart.forecast
  const allPoints = [
    ...hist.map(p => p.quantity),
    ...fc.map(p => p.upper),
    ...fc.map(p => p.quantity),
  ]
  const maxY = Math.max(1, ...allPoints) * 1.12
  const totalN = hist.length + fc.length
  const W = 720
  const H = 220
  const padL = 44
  const padR = 16
  const padT = 18
  const padB = 30
  const plotW = W - padL - padR
  const plotH = H - padT - padB

  const xAt = (i: number) => padL + (i / Math.max(1, totalN - 1)) * plotW
  const yAt = (v: number) => padT + plotH - (Math.max(0, v) / maxY) * plotH

  const histPath = hist
    .map((p, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(p.quantity).toFixed(1)}`)
    .join(' ')

  const fcStart = hist.length - 1
  const fcPath = [
    hist.length > 0 ? `M${xAt(fcStart).toFixed(1)},${yAt(hist[fcStart].quantity).toFixed(1)}` : '',
    ...fc.map((p, j) => `${hist.length === 0 && j === 0 ? 'M' : 'L'}${xAt(hist.length + j).toFixed(1)},${yAt(p.quantity).toFixed(1)}`),
  ].join(' ')

  const bandTop = fc.map((p, j) => `${xAt(hist.length + j).toFixed(1)},${yAt(p.upper).toFixed(1)}`).join(' ')
  const bandBottom = [...fc]
    .reverse()
    .map((p, j) => `${xAt(hist.length + (fc.length - 1 - j)).toFixed(1)},${yAt(p.lower).toFixed(1)}`)
    .join(' ')
  const bandPolygon = `${bandTop} ${bandBottom}`

  const cutoffX = xAt(hist.length - 1)
  const yTicks = [0, 0.25, 0.5, 0.75, 1].map(f => maxY * f)

  return <div style={{ margin: '14px 0 18px', border: '1px solid #d9e2ec', borderRadius: 10, padding: 14, background: '#fff' }}>
    <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 8 }}>
      <div>
        <strong style={{ fontSize: 13.5, color: '#0f172a' }}>Biểu đồ 14 ngày lịch sử &amp; 30 ngày dự báo AI ({chart.unit}/ngày)</strong>
        <div style={{ fontSize: 12, color: '#475569', marginTop: 2 }}>
          Xu hướng 14 ngày tới: <strong style={{ color: chart.trend_pct >= 0 ? '#0f766e' : '#b45309' }}>
            {chart.trend_pct >= 0 ? `+${chart.trend_pct}%` : `${chart.trend_pct}%`}
          </strong> · Sai số AI (MAE {chart.ai_metrics.mae}, MAPE {chart.ai_metrics.mape}%) so với TB 28 ngày (MAE {chart.baseline_metrics.mae}, MAPE {chart.baseline_metrics.mape}%)
        </div>
      </div>
      <div style={{ display: 'flex', gap: 14, fontSize: 11.5, color: '#334155' }}>
        <span><span style={{ display: 'inline-block', width: 12, height: 2.5, background: '#334155', verticalAlign: 'middle', marginRight: 5 }} />Lịch sử 14 ngày</span>
        <span><span style={{ display: 'inline-block', width: 12, height: 2.5, background: '#0f766e', verticalAlign: 'middle', marginRight: 5 }} />Dự báo AI 30 ngày</span>
        <span><span style={{ display: 'inline-block', width: 12, height: 8, background: 'rgba(15, 118, 110, 0.16)', verticalAlign: 'middle', marginRight: 5 }} />Khoảng tin cậy 95%</span>
      </div>
    </div>
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height: 'auto', display: 'block' }} role="img" aria-label="Biểu đồ dự báo nhu cầu AI">
      {yTicks.map((tv, idx) => {
        const y = yAt(tv)
        return <g key={idx}>
          <line x1={padL} x2={W - padR} y1={y} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
          <text x={padL - 6} y={y + 3.5} textAnchor="end" fontSize="10" fill="#64748b">{tv.toFixed(1)}</text>
        </g>
      })}
      <line x1={cutoffX} x2={cutoffX} y1={padT} y2={H - padB} stroke="#94a3b8" strokeDasharray="4 4" />
      <text x={cutoffX + 4} y={padT + 10} fontSize="10" fill="#475569">Ngày chốt ({shortDate(chart.cutoff)})</text>
      <polygon points={bandPolygon} fill="rgba(15, 118, 110, 0.14)" />
      <path d={histPath} fill="none" stroke="#334155" strokeWidth="2.2" />
      <path d={fcPath} fill="none" stroke="#0f766e" strokeWidth="2.4" />
      {hist.length > 0 && <text x={padL} y={H - 8} fontSize="10" fill="#64748b">{shortDate(hist[0].date)}</text>}
      {fc.length > 14 && <text x={xAt(hist.length + 14)} y={H - 8} textAnchor="middle" fontSize="10" fill="#64748b">{shortDate(fc[14].date)}</text>}
      {fc.length > 0 && <text x={W - padR} y={H - 8} textAnchor="end" fontSize="10" fill="#64748b">{shortDate(fc[fc.length - 1].date)}</text>}
    </svg>
  </div>
}

export default function DemandForecastsPage({ csrfToken = '' }: { csrfToken?: string }) {
  const [sku, setSku] = useState('')
  const [store, setStore] = useState('')
  const [filters, setFilters] = useState({ sku: '', store: '', page: '1' })
  const [list, setList] = useState<ForecastList | null>(null)
  const [listError, setListError] = useState('')
  const [selected, setSelected] = useState<number | null>(null)
  const [detail, setDetail] = useState<ForecastDetail | null>(null)
  const [detailChart, setDetailChart] = useState<SeriesChartData | null>(null)
  const [detailError, setDetailError] = useState('')
  const [retry, setRetry] = useState(0)

  const [aiSummary, setAiSummary] = useState<AiSummary | null>(null)
  const [runningAi, setRunningAi] = useState(false)
  const [runNotice, setRunNotice] = useState('')
  const [reloadTick, setReloadTick] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    void fetchJson<ForecastList>(`${endpoint}?${new URLSearchParams(filters)}`, controller.signal).then(value => {
      if (!controller.signal.aborted) setList(value)
    }).catch(error => { if (!controller.signal.aborted) setListError(error.message) })
    return () => controller.abort()
  }, [filters, reloadTick])

  useEffect(() => {
    const controller = new AbortController()
    void fetchJson<AiSummary>(aiAnalyticsEndpoint, controller.signal).then(value => {
      if (!controller.signal.aborted) setAiSummary(value)
    }).catch(() => { /* optional summary */ })
    return () => controller.abort()
  }, [reloadTick])

  useEffect(() => {
    if (selected === null) return
    const controller = new AbortController()
    setDetailChart(null)
    void Promise.all([
      fetchJson<ForecastDetail>(`${endpoint}?id=${selected}`, controller.signal),
      fetchJson<SeriesChartData>(`${aiAnalyticsEndpoint}?series_id=${selected}`, controller.signal).catch(() => null),
    ]).then(([detailVal, chartVal]) => {
      if (!controller.signal.aborted) {
        setDetail(detailVal)
        setDetailChart(chartVal)
      }
    }).catch(error => { if (!controller.signal.aborted) setDetailError(error.message) })
    return () => controller.abort()
  }, [selected, retry])

  async function handleRunAiForecast() {
    setRunningAi(true)
    setRunNotice('')
    setListError('')
    try {
      const response = await fetch(aiRunEndpoint, {
        method: 'POST',
        credentials: 'same-origin',
        headers: {
          'Content-Type': 'application/json',
          'X-CSRFToken': csrfToken,
        },
        body: JSON.stringify({}),
      })
      const payload = await response.json().catch(() => null)
      if (!response.ok || !payload) {
        throw new Error(payload?.detail || `Không chạy được dự báo AI (${response.status}).`)
      }
      const bt = payload.backtest
      setRunNotice(
        `Đã huấn luyện mô hình ${payload.model_version} cho ${payload.series_count} chuỗi SKU–cửa hàng (lần chạy #${payload.run_id}). ` +
        (bt ? `Sai số Backtest 14 ngày: MAE ${bt.ai.mae} (giảm ${bt.mae_improvement_pct}% so với TB 28 ngày).` : '')
      )
      setReloadTick(t => t + 1)
    } catch (error) {
      setListError(error instanceof Error ? error.message : 'Lỗi chạy mô hình dự báo AI.')
    } finally {
      setRunningAi(false)
    }
  }

  function readList(next: typeof filters) {
    setList(null)
    setListError('')
    setFilters(next)
  }

  function openDetail(id: number) {
    setDetail(null)
    setDetailChart(null)
    setDetailError('')
    setSelected(id)
  }

  const bt = aiSummary?.backtest

  return <div className="qc-workspace transfers-workspace">
    <header className="qcw-header">
      <div>
        <div className="qcw-eyebrow">KHO / DỰ BÁO NHU CẦU</div>
        <h1>Dự báo nhu cầu AI (30 ngày)</h1>
        <p>Huấn luyện chuỗi thời gian (GradientBoosting + Ridge) và kiểm chứng sai số thực nghiệm theo SKU và cửa hàng.</p>
      </div>
      <button
        type="button"
        className="qcw-button qcw-button--primary"
        onClick={() => void handleRunAiForecast()}
        disabled={runningAi}
      >
        {runningAi ? 'Đang huấn luyện AI…' : 'Chạy dự báo AI (30 ngày)'}
      </button>
    </header>

    {runNotice && <div className="qcw-message" style={{ background: '#f0fdfa', borderColor: '#99f6e4', color: '#115e59' }} role="status">{runNotice}</div>}

    {bt && selected === null && (
      <section className="qcw-panel" aria-label="Đánh giá độ chính xác mô hình AI">
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'baseline', gap: 8, marginBottom: 10 }}>
          <strong style={{ fontSize: 13.5, color: '#0f172a' }}>
            Kiểm chứng Backtest {bt.window_days} ngày: AI Ensemble vs Trung bình 28 ngày
          </strong>
          <span style={{ fontSize: 12, color: '#64748b' }}>
            Mô hình: {aiSummary?.algorithm} · Đánh giá trên {aiSummary?.series_evaluated} chuỗi
          </span>
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: 10 }}>
          <div style={{ padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, background: '#f8fafc' }}>
            <div style={{ fontSize: 11.5, color: '#64748b' }}>MAE — AI Ensemble</div>
            <div style={{ fontSize: 18, fontWeight: 700, color: '#0f766e', fontVariantNumeric: 'tabular-nums' }}>{bt.ai.mae}</div>
            <div style={{ fontSize: 11.5, color: '#475569' }}>TB 28 ngày: {bt.baseline_28d.mae}</div>
          </div>
          <div style={{ padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, background: '#f8fafc' }}>
            <div style={{ fontSize: 11.5, color: '#64748b' }}>RMSE — AI Ensemble</div>
            <div style={{ fontSize: 18, fontWeight: 700, color: '#0f766e', fontVariantNumeric: 'tabular-nums' }}>{bt.ai.rmse}</div>
            <div style={{ fontSize: 11.5, color: '#475569' }}>TB 28 ngày: {bt.baseline_28d.rmse}</div>
          </div>
          <div style={{ padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, background: '#f8fafc' }}>
            <div style={{ fontSize: 11.5, color: '#64748b' }}>MAPE — Sai số tương đối</div>
            <div style={{ fontSize: 18, fontWeight: 700, color: '#0f766e', fontVariantNumeric: 'tabular-nums' }}>{bt.ai.mape}%</div>
            <div style={{ fontSize: 11.5, color: '#475569' }}>TB 28 ngày: {bt.baseline_28d.mape}%</div>
          </div>
          <div style={{ padding: '10px 12px', border: '1px solid #99f6e4', borderRadius: 8, background: '#f0fdfa' }}>
            <div style={{ fontSize: 11.5, color: '#115e59' }}>Mức cải thiện độ chính xác</div>
            <div style={{ fontSize: 18, fontWeight: 700, color: '#0f766e', fontVariantNumeric: 'tabular-nums' }}>
              {bt.mae_improvement_pct >= 0 ? `+${bt.mae_improvement_pct}%` : `${bt.mae_improvement_pct}%`}
            </div>
            <div style={{ fontSize: 11.5, color: '#115e59' }}>Giảm sai số MAE so với Baseline</div>
          </div>
        </div>
      </section>
    )}

    {selected === null ? <section className="qcw-panel">
      <form className="qcw-toolbar" onSubmit={event => { event.preventDefault(); readList({ sku, store, page: '1' }) }}>
        <Field label="Mã SKU" value={sku} onChange={event => setSku(event.target.value)} />
        <Field label="Mã cửa hàng" value={store} onChange={event => setStore(event.target.value)} />
        <button className="qcw-button">Tìm dự báo</button>
      </form>
      {listError ? <p role="alert">{listError}</p> : !list ? <p role="status">Đang tải dự báo…</p> : !list.results.length ?
        <Empty title="Chưa có dự báo phù hợp">Kiểm tra bộ lọc hoặc bấm "Chạy dự báo AI (30 ngày)" ở góc trên.</Empty> : <>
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
        {detailChart && <ForecastSvgChart chart={detailChart} />}
        <dl>
          <dt>Nguồn</dt><dd>{sourceLabel(detail.source_kind)} · {detail.source} · {detail.source_version}</dd>
          <dt>Mô hình</dt><dd>{modelLabel(detail.model_version)} ({detail.model_version})</dd>
          <dt>Khoảng lịch sử huấn luyện</dt><dd>{displayDate(detail.history_start)} đến {displayDate(detail.cutoff)}</dd>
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

import './forecast-review.css'
import { useEffect, useState } from 'react'
import { Badge, Empty, Field } from './qc/Controls'
import { quantity } from './qc/workflow'
import ReplenishmentProposals from './ReplenishmentProposals'
import PurchaseReplenishment from './PurchaseReplenishment'
import './qc/qc.css'

const checks = {
  MISSING_POLICY: 'SKU và cửa hàng chưa có cấu hình thời gian giao và tồn an toàn có hiệu lực.',
  MISSING_FORECAST: 'Chưa có dự báo hợp lệ cho nguồn đã chọn. Vận hành cần dữ liệu POS đủ 28 ngày đã xác minh. Kho không tự thay bằng dữ liệu mô phỏng.',
  INSUFFICIENT_HISTORY: 'Lần dự báo đã chọn thiếu lịch sử bán hàng.',
  INSUFFICIENT_FORECAST_COVERAGE: 'Dự báo không phủ hết thời gian giao kể từ ngày mai.',
}
const metrics = {
  lead_time_demand: 'Nhu cầu trong thời gian giao', safety_stock: 'Tồn an toàn',
  available: 'Khả dụng đủ hạn', confirmed_incoming: 'Đang về đủ hạn, dự kiến đến trong kỳ',
  inventory_position: 'Vị thế tồn', reorder_point: 'Điểm đặt hàng lại', shortfall: 'Thiếu hụt',
}
const stockLabels = { physical: 'Vật lý', reserved: 'Đang giữ', quarantined: 'Cách ly', expired_available: 'Không đủ hạn đến cuối kỳ' }
const sourceLabels = {
  eligible_available: 'Khả dụng đủ điều kiện điều chuyển', planned_demand: 'Nhu cầu kế hoạch',
  safety_stock: 'Tồn an toàn tại nguồn', protected: 'Tổng lượng cần bảo vệ', surplus: 'Lượng dư ở nguồn',
  possible: 'Có thể đáp ứng cho cửa hàng này', remaining_shortfall: 'Thiếu hụt còn lại',
}

type CentralSource =
  | { status: 'SOURCE_UNAVAILABLE' }
  | { status: 'MISSING_PLAN' | 'MISSING_QUANTITY_STEP'; location: string }
  | { status: 'READY'; location: string; plan_id: number; effective_from: string; calculation: Record<keyof typeof sourceLabels, string> }

type Preview = {
  status: 'READY' | keyof typeof checks; as_of: string; sku: string; product_name: string; unit: string;
  store: string; location: string; policy: { id: number; effective_from: string; lead_time_days: number; safety_stock: string } | null;
  forecast: { run_id: number; model_version: string; cutoff: string; source: string; source_version: string;
    totals?: Record<string,string>; silent_history?: boolean;
    window_start?: string; window_end?: string } | null;
  calculation: Record<keyof typeof metrics, string> | null; stock: Record<keyof typeof stockLabels, string> | null;
  projected_stockout?: string | null;
  incoming?: { outstanding: string; excluded: string; estimates: { eta: string | null; quantity: string; counted: boolean }[] };
  central_source: CentralSource | null;
}

type AllocationPreview = {
  sku: string; product_name: string; unit: string; as_of: string; can_create: boolean;
} & ({
  status: 'MISSING_PLAN' | 'MISSING_QUANTITY_STEP';
} | {
  status: 'READY'; quantity_step: string; total_allocated: string; remaining_surplus: string;
  source: { location: string; plan_id: number; calculation: { surplus: string } };
  allocations: { store: string; location: string; priority: number; projected_stockout: string | null;
    shortfall: string; allocated: string; remaining_shortfall: string }[];
  skipped: { store: string; location: string; status: keyof typeof checks }[];
})

type AiUrgency = 'CRITICAL' | 'REORDER' | 'EXPIRY_RISK' | 'HEALTHY'
type AiRecItem = {
  sku: string
  product_name: string
  unit: string
  store: string
  location: string
  urgency: AiUrgency
  priority_score: number
  available: string
  incoming: string
  inventory_position: string
  expiring_soon_14d: string
  avg_daily_demand_ai: number
  trend_pct: number
  lead_time_days: number
  dynamic_safety_stock: string
  reorder_point_ai: string
  days_of_supply: number
  projected_stockout: string | null
  recommended_order_qty: string
  central_surplus: string
  fulfillment_channel: 'TRANSFER_CENTRAL' | 'SPLIT_CENTRAL_AND_PO' | 'PURCHASE_ORDER' | 'NONE'
  best_supplier_code: string | null
  best_supplier_name: string | null
  best_unit_price: string | null
  estimated_cost: string
  reason: string
}

type AiRecPayload = {
  as_of: string
  model_version: string
  algorithm: string
  summary: {
    total_evaluated: number
    critical_count: number
    reorder_count: number
    expiry_risk_count: number
    healthy_count: number
    total_estimated_cost: string
  }
  recommendations: AiRecItem[]
}

const urgencyMeta: Record<AiUrgency, { label: string; tone: 'danger' | 'warning' | 'success' | 'neutral' }> = {
  CRITICAL: { label: 'Khẩn cấp', tone: 'danger' },
  REORDER: { label: 'Cần nhập', tone: 'warning' },
  EXPIRY_RISK: { label: 'Cận date', tone: 'warning' },
  HEALTHY: { label: 'An toàn', tone: 'success' },
}

const channelLabel: Record<AiRecItem['fulfillment_channel'], string> = {
  TRANSFER_CENTRAL: 'Điều chuyển kho TT',
  SPLIT_CENTRAL_AND_PO: 'Kho TT + Đặt PO',
  PURCHASE_ORDER: 'Đặt mua NCC (PO)',
  NONE: 'Không cần nhập',
}

function dateLabel(value: string) { return value.split('-').reverse().join('/') }

function vnd(raw: string | null | undefined) {
  const n = Number(raw || 0)
  if (!Number.isFinite(n) || n <= 0) return '—'
  return `${Math.round(n).toLocaleString('vi-VN')} ₫`
}

export default function ReplenishmentPreviewPage({ csrfToken, staff }: { csrfToken: string; staff?: boolean }) {
  const [sku, setSku] = useState('')
  const [store, setStore] = useState('')
  const [simulation, setSimulation] = useState(false)
  const [mode, setMode] = useState<'ai' | 'store' | 'allocation'>('store')
  const [query, setQuery] = useState<{ sku: string; store: string | null } | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [allocation, setAllocation] = useState<AllocationPreview | null>(null)
  const [error, setError] = useState('')
  const [showProposals, setShowProposals] = useState(false)
  const [proposalSku, setProposalSku] = useState('')
  const [purchase, setPurchase] = useState(false)

  useEffect(() => {
    if (window.location.hash === '#danh-muc') {
      window.location.replace('/warehouse/catalog/locations')
    }
  }, [])

  // AI replenishment recommendations state
  const [aiData, setAiData] = useState<AiRecPayload | null>(null)
  const [aiError, setAiError] = useState('')
  const [aiLoading, setAiLoading] = useState(false)
  const [urgencyFilter, setUrgencyFilter] = useState<'' | AiUrgency>('')
  const [aiSearch, setAiSearch] = useState('')

  useEffect(() => {
    if (mode !== 'ai' || showProposals) return
    const controller = new AbortController()
    queueMicrotask(() => {
      if (controller.signal.aborted) return
      setAiLoading(true)
      setAiError('')
      setAiData(null)
    })
    const params = new URLSearchParams()
    if (urgencyFilter) params.set('urgency', urgencyFilter)
    if (aiSearch.trim()) params.set('q', aiSearch.trim())
    void fetch(`/api/inventory/ai/replenishment-recommendations/?${params}`, {
      signal: controller.signal,
      credentials: 'same-origin',
    })
      .then(async response => {
        const value = await response.json().catch(() => null)
        if (!response.ok || !value) throw new Error(value?.detail || `Không tải được gợi ý AI (${response.status}).`)
        if (!controller.signal.aborted) setAiData(value as AiRecPayload)
      })
      .catch(cause => { if (!controller.signal.aborted) setAiError(cause.message) })
      .finally(() => { if (!controller.signal.aborted) setAiLoading(false) })
    return () => controller.abort()
  }, [mode, showProposals, urgencyFilter, aiSearch])

  useEffect(() => {
    if (!query || mode === 'ai') return
    const controller = new AbortController()
    const endpoint = query.store === null ? 'allocation-preview' : 'preview'
    const params = new URLSearchParams({ sku: query.sku })
    if (query.store !== null && simulation) params.set('simulation', '1')
    if (query.store !== null) params.set('store', query.store)
    void fetch(`/api/inventory/replenishment/${endpoint}/?${params}`, { signal: controller.signal })
      .then(async response => {
        const value = await response.json().catch(() => null)
        if (!response.ok || !value) throw new Error(value?.detail || `Không tải được kết quả (${response.status}).`)
        if (controller.signal.aborted) return
        if (query.store === null) setAllocation(value as AllocationPreview)
        else setPreview(value as Preview)
      }).catch(cause => { if (!controller.signal.aborted) setError(cause.message) })
    return () => controller.abort()
  }, [query, mode, simulation])

  function clearResult() {
    setError('')
    setPreview(null)
    setAllocation(null)
  }

  return <div className="qc-workspace">
    <header className="qcw-header"><div>
      <h1>Gợi ý nhập hàng &amp; Bổ sung kho</h1>
      <p>Đề xuất dùng lịch sử POS đã xác minh và chính sách tồn an toàn.</p></div>
      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
        {!staff && !purchase && (
          <button type="button" className="qcw-button"
            onClick={() => { setShowProposals(!showProposals); setProposalSku('') }}>
            {showProposals ? 'Quay lại gợi ý nhập hàng' : 'Hồ sơ đề xuất'}
          </button>
        )}
      </div>
    </header>
    {!staff && <div className="qcw-toolbar" role="group" aria-label="Loại đề xuất">
      <button type="button" className={`qcw-button ${!purchase ? 'qcw-button--primary' : ''}`} aria-pressed={!purchase} onClick={() => setPurchase(false)}>Điều chuyển</button>
      <button type="button" className={`qcw-button ${purchase ? 'qcw-button--primary' : ''}`} aria-pressed={purchase} onClick={() => setPurchase(true)}>Mua bổ sung (PO)</button>
    </div>}
    {purchase ? <PurchaseReplenishment csrfToken={csrfToken} /> : <>
    {showProposals ? <ReplenishmentProposals csrfToken={csrfToken} createSku={proposalSku} /> : <>
    <section className="qcw-panel">
      <div className="qcw-toolbar" role="group" aria-label="Chế độ xem gợi ý nhập hàng">
        {([
          { id: 'store', label: 'Tra cứu 1 cửa hàng' },
          { id: 'allocation', label: 'Phân bổ kho trung tâm' },
        ] as const).map(option => <button key={option.id} type="button"
          className={`qcw-button ${mode === option.id ? 'qcw-button--primary' : ''}`} aria-pressed={mode === option.id}
          onClick={() => { if (mode !== option.id) { clearResult(); setQuery(null); setSimulation(false); setMode(option.id) } }}>
          {option.label}
        </button>)}
      </div>

      {mode === 'ai' ? <>
        {aiData && (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 10, margin: '12px 0' }}>
            <div style={{ padding: '10px 12px', border: '1px solid #fecaca', borderRadius: 8, background: '#fef2f2' }}>
              <div style={{ fontSize: 11.5, color: '#991b1b' }}>Khẩn cấp (sắp hết hàng)</div>
              <div style={{ fontSize: 19, fontWeight: 700, color: '#b91c1c', fontVariantNumeric: 'tabular-nums' }}>{aiData.summary.critical_count}</div>
            </div>
            <div style={{ padding: '10px 12px', border: '1px solid #fde68a', borderRadius: 8, background: '#fffbeb' }}>
              <div style={{ fontSize: 11.5, color: '#92400e' }}>Cần đặt hàng lại (dưới ROP)</div>
              <div style={{ fontSize: 19, fontWeight: 700, color: '#b45309', fontVariantNumeric: 'tabular-nums' }}>{aiData.summary.reorder_count}</div>
            </div>
            <div style={{ padding: '10px 12px', border: '1px solid #cbd5e1', borderRadius: 8, background: '#f8fafc' }}>
              <div style={{ fontSize: 11.5, color: '#475569' }}>Có lô cận date (14 ngày)</div>
              <div style={{ fontSize: 19, fontWeight: 700, color: '#334155', fontVariantNumeric: 'tabular-nums' }}>{aiData.summary.expiry_risk_count}</div>
            </div>
            <div style={{ padding: '10px 12px', border: '1px solid #99f6e4', borderRadius: 8, background: '#f0fdfa' }}>
              <div style={{ fontSize: 11.5, color: '#115e59' }}>Dự toán nhập ưu tiên</div>
              <div style={{ fontSize: 17, fontWeight: 700, color: '#0f766e', fontVariantNumeric: 'tabular-nums' }}>{vnd(aiData.summary.total_estimated_cost)}</div>
            </div>
          </div>
        )}

        <div className="qcw-toolbar" style={{ alignItems: 'flex-end' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {([
              { key: '', label: 'Tất cả' },
              { key: 'CRITICAL', label: 'Khẩn cấp' },
              { key: 'REORDER', label: 'Cần nhập' },
              { key: 'EXPIRY_RISK', label: 'Cận date' },
              { key: 'HEALTHY', label: 'An toàn' },
            ] as const).map(f => (
              <button
                key={f.key || 'ALL'}
                type="button"
                onClick={() => setUrgencyFilter(f.key)}
                className={`qcw-button ${urgencyFilter === f.key ? 'qcw-button--primary' : ''}`}
              >
                {f.label}
              </button>
            ))}
          </div>
          <Field label="Lọc SKU / cửa hàng" value={aiSearch} onChange={e => setAiSearch(e.target.value)} />
        </div>

        {aiError ? <div className="qcw-message qcw-message--error" role="alert">{aiError}</div> :
          aiLoading && !aiData ? <p role="status">Đang phân tích tồn kho &amp; dự báo AI…</p> :
          !aiData || aiData.recommendations.length === 0 ? <Empty title="Không có mục phù hợp">Thử đổi bộ lọc mức độ ưu tiên hoặc từ khóa SKU.</Empty> : (
          <div className="qcw-table-wrap">
            <table className="qcw-table">
              <thead>
                <tr>
                  <th>Mức độ</th>
                  <th>SKU / Cửa hàng</th>
                  <th>Tồn khả dụng</th>
                  <th>Nhu cầu / ngày</th>
                  <th>Đủ bán</th>
                  <th>SS động / ROP</th>
                  <th>Gợi ý nhập</th>
                  <th>Kênh &amp; NCC giá tốt</th>
                  <th>Thao tác</th>
                </tr>
              </thead>
              <tbody>
                {aiData.recommendations.map(row => {
                  const meta = urgencyMeta[row.urgency]
                  const needOrder = Number(row.recommended_order_qty) > 0
                  return <tr key={`${row.store}-${row.sku}`}>
                    <td>
                      <Badge tone={meta.tone}>{meta.label}</Badge>
                      <small style={{ display: 'block', marginTop: 3 }}>Điểm {row.priority_score}/100</small>
                    </td>
                    <td>
                      <strong>{row.sku} · {row.store}</strong>
                      <small>{row.product_name} ({row.unit})</small>
                      <small style={{ color: '#475569' }}>{row.reason}</small>
                    </td>
                    <td>
                      <strong>{quantity(row.available)}</strong>
                      {Number(row.incoming) > 0 && <small>Đang về: +{quantity(row.incoming)}</small>}
                      {Number(row.expiring_soon_14d) > 0 && <small style={{ color: '#b45309' }}>Cận date: {quantity(row.expiring_soon_14d)}</small>}
                    </td>
                    <td>
                      <strong>{row.avg_daily_demand_ai}</strong> {row.unit}
                      <small>{row.trend_pct >= 0 ? `+${row.trend_pct}%` : `${row.trend_pct}%`} (14 ngày)</small>
                    </td>
                    <td>
                      <strong>{row.days_of_supply} ngày</strong>
                      <small>Giao hàng: {row.lead_time_days} ngày</small>
                    </td>
                    <td>
                      SS: <strong>{quantity(row.dynamic_safety_stock)}</strong>
                      <small>ROP: {quantity(row.reorder_point_ai)}</small>
                    </td>
                    <td>
                      <strong style={{ color: needOrder ? '#0f766e' : '#64748b' }}>
                        {needOrder ? `${quantity(row.recommended_order_qty)} ${row.unit}` : '0'}
                      </strong>
                      {needOrder && <small>{vnd(row.estimated_cost)}</small>}
                    </td>
                    <td>
                      <strong>{channelLabel[row.fulfillment_channel]}</strong>
                      <small>{row.best_supplier_name ? `${row.best_supplier_name} (${vnd(row.best_unit_price)})` : 'Chưa có giá NCC duyệt'}</small>
                    </td>
                    <td>
                      {needOrder ? (
                        <button
                          type="button"
                          className="qcw-button qcw-button--primary"
                          onClick={() => { setProposalSku(row.sku); setShowProposals(true) }}
                        >
                          Tạo đề xuất
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="qcw-button"
                          onClick={() => {
                            setSku(row.sku)
                            setStore(row.store)
                            setMode('store')
                            setQuery({ sku: row.sku, store: row.store })
                          }}
                        >
                          Chi tiết
                        </button>
                      )}
                    </td>
                  </tr>
                })}
              </tbody>
            </table>
          </div>
        )}
      </> : <>
      <form className="qcw-toolbar" onSubmit={event => {
        event.preventDefault()
        clearResult()
        setQuery({ sku: sku.trim(), store: mode === 'store' ? store.trim() : null })
      }}>
        <Field label="Mã SKU" required maxLength={128} value={sku} onChange={event => setSku(event.target.value)} />
        {mode === 'store' && <label><input type="checkbox" checked={simulation} onChange={e => {
          clearResult(); setQuery(null); setSimulation(e.target.checked)
        }} /> Mô phỏng · chỉ xem</label>}
        {mode === 'store' && <Field label="Mã cửa hàng" required maxLength={128} value={store} onChange={event => setStore(event.target.value)} />}
        <button className="qcw-button qcw-button--primary" disabled={!sku.trim() || (mode === 'store' && !store.trim())}>
          {mode === 'store' ? 'Tính thiếu hụt' : 'Xem trước phân bổ'}
        </button>
      </form>
      {error ? <div className="qcw-message qcw-message--error" role="alert">{error}</div> : !query ?
        (mode === 'store' ? <Empty title="Chọn SKU và cửa hàng">Nhập mã SKU và mã cửa hàng trong phạm vi bạn được giao.</Empty>
          : <Empty title="Chọn SKU để xem phân bổ">Cần quyền xem tồn tại kho trung tâm và các cửa hàng cần tra cứu.</Empty>) :
        query.store === null ? (allocation ? <AllocationResult preview={allocation}
          onPropose={staff ? undefined : () => { setProposalSku(allocation.sku); setShowProposals(true) }} /> : <p role="status">Đang tính phân bổ…</p>) : !preview ?
        <p role="status">Đang tính thiếu hụt…</p> : <>
          <div className="qcw-section-heading"><div><h2>{preview.sku} · {preview.product_name}</h2>
            <p>{preview.store} · {preview.location} · Ngày đánh giá {dateLabel(preview.as_of)}</p></div>
            <Badge tone={preview.status === 'READY' ? 'success' : 'warning'}>{preview.status === 'READY' ? 'Đã tính' : 'Chưa thể tính'}</Badge></div>
          {preview.status !== 'READY' && <p role="status">{checks[preview.status]}</p>}
          {preview.policy && <p>Cấu hình #{preview.policy.id} · Hiệu lực {dateLabel(preview.policy.effective_from)} · Giao {preview.policy.lead_time_days} ngày · Tồn an toàn {quantity(preview.policy.safety_stock)} {preview.unit}</p>}
          {preview.forecast && <p>Dự báo #{preview.forecast.run_id} · {preview.forecast.model_version} · Chốt {dateLabel(preview.forecast.cutoff)}<br />
            {simulation ? 'Mô phỏng · chỉ xem' : 'POS đã xác minh'} · {preview.forecast.source} · {preview.forecast.source_version}
            {preview.forecast.window_start && preview.forecast.window_end && <> · Kỳ tính {dateLabel(preview.forecast.window_start)}–{dateLabel(preview.forecast.window_end)}</>}</p>}
          {preview.calculation && <div className="forecast-explain">
            <p><strong>Thiếu {quantity(preview.calculation.shortfall)} {preview.unit}</strong> · Nhu cầu trong kỳ cộng tồn an toàn, trừ khả dụng đủ hạn và hàng đang về đủ điều kiện. Mức thiếu thấp nhất là 0.</p>
            {preview.forecast?.totals && <p>Dự báo tính từ ngày sau mốc chốt · {[7,14,30].map(day =>
              day + ' ngày ' + quantity(preview.forecast!.totals![day]) + ' ' + preview.unit).join(' · ')}</p>}
            {preview.forecast?.silent_history && <p role="status" className="forecast-notice">Dự báo bằng 0. Hãy kiểm tra ngày hết hàng và lịch sử bán 28 ngày trước khi duyệt. Không tự điều chỉnh lượng.</p>}
            <p>Nếu chỉ dùng tồn đủ hạn hiện có, {preview.projected_stockout ? 'dự kiến hết vào ' + dateLabel(preview.projected_stockout) : 'chưa thấy hết hàng trong kỳ dự báo còn lại'}.</p>
            {preview.incoming && <details>
              <summary>Đang về {quantity(preview.incoming.outstanding)} {preview.unit} · Loại khỏi kỳ tính {quantity(preview.incoming.excluded)} {preview.unit}</summary>
              <p>Chỉ xét lượng đã xuất còn chưa nhận, sau khi trừ thiếu đã đóng. Ngày đến ước tính bằng ngày xuất cộng thời gian giao. Lô phải đủ hạn đến cuối kỳ. Lượng đã nhận nằm trong tồn vật lý.</p>
              {preview.incoming.estimates.map((row,i) => <p key={i}>{quantity(row.quantity)} {preview.unit} · {row.eta ? 'Dự kiến ' + dateLabel(row.eta) : 'Chưa rõ ngày đến'} · {row.counted ? 'Tính vào kỳ' : 'Đã loại'}</p>)}
            </details>}
          </div>}
          {preview.calculation && <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Căn cứ</th><th>Lượng ({preview.unit})</th></tr></thead>
            <tbody>{Object.entries(preview.calculation).map(([key, amount]) => <tr key={key}><th scope="row">{metrics[key as keyof typeof metrics]}</th><td>{quantity(amount)}</td></tr>)}</tbody></table></div>}
          {preview.stock && <p>{Object.entries(preview.stock).map(([key, amount]) => `${stockLabels[key as keyof typeof stockLabels]}: ${quantity(amount)} ${preview.unit}`).join(' · ')}</p>}
        </>}
      </>}
    </section>
    {mode === 'store' && query && preview?.central_source && <SourcePreview source={preview.central_source} unit={preview.unit} />}
    </>}</>}
  </div>
}

function SourcePreview({ source, unit }: { source: CentralSource; unit: string }) {
  return <section className="qcw-panel" aria-labelledby="central-source">
    <div className="qcw-section-heading"><div>
      <h2 id="central-source">Khả năng điều chuyển từ kho trung tâm</h2>
      {source.status === 'READY' && <p>{source.location} · Kế hoạch #{source.plan_id} · Hiệu lực từ {dateLabel(source.effective_from)}</p>}
    </div></div>
    {source.status === 'SOURCE_UNAVAILABLE' && <p role="status">Không có dữ liệu nguồn trung tâm trong phạm vi xem của bạn.</p>}
    {source.status === 'MISSING_QUANTITY_STEP' && <p role="status">Chưa có bước số lượng SKU.</p>}
    {source.status === 'MISSING_PLAN' && <p role="status">{source.location} chưa có kế hoạch và tồn an toàn có hiệu lực cho SKU này.</p>}
    {source.status === 'READY' && <>
      <div className="qcw-table-wrap"><table className="qcw-table">
        <thead><tr><th>Căn cứ nguồn</th><th>Lượng ({unit})</th></tr></thead>
        <tbody>{Object.entries(source.calculation).map(([key, amount]) => <tr key={key}>
          <th scope="row">{sourceLabels[key as keyof typeof sourceLabels]}</th><td>{quantity(amount)}</td>
        </tr>)}</tbody>
      </table></div>
      <p>Lượng dư đã trừ nhu cầu kế hoạch và tồn an toàn tại nguồn. Lượng có thể đáp ứng được làm tròn xuống theo bước SKU, trước khi phân bổ giữa các cửa hàng. Cần người khác có quyền duyệt phiếu trước khi xuất.</p>
    </>}
  </section>
}

function AllocationResult({ preview, onPropose }: { preview: AllocationPreview; onPropose?: () => void }) {
  return <>
    <div className="qcw-section-heading"><div><h2>{preview.sku} · {preview.product_name}</h2>
      <p>Ngày đánh giá {dateLabel(preview.as_of)} · Cửa hàng trong phạm vi xem</p></div></div>
    {preview.status === 'READY' ? <>
      <p>{preview.source.location} · Kế hoạch #{preview.source.plan_id} · Bước lượng {quantity(preview.quantity_step)} {preview.unit}</p>
      <p>Dư tại nguồn <strong>{quantity(preview.source.calculation.surplus)}</strong> · Phân bổ dự kiến <strong>{quantity(preview.total_allocated)}</strong> · Còn dư <strong>{quantity(preview.remaining_surplus)}</strong> {preview.unit}</p>
      {preview.allocations.length === 0 ? <p role="status">Chưa có cửa hàng đủ căn cứ và có thiếu hụt.</p> :
        <div className="qcw-table-wrap"><table className="qcw-table">
          <thead><tr><th>Ưu tiên</th><th>Cửa hàng</th><th>Ngày dự kiến hết hàng</th><th>Thiếu ({preview.unit})</th><th>Phân bổ</th><th>Còn thiếu</th></tr></thead>
          <tbody>{preview.allocations.map(row => <tr key={row.store}>
            <td>{row.priority}</td><th scope="row">{row.store} · {row.location}</th>
            <td>{row.projected_stockout ? dateLabel(row.projected_stockout) : 'Chưa thấy trong kỳ dự báo'}</td>
            <td>{quantity(row.shortfall)}</td><td>{quantity(row.allocated)}</td><td>{quantity(row.remaining_shortfall)}</td>
          </tr>)}</tbody>
        </table></div>}
      {preview.skipped.length > 0 && <details><summary>Cửa hàng thiếu căn cứ ({preview.skipped.length})</summary>
        <ul>{preview.skipped.map(row => <li key={row.store}>{row.store} · {checks[row.status]}</li>)}</ul>
      </details>}
      <p>Ngày dự kiến hết hàng tính từ tồn khả dụng tại cửa hàng. Lượng đang về vẫn được tính vào vị thế tồn, nhưng chưa có ngày đến để đưa vào lịch dự kiến hết hàng.</p>
      {onPropose && preview.can_create && Number(preview.total_allocated) > 0 && <button type="button"
        className="qcw-button qcw-button--primary" onClick={onPropose}>Lập hồ sơ đề xuất</button>}
    </> : <p role="status">{preview.status === 'MISSING_PLAN'
      ? 'Chưa có kế hoạch bảo vệ tồn nguồn có hiệu lực cho SKU này.'
      : 'SKU chưa có bước lượng được cấu hình trong danh mục chung.'}</p>}
  </>
}

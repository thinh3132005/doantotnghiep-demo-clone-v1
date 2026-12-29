import './forecast-review.css'
import { useEffect, useState } from 'react'
import { Badge, Empty } from './qc/Controls'
import CatalogLookup from './catalog/CatalogLookup'
import { lookupReplenishmentStore, type Item } from './catalog/locationDirectory'
import { lookupReplenishmentProducts, type Product } from './catalog/productDirectory'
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

function dateLabel(value: string) { return value.split('-').reverse().join('/') }

export default function ReplenishmentPreviewPage({ csrfToken, staff }: { csrfToken: string; staff?: boolean }) {
  const [product, setProduct] = useState<Product | null>(null)
  const [point, setPoint] = useState<Item | null>(null)
  const store = point?.code ?? ''
  const [simulation, setSimulation] = useState(false)
  const [mode, setMode] = useState<'store' | 'allocation'>('store')
  const [query, setQuery] = useState<{ sku: string; store: string | null } | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [allocation, setAllocation] = useState<AllocationPreview | null>(null)
  const [error, setError] = useState('')
  const [showProposals, setShowProposals] = useState(false)
  const [proposalSku, setProposalSku] = useState('')
  const [purchase, setPurchase] = useState(false)
  useEffect(() => {
    if (!query) return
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
  }, [query, simulation])

  function clearResult() {
    setError('')
    setPreview(null)
    setAllocation(null)
  }

  return <div className="qc-workspace">
    <header className="qcw-header"><div><div className="qcw-eyebrow">KHO / BỔ SUNG HÀNG</div>
      <h1>Xem trước thiếu hụt</h1><p>Tính nhu cầu bổ sung tại cửa hàng từ dự báo POS đã xác minh và vị thế tồn. Poisson chỉ dùng trong nghiên cứu M5.</p></div>
      <Badge tone="warning">Thử nghiệm</Badge></header>
    {!staff && <div className="qcw-toolbar" role="group" aria-label="Loại đề xuất">
      <button type="button" className="qcw-button" aria-pressed={!purchase} onClick={() => setPurchase(false)}>Điều chuyển</button>
      <button type="button" className="qcw-button" aria-pressed={purchase} onClick={() => setPurchase(true)}>Mua bổ sung</button>
    </div>}
    {purchase ? <PurchaseReplenishment csrfToken={csrfToken} /> : <>
    {!staff && <div className="qcw-toolbar"><button type="button" className="qcw-button"
      onClick={() => { setShowProposals(!showProposals); setProposalSku('') }}>
      {showProposals ? 'Quay lại xem trước' : 'Hồ sơ đề xuất'}
    </button></div>}
    {showProposals ? <ReplenishmentProposals csrfToken={csrfToken} createSku={proposalSku} /> : <>
    <section className="qcw-panel">
      <div className="qcw-toolbar" role="group" aria-label="Phạm vi xem trước">
        {(['store', 'allocation'] as const).map(option => <button key={option} type="button"
          className={`qcw-button ${mode === option ? 'qcw-button--primary' : ''}`} aria-pressed={mode === option}
          onClick={() => { if (mode !== option) { clearResult(); setQuery(null); setProduct(null); setSimulation(false); setMode(option) } }}>
          {option === 'store' ? 'Một cửa hàng' : 'Phân bổ theo SKU'}
        </button>)}
      </div>
      <form className="qcw-toolbar" onSubmit={event => {
        event.preventDefault()
        if (!product || (mode === 'store' && !store)) return
        clearResult()
        setQuery({ sku: product.sku, store: mode === 'store' ? store : null })
      }}>
        {mode === 'store' && <label><input type="checkbox" checked={simulation} onChange={e => {
          clearResult(); setQuery(null); setSimulation(e.target.checked)
        }} /> Mô phỏng · chỉ xem</label>}
        {mode === 'store' && <CatalogLookup label="Cửa hàng" load={lookupReplenishmentStore} value={point} onChange={next => {
          if (next?.id !== point?.id) { setProduct(null); setQuery(null); clearResult() }
          setPoint(next)
        }} />}
        <CatalogLookup key={mode === 'store' ? store : mode} label="SKU" load={lookupReplenishmentProducts(mode === 'store' ? store : '')}
          value={product} onChange={next => {
            if (next?.id !== product?.id) { setQuery(null); clearResult() }
            setProduct(next)
          }} disabled={mode === 'store' && !store} />
        <button className="qcw-button qcw-button--primary" disabled={!product || (mode === 'store' && !store)}>
          {mode === 'store' ? 'Tính thiếu hụt' : 'Xem trước phân bổ'}
        </button>
      </form>
      {error ? <div className="qcw-message qcw-message--error" role="alert">{error}</div> : !query ?
        (mode === 'store' ? <Empty title="Chọn SKU và cửa hàng">Chọn cửa hàng trong phạm vi được giao, sau đó tra SKU.</Empty>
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
      <p>Lượng dư đã trừ kế hoạch và tồn an toàn ở nguồn. Lượng có thể đáp ứng đã làm tròn xuống theo bước SKU, trước khi phân bổ cho nhiều cửa hàng. Cần duyệt độc lập trước khi xuất.</p>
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
      <p>Ngày dự kiến hết hàng tính từ tồn khả dụng tại cửa hàng. Lượng đang về đủ hạn có ngày đến ước tính trong kỳ được cộng vào vị thế tồn. Ngày dự kiến hết hàng chỉ dựa trên tồn hiện có.</p>
      {onPropose && preview.can_create && Number(preview.total_allocated) > 0 && <button type="button"
        className="qcw-button qcw-button--primary" onClick={onPropose}>Lập hồ sơ đề xuất</button>}
    </> : <p role="status">{preview.status === 'MISSING_PLAN'
      ? 'Chưa có kế hoạch bảo vệ tồn nguồn có hiệu lực cho SKU này.'
      : 'SKU chưa có bước lượng được cấu hình trong danh mục chung.'}</p>}
  </>
}

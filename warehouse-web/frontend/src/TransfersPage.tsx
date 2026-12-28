import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Badge, ConfirmDialog, Empty, Field, QCIcon, Tabs } from './qc/Controls'
import { quantity, dateLabel } from './qc/workflow'
import './qc/qc.css'
import './transfers.css'
import CatalogLookup from './catalog/CatalogLookup'
import { lookupTransferDestination, type Point } from './catalog/locationDirectory'
import { transferLookup } from './catalog/lookup'
import { lookupTransferProducts, type Product } from './catalog/productDirectory'

const blocked = (p:Product) => !(Number(p.capacity?.maximum)>0)
const eligibleProducts = transferLookup(lookupTransferProducts,blocked)

function capacityInfo(p:Product, configure:boolean) {
  const c = p.capacity
  if (!c) return 'Chưa xác định lượng có thể chuyển'
  const fmt = (v:string|null) => v===null ? 'Chưa xác định' : quantity(v)
  return <span style={{display:'block',gridColumn:'1 / -1',whiteSpace:'normal'}}>
    {p.base_unit.name} · Khả dụng {fmt(c.available)} · Đủ QC và hạn dùng {fmt(c.eligible)} · Bảo vệ {fmt(c.protected)} · <strong>Tối đa ước tính {fmt(c.maximum)}</strong>
    {c.reasons.length>0 && <span style={{display:'block'}}>{c.reasons.join(' · ')}. {c.protected===null && (configure ? 'Mở Bảo vệ tồn nguồn.' : 'Liên hệ quản lý để lập kế hoạch nguồn.')}</span>}
  </span>
}

type Location = { id: number; is_active: boolean; code: string; name: string; is_central: boolean; is_store: boolean; actions: string[] }
type Row = { id: number; code: string; source: string; destination: string; status: string; created_by: string }
type Allocation = { id: number; lot_id: number; lot_code: string; expires_on: string | null; quantity: string; received: string; closed_shortage: string; remaining: string }
type Line = { id: number; sku: string; name: string; unit: string; quantity: string; allocations: Allocation[] }
type Issue = { allocation_id: number | null; late_receipts?: { id: number; code: string; good: string; quarantined: string }[]; id: number; kind: string; quantity: string; observed_sku: string; quantity_unit: string; holding_location: string; description: string; recorded_by: string; resolved_by: string | null; resolution: string }
type Detail = Row & { reason: string; lines: Line[]; issues: Issue[]; approved_by: string | null; receipts: { id: number; code: string; received_by: string; received_at: string; lines: { allocation_id: number; good: string; damaged: string }[] }[] }
type Summary = { locations: Location[]; statuses: Record<string,string>; results: Row[]; count: number; page: number; pages: number; plans: { id: number; sku: string; source: string; planned_demand: string; safety_stock: string; effective_from: string; effective_until: string | null; reason: string }[] }
type Decision = { action: string; data: Record<string,unknown>; title: string }
type CreateLine = { id: number; product: Product | null; quantity: string }
const kinds: Record<string,string> = { SHORTAGE: 'Thiếu chưa nhận', DAMAGE: 'Hỏng / quá hạn cách ly', EXCESS: 'Thừa giữ ngoài sổ', WRONG_SKU: 'Sai SKU giữ ngoài sổ' }

async function body(response: Response) {
  const result = await response.json().catch(() => null)
  if (!response.ok) throw new Error(result?.detail || `Không tải được điều chuyển (${response.status}).`)
  if (!result || typeof result !== 'object') throw new Error('Phản hồi máy chủ không hợp lệ.')
  return result
}

export default function TransfersPage({ csrfToken, username }: { csrfToken: string; username: string }) {
  const [summary, setSummary] = useState<Summary | null>(null), [detail,setDetail] = useState<Detail | null>(null)
  const [view,setView] = useState('list'), [draft,setDraft] = useState<Record<string,string>>({})
  const [busy,setBusy] = useState(false), [ready,setReady] = useState(false), [error,setError] = useState(''), [notice,setNotice] = useState('')
  const [query,setQuery] = useState(''), [state,setState] = useState(''), [page,setPage] = useState(1), [filterLocation,setFilterLocation] = useState('')
  const [destination, setDestination] = useState<Point | null>(null)
  const [createLines, setCreateLines] = useState<CreateLine[]>([{ id: 0, product: null, quantity: '' }])
  const nextLine = useRef(1)
  const [decision,setDecision] = useState<Decision | null>(null)
  const lock = useRef(false), requests = useRef(new Map<string,string>())
  const draftKey = (key: string) => ['action-reason','receipt-code','receipt-reason','kind','allocation_id','quantity','observed_sku','quantity_unit','holding_location','issue-reason'].includes(key) ? `transfer-${detail?.id}-${key}` : key
  const value = (key: string) => draft[draftKey(key)] || ''
  const put = (key: string, val: string) => setDraft(old => ({ ...old, [draftKey(key)]: val }))
  const can = (action: string, location?: string) => !!summary?.locations.some(item => (!location || item.code === location) && item.actions.includes(action))
  const central = summary?.locations.find(item => item.is_central)
  const isShipped = !!detail && ['IN_TRANSIT','PARTIAL','REVIEW'].includes(detail.status)
  const allocations = detail?.lines.flatMap(line => line.allocations.map(item => ({ ...item, sku: line.sku, unit: line.unit }))) || []
  const pendingAllocations = allocations.filter(item => Number(item.remaining) > 0)
  const actions = detail ? [
    ...(detail.status==='DRAFT' && can('approve',detail.source) && can('approve',detail.destination) && detail.created_by!==username ? [{action:'approve',label:'Duyệt và giữ theo FEFO'},{action:'reject',label:'Từ chối'}]:[]),
    ...(detail.status==='APPROVED' && can('dispatch',detail.source)?[{action:'dispatch',label:'Xác nhận xuất'}]:[]),
    ...(['DRAFT','APPROVED'].includes(detail.status) && (detail.created_by===username && can('create',detail.source) || can('approve',detail.source) && can('approve',detail.destination))?[{action:'cancel',label:'Hủy trước xuất'}]:[]),
  ] : []
  const confirmationText: Record<string,string> = {
    approve: 'Duyệt sẽ giữ toàn bộ lượng theo FEFO tại nguồn. Máy chủ kiểm tra lại kế hoạch hiệu lực, tồn bảo vệ và hạn dùng trước khi ghi.',
    dispatch: 'Xuất sẽ giảm tồn vật lý và lượng giữ tại nguồn, đồng thời ghi nhận hàng đang vận chuyển. Máy chủ kiểm tra lại điều kiện xuất.',
    cancel: 'Hủy phiếu trước xuất. Nếu đã giữ hàng, máy chủ giải phóng lượng giữ; tồn vật lý không thay đổi.',
    reject: 'Từ chối phiếu chờ duyệt với lý do đã nhập. Không ghi xuất hàng hoặc tăng tồn đích.',
    receive: 'Ghi số lượng thực nhận vào tồn đích. Lượng hỏng hoặc quá hạn vào cách ly; lượng chưa nhận tiếp tục đang vận chuyển.',
    resolve: 'Xác nhận căn cứ xử lý sai lệch. Kết thúc thiếu chỉ đóng lượng theo dõi vận chuyển; không tự điều chỉnh số dư hoặc giải phóng hàng cách ly.',
  }
  const disabled = busy || !ready

  async function load(id?: number, requestedPage = page) {
    setReady(false)
    try {
      const params = new URLSearchParams({ q: query, status: state, page: String(requestedPage), location: filterLocation })
      const data = await body(await fetch('/api/inventory/transfers/?' + params, { credentials:'same-origin' })) as Summary
      setSummary(data)
      setDestination(current => current && data.locations.some(point => point.id === current.id && point.is_active) ? current : null)
      if (id) {
        const data = await body(await fetch('/api/inventory/transfers/?id=' + id, { credentials:'same-origin' }))
        setDetail(data.transfer)
      }
      setReady(true); return true
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không kết nối được máy chủ.'); return false }
  }
  useEffect(() => { let active = true; fetch('/api/inventory/transfers/',{credentials:'same-origin'}).then(body).then(data=>{ if(active) { setSummary(data);setReady(true) } }).catch(cause=>{ if(active) setError(String(cause.message)) }); return ()=>{active=false} },[])

  async function run(action: string, data: Record<string,unknown>) {
    if (lock.current || !ready) return
    lock.current = true; setBusy(true); setError(''); setNotice('')
    const signature = JSON.stringify({action,data})
    let key = requests.current.get(signature)
    if (!key) { key = crypto.randomUUID(); requests.current.set(signature,key) }
    try {
      const result = await body(await fetch('/api/inventory/transfers/',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrfToken},body:JSON.stringify({action,event_id:key,data})}))
      setNotice('Máy chủ đã xác nhận thao tác.'); setDecision(null)
      if (action === 'receive') setDraft(old => Object.fromEntries(Object.entries(old).filter(([name]) => !name.startsWith(`good-${data.transfer_id}-`) && !name.startsWith(`bad-${data.transfer_id}-`) && ![`transfer-${data.transfer_id}-receipt-code`,`transfer-${data.transfer_id}-receipt-reason`].includes(name))))
      const synced = await load(result.transfer_id || detail?.id)
      if (!synced) setNotice('Thao tác đã được ghi. Chưa đồng bộ được danh sách; tải lại trước khi thao tác tiếp.')
      if (result.transfer_id) { setView('detail') }
    } catch (cause) { setError(cause instanceof Error ? cause.message : 'Không ghi được thao tác.') }
    finally { lock.current = false; setBusy(false) }
  }
  function form(event: FormEvent<HTMLFormElement>) { event.preventDefault(); return Object.fromEntries(new FormData(event.currentTarget).entries()) }
  function updateCreateLine(id: number, changes: Partial<CreateLine>) {
    setCreateLines(rows => rows.map(row => row.id === id ? { ...row, ...changes } : row))
  }

  function createTransfer(event: FormEvent<HTMLFormElement>) {
    const data = form(event)
    if (!destination || createLines.some(line => !line.product)) return
    void run('create', {
      code: data.code, destination: destination.code, reason: data['create-reason'],
      lines: createLines.map(line => ({
        sku: line.product?.sku, catalog_product_id: line.product?.id, quantity: line.quantity,
      })),
    })
  }
  async function refresh(id?: number, requestedPage = page, showDetail = false) {
    if (lock.current) return
    lock.current = true; setError(''); setBusy(true)
    try { if (await load(id, requestedPage)) { setPage(requestedPage); if (showDetail) setView('detail') } }
    finally { lock.current = false; setBusy(false) }
  }
  async function open(id: number) { await refresh(id, page, true) }
  function confirm(next: Decision) { setError(''); setNotice(''); setDecision(next) }
  const input = (label: string, name: string, options: { required?: boolean; type?: string; placeholder?: string } = {}) => <Field key={name} label={label} name={name} required={options.required !== false} type={options.type || 'text'} placeholder={options.placeholder} disabled={disabled} value={value(name)} onChange={e=>put(name,e.target.value)} />
  return <div className="qc-workspace transfers-workspace">
    <header className="qcw-header"><div><div className="qcw-eyebrow">KHO / PHÂN PHỐI NỘI BỘ</div><h1>Điều chuyển hàng hóa</h1><p>Trung tâm → cửa hàng · giữ khi duyệt, tăng tồn đích khi thực nhận.</p></div><button className="qcw-button" disabled={busy} onClick={()=>void refresh(detail?.id)}><QCIcon name="refresh" />Làm mới</button></header>
    {error && <div role="alert" className="qcw-message qcw-message--error">{error}</div>}{notice && <div role="status" className="qcw-message qcw-message--success">{notice}</div>}
    {!summary ? <section className="qcw-panel"><Empty title={error ? 'Chưa tải được quyền điều chuyển' : 'Đang tải điều chuyển'}>{error ? 'Quản trị viên cần cấp quyền và phạm vi phù hợp. Không có quyền nào được cấp tự động.' : 'Đang kiểm tra quyền theo điểm tồn.'}</Empty></section> : <>
      <Tabs label="Điều chuyển" current={view} onChange={setView} items={[{id:'list',label:'Danh sách'}, ...(can('create',central?.code)?[{id:'create',label:'Lập phiếu'}]:[]), ...(can('configure',central?.code)?[{id:'plan',label:'Bảo vệ tồn nguồn'}]:[]), ...(detail?[{id:'detail',label:'Hồ sơ đang xem'}]:[])]} />
      {view === 'list' && <section className="qcw-panel"><form className="qcw-toolbar" onSubmit={e=>{e.preventDefault();void refresh()}}><label className="qcw-field"><span>Tìm mã phiếu / SKU</span><input value={query} onChange={e=>{setQuery(e.target.value);setPage(1)}} /></label><label className="qcw-field"><span>Trạng thái</span><select value={state} onChange={e=>{setState(e.target.value);setPage(1)}}><option value="">Tất cả</option>{Object.entries(summary.statuses).map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><label className="qcw-field"><span>Điểm tồn</span><select value={filterLocation} onChange={e=>{setFilterLocation(e.target.value);setPage(1)}}><option value="">Phạm vi được giao</option>{summary.locations.map(item=><option key={item.code}>{item.code}</option>)}</select></label><button className="qcw-button" disabled={busy}>Tìm kiếm</button></form>
        {summary.results.length ? <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Phiếu</th><th>Nguồn → Đích</th><th>Người lập</th><th>Trạng thái</th><th /></tr></thead><tbody>{summary.results.map(row=><tr key={row.id}><td><strong>{row.code}</strong></td><td>{row.source} → {row.destination}</td><td>{row.created_by}</td><td><Badge>{summary.statuses[row.status]}</Badge></td><td><button className="qcw-button" disabled={busy} onClick={()=>void open(row.id)}>Mở hồ sơ</button></td></tr>)}</tbody></table></div> : <Empty title="Chưa có phiếu phù hợp">Tạo phiếu mới hoặc thay bộ lọc trong phạm vi được giao.</Empty>}
        <div className="qcw-pagination"><span>{summary.count} phiếu · trang {summary.page}/{summary.pages}</span>{[summary.page-1,summary.page+1].map((p,i)=><button key={i} className="qcw-button" disabled={busy || p < 1 || p > summary.pages} onClick={()=>void refresh(undefined,p)}>{i?'Sau →':'← Trước'}</button>)}</div>
      </section>}
      {view === 'create' && <section className="qcw-panel"><h2>Lập phiếu từ trung tâm</h2>
        <p className="qcw-muted">Nhập mã hoặc tên sản phẩm rồi nhấn Enter. F4 xem hàng còn tồn. Mức tối đa được kiểm tra lại khi quản lý duyệt và khi xuất.</p>
        <form className="qcw-form qcw-form--columns" onSubmit={createTransfer}>
        {input('Mã phiếu','code')}<CatalogLookup label="Điểm nhận theo tuyến" load={lookupTransferDestination} disabled={disabled}
          value={destination} onChange={setDestination} />
        {createLines.map((line, index) => <div key={line.id} className="qcw-span qcw-form qcw-form--columns">
          <CatalogLookup label={`Sản phẩm điều chuyển · dòng ${index + 1}`} load={eligibleProducts} blocked={blocked} info={p=>capacityInfo(p,can('configure',central?.code))} value={line.product}
            details={product => <>{capacityInfo(product,can('configure',central?.code))}{product.quantity_step ? `Bước số lượng: ${quantity(product.quantity_step)} ${product.base_unit.name}` : product.base_unit.name}</>}
            disabled={disabled} onChange={product => updateCreateLine(line.id, { product })} />
          <Field label={`Số lượng điều chuyển${line.product ? ' (' + line.product.base_unit.name + ')' : ''} · dòng ${index + 1}`} required disabled={disabled} value={line.quantity}
            onChange={event => updateCreateLine(line.id, { quantity: event.target.value })} />
          {createLines.length > 1 && <button type="button" className="qcw-button qcw-button--danger-outline" disabled={disabled}
            onClick={() => setCreateLines(rows => rows.filter(row => row.id !== line.id))}>Xóa dòng {index + 1}</button>}
        </div>)}
        <button type="button" className="qcw-button" disabled={disabled}
          onClick={() => { const id = nextLine.current++; setCreateLines(rows => [...rows, { id, product: null, quantity: '' }]) }}>+ Thêm sản phẩm</button>
        {input('Lý do cấp hàng','create-reason')}<div><button className="qcw-button qcw-button--primary"
          disabled={disabled || !destination || createLines.some(line => !line.product)}>Lưu phiếu chờ duyệt</button></div></form></section>}
      {view === 'plan' && <><section className="qcw-panel"><h2>Kế hoạch phân phối và tồn an toàn</h2><p className="qcw-muted">Đây là kế hoạch do quản lý xác nhận, chưa phải dự báo AI. Thiếu cấu hình hiệu lực thì chặn duyệt/xuất. Phiên bản có ngày bắt đầu mới hơn được ưu tiên; cùng ngày dùng bản ghi mới nhất, giữ lịch sử.</p><form className="qcw-form qcw-form--columns" onSubmit={e=>{const data=form(e);void run('configure',{...data,reason:data['plan-reason']})}}>{input('SKU','sku')}{input('Nhu cầu kế hoạch (đơn vị cơ sở)','planned_demand')}{input('Tồn an toàn (đơn vị cơ sở)','safety_stock')}{input('Hiệu lực từ','effective_from',{type:'date'})}{input('Hiệu lực đến','effective_until',{type:'date',required:false})}{input('Lý do cấu hình','plan-reason')}<div><button className="qcw-button qcw-button--primary" disabled={disabled}>Lưu phiên bản kế hoạch</button></div></form></section><section className="qcw-panel"><h3>50 phiên bản gần đây</h3><div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>SKU / phiên bản</th><th>Nhu cầu</th><th>An toàn</th><th>Hiệu lực</th></tr></thead><tbody>{summary.plans.map(p=><tr key={p.id}><td>{p.sku} · #{p.id}</td><td>{quantity(p.planned_demand)}</td><td>{quantity(p.safety_stock)}</td><td>{dateLabel(p.effective_from)} → {p.effective_until?dateLabel(p.effective_until):'Chưa kết thúc'}</td></tr>)}</tbody></table></div></section></>}
      {view === 'detail' && detail && <><section className="qcw-panel"><div className="qcw-section-heading"><div><h2>{detail.code}</h2><p>{detail.source} → {detail.destination} · {detail.created_by}</p></div><Badge>{summary.statuses[detail.status]}</Badge></div><p>{detail.reason}</p><div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>SKU / lô</th><th>Lượng yêu cầu</th><th>Đã nhận</th><th>Đã kết thúc thiếu</th><th>Chưa nhận</th></tr></thead><tbody>{detail.lines.map(line=><tr key={line.id}><td>{line.sku}<small>{line.name} · {line.unit}</small>{line.allocations.map(a=><p key={a.id}>#{a.id} · Lô {a.lot_code} · {dateLabel(a.expires_on)} · giữ/xuất {quantity(a.quantity)} {line.unit}</p>)}</td><td>{quantity(line.quantity)}</td><td>{line.allocations.map(a=><p key={a.id}>{quantity(a.received)}</p>)}</td><td>{line.allocations.map(a=><p key={a.id}>{quantity(a.closed_shortage)}</p>)}</td><td>{line.allocations.map(a=><p key={a.id}>{quantity(a.remaining)}</p>)}</td></tr>)}</tbody></table></div>
        {actions.length > 0 && <form className="qcw-form" onSubmit={e=>e.preventDefault()}>{input('Lý do thao tác trên phiếu','action-reason')}<div className="qcw-actions">{actions.map(item=><button key={item.action} className={`qcw-button ${['cancel','reject'].includes(item.action)?'qcw-button--danger-outline':'qcw-button--primary'}`} disabled={disabled || !value('action-reason').trim()} onClick={()=>confirm({action:item.action,title:item.label+'?',data:{transfer_id:detail.id,reason:value('action-reason')}})}>{item.label}</button>)}</div></form>}</section>
        {isShipped && pendingAllocations.length > 0 && can('receive',detail.destination) && <section className="qcw-panel"><h2>Ghi từng đợt thực nhận</h2><p className="qcw-muted">Không nhận vượt phần đã xuất. Hỏng hoặc quá hạn lúc nhận vào cách ly; không tự giải phóng hàng hỏng.</p><form className="qcw-form" onSubmit={e=>{const data=form(e);const lines=pendingAllocations.filter(a=>value(`good-${detail.id}-${a.id}`)||value(`bad-${detail.id}-${a.id}`)).map(a=>({allocation_id:a.id,good:value(`good-${detail.id}-${a.id}`)||'0',damaged:value(`bad-${detail.id}-${a.id}`)||'0'}));confirm({action:'receive',title:'Xác nhận thực nhận và ghi sổ đích?',data:{transfer_id:detail.id,code:data['receipt-code'],reason:data['receipt-reason'],lines}})}}>{input('Mã phiếu nhận điều chuyển','receipt-code')}{pendingAllocations.map(a=><fieldset key={a.id} className="qcw-form qcw-form--columns"><legend>{a.sku} · {a.lot_code} · còn {quantity(a.remaining)} {a.unit}</legend>{input('Lượng đạt',`good-${detail.id}-${a.id}`,{required:false})}{input('Lượng hỏng',`bad-${detail.id}-${a.id}`,{required:false})}</fieldset>)}{input('Ghi chú nhận và tình trạng','receipt-reason')}<div><button className="qcw-button qcw-button--primary" disabled={disabled}>Xem và xác nhận nhận</button></div></form></section>}
        {isShipped && can('receive',detail.destination) && <section className="qcw-panel"><h3>Ghi nhận sai lệch vận chuyển</h3><form className="qcw-form qcw-form--columns" onSubmit={e=>{const data=form(e);void run('issue',{...data,reason:data['issue-reason'],transfer_id:detail.id,allocation_id:data.kind==='SHORTAGE'?data.allocation_id:null})}}><label className="qcw-field"><span>Loại sai lệch</span><select name="kind" required disabled={disabled} value={value('kind')} onChange={e=>put('kind',e.target.value)}><option value="">Chọn loại</option>{['SHORTAGE','EXCESS','WRONG_SKU'].map(k=><option key={k} value={k}>{kinds[k]}</option>)}</select></label><label className="qcw-field"><span>Dòng lô thiếu (nếu thiếu)</span><select name="allocation_id" required={value('kind')==='SHORTAGE'} disabled={disabled} value={value('allocation_id')} onChange={e=>put('allocation_id',e.target.value)}><option value="">Chọn dòng</option>{allocations.map(a=><option key={a.id} value={a.id}>{a.sku} / {a.lot_code}</option>)}</select></label>{input('Lượng sai lệch','quantity')}{input('SKU quan sát (thừa/sai SKU)','observed_sku',{required:value('kind')!=='SHORTAGE'})}{input('Đơn vị kiểm đếm (thừa/sai SKU)','quantity_unit',{required:value('kind')!=='SHORTAGE'})}{input('Vị trí thực tế đang giữ','holding_location')}{input('Mô tả sai lệch','issue-reason')}<div><button className="qcw-button" disabled={disabled}>Ghi sai lệch, chưa đổi số dư</button></div></form></section>}
        <section className="qcw-panel">
          <h3>Sai lệch và xác nhận xử lý</h3>
          {detail.issues.length ? detail.issues.map(item => {
            const receipts = item.late_receipts ?? []
            const late = item.kind === 'SHORTAGE' && receipts.length > 0
            const allocation = allocations.find(a => a.id === item.allocation_id)
            const blocked = item.kind === 'SHORTAGE' && !late && (!allocation || Number(allocation.remaining) < Number(item.quantity))
            const mayResolve = can('resolve', detail.source) && can('resolve', detail.destination) && item.recorded_by !== username
            return <div className="qcw-record-detail" key={item.id}>
              <strong>#{item.id} · {kinds[item.kind]} · {quantity(item.quantity)} {item.quantity_unit}</strong>
              <p>{item.description} · {item.holding_location} · người ghi {item.recorded_by}</p>
              {item.resolved_by ? <p>Đã xác nhận: {item.resolved_by} · {item.resolution}</p> : <>
                <Badge tone="warning">Chờ xử lý</Badge>
                {late && <p>Đã nhận bù đủ theo phân bổ #{item.allocation_id}. Xác nhận chỉ kết thúc sai lệch, không cộng tồn lần nữa.</p>}
                {receipts.map(r => <p key={r.id}>Phiếu {r.code} · đạt {quantity(r.good)} · cách ly {quantity(r.quarantined)}</p>)}
                {blocked && <p>Chưa khớp lượng thiếu với các phiếu nhận. Đối chiếu lịch sử trước khi xử lý.</p>}
                {!blocked && mayResolve && <form className="qcw-inline-form" onSubmit={e => {
                  form(e)
                  confirm({ action: 'resolve', title: late ? 'Xác nhận đã nhận bù đủ?' : item.kind === 'SHORTAGE' ? 'Kết thúc phần thiếu chưa nhận?' : 'Xác nhận xử lý sai lệch?',
                    data: { transfer_id: detail.id, issue_id: item.id, reason: value(`resolution-${item.id}`),
                      ...(late ? { disposition: 'RECEIVED_LATE', receipt_ids: receipts.map(r => r.id) } : {}) } })
                }}>
                  {input(late ? 'Căn cứ đối chiếu nhận bù' : 'Căn cứ xử lý (không tự giải phóng cách ly)', `resolution-${item.id}`)}
                  <button className="qcw-button" disabled={disabled}>{late ? 'Xác nhận đã nhận bù' : 'Xác nhận xử lý'}</button>
                </form>}
              </>}
            </div>
          }) : <p className="qcw-muted">Chưa có sai lệch được ghi.</p>}
        </section>
        <section className="qcw-panel"><h3>Lịch sử thực nhận</h3>{detail.receipts.map(r=><div key={r.id} className="qcw-record-detail"><strong>{r.code}</strong><p>{r.received_by} · {new Date(r.received_at).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh'})}</p>{r.lines.map(l=><p key={l.allocation_id}>Phân bổ #{l.allocation_id}: đạt {quantity(l.good)}, cách ly {quantity(l.damaged)}</p>)}</div>)}</section>
      </>}
    </>}
    {decision && <ConfirmDialog confirmation={{ title: decision.title, description: decision.data.disposition === 'RECEIVED_LATE' ? 'Đối chiếu các phiếu nhận bù đã ghi. Không đổi tồn, không đóng thiếu và không giải phóng hàng cách ly.' : confirmationText[decision.action], label: 'Xác nhận', action: decision.action, payload: decision.data, danger: ['cancel','reject','resolve'].includes(decision.action) }} busy={busy} error={error} onCancel={()=>setDecision(null)} onConfirm={()=>void run(decision.action,decision.data)} />}
  </div>
}

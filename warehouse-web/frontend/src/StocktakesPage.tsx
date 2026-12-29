import { useEffect, useRef, useState } from 'react'
import { Badge, ConfirmDialog, Empty, Field, QCIcon, Tabs } from './qc/Controls'
import { quantity, decimal, units } from './qc/workflow'
import './qc/qc.css'
import './transfers.css'

type Place = { code:string; name:string; actions:string[] }
type Row = { id:number; code:string; location:string; status:string; created_by:string }
type Position = { lot_id:number; lot_code:string; sku:string; product_name:string; unit:string; physical:string; reserved:string; quarantined:string }
type Line = { id:number; lot_id:number; lot_code:string; sku:string; unit:string; physical:string; reserved:string; quarantined:string; counted:string|null; counted_by:string|null; reason:string; surplus_verified:boolean; stale:boolean; delta:string|null }
type Observation = { id:number; observed_sku:string; observed_lot:string; quantity:string; unit:string; holding_location:string; reason:string }
type Detail = Row & { reason:string; counted_users:string[]; decided_by:string|null; decision_reason:string; lines:Line[]; observations:Observation[] }
type Summary = { locations:Place[]; statuses:Record<string,string>; results:Row[]; count:number; page:number; pages:number }
type Decision = { action:string; title:string; description:string; data:Record<string,unknown> }
async function body(response:Response) {
  const value=await response.json().catch(()=>null)
  if(!response.ok) throw new Error(value?.detail || `Không tải được kiểm kê (${response.status}).`)
  if(!value || typeof value!=='object') throw new Error('Phản hồi máy chủ không hợp lệ.')
  return value
}

export default function StocktakesPage({csrfToken,username}:{csrfToken:string;username:string}) {
  const [summary,setSummary]=useState<Summary|null>(null),[detail,setDetail]=useState<Detail|null>(null),[positions,setPositions]=useState<Position[]>([])
  const [view,setView]=useState('list'),[draft,setDraft]=useState<Record<string,string>>({}),[selected,setSelected]=useState<number[]>([])
  const [query,setQuery]=useState(''),[status,setStatus]=useState(''),[location,setLocation]=useState(''),[newLocation,setNewLocation]=useState(''),[positionsFor,setPositionsFor]=useState('')
  const [reasonError,setReasonError]=useState(false)
  const reasonInput=useRef<HTMLInputElement>(null)
  const [lotQuery,setLotQuery]=useState('')
  const [busy,setBusy]=useState(false),[ready,setReady]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState(''),[decision,setDecision]=useState<Decision|null>(null)
  const lock=useRef(false),requests=useRef(new Map<string,string>())
  const val=(key:string,fallback='')=>draft[key] ?? fallback
  const put=(key:string,value:string)=>setDraft(old=>({...old,[key]:value}))
  const prefix=`doc-${detail?.id}-`,lineKey=(line:Line,field:string)=>`${prefix}line-${line.id}-${field}`
  const can=(action:string,place?:string)=>!!summary?.locations.some(p=>(!place||p.code===place)&&p.actions.includes(action))
  const disabled=busy||!ready
  const dirty=!!detail?.lines.some(line=>['count','reason','verified','resnapshot'].some(field=>Object.hasOwn(draft,lineKey(line,field))))
  const canDecide=detail&&detail.status==='SUBMITTED'&&can('approve',detail.location)&&detail.created_by!==username&&!detail.lines.some(l=>l.counted_by===username)&&!(detail.counted_users||[]).includes(username)
  const canCount=detail&&can('count',detail.location)
  const term = lotQuery.trim().toLocaleLowerCase('vi-VN')
  const matchingPositions = term ? positions.filter(position =>
    [position.sku, position.product_name, position.lot_code, String(position.lot_id)]
      .some(value => value.toLocaleLowerCase('vi-VN').includes(term))) : positions
  async function load(id?:number,page=1) {
    setReady(false)
    try {
      const data=await body(await fetch('/api/inventory/stocktakes/?'+new URLSearchParams({q:query,status,location,page:String(page)}))) as Summary
      setSummary(data)
      if(id) setDetail((await body(await fetch('/api/inventory/stocktakes/?id='+id))).stocktake)
      setReady(true);return true
    }catch(cause){setError(cause instanceof Error?cause.message:'Không kết nối được máy chủ.');return false}
  }
  useEffect(()=>{let active=true;fetch('/api/inventory/stocktakes/').then(body).then(data=>{if(active){setSummary(data);setReady(true)}}).catch(cause=>{if(active)setError(cause.message)});return()=>{active=false}},[])
  async function read(id?:number,page=1) {
    if(lock.current)return
    lock.current=true;setBusy(true);setError('');if(ready)setNotice('')
    try {if(await load(id,page)){if(id)setView('detail')}}finally{lock.current=false;setBusy(false)}
  }
  async function choosePositions() {
    if(lock.current||!newLocation)return
    lock.current=true;setBusy(true);setError('');setPositionsFor('')
    try {const data=await body(await fetch('/api/inventory/stocktakes/?'+new URLSearchParams({positions:'1',location:newLocation})));setPositions(data.positions);setPositionsFor(newLocation);setSelected([]);setLotQuery('')}catch(cause){setError(cause instanceof Error?cause.message:'Không đọc được lô.')}finally{lock.current=false;setBusy(false)}
  }
  function createStocktake() {
    const reason=val('new-reason').trim()
    if (!reason) {
      setReasonError(true)
      reasonInput.current?.focus()
      return
    }
    if (!selected.length || positionsFor!==newLocation || !newLocation) return
    void run('create',{location:newLocation,reason,lot_ids:[...selected].sort((a,b)=>a-b)})
  }

  async function run(action:string,data:Record<string,unknown>) {
    if(lock.current||!ready)return
    lock.current=true;setBusy(true);setError('');setNotice('')
    const signature=JSON.stringify({action,data});let event=requests.current.get(signature)
    if(!event){event=crypto.randomUUID();requests.current.set(signature,event)}
    try {
      const result=await body(await fetch('/api/inventory/stocktakes/',{method:'POST',headers:{'Content-Type':'application/json','X-CSRFToken':csrfToken},body:JSON.stringify({action,event_id:event,data})}))
      if (action==='create' && (!result.code || !result.stocktake_id)) {
        throw new Error('Chưa xác nhận được mã phiếu. Hãy gửi lại với cùng thông tin.')
      }
      requests.current.delete(signature);setDecision(null)
      const saved=action==='create' ? 'Đã lập phiếu '+result.code+'.' : 'Máy chủ đã xác nhận thao tác.'
      setNotice(saved)
      if (action==='create') {
        put('new-reason','')
        setReasonError(false)
        setSelected([])
        setPositions([])
        setPositionsFor('')
        setLotQuery('')
      }
      if(action==='observe')setDraft(old=>Object.fromEntries(Object.entries(old).filter(([key])=>!key.startsWith(`doc-${data.stocktake_id}-unknown-`))))
      if(action==='count')setDraft(old=>Object.fromEntries(Object.entries(old).filter(([key])=>!key.startsWith(`doc-${data.stocktake_id}-line-`))))
      if(!await load(result.stocktake_id))setNotice(saved+' Chưa tải được hồ sơ. Hãy làm mới danh sách.')
      else setView('detail')
    }catch(cause){
      setError(action==='create' && cause instanceof TypeError
        ? 'Chưa nhận được phản hồi. Giữ nguyên thông tin và nhấn lập phiếu lại để kiểm tra cùng yêu cầu.'
        : cause instanceof Error?cause.message:'Không ghi được thao tác.')
    }finally{lock.current=false;setBusy(false)}
  }
  function confirm(action:string,title:string,description:string) {
    setError('');setNotice('');setDecision({action,title,description,data:{stocktake_id:detail?.id,reason:val(prefix+'action-reason')}})
  }
  const input=(label:string,key:string,required=true)=><Field label={label} value={val(key)} required={required} disabled={disabled} onChange={e=>put(key,e.target.value)}/>
  return <div className="qc-workspace transfers-workspace">
    <header className="qcw-header"><div><div className="qcw-eyebrow">KHO / KIỂM SOÁT SỐ DƯ</div><h1>Kiểm kê và đối soát</h1><p>Đếm theo điểm–lô · kiểm tra giao dịch mới · chỉ điều chỉnh sau duyệt.</p></div><button className="qcw-button" disabled={busy} onClick={()=>void read(view==='detail'?detail?.id:undefined)}><QCIcon name="refresh"/>Làm mới</button></header>
    {error&&<div role="alert" className="qcw-message qcw-message--error">{error}</div>}{notice&&<div role="status" className="qcw-message qcw-message--success">{notice}</div>}
    {!summary?<section className="qcw-panel"><Empty title={error?'Chưa tải được kiểm kê':'Đang kiểm tra quyền kiểm kê'}>Quyền được kiểm tra theo từng điểm tồn, không cấp tự động.</Empty></section>:<>
      <Tabs label="Kiểm kê" current={view} onChange={next=>{setView(next);if(ready){setError('');setNotice('')}}} items={[{id:'list',label:'Danh sách'},...(can('create')?[{id:'create',label:'Lập phiếu'}]:[]),...(detail?[{id:'detail',label:'Hồ sơ kiểm kê'}]:[])]}/>
      {view==='list'&&<section className="qcw-panel"><form className="qcw-toolbar" onSubmit={e=>{e.preventDefault();void read()}}><Field label="Mã phiếu / SKU" value={query} onChange={e=>setQuery(e.target.value)}/><label className="qcw-field"><span>Trạng thái</span><select value={status} onChange={e=>setStatus(e.target.value)}><option value="">Tất cả</option>{Object.entries(summary.statuses).map(([key,name])=><option key={key} value={key}>{name}</option>)}</select></label><label className="qcw-field"><span>Điểm tồn</span><select value={location} onChange={e=>setLocation(e.target.value)}><option value="">Phạm vi được giao</option>{summary.locations.filter(p=>p.actions.includes('view')).map(p=><option key={p.code}>{p.code}</option>)}</select></label><button className="qcw-button" disabled={busy}>Tìm kiếm</button></form>
        {summary.results.length?<div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Phiếu</th><th>Điểm tồn</th><th>Người lập</th><th>Trạng thái</th><th/></tr></thead><tbody>{summary.results.map(row=><tr key={row.id}><td><strong>{row.code}</strong></td><td>{row.location}</td><td>{row.created_by}</td><td><Badge>{summary.statuses[row.status]}</Badge></td><td><button className="qcw-button" disabled={busy} onClick={()=>void read(row.id)}>Mở phiếu</button></td></tr>)}</tbody></table></div>:<Empty title="Chưa có phiếu phù hợp">Thay bộ lọc hoặc lập phiếu trong phạm vi được giao.</Empty>}
        <div className="qcw-pagination"><span>{summary.count} phiếu · trang {summary.page}/{summary.pages}</span>{[summary.page-1,summary.page+1].map((page,i)=><button key={i} className="qcw-button" disabled={busy||page<1||page>summary.pages} onClick={()=>void read(undefined,page)}>{i?'Sau →':'← Trước'}</button>)}</div></section>}
      {view==='create'&&<section className="qcw-panel"><h2>Chọn phạm vi kiểm kê</h2><p className="qcw-muted">Không khóa hoạt động Bán hàng. Chỉ chọn lô đã có vị thế tại điểm; ảnh chụp được lấy khi lưu phiếu.</p><div className="qcw-toolbar"><label className="qcw-field"><span>Điểm kiểm kê (*)</span><select value={newLocation} disabled={busy} onChange={e=>{setNewLocation(e.target.value);setPositionsFor('');setSelected([]);setPositions([])}}><option value="">Chọn điểm tồn</option>{summary.locations.filter(p=>p.actions.includes('create')&&p.actions.includes('view')).map(p=><option key={p.code} value={p.code}>{p.code} — {p.name}</option>)}</select></label><button className="qcw-button" disabled={disabled||!newLocation} onClick={()=>void choosePositions()}>Đọc danh sách lô</button></div>
        {positionsFor&&<><div className="qcw-toolbar">
          <Field label="Lọc lô theo SKU, tên hàng hoặc mã lô" type="search" maxLength={255} value={lotQuery}
            onChange={event=>setLotQuery(event.target.value)} />
          <span role="status">Hiện {matchingPositions.length}/{positions.length} lô · Đã chọn {selected.length}</span>
        </div><form className="qcw-form" noValidate onSubmit={e=>{e.preventDefault();createStocktake()}}>
          <div className="qcw-field"><span>Mã phiếu kiểm kê</span><strong>Tự sinh khi lập phiếu</strong></div>
          <label className="qcw-field">
            <span>Lý do / phạm vi đếm (*)</span>
            <input ref={reasonInput} required maxLength={4000} disabled={disabled}
              aria-invalid={reasonError} aria-describedby={reasonError?'stocktake-reason-error':undefined}
              value={val('new-reason')} onChange={e=>{put('new-reason',e.target.value);setReasonError(false)}}/>
          </label>
          {reasonError && <p role="alert" id="stocktake-reason-error" className="qcw-message qcw-message--error">Vui lòng nhập lý do hoặc phạm vi đếm.</p>}
          <div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>Chọn SKU / lô (*)</th><th>Vật lý</th><th>Giữ</th><th>Cách ly</th></tr></thead><tbody>{matchingPositions.map(p=><tr key={p.lot_id}><td><label><input type="checkbox" checked={selected.includes(p.lot_id)} disabled={disabled} onChange={e=>setSelected(old=>e.target.checked?[...old,p.lot_id]:old.filter(id=>id!==p.lot_id))}/> {p.sku} · {p.lot_code||'Chưa rõ mã lô'} · #{p.lot_id}</label></td><td>{quantity(p.physical)} {p.unit}</td><td>{quantity(p.reserved)}</td><td>{quantity(p.quarantined)}</td></tr>)}</tbody></table></div>{!positions.length&&<Empty title="Chưa có lô tại điểm">Không tự tạo lô từ kết quả kiểm kê.</Empty>}{positions.length>0&&!matchingPositions.length&&<Empty title="Không tìm thấy lô phù hợp" />}<div><button className="qcw-button qcw-button--primary" disabled={disabled||!selected.length||positionsFor!==newLocation}>Chụp số dư và lập phiếu</button></div></form></>}</section>}
      {view==='detail'&&detail&&<>
        <section className="qcw-panel"><div className="qcw-section-heading"><div><h2>{detail.code}</h2><p>{detail.location} · người lập {detail.created_by}</p></div><Badge>{summary.statuses[detail.status]}</Badge></div><p>{detail.reason}</p>{detail.decided_by&&<p>Quyết định: {detail.decided_by} · {detail.decision_reason}</p>}
          <p className="qcw-muted">Đã đếm {detail.lines.filter(l=>l.counted!==null).length}/{detail.lines.length} lô. Ô trống chưa được kiểm đếm; số 0 phải nhập rõ. Hàng thừa được duyệt vào cách ly, chưa được bán.</p>
          {detail.lines.some(l=>l.stale)&&detail.status!=='APPROVED'&&<div className="qcw-message qcw-message--error">Có lô phát sinh giao dịch/số dư mới. Rút phiếu nếu đang chờ duyệt, đối chiếu và chọn chụp lại khi đếm lại lô đó.</div>}
          <form className="qcw-form" onSubmit={e=>{e.preventDefault();const lines=detail.lines.filter(l=>['count','reason','verified','resnapshot'].some(f=>Object.hasOwn(draft,lineKey(l,f)))).map(l=>({line_id:l.id,counted:val(lineKey(l,'count'),l.counted??''),reason:val(lineKey(l,'reason'),l.reason),surplus_verified:val(lineKey(l,'verified'),String(l.surplus_verified))==='true',resnapshot:val(lineKey(l,'resnapshot'))==='true'}));void run('count',{stocktake_id:detail.id,lines})}}><div className="qcw-table-wrap"><table className="qcw-table"><thead><tr><th>SKU / lô</th><th>Ảnh chụp vật lý / giữ / cách ly</th><th>Thực đếm</th><th>Căn cứ / xác minh</th><th>Chênh đã lưu</th></tr></thead><tbody>{detail.lines.map(line=><tr key={line.id}><td><strong>{line.sku}</strong><small>{line.lot_code} · #{line.lot_id} · {line.unit}</small>{line.stale&&detail.status!=='APPROVED'&&<Badge tone="warning">Cần đối chiếu lại</Badge>}</td><td>{quantity(line.physical)} / {quantity(line.reserved)} / {quantity(line.quarantined)}</td><td>{detail.status==='DRAFT'&&canCount?<Field label={`Thực đếm lô ${line.lot_id}`} value={val(lineKey(line,'count'),line.counted===null?'':decimal(units(line.counted)))} disabled={disabled} onChange={e=>put(lineKey(line,'count'),e.target.value)}/>:line.counted===null?'Chưa đếm':quantity(line.counted)}</td><td>{detail.status==='DRAFT'&&canCount?<><Field label={`Căn cứ lô ${line.lot_id}`} value={val(lineKey(line,'reason'),line.reason)} disabled={disabled} onChange={e=>put(lineKey(line,'reason'),e.target.value)}/><label><input type="checkbox" disabled={disabled} checked={val(lineKey(line,'verified'),String(line.surplus_verified))==='true'} onChange={e=>put(lineKey(line,'verified'),String(e.target.checked))}/> Đã xác minh SKU/mã lô của phần thừa</label>{line.stale&&<label><input type="checkbox" disabled={disabled} checked={val(lineKey(line,'resnapshot'))==='true'} onChange={e=>put(lineKey(line,'resnapshot'),String(e.target.checked))}/> Đã đếm lại, chụp số dư mới khi lưu</label>}</>:<>{line.reason}{line.delta!==null&&units(line.delta)>0n&&<Badge tone={line.surplus_verified?'success':'warning'}>{line.surplus_verified?'SKU/mã lô đã xác minh':'Thừa chưa xác minh'}</Badge>}<small>Người đếm: {line.counted_by||'Chưa có'}</small></>}</td><td>{line.delta===null?'—':quantity(line.delta)}</td></tr>)}</tbody></table></div>{detail.status==='DRAFT'&&canCount&&<div><button className="qcw-button qcw-button--primary" disabled={disabled||!dirty}>Lưu kết quả đã nhập</button></div>}</form>
          {(detail.status==='DRAFT'&&(canCount||detail.created_by===username&&can('create',detail.location))||detail.status==='SUBMITTED'&&(canCount||canDecide))&&<div className="qcw-form">{input('Lý do thao tác',prefix+'action-reason')}<div className="qcw-actions">
            {detail.status==='DRAFT'&&canCount&&<button className="qcw-button qcw-button--primary" disabled={disabled||dirty||detail.lines.some(l=>l.counted===null)||!val(prefix+'action-reason').trim()} onClick={()=>confirm('submit','Gửi kết quả chờ duyệt?','Chưa điều chỉnh số dư. Người có quyền khác người lập/đếm phải duyệt sau đối chiếu.')}>Gửi duyệt</button>}
            {detail.status==='DRAFT'&&detail.created_by===username&&can('create',detail.location)&&<button className="qcw-button qcw-button--danger-outline" disabled={disabled||!val(prefix+'action-reason').trim()} onClick={()=>confirm('cancel','Hủy phiếu đang đếm?','Không ghi thay đổi số dư; kết quả được giữ trong lịch sử phiếu.')}>Hủy phiếu</button>}
            {detail.status==='SUBMITTED'&&canCount&&<button className="qcw-button" disabled={disabled||!val(prefix+'action-reason').trim()} onClick={()=>confirm('reopen','Rút phiếu để kiểm đếm lại?','Giữ lịch sử kết quả trước; chỉ lô được kiểm đếm lại và chọn chụp lại mới thay ảnh chụp.')}>Rút về kiểm đếm</button>}
            {canDecide&&<><button className="qcw-button qcw-button--primary" disabled={disabled||detail.lines.some(l=>l.stale)||!val(prefix+'action-reason').trim()} onClick={()=>confirm('approve','Duyệt và ghi chênh lệch vào sổ?','Máy chủ kiểm tra lại dấu giao dịch và quyền. Thiếu chỉ giảm phần không giữ/cách ly; thừa đã xác minh tăng vật lý và cách ly. Hồ sơ hàng chưa rõ vẫn ngoài số dư.')}>Duyệt điều chỉnh</button><button className="qcw-button qcw-button--danger-outline" disabled={disabled||!val(prefix+'action-reason').trim()} onClick={()=>confirm('reject','Từ chối kết quả kiểm kê?','Không điều chỉnh tồn. Kết quả và lý do từ chối vẫn được lưu.')}>Từ chối</button></>}
          </div>{dirty&&<p className="qcw-muted">Có kết quả chưa lưu. Lưu trước khi gửi duyệt.</p>}</div>}
        </section>
        <section className="qcw-panel"><h3>Hàng chưa xác định · ngoài sổ tồn</h3><p className="qcw-muted">Không tự tạo SKU/lô hay cộng tồn. Hồ sơ này cần quy trình xác minh riêng, không được giải phóng bởi việc duyệt phiếu kiểm kê.</p>{detail.observations.map(o=><div className="qcw-record-detail" key={o.id}><strong>{o.observed_sku} · {o.observed_lot||'Chưa rõ lô'} · {quantity(o.quantity)} {o.unit}</strong><p>{o.holding_location} · {o.reason}</p><Badge tone="warning">Chờ xác minh ngoài sổ</Badge></div>)}
          {detail.status==='DRAFT'&&canCount&&<form className="qcw-form qcw-form--columns" onSubmit={e=>{e.preventDefault();void run('observe',{stocktake_id:detail.id,observed_sku:val(prefix+'unknown-sku'),observed_lot:val(prefix+'unknown-lot'),quantity:val(prefix+'unknown-qty'),unit:val(prefix+'unknown-unit'),holding_location:val(prefix+'unknown-place'),reason:val(prefix+'unknown-reason')})}}>{input('SKU/nhãn quan sát',prefix+'unknown-sku')}{input('Mã lô quan sát',prefix+'unknown-lot',false)}{input('Lượng đang giữ',prefix+'unknown-qty')}{input('Đơn vị kiểm đếm',prefix+'unknown-unit')}{input('Vị trí giữ thực tế',prefix+'unknown-place')}{input('Căn cứ ghi nhận',prefix+'unknown-reason')}<div><button className="qcw-button" disabled={disabled}>Ghi hồ sơ ngoài sổ</button></div></form>}
        </section>
      </>}
    </>}
    {decision&&<ConfirmDialog confirmation={{title:decision.title,description:decision.description,label:'Xác nhận',action:decision.action,payload:decision.data,danger:['approve','reject','cancel'].includes(decision.action)}} busy={busy} error={error} onCancel={()=>setDecision(null)} onConfirm={()=>void run(decision.action,decision.data)}/>}
  </div>
}

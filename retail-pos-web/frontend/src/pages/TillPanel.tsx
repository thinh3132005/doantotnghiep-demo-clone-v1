import {useState,useEffect} from "react"
import {apiRequest} from "../api/client"
import {useLiveSync} from "../utils/useLiveSync"
import {useToast} from "../components/Toast"

import {ReceiptModal} from "../components/ReceiptModal"
import type {Invoice} from "../types"
type Line={invoice_id?:number;kind:string;method:string;ref:string;amount:number}
type Row={id:number;cashier:number;name:string;label:string;opened:string;closed:string|null;accepted:string|null;receiver:number;recipient:string;opening:number;expected:number;counted:number;difference:number;revision:number;note:string;lines?:Line[];source:number}
type Data={me:number;label:string;shift:number;staff:{id:number;name:string}[];rows:Row[]}
const money=(n:number)=>n.toLocaleString("vi-VN")+" đ"
const when=(s:string)=>s.slice(8,10)+"/"+s.slice(5,7)+" · "+s.slice(11,16)
const field="rounded-xl border border-slate-300 px-3 py-2 w-full bg-white min-w-0"
const btn="rounded-xl px-4 py-3 bg-teal-700 text-white font-semibold disabled:opacity-50"
const names:Record<string,string>={SALE:"Bán hàng",REFUND:"Hoàn tiền",DEBT_IN:"Thu nợ",DEBT_OUT:"Trả NCC",CASH:"Tiền mặt",TRANSFER:"Chuyển khoản",CARD:"Thẻ"}
export default function TillPanel({owner}:{owner:boolean}){
 const [data,set]=useState<Data>()
 const [busy,wait]=useState(false)
 const [error,report]=useState("")
 const {showToast}=useToast()
 const [receipt,show]=useState<Invoice|null>(null)
 async function openInvoice(id:number){
  try {show(await apiRequest<Invoice>("/api/invoices/"+id))}
  catch{showToast("Không thể mở hóa đơn. Kiểm tra quyền truy cập.","error")}
 }
 async function refresh(){
  try{set(await apiRequest<Data>("/api/tills"));report("")}catch{report("Không tải được thông tin quỹ.")}
 }
 useEffect(()=>{void refresh()},[])
 useLiveSync(refresh,15000,!busy)
 if(!data)return <p>{error||"Đang tải quỹ…"}</p>
 const {me,rows,staff,label,shift}=data
 const mine=rows.find(r=>r.cashier===me&&!r.closed)
 const sources=rows.filter(r=>r.receiver===me&&r.accepted&&!rows.some(x=>x.source===r.id))
 function form(action:"open"|"close"|"accept",r?:Row){
  return <Count key={action+":"+(r?.id??shift)+":"+r?.revision} action={action} row={r} busy={busy} staff={staff} sources={sources}
   submit={async values=>{
    if(busy)return
    wait(true)
    try{
     await apiRequest("/api/tills",{method:"POST",body:JSON.stringify({action,shift,id:r?.id,revision:r?.revision,...values})})
     showToast(action==="open"?"Đã mở quỹ":action==="accept"?"Đã nhận bàn giao":"Đã đóng quỹ")
    }catch(e){showToast(e instanceof Error?e.message:"Kiểm tra lại quỹ","error")}
    finally{await refresh();wait(false)}
   }}/>
 }
 function card(r:Row){
  const amount=(m:string)=>r.lines?.filter(l=>l.method===m).reduce((s,l)=>s+l.amount,0)??0
  return <article key={r.id} className="rounded-xl border border-slate-200 p-3 space-y-2">
   <strong>#{r.id} · {r.name} · {r.label}</strong>
   <p>Mở {when(r.opened)} {r.closed?" · Đóng "+when(r.closed):" · Đang mở"}</p>
   {r.lines&&<>
    <p>Đầu ca {money(r.opening)} {r.source?" · Nhận từ quỹ #"+r.source:""}</p>
    <p>Thu chi tiền mặt {money(amount("CASH"))} · Chuyển khoản {money(amount("TRANSFER"))} · Thẻ {money(amount("CARD"))}</p>
    <p className="font-bold text-teal-800">Tiền mặt dự kiến {money(r.expected)}</p>
    <details><summary className="cursor-pointer">Sổ quỹ · {r.lines.length} giao dịch</summary>
     {r.lines.map((l,i)=><div key={i} className="border-b py-2 break-words">{l.invoice_id?<button className="text-teal-700 underline font-semibold" onClick={()=>openInvoice(l.invoice_id!)}>{l.ref}</button>:l.ref} · {names[l.kind]} · {names[l.method]} · {money(l.amount)}</div>)}
    </details>
   </>}
   {!r.closed?form("close",r):<>
    <p>Thực đếm {money(r.counted)}</p>
    {r.lines&&<p className={r.difference?"text-amber-800":"text-teal-700"}>{r.difference?(r.difference>0?"Thừa ":"Thiếu ")+money(Math.abs(r.difference)):"Khớp quỹ"} {r.note}</p>}
    <p>{r.recipient||"Bạn"} · {r.accepted?"Đã nhận "+when(r.accepted):"Chờ nhận bàn giao"}</p>
    {!r.accepted&&r.receiver===me&&form("accept",r)}
   </>}
  </article>
 }
 const history=rows.filter(r=>r.closed&&r.accepted)
 return <section className="rounded-2xl bg-white border border-slate-200 p-4 space-y-3 text-sm">
  <div className="flex justify-between items-center"><h2 className="text-lg font-bold">Quỹ bán hàng</h2><button className="text-teal-700" onClick={refresh}>Cập nhật</button></div>
  {error&&<p role="alert">{error}</p>}
  <p className="text-slate-600">Quỹ theo thời gian thực, độc lập với ngày xem lịch. Giao dịch ngoài thời gian mở quỹ không được cộng vào ca.</p>
  {rows.filter(r=>r.closed&&!r.accepted).map(card)}
  {!mine&&(label?<><strong>{label} · Chưa mở quỹ</strong>{form("open")}</>:<p>Chỉ mở quỹ khi đến giờ ca đã đăng ký và có quyền bán hàng. Mỗi ca mở một lần.</p>)}
  {rows.filter(r=>!r.closed&&(owner||r.cashier===me)).map(card)}
  <ReceiptModal invoice={receipt} onClose={()=>show(null)}/>
  <details><summary className="cursor-pointer font-semibold">Lịch sử bàn giao gần đây ({history.length})</summary>{history.map(card)}</details>
 </section>
}
function Count({action,row:r,busy,submit,staff,sources}:{action:string;row?:Row;busy:boolean;submit:(v:object)=>void;staff:Data["staff"];sources:Row[]}){
 const [cash,setCash]=useState("")
 const [source,pick]=useState("")
 const [to,choose]=useState("")
 const [note,write]=useState("")
 const closing=action==="close",opening=action==="open"
 const diff=Number(cash)-(r?.expected??0)
 const title=opening?"Mở ca":closing?"Đóng ca và bàn giao":"Xác nhận đã nhận tiền"
 return <form className="space-y-2 max-w-lg pt-2" onSubmit={e=>{
  e.preventDefault()
  if(!window.confirm(title+" · "+money(Number(cash))+(closing?" → "+staff.find(u=>u.id===Number(to))?.name:"")+"?"))return
  submit({amount:Number(cash),note,receiver:to?Number(to):undefined,...(source?{id:Number(source)}:{})})
 }}>
  {opening&&sources.length>0&&<select className={field} value={source} onChange={e=>{pick(e.target.value);setCash(String(sources.find(x=>x.id===Number(e.target.value))?.counted??""))}}>
   <option value="">Nhập tiền đầu ca</option>{sources.map(x=><option key={x.id} value={x.id}>Quỹ #{x.id} · {x.name} · {money(x.counted)}</option>)}
  </select>}
  <label className="block">{opening?"Tiền đầu ca":closing?"Tiền mặt thực đếm":"Số tiền thực nhận"} (đ)
   <input className={field} type="text" inputMode="numeric" pattern="[0-9]{1,12}" required value={cash} readOnly={!!source} onChange={e=>setCash(e.target.value)}/>
  </label>
  {closing&&r&&<>
   {cash&&<strong className={diff?"text-amber-800":"text-teal-700"}>{diff?(diff>0?"Thừa ":"Thiếu ")+money(Math.abs(diff)):"Khớp quỹ"}</strong>}
   <select required className={field} value={to} onChange={e=>choose(e.target.value)} aria-label="Người nhận">
    <option value="">Chọn người nhận bàn giao</option>
    {staff.filter(x=>x.id!==r.cashier||r.label==="Chủ cửa hàng").map(x=><option key={x.id} value={x.id}>{x.name} · {x.id===r.cashier?"Giữ tại quỹ chủ cửa hàng":"#"+x.id}</option>)}
   </select>
   <input className={field} maxLength={300} placeholder={diff?"Giải trình chênh lệch (bắt buộc)":"Ghi chú bàn giao"} required={!!diff} value={note} onChange={e=>write(e.target.value)}/>
  </>}
  <button className={btn} disabled={busy}>{title}</button>
 </form>
}

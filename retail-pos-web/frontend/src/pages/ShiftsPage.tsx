import TillPanel from "./TillPanel";
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Moon, Sun, Sunrise } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../components/Toast";
import { isStaffUser } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";

import { Modal } from "../components/Modal";

type Mark = {
  revision: number; status: "working" | "done" | "absent" | "unmarked";
  start: number | null; end: number | null; minutes: number; note: string; recorded_at: string;
};
type Entry = {
  id: number; staff_id: number | null; name: string; available: boolean;
  attendance?: Mark | null; history?: Mark[];
};
const labels = { working:"Đang làm", done:"Đã ra ca", absent:"Vắng", unmarked:"Chưa chấm" };
function time(m?: number | null) {
  return m == null ? "" : String(Math.floor(m/60)).padStart(2,"0") + ":" + String(m%60).padStart(2,"0");
}
function minutes(t: string) {
  if (!t) return null;
  const [h,m] = t.split(":").map(Number);
  return h*60+m;
}
function duration(n: number) {
  return Math.floor(n/60) + " giờ" + (n%60 ? " " + n%60 + " phút" : "");
}

type Slot = {
  key: "morning" | "afternoon" | "evening";
  label: string; start: string; end: string; hours: number;
  phase: "open" | "running" | "ended";
  roster?: {name:string; is_me:boolean}[];
  self_registration_blocked?: boolean; capacity?: number; registered_count?: number; registrations: Entry[];
};
type Schedule = {
  summary?: Record<string,{start:string;end:string;scheduled_minutes:number;worked_minutes:number;pending:number}>;
  work_date: string; today: string; slots: Slot[];
  staff: {id: number; name: string; username: string}[];
};
const icons = { morning: Sunrise, afternoon: Sun, evening: Moon };
const colors = { morning: "bg-orange-50 text-orange-800", afternoon: "bg-sky-50 text-sky-800", evening: "bg-indigo-50 text-indigo-800" };
const phases = {open: "Sắp tới", running: "Đang diễn ra", ended: "Đã kết thúc"};
const btn = "rounded-xl border border-slate-200 px-3 py-2 bg-white text-sm font-medium hover:bg-slate-50 disabled:opacity-50";

function move(day: string, delta: number) {
  const date = new Date(day + "T12:00:00Z");
  date.setUTCDate(date.getUTCDate() + delta);
  return date.toISOString().slice(0, 10);
}

export function ShiftsPage() {
  const { user } = useAuth();
  const owner = !isStaffUser(user);
  const { showToast } = useToast();
  const dateKey = "retailpro:shifts:day:" + user?.id;
  const [date, setDate] = useState(() => {
    try { return sessionStorage.getItem(dateKey) || ""; } catch { return ""; }
  });
  useEffect(() => {
    try { sessionStorage.setItem(dateKey, date); } catch { /* Storage is optional. */ }
  }, [date, dateKey]);
  const [data, setData] = useState<Schedule>();
  const [selected, setSelected] = useState<Record<string,string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const request = useRef(0);
  const load = async () => {
    const id = ++request.current;
    try {
      const result = await apiRequest<Schedule>("/api/shifts" + (date ? "?work_date=" + date : ""));
      if (id === request.current) {
        setData(result);
        setError("");
      }
    } catch (e) {
      if (id === request.current) setError(e instanceof Error ? e.message : "Không tải được lịch.");
    }
  };
  useEffect(() => {
    setSelected({}); setFilter("all"); setSearch("");
    void load();
    return () => { request.current++; };
  }, [date]);
  useLiveSync(load, 15000, !busy);
  const day = date || data?.work_date || "";
  const weekStart = day ? move(day, -((new Date(day + "T12:00:00Z").getUTCDay() + 6) % 7)) : "";
  const change = async (slot: Slot, entry?: Slot["registrations"][number]) => {
    if (busy || !data || data.work_date !== day) return;
    const text = slot.label + " ngày " + day.split("-").reverse().join("/");
    if (!entry && !window.confirm("Đăng ký " + text + " (" + slot.start + " – " + slot.end + ")?" )) return;
    if (entry && !window.confirm("Hủy đăng ký " + text + " của " + entry.name + "? Sau khi hủy, nhân viên không thể tự đăng ký lại ca này. Chỉ chủ cửa hàng có thể xếp lại.")) return;
    setBusy(true);
    try {
      if (entry) await apiRequest("/api/shifts/" + entry.id, { method: "DELETE" });
      else await apiRequest("/api/shifts", {
        method: "POST",
        body: JSON.stringify({ work_date: day, slot: slot.key, staff_id: owner ? Number(selected[slot.key]) : undefined })
      });
      setSelected(old => ({...old, [slot.key]: ""}));
      showToast((entry ? "Đã hủy " : "Đã đăng ký ") + text);
    } catch (e) {
      showToast(e instanceof Error ? e.message : "Chưa cập nhật được lịch", "error");
    } finally {
      await load();
      setBusy(false);
    }
  };
  const [filter,setFilter] = useState("all");
  const [search,setSearch] = useState("");
  const [edit,setEdit] = useState<{entry:Entry;slot:Slot;day:string}>();
  const [start,setStart] = useState("");
  const [end,setEnd] = useState("");
  const [note,setNote] = useState("");
  const [mode,setMode] = useState("manual");
  const [issue,setIssue] = useState("");
  const openEditor = (entry:Entry,slot:Slot,action = "manual") => {
    setEdit({entry,slot,day});
    setStart(time(entry.attendance?.start));
    setEnd(time(entry.attendance?.end));
    setNote(""); setIssue(""); setMode(action);
  };
  const mark = async (entry:Entry,action:string) => {
    if (busy) return;
    setBusy(true);
    setIssue("");
    try {
      await apiRequest("/api/shifts/" + entry.id + "/attendance", {
        method:"POST", body:JSON.stringify({
          action, revision: entry.attendance?.revision ?? 0,
          ...(edit ? {note:note.trim(), start:minutes(start), end:minutes(end)} : {})
        })
      });
      setEdit(undefined);
      showToast("Đã cập nhật công của " + entry.name);
    } catch(e) {
      const message = e instanceof Error ? e.message : "Không thể lưu bảng công";
      if (edit) setIssue(message); else showToast(message,"error");
    } finally {
      await load();
      setBusy(false);
    }
  };
  const rows = (data?.slots ?? []).flatMap(slot=>slot.registrations.map(entry=>({slot,entry})));
  const hours = rows.reduce((sum,r)=>sum+r.slot.hours,0);
  const worked = rows.reduce((sum,r)=>sum+(r.entry.attendance?.minutes ?? 0),0);
  const needsMark = (r:typeof rows[number]) => r.slot.phase !== "open" &&
    (!r.entry.attendance || r.entry.attendance.status==="unmarked" ||
      (r.entry.attendance.status==="working" && r.slot.phase==="ended"));
  const visible = rows.filter(r=> (filter==="all" || filter===r.slot.key || (filter==="pending" && needsMark(r)))
    && r.entry.name.toLowerCase().includes(search.trim().toLowerCase()));
  const primary = "rounded-lg bg-teal-700 text-white font-semibold px-3 py-2 text-sm disabled:opacity-50 hover:bg-teal-800";
  return <div className="phone-shifts space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{owner ? "Lịch ca và chấm công" : "Ca làm của tôi"}</h1>
        <p className="text-sm text-slate-600 mt-1">Giờ Việt Nam · Xếp và hủy ca trước giờ bắt đầu.</p>
      </div>
      <div className="shift-date flex flex-wrap gap-1.5 items-center">
        <button className={btn} aria-label="Ngày trước" disabled={busy || !day} onClick={()=>setDate(move(day,-1))}><ChevronLeft size={18}/></button>
        <input type="date" aria-label="Ngày làm việc" className={btn + " min-w-0"} value={day} disabled={busy}
          onChange={e=>setDate(e.target.value)} />
        <button className={btn} aria-label="Ngày sau" disabled={busy || !day} onClick={()=>setDate(move(day,1))}><ChevronRight size={18}/></button>
        <button className={btn} disabled={busy} onClick={()=>date ? setDate("") : void load()}>Hôm nay</button>
      </div>
    </header>
    <TillPanel owner={owner}/>
    {!!day && <nav aria-label="Chọn ngày trong tuần" className="grid grid-cols-7 gap-1">
      {Array.from({length:7},(_,i)=>{
        const value=move(weekStart,i);
        return <button key={value} disabled={busy} aria-pressed={value===day}
          onClick={()=>setDate(value)}
          className={"min-w-0 rounded-xl py-3 text-xs border "+(value===day?"bg-teal-700 text-white border-teal-700":"bg-white border-slate-200 text-slate-600")}>
          <span className="block">{["T2","T3","T4","T5","T6","T7","CN"][i]}</span>
          <strong className="block mt-1">{value.slice(8)}/{value.slice(5,7)}</strong>
        </button>;
      })}
    </nav>}
    {error ? <p role="alert" className="text-rose-700">{error} <button className={btn} onClick={load}>Thử lại</button></p>
      : !data || data.work_date !== day ? <p>Đang tải lịch…</p> : <>
      {!owner && data.summary && <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {Object.entries(data.summary).map(([key,total])=><section key={key} className="bg-white border rounded-xl p-4 text-sm">
          <h2 className="font-bold">{key==="week"?"Tuần đang chọn":"Tháng đang chọn"}</h2>
          <p className="text-xs text-slate-500">{total.start.split("-").reverse().join("/")} – {total.end.split("-").reverse().join("/")}</p>
          <p className="mt-2">Đã đăng ký · {duration(total.scheduled_minutes)}</p>
          <p className="font-semibold text-teal-700">Thực làm đã chốt · {duration(total.worked_minutes)}</p>
          {!!total.pending && <p className="text-amber-700">{total.pending} ca chưa đủ chấm công</p>}
        </section>)}
      </div>}
      <div className="shift-day bg-teal-800 text-white rounded-2xl px-5 py-4 flex gap-3 justify-between flex-wrap">
        <strong>{new Date(day + "T12:00:00").toLocaleDateString("vi-VN", {weekday:"long", day:"2-digit", month:"2-digit", year:"numeric"})}</strong>
        <span>{owner ? "Tổng giờ đã xếp" : "Thời gian đã đăng ký"} · <b>{hours} giờ</b></span>
      </div>
      {owner && !data.staff.length && <p className="text-amber-800">Chưa có nhân viên đang hoạt động được cấp quyền bán hàng.</p>}
      {owner && <div className="shift-kpis grid grid-cols-2 xl:grid-cols-4 gap-3">
        {[
          ["Nhân viên đã xếp", new Set(rows.map(r=>r.entry.staff_id ?? "deleted"+r.entry.id)).size],
          ["Ca cần chấm", rows.filter(needsMark).length],
          ["Lượt vắng", rows.filter(r=>r.entry.attendance?.status==="absent").length],
          ["Giờ đã chốt", duration(worked)]
        ].map(([title,value])=><div key={title} className="rounded-xl border border-slate-200 bg-white p-4">
          <p className="text-xs text-slate-500">{title}</p>
          <strong className="block text-xl mt-1 text-slate-900">{value}</strong>
        </div>)}
      </div>}
      <div className="shift-list grid gap-3 lg:grid-cols-3">
        {data.slots.map(slot => {
          const Icon = icons[slot.key];
          const choices = data.staff.filter(s => !slot.registrations.some(r=>r.staff_id === s.id));
          const full = (slot.registered_count ?? slot.registrations.length) >= (slot.capacity ?? 2);
          const blocked = !owner && !!slot.self_registration_blocked;
          const canAdd = !blocked && !full && (!owner || choices.some(s=>String(s.id) === selected[slot.key]));
          return <section key={slot.key} className="rounded-2xl border border-slate-200 bg-white p-4 flex flex-col gap-4 min-w-0">
            <div className={"rounded-xl p-4 " + colors[slot.key]}>
              <div className="flex items-center gap-2"><Icon size={20}/><h2 className="font-bold">{slot.label}</h2>
                <span className="ml-auto text-xs">{phases[slot.phase]}</span></div>
              <p className="text-xl font-semibold mt-2 tabular-nums">{slot.start} – {slot.end}</p>
              <p className="text-xs mt-1">{slot.hours} giờ · {slot.registered_count ?? slot.registrations.length}/{slot.capacity ?? 2} người</p>
            </div>
            <div className="text-sm space-y-1">
              {slot.roster?.length ? slot.roster.map((person,index)=>
                <p key={index} className={person.is_me ? "text-teal-700 font-semibold break-words" : "text-slate-700 break-words"}>
                  {person.name}{person.is_me ? " (Bạn)" : ""}
                </p>) : <p className="text-slate-500">Chưa có nhân viên đăng ký</p>}
            </div>
            {!owner && slot.registrations.map(r=><div key={r.id} className="shift-booked space-y-1 text-sm">
              <strong>Đã đăng ký</strong>
              {slot.phase === "open" ? <button className="block text-rose-700 py-2" disabled={busy} onClick={()=>change(slot,r)}>Hủy đăng ký</button>
                : <p>{labels[r.attendance?.status ?? "unmarked"]} {time(r.attendance?.start)} {r.attendance?.end ? " – " + time(r.attendance.end) + " · " + duration(r.attendance.minutes) : ""}</p>}
            </div>)}
            {blocked && !slot.registrations.length && <p className="text-sm text-amber-800">Bạn đã hủy ca này. Liên hệ chủ cửa hàng để được xếp lại.</p>}
            {slot.phase === "open" && (owner ? choices.length > 0 : !slot.registrations.length) &&
              <div className="space-y-2 mt-auto">
                {owner && <select aria-label={"Nhân viên " + slot.label} className={btn + " w-full"} disabled={busy}
                  value={canAdd ? selected[slot.key] : ""} onChange={e=>setSelected({...selected,[slot.key]:e.target.value})}>
                  <option value="">Chọn nhân viên</option>
                  {choices.map(s=><option key={s.id} value={s.id}>{s.name} ({s.username})</option>)}
                </select>}
                <button className="w-full bg-teal-700 rounded-xl text-white py-3 text-sm font-semibold hover:bg-teal-800 disabled:opacity-40"
                  disabled={!canAdd || busy} onClick={()=>change(slot)}>{blocked ? "Chỉ chủ cửa hàng được xếp lại" : full ? "Ca đã đủ 2 người" : owner ? "Xếp ca" : "Đăng ký ca"}</button>
              </div>}
          </section>;
        })}
      </div>
      {owner && <section className="shift-attendance rounded-2xl border border-slate-200 bg-white overflow-hidden">
        <header className="flex flex-wrap items-center gap-3 p-4">
          <h2 className="font-bold mr-auto">Bảng chấm công · {visible.length} lượt</h2>
          <input type="search" aria-label="Tìm nhân viên" placeholder="Tìm nhân viên…" className={btn+" w-44"} value={search} onChange={e=>setSearch(e.target.value)}/>
          <select className={btn} value={filter} aria-label="Lọc bảng công" onChange={e=>setFilter(e.target.value)}>
            <option value="all">Tất cả ca</option><option value="pending">Cần chấm</option>
            {data.slots.map(slot=><option key={slot.key} value={slot.key}>{slot.label}</option>)}
          </select>
        </header>
        <div className="hidden xl:grid grid-cols-[1.4fr_1fr_1fr_1fr_2fr] px-4 py-3 text-xs font-semibold bg-slate-50 text-slate-500">
          <span>Nhân viên / Ca</span><span>Trạng thái</span><span>Vào – Ra</span><span>Thực làm</span><span className="text-right">Thao tác</span>
        </div>
        {!visible.length && <p className="py-8 text-center text-sm text-slate-500">Không có ca phù hợp.</p>}
        {visible.map(({slot,entry})=>{
          const att = entry.attendance;
          const state = att?.status ?? "unmarked";
          const upcoming = slot.phase==="open";
          const missing = state==="working" && slot.phase==="ended";
          const late = att?.start != null ? att.start - (minutes(slot.start) ?? 0) : 0;
          return <div key={entry.id} className="grid grid-cols-2 gap-y-3 xl:grid-cols-[1.4fr_1fr_1fr_1fr_2fr] p-4 items-center text-sm border-t border-slate-100">
            <div className="break-words pr-2"><strong>{entry.name}</strong>
              <p className="text-xs text-slate-500">{slot.label} · {entry.staff_id ? "NV" + entry.staff_id : "Đã xóa"}</p>
              {!entry.available && <small className="text-amber-800">Tài khoản ngừng hoạt động</small>}
            </div>
            <div><span className={"inline-block rounded-lg px-2 py-1 text-xs font-medium "+(upcoming?"bg-slate-100 text-slate-600":state==="absent"?"bg-rose-50 text-rose-700":missing||state==="unmarked"?"bg-amber-50 text-amber-800":"bg-teal-50 text-teal-800")}>
              {upcoming?"Sắp tới":missing?"Thiếu giờ ra":labels[state]}</span>
              {late>0 && <p className="text-xs text-amber-700 mt-1">Muộn {late} phút</p>}</div>
            <div className="tabular-nums"><small className="xl:hidden block text-slate-500">Vào – Ra</small>{time(att?.start)||"—"} – {time(att?.end)||"—"}</div>
            <div><small className="xl:hidden block text-slate-500">Thực làm</small>{state==="done" ? duration(att!.minutes) : "—"}</div>
            <div className="col-span-2 xl:col-span-1 flex gap-2 flex-wrap xl:justify-end">
              {upcoming ? <button disabled={busy} className={btn+" text-rose-700"} onClick={()=>change(slot,entry)}>Hủy đăng ký</button> : <>
                {slot.phase==="running" && state==="unmarked" && <button className={primary} disabled={busy} onClick={()=>mark(entry,"in")}>Chấm vào</button>}
                {slot.phase==="running" && state==="working" && <button className={primary} disabled={busy} onClick={()=>mark(entry,"out")}>Chấm ra</button>}
                {state==="unmarked" && <button className={btn+" text-rose-700"} disabled={busy} onClick={()=>openEditor(entry,slot,"absent")}>Vắng</button>}
                <button className={btn} disabled={busy} onClick={()=>openEditor(entry,slot)}>{state==="unmarked" || missing ? "Nhập giờ" : "Chi tiết"}</button>
              </>}
            </div>
          </div>;
        })}
        <p className="p-4 text-xs text-slate-500 border-t border-slate-100">Giờ đã chốt chỉ tính ca có đủ giờ vào và ra. Ca thiếu giờ ra cần nhập giờ thực tế.</p>
      </section>}
    </>}
    {edit && <Modal open title={"Chấm công · "+edit.entry.name} onClose={()=>{if(!busy)setEdit(undefined);}}>
      <form className="space-y-4 text-sm" onSubmit={e=>{e.preventDefault();void mark(edit.entry,mode);}}>
        <p className="text-teal-800 font-semibold">{edit.day.split("-").reverse().join("/")} · {edit.slot.label} · {edit.slot.start} – {edit.slot.end}</p>
        <select className={btn+" w-full"} aria-label="Hình thức chấm" value={mode} onChange={e=>setMode(e.target.value)}>
          <option value="manual">Nhập giờ thực tế</option><option value="absent">Xác nhận vắng</option>
          {edit.entry.attendance && <option value="clear">Đưa về chưa chấm</option>}
        </select>
        {mode==="manual" && <div className="grid grid-cols-2 gap-3">
          <label>Giờ vào<input className={btn+" mt-1 w-full"} type="time" required min={edit.slot.start} max={edit.slot.end} value={start} onChange={e=>setStart(e.target.value)}/></label>
          <label>Giờ ra<input className={btn+" mt-1 w-full"} type="time" required={edit.slot.phase==="ended"} min={edit.slot.start} max={edit.slot.end} value={end} onChange={e=>setEnd(e.target.value)}/></label>
        </div>}
        <label className="block">Ghi chú nội bộ<textarea className={btn+" mt-1 w-full"} maxLength={250} value={note} placeholder="Ghi lý do khi điều chỉnh công" onChange={e=>setNote(e.target.value)}/></label>
        {issue && <p role="alert" className="text-rose-700">{issue}</p>}
        <button className={primary+" w-full"} disabled={busy}>{mode==="absent"?"Xác nhận vắng":"Lưu chấm công"}</button>
        {!!edit.entry.history?.length && <div className="space-y-2">
          <strong>Lịch sử chấm công</strong>
          {[...edit.entry.history].reverse().map(e=><div key={e.revision} className="border-t pt-2 text-xs break-words">
            {new Date(e.recorded_at).toLocaleString("vi-VN")} · {labels[e.status]} {time(e.start)} {time(e.end)}
            <p>{e.note}</p></div>)}
        </div>}
      </form>
    </Modal>}
  </div>;
}

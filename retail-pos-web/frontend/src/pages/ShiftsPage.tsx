import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Moon, Sun, Sunrise } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../components/Toast";
import { isStaffUser } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";

type Slot = {
  key: "morning" | "afternoon" | "evening";
  label: string; start: string; end: string; hours: number;
  phase: "open" | "running" | "ended";
  registrations: { id: number; staff_id: number | null; name: string; available: boolean }[];
};
type Schedule = {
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
    setSelected({});
    void load();
    return () => { request.current++; };
  }, [date]);
  useLiveSync(load, 15000, !busy);
  const day = date || data?.work_date || "";
  const change = async (slot: Slot, entry?: Slot["registrations"][number]) => {
    if (busy || !data || data.work_date !== day) return;
    const text = slot.label + " ngày " + day.split("-").reverse().join("/");
    if (entry && !window.confirm("Hủy đăng ký " + text + " của " + entry.name + "?")) return;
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
  const hours = data?.slots.reduce((sum, slot) => sum + slot.hours * slot.registrations.length, 0);
  return <div className="space-y-5">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-bold">{owner ? "Lịch ca bán hàng" : "Ca làm của tôi"}</h1>
        <p className="text-sm text-slate-600 mt-1">Giờ Việt Nam · Có thể đăng ký và hủy trước khi ca bắt đầu.</p>
      </div>
      <div className="flex flex-wrap gap-1.5 items-center">
        <button className={btn} aria-label="Ngày trước" disabled={busy || !day} onClick={()=>setDate(move(day,-1))}><ChevronLeft size={18}/></button>
        <input type="date" aria-label="Ngày làm việc" className={btn + " min-w-0"} value={day} disabled={busy}
          onChange={e=>setDate(e.target.value)} />
        <button className={btn} aria-label="Ngày sau" disabled={busy || !day} onClick={()=>setDate(move(day,1))}><ChevronRight size={18}/></button>
        <button className={btn} disabled={busy} onClick={()=>date ? setDate("") : void load()}>Hôm nay</button>
      </div>
    </header>
    {error ? <p role="alert" className="text-rose-700">{error} <button className={btn} onClick={load}>Thử lại</button></p>
      : !data || data.work_date !== day ? <p>Đang tải lịch…</p> : <>
      <div className="bg-teal-800 text-white rounded-2xl px-5 py-4 flex gap-3 justify-between flex-wrap">
        <strong>{new Date(day + "T12:00:00").toLocaleDateString("vi-VN", {weekday:"long", day:"2-digit", month:"2-digit", year:"numeric"})}</strong>
        <span>{owner ? "Tổng giờ đã xếp" : "Thời gian đã đăng ký"} · <b>{hours} giờ</b></span>
      </div>
      {owner && !data.staff.length && <p className="text-amber-800">Chưa có nhân viên đang hoạt động được cấp quyền bán hàng.</p>}
      <div className="grid gap-4 lg:grid-cols-3">
        {data.slots.map(slot => {
          const Icon = icons[slot.key];
          const choices = data.staff.filter(s => !slot.registrations.some(r=>r.staff_id === s.id));
          const canAdd = !owner || choices.some(s=>String(s.id) === selected[slot.key]);
          return <section key={slot.key} className="rounded-2xl border border-slate-200 bg-white p-4 flex flex-col gap-4 min-w-0">
            <div className={"rounded-xl p-4 " + colors[slot.key]}>
              <div className="flex items-center gap-2"><Icon size={20}/><h2 className="font-bold">{slot.label}</h2>
                <span className="ml-auto text-xs">{phases[slot.phase]}</span></div>
              <p className="text-xl font-semibold mt-2 tabular-nums">{slot.start} – {slot.end}</p>
              <p className="text-xs mt-1">{slot.hours} giờ {owner && "· " + slot.registrations.length + " người"}</p>
            </div>
            {!slot.registrations.length && <p className="text-sm text-slate-500">{owner ? "Chưa có nhân viên" : "Chưa đăng ký"}</p>}
            {slot.registrations.map(r => <div key={r.id} className="flex justify-between items-center gap-2 text-sm">
              <span className="font-medium break-words min-w-0">{owner ? r.name : "Đã đăng ký"}
                {!r.available && <small className="block text-amber-800">Tài khoản không còn hoạt động hoặc đã thu hồi quyền</small>}</span>
              {slot.phase === "open" && <button className="text-rose-700 shrink-0 py-2" disabled={busy}
                onClick={()=>change(slot,r)}>Hủy đăng ký</button>}
            </div>)}
            {slot.phase === "open" && (owner ? choices.length > 0 : !slot.registrations.length) &&
              <div className="space-y-2 mt-auto">
                {owner && <select aria-label={"Nhân viên " + slot.label} className={btn + " w-full"} disabled={busy}
                  value={canAdd ? selected[slot.key] : ""} onChange={e=>setSelected({...selected,[slot.key]:e.target.value})}>
                  <option value="">Chọn nhân viên</option>
                  {choices.map(s=><option key={s.id} value={s.id}>{s.name} ({s.username})</option>)}
                </select>}
                <button className="w-full bg-teal-700 rounded-xl text-white py-3 text-sm font-semibold hover:bg-teal-800 disabled:opacity-40"
                  disabled={!canAdd || busy} onClick={()=>change(slot)}>{owner ? "Xếp ca" : "Đăng ký ca"}</button>
              </div>}
          </section>;
        })}
      </div>
    </>}
  </div>;
}

import React, { useEffect, useRef, useState } from "react";
import {
  SlidersHorizontal,
  Store,
  Lock,
  ArrowRight,
  Mail,
  KeyRound,
  ArrowLeft,
  CheckCircle2,
  ShieldCheck,
  Zap,
  BarChart3,
  Home,
  Users,
  User as UserIcon,
  ChevronDown,
  Check,
  Eye,
  EyeOff,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useI18n } from "../i18n/I18nContext";
import { apiRequest } from "../api/client";
import { APP_VERSION } from "../version";

type AuthMode = "login" | "forgot";
type LoginRole = "owner" | "staff";

interface LoginPageProps {
  onGoRegister: () => void;
}

const ROLE_OPTIONS: Array<{
  value: LoginRole;
  label: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  iconColor: string;
}> = [
  {
    value: "owner",
    label: "Chủ cửa hàng",
    desc: "Quản trị cửa hàng, báo cáo, kho & bán hàng",
    icon: Home,
    iconColor: "text-teal-600",
  },
  {
    value: "staff",
    label: "Nhân viên",
    desc: "Bán hàng tại quầy POS, hóa đơn & khách hàng theo phân quyền",
    icon: Users,
    iconColor: "text-amber-500",
  },
];

function preference(key: string) {
  try { return localStorage.getItem("retailpro.login." + key); } catch { return null; }
}
const themes = [["teal","Xanh ngọc","#0f766e"],["blue","Xanh dương","#1d4ed8"],["purple","Tím","#6d28d9"]];

export function LoginPage({ onGoRegister }: LoginPageProps) {
  const { login, storeInfo } = useAuth();
  const { locale, setLocale } = useI18n();
  const [mode, setMode] = useState<AuthMode>("login");
  const [loginRole, setLoginRole] = useState<LoginRole>(()=>preference("role")==="staff" ? "staff" : "owner");
  const [theme, setTheme] = useState(()=>themes.find(t=>t[0]===preference("theme"))?.[0] ?? "teal");
  const [compact, setCompact] = useState(()=>preference("compact")==="true");
  const [options, setOptions] = useState(false);
  useEffect(()=>{
    try {
      localStorage.setItem("retailpro.login.theme",theme);
      localStorage.setItem("retailpro.login.compact",String(compact));
      localStorage.setItem("retailpro.login.role",loginRole);
    } catch { /* Private browsing may disable persistence. */ }
  },[theme,compact,loginRole]);
  const [roleMenuOpen, setRoleMenuOpen] = useState(false);
  const roleBoxRef = useRef<HTMLDivElement>(null);

  // Login state
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Forgot password state
  const [forgotStep, setForgotStep] = useState<1 | 2>(1);
  const [identifier, setIdentifier] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");

  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!roleMenuOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (roleBoxRef.current && !roleBoxRef.current.contains(e.target as Node)) {
        setRoleMenuOpen(false);
      }
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRoleMenuOpen(false);
    };
    document.addEventListener("mousedown", onOutside);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      document.removeEventListener("keydown", onKey);
    };
  }, [roleMenuOpen]);

  const selectedRole = ROLE_OPTIONS.find((r) => r.value === loginRole) ?? ROLE_OPTIONS[0];
  const SelectedRoleIcon = selectedRole.icon;

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setError("");
    setSuccess("");
    if (next === "forgot") {
      setForgotStep(1);
      setOtpCode("");
      setNewPassword("");
      setConfirmNewPassword("");
    }
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    const trimmed = username.trim();
    if (!trimmed) {
      setError(
        loginRole === "staff"
          ? "Vui lòng nhập tên đăng nhập nhân viên"
          : "Vui lòng đăng nhập bằng tài khoản Gmail (@gmail.com)"
      );
      return;
    }
    if (loginRole === "owner" && !trimmed.toLowerCase().endsWith("@gmail.com")) {
      setError("Vui lòng đăng nhập bằng tài khoản Gmail (@gmail.com)");
      return;
    }
    setSubmitting(true);
    try {
      await login(trimmed, password, loginRole);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập thất bại");
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string; username: string }>("/api/auth/forgot-password", {
        method: "POST",
        body: JSON.stringify({ identifier }),
      });
      setSuccess(res.message);
      setForgotStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi mã OTP");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSuccess("");
    if (newPassword !== confirmNewPassword) {
      setError("Mật khẩu mới xác nhận không khớp");
      return;
    }
    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string }>("/api/auth/reset-password", {
        method: "POST",
        body: JSON.stringify({
          identifier,
          otp_code: otpCode,
          new_password: newPassword,
        }),
      });
      setMode("login");
      setUsername(identifier);
      setPassword("");
      setSuccess(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đặt lại mật khẩu thất bại");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div data-theme={theme} data-compact={compact} className="phone-login min-h-screen w-full grid lg:grid-cols-2 bg-white">
      {/* Left half: Full-bleed Slate-900 -> Teal-950 brand panel (matches 5173 & 8000) */}
      <aside
        className="relative hidden lg:flex flex-col justify-between px-8 py-9 sm:px-12 lg:px-16 lg:py-12 text-white overflow-hidden"
        style={{
          background: "linear-gradient(145deg, #0f172a 0%, #112a38 56%, #134e4a 100%)",
        }}
      >
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-teal-600 flex items-center justify-center shadow-md shadow-teal-900/40 shrink-0">
            <Store className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight leading-tight text-white">RetailPro</h1>
            <p className="text-[11px] text-slate-300 mt-0.5">Hệ thống Quản lý Bán hàng &amp; Kho</p>
          </div>
        </div>

        <div className="my-10 lg:my-auto max-w-xl">
          <h2 className="text-3xl lg:text-4xl font-bold leading-tight tracking-tight text-white">
            Vận hành bán lẻ tập trung,{" "}
            <span className="text-teal-300">chính xác theo thời gian thực</span>
          </h2>
          <p className="mt-4 text-sm lg:text-[15px] text-slate-300 leading-relaxed max-w-lg">
            Quầy thu ngân POS tốc độ cao, quản lý tồn kho, nhập hàng, kiểm kho, công nợ đối tác và
            xuất báo cáo tài chính chuyên nghiệp.
          </p>

          <div className="mt-9 pt-7 border-t border-white/10 space-y-4 text-sm text-slate-200">
            <div className="flex items-start gap-3.5">
              <div className="w-9 h-9 rounded-xl bg-white/10 text-teal-300 flex items-center justify-center shrink-0 mt-0.5">
                <Zap className="w-4 h-4" />
              </div>
              <div>
                <p className="font-semibold text-white">Quầy thu ngân POS đa tab tức thì</p>
                <p className="text-xs text-slate-300 mt-0.5">
                  Bán hàng POS đa tab, quét mã vạch và in hóa đơn K80 tức thì
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-9 h-9 rounded-xl bg-white/10 text-teal-300 flex items-center justify-center shrink-0 mt-0.5">
                <BarChart3 className="w-4 h-4" />
              </div>
              <div>
                <p className="font-semibold text-white">Đồng bộ tồn kho &amp; doanh thu tự động</p>
                <p className="text-xs text-slate-300 mt-0.5">
                  Đồng bộ tồn kho, sổ thẻ kho, doanh thu và lợi nhuận tự động
                </p>
              </div>
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-9 h-9 rounded-xl bg-white/10 text-teal-300 flex items-center justify-center shrink-0 mt-0.5">
                <ShieldCheck className="w-4 h-4" />
              </div>
              <div>
                <p className="font-semibold text-white">Xác thực Gmail &amp; bảo mật OTP</p>
                <p className="text-xs text-slate-300 mt-0.5">
                  Xác thực tài khoản và khôi phục mật khẩu an toàn qua Email OTP
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="hidden lg:flex items-center gap-3 text-xs text-slate-400 font-medium pt-4 border-t border-white/10">
          <span>Bán hàng POS</span>
          <span className="w-1 h-1 rounded-full bg-slate-500" />
          <span>Quản lý kho</span>
          <span className="w-1 h-1 rounded-full bg-slate-500" />
          <span>Phân tích BI đồng bộ</span>
        </div>
      </aside>

      {/* Right half: Clean full-height white login workspace */}
      <main className="flex flex-col justify-between px-6 py-8 sm:px-12 lg:px-16 bg-white">
        <div className="login-tools flex items-center justify-between gap-3">
          <div className="lg:hidden flex items-center gap-2 font-bold tracking-tight text-lg">
            <span className="login-logo"><Store size={20}/></span>RetailPro
          </div>
          <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50 p-0.5 text-[11px] font-semibold" data-no-i18n="true">
            <button
              type="button"
              onClick={() => setLocale("vi")}
              className={`px-2 py-1 rounded-md transition ${
                locale === "vi" ? "bg-teal-700 text-white shadow-xs" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              VI
            </button>
            <button
              type="button"
              onClick={() => setLocale("en")}
              className={`px-2 py-1 rounded-md transition ${
                locale === "en" ? "bg-teal-700 text-white shadow-xs" : "text-slate-600 hover:text-slate-900"
              }`}
            >
              EN
            </button>
          </div>
          <button type="button" aria-label="Tùy chỉnh đăng nhập" aria-expanded={options}
            className="lg:hidden rounded-xl border border-slate-200 p-2.5 text-slate-700"
            onClick={()=>setOptions(!options)}><SlidersHorizontal size={19}/></button>
          <div className="hidden lg:inline-flex items-center gap-2 text-xs font-semibold text-slate-500">
            <span className="w-2 h-2 rounded-full bg-teal-600" />
            <span data-no-i18n="true">{storeInfo.store_name}</span>
          </div>
        </div>

        {options && <section className="lg:hidden rounded-2xl bg-slate-50 border border-slate-200 p-3 text-sm space-y-3">
          <div className="flex items-center justify-between">
            <b>Giao diện đăng nhập</b>
            <button type="button" className="text-teal-700 font-semibold p-2" onClick={()=>setOptions(false)}>Xong</button>
          </div>
          <div className="flex gap-3 items-center">Màu chủ đề
            {themes.map(([key,name,color])=><button type="button" key={key} aria-label={name} aria-pressed={theme===key}
              onClick={()=>setTheme(key)} style={{background:color}} className="rounded-full grid place-items-center w-10 h-10 text-white">
              {theme===key && <Check size={20}/>}</button>)}
          </div>
          <label className="flex items-center gap-2 py-1"><input type="checkbox" checked={compact} className="w-5 h-5"
            onChange={e=>setCompact(e.target.checked)}/>Bố cục thu gọn</label>
          <p className="text-xs text-slate-500">Thiết bị ghi nhớ giao diện và vai trò vừa chọn.</p>
        </section>}
        <div className="login-content w-full max-w-[420px] mx-auto my-8">
          <div className="mb-6">
            <h3 className="text-2xl sm:text-[28px] font-bold tracking-tight text-slate-900">
              {mode === "login" ? "Đăng nhập hệ thống" : "Khôi phục mật khẩu"}
            </h3>
            <p className="text-sm text-slate-500 mt-1.5 leading-relaxed">
              {mode === "login"
                ? "Nhập tài khoản của bạn để truy cập quầy bán hàng."
                : "Nhập địa chỉ Gmail đã đăng ký để nhận mã OTP đặt lại mật khẩu."}
            </p>
          </div>

          {error && (
            <div className="mb-4 px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {error}
            </div>
          )}

          {success && (
            <div className="mb-4 px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-sm flex items-start gap-2">
              <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0 text-emerald-600" />
              <span>{success}</span>
            </div>
          )}

          {/* MODE 1: LOGIN */}
          {mode === "login" && (
            <form onSubmit={handleLogin} className="space-y-4">
              {/* Split-icon Role Dropdown (Chủ cửa hàng / Nhân viên) */}
              <div className="phone-roles lg:hidden" role="group" aria-label="Vai trò đăng nhập">
                {ROLE_OPTIONS.map(({value,label,icon:Icon})=>
                  <button key={value} type="button" disabled={submitting} aria-pressed={loginRole===value}
                    onClick={()=>{
                      if (value!==loginRole) {
                        setLoginRole(value); setError(""); setPassword(""); setUsername(""); setShowPassword(false);
                      }
                    }}><Icon className="w-5 h-5"/>{label}</button>)}
              </div>
              <div ref={roleBoxRef} className="relative hidden lg:block">
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Vai trò đăng nhập
                </label>
                <button
                  type="button"
                  onClick={() => setRoleMenuOpen((v) => !v)}
                  aria-expanded={roleMenuOpen}
                  aria-haspopup="listbox"
                  className={`w-full flex items-stretch rounded-xl border bg-white text-left transition ${
                    roleMenuOpen
                      ? "border-teal-600 ring-2 ring-teal-600/20"
                      : "border-slate-300 hover:border-slate-400"
                  }`}
                >
                  <span className="w-12 flex items-center justify-center border-r border-slate-200 bg-slate-50/70 rounded-l-xl shrink-0">
                    <SelectedRoleIcon className={`w-5 h-5 ${selectedRole.iconColor}`} />
                  </span>
                  <span className="flex-1 flex items-center justify-between px-3.5 py-3">
                    <span className="text-sm font-semibold text-slate-800">
                      {selectedRole.label}
                    </span>
                    <ChevronDown
                      className={`w-4 h-4 text-slate-500 transition-transform duration-150 ${
                        roleMenuOpen ? "rotate-180 text-teal-700" : ""
                      }`}
                    />
                  </span>
                </button>

                {roleMenuOpen && (
                  <div
                    role="listbox"
                    className="absolute left-0 right-0 top-full mt-1.5 z-30 bg-white border border-slate-200 rounded-xl shadow-lg py-1.5 overflow-hidden"
                  >
                    {ROLE_OPTIONS.map((opt) => {
                      const OptIcon = opt.icon;
                      const active = opt.value === loginRole;
                      return (
                        <button
                          key={opt.value}
                          type="button"
                          role="option"
                          aria-selected={active}
                          onClick={() => {
                            setLoginRole(opt.value);
                            setRoleMenuOpen(false);
                            setError("");
                          }}
                          className={`w-full flex items-center justify-between gap-3 px-3.5 py-2.5 text-left transition ${
                            active
                              ? "bg-teal-50/80 text-teal-900"
                              : "text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          <span className="flex items-center gap-3 min-w-0">
                            <span className="w-8 h-8 rounded-lg bg-white border border-slate-200 flex items-center justify-center shrink-0">
                              <OptIcon className={`w-4 h-4 ${opt.iconColor}`} />
                            </span>
                            <span className="min-w-0">
                              <span className="block text-sm font-semibold leading-tight">
                                {opt.label}
                              </span>
                              <span className="block text-[11px] text-slate-500 truncate mt-0.5">
                                {opt.desc}
                              </span>
                            </span>
                          </span>
                          {active && <Check className="w-4 h-4 text-teal-700 shrink-0" />}
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {loginRole === "staff"
                    ? "Tên đăng nhập hoặc email"
                    : "Tài khoản Gmail"}
                </label>
                <div className="relative">
                  {loginRole === "staff" ? (
                    <UserIcon className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  ) : (
                    <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  )}
                  <input
                    type={loginRole === "staff" ? "text" : "email"}
                    required
                    autoComplete={loginRole === "staff" ? "username" : "email"}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-sm text-slate-900 focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                    placeholder={loginRole === "staff" ? "VD: thungan01" : "tenban@gmail.com"}
                  />
                </div>
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-slate-700">Mật khẩu</label>
                  {loginRole === "owner" && (
                    <button
                      type="button"
                      onClick={() => switchMode("forgot")}
                      className="text-xs font-semibold text-teal-700 hover:underline"
                    >
                      Quên mật khẩu?
                    </button>
                  )}
                </div>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? "text" : "password"}
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="w-full pl-10 pr-11 py-2.5 rounded-xl border border-slate-300 text-sm text-slate-900 focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                    placeholder="Nhập mật khẩu"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition"
              >
                <span>{submitting ? "Đang đăng nhập..." : "Đăng nhập"}</span>
                <ArrowRight className="w-4 h-4" />
              </button>

              {loginRole === "owner" ? (
                <p className="text-center text-sm text-slate-600 pt-2">
                  Chưa có tài khoản?{" "}
                  <button
                    type="button"
                    onClick={onGoRegister}
                    className="font-semibold text-teal-700 hover:underline"
                  >
                    Đăng ký ngay
                  </button>
                </p>
              ) : (
                <p className="text-center text-xs text-slate-500 pt-2 leading-relaxed">
                  Tài khoản &amp; mật khẩu nhân viên do <strong>Chủ cửa hàng</strong> cấp và phân quyền trong mục{" "}
                  <strong>Nhân viên</strong>.
                </p>
              )}
            </form>
          )}

          {/* MODE 2: FORGOT PASSWORD */}
          {mode === "forgot" && forgotStep === 1 && (
            <form onSubmit={handleRequestOtp} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Địa chỉ Gmail đã đăng ký
                </label>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    required
                    value={identifier}
                    onChange={(e) => setIdentifier(e.target.value)}
                    className="w-full pl-10 pr-4 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                    placeholder="tenban@gmail.com"
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white font-semibold text-sm flex items-center justify-center gap-2 shadow-sm transition"
              >
                <KeyRound className="w-4 h-4" />
                <span>{submitting ? "Đang gửi mã OTP..." : "Gửi mã xác thực OTP về Email"}</span>
              </button>

              <button
                type="button"
                onClick={() => switchMode("login")}
                className="w-full inline-flex items-center justify-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900 pt-1"
              >
                <ArrowLeft className="w-4 h-4" />
                Quay lại đăng nhập
              </button>
            </form>
          )}

          {mode === "forgot" && forgotStep === 2 && (
            <form onSubmit={handleResetPassword} className="space-y-3.5">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Mã xác thực OTP (6 số từ Email) *
                </label>
                <input
                  required
                  maxLength={6}
                  minLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-base font-bold tracking-[0.35em] text-center tabular-nums focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                  placeholder="000000"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Mật khẩu mới *</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                  placeholder="Tối thiểu 6 ký tự"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Xác nhận mật khẩu mới *</label>
                <input
                  type="password"
                  required
                  minLength={6}
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                  placeholder="Nhập lại mật khẩu mới"
                />
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full py-3 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white font-semibold text-sm shadow-sm transition"
              >
                {submitting ? "Đang cập nhật..." : "Đặt lại mật khẩu"}
              </button>

              <button
                type="button"
                onClick={() => switchMode("login")}
                className="w-full inline-flex items-center justify-center gap-1.5 text-sm font-medium text-slate-600 hover:text-slate-900"
              >
                <ArrowLeft className="w-4 h-4" />
                Quay lại đăng nhập
              </button>
            </form>
          )}
        </div>

        <footer className="text-center text-xs text-slate-400">
          <span data-no-i18n="true">© RetailPro · </span>
          <span>Hệ thống Quản lý Bán hàng &amp; Kho</span>
          <span className="font-mono" data-no-i18n="true"> · v{APP_VERSION}</span>
        </footer>
      </main>
    </div>
  );
}

import React, { useState } from "react";
import {
  Store,
  User as UserIcon,
  Mail,
  Phone,
  Calendar,
  MapPin,
  CreditCard,
  Lock,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ShieldCheck,
  RefreshCw,
} from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import type { User } from "../types";

interface RegisterPageProps {
  onGoLogin: () => void;
}

export function RegisterPage({ onGoLogin }: RegisterPageProps) {
  const { storeInfo, setSession } = useAuth();
  const [step, setStep] = useState<1 | 2>(1);

  const [form, setForm] = useState({
    store_name: "",
    full_name: "",
    username: "",
    email: "",
    phone: "",
    date_of_birth: "",
    gender: "Nam",
    id_number: "",
    address: "",
    password: "",
    confirm_password: "",
  });

  const [otpCode, setOtpCode] = useState("");
  const [infoMessage, setInfoMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const requestOtp = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setError("");
    setInfoMessage("");

    if (!form.email.trim().toLowerCase().endsWith("@gmail.com")) {
      setError("Vui lòng sử dụng địa chỉ Gmail (@gmail.com) để đăng ký");
      return;
    }
    const todayIso = new Date().toISOString().slice(0, 10);
    if (form.date_of_birth && form.date_of_birth > todayIso) {
      setError("Ngày sinh không được lớn hơn ngày hiện tại");
      return;
    }
    if (form.password !== form.confirm_password) {
      setError("Mật khẩu xác nhận không khớp");
      return;
    }

    setSubmitting(true);
    try {
      const res = await apiRequest<{ message: string; email_sent: boolean }>(
        "/api/auth/register/request-otp",
        {
          method: "POST",
          body: JSON.stringify({
            store_name: form.store_name,
            username: form.username,
            full_name: form.full_name,
            email: form.email,
            phone: form.phone,
            date_of_birth: form.date_of_birth,
            gender: form.gender,
            address: form.address,
            id_number: form.id_number,
          }),
        }
      );
      setInfoMessage(res.message);
      setStep(2);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi mã OTP");
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyAndRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await apiRequest<{ access_token: string; user: User }>("/api/auth/register/verify", {
        method: "POST",
        body: JSON.stringify({
          store_name: form.store_name,
          username: form.username,
          full_name: form.full_name,
          email: form.email,
          phone: form.phone,
          date_of_birth: form.date_of_birth,
          gender: form.gender,
          address: form.address,
          id_number: form.id_number,
          password: form.password,
          otp_code: otpCode,
        }),
      });
      window.history.replaceState({}, "", "/");
      setSession(res.access_token, res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Xác thực OTP thất bại");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex items-center justify-center p-4 py-8">
      <div className="w-full max-w-3xl bg-white rounded-3xl shadow-xl border border-slate-200 overflow-hidden">
        {/* Top header */}
        <div className="bg-slate-900 text-white px-6 sm:px-8 py-6 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-2xl bg-teal-600 flex items-center justify-center">
              <Store className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight">Đăng ký tài khoản RetailPro</h1>
              <p className="text-xs text-slate-400">{storeInfo.store_name}</p>
            </div>
          </div>

          <button
            type="button"
            onClick={onGoLogin}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-200 transition"
          >
            <ArrowLeft className="w-4 h-4" />
            Quay lại Đăng nhập
          </button>
        </div>

        {/* Stepper */}
        <div className="px-6 sm:px-8 pt-5 pb-3 border-b border-slate-100 flex items-center gap-4 text-xs font-semibold">
          <div className={`flex items-center gap-2 ${step === 1 ? "text-teal-700" : "text-emerald-700"}`}>
            <span
              className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold ${
                step === 1 ? "bg-teal-700 text-white" : "bg-emerald-100 text-emerald-700"
              }`}
            >
              1
            </span>
            <span>Thông tin cá nhân</span>
          </div>
          <div className="h-px flex-1 bg-slate-200" />
          <div className={`flex items-center gap-2 ${step === 2 ? "text-teal-700" : "text-slate-400"}`}>
            <span
              className={`w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold ${
                step === 2 ? "bg-teal-700 text-white" : "bg-slate-200 text-slate-500"
              }`}
            >
              2
            </span>
            <span>Xác thực OTP qua Email</span>
          </div>
        </div>

        <div className="p-6 sm:p-8">
          {error && (
            <div className="mb-4 px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm">
              {error}
            </div>
          )}

          {step === 1 && (
            <form onSubmit={requestOtp} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Tên cửa hàng *</label>
                  <div className="relative">
                    <Store className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={2}
                      value={form.store_name}
                      onChange={(e) => setForm({ ...form, store_name: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm font-medium focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="VD: Cửa hàng Tiện lợi Minh Anh"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Họ và tên đầy đủ *</label>
                  <div className="relative">
                    <UserIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={2}
                      value={form.full_name}
                      onChange={(e) => setForm({ ...form, full_name: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="Nguyễn Văn An"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Tên đăng nhập *</label>
                  <div className="relative">
                    <UserIcon className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={3}
                      value={form.username}
                      onChange={(e) => setForm({ ...form, username: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="nguyenvanan"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Email nhận mã OTP *</label>
                  <div className="relative">
                    <Mail className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="email"
                      required
                      value={form.email}
                      onChange={(e) => setForm({ ...form, email: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="email@gmail.com"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Số điện thoại *</label>
                  <div className="relative">
                    <Phone className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={9}
                      value={form.phone}
                      onChange={(e) => setForm({ ...form, phone: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="0912345678"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Ngày sinh *</label>
                  <div className="relative">
                    <Calendar className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="date"
                      required
                      max={new Date().toISOString().slice(0, 10)}
                      value={form.date_of_birth}
                      onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Giới tính *</label>
                  <select
                    required
                    value={form.gender}
                    onChange={(e) => setForm({ ...form, gender: e.target.value })}
                    className="w-full px-3.5 py-2.5 rounded-xl border border-slate-300 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-teal-600"
                  >
                    <option value="Nam">Nam</option>
                    <option value="Nữ">Nữ</option>
                    <option value="Khác">Khác</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Số CCCD / CMND *</label>
                  <div className="relative">
                    <CreditCard className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={9}
                      value={form.id_number}
                      onChange={(e) => setForm({ ...form, id_number: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="001203012345"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Địa chỉ thường trú *</label>
                  <div className="relative">
                    <MapPin className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      required
                      minLength={5}
                      value={form.address}
                      onChange={(e) => setForm({ ...form, address: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="Số nhà, đường, quận/huyện, tỉnh/TP"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Mật khẩu *</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="password"
                      required
                      minLength={6}
                      value={form.password}
                      onChange={(e) => setForm({ ...form, password: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="Tối thiểu 6 ký tự"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Xác nhận mật khẩu *</label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                    <input
                      type="password"
                      required
                      minLength={6}
                      value={form.confirm_password}
                      onChange={(e) => setForm({ ...form, confirm_password: e.target.value })}
                      className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
                      placeholder="Nhập lại mật khẩu"
                    />
                  </div>
                </div>
              </div>

              {error && (
                <div role="alert" className="px-4 py-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm font-medium">
                  {error}
                </div>
              )}

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white font-semibold text-sm inline-flex items-center justify-center gap-2 shadow-sm transition"
                >
                  <span>{submitting ? "Đang gửi mã OTP..." : "Tiếp tục — Gửi mã OTP về Email"}</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            </form>
          )}

          {step === 2 && (
            <form onSubmit={handleVerifyAndRegister} className="max-w-md mx-auto space-y-4 py-2">
              <div className="text-center space-y-1">
                <div className="w-12 h-12 rounded-2xl bg-teal-50 text-teal-700 flex items-center justify-center mx-auto mb-2">
                  <ShieldCheck className="w-6 h-6" />
                </div>
                <h2 className="text-lg font-bold text-slate-900">Xác thực mã OTP qua Email</h2>
                <p className="text-xs text-slate-500">
                  Nhập mã xác thực 6 số đã được gửi tới <strong>{form.email}</strong>
                </p>
              </div>

              {infoMessage && (
                <div className="px-4 py-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-start gap-2">
                  <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0 text-emerald-600" />
                  <span>{infoMessage}</span>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5 text-center">
                  Nhập mã OTP 6 chữ số *
                </label>
                <input
                  required
                  maxLength={6}
                  minLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, ""))}
                  className="w-full px-4 py-3 rounded-xl border border-slate-300 text-xl font-bold tracking-[0.4em] text-center tabular-nums focus:outline-none focus:ring-2 focus:ring-teal-600"
                  placeholder="000000"
                />
              </div>

              <button
                type="submit"
                disabled={submitting || otpCode.length !== 6}
                className="w-full py-2.5 px-4 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white font-semibold text-sm shadow-sm transition"
              >
                {submitting ? "Đang xác thực..." : "Xác nhận & Hoàn tất đăng ký"}
              </button>

              <div className="flex items-center justify-between pt-2 text-xs">
                <button
                  type="button"
                  onClick={() => {
                    setStep(1);
                    setError("");
                  }}
                  className="text-slate-600 hover:text-slate-900 font-medium inline-flex items-center gap-1"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  Sửa thông tin
                </button>
                <button
                  type="button"
                  disabled={submitting}
                  onClick={() => requestOtp()}
                  className="text-teal-700 hover:underline font-semibold inline-flex items-center gap-1"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Gửi lại mã OTP
                </button>
              </div>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

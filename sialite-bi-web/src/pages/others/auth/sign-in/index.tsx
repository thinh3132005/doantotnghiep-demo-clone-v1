import { PageMeta } from "@/components/shared/page-meta";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { EyeCloseIcon, EyeIcon } from "@/icons";
import { apiPost } from "@/services/smartbi-api";
import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router";

interface ForgotSendResponse {
  status: string;
  email: string;
  message: string;
}

interface ResetPasswordResponse {
  status: string;
  username: string;
  message: string;
}

export default function SignIn() {
  const { session, signIn } = useSmartBI();
  const navigate = useNavigate();

  const [mode, setMode] = useState<"signin" | "forgot">("signin");
  const [portal, setPortal] = useState<"owner" | "system_admin" | "auto">(
    "auto",
  );
  const [forgotStep, setForgotStep] = useState<"email" | "verify">("email");

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [signinSuccess, setSigninSuccess] = useState("");

  const [resetEmail, setResetEmail] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [resetBusy, setResetBusy] = useState(false);
  const [resetError, setResetError] = useState("");
  const [resetNotice, setResetNotice] = useState("");

  if (session?.authenticated) {
    return <Navigate to="/" replace />;
  }

  const openForgotView = () => {
    setError("");
    setSigninSuccess("");
    setResetError("");
    setResetNotice("");
    setOtpCode("");
    setNewPassword("");
    setConfirmPassword("");
    setForgotStep("email");
    setMode("forgot");
  };

  const backToSignIn = () => {
    setError("");
    setResetError("");
    setResetNotice("");
    setMode("signin");
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError("");
    setSigninSuccess("");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(username.trim())) {
      setError("Vui lòng nhập địa chỉ email hợp lệ.");
      return;
    }
    setBusy(true);
    try {
      await signIn(username.trim(), password, portal);
      void navigate("/", { replace: true });
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể đăng nhập. Vui lòng kiểm tra lại tài khoản và mật khẩu.",
      );
    } finally {
      setBusy(false);
    }
  };

  const handleSendOtp = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    setResetBusy(true);
    setResetError("");
    setResetNotice("");
    try {
      const res = await apiPost<ForgotSendResponse>(
        "/api/admin/forgot-password/",
        session?.csrf_token ?? "",
        { email: resetEmail.trim() },
      );
      setResetEmail(res.email);
      setResetNotice(res.message);
      setForgotStep("verify");
    } catch (err: unknown) {
      setResetError(
        err instanceof Error ? err.message : "Email của bạn không chính xác.",
      );
    } finally {
      setResetBusy(false);
    }
  };

  const handleVerifyAndReset = async (e: FormEvent) => {
    e.preventDefault();
    if (newPassword.length < 8 || newPassword !== confirmPassword) {
      setResetError("Mật khẩu cần ít nhất 8 ký tự và hai lần nhập phải khớp.");
      return;
    }
    setResetBusy(true);
    setResetError("");
    try {
      const res = await apiPost<ResetPasswordResponse>(
        "/api/admin/reset-password/",
        session?.csrf_token ?? "",
        {
          email: resetEmail.trim(),
          otp_code: otpCode.trim(),
          new_password: newPassword,
          confirm_password: confirmPassword,
        },
      );
      setUsername(res.username);
      setPassword(newPassword);
      setSigninSuccess(res.message);
      setMode("signin");
    } catch (err: unknown) {
      setResetError(
        err instanceof Error
          ? err.message
          : "Không thể đặt lại mật khẩu. Vui lòng kiểm tra lại mã xác thực.",
      );
    } finally {
      setResetBusy(false);
    }
  };

  if (mode === "forgot") {
    return (
      <>
        <PageMeta
          title="Quên mật khẩu | MartVi Insight"
          description="Nhận mã xác thực 6 chữ số qua email để đặt lại mật khẩu tài khoản MartVi Insight"
        />
        <div className="mx-auto w-full max-w-[400px]">
          <button
            type="button"
            onClick={backToSignIn}
            className="inline-flex items-center gap-1.5 rounded-md py-1 text-xs font-semibold text-slate-600 transition hover:text-slate-900 focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none dark:text-slate-300 dark:hover:text-white"
          >
            <svg
              viewBox="0 0 16 16"
              fill="none"
              className="size-3.5 shrink-0"
              aria-hidden="true"
            >
              <path
                d="M10 12.5L5.5 8L10 3.5"
                stroke="currentColor"
                strokeWidth="1.6"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
            <span>Quay lại đăng nhập</span>
          </button>

          <h1 className="mt-4 text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Quên mật khẩu
          </h1>
          <p className="mt-1.5 text-sm leading-relaxed text-slate-600 dark:text-slate-300">
            {forgotStep === "email"
              ? "Nhập đúng địa chỉ email đã đăng ký với tài khoản để nhận mã xác thực gồm 6 chữ số."
              : "Nhập mã xác thực 6 chữ số vừa được gửi về email của bạn và tạo mật khẩu mới."}
          </p>

          {resetNotice && (
            <div
              role="status"
              className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs leading-relaxed font-medium text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-200"
            >
              {resetNotice}
            </div>
          )}

          {resetError && (
            <div
              role="alert"
              className="mt-5 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs leading-relaxed font-medium text-rose-800 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-200"
            >
              {resetError}
            </div>
          )}

          {forgotStep === "email" ? (
            <form
              onSubmit={(e) => void handleSendOtp(e)}
              className="mt-6 space-y-4"
            >
              <div>
                <label
                  htmlFor="reset-email"
                  className="mb-1.5 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                >
                  Email đăng ký tài khoản
                </label>
                <input
                  id="reset-email"
                  name="email"
                  type="email"
                  autoComplete="email"
                  required
                  value={resetEmail}
                  onChange={(e) => setResetEmail(e.target.value)}
                  placeholder="Nhập địa chỉ email của bạn"
                  className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 text-sm text-slate-900 caret-brand-500 transition placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
                />
              </div>

              <Button
                type="submit"
                className="mt-1 h-11 w-full rounded-lg text-sm font-semibold shadow-theme-xs"
                disabled={resetBusy}
              >
                {resetBusy ? "Đang kiểm tra & gửi mã…" : "Gửi mã xác thực 6 số"}
              </Button>
            </form>
          ) : (
            <form
              onSubmit={(e) => void handleVerifyAndReset(e)}
              className="mt-6 space-y-4"
            >
              <div>
                <div className="mb-1.5 flex items-center justify-between gap-2">
                  <label
                    htmlFor="reset-otp"
                    className="block text-xs font-semibold text-slate-800 dark:text-slate-200"
                  >
                    Mã xác thực (6 chữ số)
                  </label>
                  <button
                    type="button"
                    disabled={resetBusy}
                    onClick={() => void handleSendOtp()}
                    className="rounded text-xs font-semibold text-brand-600 transition hover:text-brand-700 hover:underline disabled:opacity-50 dark:text-brand-300 dark:hover:text-brand-200"
                  >
                    Gửi lại mã
                  </button>
                </div>
                <input
                  id="reset-otp"
                  name="otp"
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  required
                  value={otpCode}
                  onChange={(e) =>
                    setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  placeholder="Nhập mã 6 số từ email"
                  className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 font-mono text-base font-semibold tracking-widest text-slate-900 caret-brand-500 transition placeholder:font-sans placeholder:text-sm placeholder:font-normal placeholder:tracking-normal placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
                />
              </div>

              <div>
                <label
                  htmlFor="reset-new-password"
                  className="mb-1.5 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                >
                  Mật khẩu mới
                </label>
                <div className="relative">
                  <input
                    id="reset-new-password"
                    name="new_password"
                    type={showNewPassword ? "text" : "password"}
                    autoComplete="new-password"
                    required

                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="Tối thiểu 8 ký tự"
                    className="h-11 w-full rounded-lg border border-slate-300 bg-white ps-3.5 pe-11 text-sm text-slate-900 caret-brand-500 transition placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
                  />
                  <button
                    type="button"
                    onClick={() => setShowNewPassword((v) => !v)}
                    aria-label={
                      showNewPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"
                    }
                    className="absolute inset-y-0 end-1 my-auto flex size-9 items-center justify-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-slate-700 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
                  >
                    {showNewPassword ? (
                      <EyeIcon className="size-4.5" />
                    ) : (
                      <EyeCloseIcon className="size-4.5" />
                    )}
                  </button>
                </div>
              </div>

              <div>
                <label
                  htmlFor="reset-confirm-password"
                  className="mb-1.5 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                >
                  Xác nhận mật khẩu mới
                </label>
                <input
                  id="reset-confirm-password"
                  name="confirm_password"
                  type={showNewPassword ? "text" : "password"}
                  autoComplete="new-password"
                  required

                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Nhập lại mật khẩu mới"
                  className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 text-sm text-slate-900 caret-brand-500 transition placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
                />
              </div>

              <Button
                type="submit"
                className="mt-1 h-11 w-full rounded-lg text-sm font-semibold shadow-theme-xs"
                disabled={resetBusy}
              >
                {resetBusy ? "Đang cập nhật…" : "Xác nhận đặt lại mật khẩu"}
              </Button>
            </form>
          )}
        </div>
      </>
    );
  }

  return (
    <>
      <PageMeta
        title="Đăng nhập | MartVi Insight"
        description="Đăng nhập hệ thống phân tích bán hàng và tồn kho MartVi Insight"
      />
      <div className="mx-auto w-full max-w-[420px]">
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
          Đăng nhập MartVi Insight
        </h1>
        <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
          Nhập email và mật khẩu để tự nhận diện vai trò. Bạn cũng có thể chọn
          vai trò bên dưới.
        </p>
        <div
          className="mt-5 grid grid-cols-2 gap-x-3 gap-y-1"
          role="group"
          aria-label="Vai trò đăng nhập"
        >
          {(
            [
              {
                key: "owner",
                label: "Chủ cửa hàng",
                scope: "Cửa hàng được cấp quyền",
                desc: "Theo dõi doanh thu, tồn kho và báo cáo của cửa hàng.",
              },
              {
                key: "system_admin",
                label: "Quản trị hệ thống",
                scope: "Toàn hệ thống",
                desc: "Quản lý các cửa hàng, tài khoản và dữ liệu.",
              },
            ] as const
          ).map((item) => {
            const active = portal === item.key;
            return (
              <button
                key={item.key}
                type="button"
                aria-pressed={active}
                disabled={busy}
                onClick={() => {
                  setShowPassword(false);
                  setPortal(active ? "auto" : item.key);
                  setError("");
                  setSigninSuccess("");
                }}
                className={`row-span-3 grid grid-rows-subgrid items-start justify-items-start rounded-xl border p-3 text-start transition focus-visible:ring-3 focus-visible:ring-brand-500/20 focus-visible:outline-none ${active ? "border-brand-500 bg-brand-50/85 text-slate-900 ring-2 ring-brand-500/15 dark:border-brand-400 dark:bg-brand-500/15 dark:text-white" : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50/70 dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-200 dark:hover:border-slate-700 dark:hover:bg-slate-800/70"}`}
              >
                <span className="text-xs leading-snug font-bold">
                  {item.label}
                </span>
                <span
                  className={`inline-flex rounded-lg px-2 py-0.5 text-[11px] font-semibold ${active ? "bg-brand-500 text-white" : "bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400"}`}
                >
                  {item.scope}
                </span>
                <span
                  className={`mt-0.5 w-full text-xs leading-snug ${active ? "text-brand-700 dark:text-brand-200" : "text-slate-500 dark:text-slate-400"}`}
                >
                  {item.desc}
                </span>
              </button>
            );
          })}
        </div>

        {signinSuccess && (
          <div
            role="status"
            className="mt-5 rounded-lg border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-xs leading-relaxed font-medium text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-200"
          >
            {signinSuccess}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="mt-5 rounded-lg border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs leading-relaxed font-medium text-rose-800 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} className="mt-6 space-y-4">
          <div>
            <label
              htmlFor="signin-username"
              className="mb-1.5 block text-xs font-semibold text-slate-800 dark:text-slate-200"
            >
              {portal === "owner" ? "Email chủ cửa hàng" : "Email đăng nhập"}
            </label>
            <input
              id="signin-username"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={
                portal === "owner" ? "tenban@gmail.com" : "tenban@congty.vn"
              }
              className="h-11 w-full rounded-lg border border-slate-300 bg-white px-3.5 text-sm text-slate-900 caret-brand-500 transition placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
            />
          </div>

          <div>
            <label
              htmlFor="signin-password"
              className="mb-1.5 block text-xs font-semibold text-slate-800 dark:text-slate-200"
            >
              Mật khẩu
            </label>
            <div className="relative">
              <input
                id="signin-password"
                name="password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Nhập mật khẩu của bạn"
                className="h-11 w-full rounded-lg border border-slate-300 bg-white ps-3.5 pe-11 text-sm text-slate-900 caret-brand-500 transition placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-400"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                aria-label={showPassword ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                aria-pressed={showPassword}
                className="absolute inset-y-0 end-1 my-auto flex size-9 items-center justify-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-slate-700 focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200"
              >
                {showPassword ? (
                  <EyeIcon className="size-4.5" />
                ) : (
                  <EyeCloseIcon className="size-4.5" />
                )}
              </button>
            </div>
            <div className="mt-2 flex justify-end">
              <button
                type="button"
                onClick={openForgotView}
                className="rounded text-xs font-semibold text-brand-600 transition hover:text-brand-700 hover:underline focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none dark:text-brand-300 dark:hover:text-brand-200"
              >
                Quên mật khẩu?
              </button>
            </div>
          </div>

          <Button
            type="submit"
            className="mt-1 h-11 w-full rounded-lg text-sm font-semibold shadow-theme-xs"
            disabled={busy}
          >
            {busy
              ? "Đang xác thực…"
              : portal === "owner"
                ? "Đăng nhập Chủ cửa hàng"
                : portal === "system_admin"
                  ? "Đăng nhập Quản trị hệ thống"
                  : "Đăng nhập MartVi Insight"}
          </Button>
        </form>
      </div>
    </>
  );
}

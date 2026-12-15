import { businessText } from "@/services/business-text";
import { PageMeta } from "@/components/shared/page-meta";
import {
  SIAPageHeader,
  SIAPaginatedSection,
  SIAPanel,
  SIASection,
  SIASectionTabs,
  SIASkeletonDashboard,
} from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { EyeCloseIcon, EyeIcon } from "@/icons";
import {
  apiGet,
  apiPost,
  formatActivityActionLabel,
  peekApiCache,
} from "@/services/smartbi-api";
import { useCallback, useEffect, useState, type FormEvent } from "react";

interface AccountPayload {
  profile: {
    id: number;
    username: string;
    full_name: string;
    email: string;
    phone: string;
    department: string;
    role: string;
    role_label: string;
    is_active: boolean;
    created_at: string;
    receive_low_stock_alert: boolean;
    receive_anomaly_alert: boolean;
  };
  permissions: {
    label: string;
    granted: boolean;
  }[];
  sessions?: {
    id: string;
    current: boolean;
    device: string;
    address: string;
    created_at: string;
  }[];
  recent_activities: {
    id: number;
    action_type: string;
    target_summary: string;
    detail: string;
    created_at: string;
  }[];
}

export function SIAAccountPage() {
  const { session, refreshWorkspace } = useSmartBI();
  const initialData = peekApiCache<AccountPayload>("/api/admin/account/");
  const [data, setData] = useState<AccountPayload | null>(initialData);

  const [fullName, setFullName] = useState(
    initialData?.profile.full_name ?? "",
  );
  const [phone, setPhone] = useState(initialData?.profile.phone ?? "");
  const [department, setDepartment] = useState(
    initialData?.profile.department ?? "",
  );
  const [recvLowStock, setRecvLowStock] = useState(
    initialData?.profile.receive_low_stock_alert ?? true,
  );
  const [recvAnomaly, setRecvAnomaly] = useState(
    initialData?.profile.receive_anomaly_alert ?? true,
  );
  const [savingProfile, setSavingProfile] = useState(false);

  // Luồng Đổi Email qua OTP gửi về Email cũ (kèm chế độ Khôi phục khi mất/nhầm Email cũ)
  const [emailModalOpen, setEmailModalOpen] = useState(false);
  const [emailMode, setEmailMode] = useState<"old_email" | "recovery">(
    "old_email",
  );
  const [emailStep, setEmailStep] = useState<"request" | "confirm">("request");
  const [emailOtp, setEmailOtp] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [recoveryPassword, setRecoveryPassword] = useState("");
  const [emailBusy, setEmailBusy] = useState(false);
  const [emailSubNotice, setEmailSubNotice] = useState("");

  // Luồng Đổi Mật khẩu
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [showPwd, setShowPwd] = useState(false);
  const [savingPassword, setSavingPassword] = useState(false);

  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const syncForm = useCallback((payload: AccountPayload) => {
    setData(payload);
    setFullName(payload.profile.full_name);
    setPhone(payload.profile.phone);
    setDepartment(payload.profile.department);
    setRecvLowStock(payload.profile.receive_low_stock_alert);
    setRecvAnomaly(payload.profile.receive_anomaly_alert);
  }, []);

  const loadAccount = useCallback(() => {
    apiGet<AccountPayload>("/api/admin/account/", undefined, {
      bypassCache: true,
    })
      .then((res) => syncForm(res))
      .catch((err: unknown) => {
        setError(
          err instanceof Error
            ? err.message
            : "Không thể tải thông tin tài khoản.",
        );
      });
  }, [syncForm]);

  useEffect(() => {
    loadAccount();
  }, [loadAccount]);

  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setSavingProfile(true);
    setNotice("");
    setError("");
    try {
      const updated = await apiPost<AccountPayload & { status: string }>(
        "/api/admin/account/profile/",
        session.csrf_token,
        {
          full_name: fullName.trim(),
          phone: phone.trim(),
          department: department.trim(),
          receive_low_stock_alert: recvLowStock,
          receive_anomaly_alert: recvAnomaly,
        },
      );
      syncForm(updated);
      loadAccount();
      refreshWorkspace();
      setNotice("Đã lưu thông tin đăng ký tài khoản thành công.");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Cập nhật hồ sơ thất bại.");
    } finally {
      setSavingProfile(false);
    }
  };

  const openChangeEmailFlow = () => {
    setNotice("");
    setError("");
    setEmailSubNotice("");
    setEmailOtp("");
    setNewEmail("");
    setRecoveryPassword("");
    setEmailMode("old_email");
    setEmailStep("request");
    setEmailModalOpen(true);
  };

  const cancelChangeEmailFlow = () => {
    setEmailModalOpen(false);
    setEmailSubNotice("");
    setEmailOtp("");
    setNewEmail("");
    setRecoveryPassword("");
    setEmailMode("old_email");
    setEmailStep("request");
  };

  const handleRequestOldEmailOtp = async () => {
    if (!session?.csrf_token) return;
    setEmailBusy(true);
    setError("");
    setEmailSubNotice("");
    try {
      const res = await apiPost<{
        status: string;
        old_email: string;
        message: string;
      }>(
        "/api/admin/account/email-change/request-otp/",
        session.csrf_token,
        {},
      );
      setEmailSubNotice(businessText(res.message));
      setEmailStep("confirm");
      refreshWorkspace();
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể gửi mã xác nhận về email hiện tại.",
      );
    } finally {
      setEmailBusy(false);
    }
  };

  const handleRequestRecoveryOtp = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (!session?.csrf_token) return;
    setEmailBusy(true);
    setError("");
    setEmailSubNotice("");
    try {
      const res = await apiPost<{
        status: string;
        new_email: string;
        message: string;
      }>("/api/admin/account/email-change/recovery-otp/", session.csrf_token, {
        current_password: recoveryPassword,
        new_email: newEmail.trim(),
      });
      setNewEmail(res.new_email);
      setEmailSubNotice(businessText(res.message));
      setEmailStep("confirm");
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Không thể gửi mã xác nhận khôi phục.",
      );
    } finally {
      setEmailBusy(false);
    }
  };

  const handleConfirmEmailChange = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setEmailBusy(true);
    setError("");
    try {
      const endpoint =
        emailMode === "recovery"
          ? "/api/admin/account/email-change/recovery-confirm/"
          : "/api/admin/account/email-change/confirm/";
      const updated = await apiPost<
        AccountPayload & { status: string; message: string }
      >(endpoint, session.csrf_token, {
        otp_code: emailOtp.trim(),
        new_email: newEmail.trim(),
      });
      syncForm(updated);
      loadAccount();
      refreshWorkspace();
      cancelChangeEmailFlow();
      setNotice(updated.message || "Đã đổi sang địa chỉ email mới thành công.");
    } catch (err: unknown) {
      setError(
        err instanceof Error
          ? err.message
          : "Xác nhận đổi địa chỉ email thất bại.",
      );
    } finally {
      setEmailBusy(false);
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    if (!session?.csrf_token) return;
    setNotice("");
    if (newPassword.length < 8) {
      setError("Mật khẩu mới cần ít nhất 8 ký tự.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Xác nhận mật khẩu mới không khớp.");
      return;
    }
    setSavingPassword(true);
    setNotice("");
    setError("");
    try {
      const res = await apiPost<{ status: string; message: string }>(
        "/api/admin/account/password/",
        session.csrf_token,
        {
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmPassword,
        },
      );
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setNotice(res.message || "Đã đổi mật khẩu thành công.");
      loadAccount();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Đổi mật khẩu thất bại.");
    } finally {
      setSavingPassword(false);
    }
  };

  if (!data) {
    return <SIASkeletonDashboard />;
  }

  const { profile, permissions, recent_activities } = data;

  return (
    <>
      <PageMeta
        title="Thông tin Tài khoản | MartVi Insight"
        description="Xem và cập nhật thông tin tài khoản nội bộ đã đăng ký, đổi email qua mã xác nhận và đổi mật khẩu"
      />
      <SIAPageHeader
        title="Thông tin Tài khoản"
        subtitle="Xem chi tiết hồ sơ tài khoản đã đăng ký, nhập mã xác nhận khi đổi email và thay đổi mật khẩu bảo mật."
      />

      {notice && (
        <div
          role="status"
          className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50/80 p-3.5 text-xs font-medium text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-500/12 dark:text-emerald-200"
        >
          {notice}
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="mb-4 rounded-xl border border-rose-200 bg-rose-50/80 p-3.5 text-xs font-medium text-rose-800 dark:border-rose-500/35 dark:bg-rose-500/12 dark:text-rose-200"
        >
          {error}
        </div>
      )}

      <SIASectionTabs>
        <SIASection value="profile" label="profile">
          <div className="sia-aligned-grid grid grid-cols-1 gap-4 @4xl:grid-cols-2">
            <SIAPanel
              title="Hồ sơ tài khoản đã đăng ký"
              subtitle="Thông tin định danh tài khoản của bạn trên hệ thống MartVi Insight"
            >
              <div className="flex items-center gap-3.5 border-b border-slate-200/80 pb-4 dark:border-slate-800">
                <span className="flex size-12 shrink-0 items-center justify-center rounded-xl bg-brand-500/15 text-base font-bold text-brand-700 dark:bg-brand-500/25 dark:text-brand-200">
                  {(profile.full_name || profile.username)
                    .slice(0, 1)
                    .toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="truncate text-base font-bold text-slate-900 dark:text-white">
                      {profile.full_name}
                    </h2>
                    <Badge
                      color={profile.is_active ? "success" : "error"}
                      size="sm"
                    >
                      {profile.is_active ? "Đang hoạt động" : "Tạm khóa"}
                    </Badge>
                  </div>
                  <p className="mt-0.5 truncate text-xs text-slate-600 dark:text-slate-300">
                    <span className="font-mono font-semibold">
                      {profile.username}
                    </span>{" "}
                    · {profile.role_label}
                  </p>
                </div>
              </div>

              <dl className="mt-3 divide-y divide-slate-100 text-xs dark:divide-slate-800/80">
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Tên đăng nhập
                  </dt>
                  <dd className="font-mono font-semibold text-slate-900 dark:text-white">
                    {profile.username}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Vai trò nghiệp vụ
                  </dt>
                  <dd className="font-semibold text-slate-900 dark:text-white">
                    {profile.role_label}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Đơn vị / Phòng ban
                  </dt>
                  <dd className="text-end font-medium text-slate-900 dark:text-white">
                    {profile.department || "—"}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Email xác thực
                  </dt>
                  <dd className="truncate font-medium text-slate-900 dark:text-white">
                    {profile.email || "—"}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Số điện thoại
                  </dt>
                  <dd className="font-medium text-slate-900 tabular-nums dark:text-white">
                    {profile.phone || "—"}
                  </dd>
                </div>
                <div className="flex items-center justify-between gap-4 py-2.5">
                  <dt className="text-slate-600 dark:text-slate-400">
                    Ngày cấp tài khoản
                  </dt>
                  <dd className="font-medium text-slate-900 tabular-nums dark:text-white">
                    {profile.created_at}
                  </dd>
                </div>
              </dl>
            </SIAPanel>
            <SIAPanel
              title="Cập nhật Thông tin Đăng ký & Email Xác thực"
              subtitle="Để bảo vệ tài khoản, việc thay đổi địa chỉ email bắt buộc nhập mã xác nhận gửi về email hiện tại"
            >
              <form
                onSubmit={(e) => void handleSaveProfile(e)}
                className="space-y-4"
              >
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="acc-fullname"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Họ và tên nhân sự
                    </label>
                    <input
                      id="acc-fullname"
                      type="text"
                      required
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      placeholder="Nhập họ và tên đầy đủ"
                      className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="acc-department"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Phòng ban / Đơn vị công tác
                    </label>
                    <input
                      id="acc-department"
                      type="text"
                      value={department}
                      onChange={(e) => setDepartment(e.target.value)}
                      placeholder="Ví dụ: Chủ cửa hàng / Quản trị hệ thống"
                      className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="acc-email-readonly"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Email hiện tại (đã khóa bảo vệ)
                    </label>
                    <div className="flex gap-2">
                      <input
                        id="acc-email-readonly"
                        type="email"
                        readOnly
                        disabled
                        value={profile.email}
                        className="h-10 min-w-0 flex-1 cursor-not-allowed rounded-lg border border-slate-200 bg-slate-100/80 px-3 text-xs text-slate-600 dark:border-slate-800 dark:bg-slate-800/70 dark:text-slate-300"
                      />
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={
                          emailModalOpen
                            ? cancelChangeEmailFlow
                            : openChangeEmailFlow
                        }
                        className="h-10 shrink-0 px-3 text-xs font-semibold"
                      >
                        {emailModalOpen ? "Đóng" : "Đổi email"}
                      </Button>
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="acc-phone"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Số điện thoại liên hệ
                    </label>
                    <input
                      id="acc-phone"
                      type="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="0909 xxx xxx"
                      className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200/80 pt-4 dark:border-slate-800">
                  <div className="flex flex-wrap items-center gap-5">
                    <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={recvLowStock}
                        onChange={(e) => setRecvLowStock(e.target.checked)}
                        className="size-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                      />
                      <span>Cảnh báo sắp đứt tồn kho</span>
                    </label>
                    <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-slate-700 dark:text-slate-300">
                      <input
                        type="checkbox"
                        checked={recvAnomaly}
                        onChange={(e) => setRecvAnomaly(e.target.checked)}
                        className="size-4 rounded border-slate-300 text-brand-600 focus:ring-brand-500"
                      />
                      <span>Cảnh báo bất thường doanh số</span>
                    </label>
                  </div>

                  <Button
                    type="submit"
                    className="h-10 rounded-lg px-5 text-xs font-semibold"
                    disabled={savingProfile}
                  >
                    {savingProfile
                      ? "Đang lưu thay đổi…"
                      : "Lưu thông tin tài khoản"}
                  </Button>
                </div>
              </form>

              {emailModalOpen && (
                <div className="mt-5 rounded-xl border border-brand-200 bg-brand-50/40 p-4 dark:border-brand-500/30 dark:bg-slate-900/80">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <h4 className="text-xs font-bold text-slate-900 dark:text-white">
                        {emailMode === "old_email"
                          ? "Xác thực đổi địa chỉ Email liên kết"
                          : "Khôi phục Email mới bằng Mật khẩu đăng nhập"}
                      </h4>
                      <p className="mt-0.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                        {emailMode === "old_email" ? (
                          <>
                            Hệ thống sẽ gửi mã xác nhận 6 chữ số về email cũ{" "}
                            <strong className="font-semibold text-slate-900 dark:text-white">
                              {profile.email}
                            </strong>{" "}
                            trước khi cho phép cập nhật sang email mới.
                          </>
                        ) : (
                          "Nếu bạn mất quyền truy cập hoặc từng nhập nhầm email cũ, hãy xác minh bằng mật khẩu tài khoản và nhận mã xác nhận gửi thẳng về email mới."
                        )}
                      </p>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        setError("");
                        setEmailSubNotice("");
                        setEmailOtp("");
                        setEmailStep("request");
                        setEmailMode((m) =>
                          m === "old_email" ? "recovery" : "old_email",
                        );
                      }}
                      className="shrink-0 text-xs font-semibold text-brand-600 hover:underline dark:text-brand-300"
                    >
                      {emailMode === "old_email"
                        ? "Mất hoặc nhập nhầm email cũ?"
                        : "← Dùng mã gửi đến email cũ"}
                    </button>
                  </div>

                  {emailSubNotice && (
                    <div
                      role="status"
                      className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-500/15 dark:text-emerald-200"
                    >
                      {emailSubNotice}
                    </div>
                  )}

                  {emailMode === "old_email" && emailStep === "request" && (
                    <div className="mt-3.5 flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        disabled={emailBusy}
                        onClick={() => void handleRequestOldEmailOtp()}
                        className="h-9 px-4 text-xs font-semibold"
                      >
                        {emailBusy
                          ? "Đang gửi mã xác nhận…"
                          : "Gửi mã xác nhận về email hiện tại"}
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={cancelChangeEmailFlow}
                        className="h-9 px-3 text-xs"
                      >
                        Hủy
                      </Button>
                    </div>
                  )}

                  {emailMode === "recovery" && emailStep === "request" && (
                    <form
                      onSubmit={(e) => void handleRequestRecoveryOtp(e)}
                      className="mt-4 space-y-3.5"
                    >
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <div>
                          <label
                            htmlFor="recovery-current-pwd"
                            className="mb-1 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                          >
                            Mật khẩu đăng nhập hiện tại
                          </label>
                          <input
                            id="recovery-current-pwd"
                            type="password"
                            autoComplete="current-password"
                            required
                            value={recoveryPassword}
                            onChange={(e) =>
                              setRecoveryPassword(e.target.value)
                            }
                            placeholder="Nhập mật khẩu để chứng minh chính chủ"
                            className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                          />
                        </div>

                        <div>
                          <label
                            htmlFor="recovery-new-email"
                            className="mb-1 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                          >
                            Địa chỉ Email mới của bạn
                          </label>
                          <input
                            id="recovery-new-email"
                            type="email"
                            required
                            value={newEmail}
                            onChange={(e) => setNewEmail(e.target.value)}
                            placeholder="Nhập email đang sử dụng"
                            className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                          />
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          type="submit"
                          size="sm"
                          disabled={emailBusy}
                          className="h-9 px-4 text-xs font-semibold"
                        >
                          {emailBusy
                            ? "Đang gửi mã xác nhận…"
                            : "Gửi mã xác nhận tới Email mới"}
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={cancelChangeEmailFlow}
                          className="h-9 px-3 text-xs"
                        >
                          Hủy
                        </Button>
                      </div>
                    </form>
                  )}

                  {emailStep === "confirm" && (
                    <form
                      onSubmit={(e) => void handleConfirmEmailChange(e)}
                      className="mt-4 space-y-3.5"
                    >
                      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                        <div>
                          <div className="mb-1 flex items-center justify-between gap-2">
                            <label
                              htmlFor="change-email-otp"
                              className="block text-xs font-semibold text-slate-800 dark:text-slate-200"
                            >
                              {emailMode === "recovery"
                                ? "Mã xác nhận từ Email mới (6 số)"
                                : "Mã xác nhận từ Email cũ (6 số)"}
                            </label>
                            <button
                              type="button"
                              disabled={emailBusy}
                              onClick={() =>
                                emailMode === "recovery"
                                  ? void handleRequestRecoveryOtp()
                                  : void handleRequestOldEmailOtp()
                              }
                              className="text-[11px] font-semibold text-brand-600 hover:underline disabled:opacity-50 dark:text-brand-300"
                            >
                              Gửi lại mã
                            </button>
                          </div>
                          <input
                            id="change-email-otp"
                            type="text"
                            inputMode="numeric"
                            pattern="[0-9]{6}"
                            maxLength={6}
                            required
                            value={emailOtp}
                            onChange={(e) =>
                              setEmailOtp(
                                e.target.value.replace(/\D/g, "").slice(0, 6),
                              )
                            }
                            placeholder="Nhập 6 chữ số"
                            className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 font-mono text-sm font-semibold tracking-widest text-slate-900 placeholder:font-sans placeholder:text-xs placeholder:font-normal placeholder:tracking-normal placeholder:text-slate-500 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                          />
                        </div>

                        <div>
                          <label
                            htmlFor="change-new-email"
                            className="mb-1 block text-xs font-semibold text-slate-800 dark:text-slate-200"
                          >
                            Địa chỉ Email mới
                          </label>
                          <input
                            id="change-new-email"
                            type="email"
                            required
                            readOnly={emailMode === "recovery"}
                            value={newEmail}
                            onChange={(e) => setNewEmail(e.target.value)}
                            placeholder="Nhập email mới cần đổi sang"
                            className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-xs text-slate-900 placeholder:text-slate-500 read-only:bg-slate-100/80 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white dark:read-only:bg-slate-800/70"
                          />
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <Button
                          type="submit"
                          size="sm"
                          disabled={emailBusy}
                          className="h-9 px-4 text-xs font-semibold"
                        >
                          {emailBusy
                            ? "Đang xác nhận…"
                            : "Xác nhận đổi sang Email mới"}
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={cancelChangeEmailFlow}
                          className="h-9 px-3 text-xs"
                        >
                          Hủy
                        </Button>
                      </div>
                    </form>
                  )}
                </div>
              )}
            </SIAPanel>
          </div>
        </SIASection>
        <SIASection value="security" label="security">
          <div className="sia-aligned-grid grid grid-cols-1 gap-4 @4xl:grid-cols-2">
            <SIAPanel
              title="Đổi mật khẩu đăng nhập"
              subtitle="Cập nhật mật khẩu bảo mật cho tài khoản của bạn"
            >
              <form
                onSubmit={(e) => void handleChangePassword(e)}
                className="space-y-4"
              >
                <div>
                  <label
                    htmlFor="acc-current-pwd"
                    className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                  >
                    Mật khẩu hiện tại
                  </label>
                  <div className="relative">
                    <input
                      id="acc-current-pwd"
                      type={showPwd ? "text" : "password"}
                      autoComplete="current-password"
                      required
                      value={currentPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                      placeholder="Nhập mật khẩu đang sử dụng"
                      className="h-10 w-full rounded-lg border border-slate-300 bg-white ps-3 pe-10 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPwd((v) => !v)}
                      aria-label={showPwd ? "Ẩn mật khẩu" : "Hiện mật khẩu"}
                      className="absolute inset-y-0 end-2 my-auto flex size-7 items-center justify-center rounded text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200"
                    >
                      {showPwd ? (
                        <EyeIcon className="size-4" />
                      ) : (
                        <EyeCloseIcon className="size-4" />
                      )}
                    </button>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="acc-new-pwd"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Mật khẩu mới
                    </label>
                    <div className="relative">
                      {" "}
                      <input
                        id="acc-new-pwd"
                        type={showNew ? "text" : "password"}
                        autoComplete="new-password"
                        required

                        value={newPassword}
                        onChange={(e) => setNewPassword(e.target.value)}
                        placeholder="Tối thiểu 8 ký tự"
                        className="h-10 w-full rounded-lg border border-slate-300 bg-white pr-10 pl-3 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                      />
                      <button
                        type="button"
                        className="absolute top-1/2 right-2 -translate-y-1/2 p-1"
                        aria-label={
                          (showNew ? "Ẩn " : "Hiện ") + "mật khẩu mới"
                        }
                        onClick={() => setShowNew((v) => !v)}
                      >
                        {showNew ? (
                          <EyeCloseIcon className="size-4" />
                        ) : (
                          <EyeIcon className="size-4" />
                        )}
                      </button>
                    </div>
                  </div>
                  <div>
                    <label
                      htmlFor="acc-confirm-pwd"
                      className="mb-1 block text-xs font-semibold text-slate-700 dark:text-slate-200"
                    >
                      Xác nhận mật khẩu mới
                    </label>
                    <div className="relative">
                      {" "}
                      <input
                        id="acc-confirm-pwd"
                        type={showConfirm ? "text" : "password"}
                        autoComplete="new-password"
                        required

                        value={confirmPassword}
                        onChange={(e) => setConfirmPassword(e.target.value)}
                        placeholder="Nhập lại mật khẩu mới"
                        className="h-10 w-full rounded-lg border border-slate-300 bg-white pr-10 pl-3 text-xs text-slate-900 focus:border-brand-500 focus:ring-3 focus:ring-brand-500/15 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                      />
                      <button
                        type="button"
                        className="absolute top-1/2 right-2 -translate-y-1/2 p-1"
                        aria-label={
                          (showConfirm ? "Ẩn " : "Hiện ") + "xác nhận mật khẩu"
                        }
                        onClick={() => setShowConfirm((v) => !v)}
                      >
                        {showConfirm ? (
                          <EyeCloseIcon className="size-4" />
                        ) : (
                          <EyeIcon className="size-4" />
                        )}
                      </button>
                    </div>
                  </div>
                </div>

                <Button
                  type="submit"
                  variant="outline"
                  className="h-10 w-full rounded-lg text-xs font-semibold"
                  disabled={savingPassword}
                >
                  {savingPassword ? "Đang cập nhật…" : "Cập nhật mật khẩu"}
                </Button>
              </form>
            </SIAPanel>
            <SIAPanel title="Quyền thao tác trên hệ thống">
              <ul className="mt-2 divide-y divide-slate-100 text-xs dark:divide-slate-800/80">
                {permissions.map((perm) => (
                  <li
                    key={businessText(perm.label)}
                    className="flex items-center justify-between gap-3 py-2"
                  >
                    <span className="text-slate-700 dark:text-slate-300">
                      {businessText(perm.label)}
                    </span>
                    <Badge color={perm.granted ? "success" : "light"} size="sm">
                      {perm.granted ? "Được cấp" : "Giới hạn"}
                    </Badge>
                  </li>
                ))}
              </ul>
            </SIAPanel>
          </div>
          <SIAPanel
            title="Phiên đăng nhập"
            subtitle="Đăng xuất các thiết bị bạn không còn sử dụng."
          >
            <ul className="divide-y divide-slate-200 text-xs dark:divide-slate-700">
              {data.sessions?.map((item) => (
                <li
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-3"
                >
                  <div className="min-w-0 flex-1">
                    <strong>
                      {item.created_at} · {item.address}
                    </strong>
                    <p className="mt-1 break-all text-slate-500">
                      {item.device}
                    </p>
                  </div>
                  {item.current ? (
                    <Badge color="success" size="sm">
                      Thiết bị này
                    </Badge>
                  ) : (
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={async () => {
                        if (
                          !session?.csrf_token ||
                          !window.confirm("Đăng xuất thiết bị này?")
                        )
                          return;
                        try {
                          await apiPost(
                            "/api/admin/account/sessions/revoke/",
                            session.csrf_token,
                            { id: item.id },
                          );
                          loadAccount();
                        } catch {
                          setError(
                            "Không thể kết thúc phiên. Hãy tải lại trang.",
                          );
                        }
                      }}
                    >
                      Đăng xuất thiết bị
                    </Button>
                  )}
                </li>
              ))}
            </ul>
          </SIAPanel>
        </SIASection>
        <SIASection value="history" label="accountHistory">
          <SIAPanel
            title="Nhật ký hoạt động gần đây của tài khoản"
            subtitle="Các phiên đăng nhập, tra cứu số liệu và thao tác nghiệp vụ được ghi nhận trên hệ thống"
          >
            <SIAPaginatedSection rows={recent_activities}>
              {(pageActivities) => (
                <div className="overflow-x-auto rounded-lg border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-slate-200 text-slate-600 dark:border-slate-800">
                        <th className="px-3 py-2.5 text-start">Thời gian</th>
                        <th className="px-3 py-2.5 text-start">
                          Loại thao tác
                        </th>
                        <th className="px-3 py-2.5 text-start">
                          Chi tiết ghi nhận
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {pageActivities.length === 0 ? (
                        <tr>
                          <td
                            colSpan={3}
                            className="py-6 text-center text-slate-500 dark:text-slate-400"
                          >
                            Chưa có hoạt động nào được ghi nhận cho tài khoản
                            này.
                          </td>
                        </tr>
                      ) : (
                        pageActivities.map((act) => (
                          <tr key={act.id}>
                            <td className="px-3 py-2.5 font-medium whitespace-nowrap tabular-nums">
                              {act.created_at}
                            </td>
                            <td className="px-3 py-2.5 font-semibold whitespace-nowrap">
                              {formatActivityActionLabel(act.action_type)}
                            </td>
                            <td className="px-3 py-2.5 leading-relaxed">
                              {businessText(
                                act.detail || act.target_summary || "—",
                              )}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              )}
            </SIAPaginatedSection>
          </SIAPanel>
        </SIASection>
      </SIASectionTabs>
    </>
  );
}

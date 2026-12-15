import React, { useEffect, useMemo, useState } from "react";
import {
  Plus,
  Lock,
  Unlock,
  Search,
  X,
  Pencil,
  Trash2,
  Eye,
  EyeOff,
  ShoppingCart,
  Receipt,
  Users,
  ShieldCheck,
  KeyRound,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { User } from "../types";
import { formatDateTime } from "../utils/format";
import { useLiveSync } from "../utils/useLiveSync";
import { Modal } from "../components/Modal";
import { useToast } from "../components/Toast";

type StaffPermKey = "pos" | "invoices" | "customers" | "refunds";

const SALES_PERMISSIONS: Array<{
  key: StaffPermKey;
  label: string;
  desc: string;
  icon: React.ComponentType<{ className?: string }>;
  badgeClass: string;
}> = [
  {
    key: "pos",
    label: "Bán hàng (POS)",
    desc: "Tra cứu và thêm khách, lập đơn, thu tiền và xem hóa đơn do mình lập",
    icon: ShoppingCart,
    badgeClass: "bg-teal-50 text-teal-800 border-teal-200",
  },
  {
    key: "invoices",
    label: "Hóa đơn & Trả hàng",
    desc: "Xem hóa đơn của cửa hàng, in lại và lập phiếu trả hàng",
    icon: Receipt,
    badgeClass: "bg-sky-50 text-sky-800 border-sky-200",
  },
  {
    key: "refunds",
    label: "Xác nhận hoàn tiền",
    desc: "Chọn Hóa đơn & Trả hàng trước. Bỏ quyền đó sẽ thu hồi cả quyền hoàn tiền.",
    icon: Receipt,
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
  },
  {
    key: "customers",
    label: "Khách hàng",
    desc: "Tra cứu, thêm khách hàng mới, tích điểm và thu công nợ khách lẻ",
    icon: Users,
    badgeClass: "bg-amber-50 text-amber-800 border-amber-200",
  },
];

const DEFAULT_PERMS: StaffPermKey[] = [];
type AccessState = { permissions: StaffPermKey[]; active: boolean } | null;
type AccessEvent = {
  id: number; username: string; actor: string; action: "CREATE" | "UPDATE" | "PASSWORD" | "DELETE";
  before: AccessState; after: AccessState; created_at: string;
};
function describeAccess(state: AccessState) {
  if (!state) return "Không có tài khoản";
  const names = SALES_PERMISSIONS.filter(p => state.permissions.includes(p.key)).map(p => p.label);
  return (state.active ? "" : "Đã khóa · ") + (names.join(", ") || "Chưa cấp quyền");
}

export function StaffPage() {
  const { showToast } = useToast();

  const [history, setHistory] = useState<AccessEvent[]>([]);
  const [staff, setStaff] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");

  // Create modal
  const [createOpen, setCreateOpen] = useState(false);
  const [showCreatePass, setShowCreatePass] = useState(false);
  const [saving, setSaving] = useState(false);
  const [createForm, setCreateForm] = useState({
    username: "",
    full_name: "",
    password: "",
    phone: "",
    email: "",
    permissions: [...DEFAULT_PERMS] as StaffPermKey[],
  });

  // Edit modal
  const [editTarget, setEditTarget] = useState<User | null>(null);
  const [showEditPass, setShowEditPass] = useState(false);
  const [editForm, setEditForm] = useState({
    full_name: "",
    phone: "",
    email: "",
    password: "",
    permissions: [...DEFAULT_PERMS] as StaffPermKey[],
  });

  const load = async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await apiRequest<User[]>("/api/staff");
      setStaff(data);
      setHistory(await apiRequest<AccessEvent[]>("/api/staff/access-history"));
    } catch (err) {
      if (!silent) {
        showToast(err instanceof Error ? err.message : "Không thể tải danh sách nhân viên", "error");
      }
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    void load(false);
  }, []);

  useLiveSync(() => load(true), 10000);

  const filteredStaff = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return staff;
    return staff.filter(
      (u) =>
        u.username.toLowerCase().includes(q) ||
        u.full_name.toLowerCase().includes(q) ||
        (u.email || "").toLowerCase().includes(q) ||
        (u.phone || "").toLowerCase().includes(q)
    );
  }, [staff, search]);

  const togglePermInList = (list: StaffPermKey[], key: StaffPermKey): StaffPermKey[] => {
    if (key === "invoices" && list.includes(key)) {
      return list.filter(p => p !== "invoices" && p !== "refunds");
    }
    if (list.includes(key)) return list.filter(p => p !== key);
    return [...list, key];
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!createForm.permissions.length) return showToast("Chọn quyền trước khi cấp tài khoản", "error");
    setSaving(true);
    try {
      await apiRequest("/api/staff", {
        method: "POST",
        body: JSON.stringify({
          username: createForm.username.trim(),
          full_name: createForm.full_name.trim(),
          password: createForm.password,
          phone: createForm.phone.trim() || null,
          email: createForm.email.trim() || null,
          role: "CASHIER",
          permissions: createForm.permissions,
        }),
      });
      showToast(`Đã cấp tài khoản nhân viên "${createForm.username.trim()}"`);
      setCreateOpen(false);
      setCreateForm({
        username: "",
        full_name: "",
        password: "",
        phone: "",
        email: "",
        permissions: [...DEFAULT_PERMS],
      });
      setShowCreatePass(false);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi tạo tài khoản nhân viên", "error");
    } finally {
      setSaving(false);
    }
  };

  const openEditModal = (u: User) => {
    const currentPerms = (u.permissions || DEFAULT_PERMS).filter((p): p is StaffPermKey =>
      ["pos", "invoices", "customers", "refunds"].includes(p)
    );
    setEditTarget(u);
    setShowEditPass(false);
    setEditForm({
      full_name: u.full_name,
      phone: u.phone || "",
      email: u.email || "",
      password: "",
      permissions: currentPerms,
    });
  };

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editTarget) return;
    if (!editForm.permissions.length && editTarget.permissions?.length &&
        !window.confirm("Thu hồi toàn bộ quyền của " + editTarget.username + "?")) return;
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        full_name: editForm.full_name.trim(),
        phone: editForm.phone.trim() || null,
        email: editForm.email.trim() || null,
        permissions: editForm.permissions,
        expected_permissions: editTarget.permissions ?? [],
      };
      if (editForm.password.trim()) {
        payload.password = editForm.password.trim();
      }
      await apiRequest(`/api/staff/${editTarget.id}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast(`Đã cập nhật phân quyền cho ${editTarget.username}`);
      setEditTarget(null);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi cập nhật nhân viên", "error");
    } finally {
      setSaving(false);
    }
  };

  const toggleActive = async (u: User) => {
    try {
      await apiRequest(`/api/staff/${u.id}`, {
        method: "PUT",
        body: JSON.stringify({ is_active: !u.is_active }),
      });
      showToast(u.is_active ? `Đã khóa tài khoản ${u.username}` : `Đã mở khóa ${u.username}`);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Không thể cập nhật trạng thái", "error");
    }
  };

  const handleDelete = async (u: User) => {
    if (!window.confirm(`Xóa vĩnh viễn tài khoản nhân viên "${u.full_name}" (${u.username})?`)) {
      return;
    }
    try {
      await apiRequest(`/api/staff/${u.id}`, { method: "DELETE" });
      showToast(`Đã xóa nhân viên ${u.username}`);
      load();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Không thể xóa nhân viên", "error");
    }
  };

  const renderPermissionCheckboxes = (
    selected: StaffPermKey[],
    onToggle: (key: StaffPermKey) => void
  ) => (
    <div className="space-y-2">
      {SALES_PERMISSIONS.map((perm) => {
        const Icon = perm.icon;
        const checked = selected.includes(perm.key);
        return (
          <label
            key={perm.key}
            className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition ${
              checked
                ? "border-teal-600 bg-teal-50/60"
                : "border-slate-200 bg-white hover:bg-slate-50"
            }`}
          >
            <input
              type="checkbox"
              checked={checked}
              disabled={perm.key === "refunds" && !selected.includes("invoices")}
              onChange={() => onToggle(perm.key)}
              className="mt-1 h-4 w-4 rounded border-slate-300 text-teal-700 focus:ring-teal-600"
            />
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                <Icon className="w-4 h-4 text-teal-700 shrink-0" />
                <span>{perm.label}</span>
              </div>
              <p className="text-xs text-slate-500 mt-0.5 leading-relaxed">{perm.desc}</p>
            </div>
          </label>
        );
      })}
    </div>
  );

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Nhân viên &amp; Phân quyền bán hàng</h1>
          <p className="text-sm text-slate-500">
            Cấp tài khoản, mật khẩu và giới hạn chức năng con phục vụ bán hàng tại quầy cho nhân viên cửa hàng
          </p>
        </div>
        <button
          onClick={() => setCreateOpen(true)}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold shadow-sm transition"
        >
          <Plus className="w-4 h-4" />
          Cấp tài khoản nhân viên
        </button>
      </div>

      {/* Scope explanation card */}
      <div className="bg-teal-50/70 border border-teal-200/80 rounded-2xl px-4 py-3.5 flex items-start gap-3">
        <ShieldCheck className="w-5 h-5 text-teal-700 shrink-0 mt-0.5" />
        <div className="text-xs text-teal-950 leading-relaxed space-y-1">
          <p className="font-semibold">Phạm vi sử dụng của tài khoản Nhân viên</p>
          <p className="text-teal-900/90">
            Nhân viên đăng nhập tại mục <strong>Nhân viên</strong> trên trang Đăng nhập bằng tên đăng nhập và mật khẩu bạn cấp.
            Tài khoản nhân viên <strong>chỉ được truy cập các chức năng con để bán hàng</strong> được bật quyền bên dưới — hoàn toàn ẩn Tổng quan doanh thu, giá vốn, Hàng hóa, Kho hàng, Nhà cung cấp và Báo cáo tài chính.
          </p>
        </div>
      </div>

      <details className="bg-white border border-slate-200 rounded-xl p-4 text-sm">
        <summary className="cursor-pointer font-semibold">Lịch sử phân quyền · 100 thay đổi gần nhất</summary>
        <div className="max-h-80 overflow-auto divide-y mt-3">
          {!history.length && <p>Chưa có thay đổi được ghi nhận.</p>}
          {history.map(event => <article key={event.id} className="py-3 space-y-1">
            <strong>{event.username} · {{CREATE:"Tạo tài khoản", UPDATE:"Cập nhật quyền hoặc trạng thái", PASSWORD:"Đổi mật khẩu", DELETE:"Xóa tài khoản"}[event.action]}</strong>
            <p className="text-xs text-slate-500">{formatDateTime(event.created_at)} · {event.actor}</p>
            <p>{describeAccess(event.before)} → {describeAccess(event.after)}</p>
          </article>)}
        </div>
      </details>
      {/* Search bar */}
      <div className="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs">
        <div className="relative max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Tìm theo tên đăng nhập, họ tên, SĐT hoặc email..."
            className="w-full pl-10 pr-9 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
          />
          {search && (
            <button
              type="button"
              onClick={() => setSearch("")}
              aria-label="Xóa tìm kiếm"
              className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-600"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>
      </div>

      {/* Staff list table */}
      <div className="bg-white rounded-2xl border border-slate-200 overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="bg-slate-50 border-b border-slate-200 text-xs text-slate-500">
                <th className="text-left px-4 py-3 font-semibold">Tài khoản đăng nhập</th>
                <th className="text-left px-4 py-3 font-semibold">Họ tên &amp; Liên hệ</th>
                <th className="text-left px-4 py-3 font-semibold">Quyền bán hàng được cấp</th>
                <th className="text-center px-4 py-3 font-semibold">Trạng thái</th>
                <th className="text-left px-4 py-3 font-semibold">Ngày cấp</th>
                <th className="text-right px-4 py-3 font-semibold">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {loading ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-400">
                    Đang tải danh sách nhân viên...
                  </td>
                </tr>
              ) : filteredStaff.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-sm text-slate-500">
                    {staff.length === 0
                      ? "Cửa hàng chưa có tài khoản nhân viên nào. Nhấn \"Cấp tài khoản nhân viên\" để tạo mới."
                      : "Không tìm thấy nhân viên phù hợp với từ khóa tìm kiếm."}
                  </td>
                </tr>
              ) : (
                filteredStaff.map((u) => {
                  const perms = u.permissions || [];
                  return (
                    <tr key={u.id} className="hover:bg-slate-50">
                      <td className="px-4 py-3">
                        <div className="font-semibold text-slate-900" data-no-i18n="true">
                          {u.username}
                        </div>
                        <div className="text-[11px] text-slate-400">Nhân viên bán hàng</div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-800" data-no-i18n="true">
                          {u.full_name}
                        </div>
                        <div className="text-xs text-slate-500 space-y-0.5">
                          {u.phone && <div>{u.phone}</div>}
                          {u.email && <div className="truncate max-w-[200px]">{u.email}</div>}
                          {!u.phone && !u.email && <div>—</div>}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1.5">
                          {!perms.length && <span className="text-amber-800 text-xs">Chưa cấp quyền</span>}
                          {SALES_PERMISSIONS.filter((p) => perms.includes(p.key)).map((p) => {
                            const Icon = p.icon;
                            return (
                              <span
                                key={p.key}
                                className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-medium border ${p.badgeClass}`}
                              >
                                <Icon className="w-3 h-3" />
                                {p.label}
                              </span>
                            );
                          })}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-center whitespace-nowrap">
                        <span
                          className={`inline-flex whitespace-nowrap px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                            u.is_active
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-rose-50 text-rose-700"
                          }`}
                        >
                          {u.is_active ? "Hoạt động" : "Đã khóa"}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                        {formatDateTime(u.created_at)}
                      </td>
                      <td className="px-4 py-3 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-1.5">
                          <button
                            type="button"
                            onClick={() => openEditModal(u)}
                            className="inline-flex items-center gap-1 whitespace-nowrap px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-teal-50 text-slate-700 hover:text-teal-800 text-xs font-semibold transition"
                            title="Sửa quyền hoặc đổi mật khẩu"
                          >
                            <Pencil className="w-3.5 h-3.5 shrink-0" />
                            Sửa quyền
                          </button>
                          <button
                            type="button"
                            onClick={() => toggleActive(u)}
                            className={`inline-flex items-center gap-1 whitespace-nowrap px-2.5 py-1.5 rounded-lg text-xs font-semibold transition ${
                              u.is_active
                                ? "bg-amber-50 text-amber-800 hover:bg-amber-100"
                                : "bg-emerald-50 text-emerald-700 hover:bg-emerald-100"
                            }`}
                          >
                            {u.is_active ? (
                              <Lock className="w-3.5 h-3.5" />
                            ) : (
                              <Unlock className="w-3.5 h-3.5" />
                            )}
                            {u.is_active ? "Khóa" : "Mở"}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDelete(u)}
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 transition"
                            title="Xóa tài khoản nhân viên"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Create Staff Modal */}
      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="Cấp tài khoản nhân viên bán hàng"
        size="md"
      >
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Tên đăng nhập *
              </label>
              <input
                required
                minLength={3}
                value={createForm.username}
                onChange={(e) => setCreateForm({ ...createForm, username: e.target.value })}
                placeholder="VD: thungan01"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Mật khẩu cấp cho nhân viên *
              </label>
              <div className="relative">
                <input
                  type={showCreatePass ? "text" : "password"}
                  required
                  minLength={6}
                  value={createForm.password}
                  onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })}
                  placeholder="Tối thiểu 6 ký tự"
                  className="w-full pl-3 pr-9 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                />
                <button
                  type="button"
                  onClick={() => setShowCreatePass((v) => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-700"
                >
                  {showCreatePass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Họ và tên nhân viên *
              </label>
              <input
                required
                value={createForm.full_name}
                onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })}
                placeholder="VD: Nguyễn Văn A"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Số điện thoại
              </label>
              <input
                value={createForm.phone}
                onChange={(e) => setCreateForm({ ...createForm, phone: e.target.value })}
                placeholder="09xx xxx xxx"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email (tuỳ chọn)
              </label>
              <input
                type="email"
                value={createForm.email}
                onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
                placeholder="nhanvien@gmail.com"
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-2">
              Phân quyền chức năng con bán hàng *
            </label>
            {renderPermissionCheckboxes(createForm.permissions, (key) =>
              setCreateForm((prev) => ({
                ...prev,
                permissions: togglePermInList(prev.permissions, key),
              }))
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setCreateOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white text-sm font-semibold"
            >
              {saving ? "Đang tạo..." : "Tạo tài khoản nhân viên"}
            </button>
          </div>
        </form>
      </Modal>

      {/* Edit Staff & Permissions Modal */}
      <Modal
        open={Boolean(editTarget)}
        onClose={() => setEditTarget(null)}
        title={editTarget ? `Phân quyền & Mật khẩu · ${editTarget.username}` : ""}
        size="md"
      >
        <form onSubmit={handleSaveEdit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Họ và tên *
              </label>
              <input
                required
                value={editForm.full_name}
                onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Số điện thoại
              </label>
              <input
                value={editForm.phone}
                onChange={(e) => setEditForm({ ...editForm, phone: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Email (tuỳ chọn)
              </label>
              <input
                type="email"
                value={editForm.email}
                onChange={(e) => setEditForm({ ...editForm, email: e.target.value })}
                className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 mb-1">
                <KeyRound className="w-3.5 h-3.5 text-teal-700" />
                <span>Đặt lại mật khẩu mới (để trống nếu giữ nguyên)</span>
              </label>
              <div className="relative">
                <input
                  type={showEditPass ? "text" : "password"}
                  minLength={6}
                  value={editForm.password}
                  onChange={(e) => setEditForm({ ...editForm, password: e.target.value })}
                  placeholder="Nhập mật khẩu mới nếu muốn cấp lại..."
                  className="w-full pl-3 pr-9 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20"
                />
                <button
                  type="button"
                  onClick={() => setShowEditPass((v) => !v)}
                  className="absolute right-2 top-1/2 -translate-y-1/2 p-1 text-slate-400 hover:text-slate-700"
                >
                  {showEditPass ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-2">
              Quyền bán hàng được cấp
            </label>
            {renderPermissionCheckboxes(editForm.permissions, (key) =>
              setEditForm((prev) => ({
                ...prev,
                permissions: togglePermInList(prev.permissions, key),
              }))
            )}
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setEditTarget(null)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-60 text-white text-sm font-semibold"
            >
              {saving ? "Đang lưu..." : "Lưu thay đổi"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}

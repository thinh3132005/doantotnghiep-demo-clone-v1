import React, { useEffect, useRef, useState } from "react";
import {
  CalendarDays,
  LayoutDashboard,
  ShoppingCart,
  Package,
  Warehouse,
  Receipt,
  Users,
  UserCog,
  BarChart3,
  LogOut,
  Menu,
  X,
  Store,
  ChevronUp,
  ChevronDown,
  Globe,
  Check,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useI18n } from "../i18n/I18nContext";
import { APP_VERSION } from "../version";
import { ROLE_LABELS, isStaffUser } from "../utils/format";

export type PageKey =
  | "dashboard"
  | "pos"
  | "products"
  | "inventory"
  | "invoices"
  | "partners"
  | "reports"
  | "shifts"
  | "staff";

export const PAGE_PATHS: Record<PageKey, string> = {
  dashboard: "/details",
  pos: "/pos",
  products: "/products",
  inventory: "/inventory",
  invoices: "/invoices",
  partners: "/partners",
  reports: "/reports",
  staff: "/staff",
  shifts: "/shifts",
};

export function getAllowedPages(user: { role?: string; parent_owner_id?: number | null; permissions?: string[] } | null | undefined): PageKey[] {
  if (!user) return [];
  if (!isStaffUser(user)) {
    return ["dashboard", "pos", "products", "inventory", "invoices", "partners", "reports", "staff", "shifts"];
  }
  const perms = new Set(user.permissions ?? []);
  const pages: PageKey[] = [];
  if (perms.has("pos")) pages.push("pos");
  if (perms.has("invoices")) pages.push("invoices");
  if (perms.has("customers")) pages.push("partners");
  if (pages.length && user.parent_owner_id) pages.push("shifts");
  return pages;
}

interface LayoutProps {
  activePage: PageKey;
  onNavigate: (page: PageKey) => void;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{
  key: PageKey;
  label: string;
  staffLabel?: string;
  group: "sales" | "inventory" | "admin";
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { key: "dashboard", label: "Tổng quan", group: "sales", icon: LayoutDashboard },
  { key: "pos", label: "Bán hàng (POS)", group: "sales", icon: ShoppingCart },
  { key: "invoices", label: "Hóa đơn & Trả hàng", group: "sales", icon: Receipt },
  { key: "products", label: "Hàng hóa", group: "inventory", icon: Package },
  { key: "inventory", label: "Kho hàng", group: "inventory", icon: Warehouse },
  { key: "partners", label: "Khách hàng & NCC", staffLabel: "Khách hàng", group: "inventory", icon: Users },
  { key: "reports", label: "Báo cáo", group: "admin", icon: BarChart3 },
  { key: "shifts", label: "Ca bán hàng", staffLabel: "Ca làm của tôi", group: "admin", icon: CalendarDays },
  { key: "staff", label: "Nhân viên", group: "admin", icon: UserCog },
];

const NAV_GROUPS: Array<{ id: "sales" | "inventory" | "admin"; label: string }> = [
  { id: "sales", label: "Bán hàng & Kinh doanh" },
  { id: "inventory", label: "Kho & Đối tác" },
  { id: "admin", label: "Báo cáo & Nhân sự" },
];

interface AccountMenuProps {
  variant: "sidebar" | "topbar";
  fullName: string;
  roleLabel: string;
  onLogout: () => void;
}

function AccountMenu({ variant, fullName, roleLabel, onLogout }: AccountMenuProps) {
  const { locale, setLocale } = useI18n();
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [open]);

  const isSidebar = variant === "sidebar";

  return (
    <div ref={containerRef} className="relative">
      {isSidebar ? (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          title="Tùy chọn tài khoản"
          className={`w-full flex items-center justify-between gap-2 px-3 py-2 rounded-xl text-left transition ${
            open
              ? "bg-slate-800 ring-1 ring-slate-700"
              : "bg-slate-800/70 hover:bg-slate-800"
          }`}
        >
          <div className="min-w-0">
            <p className="text-xs font-semibold text-white truncate" data-no-i18n="true">
              {fullName}
            </p>
            <p className="text-[11px] text-slate-400 truncate">{roleLabel}</p>
          </div>
          <span className="p-1.5 rounded-lg text-slate-400 group-hover:text-white transition shrink-0">
            <ChevronUp
              className={`w-4 h-4 transition-transform duration-150 ${
                open ? "rotate-180 text-white" : ""
              }`}
            />
          </span>
        </button>
      ) : (
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          title="Tùy chọn tài khoản"
          className={`flex items-center gap-2.5 px-2.5 py-1.5 rounded-xl transition ${
            open ? "bg-teal-900/80" : "hover:bg-teal-700/70"
          }`}
        >
          <div className="text-right hidden sm:block">
            <p className="text-xs font-semibold leading-tight" data-no-i18n="true">
              {fullName}
            </p>
            <p className="text-[11px] text-teal-200">{roleLabel}</p>
          </div>
          <ChevronDown
            className={`w-4 h-4 text-teal-100 transition-transform duration-150 ${
              open ? "rotate-180" : ""
            }`}
          />
        </button>
      )}

      {open && (
        <div
          className={`absolute z-50 rounded-xl shadow-xl border overflow-hidden ${
            isSidebar
              ? "bottom-full left-0 right-0 mb-2 bg-slate-800 border-slate-700 text-slate-200"
              : "top-full right-0 mt-2 w-56 bg-white border-slate-200 text-slate-800"
          }`}
        >
          {/* Language Section */}
          <div className="p-1.5">
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1.5 text-[11px] font-semibold uppercase tracking-wider ${
                isSidebar ? "text-slate-400" : "text-slate-400"
              }`}
            >
              <Globe className="w-3.5 h-3.5" />
              <span>Ngôn ngữ</span>
            </div>
            <div className="space-y-0.5">
              <button
                type="button"
                onClick={() => {
                  setLocale("vi");
                  setOpen(false);
                }}
                className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-xs font-medium transition ${
                  locale === "vi"
                    ? isSidebar
                      ? "bg-teal-600/20 text-teal-300"
                      : "bg-teal-50 text-teal-700"
                    : isSidebar
                      ? "text-slate-200 hover:bg-slate-700/80"
                      : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <span className="flex items-center gap-2" data-no-i18n="true">
                  <span
                    className={`inline-flex items-center justify-center w-6 h-5 rounded text-[10px] font-bold ${
                      locale === "vi"
                        ? "bg-teal-600 text-white"
                        : isSidebar
                          ? "bg-slate-700 text-slate-300"
                          : "bg-slate-200 text-slate-600"
                    }`}
                  >
                    VI
                  </span>
                  <span>Tiếng Việt</span>
                </span>
                {locale === "vi" && <Check className="w-3.5 h-3.5 shrink-0" />}
              </button>

              <button
                type="button"
                onClick={() => {
                  setLocale("en");
                  setOpen(false);
                }}
                className={`w-full flex items-center justify-between px-2.5 py-2 rounded-lg text-xs font-medium transition ${
                  locale === "en"
                    ? isSidebar
                      ? "bg-teal-600/20 text-teal-300"
                      : "bg-teal-50 text-teal-700"
                    : isSidebar
                      ? "text-slate-200 hover:bg-slate-700/80"
                      : "text-slate-700 hover:bg-slate-100"
                }`}
              >
                <span className="flex items-center gap-2" data-no-i18n="true">
                  <span
                    className={`inline-flex items-center justify-center w-6 h-5 rounded text-[10px] font-bold ${
                      locale === "en"
                        ? "bg-teal-600 text-white"
                        : isSidebar
                          ? "bg-slate-700 text-slate-300"
                          : "bg-slate-200 text-slate-600"
                    }`}
                  >
                    EN
                  </span>
                  <span>English</span>
                </span>
                {locale === "en" && <Check className="w-3.5 h-3.5 shrink-0" />}
              </button>
            </div>
          </div>

          {/* Divider + Logout */}
          <div
            className={`p-1.5 border-t space-y-0.5 ${
              isSidebar ? "border-slate-700/80" : "border-slate-100"
            }`}
          >
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                onLogout();
              }}
              className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg text-xs font-medium transition ${
                isSidebar
                  ? "text-rose-300 hover:bg-rose-500/15 hover:text-rose-200"
                  : "text-rose-600 hover:bg-rose-50"
              }`}
            >
              <LogOut className="w-4 h-4 shrink-0" />
              <span>Đăng xuất</span>
            </button>
            <div
              className={`px-2.5 pt-1.5 pb-0.5 text-[10px] font-mono ${
                isSidebar ? "text-slate-500" : "text-slate-400"
              }`}
              data-no-i18n="true"
            >
              RetailPro POS · v{APP_VERSION}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export function Layout({ activePage, onNavigate, children }: LayoutProps) {
  const { user, storeInfo, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  const staffMode = isStaffUser(user);
  const allowedPages = getAllowedPages(user);
  const allowedSet = new Set(allowedPages);
  const visibleNav = NAV_ITEMS.filter((item) => allowedSet.has(item.key)).map((item) => ({
    ...item,
    label: staffMode && item.staffLabel ? item.staffLabel : item.label,
  }));
  const fullName = user?.full_name || "";
  const roleLabel = staffMode ? "Nhân viên bán hàng" : user ? ROLE_LABELS[user.role] || "Chủ cửa hàng" : "";
  const nonPosFallback: PageKey | null = staffMode
    ? allowedPages.find((p) => p !== "pos") ?? null
    : "dashboard";
  const nonPosNavItem = nonPosFallback ? visibleNav.find((n) => n.key === nonPosFallback) : null;

  // Full-screen mode for POS with slim topbar
  if (activePage === "pos") {
    return (
      <div className="pos-shell h-screen flex flex-col bg-slate-100 overflow-hidden">
        <header className="h-14 bg-teal-800 text-white px-4 flex items-center justify-between shrink-0 shadow-sm">
          <div className="flex items-center gap-3">
            {nonPosFallback && (
              <>
                <a
                  href={PAGE_PATHS[nonPosFallback]}
                  onClick={(e) => {
                    if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
                      e.preventDefault();
                      onNavigate(nonPosFallback);
                    }
                  }}
                  className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-teal-900/60 hover:bg-teal-900 text-xs font-medium transition"
                >
                  <LayoutDashboard className="w-4 h-4" />
                  <span className="hidden sm:inline">{staffMode ? nonPosNavItem?.label || "Mục bán hàng" : "Về trang quản lý"}</span><span className="sm:hidden">Menu</span>
                </a>
                <div className="h-5 w-px bg-teal-600" />
              </>
            )}
            <div className="flex items-center gap-2">
              <Store className="w-5 h-5 text-teal-200" />
              <span className="font-semibold text-sm tracking-tight" data-no-i18n="true">
                {storeInfo.store_name}
              </span>
              <span className="hidden md:inline text-xs text-teal-200">· Quầy POS</span>
            </div>
          </div>
          <AccountMenu
            variant="topbar"
            fullName={fullName}
            roleLabel={roleLabel}
            onLogout={logout}
          />
        </header>
        <main className="flex-1 min-h-0 overflow-hidden">{children}</main>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex bg-slate-50">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:flex lg:flex-col sticky top-0 h-screen w-64 bg-slate-900 text-slate-200 shrink-0">
        <div className="min-h-16 px-4 py-3 flex items-center gap-3 border-b border-slate-800">
          <div className="w-9 h-9 rounded-xl bg-teal-600 flex items-center justify-center text-white shadow-sm shrink-0">
            <Store className="w-5 h-5" />
          </div>
          <div className="min-w-0">
            <h1
              className="font-bold text-white text-[13px] leading-snug tracking-tight line-clamp-2"
              title={storeInfo.store_name}
              data-no-i18n="true"
            >
              {storeInfo.store_name}
            </h1>
            <p className="text-[11px] text-slate-400 truncate mt-0.5">Quản lý bán hàng & kho</p>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-4 overflow-y-auto" aria-label="Điều hướng chính">
          {NAV_GROUPS.map((grp) => {
            const grpItems = visibleNav.filter((it) => it.group === grp.id);
            if (grpItems.length === 0) return null;
            return (
              <div key={grp.id} className="space-y-1">
                <p className="px-3 pb-1 text-[10.5px] font-semibold uppercase tracking-wider text-slate-500">
                  {grp.label}
                </p>
                {grpItems.map((item) => {
                  const Icon = item.icon;
                  const active = activePage === item.key;
                  return (
                    <a
                      key={item.key}
                      href={PAGE_PATHS[item.key]}
                      aria-current={active ? "page" : undefined}
                      onClick={(e) => {
                        if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
                          e.preventDefault();
                          onNavigate(item.key);
                        }
                      }}
                      className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium ${
                        active
                          ? "bg-teal-600 text-white shadow-sm"
                          : "text-slate-300 hover:bg-slate-800 hover:text-white transition-colors"
                      }`}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.label}</span>
                    </a>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="p-3 border-t border-slate-800">
          <AccountMenu
            variant="sidebar"
            fullName={fullName}
            roleLabel={roleLabel}
            onLogout={logout}
          />
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="fixed inset-0 bg-slate-900/50" onClick={() => setMobileOpen(false)} />
          <aside className="relative w-64 bg-slate-900 text-slate-200 flex flex-col z-10">
            <div className="h-16 px-4 flex items-center justify-between border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-teal-600 flex items-center justify-center text-white">
                  <Store className="w-4 h-4" />
                </div>
                <span className="font-bold text-white truncate max-w-[160px]" data-no-i18n="true">
                  {storeInfo.store_name}
                </span>
              </div>
              <button onClick={() => setMobileOpen(false)} className="p-1.5 text-slate-400">
                <X className="w-5 h-5" />
              </button>
            </div>
            <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
              {visibleNav.map((item) => {
                const Icon = item.icon;
                const active = activePage === item.key;
                return (
                  <a
                    key={item.key}
                    href={PAGE_PATHS[item.key]}
                    onClick={(e) => {
                      if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
                        e.preventDefault();
                        onNavigate(item.key);
                        setMobileOpen(false);
                      }
                    }}
                    className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium ${
                      active ? "bg-teal-600 text-white" : "text-slate-300 hover:bg-slate-800"
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    <span>{item.label}</span>
                  </a>
                );
              })}
            </nav>
            <div className="p-3 border-t border-slate-800">
              <AccountMenu
                variant="sidebar"
                fullName={fullName}
                roleLabel={roleLabel}
                onLogout={logout}
              />
            </div>
          </aside>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-slate-200 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              aria-label="Mở điều hướng" onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                {visibleNav.find((n) => n.key === activePage)?.label}
              </h2>
              <p className="text-xs text-slate-500 hidden sm:block" data-no-i18n="true">
                {storeInfo.store_name}
              </p>
            </div>
          </div>

          {allowedSet.has("pos") && (
            <a
              href={PAGE_PATHS.pos}
              onClick={(e) => {
                if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
                  e.preventDefault();
                  onNavigate("pos");
                }
              }}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold shadow-sm transition"
            >
              <ShoppingCart className="w-4 h-4" />
              <span><span className="hidden sm:inline">Mở quầy </span>POS</span>
            </a>
          )}
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}

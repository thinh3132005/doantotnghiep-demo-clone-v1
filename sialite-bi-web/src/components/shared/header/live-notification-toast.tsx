import { useSmartBI } from "@/contexts";
import { AlertIcon, BoxIcon, CartIcon, CheckIcon, XIcon } from "@/icons";
import type { QuickNotificationItem } from "@/services/smartbi-api";
import { cn } from "@/utils";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

function getClockHm(item: QuickNotificationItem): string {
  if (item.time_hm) return item.time_hm;
  if (item.created_at_iso) {
    const dt = new Date(item.created_at_iso);
    if (!Number.isNaN(dt.getTime())) {
      return dt.toLocaleTimeString("vi-VN", {
        hour: "2-digit",
        minute: "2-digit",
        hour12: false,
      });
    }
  }
  return (item.created_at || "").slice(0, 5);
}

function getCategoryName(alertType: string): string {
  if (alertType === "ORDER") return "Đơn đặt hàng mới";
  if (alertType === "SHIPMENT") return "Thông báo gửi hàng & kho";
  return "Thông báo vận hành mới";
}

function ThreeDotsMiniIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="currentColor"
      aria-hidden="true"
      className="size-4"
    >
      <circle cx="4.5" cy="10" r="1.65" />
      <circle cx="10" cy="10" r="1.65" />
      <circle cx="15.5" cy="10" r="1.65" />
    </svg>
  );
}

function BugMiniIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className="size-4 shrink-0"
    >
      <rect x="6.2" y="6.5" width="7.6" height="9.5" rx="3.8" />
      <path d="M8 6.5V5.6a2 2 0 1 1 4 0v.9" />
      <path d="M3.5 9.2h2.7M13.8 9.2h2.7M3.2 12.2h3M13.8 12.2h3M4.2 6.4l2.2 1.4M15.8 6.4l-2.2 1.4M4.2 15.6l2.2-1.4M15.8 15.6l-2.2-1.4" />
    </svg>
  );
}

function ToastCard({
  item,
  onDismiss,
  onOpen,
  onToggleRead,
  onReportIssue,
}: {
  item: QuickNotificationItem;
  onDismiss: (id: number) => void;
  onOpen: (item: QuickNotificationItem) => void;
  onToggleRead: (item: QuickNotificationItem, nextUnread: boolean) => void;
  onReportIssue: (item: QuickNotificationItem) => Promise<void>;
}) {
  const [paused, setPaused] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [isUnreadLocal, setIsUnreadLocal] = useState(item.status === "NEW");
  const [reportedNotice, setReportedNotice] = useState("");

  useEffect(() => {
    if (paused || menuOpen) return;
    const timer = window.setTimeout(() => {
      onDismiss(item.id);
    }, 7500);
    return () => window.clearTimeout(timer);
  }, [item.id, paused, menuOpen, onDismiss]);

  return (
    <div
      role="status"
      aria-live="polite"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => {
        setPaused(false);
      }}
      className="group/toast pointer-events-auto relative w-[min(22.5rem,calc(100vw-2rem))] animate-in fade-in slide-in-from-bottom-3 rounded-xl border border-slate-200 bg-white p-3.5 shadow-theme-xl duration-250 ease-out dark:border-slate-700/90 dark:bg-[#1E2635]"
    >
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-slate-600 dark:text-slate-300">
          <span
            className={cn(
              "size-2 rounded-full",
              isUnreadLocal
                ? "bg-brand-500 dark:bg-brand-400"
                : "bg-slate-300 dark:bg-slate-600",
            )}
          />
          <span>{getCategoryName(item.alert_type)}</span>
        </span>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setMenuOpen((v) => !v)}
            aria-label="Tùy chọn thông báo"
            aria-expanded={menuOpen}
            className={cn(
              "flex size-6.5 items-center justify-center rounded-full border border-slate-200/90 bg-white text-slate-600 shadow-xs transition hover:bg-slate-100 hover:text-slate-900 dark:border-slate-600 dark:bg-[#3A3B3C] dark:text-slate-100 dark:hover:bg-[#4E4F50]",
              menuOpen
                ? "opacity-100"
                : "opacity-0 group-focus-within/toast:opacity-100 group-hover/toast:opacity-100",
            )}
          >
            <ThreeDotsMiniIcon />
          </button>
          <button
            type="button"
            onClick={() => onDismiss(item.id)}
            aria-label="Đóng thông báo nổi"
            className="flex size-6.5 items-center justify-center rounded-md text-slate-400 transition hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-700/70 dark:hover:text-white"
          >
            <XIcon className="size-4" />
          </button>
        </div>
      </div>

      {reportedNotice ? (
        <p className="py-2 text-xs font-medium text-emerald-700 dark:text-emerald-300">
          {reportedNotice}
        </p>
      ) : (
        <button
          type="button"
          onClick={() => onOpen(item)}
          className="flex w-full items-start gap-3 rounded-lg text-start transition hover:opacity-95 focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none"
        >
          {item.alert_type === "ORDER" ? (
            <span className="mt-0.5 flex size-10 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 dark:bg-brand-500/20 dark:text-brand-300">
              <CartIcon className="size-5" />
            </span>
          ) : item.alert_type === "SHIPMENT" ? (
            <span className="mt-0.5 flex size-10 shrink-0 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600 dark:bg-emerald-500/20 dark:text-emerald-300">
              <BoxIcon className="size-5" />
            </span>
          ) : (
            <span className="mt-0.5 flex size-10 shrink-0 items-center justify-center rounded-lg bg-orange-50 text-orange-600 dark:bg-orange-500/20 dark:text-orange-400">
              <AlertIcon className="size-5" />
            </span>
          )}

          <span className="block min-w-0 flex-1">
            <strong className="line-clamp-1 block text-xs font-bold text-slate-900 dark:text-white">
              {item.title}
            </strong>
            <span className="mt-0.5 line-clamp-2 block text-xs leading-relaxed text-slate-600 dark:text-slate-300">
              {item.message}
            </span>
            <span className="mt-1.5 flex items-center justify-end">
              <time
                dateTime={item.created_at_iso}
                className="text-[11px] font-semibold tabular-nums text-brand-600 dark:text-brand-300"
              >
                {getClockHm(item)}
              </time>
            </span>
          </span>
        </button>
      )}

      {menuOpen && (
        <div
          role="menu"
          className="absolute bottom-full end-3 mb-2 z-20 w-64 rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl dark:border-slate-700 dark:bg-[#242526]"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              const nextUnread = !isUnreadLocal;
              setIsUnreadLocal(nextUnread);
              onToggleRead(item, nextUnread);
              setMenuOpen(false);
            }}
            className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-start text-xs font-semibold text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-[#3A3B3C]"
          >
            <CheckIcon className="size-4 shrink-0" />
            <span>
              {isUnreadLocal
                ? "Đánh dấu là đã đọc"
                : "Đánh dấu là chưa đọc"}
            </span>
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setMenuOpen(false);
              void onReportIssue(item).then(() => {
                setReportedNotice(
                  "Đã gửi báo cáo sự cố tới Đội ngũ phụ trách hệ thống.",
                );
                window.setTimeout(() => onDismiss(item.id), 2200);
              });
            }}
            className="mt-0.5 flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-start text-xs font-semibold text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-[#3A3B3C]"
          >
            <BugMiniIcon />
            <span>Báo cáo sự cố thông báo</span>
          </button>
        </div>
      )}
    </div>
  );
}

export default function LiveNotificationToast() {
  const {
    liveToasts,
    dismissToast,
    markNotificationRead,
    markNotificationUnread,
    reportNotificationIssue,
  } = useSmartBI();
  const navigate = useNavigate();

  if (liveToasts.length === 0) return null;

  const handleOpen = (item: QuickNotificationItem) => {
    void markNotificationRead(item.id);
    const dest =
      item.alert_type === "ORDER" || item.alert_type === "SHIPMENT"
        ? "/replenishment"
        : "/alerts";
    void navigate(dest);
  };

  const handleToggleRead = (
    item: QuickNotificationItem,
    nextUnread: boolean,
  ) => {
    if (nextUnread) {
      void markNotificationUnread(item.id);
    } else {
      void markNotificationRead(item.id);
    }
  };

  const handleReportIssue = async (item: QuickNotificationItem) => {
    await reportNotificationIssue(
      item.id,
      "Báo cáo sự cố trực tiếp từ thông báo nổi thời gian thực",
    );
  };

  return (
    <div
      aria-label="Thông báo thời gian thực"
      className="pointer-events-none fixed bottom-5 start-5 z-99999 flex flex-col gap-2.5"
    >
      {liveToasts.map((item) => (
        <ToastCard
          key={item.id}
          item={item}
          onDismiss={dismissToast}
          onOpen={handleOpen}
          onToggleRead={handleToggleRead}
          onReportIssue={handleReportIssue}
        />
      ))}
    </div>
  );
}

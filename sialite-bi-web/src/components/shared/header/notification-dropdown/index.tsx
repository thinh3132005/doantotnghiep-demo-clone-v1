import { describeNotification } from "@/services/business-text";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown";
import { useSmartBI } from "@/contexts";
import { useSiaTranslator } from "@/i18n/sia-dict";
import {
  AlertIcon,
  BellIcon,
  BoxIcon,
  CartIcon,
  CheckIcon,
  XIcon,
} from "@/icons";
import type { QuickNotificationItem } from "@/services/smartbi-api";
import { cn } from "@/utils";
import {
  Fragment,
  useRef,
  useState,
  type FormEvent,
  type MouseEvent as ReactMouseEvent,
} from "react";
import { Link } from "react-router";

const ISSUE_REASONS = [
  "Số liệu tồn kho / doanh số trong thông báo chưa khớp",
  "Thông báo bị lặp lại hoặc gửi sai phạm vi cửa hàng",
  "Thời gian hoặc nội dung thông báo hiển thị lỗi",
];

function ThreeDotsIcon({ className = "size-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="currentColor"
      aria-hidden="true"
      className={className}
    >
      <circle cx="4.5" cy="10" r="1.65" />
      <circle cx="10" cy="10" r="1.65" />
      <circle cx="15.5" cy="10" r="1.65" />
    </svg>
  );
}

function BugReportIcon({ className = "size-4.5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
    >
      <rect x="6.2" y="6.5" width="7.6" height="9.5" rx="3.8" />
      <path d="M8 6.5V5.6a2 2 0 1 1 4 0v.9" />
      <path d="M3.5 9.2h2.7M13.8 9.2h2.7M3.2 12.2h3M13.8 12.2h3M4.2 6.4l2.2 1.4M15.8 6.4l-2.2 1.4M4.2 15.6l2.2-1.4M15.8 15.6l-2.2-1.4" />
    </svg>
  );
}

function getAlertClockLabel(item: QuickNotificationItem): string {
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

function getAlertDestination(item: QuickNotificationItem): string {
  return item.alert_type === "ORDER" || item.alert_type === "SHIPMENT"
    ? "/replenishment"
    : "/alerts";
}

function AlertLeadingIcon({ alertType }: { alertType: string }) {
  if (alertType === "ORDER") {
    return (
      <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600 dark:bg-brand-500/15 dark:text-brand-300">
        <CartIcon className="size-4.5" />
      </span>
    );
  }
  if (alertType === "SHIPMENT") {
    return (
      <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-300">
        <BoxIcon className="size-4.5" />
      </span>
    );
  }
  return (
    <span className="mt-0.5 flex size-9 shrink-0 items-center justify-center rounded-lg bg-orange-50 text-orange-600 dark:bg-orange-500/15 dark:text-orange-400">
      <AlertIcon className="size-4.5" />
    </span>
  );
}

interface ActiveContextMenu {
  id: number;
  top: number;
  right: number;
  openUpward: boolean;
}

export default function NotificationDropdown() {
  const {
    notifications: rawNotifications,
    siaData,
    unreadAlertCount,
    markAllNotificationsRead,
    markNotificationRead,
    markNotificationUnread,
    reportNotificationIssue,
  } = useSmartBI();
  const { tr, isEn } = useSiaTranslator();
  const notifications = rawNotifications.map((item) =>
    describeNotification(item, siaData?.meta.locations),
  );
  const [isOpen, setIsOpen] = useState(false);
  const [activeMenu, setActiveMenu] = useState<ActiveContextMenu | null>(null);
  const [reportingItem, setReportingItem] =
    useState<QuickNotificationItem | null>(null);
  const [issueReason, setIssueReason] = useState(ISSUE_REASONS[0]);
  const [issueNote, setIssueNote] = useState("");
  const [issueSubmitting, setIssueSubmitting] = useState(false);
  const [feedbackBanner, setFeedbackBanner] = useState("");
  const panelRef = useRef<HTMLDivElement | null>(null);

  const handleOpenChange = (nextOpen: boolean) => {
    setIsOpen(nextOpen);
    if (!nextOpen) {
      setActiveMenu(null);
      setReportingItem(null);
      setFeedbackBanner("");
    }
  };

  const handleToggleItemMenu = (
    e: ReactMouseEvent<HTMLButtonElement>,
    item: QuickNotificationItem,
  ) => {
    e.preventDefault();
    e.stopPropagation();
    setFeedbackBanner("");

    if (activeMenu?.id === item.id) {
      setActiveMenu(null);
      return;
    }

    const panelEl = panelRef.current;
    const btnRect = e.currentTarget.getBoundingClientRect();
    if (!panelEl) {
      setActiveMenu({ id: item.id, top: 84, right: 16, openUpward: false });
      return;
    }

    const panelRect = panelEl.getBoundingClientRect();
    const estimatedMenuHeight = 112;
    const spaceBelow = panelRect.bottom - btnRect.bottom;
    const openUpward =
      spaceBelow < estimatedMenuHeight &&
      btnRect.top - panelRect.top > estimatedMenuHeight;

    const top = openUpward
      ? btnRect.top - panelRect.top - estimatedMenuHeight - 6
      : btnRect.bottom - panelRect.top + 6;
    const right = Math.max(8, panelRect.right - btnRect.right);

    setActiveMenu({ id: item.id, top, right, openUpward });
  };

  const activeMenuItem = activeMenu
    ? notifications.find((n) => n.id === activeMenu.id) || null
    : null;

  const handleSubmitIssue = async (e: FormEvent) => {
    e.preventDefault();
    if (!reportingItem) return;
    setIssueSubmitting(true);
    try {
      const msg = await reportNotificationIssue(
        reportingItem.id,
        issueReason,
        issueNote.trim(),
      );
      setReportingItem(null);
      setIssueNote("");
      setFeedbackBanner(msg);
    } catch (err: unknown) {
      setFeedbackBanner(
        err instanceof Error
          ? err.message
          : "Không thể gửi báo cáo sự cố lúc này.",
      );
    } finally {
      setIssueSubmitting(false);
    }
  };

  return (
    <DropdownMenu open={isOpen} onOpenChange={handleOpenChange}>
      <DropdownMenuTrigger
        render={
          <Button
            variant="outline"
            size="icon-lg"
            className="relative"
            aria-label={
              unreadAlertCount > 0
                ? `Thông báo (${unreadAlertCount} chưa đọc)`
                : "Thông báo hệ thống"
            }
          >
            {unreadAlertCount > 0 && (
              <span className="absolute -end-1 -top-1 z-10 flex h-5 min-w-5 items-center justify-center rounded-full bg-rose-600 px-1 text-[10px] font-bold text-white tabular-nums shadow-xs">
                {unreadAlertCount > 99 ? "99+" : unreadAlertCount}
              </span>
            )}
            <BellIcon className="size-auto!" />
          </Button>
        }
      />

      <DropdownMenuContent
        ref={panelRef}
        align="end"
        sideOffset={12}
        onClick={() => {
          if (activeMenu) setActiveMenu(null);
        }}
        className="relative flex max-h-[min(34rem,calc(100svh-5.5rem))] w-88 flex-col overflow-visible p-3 sm:w-96 dark:bg-[#1E2635]"
      >
        <div className="flex shrink-0 items-start justify-between gap-2 pb-2.5">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h5 className="text-sm font-bold text-slate-900 dark:text-white">
                {reportingItem
                  ? tr("Báo cáo sự cố thông báo")
                  : tr("Thông báo")}
              </h5>
              {!reportingItem && unreadAlertCount > 0 && (
                <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-semibold text-brand-700 tabular-nums dark:bg-brand-500/20 dark:text-brand-200">
                  {unreadAlertCount} {isEn ? "new" : "mới"}
                </span>
              )}
            </div>
            {!reportingItem ? (
              <button
                type="button"
                disabled={unreadAlertCount === 0}
                onClick={() => {
                  setActiveMenu(null);
                  void markAllNotificationsRead();
                }}
                className="mt-1 rounded text-xs font-semibold text-brand-600 transition hover:text-brand-700 hover:underline disabled:cursor-default disabled:text-slate-400 disabled:no-underline dark:text-brand-300 dark:hover:text-brand-200 dark:disabled:text-slate-500"
              >
                {tr("Đánh dấu toàn bộ đã đọc")}
              </button>
            ) : (
              <p className="mt-0.5 text-[11px] text-slate-500 dark:text-slate-400">
                Gửi phản hồi tới Đội ngũ Quản trị & Phụ trách Thông báo
              </p>
            )}
          </div>
          <Button
            variant="ghost"
            size="icon-xs"
            onClick={() => handleOpenChange(false)}
            aria-label="Đóng thông báo"
          >
            <XIcon className="size-5" />
          </Button>
        </div>

        <DropdownMenuSeparator className="my-0 shrink-0" />

        {feedbackBanner && (
          <div
            role="status"
            className="mt-2 flex shrink-0 items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800 dark:border-emerald-500/35 dark:bg-emerald-500/15 dark:text-emerald-200"
          >
            <span>{feedbackBanner}</span>
            <button
              type="button"
              onClick={() => setFeedbackBanner("")}
              aria-label="Ẩn thông báo phản hồi"
              className="shrink-0 text-emerald-700 hover:opacity-80 dark:text-emerald-200"
            >
              <XIcon className="size-3.5" />
            </button>
          </div>
        )}

        {reportingItem ? (
          <form
            onSubmit={(e) => void handleSubmitIssue(e)}
            onClick={(e) => e.stopPropagation()}
            className="mt-2.5 space-y-3 py-1"
          >
            <div className="rounded-lg border border-slate-200/90 bg-slate-50/80 p-2.5 text-xs dark:border-slate-700/80 dark:bg-slate-900/60">
              <strong className="line-clamp-1 font-semibold text-slate-900 dark:text-white">
                {reportingItem.title}
              </strong>
              <p className="mt-0.5 line-clamp-2 text-[11px] text-slate-600 dark:text-slate-300">
                {reportingItem.message}
              </p>
            </div>

            <fieldset className="space-y-1.5">
              <legend className="mb-1 text-xs font-semibold text-slate-800 dark:text-slate-200">
                Chọn sự cố bạn gặp phải
              </legend>
              {ISSUE_REASONS.map((r) => (
                <label
                  key={r}
                  className={cn(
                    "flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-xs transition",
                    issueReason === r
                      ? "border-brand-500 bg-brand-50/70 font-semibold text-slate-900 dark:border-brand-400 dark:bg-brand-500/15 dark:text-white"
                      : "border-slate-200/80 hover:bg-slate-50 dark:border-slate-700/80 dark:text-slate-300 dark:hover:bg-white/5",
                  )}
                >
                  <input
                    type="radio"
                    name="notif-issue-reason"
                    checked={issueReason === r}
                    onChange={() => setIssueReason(r)}
                    className="size-3.5 text-brand-600 focus:ring-brand-500"
                  />
                  <span>{r}</span>
                </label>
              ))}
            </fieldset>

            <div>
              <label
                htmlFor="notif-issue-note"
                className="mb-1 block text-xs font-semibold text-slate-800 dark:text-slate-200"
              >
                Ghi chú bổ sung (không bắt buộc)
              </label>
              <textarea
                id="notif-issue-note"
                rows={2}
                value={issueNote}
                onChange={(e) => setIssueNote(e.target.value)}
                placeholder="Mô tả chi tiết sự cố thông báo..."
                className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-brand-500 focus:outline-none dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              />
            </div>

            <div className="flex items-center justify-end gap-2 pt-1">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => {
                  setReportingItem(null);
                  setIssueNote("");
                }}
              >
                Quay lại
              </Button>
              <Button type="submit" size="sm" disabled={issueSubmitting}>
                {issueSubmitting ? "Đang gửi…" : "Gửi báo cáo sự cố"}
              </Button>
            </div>
          </form>
        ) : (
          <>
            <div
              onScroll={() => {
                if (activeMenu) setActiveMenu(null);
              }}
              className="custom-scrollbar min-h-0 flex-1 overflow-x-hidden overflow-y-auto overscroll-contain py-1.5 pe-1"
            >
              <div className="flex flex-col">
                {notifications.length === 0 ? (
                  <p className="py-8 text-center text-xs text-slate-500 dark:text-slate-400">
                    Hiện không có thông báo nào.
                  </p>
                ) : (
                  notifications.map((item) => {
                    const isUnread = item.status === "NEW";
                    const isMenuOpen = activeMenu?.id === item.id;
                    const clockLabel = getAlertClockLabel(item);

                    return (
                      <Fragment key={item.id}>
                        <div
                          className={cn(
                            "group/notif relative rounded-xl transition",
                            isUnread
                              ? "bg-brand-50/55 hover:bg-brand-50/95 dark:bg-brand-500/12 dark:hover:bg-brand-500/20"
                              : "hover:bg-slate-100/85 dark:hover:bg-white/6",
                            isMenuOpen && "bg-slate-100/90 dark:bg-white/10",
                          )}
                        >
                          <Link
                            to={getAlertDestination(item)}
                            onClick={() => {
                              setActiveMenu(null);
                              void markNotificationRead(item.id);
                              handleOpenChange(false);
                            }}
                            className="flex w-full min-w-0 items-start gap-3 rounded-xl p-3 pe-11 whitespace-normal focus-visible:ring-2 focus-visible:ring-brand-500/35 focus-visible:outline-none"
                          >
                            <AlertLeadingIcon alertType={item.alert_type} />

                            <span className="block min-w-0 flex-1 text-start">
                              <span className="mb-1 flex items-start justify-between gap-2">
                                <strong
                                  className={cn(
                                    "line-clamp-2 min-w-0 flex-1 text-xs leading-snug",
                                    isUnread
                                      ? "font-bold text-slate-900 dark:text-white"
                                      : "font-semibold text-slate-700 dark:text-slate-200",
                                  )}
                                >
                                  {item.title}
                                </strong>
                                <Badge
                                  size="sm"
                                  color={
                                    item.severity === "HIGH"
                                      ? "error"
                                      : item.severity === "MEDIUM"
                                        ? "warning"
                                        : "info"
                                  }
                                >
                                  {item.severity === "HIGH"
                                    ? "Cao"
                                    : item.severity === "MEDIUM"
                                      ? "Trung bình"
                                      : "Thấp"}
                                </Badge>
                              </span>

                              <span
                                className={cn(
                                  "block text-xs leading-relaxed break-words",
                                  isUnread
                                    ? "text-slate-700 dark:text-slate-200"
                                    : "text-slate-500 dark:text-slate-400",
                                )}
                              >
                                {item.message}
                              </span>

                              <span className="mt-1.5 flex items-center justify-end">
                                <time
                                  dateTime={item.created_at_iso}
                                  className={cn(
                                    "text-[11px] tabular-nums",
                                    isUnread
                                      ? "font-semibold text-brand-600 dark:text-brand-300"
                                      : "font-medium text-slate-500 dark:text-slate-400",
                                  )}
                                >
                                  {clockLabel}
                                </time>
                              </span>
                            </span>
                          </Link>

                          {isUnread && !isMenuOpen && (
                            <span
                              aria-label="Chưa đọc"
                              className="pointer-events-none absolute end-4 top-1/2 size-2.5 -translate-y-1/2 rounded-full bg-brand-500 transition-opacity duration-150 group-focus-within/notif:opacity-0 group-hover/notif:opacity-0 dark:bg-brand-400"
                            />
                          )}

                          <button
                            type="button"
                            aria-label={`Tùy chọn cho thông báo: ${item.title}`}
                            aria-haspopup="menu"
                            aria-expanded={isMenuOpen}
                            onClick={(e) => handleToggleItemMenu(e, item)}
                            className={cn(
                              "absolute end-2 top-1/2 z-10 flex size-8 -translate-y-1/2 items-center justify-center rounded-full border border-slate-200/95 bg-white text-slate-700 shadow-md transition duration-150 hover:bg-slate-100 focus-visible:pointer-events-auto focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-brand-500/40 focus-visible:outline-none dark:border-slate-600/90 dark:bg-[#3A3B3C] dark:text-slate-100 dark:shadow-lg dark:hover:bg-[#4E4F50]",
                              isMenuOpen
                                ? "pointer-events-auto opacity-100"
                                : "pointer-events-none opacity-0 group-focus-within/notif:pointer-events-auto group-focus-within/notif:opacity-100 group-hover/notif:pointer-events-auto group-hover/notif:opacity-100",
                            )}
                          >
                            <ThreeDotsIcon className="size-4.5" />
                          </button>
                        </div>

                        <DropdownMenuSeparator className="my-0.5 bg-slate-100 last-of-type:hidden dark:bg-slate-700/70" />
                      </Fragment>
                    );
                  })
                )}
              </div>
            </div>

            <div className="shrink-0 border-t border-slate-100 bg-white pt-2.5 dark:border-slate-700/80 dark:bg-[#1E2635]">
              <Button
                variant="outline"
                size="default"
                nativeButton={false}
                render={<Link to="/alerts" />}
                className="w-full"
                onClick={() => handleOpenChange(false)}
              >
                {tr("Xem toàn bộ Thông báo & Cảnh báo")}
              </Button>
            </div>
          </>
        )}

        {activeMenu && activeMenuItem && !reportingItem && (
          <div
            role="menu"
            aria-label="Tác vụ thông báo"
            onClick={(e) => e.stopPropagation()}
            style={{
              top: `${activeMenu.top}px`,
              right: `${activeMenu.right}px`,
            }}
            className="absolute z-50 w-72 animate-in rounded-xl border border-slate-200/95 bg-white p-1.5 shadow-[0_12px_28px_rgba(15,23,42,0.18)] duration-120 zoom-in-95 fade-in dark:border-slate-700 dark:bg-[#242526] dark:shadow-[0_14px_32px_rgba(0,0,0,0.55)]"
          >
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                if (activeMenuItem.status === "NEW") {
                  void markNotificationRead(activeMenuItem.id);
                } else {
                  void markNotificationUnread(activeMenuItem.id);
                }
                setActiveMenu(null);
              }}
              className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-start text-xs font-semibold text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-[#3A3B3C]"
            >
              <CheckIcon className="size-4.5 shrink-0 text-slate-700 dark:text-slate-200" />
              <span>
                {activeMenuItem.status === "NEW"
                  ? tr("Đánh dấu là đã đọc")
                  : tr("Đánh dấu là chưa đọc")}
              </span>
            </button>

            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setIssueReason(ISSUE_REASONS[0]);
                setIssueNote("");
                setReportingItem(activeMenuItem);
                setActiveMenu(null);
              }}
              className="mt-0.5 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-start text-xs font-semibold text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-[#3A3B3C]"
            >
              <BugReportIcon className="size-4.5 shrink-0 text-slate-700 dark:text-slate-200" />
              <span className="leading-snug">
                {tr("Báo cáo sự cố cho Đội ngũ phụ trách Thông báo")}
              </span>
            </button>
          </div>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

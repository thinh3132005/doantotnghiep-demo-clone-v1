import { businessText } from "@/services/business-text";
import { SIASelect } from "@/components/shared/sia-ui";
import { Button } from "@/components/ui/button";
import { useSmartBI } from "@/contexts";
import { useSiaTranslator } from "@/i18n/sia-dict";
import type { FilterState } from "@/services/smartbi-api";
import { useState, type FormEvent } from "react";

const TIME_PRESETS = [
  { code: "yesterday", label: "Hôm qua" },
  { code: "7d", label: "7 ngày" },
  { code: "30d", label: "30 ngày" },
  { code: "this_month", label: "Tháng này" },
  { code: "this_year", label: "Năm nay" },
  { code: "custom", label: "Tùy chọn" },
];

export default function SmartBIFilterBar() {
  const { filters, setFilters, resetFilters, siaData, siaLoading } =
    useSmartBI();
  const { tr, isEn } = useSiaTranslator();

  const meta = siaData?.meta;
  const [expanded, setExpanded] = useState(false);
  const [draft, setDraft] = useState<FilterState>(filters);
  const [dateError, setDateError] = useState("");

  const isInvalidDateRange = Boolean(
    draft.start_date && draft.end_date && draft.start_date > draft.end_date,
  );
  const dateErrorMessage = isEn
    ? "Start date cannot be later than end date."
    : "Ngày bắt đầu (Từ ngày) không được lớn hơn ngày kết thúc (Đến ngày).";

  const [prevSyncKey, setPrevSyncKey] = useState("");
  const syncKey = `${filters.source_kind}|${meta?.source_kind}|${filters.preset || ""}|${filters.location}|${filters.category}|${meta?.start_date || ""}|${meta?.end_date || ""}`;
  if (syncKey !== prevSyncKey) {
    setPrevSyncKey(syncKey);
    setDateError("");
    setDraft({
      preset: filters.preset || "30d",
      location: filters.location,
      category: filters.category,
      source_kind: filters.source_kind || meta?.source_kind || "",
      start_date: filters.start_date || meta?.start_date || "",
      end_date: filters.end_date || meta?.end_date || "",
    });
  }

  const handlePresetClick = (presetCode: string) => {
    setDateError("");
    const next: FilterState = {
      ...draft,
      preset: presetCode,
      start_date: presetCode === "custom" ? draft.start_date : "",
      end_date: presetCode === "custom" ? draft.end_date : "",
    };
    setDraft(next);
    if (presetCode !== "custom") {
      setFilters(next);
    }
  };

  const handleApply = (e: FormEvent) => {
    e.preventDefault();
    if (
      draft.start_date &&
      draft.end_date &&
      draft.start_date > draft.end_date
    ) {
      setDateError(dateErrorMessage);
      return;
    }
    setDateError("");
    setFilters(draft);
  };

  return (
    <div className="mb-4 rounded-xl border border-slate-200/90 bg-white dark:border-slate-800/90 dark:bg-[#131C2E]">
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}
        className="flex w-full justify-between gap-2 p-3 text-xs font-medium sm:hidden"
      >
        <span>
          {expanded ? "Thu gọn bộ lọc" : "Bộ lọc"} ·{" "}
          {filters.location || "Tất cả cửa hàng"}
        </span>
        <span>{expanded ? "−" : "+"}</span>
      </button>
      <div className={expanded ? "block" : "hidden sm:block"}>
        {/* Top Status & Quick Time Presets Ribbon */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-slate-100 px-4 py-2.5 dark:border-slate-800/80">
          <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 dark:text-slate-400">
            <span className="font-medium text-slate-700 dark:text-slate-200">
              {tr(businessText(meta?.source_label) || "Dữ liệu phân tích")}
            </span>
            {meta && (
              <span className="tabular-nums">
                · {isEn ? "Updated" : "Cập nhật"} {meta.last_updated_label}
              </span>
            )}
          </div>

          <div className="inline-flex flex-wrap items-center gap-1 rounded-lg bg-slate-100/90 p-0.5 dark:bg-slate-800/80">
            {TIME_PRESETS.map((p) => {
              const active = (draft.preset || "30d") === p.code;
              return (
                <button
                  key={p.code}
                  type="button"
                  onClick={() => handlePresetClick(p.code)}
                  className={`rounded-md px-2.5 py-1 text-[11.5px] font-semibold transition ${
                    active
                      ? "bg-white text-brand-600 shadow-xs dark:bg-brand-500 dark:text-white"
                      : "text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white"
                  }`}
                >
                  {tr(p.label)}
                </button>
              );
            })}
          </div>
        </div>

        {/* Dimensional Controls Grid */}
        <form
          onSubmit={handleApply}
          className="grid w-full min-w-0 grid-cols-1 gap-3 p-4 @sm:grid-cols-2 @2xl:grid-cols-3 @[60rem]:grid-cols-[1.26fr_1.15fr_1.25fr_1fr_1fr_auto]"
        >
          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              {tr("Cửa hàng")}
            </label>
            <SIASelect
              value={draft.location}
              aria-label={tr("Cửa hàng")}
              onChange={(e) => {
                const next = { ...draft, location: e.target.value };
                setDraft(next);
                setFilters(next);
              }}
              className="h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-slate-50/50 px-2 text-xs font-medium text-slate-800 transition focus:bg-white dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-100"
            >
              {(meta?.locations.length || 0) > 1 && (
                <option value="">{tr("Tất cả cửa hàng")}</option>
              )}
              {(meta?.locations || []).map((loc) => (
                <option key={loc.code} value={loc.code}>
                  {loc.code} — {loc.name}
                </option>
              ))}
            </SIASelect>
          </div>

          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              {tr("Ngành hàng")}
            </label>
            <SIASelect
              value={draft.category}
              aria-label={tr("Ngành hàng")}
              onChange={(e) => {
                const next = { ...draft, category: e.target.value };
                setDraft(next);
                setFilters(next);
              }}
              className="h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-slate-50/50 px-2 text-xs font-medium text-slate-800 transition focus:bg-white dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-100"
            >
              <option value="">{tr("Tất cả ngành hàng")}</option>
              {(meta?.categories || []).map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </SIASelect>
          </div>

          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              {tr("Nguồn dữ liệu")}
            </label>
            <SIASelect
              value={draft.source_kind}
              aria-label={tr("Nguồn dữ liệu")}
              onChange={(e) => {
                const next = { ...draft, source_kind: e.target.value };
                setDraft(next);
                setFilters(next);
              }}
              className="h-9 w-full min-w-0 rounded-lg border border-slate-200 bg-slate-50/50 px-2 text-xs font-medium text-slate-800 transition focus:bg-white dark:border-slate-700 dark:bg-slate-900/70 dark:text-slate-100"
            >
              <option value="">{tr("Tự động theo nguồn hoạt động")}</option>
              {(meta?.source_kinds || []).map((opt) => (
                <option key={opt.code} value={opt.code}>
                  {businessText(opt.label)}
                </option>
              ))}
            </SIASelect>
          </div>

          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              {tr("Từ ngày")}
            </label>
            <input
              type="date"
              value={draft.start_date}
              max={draft.end_date || undefined}
              onChange={(e) => {
                const val = e.target.value;
                const next = {
                  ...draft,
                  preset: "custom",
                  start_date: val,
                };
                setDraft(next);
                if (val && next.end_date && val > next.end_date) {
                  setDateError(dateErrorMessage);
                  return;
                }
                setDateError("");
                if (/^\d{4}-\d{2}-\d{2}$/.test(val)) {
                  setFilters(next);
                }
              }}
              className={`smartbi-date-input h-9 w-full min-w-0 rounded-lg border px-2.5 text-xs font-medium text-slate-800 tabular-nums transition focus:bg-white dark:bg-slate-900/70 dark:text-slate-100 ${
                isInvalidDateRange
                  ? "border-rose-400 bg-rose-50/40 focus:border-rose-500 dark:border-rose-500"
                  : "border-slate-200 bg-slate-50/50 focus:border-brand-500 dark:border-slate-700"
              }`}
            />
          </div>

          <div className="min-w-0">
            <label className="mb-1 block text-[11.5px] font-semibold text-slate-600 dark:text-slate-300">
              {tr("Đến ngày")}
            </label>
            <input
              type="date"
              value={draft.end_date}
              min={draft.start_date || undefined}
              onChange={(e) => {
                const val = e.target.value;
                const next = {
                  ...draft,
                  preset: "custom",
                  end_date: val,
                };
                setDraft(next);
                if (next.start_date && val && next.start_date > val) {
                  setDateError(dateErrorMessage);
                  return;
                }
                setDateError("");
                if (/^\d{4}-\d{2}-\d{2}$/.test(val)) {
                  setFilters(next);
                }
              }}
              className={`smartbi-date-input h-9 w-full min-w-0 rounded-lg border px-2.5 text-xs font-medium text-slate-800 tabular-nums transition focus:bg-white dark:bg-slate-900/70 dark:text-slate-100 ${
                isInvalidDateRange
                  ? "border-rose-400 bg-rose-50/40 focus:border-rose-500 dark:border-rose-500"
                  : "border-slate-200 bg-slate-50/50 focus:border-brand-500 dark:border-slate-700"
              }`}
            />
          </div>

          <div className="flex min-w-0 items-end gap-2 @sm:col-span-2 @2xl:col-span-1">
            <Button
              type="submit"
              size="sm"
              className="h-9 min-w-0 flex-1 rounded-lg px-3 whitespace-nowrap"
              disabled={siaLoading || isInvalidDateRange}
            >
              {siaLoading ? tr("Đang lọc…") : tr("Áp dụng")}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="h-9 shrink-0 rounded-lg px-3 whitespace-nowrap"
              onClick={() => {
                setDateError("");
                resetFilters();
              }}
            >
              {tr("Đặt lại")}
            </Button>
          </div>

          {(dateError || isInvalidDateRange) && (
            <div
              role="alert"
              className="col-span-full rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/40 dark:text-rose-300"
            >
              {dateError || dateErrorMessage}
            </div>
          )}
        </form>
      </div>
    </div>
  );
}

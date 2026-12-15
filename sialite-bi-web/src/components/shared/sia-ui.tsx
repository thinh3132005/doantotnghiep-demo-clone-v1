import { useSiaTranslator } from "@/i18n/sia-dict";
import { useTranslations } from "@/i18n";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { CheckIcon, ChevronDownIcon } from "@/icons";
import { cn } from "@/utils";
import { Select as SelectPrimitive } from "@base-ui/react/select";
import {
  Children,
  isValidElement,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type ReactElement,
} from "react";

interface SIASectionProps {
  value: string;
  label: string;
  children: ReactNode;
}

export function SIASection({ children }: SIASectionProps) {
  return <>{children}</>;
}

export function SIASectionTabs({
  children,
  defaultValue,
  value,
  onValueChange,
}: {
  children: ReactNode;
  defaultValue?: string;
  value?: string;
  onValueChange?: (value: string) => void;
}) {
  const t = useTranslations("siaLayout");
  const sections = Children.toArray(children).filter(
    (child): child is ReactElement<SIASectionProps> =>
      isValidElement<SIASectionProps>(child),
  );
  return (
    <Tabs
      value={value}
      defaultValue={defaultValue ?? sections[0]?.props.value}
      onValueChange={(next) => {
        if (typeof next === "string") onValueChange?.(next);
      }}
      className="min-w-0 gap-3"
    >
      <div className="min-w-0 overflow-x-auto">
        <TabsList
          aria-label={t("sections")}
          className="sia-section-tabs h-auto min-h-10 max-w-full flex-wrap"
        >
          {sections.map(({ props }) => (
            <TabsTrigger
              key={props.value}
              value={props.value}
              className="min-h-9 text-xs whitespace-normal"
            >
              {t(props.label)}
            </TabsTrigger>
          ))}
        </TabsList>
      </div>
      {sections.map(({ props }) => (
        <TabsContent
          key={props.value}
          value={props.value}
          className="min-w-0 space-y-4"
        >
          {props.children}
        </TabsContent>
      ))}
    </Tabs>
  );
}

export function BrandMark({ className = "size-5" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      className={className}
      aria-hidden="true"
    >
      <rect
        x="2.5"
        y="10.5"
        width="3.5"
        height="7"
        rx="1"
        fill="currentColor"
        opacity="0.65"
      />
      <rect
        x="8.25"
        y="6.5"
        width="3.5"
        height="11"
        rx="1"
        fill="currentColor"
        opacity="0.85"
      />
      <rect x="14" y="2.5" width="3.5" height="15" rx="1" fill="currentColor" />
    </svg>
  );
}

export function SIATrendPill({
  value,
  prefix = "",
}: {
  value: number | null | undefined;
  prefix?: string;
}) {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return (
      <span className="inline-flex items-center rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] font-medium text-slate-500 tabular-nums dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-400">
        {prefix ? `${prefix}: ` : ""}—
      </span>
    );
  }
  const isUp = value >= 0;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[11.5px] font-semibold tabular-nums",
        isUp
          ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/12 dark:text-emerald-300"
          : "bg-rose-50 text-rose-700 dark:bg-rose-500/12 dark:text-rose-300",
      )}
    >
      {prefix && <span className="font-medium opacity-80">{prefix}</span>}
      <svg
        viewBox="0 0 12 12"
        fill="none"
        className="size-3 shrink-0"
        aria-hidden="true"
      >
        {isUp ? (
          <path
            d="M2.5 8.5L9.5 3.5M9.5 3.5H4.5M9.5 3.5V8.5"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ) : (
          <path
            d="M2.5 3.5L9.5 8.5M9.5 8.5H4.5M9.5 8.5V3.5"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
      </svg>
      <span>{Math.abs(value).toFixed(1)}%</span>
    </span>
  );
}

export function SIAKpiCard({
  label,
  value,
  badge,
  subtext,
}: {
  label: string;
  value: string;
  icon?: ReactNode;
  badge?: ReactNode;
  subtext?: ReactNode;
}) {
  const { tr } = useSiaTranslator();
  const t = useTranslations("siaLayout");
  const amount = /^(-?[\d.]+) VNĐ$/.exec(value);
  const numericAmount = amount ? Number(amount[1].replaceAll(".", "")) : 0;
  const displayValue =
    amount && Math.abs(numericAmount) >= 1_000_000
      ? t(
          Math.abs(numericAmount) >= 1_000_000_000
            ? "billionsVnd"
            : "millionsVnd",
          {
            value: (
              numericAmount /
              (Math.abs(numericAmount) >= 1_000_000_000
                ? 1_000_000_000
                : 1_000_000)
            ).toLocaleString("vi-VN", { maximumFractionDigits: 2 }),
          },
        )
      : value;
  return (
    <div className="sia-metric flex h-full min-w-0 flex-col rounded-xl border border-slate-200/90 bg-white p-3 dark:border-slate-800/90 dark:bg-[#131C2E]">
      <span
        title={tr(label)}
        className="text-xs leading-5 font-medium text-slate-600 dark:text-slate-300"
      >
        {tr(label)}
      </span>

      <div className="mt-1 flex flex-1 flex-col items-start gap-1">
        <strong
          title={value}
          aria-label={value}
          className={cn(
            "max-w-full leading-tight font-bold tracking-tight break-words text-slate-900 tabular-nums dark:text-white",
            "text-base @6xl:text-lg",
          )}
        >
          {displayValue}
        </strong>
        {badge}
      </div>

      {subtext && (
        <div
          title={typeof subtext === "string" ? tr(subtext) : undefined}
          className="mt-1.5 text-xs leading-5 text-slate-600 tabular-nums dark:text-slate-400"
        >
          {typeof subtext === "string" ? tr(subtext) : subtext}
        </div>
      )}
    </div>
  );
}

export function SIAPageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  aiGenerated?: boolean;
  actions?: ReactNode;
}) {
  const { tr } = useSiaTranslator();
  return (
    <div className="sia-heading mb-4 flex min-h-9 min-w-0 flex-wrap items-start justify-between gap-3">
      <div className="max-w-2xl min-w-0">
        <h1 className="text-xl leading-9 font-bold tracking-tight text-slate-900 sm:text-[22px] dark:text-white">
          {tr(title)}
        </h1>
        {subtitle && (
          <p className="mt-0.5 text-xs leading-5 text-slate-600 dark:text-slate-300">
            {tr(subtitle)}
          </p>
        )}
      </div>
      {actions && (
        <div className="flex max-w-full min-w-0 flex-wrap items-center gap-2">
          {actions}
        </div>
      )}
    </div>
  );
}

export function SIAPanel({
  title,
  subtitle,
  action,
  children,
  className,
}: {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  const { tr } = useSiaTranslator();
  return (
    <section
      className={cn(
        "sia-panel flex min-w-0 flex-col overflow-hidden rounded-xl border border-slate-200/90 bg-white p-4 dark:border-slate-800/90 dark:bg-[#131C2E]",
        className,
      )}
    >
      {(title || action) && (
        <div className="sia-panel-header mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            {title && (
              <h3 className="text-sm font-semibold tracking-tight text-slate-900 dark:text-white">
                {tr(title)}
              </h3>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">
                {tr(subtitle)}
              </p>
            )}
          </div>
          {action}
        </div>
      )}
      <div className="sia-panel-body flex min-h-0 min-w-0 flex-1 flex-col">
        {children}
      </div>
    </section>
  );
}

export function SIASkeletonDashboard() {
  return (
    <div className="space-y-5" aria-busy="true" aria-label="Đang tải dữ liệu">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <div
            key={i}
            className="h-24 animate-pulse rounded-xl border border-slate-200/80 bg-white p-4 dark:border-slate-800 dark:bg-[#131C2E]"
          >
            <div className="h-3 w-24 rounded bg-slate-200 dark:bg-slate-700" />
            <div className="mt-4 h-6 w-28 rounded bg-slate-200 dark:bg-slate-700" />
          </div>
        ))}
      </div>
      <div className="h-72 animate-pulse rounded-xl border border-slate-200/80 bg-white p-5 dark:border-slate-800 dark:bg-[#131C2E]" />
    </div>
  );
}

export function ExcelExportLink({
  href,
  label = "Xuất Excel",
  downloadName,
}: {
  href: string;
  label?: string;
  downloadName?: string;
}) {
  const { tr } = useSiaTranslator();
  return (
    <a
      href={href}
      download={downloadName}
      className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 text-xs font-semibold text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:hover:bg-slate-700"
    >
      <svg
        viewBox="0 0 16 16"
        fill="none"
        className="size-3.5 text-slate-500 dark:text-slate-300"
        aria-hidden="true"
      >
        <path
          d="M8 2.5V10.5M8 10.5L5 7.5M8 10.5L11 7.5M3 13H13"
          stroke="currentColor"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      <span>{tr(label)}</span>
    </a>
  );
}

export function ThumbIcon({ up = true }: { up?: boolean }) {
  return (
    <svg
      viewBox="0 0 16 16"
      fill="none"
      className={cn("size-3.5", !up && "rotate-180")}
      aria-hidden="true"
    >
      <path
        d="M5.5 7.5L7.8 2.8C8.3 2.8 9 3.3 9 4.1V6.2H12.4C13.1 6.2 13.6 6.9 13.4 7.6L12.3 12.2C12.1 12.8 11.6 13.2 11 13.2H5.5M5.5 7.5V13.2M5.5 7.5H3.2C2.8 7.5 2.5 7.8 2.5 8.2V12.5C2.5 12.9 2.8 13.2 3.2 13.2H5.5"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function normalizeSearchText(v: unknown): string {
  if (v == null) return "";
  if (
    typeof v === "string" ||
    typeof v === "number" ||
    typeof v === "boolean"
  ) {
    return String(v)
      .toLowerCase()
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/đ/g, "d");
  }
  if (Array.isArray(v)) {
    return v.map(normalizeSearchText).join(" ");
  }
  if (typeof v === "object") {
    return Object.values(v as Record<string, unknown>)
      .map(normalizeSearchText)
      .join(" ");
  }
  return "";
}

const ROWS_PER_PAGE = 10;

export function SIAPaginatedSection<T>({
  rows,
  hideSinglePage = false,
  pageJumpLabel,
  searchable = true,
  searchThreshold = 5,
  searchPlaceholder = "Tìm nhanh trong bảng (mã, tên, cửa hàng, trạng thái…)",
  toolbarExtra,
  children,
}: {
  rows: readonly T[];
  hideSinglePage?: boolean;
  pageJumpLabel?: string;
  searchable?: boolean;
  searchThreshold?: number;
  searchPlaceholder?: string;
  toolbarExtra?: ReactNode;
  children: (pageRows: T[], startIndex: number) => ReactNode;
}) {
  const [page, setPage] = useState(1);
  const [lastCount, setLastCount] = useState(rows.length);
  if (rows.length !== lastCount) {
    setLastCount(rows.length);
    setPage(1);
  }
  const [query, setQuery] = useState("");

  const filteredRows = useMemo(() => {
    const q = normalizeSearchText(query.trim());
    if (!q) return rows;
    return rows.filter((row) => normalizeSearchText(row).includes(q));
  }, [rows, query]);

  const totalPages = Math.max(
    1,
    Math.ceil(filteredRows.length / ROWS_PER_PAGE),
  );
  const safePage = Math.min(Math.max(1, page), totalPages);
  const startIndex = (safePage - 1) * ROWS_PER_PAGE;
  const pageRows = filteredRows.slice(startIndex, startIndex + ROWS_PER_PAGE);

  return (
    <div className="sia-paginated flex min-h-0 min-w-0 flex-1 flex-col">
      {((searchable && rows.length > searchThreshold) || toolbarExtra) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2.5">
          {searchable && rows.length > searchThreshold && (
            <div className="relative w-full max-w-md min-w-[220px] flex-1">
              <svg
                viewBox="0 0 20 20"
                fill="none"
                className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              >
                <path
                  d="M17.5 17.5L13.875 13.875M15.8333 9.16667C15.8333 12.8486 12.8486 15.8333 9.16667 15.8333C5.48477 15.8333 2.5 12.8486 2.5 9.16667C2.5 5.48477 5.48477 2.5 9.16667 2.5C12.8486 2.5 15.8333 5.48477 15.8333 9.16667Z"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
              <input
                type="text"
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setPage(1);
                }}
                placeholder={searchPlaceholder}
                aria-label={searchPlaceholder}
                className="w-full rounded-xl border border-slate-200 bg-white py-1.5 ps-9 pe-8 text-xs text-slate-800 placeholder:text-slate-400 focus:border-teal-600 focus:ring-2 focus:ring-teal-500/20 focus:outline-none dark:border-slate-700 dark:bg-slate-900/90 dark:text-slate-100 dark:placeholder:text-slate-500"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => {
                    setQuery("");
                    setPage(1);
                  }}
                  aria-label="Xóa tìm kiếm"
                  className="absolute top-1/2 right-2 -translate-y-1/2 rounded-md p-0.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
                >
                  <svg
                    viewBox="0 0 16 16"
                    fill="none"
                    className="size-3.5"
                    aria-hidden="true"
                  >
                    <path
                      d="M4 4l8 8M12 4l-8 8"
                      stroke="currentColor"
                      strokeWidth="1.75"
                      strokeLinecap="round"
                    />
                  </svg>
                </button>
              )}
            </div>
          )}
          <div className="flex flex-wrap items-center gap-2">
            {toolbarExtra}
            {query.trim() && (
              <span className="text-[11px] font-medium text-slate-500 tabular-nums dark:text-slate-400">
                Tìm thấy {filteredRows.length} / {rows.length} dòng
              </span>
            )}
          </div>
        </div>
      )}
      <div className="sia-page-rows min-w-0 flex-1">
        {filteredRows.length === 0 && query.trim() ? (
          <div className="rounded-xl border border-dashed border-slate-200 py-8 text-center text-xs text-slate-400 dark:border-slate-800">
            Không tìm thấy dữ liệu khớp với “{query.trim()}”.
          </div>
        ) : (
          children(pageRows, startIndex)
        )}
      </div>
      {filteredRows.length > 0 && (!hideSinglePage || totalPages > 1) && (
        <div
          aria-label="Phân trang bảng dữ liệu"
          className="mt-3 flex items-center justify-center gap-2.5 pt-1"
        >
          <button
            type="button"
            disabled={safePage <= 1}
            onClick={() => setPage(safePage - 1)}
            aria-label="Trang trước"
            className="inline-flex size-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <svg
              viewBox="0 0 16 16"
              fill="none"
              className="size-4"
              aria-hidden="true"
            >
              <path
                d="M10 12.5L5.5 8L10 3.5"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>

          {pageJumpLabel && totalPages > 1 ? (
            <label className="flex items-center gap-2 text-xs text-slate-700 tabular-nums dark:text-slate-200">
              {pageJumpLabel}
              <input
                key={`${safePage}-${totalPages}`}
                type="number"
                inputMode="numeric"
                min={1}
                max={totalPages}
                aria-label={pageJumpLabel}
                defaultValue={safePage}
                onFocus={(event) => event.currentTarget.select()}
                onKeyDown={(event) => {
                  if (event.key === "Enter") {
                    event.preventDefault();
                    event.currentTarget.blur();
                  }
                }}
                onBlur={(event) => {
                  const value = event.currentTarget.valueAsNumber;
                  const destination = Number.isInteger(value)
                    ? Math.min(totalPages, Math.max(1, value))
                    : safePage;
                  event.currentTarget.value = String(destination);
                  setPage(destination);
                }}
                className="h-8 w-16 rounded-lg border border-slate-200 bg-transparent px-1 text-center font-medium focus:border-teal-600 focus:outline-none dark:border-slate-700 dark:focus:border-teal-400"
              />
              / {totalPages}
            </label>
          ) : (
            <span className="min-w-14 text-center text-xs font-semibold text-slate-700 tabular-nums dark:text-slate-200">
              {safePage} / {totalPages}
            </span>
          )}

          <button
            type="button"
            disabled={safePage >= totalPages}
            onClick={() => setPage(safePage + 1)}
            aria-label="Trang tiếp theo"
            className="inline-flex size-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 transition hover:border-slate-300 hover:bg-slate-50 focus-visible:ring-2 focus-visible:ring-brand-500/30 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            <svg
              viewBox="0 0 16 16"
              fill="none"
              className="size-4"
              aria-hidden="true"
            >
              <path
                d="M6 3.5L10.5 8L6 12.5"
                stroke="currentColor"
                strokeWidth="1.75"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </svg>
          </button>
        </div>
      )}
    </div>
  );
}

const SIA_EMPTY_SELECT_VALUE = "__SIA_EMPTY_OPTION__";

interface ParsedSelectOption {
  value: string;
  label: ReactNode;
  disabled?: boolean;
}

function extractSelectOptions(
  node: ReactNode,
  out: ParsedSelectOption[] = [],
): ParsedSelectOption[] {
  Children.forEach(node, (child) => {
    if (
      !isValidElement<{
        value?: string | number;
        disabled?: boolean;
        children?: ReactNode;
      }>(child)
    ) {
      return;
    }
    if (child.type === "option") {
      const rawVal = child.props.value;
      const textLabel = child.props.children;
      out.push({
        value: rawVal !== undefined ? String(rawVal) : String(textLabel ?? ""),
        label: textLabel,
        disabled: child.props.disabled,
      });
    } else if (child.props.children) {
      extractSelectOptions(child.props.children, out);
    }
  });
  return out;
}

function optionLabelToText(label: ReactNode): string {
  if (label == null || typeof label === "boolean") return "";
  if (typeof label === "string" || typeof label === "number")
    return String(label);
  if (Array.isArray(label)) return label.map(optionLabelToText).join("");
  if (isValidElement<{ children?: ReactNode }>(label)) {
    return optionLabelToText(label.props.children);
  }
  return "";
}

export function SIASelect({
  value,
  onChange,
  children,
  className,
  disabled,
  searchable,
  searchPlaceholder,
  "aria-label": ariaLabel,
}: {
  value: string | number;
  onChange: (e: { target: { value: string } }) => void;
  children: ReactNode;
  className?: string;
  disabled?: boolean;
  searchable?: boolean;
  searchPlaceholder?: string;
  "aria-label"?: string;
}) {
  const options = extractSelectOptions(children);
  const strValue = String(value ?? "");
  const internalValue = strValue === "" ? SIA_EMPTY_SELECT_VALUE : strValue;
  const matched = options.find((opt) => opt.value === strValue) ?? options[0];

  const enableSearch = searchable ?? options.length >= 6;
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const containerRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onOutside = (ev: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(ev.target as Node)
      ) {
        setOpen(false);
        setQuery("");
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [open]);

  if (enableSearch) {
    const matchedText =
      !strValue && matched?.value !== ""
        ? ""
        : optionLabelToText(matched?.label ?? "");
    const normQuery = normalizeSearchText(query.trim());
    const filtered = normQuery
      ? options.filter((opt) =>
          normalizeSearchText(
            `${opt.value} ${optionLabelToText(opt.label)}`,
          ).includes(normQuery),
        )
      : options;

    return (
      <div
        ref={containerRef}
        className={cn(
          "relative max-w-full min-w-0",
          className?.includes("w-full") ? "block w-full" : "inline-block",
        )}
      >
        <div
          onClick={() => {
            if (disabled) return;
            setOpen(true);
            window.setTimeout(() => inputRef.current?.focus(), 0);
          }}
          className={cn(
            "inline-flex h-9 w-full min-w-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-2.5 text-xs font-medium text-slate-800 transition focus-within:border-teal-600 focus-within:ring-2 focus-within:ring-teal-500/20 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-slate-600",
            disabled && "cursor-not-allowed opacity-50",
            className,
          )}
        >
          <svg
            viewBox="0 0 20 20"
            fill="none"
            className="size-3.5 shrink-0 text-slate-400"
            aria-hidden="true"
          >
            <path
              d="M17.5 17.5L13.875 13.875M15.8333 9.16667C15.8333 12.8486 12.8486 15.8333 9.16667 15.8333C5.48477 15.8333 2.5 12.8486 2.5 9.16667C2.5 5.48477 5.48477 2.5 9.16667 2.5C12.8486 2.5 15.8333 5.48477 15.8333 9.16667Z"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <input
            ref={inputRef}
            type="text"
            disabled={disabled}
            aria-label={ariaLabel}
            value={open ? query : matchedText}
            placeholder={
              searchPlaceholder ??
              (open ? matchedText || "Gõ để tìm kiếm…" : "Tìm kiếm…")
            }
            onFocus={() => {
              setOpen(true);
              setQuery("");
            }}
            onChange={(e) => {
              setQuery(e.target.value);
              if (!open) setOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setOpen(false);
                setQuery("");
                inputRef.current?.blur();
              } else if (e.key === "Enter" && filtered.length > 0) {
                e.preventDefault();
                const first = filtered.find((o) => !o.disabled);
                if (first) {
                  onChange({ target: { value: first.value } });
                  setOpen(false);
                  setQuery("");
                  inputRef.current?.blur();
                }
              }
            }}
            className="min-w-0 flex-1 appearance-none border-0 bg-transparent p-0 text-xs font-semibold text-slate-800 shadow-none ring-0 outline-none placeholder:font-normal placeholder:text-slate-400 focus:border-0 focus:ring-0 focus:outline-none dark:text-slate-100 dark:placeholder:text-slate-400"
          />
          {open && query ? (
            <button
              type="button"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => {
                setQuery("");
                inputRef.current?.focus();
              }}
              aria-label="Xóa từ khóa"
              className="shrink-0 rounded p-0.5 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200"
            >
              <svg
                viewBox="0 0 16 16"
                fill="none"
                className="size-3.5"
                aria-hidden="true"
              >
                <path
                  d="M4 4l8 8M12 4l-8 8"
                  stroke="currentColor"
                  strokeWidth="1.75"
                  strokeLinecap="round"
                />
              </svg>
            </button>
          ) : (
            <ChevronDownIcon
              className={cn(
                "size-4 shrink-0 text-slate-500 transition-transform duration-150 dark:text-slate-300",
                open && "rotate-180",
              )}
            />
          )}
        </div>

        {open && (
          <div className="absolute top-full left-0 z-99999 mt-1.5 w-max max-w-[min(340px,calc(100vw-2rem))] min-w-full rounded-xl border border-slate-200 bg-white p-1.5 shadow-xl dark:border-slate-700 dark:bg-[#1E2635]">
            <div className="px-2.5 pt-1 pb-1.5 text-[10px] font-semibold tracking-wide text-slate-400 uppercase dark:text-slate-400">
              Gợi ý ({filtered.length})
            </div>
            {filtered.length === 0 ? (
              <div className="px-3 py-4 text-center text-xs text-slate-400">
                Không tìm thấy kết quả phù hợp.
              </div>
            ) : (
              <div key={query} className="sia-search-results custom-scrollbar">
                {filtered.map((opt) => {
                  const isSelected = opt.value === strValue;
                  return (
                    <button
                      key={
                        opt.value === "" ? SIA_EMPTY_SELECT_VALUE : opt.value
                      }
                      type="button"
                      disabled={opt.disabled}
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => {
                        onChange({ target: { value: opt.value } });
                        setOpen(false);
                        setQuery("");
                        inputRef.current?.blur();
                      }}
                      className={cn(
                        "relative flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg py-2 ps-3 pe-8 text-left text-xs transition outline-none disabled:cursor-not-allowed disabled:opacity-40",
                        isSelected
                          ? "bg-teal-50 font-semibold text-teal-700 dark:bg-teal-500/15 dark:text-teal-300"
                          : "font-medium text-slate-800 hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-white/8",
                      )}
                    >
                      <span className="truncate">{opt.label}</span>
                      {isSelected && (
                        <span className="pointer-events-none absolute inset-e-2.5 flex items-center justify-center text-teal-600 dark:text-teal-400">
                          <CheckIcon className="size-3.5" />
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        )}
      </div>
    );
  }

  return (
    <SelectPrimitive.Root
      value={internalValue}
      disabled={disabled}
      onValueChange={(nextInternal) => {
        if (nextInternal === null) return;
        const nextVal =
          nextInternal === SIA_EMPTY_SELECT_VALUE ? "" : String(nextInternal);
        onChange({ target: { value: nextVal } });
      }}
    >
      <SelectPrimitive.Trigger
        aria-label={ariaLabel}
        className={cn(
          "group/sia-select inline-flex h-9 min-w-0 items-center justify-between gap-2 rounded-lg border border-slate-200 bg-white px-3 text-xs font-medium text-slate-800 transition select-none hover:border-slate-300 focus:border-brand-500 focus-visible:border-brand-500 focus-visible:ring-2 focus-visible:ring-brand-500/20 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:border-slate-600",
          className,
        )}
      >
        <span className="min-w-0 flex-1 truncate text-start">
          {matched?.label ?? ""}
        </span>
        <SelectPrimitive.Icon
          render={
            <ChevronDownIcon className="size-4 shrink-0 text-slate-900 transition-transform duration-150 group-data-popup-open/sia-select:rotate-180 dark:text-slate-100" />
          }
        />
      </SelectPrimitive.Trigger>

      <SelectPrimitive.Portal>
        <SelectPrimitive.Positioner
          side="bottom"
          sideOffset={6}
          align="start"
          alignItemWithTrigger={false}
          className="isolate z-99999 outline-none"
        >
          <SelectPrimitive.Popup className="max-h-72 min-w-(--anchor-width) origin-(--transform-origin) overflow-x-hidden overflow-y-auto rounded-xl border border-slate-200 bg-white p-1.5 shadow-theme-lg duration-100 outline-none data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-95 data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95 dark:border-slate-700 dark:bg-[#1E2635]">
            <SelectPrimitive.List className="flex flex-col gap-0.5 outline-none">
              {options.map((opt) => {
                const itemVal =
                  opt.value === "" ? SIA_EMPTY_SELECT_VALUE : opt.value;
                return (
                  <SelectPrimitive.Item
                    key={itemVal}
                    value={itemVal}
                    disabled={opt.disabled}
                    className="relative flex w-full cursor-pointer items-center justify-between gap-2.5 rounded-lg py-2 ps-3 pe-8 text-xs font-medium text-slate-800 outline-none select-none hover:bg-slate-100 data-highlighted:bg-slate-100 data-selected:font-semibold data-selected:text-brand-600 dark:text-slate-100 dark:hover:bg-white/8 dark:data-highlighted:bg-white/8 dark:data-selected:text-brand-300"
                  >
                    <SelectPrimitive.ItemText className="truncate">
                      {opt.label}
                    </SelectPrimitive.ItemText>
                    <span className="pointer-events-none absolute inset-e-2.5 flex items-center justify-center text-brand-600 dark:text-brand-400">
                      <SelectPrimitive.ItemIndicator>
                        <CheckIcon className="size-3.5" />
                      </SelectPrimitive.ItemIndicator>
                    </span>
                  </SelectPrimitive.Item>
                );
              })}
            </SelectPrimitive.List>
          </SelectPrimitive.Popup>
        </SelectPrimitive.Positioner>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}

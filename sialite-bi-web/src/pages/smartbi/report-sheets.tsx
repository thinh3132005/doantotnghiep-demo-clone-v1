import { SIAPaginatedSection, SIAPanel } from "@/components/shared/sia-ui";
import { useTranslations } from "@/i18n";
import { formatFullDate, formatNum } from "@/services/smartbi-api";

const columns = {
  sku: [
    "product_name",
    "category",
    "abc_xyz",
    "units_sold",
    "net_revenue",
    "gross_profit",
    "closing_stock",
    "inventory_value",
  ],
  sales: [
    "date",
    "store_code",
    "product_name",
    "quantity_sold",
    "return_quantity",
    "unit_price",
    "discount_amount",
    "unit_cost",
    "orders_count",
  ],
  inventory: [
    "date",
    "location_code",
    "product_name",
    "opening_stock",
    "quantity_in",
    "quantity_out",
    "closing_stock",
    "unit_cost",
    "expiring_soon_qty",
    "lots",
    "unit_name",
  ],
} as const;

type Sheet = keyof typeof columns;
type Column = (typeof columns)[Sheet][number];
type Row = { sku: string; product_name: string } & Partial<
  Record<Column, string | number | null>
>;
export type ReportSheets = Record<Sheet, Row[]> & {
  counts: { sales: number; inventory: number };
};
const textFields = new Set<Column>([
  "date",
  "store_code",
  "location_code",
  "product_name",
  "category",
  "abc_xyz",
  "lots",
  "unit_name",
]);
const restricted = new Set<Column>([
  "unit_cost",
  "gross_profit",
  "inventory_value",
]);

function renderValue(row: Row, key: Column) {
  const value = row[key];
  if (key === "product_name")
    return (
      <span className="block leading-snug">
        <span className="block font-medium text-slate-900 dark:text-white">
          {row.product_name || row.sku}
        </span>
        {row.product_name && (
          <span className="block text-[11px] text-slate-500 dark:text-slate-400">
            {row.sku}
          </span>
        )}
      </span>
    );
  if (value == null) return "—";
  if (key === "date") return formatFullDate(String(value));
  return typeof value === "number" ? formatNum(value) : value;
}

export function ReportSheet({
  sheets,
  sheet,
  hideCosts,
  period,
}: {
  sheets: ReportSheets;
  sheet: Sheet;
  hideCosts: boolean;
  period: string;
}) {
  const t = useTranslations("siaReports");
  const rows = sheets[sheet];
  const total = sheet === "sku" ? rows.length : sheets.counts[sheet];
  const visible = columns[sheet].filter(
    (key) => !restricted.has(key) || (!hideCosts && key in (rows[0] ?? {})),
  );
  const snapshot = sheets.inventory[0]?.date;
  return (
    <SIAPanel>
      <SIAPaginatedSection
        rows={rows}
        pageJumpLabel={t("page")}
        searchThreshold={0}
        searchPlaceholder={t(sheet === "sku" ? "searchSku" : "searchDetail")}
        toolbarExtra={
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-600 tabular-nums dark:text-slate-300">
            {sheet !== "inventory" && <span>{period}</span>}
            {sheet !== "sales" && snapshot && (
              <span>
                {t("snapshot", { date: formatFullDate(String(snapshot)) })}
              </span>
            )}
            <span className="font-medium">
              {t("rows", { count: formatNum(rows.length) })}
            </span>
            <span>{t("currency")}</span>
          </div>
        }
      >
        {(pageRows) =>
          rows.length === 0 ? (
            <p className="py-8 text-center text-sm text-slate-600 dark:text-slate-300">
              {t("empty")}
            </p>
          ) : (
            <>
              {total > rows.length && (
                <p className="mb-2 text-xs text-amber-800 dark:text-amber-300">
                  {t("limited", {
                    shown: formatNum(rows.length),
                    total: formatNum(total),
                  })}
                </p>
              )}
              <div className="hidden overflow-x-auto rounded-lg border border-slate-200 @3xl:block dark:border-slate-800">
                <table
                  aria-label={t(sheet)}
                  className="w-full text-xs text-slate-700 dark:text-slate-200"
                >
                  <thead className="bg-slate-50 text-slate-700 dark:bg-slate-900 dark:text-slate-200">
                    <tr>
                      {visible.map((key) => (
                        <th
                          scope="col"
                          key={key}
                          className={`px-2.5 py-2 font-semibold first:ps-3 last:pe-3 ${textFields.has(key) ? "text-start" : "text-end"}`}
                        >
                          {t(key)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 border-t border-slate-200 tabular-nums dark:divide-slate-800 dark:border-slate-800">
                    {pageRows.map((row) => (
                      <tr
                        key={JSON.stringify([
                          row.sku,
                          row.date,
                          row.store_code,
                          row.location_code,
                        ])}
                        className="hover:bg-slate-50 dark:hover:bg-slate-800/60"
                      >
                        {visible.map((key) => (
                          <td
                            key={key}
                            className={`px-2.5 py-1.5 first:ps-3 last:pe-3 ${key === "product_name" ? "max-w-72 min-w-40 text-start" : textFields.has(key) ? "text-start" : "text-end whitespace-nowrap"} ${key === "net_revenue" || (key === "closing_stock" && sheet === "inventory") || key === "quantity_sold" ? "font-semibold text-slate-900 dark:text-white" : ""}`}
                          >
                            {renderValue(row, key)}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul className="divide-y divide-slate-200 text-xs @3xl:hidden dark:divide-slate-700">
                {pageRows.map((row) => (
                  <li
                    key={JSON.stringify([
                      row.sku,
                      row.date,
                      row.store_code,
                      row.location_code,
                    ])}
                    className="py-3 first:pt-1"
                  >
                    {renderValue(row, "product_name")}
                    <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-2 @sm:grid-cols-3">
                      {visible
                        .filter((key) => key !== "product_name")
                        .map((key) => (
                          <div key={key} className="min-w-0 wrap-anywhere">
                            <dt className="text-slate-600 dark:text-slate-400">
                              {t(key)}
                            </dt>
                            <dd className="font-medium text-slate-900 tabular-nums dark:text-white">
                              {renderValue(row, key)}
                            </dd>
                          </div>
                        ))}
                    </dl>
                  </li>
                ))}
              </ul>
            </>
          )
        }
      </SIAPaginatedSection>
    </SIAPanel>
  );
}

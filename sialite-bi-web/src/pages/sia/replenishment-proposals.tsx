import { businessText } from "@/services/business-text";
import { SIAPaginatedSection } from "@/components/shared/sia-ui";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useTranslations } from "@/i18n";
import { formatFullDate, formatNum, formatVnd } from "@/services/smartbi-api";
import { Fragment, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import type { ProposalItem } from "./planning-ai-pages";

interface ReplenishmentProposalsProps {
  selected: number[];
  toggle: (id: number) => void;
  proposals: ProposalItem[];
  onShipment?: (
    item: ProposalItem,
    action: string,
    reference: string,
  ) => Promise<void>;
  canEdit: boolean;
  editing: ProposalItem | null;
  quantity: string;
  reason: string;
  saving: boolean;
  error: string;
  onEdit: (proposal: ProposalItem) => void;
  onQuantityChange: (value: string) => void;
  onReasonChange: (value: string) => void;
  onSave: (event: FormEvent) => void;
  onCancel: () => void;
}

export function ReplenishmentProposals({
  proposals,
  selected,
  toggle,
  onShipment,
  canEdit,
  editing,
  quantity,
  reason,
  saving,
  error,
  onEdit,
  onQuantityChange,
  onReasonChange,
  onSave,
  onCancel,
}: ReplenishmentProposalsProps) {
  const t = useTranslations("siaReplenishment");
  const alerts = useTranslations("siaAlerts");
  const [params, setParams] = useSearchParams();
  const sku = params.get("sku");
  const store = params.get("store");
  const fromAlert = sku && store;
  const visible = fromAlert
    ? proposals.filter((p) => p.sku === sku && p.location_code === store)
    : proposals;
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const checkbox = (item: ProposalItem) =>
    ["PENDING", "DRAFT", "REJECTED"].includes(item.status) ? (
      <label className="mb-1 flex items-center gap-2 text-xs font-medium">
        <input
          type="checkbox"
          checked={selected.includes(item.id)}
          onChange={() => toggle(item.id)}
          disabled={saving}
          aria-label={`Chọn ${item.sku} tại ${item.location_code}`}
        />
        Chọn
      </label>
    ) : null;
  const number = (value: number) =>
    formatNum(value, Number.isInteger(value) ? 0 : 1);
  const stages: Record<string, [string, string, string]> = {
    APPROVED: ["mark_sent", "Xác nhận đã gửi", "mã đơn đã gửi nhà cung cấp"],
    SENT: ["mark_transit", "Xác nhận đang về", "mã vận đơn"],
    TRANSIT: ["mark_received", "Xác nhận đã nhận đủ", "mã phiếu nhập kho"],
  };
  const status = (proposal: ProposalItem) => (
    <Badge
      size="sm"
      color={
        proposal.status === "APPROVED"
          ? "success"
          : proposal.status === "PENDING"
            ? "warning"
            : proposal.status === "REJECTED"
              ? "error"
              : "light"
      }
    >
      {["DRAFT", "PENDING", "APPROVED", "REJECTED"].includes(proposal.status)
        ? t(`status.${proposal.status}`)
        : proposal.status_label}
    </Badge>
  );
  const priority = (proposal: ProposalItem) => (
    <Badge
      size="sm"
      color={
        proposal.urgency === "CRITICAL" || proposal.urgency === "HIGH"
          ? "error"
          : proposal.urgency === "MEDIUM"
            ? "warning"
            : "info"
      }
    >
      {["CRITICAL", "HIGH", "MEDIUM", "LOW"].includes(proposal.urgency)
        ? t(`priority.${proposal.urgency}`)
        : proposal.urgency}
    </Badge>
  );
  const actions = (proposal: ProposalItem, variant: string) => (
    <div className="flex flex-wrap gap-2 xl:flex-col xl:items-stretch">
      <Button
        type="button"
        variant="outline"
        size="xs"
        aria-label={t(
          expandedId === proposal.id ? "hideDetailsFor" : "detailsFor",
          { product: proposal.product_name },
        )}
        aria-expanded={expandedId === proposal.id}
        aria-controls={`proposal-details-${variant}-${proposal.id}`}
        disabled={saving}
        onClick={() => {
          setExpandedId(expandedId === proposal.id ? null : proposal.id);
          if (editing?.id === proposal.id) onCancel();
        }}
      >
        {expandedId === proposal.id ? t("hideDetails") : t("showDetails")}
      </Button>
      {onShipment && stages[proposal.status] && proposal.final_qty > 0 && (
        <Button
          type="button"
          size="xs"
          disabled={saving}
          onClick={() => {
            const [action, label, doc] = stages[proposal.status];
            const ref = window.prompt(
              label +
                " · " +
                proposal.location_code +
                " · " +
                proposal.sku +
                " · " +
                proposal.final_qty +
                " đơn vị. Nhập " +
                doc +
                ". Chỉ ghi nhận trạng thái, không gửi đơn hay thay đổi số tồn của kho.",
            );
            if (ref?.trim()) void onShipment(proposal, action, ref.trim());
          }}
        >
          {stages[proposal.status][1]}
        </Button>
      )}
      {canEdit && ["DRAFT", "REJECTED"].includes(proposal.status) && (
        <Button
          type="button"
          variant="outline"
          size="xs"
          disabled={saving}
          aria-label={t("editFor", { product: proposal.product_name })}
          onClick={() => {
            setExpandedId(proposal.id);
            onEdit(proposal);
          }}
        >
          {t("editQuantity")}
        </Button>
      )}
    </div>
  );
  const details = (proposal: ProposalItem, variant: string) => {
    const isEditing = editing?.id === proposal.id;
    const largeChange =
      isEditing &&
      Math.abs(Number(quantity) - proposal.suggested_qty) /
        Math.max(1, proposal.suggested_qty) >
        0.5;
    const quantityId = `proposal-quantity-${variant}-${proposal.id}`;
    const reasonId = `proposal-reason-${variant}-${proposal.id}`;
    return (
      <div
        id={`proposal-details-${variant}-${proposal.id}`}
        role="region"
        aria-label={t("detailsFor", { product: proposal.product_name })}
        className="space-y-4 text-xs break-words"
      >
        {isEditing && (
          <form noValidate onSubmit={onSave} className="space-y-3">
            <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
              {t("editQuantity")}
            </h4>
            <p className="text-slate-600 dark:text-slate-300">
              {t("editHelp")}
            </p>
            {error && (
              <p role="alert" className="text-rose-700 dark:text-rose-300">
                {error}
              </p>
            )}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor={quantityId}
                  className="mb-1 block font-semibold text-slate-700 dark:text-slate-200"
                >
                  {t("quantityInput")}
                </label>
                <input
                  id={quantityId}
                  type="number"
                  min={0}
                  step={1}
                  required
                  disabled={saving}
                  value={quantity}
                  onChange={(event) => onQuantityChange(event.target.value)}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 tabular-nums dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
                <p className="mt-1 text-slate-500 dark:text-slate-400">
                  {t("roundingRule", {
                    minimum: number(Math.max(1, proposal.moq)),
                    pack: number(Math.max(1, proposal.pack_size)),
                  })}
                </p>
              </div>
              <div>
                <label
                  htmlFor={reasonId}
                  className="mb-1 block font-semibold text-slate-700 dark:text-slate-200"
                >
                  {t("reasonInput")}
                </label>
                <input
                  id={reasonId}
                  type="text"
                  required
                  minLength={largeChange ? 12 : 4}
                  disabled={saving}
                  value={reason}
                  onChange={(event) => onReasonChange(event.target.value)}
                  placeholder={t("reasonPlaceholder")}
                  className="h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
                />
                <p className="mt-1 text-slate-500 dark:text-slate-400">
                  {t(largeChange ? "largeChangeHelp" : "reasonHelp")}
                </p>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="submit" size="sm" disabled={saving}>
                {t(saving ? "saving" : "saveQuantity")}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={saving}
                onClick={onCancel}
              >
                {t("cancel")}
              </Button>
            </div>
          </form>
        )}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="space-y-2">
            <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
              {t("whyHeading")}
            </h4>
            <p className="leading-relaxed text-slate-600 dark:text-slate-300">
              {t("stockExplanation", {
                stock: number(proposal.current_stock),
                incoming: number(proposal.in_transit_qty),
                threshold: number(proposal.rop),
              })}
            </p>
            <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-2 text-slate-600 dark:text-slate-300">
              <dt>{t("targetStock")}</dt>
              <dd className="text-end font-semibold tabular-nums">
                {t("units", { count: number(proposal.target_stock) })}
              </dd>
              <dt>{t("beforeRounding")}</dt>
              <dd className="text-end font-semibold tabular-nums">
                {t("units", { count: number(proposal.raw_needed_qty) })}
              </dd>
              <dt>{t("originalSuggestion")}</dt>
              <dd className="text-end font-semibold tabular-nums">
                {t("units", { count: number(proposal.suggested_qty) })}
              </dd>
              <dt>{t("currentOrder")}</dt>
              <dd className="text-end font-bold text-brand-600 tabular-nums dark:text-brand-400">
                {t("units", { count: number(proposal.final_qty) })}
              </dd>
            </dl>
            <p className="leading-relaxed text-slate-600 dark:text-slate-300">
              {t("roundingRule", {
                minimum: number(Math.max(1, proposal.moq)),
                pack: number(Math.max(1, proposal.pack_size)),
              })}
            </p>
            {proposal.planner_reason && (
              <p className="leading-relaxed text-slate-700 dark:text-slate-200">
                <strong>{t("adjustmentReason")}: </strong>
                {proposal.planner_reason}
              </p>
            )}
          </div>
          <div className="space-y-2">
            <h4 className="text-sm font-semibold text-slate-900 dark:text-white">
              {t("purchaseHeading")}
            </h4>
            <dl className="grid grid-cols-1 gap-2 text-slate-600 dark:text-slate-300">
              <div>
                <dt className="font-medium">{t("store")}</dt>
                <dd>
                  {proposal.location_name || proposal.location_code} ·{" "}
                  {proposal.location_code}
                </dd>
              </div>
              <div>
                <dt className="font-medium">{t("supplier")}</dt>
                <dd>
                  {proposal.supplier_name || proposal.supplier_code} ·{" "}
                  {proposal.supplier_code}
                </dd>
              </div>
              <div>
                <dt className="font-medium">{t("unitCost")}</dt>
                <dd className="tabular-nums">
                  {formatVnd(proposal.unit_cost)}
                </dd>
              </div>
              <div>
                <dt className="font-medium">{t("estimatedCost")}</dt>
                <dd className="font-semibold tabular-nums">
                  {formatVnd(proposal.total_value)}
                </dd>
              </div>
              <div>
                <dt className="font-medium">{t("expectedArrival")}</dt>
                <dd>
                  {proposal.expected_arrival_date
                    ? formatFullDate(proposal.expected_arrival_date)
                    : t("noArrivalDate")}
                </dd>
              </div>
            </dl>
            {proposal.manager_reason && (
              <p className="leading-relaxed text-slate-700 dark:text-slate-200">
                <strong>{t("reviewReason")}: </strong>
                {proposal.manager_reason}
              </p>
            )}
          </div>
        </div>
        <details className="border-t border-slate-200 pt-3 dark:border-slate-700">
          <summary className="cursor-pointer font-semibold text-slate-800 dark:text-slate-100">
            {t("technicalDetails")}
          </summary>
          <dl className="mt-3 grid grid-cols-1 gap-2 text-slate-600 sm:grid-cols-2 dark:text-slate-300">
            <div>
              <dt className="font-medium">{t("safetyStock")}</dt>
              <dd className="tabular-nums">
                {t("units", { count: number(proposal.safety_stock) })}
              </dd>
            </div>
            <div>
              <dt className="font-medium">{t("reorderPoint")}</dt>
              <dd className="tabular-nums">
                {t("units", { count: number(proposal.rop) })}
              </dd>
            </div>
            <div>
              <dt className="font-medium">{t("averageDemand")}</dt>
              <dd className="tabular-nums">
                {t("dailyUnits", { count: number(proposal.avg_daily_demand) })}
              </dd>
            </div>
            <div>
              <dt className="font-medium">{t("classification")}</dt>
              <dd>{proposal.abc_xyz}</dd>
            </div>
          </dl>
          {proposal.formula_note && (
            <p className="mt-3 leading-relaxed break-words text-slate-600 dark:text-slate-300">
              {proposal.formula_note}
            </p>
          )}
          {proposal.rounding_note && (
            <p className="mt-2 leading-relaxed text-slate-600 dark:text-slate-300">
              {proposal.rounding_note}
            </p>
          )}
          <h4 className="mt-3 font-semibold text-slate-900 dark:text-white">
            {t("historyHeading")}
          </h4>
          {proposal.history.length ? (
            <ul className="mt-2 space-y-2 text-slate-600 dark:text-slate-300">
              {proposal.history.map((item, index) => (
                <li key={index}>
                  <span className="tabular-nums">{item.at}</span> ·{" "}
                  <strong>{item.actor}</strong>: {businessText(item.note)}
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-slate-500 dark:text-slate-400">
              {t("emptyHistory")}
            </p>
          )}
        </details>
      </div>
    );
  };
  const quantityValue = (proposal: ProposalItem) => (
    <div>
      <strong className="text-base font-bold text-brand-600 tabular-nums dark:text-brand-400">
        {number(proposal.final_qty)}
      </strong>
      <span className="ms-1 text-xs text-slate-500 dark:text-slate-400">
        {t("unit")}
      </span>
      {proposal.adjusted_qty !== null && (
        <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
          {t("adjusted")}
        </p>
      )}
      {proposal.extreme_change_flag && (
        <p className="mt-1 text-[11px] text-amber-700 dark:text-amber-300">
          {t("largeChangeLabel")}
        </p>
      )}
    </div>
  );

  return (
    <SIAPaginatedSection
      key={fromAlert ? sku + "-" + store : "all"}
      rows={visible}
      toolbarExtra={
        fromAlert ? (
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span>
              {alerts("stock")} · {store} · {sku}
            </span>
            <Button
              size="xs"
              variant="outline"
              onClick={() => {
                const next = new URLSearchParams(params);
                next.delete("sku");
                next.delete("store");
                setParams(next, { replace: true });
                onCancel();
              }}
            >
              {alerts("showOrders")}
            </Button>
          </div>
        ) : null
      }
      searchThreshold={0}
      searchPlaceholder={t("searchPlaceholder")}
    >
      {(pageProposals) =>
        pageProposals.length === 0 ? (
          <p className="rounded-lg border border-dashed border-slate-200 p-6 text-center text-sm text-slate-600 dark:border-slate-700 dark:text-slate-300">
            {fromAlert ? alerts("noProposal") : t("emptyProposals")}
          </p>
        ) : (
          <>
            <div className="hidden overflow-x-auto rounded-lg border border-slate-200 xl:block dark:border-slate-800">
              <table className="w-full min-w-[980px] text-xs [&_td]:px-2 [&_th]:px-2">
                <thead>
                  <tr>
                    <th className="text-start">{t("product")}</th>
                    <th className="text-start">{t("destinationSupplier")}</th>
                    <th className="text-end">{t("inventory")}</th>
                    <th className="text-end">{t("orderQuantity")}</th>
                    <th className="text-end">{t("estimatedCost")}</th>
                    <th className="text-center">{t("approvalStatus")}</th>
                    <th className="text-end">{t("actions")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {pageProposals.map((proposal) => (
                    <Fragment key={proposal.id}>
                      <tr
                        data-proposal-row={proposal.id}
                        className={
                          expandedId === proposal.id
                            ? "bg-brand-50/50 dark:bg-brand-500/10"
                            : undefined
                        }
                      >
                        <td className="max-w-56 min-w-44">
                          {checkbox(proposal)}
                          <strong className="block font-semibold text-slate-900 dark:text-white">
                            {proposal.product_name}
                          </strong>
                          <span className="mt-1 block font-mono text-[11px] break-all text-slate-500 dark:text-slate-400">
                            {proposal.sku}
                          </span>
                          <div className="mt-1.5">{priority(proposal)}</div>
                        </td>
                        <td className="max-w-48 min-w-36">
                          <strong className="block font-medium">
                            {proposal.location_name || proposal.location_code}
                          </strong>
                          <p className="mt-1 text-[11px] leading-relaxed text-slate-500 dark:text-slate-400">
                            {t("supplierName", {
                              supplier:
                                proposal.supplier_name ||
                                proposal.supplier_code,
                            })}
                          </p>
                        </td>
                        <td className="min-w-28 text-end whitespace-nowrap tabular-nums">
                          <strong>
                            {t("currentStock", {
                              count: number(proposal.current_stock),
                            })}
                          </strong>
                          <p className="mt-1 text-slate-500 dark:text-slate-400">
                            {t("incomingStock", {
                              count: number(proposal.in_transit_qty),
                            })}
                          </p>
                          <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                            {t("thresholdValue", {
                              count: number(proposal.rop),
                            })}
                          </p>
                        </td>
                        <td className="min-w-24 text-end">
                          {quantityValue(proposal)}
                        </td>
                        <td className="text-end font-semibold whitespace-nowrap tabular-nums">
                          {formatVnd(proposal.total_value)}
                        </td>
                        <td className="text-center whitespace-nowrap">
                          {status(proposal)}
                        </td>
                        <td className="min-w-28">
                          {actions(proposal, "table")}
                        </td>
                      </tr>
                      {expandedId === proposal.id && (
                        <tr className="bg-slate-50/80 dark:bg-slate-800/35">
                          <td colSpan={7} className="p-4">
                            {details(proposal, "table")}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:hidden">
              {pageProposals.map((proposal) => (
                <article
                  key={proposal.id}
                  data-proposal-card={proposal.id}
                  className="flex min-w-0 flex-col gap-3 rounded-lg border border-slate-200 p-3 dark:border-slate-700"
                >
                  <div>
                    {checkbox(proposal)}
                    <h4 className="text-sm font-semibold break-words text-slate-900 dark:text-white">
                      {proposal.product_name}
                    </h4>
                    <p className="mt-1 font-mono text-xs break-all text-slate-500 dark:text-slate-400">
                      {proposal.sku}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {priority(proposal)}
                    {status(proposal)}
                  </div>
                  <dl className="grid grid-cols-2 gap-3 text-xs text-slate-600 dark:text-slate-300">
                    <div className="col-span-2">
                      <dt>{t("store")}</dt>
                      <dd className="mt-1 font-medium text-slate-900 dark:text-white">
                        {proposal.location_name || proposal.location_code}
                      </dd>
                    </div>
                    <div className="col-span-2">
                      <dt>{t("supplier")}</dt>
                      <dd className="mt-1 font-medium text-slate-900 dark:text-white">
                        {proposal.supplier_name || proposal.supplier_code}
                      </dd>
                    </div>
                    <div>
                      <dt>{t("inventory")}</dt>
                      <dd className="mt-1 tabular-nums">
                        {t("currentStock", {
                          count: number(proposal.current_stock),
                        })}
                        <br />
                        {t("incomingStock", {
                          count: number(proposal.in_transit_qty),
                        })}
                      </dd>
                    </div>
                    <div>
                      <dt>{t("orderQuantity")}</dt>
                      <dd className="mt-1">{quantityValue(proposal)}</dd>
                    </div>
                    <div className="col-span-2">
                      <dt>{t("estimatedCost")}</dt>
                      <dd className="mt-1 font-semibold text-slate-900 tabular-nums dark:text-white">
                        {formatVnd(proposal.total_value)}
                      </dd>
                    </div>
                  </dl>
                  <div className="mt-auto">{actions(proposal, "card")}</div>
                  {expandedId === proposal.id && (
                    <div className="border-t border-slate-200 pt-3 dark:border-slate-700">
                      {details(proposal, "card")}
                    </div>
                  )}
                </article>
              ))}
            </div>
          </>
        )
      }
    </SIAPaginatedSection>
  );
}

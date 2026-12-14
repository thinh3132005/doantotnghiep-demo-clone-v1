import { useEffect, useState } from "react";
import { Gift, ChevronRight } from "lucide-react";
import { apiRequest } from "../api/client";
import type { Customer, AiCustomerSegment } from "../types";
import { formatDateTime, formatVND } from "../utils/format";
import { Modal } from "./Modal";

type Activity = {
  kind: "SALE" | "RETURN";
  code: string;
  created_at: string;
  earned?: number;
  used?: number;
  invoice_code?: string;
  change: number;
  amount: number;
};
const amountByPoints = (n: number) => Math.max(0, Math.floor(n / 10)) * 1000;

export function MemberSummary({
  customers,
  onFilter,
  only,
}: {
  customers: Customer[];
  onFilter: () => void;
  only: boolean;
}) {
  const [help, setHelp] = useState(false);
  const enough = customers.filter((c) => c.points >= 10).length;
  return (
    <>
      <div className="flex items-center justify-between flex-wrap gap-3 bg-white border border-slate-200 rounded-2xl p-4 shadow-xs">
        <div className="flex gap-3 items-center">
          <span className="bg-teal-50 text-teal-700 p-2.5 rounded-xl">
            <Gift size={22} />
          </span>
          <div>
            <h2 className="font-semibold text-sm">Điểm thành viên</h2>
            <p className="text-xs text-slate-600 mt-1">10.000đ tích 1 điểm · 10 điểm đổi 1.000đ</p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs font-semibold">
          <button
            type="button"
            aria-pressed={only}
            onClick={onFilter}
            className={
              "rounded-lg px-3 py-2.5 " + (only ? "bg-teal-700 text-white" : "bg-teal-50 text-teal-800")
            }
          >
            Đủ 10 điểm ({enough})
          </button>
          <button
            type="button"
            className="inline-flex items-center text-teal-700 hover:underline"
            onClick={() => setHelp(true)}
          >
            Cách xếp hạng & đổi điểm
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
      <Modal open={help} onClose={() => setHelp(false)} title="Cách xếp hạng & đổi điểm">
        <div className="space-y-4 text-sm leading-relaxed">
          <p>
            Hạng tính theo số đơn hoàn thành và tổng giá trị sau giảm, trừ hàng trả. Đơn hủy, đơn đã trả hết
            và đơn giá trị 0 được loại khỏi phép tính.
          </p>
          <dl className="divide-y divide-slate-100">
            {[
              ["Khách VIP", "Từ 5 đơn hoặc tổng mua từ 2.000.000đ."],
              ["Trung thành", "Từ 2 đơn hoặc tổng mua từ 500.000đ, chưa đạt VIP."],
              ["Tiềm năng", "Có 1 đơn và tổng mua dưới 500.000đ."],
              ["Khách mới", "Chưa có đơn hợp lệ."],
              ["Cần chăm sóc", "Đã mua nhưng quá 45 ngày chưa quay lại. Vẫn giữ hạng mua hàng."],
            ].map(([title, body]) => (
              <div key={title} className="py-2 grid sm:grid-cols-[9rem_1fr]">
                <dt className="font-semibold">{title}</dt>
                <dd>{body}</dd>
              </div>
            ))}
          </dl>
          <div className="rounded-xl bg-teal-50 text-teal-950 p-4 space-y-2">
            <p>
              Trên mỗi đơn, cứ đủ 10.000đ thực thu sau giảm được 1 điểm. Phần lẻ không chuyển sang đơn sau.
            </p>
            <p>
              Đổi theo bội 10 điểm, mỗi 10 điểm giảm 1.000đ. Hạn mức là mức thấp nhất giữa số điểm hiện có, 5%
              tiền hàng và mức giữ lại ít nhất 80% lãi gộp của từng mặt hàng. Làm tròn xuống theo 1.000đ.
            </p>
            <p>
              Không cộng dồn ưu đãi, không dùng cho đơn ghi nợ hoặc giỏ có hàng thiếu giá vốn hay không có
              lãi. Khi trả hàng, hệ thống hoàn điểm đã dùng theo tỷ lệ và tính lại điểm tích. Số dư có thể âm
              nếu điểm đã tiêu.
            </p>
          </div>
        </div>
      </Modal>
    </>
  );
}

export function MemberDetail({
  customer,
  segment,
  close,
}: {
  customer: Customer;
  segment?: AiCustomerSegment;
  close: () => void;
}) {
  const [history, setHistory] = useState<Activity[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    apiRequest<{ events: Activity[] }>("/api/rewards/" + customer.id + "/history", {
      signal: controller.signal,
    })
      .then((data) => {
        if (!controller.signal.aborted) setHistory(data.events);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [customer.id, customer.points, customer.total_spent]);
  const balance = customer.points;
  const missing = 10 - (Math.max(0, balance) % 10) + Math.max(0, -balance);
  const target = segment?.next_tier;
  return (
    <Modal open onClose={close} title={customer.name + " · " + customer.code}>
      <div className="space-y-4 text-sm">
        <div className="rounded-xl bg-teal-800 text-white p-4 space-y-3">
          <div className="flex justify-between gap-3 flex-wrap">
            <div>
              <p className="text-xs text-teal-100">Số dư</p>
              <strong className="text-xl">{balance} điểm</strong>
            </div>
            <div>
              <p className="text-xs text-teal-100">Quy đổi theo số dư</p>
              <strong className="text-xl">{formatVND(amountByPoints(balance))}</strong>
            </div>
          </div>
          <progress className="w-full h-2 accent-teal-300" value={Math.max(0, balance) % 10} max={10} />
          <p className="text-xs">
            Thêm {missing} điểm để tăng mức đổi thêm 1.000đ. Số tiền giảm thực tế tùy giỏ hàng tại POS.
          </p>
        </div>
        {segment ? (
          <div className="space-y-1.5">
            <p className="font-semibold">
              {segment.tier_label}
              {segment.segment === "AT_RISK" ? " · Cần chăm sóc" : ""}
            </p>
            <p>
              {segment.frequency} đơn hợp lệ · {formatVND(segment.monetary)}
              {segment.frequency > 0
                ? " · Lần cuối " +
                  (segment.recency_days === 0 ? "hôm nay" : segment.recency_days + " ngày trước")
                : ""}
            </p>
            <p className="text-slate-600">{segment.tier_reason}</p>
            {segment.gross_amount != null && (
              <div className="rounded-xl bg-slate-50 p-3 space-y-1.5 text-xs tabular-nums">
                <div className="flex justify-between"><span>Giá trị sau giảm giá</span>{formatVND(segment.gross_amount)}</div>
                <div className="flex justify-between"><span>Hàng trả đã xác nhận</span>− {formatVND(segment.returned_amount ?? 0)}</div>
                <div className="flex justify-between border-t pt-2 font-semibold"><span>Giá trị xét hạng</span>{formatVND(segment.monetary)}</div>
                {!!segment.fully_returned && <p>Đã loại {segment.fully_returned} đơn trả hết khỏi số lần mua.</p>}
                <p className="text-slate-500">Phiếu chờ Kho nhận hàng chưa làm giảm hạng. Đổi điểm không trực tiếp làm mất hạng.</p>
              </div>
            )}
            <p className="text-teal-800">
              {segment.tier === "VIP"
                ? "Đã đạt hạng cao nhất."
                : segment.tier === "NEW"
                  ? "Mua đơn đầu tiên để bắt đầu xếp hạng."
                  : target ? `Còn ${target.orders_left} đơn hoặc ${formatVND(target.amount_left)} để đạt hạng ${target.label}.` : null}
            </p>
            <p className="text-xs text-slate-500">
              {segment.action_hint}{" "}
              {segment.frequency > 0 && <span>Điểm RFM {segment.rfm_score}/100 dựa trên lần mua gần nhất, số đơn và giá trị mua so với khách cùng cửa hàng. Điểm này không dùng để đổi thưởng. </span>}
              {segment.peer_count != null &&
                `Có ${segment.peer_count} khách khác có hành vi mua tương tự theo K-Means.`}
            </p>
          </div>
        ) : (
          <p>Chưa tải được hạng mua hàng.</p>
        )}
        <h3 className="font-semibold">Lịch sử điểm gần đây</h3>
        <div className="divide-y divide-slate-100">
          {history?.map((item) => (
            <div key={item.kind + item.code} className="py-2 flex justify-between gap-2 items-center">
              <div>
                <p className="font-medium">
                  {item.code} · {formatVND(item.amount)}
                </p>
                <p className="text-xs text-slate-500">
                  {formatDateTime(item.created_at)} ·{" "}
                  {item.kind === "SALE"
                    ? `Tích ${item.earned}, dùng ${item.used}`
                    : "Trả hàng từ " + item.invoice_code}
                </p>
              </div>
              <strong className={item.change < 0 ? "text-amber-700" : "text-teal-700"}>
                {item.change > 0 ? "+" : ""}
                {item.change} điểm
              </strong>
            </div>
          ))}
          {failed
            ? "Không tải được lịch sử điểm."
            : !history
              ? "Đang tải…"
              : history.length === 0
                ? "Chưa có giao dịch ghi nhận điểm."
                : null}
        </div>
        <p className="text-xs text-slate-500">
          Tối đa 30 giao dịch có dữ liệu điểm. Không gồm đơn hủy và số dư có trước khi hệ thống ghi nhận điểm
          theo hóa đơn.
        </p>
      </div>
    </Modal>
  );
}

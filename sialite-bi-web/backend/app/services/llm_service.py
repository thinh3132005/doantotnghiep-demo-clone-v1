"""Hybrid LLM Text-to-View-SQL (Gemini / OpenAI) + `sqlglot` AST Guardrail + Offline Fallback."""

from __future__ import annotations

from datetime import date
import json
import os
import re
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

from ..sql_views import validate_readonly_view_sql

VIEW_SCHEMA_PROMPT = """
Bạn là chuyên gia phân tích dữ liệu bán lẻ MartVi Insight. Nhiệm vụ: dịch câu hỏi tiếng Việt sang DUY NHẤT 1 câu lệnh SELECT chỉ đọc trên 5 SQL View sau:

1. v_sales_daily(sale_date, store_code, location_code, store_name, location_id, sku, product_name, category_name, abc_class, xyz_class, orders_count, quantity_sold, gross_revenue, discount_amount, net_revenue, cogs, gross_profit, return_quantity, source_kind)
2. v_inventory_daily(snapshot_date, location_code, store_name, location_id, sku, product_name, category_name, abc_class, xyz_class, opening_stock, quantity_in, quantity_out, closing_stock, in_transit_qty, unit_cost, inventory_value, expiring_soon_qty, stockout_flag, source_kind)
3. v_replenishment_proposals(proposal_code, cycle_date, location_code, store_name, location_id, sku, product_name, supplier_code, supplier_name, abc_class, xyz_class, current_stock, in_transit_qty, safety_stock, rop, suggested_qty, final_qty, total_value, urgency, status, source_kind)
4. v_anomalies(event_date, location_code, store_name, location_id, category_name, anomaly_kind, severity, actual_value, expected_value, deviation_pct, feedback, explanation, source_kind)
5. v_product_catalog(product_id, sku, product_name, category_name, abc_class, xyz_class, supplier_code, supplier_name, lead_time_days, moq, pack_size, default_unit_price, default_unit_cost)

Quy tắc bắt buộc:
- Giữ nguyên bí danh cột chuẩn (sale_date, store_code, location_code, sku, product_name, category_name, net_revenue, gross_profit, gross_margin_pct, quantity_sold, orders_count, closing_stock, inventory_value, current_stock, rop, final_qty, total_value).
- Nếu yêu cầu xóa/sửa dữ liệu, đọc mật khẩu, hỏi ngoài nghiệp vụ bán hàng – tồn kho, hoặc hỏi cửa hàng ngoài danh sách được phép: trả về {"blocked": true, "message": "Lý do từ chối lịch sự bằng tiếng Việt"}.
- Ngược lại trả về JSON hợp lệ:
{
  "blocked": false,
  "sql": "SELECT ... FROM v_... LIMIT 50",
  "chart_type": "bar" | "area" | "donut",
  "x_key": "tên_cột_trục_x",
  "y_key": "tên_cột_giá_trị_số",
  "unit": "VNĐ" | "đơn vị" | "%",
  "title": "Tiêu đề biểu đồ tiếng Việt",
  "understood": {
    "chỉ_số": "...",
    "thời_gian": "...",
    "phạm_vi_cửa_hàng": "...",
    "giả_định": "..."
  }
}
""".strip()


def active_llm_provider() -> str | None:
    if os.getenv("GEMINI_API_KEY", "").strip():
        return "gemini"
    if os.getenv("OPENAI_API_KEY", "").strip():
        return "openai"
    return None


def _call_llm_text(system_prompt: str, user_prompt: str, timeout_sec: float = 20.0) -> str | None:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 900},
        }
        req = urllib_request.Request(
            url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            cands = body.get("candidates") or []
            if cands:
                parts = cands[0].get("content", {}).get("parts") or []
                return "".join(str(p.get("text", "")) for p in parts).strip()
        except (URLError, HTTPError, TimeoutError, ValueError, KeyError):
            return None

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        base_url = (os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1") or "").rstrip("/")
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
        payload = {
            "model": model,
            "temperature": 0.1,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib_request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {openai_key}"},
        )
        try:
            with urllib_request.urlopen(req, timeout=timeout_sec) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            choices = body.get("choices") or []
            if choices:
                return str(choices[0].get("message", {}).get("content", "")).strip()
        except (URLError, HTTPError, TimeoutError, ValueError, KeyError):
            return None

    return None


def _extract_json(raw_text: str) -> dict[str, Any] | None:
    if not raw_text:
        return None
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_text.strip(), flags=re.IGNORECASE)
    s, e = cleaned.find("{"), cleaned.rfind("}")
    if s == -1 or e <= s:
        return None
    try:
        obj = json.loads(cleaned[s : e + 1])
        return obj if isinstance(obj, dict) else None
    except ValueError:
        return None


def try_llm_nlq_to_sql(
    question: str,
    *,
    allowed_locations: list[dict[str, Any]],
    all_known_store_codes: list[str],
    conversation_context: dict[str, Any] | None,
    anchor_date: date,
    source_kind: str,
) -> dict[str, Any] | None:
    if active_llm_provider() is None:
        return None

    allowed_codes = [loc["code"] for loc in allowed_locations]
    disallowed_codes = sorted(set(all_known_store_codes) - set(allowed_codes))
    base_prompt = (
        f"Ngày dữ liệu hiện tại: {anchor_date.isoformat()}\n"
        f"Nguồn dữ liệu (source_kind): '{source_kind}'\n"
        f"Cửa hàng ĐƯỢC PHÉP xem: {', '.join(allowed_codes)}\n"
        f"Cửa hàng NGOÀI QUYỀN: {', '.join(disallowed_codes) or 'Không có'}\n"
        f"Ngữ cảnh câu hỏi trước: {json.dumps(conversation_context or {}, ensure_ascii=False)}\n"
        f"Câu hỏi: {question}"
    )

    last_err = ""
    for attempt in range(2):
        prompt = base_prompt if attempt == 0 else f"{base_prompt}\nSửa lỗi SQL lần trước: {last_err}"
        parsed = _extract_json(_call_llm_text(VIEW_SCHEMA_PROMPT, prompt) or "")
        if not parsed:
            last_err = "JSON không hợp lệ."
            continue
        if parsed.get("blocked") is True:
            return {
                "blocked": True,
                "message": str(parsed.get("message") or "Yêu cầu nằm ngoài phạm vi phân quyền."),
                "understood": {"trạng_thái": "Từ chối truy vấn"},
                "engine": "llm",
            }
        try:
            validated_sql = validate_readonly_view_sql(str(parsed.get("sql") or ""))
        except ValueError as err:
            last_err = str(err)
            continue

        understood = parsed.get("understood") if isinstance(parsed.get("understood"), dict) else {}
        return {
            "blocked": False,
            "intent": "llm_sql",
            "sql": validated_sql,
            "params": [],
            "chart_meta": {
                "chart_type": str(parsed.get("chart_type") or "bar"),
                "x_key": str(parsed.get("x_key") or "location_code"),
                "y_key": str(parsed.get("y_key") or "net_revenue"),
                "unit": str(parsed.get("unit") or "VNĐ"),
                "title": str(parsed.get("title") or "Kết quả truy vấn số liệu"),
            },
            "understood": {str(k): str(v) for k, v in understood.items()},
            "next_context": {
                "last_question": question,
                "loc_ids": [loc["id"] for loc in allowed_locations],
            },
            "engine": "llm",
        }
    return None


def try_llm_grounded_summary(question: str, rows: list[dict[str, Any]], lang: str = "vi") -> str | None:
    if active_llm_provider() is None or not rows:
        return None
    if lang == "en":
        sys_msg = (
            "You are a retail analytics specialist. Write a concise English answer (2-3 sentences), "
            "using ONLY the exact numbers from the JSON query result below — never invent numbers. "
            "Format currency clearly in VND (e.g., 500,012,000 VND)."
        )
    else:
        sys_msg = (
            "Bạn là chuyên viên phân tích dữ liệu bán lẻ. Viết câu trả lời tiếng Việt ngắn gọn (2–3 câu), "
            "chỉ dùng chính xác số liệu trong JSON kết quả truy vấn bên dưới, tuyệt đối không bịa số. "
            "Mọi số tiền định dạng số nguyên đầy đủ có dấu chấm phân tách và hậu tố VNĐ (ví dụ: 500.012.000 VNĐ), không viết tắt tr hay tỷ."
        )
    usr_msg = f"Question: {question}\nRows ({len(rows)}): {json.dumps(rows[:15], ensure_ascii=False)}"
    txt = _call_llm_text(sys_msg, usr_msg, timeout_sec=6.0)
    return txt.strip() if txt else None


_CONCEPTUAL_PATTERNS = (
    "là gì",
    "la gi",
    "nghĩa là gì",
    "nghia la gi",
    "khái niệm",
    "khai niem",
    "giải thích",
    "giai thich",
    "công thức",
    "cong thuc",
    "cách tính",
    "cach tinh",
    "tại sao",
    "tai sao",
    "làm sao",
    "lam sao",
    "hướng dẫn",
    "huong dan",
    "xin chào",
    "xin chao",
    "chào",
    "chao",
    "hello",
    "hi ",
    "hey",
    "alo",
    "cảm ơn",
    "cam on",
    "thank",
    "tạm biệt",
    "tam biet",
    "bạn là ai",
    "ban la ai",
    "bạn làm được gì",
    "ban lam duoc gi",
    "giúp tôi",
    "giup toi",
    "giúp mình",
    "giup minh",
    "what is",
    "what's",
    "explain",
    "meaning of",
    "define ",
    "formula",
    "how to",
    "how do i",
    "who are you",
    "what can you do",
)

_DATA_SIGNAL_PATTERNS = (
    "hôm qua",
    "hom qua",
    "hôm nay",
    "hom nay",
    "tuần trước",
    "tuan truoc",
    "tuần này",
    "tuan nay",
    "tháng này",
    "thang nay",
    "tháng trước",
    "thang truoc",
    "top ",
    "bao nhiêu",
    "bao nhieu",
    "danh sách",
    "danh sach",
    "ch01",
    "ch02",
    "ch03",
    "ch04",
    "ch05",
    "pos_",
    "ncc0",
    "sp0",
    "90 ngày",
    "30 ngày",
    "cao nhất",
    "thấp nhất",
)

_METRIC_OR_DATA_KEYWORDS = (
    "doanh thu",
    "dt ",
    "lợi nhuận",
    "loi nhuan",
    "giá vốn",
    "gia von",
    "tồn kho",
    "ton kho",
    "bán chạy",
    "ban chay",
    "bán được",
    "ban duoc",
    "hết hàng",
    "het hang",
    "sắp hết",
    "sap het",
    "đặt hàng",
    "dat hang",
    "nhập hàng",
    "nhap hang",
    "bất thường",
    "bat thuong",
    "cảnh báo",
    "canh bao",
    "dự báo",
    "du bao",
    "sku",
    "sản phẩm",
    "san pham",
    "mặt hàng",
    "mat hang",
    "ngành hàng",
    "nganh hang",
    "cửa hàng",
    "cua hang",
    "nhà cung cấp",
    "nha cung cap",
    "ncc",
    "ch0",
    "pos_",
    "sp0",
    "top ",
    "bao nhiêu",
    "bao nhieu",
    "thống kê",
    "thong ke",
    "báo cáo",
    "bao cao",
    "revenue",
    "profit",
    "margin",
    "inventory",
    "stock",
    "stockout",
    "best seller",
    "best selling",
    "top selling",
    "forecast",
    "anomaly",
    "alert",
    "replenishment",
    "order",
    "product",
    "category",
    "store",
    "supplier",
    "sales",
)


def is_conceptual_or_general_question(question: str) -> bool:
    q = f" {question.strip().lower()} "
    if any(tok in q for tok in ("drop ", "delete ", "update ", "insert ", "select ", "password", "mật khẩu")):
        return False
    has_concept = any(p in q for p in _CONCEPTUAL_PATTERNS)
    has_data = any(p in q for p in _DATA_SIGNAL_PATTERNS)
    if has_concept and not has_data:
        return True
    has_metric = any(k in q for k in _METRIC_OR_DATA_KEYWORDS)
    if not has_metric and not has_data:
        return True
    return False


def answer_general_or_conceptual_question(question: str, lang: str = "vi") -> tuple[str, str]:
    """Answer conceptual/general retail & BI questions using real LLM (Gemini/OpenAI) if configured, with smart bilingual fallback."""
    is_en = str(lang or "vi").strip().lower().startswith("en")
    provider = active_llm_provider()
    if provider is not None:
        if is_en:
            sys_msg = (
                "You are the AI Assistant of the MartVi Insight retail & inventory analytics platform. "
                "Reply in clear, natural, friendly English (concise, direct — never invent revenue numbers when the user didn't ask for them). "
                "If the user greets you (e.g., 'Hello', 'Hi'), greet them warmly in 1-2 sentences and ask how you can help. "
                "If the user asks a retail/inventory concept (inventory, DOH, ABC/XYZ, ROP, Safety Stock, turnover, gross margin), explain clearly in 3-5 sentences."
            )
        else:
            sys_msg = (
                "Bạn là Trợ lý AI của hệ thống quản trị bán lẻ và tồn kho MartVi Insight. "
                "Trả lời bằng tiếng Việt tự nhiên, ngắn gọn, thân thiện, đi thẳng vào câu hỏi (không lan man, không tự bịa số liệu doanh thu khi người dùng không hỏi). "
                "Nếu người dùng chào hỏi (ví dụ 'Chào bạn', 'Hello'), chỉ cần chào lại thân thiện trong 1-2 câu và hỏi họ cần tra cứu gì. "
                "Nếu người dùng hỏi khái niệm (tồn kho, DOH, ABC/XYZ, ROP, Safety Stock, vòng quay kho, lợi nhuận gộp...), "
                "giải thích rõ ràng, dễ hiểu trong 3-5 câu."
            )
        ai_text = _call_llm_text(sys_msg, question, timeout_sec=20.0)
        if ai_text:
            return ai_text, ""

    q = question.strip().lower()
    if any(k in q for k in ("tồn kho", "ton kho", "inventory")):
        if is_en:
            return (
                "Inventory refers to all goods currently held by a store or warehouse ready for sale. "
                "Effective inventory management balances two risks: stockouts (lost revenue) and overstocking (tied-up capital or spoilage). "
                "In MartVi Insight, you can track closing stock, inventory value, turnover, and Days on Hand (DOH) — or ask directly, e.g., 'How many Class A SKUs are low on stock?'."
            ), ""
        return (
            "Tồn kho (Inventory) là toàn bộ hàng hóa mà cửa hàng hoặc kho trung tâm đang lưu giữ tại một thời điểm để sẵn sàng bán cho khách hàng. "
            "Trong bán lẻ, quản lý tồn kho tốt giúp tránh 2 rủi ro: thiếu hàng gây mất doanh thu (stockout) và tồn quá nhiều gây chôn vốn hoặc hết hạn sử dụng. "
            "Trên MartVi Insight, bạn có thể theo dõi số lượng tồn, giá trị vốn tồn kho, vòng quay kho và số ngày đủ bán (DOH) — hoặc hỏi trực tiếp tôi ví dụ: 'Bao nhiêu SKU nhóm A đang sắp hết hàng?'."
        ), ""
    if any(k in q for k in ("doh", "ngày đủ bán", "tuổi kho", "days on hand")):
        if is_en:
            return (
                "DOH (Days of Inventory on Hand) measures how many days current inventory can sustain sales demand. "
                "Formula: DOH = Current Inventory / Average Daily Demand. "
                "When DOH falls below the supplier's lead time, the SKU faces stockout risk and should be reordered."
            ), ""
        return (
            "DOH (Days of Inventory on Hand — Số ngày đủ bán) cho biết lượng tồn kho hiện tại có thể đáp ứng nhu cầu bán hàng trong bao nhiêu ngày nữa. "
            "Công thức: DOH = Tồn kho hiện tại / Nhu cầu bán trung bình mỗi ngày. "
            "Nếu DOH nhỏ hơn thời gian giao hàng của nhà cung cấp (Lead time), sản phẩm có nguy cơ đứt hàng và cần đặt bổ sung ngay."
        ), ""
    if "abc" in q or "xyz" in q:
        if is_en:
            return (
                "ABC/XYZ analysis classifies SKUs along two dimensions: "
                "ABC ranks items by revenue contribution (Class A ~80%, B ~15%, C ~5%); "
                "XYZ ranks items by demand stability (X stable & predictable, Y moderate variation, Z erratic). "
                "AX items are core revenue drivers that deserve the highest service levels and safety stock priority."
            ), ""
        return (
            "Phân tích ABC/XYZ là phương pháp phân nhóm hàng hóa theo 2 chiều: "
            "ABC phân loại theo mức đóng góp doanh thu (Nhóm A chiếm ~80% doanh thu, B ~15%, C ~5%); "
            "XYZ phân loại theo độ ổn định nhu cầu (X ổn định dễ dự báo, Y biến động vừa, Z thất thường). "
            "Nhóm AX là hàng chủ lực cần ưu tiên giữ tồn kho an toàn cao nhất."
        ), ""
    if any(k in q for k in ("rop", "safety stock", "tồn kho an toàn", "đặt hàng lại", "reorder point")):
        if is_en:
            return (
                "Safety Stock (SS) is buffer inventory held to prevent stockouts during demand spikes or supplier delays. "
                "Reorder Point (ROP = Average Daily Demand × Lead Time + SS) is the threshold that triggers a replenishment proposal."
            ), ""
        return (
            "Tồn kho an toàn (Safety Stock - SS) là lượng hàng dự phòng để chống đứt hàng khi nhu cầu tăng đột biến hoặc nhà cung cấp giao chậm. "
            "Điểm đặt hàng lại (ROP = Nhu cầu trung bình ngày × Thời gian giao hàng + SS) là mốc tồn kho mà khi chạm tới, hệ thống sẽ đề xuất đặt nhập hàng mới."
        ), ""
    if "vòng quay" in q or "turnover" in q:
        if is_en:
            return (
                "Inventory Turnover measures how quickly inventory is sold and replaced over a period: COGS / Average Inventory Value. "
                "Higher turnover generally indicates faster-moving stock and healthier cash flow."
            ), ""
        return (
            "Vòng quay hàng tồn kho (Inventory Turnover) đo lường tốc độ tiêu thụ hàng hóa trong một kỳ, tính bằng: Giá vốn hàng bán / Giá trị tồn kho bình quân. "
            "Vòng quay càng cao chứng tỏ hàng bán càng nhanh, ít bị ứ đọng vốn."
        ), ""
    if any(k in q for k in ("lợi nhuận", "biên lãi", "margin", "gross profit")):
        if is_en:
            return (
                "Gross Profit = Net Revenue − Cost of Goods Sold (COGS). "
                "Gross Margin (%) = (Gross Profit / Net Revenue) × 100%, measuring profitability per unit of sales."
            ), ""
        return (
            "Lợi nhuận gộp = Doanh thu thuần − Giá vốn hàng bán (COGS). "
            "Biên lợi nhuận gộp (%) = (Lợi nhuận gộp / Doanh thu thuần) × 100%, giúp đánh giá hiệu quả sinh lời trên từng đồng doanh thu."
        ), ""
    if any(k in q for k in ("xin chào", "xin chao", "chào", "chao", "hello", "hi", "hey", "alo", "who are you", "what can you do", "help", "bạn là ai", "làm được gì", "hướng dẫn")):
        if is_en:
            return (
                "Hello! I'm the MartVi Insight AI Assistant. I can help you: "
                "(1) Query live store revenue, profit, inventory, top-selling SKUs, and replenishment proposals; "
                "(2) Explain retail analytics metrics (Inventory, DOH, ABC/XYZ, ROP, Turnover, Gross Margin). "
                "Feel free to ask any question or pick a suggested prompt below!"
            ), ""
        return (
            "Xin chào! Tôi là Trợ lý AI của hệ thống MartVi Insight. Tôi có thể giúp bạn: "
            "(1) Tra cứu trực tiếp số liệu doanh thu, lợi nhuận, tồn kho, top sản phẩm bán chạy, đề xuất đặt hàng từ dữ liệu thật của cửa hàng; "
            "(2) Giải thích các khái niệm và chỉ số quản trị bán lẻ (tồn kho, DOH, ABC/XYZ, ROP, vòng quay kho...). "
            "Hãy nhập câu hỏi bất kỳ hoặc chọn một câu gợi ý bên dưới!"
        ), ""

    if is_en:
        return (
            "I don't have enough context for that question yet. Try asking more specifically about revenue, gross profit, inventory, best-selling products, or retail KPIs."
        ), ""
    return (
        "Tôi chưa có đủ thông tin để trả lời câu hỏi này. Bạn có thể hỏi cụ thể hơn về doanh thu, lợi nhuận, tồn kho, sản phẩm bán chạy hoặc các chỉ số quản trị bán lẻ."
    ), ""

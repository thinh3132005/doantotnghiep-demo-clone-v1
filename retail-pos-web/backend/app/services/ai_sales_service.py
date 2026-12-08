"""AI & Machine Learning Engine for RetailPro Counter POS & Orders (5174 / 8010).

4 integrated AI/ML capabilities scoped strictly per store (`owner_id`):
1. Cross-sell Recommendation: Market Basket Association Rules (Support/Confidence/Lift)
   + scikit-learn TF-IDF Cosine Similarity hybrid.
2. Natural-Language / Voice Order Builder: Gemini LLM structured extraction +
   Vietnamese NLP & TF-IDF fuzzy matching fallback.
3. Customer Segmentation: RFM (Recency, Frequency, Monetary) + scikit-learn StandardScaler
   & K-Means Clustering.
4. Order & Return Anomaly Detection: scikit-learn IsolationForest + statistical Z-score
   and loss-prevention risk rules.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
import json
import math
import os
import re
import unicodedata
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

import numpy as np
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.preprocessing import StandardScaler
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.models import Customer, Invoice, Product, ReturnOrder


def _strip_accents(text: str) -> str:
    norm = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in norm if unicodedata.category(ch) != "Mn").lower().strip()


# =============================================================================
# 1. AI CROSS-SELL RECOMMENDATION (Association Rules + TF-IDF Cosine Similarity)
# =============================================================================

def recommend_cross_sell(
    db: Session,
    owner_id: int,
    cart_product_ids: list[int],
    limit: int = 4,
) -> dict[str, Any]:
    active_products = list(
        db.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.owner_id == owner_id, Product.is_active.is_(True), Product.stock_qty > 0)
            .order_by(Product.id.asc())
        ).all()
    )
    prod_by_id = {p.id: p for p in active_products}
    cart_set = {int(pid) for pid in cart_product_ids if int(pid) in prod_by_id}
    candidates = [p for p in active_products if p.id not in cart_set]

    if not candidates:
        return {
            "algorithm": "Association Rules (Support/Confidence/Lift) + TF-IDF Cosine Similarity",
            "total_baskets_analyzed": 0,
            "recommendations": [],
        }

    # Load historical completed baskets for Association Rules mining
    invoices = list(
        db.scalars(
            select(Invoice)
            .options(joinedload(Invoice.items))
            .where(Invoice.owner_id == owner_id, Invoice.status == "COMPLETED")
            .order_by(Invoice.created_at.desc())
            .limit(500)
        ).unique().all()
    )

    baskets: list[set[int]] = []
    item_freq: Counter[int] = Counter()
    pair_freq: Counter[tuple[int, int]] = Counter()
    pop_qty: Counter[int] = Counter()

    for inv in invoices:
        bset = {it.product_id for it in inv.items if it.product_id is not None}
        for it in inv.items:
            if it.product_id is not None:
                pop_qty[it.product_id] += max(1, int(it.quantity or 1))
        if not bset:
            continue
        baskets.append(bset)
        for pid in bset:
            item_freq[pid] += 1
        blist = sorted(bset)
        for i in range(len(blist)):
            for j in range(i + 1, len(blist)):
                pair_freq[(blist[i], blist[j])] += 1

    total_baskets = len(baskets)

    # Content-based TF-IDF cosine similarity (handles cold-start & new products cleanly)
    tfidf_sim_map: dict[int, tuple[float, str]] = {}
    if cart_set and len(active_products) >= 2:
        docs = [
            f"{_strip_accents(p.name)} {_strip_accents(p.category.name if p.category else '')} {_strip_accents(p.unit)}"
            for p in active_products
        ]
        try:
            vec = TfidfVectorizer(ngram_range=(1, 2), min_df=1)
            mat = vec.fit_transform(docs)
            sim_matrix = cosine_similarity(mat)
            idx_by_id = {p.id: idx for idx, p in enumerate(active_products)}
            for cand in candidates:
                c_idx = idx_by_id[cand.id]
                best_s = 0.0
                best_src_name = ""
                for cid in cart_set:
                    s_idx = idx_by_id[cid]
                    sim_val = float(sim_matrix[c_idx, s_idx])
                    # Small boost if same category
                    if (
                        cand.category_id is not None
                        and prod_by_id[cid].category_id == cand.category_id
                    ):
                        sim_val = min(1.0, sim_val + 0.28)
                    if sim_val > best_s:
                        best_s = sim_val
                        best_src_name = prod_by_id[cid].name
                tfidf_sim_map[cand.id] = (best_s, best_src_name)
        except Exception:
            pass

    max_pop = max(pop_qty.values()) if pop_qty else 1
    scored: list[dict[str, Any]] = []

    for cand in candidates:
        best_conf = 0.0
        best_lift = 0.0
        best_support = 0.0
        best_anchor_name = ""

        if cart_set and total_baskets > 0:
            for cid in cart_set:
                a, b = (cid, cand.id) if cid < cand.id else (cand.id, cid)
                co = pair_freq.get((a, b), 0)
                if co > 0 and item_freq[cid] > 0:
                    conf = co / item_freq[cid]
                    supp = co / total_baskets
                    p_cand = max(1e-6, item_freq[cand.id] / total_baskets)
                    lift = conf / p_cand
                    if (conf * min(lift, 3.0)) > (best_conf * min(max(best_lift, 1.0), 3.0)):
                        best_conf = conf
                        best_lift = lift
                        best_support = supp
                        best_anchor_name = prod_by_id[cid].name

        sim_val, sim_src = tfidf_sim_map.get(cand.id, (0.0, ""))
        pop_norm = pop_qty.get(cand.id, 0) / max(1, max_pop)

        if best_conf > 0:
            hybrid_score = 0.65 * best_conf * min(best_lift, 2.5) + 0.20 * sim_val + 0.15 * pop_norm
            method = "ASSOCIATION_RULE"
            conf_pct = round(min(99.0, best_conf * 100.0), 1)
            reason = f"Thường mua cùng {best_anchor_name} (tin cậy {conf_pct:.0f}%, Lift {best_lift:.1f}x)"
        elif sim_val >= 0.15:
            hybrid_score = 0.70 * sim_val + 0.30 * pop_norm
            method = "TFIDF_SIMILARITY"
            conf_pct = round(min(92.0, max(35.0, sim_val * 100.0)), 1)
            cat_lbl = cand.category.name if cand.category else "nhóm liên quan"
            reason = f"Phù hợp bán kèm {sim_src} ({cat_lbl})"
        else:
            hybrid_score = 0.25 * pop_norm + (0.05 if cand.stock_qty > cand.min_stock else 0.0)
            method = "POPULAR_FALLBACK"
            conf_pct = round(min(80.0, 28.0 + pop_norm * 45.0), 1)
            reason = "Sản phẩm bán chạy gợi ý bán kèm tại quầy"

        scored.append(
            {
                "product_id": cand.id,
                "sku": cand.sku,
                "name": cand.name,
                "unit": cand.unit,
                "sale_price": cand.sale_price,
                "stock_qty": cand.stock_qty,
                "category_name": cand.category.name if cand.category else None,
                "confidence_pct": conf_pct,
                "lift": round(best_lift, 2) if best_lift > 0 else None,
                "support_pct": round(best_support * 100.0, 1) if best_support > 0 else None,
                "score": round(hybrid_score, 4),
                "method": method,
                "reason": reason,
            }
        )

    scored.sort(key=lambda r: (r["score"], r["stock_qty"]), reverse=True)
    return {
        "algorithm": "Association Rules (Support/Confidence/Lift) + TF-IDF Cosine Similarity",
        "total_baskets_analyzed": total_baskets,
        "recommendations": scored[: max(1, min(8, limit))],
    }


# =============================================================================
# 2. AI NATURAL LANGUAGE / VOICE ORDER PARSER (Gemini LLM + Vietnamese NLP)
# =============================================================================

VI_NUM_WORDS = {
    "mot": 1,
    "hai": 2,
    "ba": 3,
    "bon": 4,
    "tu": 4,
    "nam": 5,
    "sau": 6,
    "bay": 7,
    "tam": 8,
    "chin": 9,
    "muoi": 10,
    "chuc": 10,
}


def _get_gemini_api_key() -> str:
    return (settings.gemini_api_key or os.getenv("GEMINI_API_KEY") or "").strip()


def _call_gemini_order_json(
    text: str,
    products: list[Product],
    customers: list[Customer],
) -> dict[str, Any] | None:
    api_key = _get_gemini_api_key()
    if not api_key:
        return None
    model = (settings.gemini_model or os.getenv("GEMINI_MODEL") or "gemini-flash-lite-latest").strip()
    prod_lines = "\n".join(
        f"- id={p.id} | sku={p.sku} | name={p.name} | unit={p.unit} | price={int(p.sale_price)} | stock={p.stock_qty}"
        for p in products[:120]
    )
    cust_lines = "\n".join(
        f"- id={c.id} | name={c.name} | phone={c.phone or ''}"
        for c in customers[:80]
    )
    system_prompt = (
        "Bạn là trợ lý AI tạo đơn hàng bán lẻ POS. Hãy phân tích câu đặt hàng tiếng Việt và trả về DUY NHẤT một JSON hợp lệ:\n"
        '{"items":[{"product_id":int,"quantity":int}],"customer_id":int|null,"discount_amount":number,"discount_percent":number,"payment_method":"CASH"|"TRANSFER"|null,"note":string}\n'
        "Quy tắc:\n"
        "- Chỉ chọn product_id và customer_id có trong danh sách cung cấp.\n"
        "- Nếu không nhắc giảm giá -> discount_amount=0, discount_percent=0.\n"
        "- '5k' hoặc '5 nghìn' = 5000. 'chuyển khoản'/'ck'/'qr' -> 'TRANSFER', 'tiền mặt' -> 'CASH'.\n"
        "- Không bịa sản phẩm không có trong danh sách."
    )
    user_prompt = (
        f"Danh sách sản phẩm đang bán:\n{prod_lines}\n\n"
        f"Danh sách khách hàng:\n{cust_lines or '(Trống)'}\n\n"
        f"Câu lệnh bán hàng: {text}"
    )
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 600},
    }
    req = urllib_request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib_request.urlopen(req, timeout=12) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        cands = body.get("candidates") or []
        if not cands:
            return None
        raw = "".join(str(p.get("text", "")) for p in (cands[0].get("content", {}).get("parts") or [])).strip()
        raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE)
        s, e = raw.find("{"), raw.rfind("}")
        if s == -1 or e <= s:
            return None
        parsed = json.loads(raw[s : e + 1])
        return parsed if isinstance(parsed, dict) else None
    except (URLError, HTTPError, TimeoutError, ValueError, KeyError):
        return None


def _normalize_spoken_vietnamese(norm: str) -> str:
    """Normalize common Vietnamese speech-to-text quirks (e.g. '0 0 1' -> '001', 'khong khong mot' -> '001')."""
    # Merge spaced single digits like "0 0 1" -> "001"
    s = re.sub(r"(?<=\b\d)\s+(?=\d\b)", "", norm)
    # Replace Vietnamese spoken 3-digit codes like "khong khong mot" -> "001"
    digit_words = {
        "khong": "0",
        "mot": "1",
        "hai": "2",
        "ba": "3",
        "bon": "4",
        "nam": "5",
        "sau": "6",
        "bay": "7",
        "tam": "8",
        "chin": "9",
    }
    w_pat = "|".join(digit_words.keys())
    s = re.sub(
        rf"\b(khong)\s+({w_pat})\s+({w_pat})\b",
        lambda m: digit_words[m.group(1)] + digit_words[m.group(2)] + digit_words[m.group(3)],
        s,
    )
    # Normalize "5.000" / "10.000" thousand separators in spoken currency
    s = re.sub(r"(\d)\.(\d{3})\b", r"\1\2", s)
    return s


def _parse_order_nlp_fallback(
    text: str,
    products: list[Product],
    customers: list[Customer],
) -> dict[str, Any]:
    norm = _normalize_spoken_vietnamese(_strip_accents(text))

    # 1. Payment method & transfer verification
    payment_method: str | None = None
    transfer_verified = False
    if re.search(
        r"\b(xac nhan chuyen khoan|da chuyen khoan|da nhan chuyen khoan|da nhan tien|xac nhan ck)\b",
        norm,
    ):
        payment_method = "TRANSFER"
        transfer_verified = True
    elif re.search(r"\b(chuyen khoan|ck|qr|banking|bank|quet ma)\b", norm):
        payment_method = "TRANSFER"
    elif re.search(r"\b(tien mat|tm|cash)\b", norm):
        payment_method = "CASH"

    # 2. Checkout intent
    should_checkout = bool(
        re.search(
            r"\b(thanh toan|tinh tien|chot don|xuat hoa don|hoan tat don|hoan tat ban)\b",
            norm,
        )
    )

    # 3. Discount amount, percent, or clear discount
    discount_amount = 0.0
    discount_percent = 0.0
    clear_discount = False
    if re.search(r"\b(khong giam|bo giam|xoa giam|huy giam|giam\s*(?:gia\s*)?0)\b", norm):
        clear_discount = True
    else:
        m_pct = re.search(
            r"(?:giam(?:\s+gia)?|chiet khau|ck)\s*(\d+(?:\.\d+)?)\s*(?:%|phan tram\b)",
            norm,
        )
        if m_pct:
            discount_percent = min(100.0, float(m_pct.group(1)))
        else:
            m_amt = re.search(
                r"(?:giam(?:\s+gia)?|chiet khau|bot)\s*(\d+(?:[.,]\d+)?)\s*(k|nghin|ngan|trieu|tr|d|dong|vnd)?\b",
                norm,
            )
            if m_amt:
                val = float(m_amt.group(1).replace(",", "."))
                unit = (m_amt.group(2) or "").lower()
                if unit in ("k", "nghin", "ngan"):
                    val *= 1000.0
                elif unit in ("tr", "trieu"):
                    val *= 1_000_000.0
                discount_amount = round(val, 0)

    # 4. Customer paid amount (e.g. "khach dua 100000", "khach tra 50k")
    paid_amount: float | None = None
    m_paid = re.search(
        r"(?:khach\s+(?:dua|tra|thanh toan)|dua\s+truoc|nhan\s+tien)\s*(\d+(?:[.,]\d+)?)\s*(k|nghin|ngan|trieu|tr|d|dong|vnd)?\b",
        norm,
    )
    if m_paid:
        pval = float(m_paid.group(1).replace(",", "."))
        punit = (m_paid.group(2) or "").lower()
        if punit in ("k", "nghin", "ngan"):
            pval *= 1000.0
        elif punit in ("tr", "trieu"):
            pval *= 1_000_000.0
        paid_amount = round(pval, 0)

    # 5. Customer detection (phone or name match)
    matched_customer_id: int | None = None
    phone_digits = re.findall(r"0\d{8,10}", norm.replace(" ", ""))
    if phone_digits:
        for c in customers:
            cphone = re.sub(r"\D", "", c.phone or "")
            if cphone and cphone in phone_digits:
                matched_customer_id = c.id
                break
    if matched_customer_id is None:
        # Try matching customer name phrases (longest match first)
        for c in sorted(customers, key=lambda x: len(x.name), reverse=True):
            cname = _strip_accents(c.name)
            if len(cname) >= 2 and re.search(rf"\b{re.escape(cname)}\b", norm):
                matched_customer_id = c.id
                break
        # Also try matching last word (given name) after "cho anh/chi/khach/co/chu"
        if matched_customer_id is None:
            m_c = re.search(r"\b(?:cho|khach)\s+(?:anh|chi|co|chu|em|ban)?\s*([a-z]{2,15})\b", norm)
            if m_c:
                given = m_c.group(1)
                for c in customers:
                    parts = _strip_accents(c.name).split()
                    if parts and parts[-1] == given:
                        matched_customer_id = c.id
                        break

    # 6. Product & quantity extraction via segment splitting + token overlap
    # Strip payment/discount/checkout clauses so they don't confuse product names
    cleaned = re.sub(
        r"(?:khong giam|bo giam|xoa giam|huy giam|(?:giam(?:\s+gia)?|chiet khau|bot)\s*\d+(?:[.,]\d+)?\s*(?:%|phan tram|k|nghin|ngan|tr|trieu|d|dong|vnd)?)",
        " ",
        norm,
    )
    cleaned = re.sub(
        r"(?:khach\s+(?:dua|tra|thanh toan)|dua\s+truoc|nhan\s+tien)\s*\d+(?:[.,]\d+)?\s*(?:k|nghin|ngan|tr|trieu|d|dong|vnd)?",
        " ",
        cleaned,
    )
    cleaned = re.sub(
        r"\b(xac nhan chuyen khoan|da chuyen khoan|da nhan chuyen khoan|da nhan tien|xac nhan ck|chuyen khoan|tien mat|thanh toan|tinh tien|chot don|xuat hoa don|hoan tat don|hoan tat ban|quet ma|banking|bank|cash)\b",
        " ",
        cleaned,
    )

    segments = [s.strip() for s in re.split(r"[,;+/\n]|\bva\b|\bvoi\b|\bthem\b", cleaned) if s.strip()]
    if not segments:
        segments = [cleaned]

    qty_by_pid: dict[int, int] = {}
    unit_words = r"(?:hop|chai|lon|goi|cai|loc|thung|tui|bich|kg|can|lit|qua|bo|chiec|ly|coc|vi|hu|tuyp|binh)?"
    num_pat = r"(\d+|" + "|".join(VI_NUM_WORDS.keys()) + r")"

    # Precompute normalized tokens for products
    prod_meta = []
    for p in products:
        pnorm = _strip_accents(p.name)
        psku = _strip_accents(p.sku)
        ptoks = [t for t in re.findall(r"[a-z0-9]+", pnorm) if len(t) >= 2]
        prod_meta.append((p, pnorm, psku, set(ptoks)))

    for seg in segments:
        # Extract quantity from segment (either before or after product)
        qty = 1
        m_q = re.search(rf"\b{num_pat}\s*{unit_words}\b", seg)
        if m_q:
            raw_q = m_q.group(1)
            qty = int(raw_q) if raw_q.isdigit() else VI_NUM_WORDS.get(raw_q, 1)
            qty = max(1, min(999, qty))

        seg_toks = set(t for t in re.findall(r"[a-z0-9]+", seg) if len(t) >= 2)
        if not seg_toks:
            continue

        best_p: Product | None = None
        best_score = 0.0
        for p, pnorm, psku, ptoks in prod_meta:
            if psku and psku in seg_toks:
                score = 10.0
            elif pnorm in seg:
                score = 5.0 + len(pnorm) * 0.05
            else:
                inter = seg_toks & ptoks
                if not inter:
                    continue
                # Require meaningful overlap (at least 2 tokens OR >= 50% of product tokens)
                cov_prod = len(inter) / max(1, len(ptoks))
                cov_seg = len(inter) / max(1, len(seg_toks))
                score = cov_prod * 1.4 + cov_seg * 0.6 + len(inter) * 0.15
                if len(inter) == 1 and cov_prod < 0.45:
                    continue
            if score > best_score:
                best_score = score
                best_p = p

        if best_p is not None and best_score >= 0.55:
            qty_by_pid[best_p.id] = qty_by_pid.get(best_p.id, 0) + qty

    return {
        "items": [{"product_id": pid, "quantity": q} for pid, q in qty_by_pid.items()],
        "customer_id": matched_customer_id,
        "discount_amount": discount_amount,
        "discount_percent": discount_percent,
        "clear_discount": clear_discount,
        "payment_method": payment_method,
        "transfer_verified": transfer_verified,
        "paid_amount": paid_amount,
        "should_checkout": should_checkout,
        "note": "",
    }


def parse_natural_language_order(
    db: Session,
    owner_id: int,
    text: str,
) -> dict[str, Any]:
    clean_text = (text or "").strip()
    if not clean_text:
        return {
            "items": [],
            "customer_id": None,
            "customer_name": None,
            "discount_amount": 0.0,
            "discount_percent": 0.0,
            "clear_discount": False,
            "payment_method": None,
            "transfer_verified": False,
            "paid_amount": None,
            "should_checkout": False,
            "note": "",
            "warnings": ["Vui lòng nhập hoặc đọc nội dung đơn hàng cần tạo."],
            "summary": "",
            "engine": "NLP",
        }

    products = list(
        db.scalars(
            select(Product)
            .where(Product.owner_id == owner_id, Product.is_active.is_(True))
            .order_by(Product.name.asc())
        ).all()
    )
    customers = list(
        db.scalars(
            select(Customer)
            .where(Customer.owner_id == owner_id)
            .order_by(Customer.id.desc())
        ).all()
    )
    prod_map = {p.id: p for p in products}
    cust_map = {c.id: c for c in customers}

    nlp_raw = _parse_order_nlp_fallback(clean_text, products, customers)
    used_engine = "NLP_VI"
    llm_raw = _call_gemini_order_json(clean_text, products, customers)
    if llm_raw and isinstance(llm_raw.get("items"), list) and len(llm_raw.get("items") or []) > 0:
        used_engine = "HYBRID_LLM"
        raw = {
            **nlp_raw,
            "items": llm_raw.get("items") or nlp_raw["items"],
            "customer_id": llm_raw.get("customer_id") or nlp_raw["customer_id"],
            "discount_amount": float(llm_raw.get("discount_amount") or 0.0) or nlp_raw["discount_amount"],
            "discount_percent": float(llm_raw.get("discount_percent") or 0.0) or nlp_raw["discount_percent"],
            "payment_method": llm_raw.get("payment_method") or nlp_raw["payment_method"],
            "note": llm_raw.get("note") or nlp_raw["note"],
        }
    else:
        raw = nlp_raw

    warnings: list[str] = []
    merged_qty: dict[int, int] = {}
    for entry in raw.get("items") or []:
        if not isinstance(entry, dict):
            continue
        pid = entry.get("product_id")
        qty = int(entry.get("quantity") or 1)
        if not isinstance(pid, int) or pid not in prod_map or qty <= 0:
            continue
        merged_qty[pid] = merged_qty.get(pid, 0) + qty

    resolved_items: list[dict[str, Any]] = []
    subtotal = 0.0
    for pid, qty in merged_qty.items():
        p = prod_map[pid]
        if p.stock_qty <= 0:
            warnings.append(f"'{p.name}' hiện đã hết hàng trong kho.")
            continue
        adj_qty = min(qty, p.stock_qty)
        if adj_qty < qty:
            warnings.append(f"'{p.name}' chỉ còn {p.stock_qty} {p.unit} (đã điều chỉnh từ {qty}).")
        line_total = round(p.sale_price * adj_qty, 0)
        subtotal += line_total
        resolved_items.append(
            {
                "product_id": p.id,
                "sku": p.sku,
                "product_name": p.name,
                "unit": p.unit,
                "quantity": adj_qty,
                "unit_price": p.sale_price,
                "stock_qty": p.stock_qty,
                "line_total": line_total,
            }
        )

    cust_id = raw.get("customer_id") if isinstance(raw.get("customer_id"), int) else None
    cust = cust_map.get(cust_id) if cust_id else None

    clear_discount = bool(raw.get("clear_discount"))
    disc_amt = 0.0 if clear_discount else max(0.0, float(raw.get("discount_amount") or 0.0))
    disc_pct = 0.0 if clear_discount else max(0.0, min(100.0, float(raw.get("discount_percent") or 0.0)))
    if disc_amt <= 0 and disc_pct > 0 and subtotal > 0:
        disc_amt = round(subtotal * disc_pct / 100.0, 0)

    pm = raw.get("payment_method")
    if pm not in ("CASH", "TRANSFER"):
        pm = None
    transfer_verified = bool(raw.get("transfer_verified")) and pm == "TRANSFER"
    paid_amount = raw.get("paid_amount")
    if paid_amount is not None:
        paid_amount = max(0.0, float(paid_amount))
    should_checkout = bool(raw.get("should_checkout"))

    has_any_action = bool(
        resolved_items
        or cust
        or disc_amt > 0
        or disc_pct > 0
        or clear_discount
        or pm is not None
        or paid_amount is not None
        or should_checkout
    )

    if not has_any_action:
        warnings.append(
            "Chưa nhận diện được lệnh hoặc sản phẩm khớp. Thử nói rõ tên hàng (VD: '2 sữa chua 001') hoặc lệnh ('giảm 5000', 'chuyển khoản', 'tiền mặt', 'thanh toán')."
        )

    parts = []
    if resolved_items:
        parts.append(", ".join(f"{it['quantity']} {it['product_name']}" for it in resolved_items))
    if cust:
        parts.append(f"Khách: {cust.name}")
    if clear_discount:
        parts.append("Bỏ giảm giá")
    elif disc_amt > 0:
        parts.append(f"Giảm {int(disc_amt):,} VNĐ".replace(",", "."))
    elif disc_pct > 0:
        parts.append(f"Giảm {disc_pct:g}%")
    if pm == "TRANSFER":
        parts.append("Chuyển khoản (đã xác nhận)" if transfer_verified else "Chuyển khoản")
    elif pm == "CASH":
        parts.append("Tiền mặt")
    if paid_amount is not None:
        parts.append(f"Khách đưa {int(paid_amount):,} VNĐ".replace(",", "."))
    if should_checkout:
        parts.append("Thanh toán")

    return {
        "items": resolved_items,
        "customer_id": cust.id if cust else None,
        "customer_name": cust.name if cust else None,
        "discount_amount": disc_amt,
        "discount_percent": disc_pct,
        "clear_discount": clear_discount,
        "payment_method": pm,
        "transfer_verified": transfer_verified,
        "paid_amount": paid_amount,
        "should_checkout": should_checkout,
        "note": str(raw.get("note") or "").strip(),
        "warnings": warnings,
        "summary": " · ".join(parts),
        "engine": used_engine,
    }


# =============================================================================
# 3. AI CUSTOMER SEGMENTATION (RFM + scikit-learn K-Means Clustering)
# =============================================================================

SEGMENT_META = {
    "VIP": {
        "label": "Khách VIP",
        "tone": "emerald",
        "suggested_discount_pct": 5,
        "action_hint": "Ưu tiên chăm sóc, gợi ý ưu đãi thành viên 5% hoặc quà tri ân",
    },
    "LOYAL": {
        "label": "Trung thành",
        "tone": "teal",
        "suggested_discount_pct": 3,
        "action_hint": "Tần suất mua đều, phù hợp gợi ý combo bán kèm (cross-sell)",
    },
    "POTENTIAL": {
        "label": "Tiềm năng",
        "tone": "sky",
        "suggested_discount_pct": 2,
        "action_hint": "Khuyến khích tích điểm và mua thêm để lên hạng Trung thành",
    },
    "AT_RISK": {
        "label": "Nguy cơ rời bỏ",
        "tone": "amber",
        "suggested_discount_pct": 5,
        "action_hint": "Lâu chưa quay lại — nên gửi ưu đãi kích cầu kéo khách trở lại",
    },
    "NEW": {
        "label": "Khách mới",
        "tone": "slate",
        "suggested_discount_pct": 0,
        "action_hint": "Chưa có lịch sử mua nhiều — giới thiệu sản phẩm chủ lực tại quầy",
    },
}


def segment_customers_rfm_kmeans(db: Session, owner_id: int) -> dict[str, Any]:
    customers = list(
        db.scalars(select(Customer).where(Customer.owner_id == owner_id).order_by(Customer.id.desc())).all()
    )
    invoices = list(
        db.scalars(
            select(Invoice).where(
                Invoice.owner_id == owner_id,
                Invoice.status == "COMPLETED",
                Invoice.customer_id.is_not(None),
            )
        ).all()
    )

    now = datetime.now()
    invs_by_cust: dict[int, list[Invoice]] = defaultdict(list)
    for inv in invoices:
        if inv.customer_id is not None:
            invs_by_cust[inv.customer_id].append(inv)

    raw_rows: list[dict[str, Any]] = []
    for c in customers:
        cinvs = invs_by_cust.get(c.id, [])
        freq = len(cinvs)
        monetary = float(sum(i.total_amount for i in cinvs)) if cinvs else float(c.total_spent or 0.0)
        if cinvs:
            last_dt = max(i.created_at for i in cinvs)
            recency_days = max(0, (now - last_dt).days)
        else:
            recency_days = max(0, (now - c.created_at).days) if c.created_at else 999
        raw_rows.append(
            {
                "customer_id": c.id,
                "code": c.code,
                "name": c.name,
                "phone": c.phone,
                "recency_days": recency_days,
                "frequency": freq,
                "monetary": round(monetary, 0),
                "has_orders": freq > 0 or monetary > 0,
            }
        )

    active_rows = [r for r in raw_rows if r["has_orders"]]
    segment_by_cid: dict[int, str] = {}
    rfm_score_by_cid: dict[int, int] = {}
    algorithm_used = "RFM Rule-Based Scoring"

    if len(active_rows) >= 4:
        algorithm_used = "RFM + K-Means Clustering (scikit-learn)"
        X = np.array(
            [[r["recency_days"], r["frequency"], math.log1p(max(0.0, r["monetary"]))] for r in active_rows],
            dtype=float,
        )
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        k = min(4, len(active_rows))
        km = KMeans(n_clusters=k, n_init=10, random_state=42)
        labels = km.fit_predict(X_scaled)

        # Rank clusters by business value: high Monetary & Frequency, low Recency
        cluster_scores: list[tuple[int, float]] = []
        for cid_cluster in range(k):
            center = km.cluster_centers_[cid_cluster]
            # center = [recency_z, freq_z, log_monetary_z]
            val_score = float(center[2] * 1.2 + center[1] * 1.0 - center[0] * 0.9)
            cluster_scores.append((cid_cluster, val_score))
        cluster_scores.sort(key=lambda t: t[1], reverse=True)

        rank_names = ["VIP", "LOYAL", "POTENTIAL", "AT_RISK"]
        cluster_to_seg = {
            c_idx: rank_names[min(rank, len(rank_names) - 1)]
            for rank, (c_idx, _) in enumerate(cluster_scores)
        }
        for row, lbl in zip(active_rows, labels):
            seg = cluster_to_seg[int(lbl)]
            # Override clearly dormant customer (> 45 days without purchase) to AT_RISK
            if row["recency_days"] > 45 and seg in ("POTENTIAL", "LOYAL"):
                seg = "AT_RISK"
            segment_by_cid[row["customer_id"]] = seg
    else:
        for row in active_rows:
            if row["monetary"] >= 2_000_000 or row["frequency"] >= 5:
                seg = "VIP"
            elif row["recency_days"] > 45:
                seg = "AT_RISK"
            elif row["frequency"] >= 2 or row["monetary"] >= 500_000:
                seg = "LOYAL"
            else:
                seg = "POTENTIAL"
            segment_by_cid[row["customer_id"]] = seg

    # Compute intuitive 0-100 RFM composite score for every customer
    max_m = max((r["monetary"] for r in active_rows), default=1.0) or 1.0
    max_f = max((r["frequency"] for r in active_rows), default=1) or 1

    segments_map: dict[int, dict[str, Any]] = {}
    counts: Counter[str] = Counter()
    for row in raw_rows:
        cid = row["customer_id"]
        seg = segment_by_cid.get(cid, "NEW")
        meta = SEGMENT_META[seg]
        if row["has_orders"]:
            r_sc = max(0.0, 1.0 - min(row["recency_days"], 90) / 90.0)
            f_sc = min(1.0, row["frequency"] / max(1, max_f))
            m_sc = min(1.0, math.log1p(row["monetary"]) / max(1e-6, math.log1p(max_m)))
            rfm_score = int(round((0.30 * r_sc + 0.35 * f_sc + 0.35 * m_sc) * 100))
        else:
            rfm_score = 10
        rfm_score_by_cid[cid] = rfm_score
        counts[seg] += 1
        segments_map[cid] = {
            "customer_id": cid,
            "code": row["code"],
            "name": row["name"],
            "segment": seg,
            "segment_label": meta["label"],
            "tone": meta["tone"],
            "recency_days": row["recency_days"],
            "frequency": row["frequency"],
            "monetary": row["monetary"],
            "rfm_score": rfm_score,
            "suggested_discount_pct": meta["suggested_discount_pct"],
            "action_hint": meta["action_hint"],
        }

    return {
        "algorithm": algorithm_used,
        "total_customers": len(customers),
        "active_customers_clustered": len(active_rows),
        "segment_counts": {k: counts.get(k, 0) for k in ("VIP", "LOYAL", "POTENTIAL", "AT_RISK", "NEW")},
        "segments_by_customer_id": segments_map,
    }


# =============================================================================
# 4. AI ORDER & RETURN ANOMALY DETECTION (scikit-learn Isolation Forest)
# =============================================================================

def detect_order_anomalies(db: Session, owner_id: int) -> dict[str, Any]:
    invoices = list(
        db.scalars(
            select(Invoice)
            .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
            .where(Invoice.owner_id == owner_id)
            .order_by(Invoice.created_at.desc(), Invoice.id.desc())
            .limit(400)
        ).unique().all()
    )
    returns = list(
        db.scalars(select(ReturnOrder).where(ReturnOrder.owner_id == owner_id)).all()
    )
    refund_by_inv: dict[int, float] = defaultdict(float)
    for r in returns:
        refund_by_inv[r.invoice_id] += float(r.refund_amount or 0.0)

    if not invoices:
        return {
            "algorithm": "Isolation Forest (scikit-learn) + Statistical Z-Score Guardrails",
            "summary": {
                "total_checked": 0,
                "flagged_count": 0,
                "high_risk_count": 0,
                "medium_risk_count": 0,
            },
            "anomalies_by_invoice_id": {},
            "top_alerts": [],
        }

    totals = np.array([float(inv.total_amount or 0.0) for inv in invoices], dtype=float)
    mean_total = float(np.mean(totals)) if len(totals) else 0.0
    std_total = float(np.std(totals)) if len(totals) else 0.0

    features = []
    for inv in invoices:
        sub = max(1.0, float(inv.subtotal or inv.total_amount or 1.0))
        disc_ratio = float(inv.discount_amount or 0.0) / sub
        item_cnt = len(inv.items)
        qty_sum = sum(int(it.quantity or 0) for it in inv.items)
        hour = inv.created_at.hour if inv.created_at else 12
        is_cancelled = 1.0 if inv.status == "CANCELLED" else 0.0
        ret_ratio = refund_by_inv.get(inv.id, 0.0) / max(1.0, float(inv.total_amount or 1.0))
        features.append([float(inv.total_amount or 0.0), disc_ratio, item_cnt, qty_sum, hour, is_cancelled, ret_ratio])

    X = np.array(features, dtype=float)
    iso_preds = np.ones(len(invoices), dtype=int)
    iso_scores = np.zeros(len(invoices), dtype=float)
    algorithm_used = "Statistical Z-Score & Loss-Prevention Rules"

    if len(invoices) >= 6:
        algorithm_used = "Isolation Forest (scikit-learn) + Z-Score Loss Prevention"
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        contam = min(0.20, max(0.05, 2.0 / len(invoices)))
        iso = IsolationForest(n_estimators=120, contamination=contam, random_state=42)
        iso_preds = iso.fit_predict(X_scaled)
        # decision_function: lower (more negative) = more anomalous; convert to 0..100 risk score
        raw_df = iso.decision_function(X_scaled)
        min_s, max_s = float(np.min(raw_df)), float(np.max(raw_df))
        span = max(1e-6, max_s - min_s)
        iso_scores = (max_s - raw_df) / span * 100.0

    anomalies_map: dict[int, dict[str, Any]] = {}
    top_alerts: list[dict[str, Any]] = []
    high_cnt = 0
    med_cnt = 0

    for idx, inv in enumerate(invoices):
        total_v, disc_ratio, _item_cnt, qty_sum, hour, is_cancelled, ret_ratio = features[idx]
        reasons: list[str] = []
        severity_points = 0

        if disc_ratio >= 0.25:
            reasons.append(f"Chiết khấu cao bất thường ({disc_ratio * 100:.0f}% giá trị đơn)")
            severity_points += 2
        elif disc_ratio >= 0.15:
            reasons.append(f"Chiết khấu đáng chú ý ({disc_ratio * 100:.0f}%)")
            severity_points += 1

        if std_total > 1000 and total_v > mean_total + 2.0 * std_total:
            z_val = (total_v - mean_total) / std_total
            reasons.append(f"Giá trị đơn vượt trội so với mức trung bình cửa hàng (Z={z_val:.1f}σ)")
            severity_points += 2

        if is_cancelled > 0:
            reasons.append("Hóa đơn đã bị hủy — cần đối chiếu hoàn tồn tại quầy")
            severity_points += 1

        if ret_ratio >= 0.5:
            reasons.append(f"Tỷ lệ khách trả hàng cao ({min(100, ret_ratio * 100):.0f}% giá trị đơn)")
            severity_points += 2

        if qty_sum >= 30:
            reasons.append(f"Số lượng mua đột biến ({int(qty_sum)} sản phẩm trong 1 đơn)")
            severity_points += 1

        is_iso_outlier = int(iso_preds[idx]) == -1
        ai_score = round(float(iso_scores[idx]), 1)

        if is_iso_outlier and not reasons:
            reasons.append("Mô hình Isolation Forest phát hiện tổ hợp hành vi lệch khỏi phân phối chuẩn")
            severity_points += 1
        elif is_iso_outlier:
            severity_points += 1

        if severity_points <= 0:
            continue

        risk_level = "HIGH" if severity_points >= 3 or (is_iso_outlier and severity_points >= 2) else "MEDIUM"
        if risk_level == "HIGH":
            high_cnt += 1
        else:
            med_cnt += 1

        entry = {
            "invoice_id": inv.id,
            "invoice_code": inv.code,
            "cashier_name": inv.cashier.full_name if inv.cashier else "",
            "customer_name": inv.customer.name if inv.customer else "Khách lẻ",
            "total_amount": inv.total_amount,
            "risk_level": risk_level,
            "anomaly_score": max(ai_score, 75.0 if risk_level == "HIGH" else 52.0),
            "iso_outlier": is_iso_outlier,
            "reasons": reasons,
            "created_at": inv.created_at.isoformat() if inv.created_at else "",
        }
        anomalies_map[inv.id] = entry
        top_alerts.append(entry)

    top_alerts.sort(key=lambda a: (a["risk_level"] == "HIGH", a["anomaly_score"]), reverse=True)
    return {
        "algorithm": algorithm_used,
        "summary": {
            "total_checked": len(invoices),
            "flagged_count": len(anomalies_map),
            "high_risk_count": high_cnt,
            "medium_risk_count": med_cnt,
        },
        "anomalies_by_invoice_id": anomalies_map,
        "top_alerts": top_alerts[:12],
    }

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Search,
  Plus,
  Minus,
  Trash2,
  UserCheck,
  UserPlus,
  Banknote,
  QrCode,
  CheckCircle2,
  X,
  ChevronDown,
  Check,
  ScanBarcode,
  RefreshCw,
  Sparkles,
} from "lucide-react";
import { apiRequest, isNativeApp } from "../api/client";
import type {
  AiCrossSellItem,
  AiCrossSellResponse,
  AiCustomerSegment,
  AiCustomerSegmentsResponse,
  Category,
  Customer,
  Invoice,
  Product,
} from "../types";
import { formatVND } from "../utils/format";
import { playScanBeep, useUsbBarcodeScanner } from "../utils/barcode";
import { useLiveSync } from "../utils/useLiveSync";
import { useToast } from "../components/Toast";
import { Modal } from "../components/Modal";
import { ReceiptModal } from "../components/ReceiptModal";
import { MoneyInput, formatMoneyInput } from "../components/MoneyInput";
import { BarcodeScannerModal, type ScanFeedback } from "../components/BarcodeScannerModal";

interface CartLine {
  product: Product;
  quantity: number;
  discount: number;
}

interface CartTab {
  id: number;
  label: string;
  eventId: string;
  items: CartLine[];
  customerId: number | null;
  discountAmount: number;
  paymentMethod: "CASH" | "TRANSFER";
  transferVerified: boolean;
  paidAmount: string;
  note: string;
}

function genEventId(prefix = "sale"): string {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
}

function createEmptyTab(id: number): CartTab {
  return {
    id,
    label: `Đơn ${id}`,
    eventId: genEventId("sale"),
    items: [],
    customerId: null,
    discountAmount: 0,
    paymentMethod: "CASH",
    transferVerified: false,
    paidAmount: "",
    note: "",
  };
}

function normalizeSearch(s: string): string {
  return s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .trim();
}

export function PosPage() {
  const { showToast } = useToast();
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [search, setSearch] = useState("");
  const [selectedCat, setSelectedCat] = useState<number | null>(null);
  const [tabs, setTabs] = useState<CartTab[]>([createEmptyTab(1)]);
  const [activeTabId, setActiveTabId] = useState<number>(1);
  const [submitting, setSubmitting] = useState(false);
  const [completedInvoice, setCompletedInvoice] = useState<Invoice | null>(null);
  const [scannerOpen, setScannerOpen] = useState(false);
  const [mobilePane, setMobilePane] = useState<"catalog" | "cart">("catalog");
  const nativeApp = isNativeApp();

  // AI features on POS: Cross-sell recommendations & Customer RFM tier badge
  const [aiRecs, setAiRecs] = useState<AiCrossSellItem[]>([]);
  const [aiRecBaskets, setAiRecBaskets] = useState(0);
  const [customerSegments, setCustomerSegments] = useState<Record<string, AiCustomerSegment>>({});
  const [custModalOpen, setCustModalOpen] = useState(false);
  const [custForm, setCustForm] = useState({ name: "", phone: "", address: "" });
  const [custSaving, setCustSaving] = useState(false);
  const [custQuery, setCustQuery] = useState("");
  const [custDropdownOpen, setCustDropdownOpen] = useState(false);
  const [custHighlightIdx, setCustHighlightIdx] = useState(0);
  const custBoxRef = useRef<HTMLDivElement>(null);
  const custInputRef = useRef<HTMLInputElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (!custDropdownOpen) return;
    const onOutside = (e: MouseEvent) => {
      if (custBoxRef.current && !custBoxRef.current.contains(e.target as Node)) {
        setCustDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", onOutside);
    return () => document.removeEventListener("mousedown", onOutside);
  }, [custDropdownOpen]);

  const handleQuickAddCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!custForm.name.trim()) return;
    setCustSaving(true);
    try {
      const created = await apiRequest<Customer>("/api/customers", {
        method: "POST",
        body: JSON.stringify({
          name: custForm.name.trim(),
          phone: custForm.phone.trim() || null,
          address: custForm.address.trim() || null,
        }),
      });
      setCustomers((prev) => [created, ...prev]);
      updateActiveTab((t) => ({ ...t, customerId: created.id }));
      setCustQuery("");
      setCustDropdownOpen(false);
      showToast(`Đã thêm và chọn khách hàng "${created.name}"`);
      setCustForm({ name: "", phone: "", address: "" });
      setCustModalOpen(false);
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Lỗi thêm khách hàng", "error");
    } finally {
      setCustSaving(false);
    }
  };

  const loadData = async (): Promise<Product[]> => {
    const [p, c, cu, segs] = await Promise.all([
      apiRequest<Product[]>("/api/products?active_only=true"),
      apiRequest<Category[]>("/api/categories"),
      apiRequest<Customer[]>("/api/customers"),
      apiRequest<AiCustomerSegmentsResponse>("/api/ai/customer-segments").catch(() => null),
    ]);
    setProducts(p);
    setCategories(c);
    setCustomers(cu);
    if (segs?.segments_by_customer_id) {
      setCustomerSegments(segs.segments_by_customer_id);
    }
    // Keep stock_qty and sale_price fresh inside active cart tabs without dropping user's cart
    const prodMap = new Map(p.map((item) => [item.id, item]));
    setTabs((prev) =>
      prev.map((tab) => ({
        ...tab,
        items: tab.items.map((line) => {
          const latest = prodMap.get(line.product.id);
          return latest ? { ...line, product: latest } : line;
        }),
      }))
    );
    return p;
  };

  useEffect(() => {
    void loadData();
  }, []);

  // Continuous live synchronization every 5 seconds + instant sync on Pull-to-Refresh / foreground / reconnect
  useLiveSync(loadData, 5000);

  useEffect(() => {
    if (scannerOpen) {
      void loadData();
    }
  }, [scannerOpen]);

  const activeTab = tabs.find((t) => t.id === activeTabId) || tabs[0];

  const cartIdsKey = activeTab.items
    .map((i) => i.product.id)
    .sort((a, b) => a - b)
    .join(",");

  useEffect(() => {
    if (activeTab.items.length === 0) {
      setAiRecs([]);
      return;
    }
    let cancelled = false;
    const ids = activeTab.items.map((i) => i.product.id);
    apiRequest<AiCrossSellResponse>("/api/ai/recommendations", {
      method: "POST",
      body: JSON.stringify({ cart_product_ids: ids, limit: 3 }),
    })
      .then((res) => {
        if (!cancelled) {
          setAiRecs(res.recommendations || []);
          setAiRecBaskets(res.total_baskets_analyzed || 0);
        }
      })
      .catch(() => {
        if (!cancelled) setAiRecs([]);
      });
    return () => {
      cancelled = true;
    };
  }, [cartIdsKey, activeTab.items.length]);

  const updateActiveTab = (updater: (tab: CartTab) => CartTab) => {
    setTabs((prev) => prev.map((t) => (t.id === activeTab.id ? updater(t) : t)));
  };

  const filteredProducts = useMemo(() => {
    return products.filter((p) => {
      if (selectedCat !== null && p.category_id !== selectedCat) return false;
      if (!search.trim()) return true;
      const q = search.trim().toLowerCase();
      return (
        p.name.toLowerCase().includes(q) ||
        p.sku.toLowerCase().includes(q) ||
        (p.barcode && p.barcode.toLowerCase().includes(q))
      );
    });
  }, [products, selectedCat, search]);

  const addToCart = (product: Product) => {
    if (product.stock_qty <= 0) {
      showToast(`Sản phẩm "${product.name}" đã hết hàng`, "error");
      return;
    }
    updateActiveTab((tab) => {
      const existing = tab.items.find((i) => i.product.id === product.id);
      if (existing) {
        if (existing.quantity + 1 > product.stock_qty) {
          showToast(`Chỉ còn ${product.stock_qty} ${product.unit} trong kho`, "error");
          return tab;
        }
        return {
          ...tab,
          items: tab.items.map((i) =>
            i.product.id === product.id ? { ...i, quantity: i.quantity + 1 } : i
          ),
        };
      }
      return {
        ...tab,
        items: [...tab.items, { product, quantity: 1, discount: 0 }],
      };
    });
  };

  const findProductByCode = (list: Product[], rawCode: string): Product | undefined => {
    const lower = rawCode.trim().toLowerCase();
    const digitsOnly = lower.replace(/[^a-z0-9]/g, "");
    return list.find((p) => {
      const bc = (p.barcode || "").trim().toLowerCase();
      const sku = p.sku.trim().toLowerCase();
      if (bc === lower || sku === lower) return true;
      const bcClean = bc.replace(/[^a-z0-9]/g, "");
      if (bcClean && digitsOnly && bcClean === digitsOnly) return true;
      // Handle UPC-A (12 digits) <-> EAN-13 (leading 0 + 12 digits)
      if (bcClean && digitsOnly && (`0${bcClean}` === digitsOnly || bcClean === `0${digitsOnly}`)) {
        return true;
      }
      return false;
    });
  };

  const handleBarcodeCode = async (rawCode: string): Promise<ScanFeedback> => {
    const code = rawCode.trim();
    let exact = findProductByCode(products, code);
    if (!exact) {
      // Auto-sync latest products from server so newly added products on PC work immediately on phone
      try {
        const fresh = await loadData();
        exact = findProductByCode(fresh, code);
      } catch {
        // Keep local lookup result
      }
    }
    if (!exact) {
      playScanBeep(false);
      const msg = `Không tìm thấy sản phẩm có mã "${code}"`;
      showToast(msg, "error");
      return { code, ok: false, message: msg };
    }
    if (exact.stock_qty <= 0) {
      playScanBeep(false);
      const msg = `Sản phẩm "${exact.name}" đã hết hàng`;
      showToast(msg, "error");
      return { code, ok: false, message: msg };
    }
    const existing = activeTab.items.find((i) => i.product.id === exact.id);
    if (existing && existing.quantity + 1 > exact.stock_qty) {
      playScanBeep(false);
      const msg = `"${exact.name}" chỉ còn tối đa ${exact.stock_qty} ${exact.unit} trong kho`;
      showToast(msg, "error");
      return { code, ok: false, message: msg };
    }
    addToCart(exact);
    playScanBeep(true);
    const nextQty = (existing?.quantity || 0) + 1;
    const msg = `Đã thêm "${exact.name}" (SL: ${nextQty})`;
    showToast(msg);
    return { code, ok: true, message: msg };
  };

  useUsbBarcodeScanner(
    (code) => {
      void handleBarcodeCode(code);
    },
    nativeApp && !scannerOpen && !custModalOpen && !completedInvoice
  );

  const handleBarcodeEnter = async (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter" || !search.trim()) return;
    e.preventDefault();
    const trimmed = search.trim();
    const exact = findProductByCode(products, trimmed);
    if (exact) {
      await handleBarcodeCode(trimmed);
      setSearch("");
    } else if (filteredProducts.length === 1) {
      addToCart(filteredProducts[0]);
      playScanBeep(true);
      showToast(`Đã thêm "${filteredProducts[0].name}"`);
      setSearch("");
    } else {
      const fb = await handleBarcodeCode(trimmed);
      if (fb.ok) setSearch("");
    }
  };

  const updateQty = (productId: number, delta: number) => {
    updateActiveTab((tab) => ({
      ...tab,
      items: tab.items
        .map((i) => {
          if (i.product.id !== productId) return i;
          const next = i.quantity + delta;
          if (next > i.product.stock_qty) {
            showToast(`Tồn kho tối đa là ${i.product.stock_qty}`, "error");
            return i;
          }
          return { ...i, quantity: next };
        })
        .filter((i) => i.quantity > 0),
    }));
  };

  const removeItem = (productId: number) => {
    updateActiveTab((tab) => ({
      ...tab,
      items: tab.items.filter((i) => i.product.id !== productId),
    }));
  };

  const subtotal = activeTab.items.reduce(
    (sum, it) => sum + Math.max(0, it.product.sale_price * it.quantity - it.discount),
    0
  );
  const totalAmount = Math.max(0, subtotal - (activeTab.discountAmount || 0));
  const paidNum =
    activeTab.paidAmount === ""
      ? totalAmount
      : Number(activeTab.paidAmount) || 0;
  const changeAmount = Math.max(0, paidNum - totalAmount);
  const debtAmount = Math.max(0, totalAmount - paidNum);

  const executeCheckout = async (targetTab: CartTab) => {
    if (targetTab.items.length === 0) {
      showToast("Giỏ hàng đang trống", "error");
      return;
    }
    if (targetTab.paymentMethod === "TRANSFER" && !targetTab.transferVerified) {
      showToast(
        "Đã chọn Chuyển khoản — vui lòng tích xác nhận đã nhận tiền (hoặc nói 'xác nhận chuyển khoản, thanh toán')",
        "error"
      );
      return;
    }
    const targetSubtotal = targetTab.items.reduce(
      (sum, it) => sum + Math.max(0, it.product.sale_price * it.quantity - it.discount),
      0
    );
    const targetTotal = Math.max(0, targetSubtotal - (targetTab.discountAmount || 0));
    const targetPaid =
      targetTab.paidAmount === "" ? targetTotal : Number(targetTab.paidAmount) || 0;
    const targetDebt = Math.max(0, targetTotal - targetPaid);

    if (targetDebt > 0) {
      showToast("Bán tại quầy cần ghi nhận đủ tiền mặt hoặc chuyển khoản đã kiểm tra", "error");
      return;
    }
    setSubmitting(true);
    try {
      const inv = await apiRequest<Invoice>("/api/invoices", {
        method: "POST",
        body: JSON.stringify({
          customer_id: targetTab.customerId,
          items: targetTab.items.map((it) => ({
            product_id: it.product.id,
            quantity: it.quantity,
            unit_price: it.product.sale_price,
            discount: it.discount,
          })),
          discount_amount: targetTab.discountAmount || 0,
          paid_amount: targetPaid,
          payment_method: targetTab.paymentMethod,
          transfer_verified: targetTab.paymentMethod === "TRANSFER" ? targetTab.transferVerified : false,
          event_id: targetTab.eventId,
          note: targetTab.note || null,
        }),
      });
      showToast(`Thanh toán thành công hóa đơn ${inv.code}`);
      setCompletedInvoice(inv);
      // Clear current tab and reload stock
      updateActiveTab((tab) => ({
        ...createEmptyTab(tab.id),
        label: tab.label,
      }));
      loadData();
    } catch (err) {
      showToast(err instanceof Error ? err.message : "Thanh toán thất bại", "error");
    } finally {
      setSubmitting(false);
    }
  };

  const handleCheckout = () => executeCheckout(activeTab);

  const addNewTab = () => {
    const nextId = Math.max(...tabs.map((t) => t.id)) + 1;
    setTabs((prev) => [...prev, createEmptyTab(nextId)]);
    setActiveTabId(nextId);
  };

  const closeTab = (id: number) => {
    if (tabs.length === 1) return;
    const remaining = tabs.filter((t) => t.id !== id);
    setTabs(remaining);
    if (activeTabId === id) setActiveTabId(remaining[0].id);
  };

  const quickCashValues = [totalAmount, 50000, 100000, 200000, 500000].filter(
    (v, i, arr) => v > 0 && arr.indexOf(v) === i
  );

  const totalQtyInCart = activeTab.items.reduce((sum, it) => sum + it.quantity, 0);

  return (
    <div className="h-full flex flex-col lg:grid lg:grid-cols-12 overflow-hidden">
      {/* Mobile-only pane switcher (Products <-> Cart) */}
      <div className="lg:hidden grid grid-cols-2 bg-white border-b border-slate-200 shrink-0">
        <button
          type="button"
          onClick={() => setMobilePane("catalog")}
          className={`py-2.5 text-xs font-bold border-b-2 transition ${
            mobilePane === "catalog"
              ? "border-teal-700 text-teal-800 bg-teal-50/40"
              : "border-transparent text-slate-500"
          }`}
        >
          Sản phẩm ({filteredProducts.length})
        </button>
        <button
          type="button"
          onClick={() => setMobilePane("cart")}
          className={`py-2.5 text-xs font-bold border-b-2 transition ${
            mobilePane === "cart"
              ? "border-teal-700 text-teal-800 bg-teal-50/40"
              : "border-transparent text-slate-500"
          }`}
        >
          Giỏ hàng ({totalQtyInCart}){totalAmount > 0 ? ` · ${formatVND(totalAmount)}` : ""}
        </button>
      </div>

      {/* Left: Product catalog */}
      <div
        className={`${
          mobilePane === "catalog" ? "flex flex-1" : "hidden"
        } lg:flex lg:col-span-7 xl:col-span-8 flex-col bg-slate-100 border-r border-slate-200 overflow-hidden`}
      >
        <div className="p-3 bg-white border-b border-slate-200 space-y-2.5">
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                ref={searchRef}
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={handleBarcodeEnter}
                placeholder={
                  nativeApp
                    ? "Tìm tên hàng, mã SKU hoặc quét mã vạch..."
                    : "Tìm tên hàng hoặc mã SKU (nhấn Enter để thêm nhanh)..."
                }
                className="w-full pl-10 pr-4 py-2.5 rounded-xl bg-slate-50 border border-slate-300 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-600"
              />
            </div>
            <button
              type="button"
              onClick={() => {
                void loadData().then(() => showToast("Đã đồng bộ danh sách sản phẩm mới nhất"));
              }}
              title="Đồng bộ danh sách sản phẩm mới nhất từ máy chủ"
              className="inline-flex items-center justify-center p-2.5 rounded-xl border border-slate-300 bg-white hover:bg-slate-50 text-slate-600 transition shrink-0"
            >
              <RefreshCw className="w-4 h-4" />
            </button>
            {nativeApp && (
              <button
                type="button"
                onClick={() => setScannerOpen(true)}
                title={`Quét mã vạch vào ${activeTab.label}`}
                className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-teal-700 hover:bg-teal-800 text-white text-sm font-semibold shadow-xs transition shrink-0"
              >
                <ScanBarcode className="w-4 h-4" />
                <span className="hidden sm:inline">Quét mã</span>
              </button>
            )}
          </div>
          <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5">
            <button
              onClick={() => setSelectedCat(null)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                selectedCat === null
                  ? "bg-teal-700 text-white"
                  : "bg-slate-100 text-slate-700 hover:bg-slate-200"
              }`}
            >
              Tất cả ({products.length})
            </button>
            {categories.map((cat) => (
              <button
                key={cat.id}
                onClick={() => setSelectedCat(cat.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition ${
                  selectedCat === cat.id
                    ? "bg-teal-700 text-white"
                    : "bg-slate-100 text-slate-700 hover:bg-slate-200"
                }`}
              >
                {cat.name}
              </button>
            ))}
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-3">
          <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-4 gap-2.5">
            {filteredProducts.map((p) => {
              const outOfStock = p.stock_qty <= 0;
              const low = p.stock_qty <= p.min_stock && p.stock_qty > 0;
              return (
                <button
                  key={p.id}
                  onClick={() => addToCart(p)}
                  disabled={outOfStock}
                  className={`text-left p-3 rounded-xl bg-white border transition flex flex-col justify-between min-h-[112px] ${
                    outOfStock
                      ? "opacity-50 border-slate-200 cursor-not-allowed"
                      : "border-slate-200 hover:border-teal-500 hover:shadow-md active:scale-[0.99]"
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-1 mb-1">
                      <span className="text-[11px] font-semibold text-slate-400">{p.sku}</span>
                      <span
                        className={`text-[10px] font-semibold px-1.5 py-0.5 rounded-md tabular-nums ${
                          outOfStock
                            ? "bg-rose-50 text-rose-700"
                            : low
                            ? "bg-amber-50 text-amber-700"
                            : "bg-slate-100 text-slate-600"
                        }`}
                      >
                        Tồn: {p.stock_qty}
                      </span>
                    </div>
                    <p className="text-xs font-semibold text-slate-900 line-clamp-2 leading-snug">
                      {p.name}
                    </p>
                  </div>
                  <div className="mt-2 pt-2 border-t border-slate-100 flex items-baseline justify-between">
                    <span className="text-sm font-bold text-teal-700 tabular-nums">
                      {formatVND(p.sale_price)}
                    </span>
                    <span className="text-[11px] text-slate-400">/{p.unit}</span>
                  </div>
                </button>
              );
            })}
          </div>
          {filteredProducts.length === 0 && (
            <div className="text-center py-16 text-slate-400 text-sm">
              Không tìm thấy sản phẩm phù hợp
            </div>
          )}
        </div>

        {/* AI Cross-Sell Recommendations Bar (Market Basket Association Rules + TF-IDF) */}
        {aiRecs.length > 0 && (
          <div className="px-3 py-2.5 bg-white border-t border-teal-200/80 shrink-0">
            <div className="flex items-center justify-between gap-2 mb-2">
              <div className="flex items-center gap-1.5 text-xs font-bold text-teal-900">
                <Sparkles className="w-3.5 h-3.5 text-teal-700 shrink-0" />
                <span>AI Gợi ý bán kèm cho {activeTab.label}</span>
              </div>
              <span className="text-[10px] text-slate-400 hidden sm:inline">
                {aiRecBaskets > 0
                  ? `Học từ ${aiRecBaskets} hóa đơn · Luật kết hợp & Độ tương đồng`
                  : "Gợi ý thông minh theo nhóm hàng & giá"}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {aiRecs.map((rec) => {
                const prod = products.find((p) => p.id === rec.product_id);
                return (
                  <button
                    key={rec.product_id}
                    type="button"
                    disabled={!prod}
                    onClick={() => {
                      if (prod) {
                        addToCart(prod);
                        showToast(`Đã thêm gợi ý bán kèm: ${prod.name}`);
                      }
                    }}
                    className="text-left p-2 rounded-xl border border-teal-200/80 bg-teal-50/40 hover:bg-teal-50 hover:border-teal-500 transition flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <p className="text-xs font-semibold text-slate-900 truncate">{rec.name}</p>
                      <p className="text-[10px] text-teal-800/80 truncate mt-0.5" title={rec.reason}>
                        {rec.reason}
                      </p>
                    </div>
                    <div className="text-right shrink-0">
                      <p className="text-[11px] font-bold text-teal-700 tabular-nums">
                        {formatVND(rec.sale_price)}
                      </p>
                      <span className="inline-flex items-center gap-0.5 text-[10px] font-bold text-white bg-teal-700 px-1.5 py-0.5 rounded-md mt-0.5">
                        <Plus className="w-2.5 h-2.5" /> Thêm
                      </span>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Right: Cart & Checkout */}
      <div
        className={`${
          mobilePane === "cart" ? "flex flex-1" : "hidden"
        } lg:flex lg:col-span-5 xl:col-span-4 flex-col bg-white overflow-hidden`}
      >
        {/* Multi-order tabs */}
        <div className="flex items-center gap-1 px-3 pt-2.5 bg-slate-50 border-b border-slate-200 overflow-x-auto">
          {tabs.map((tab) => (
            <div
              key={tab.id}
              onClick={() => setActiveTabId(tab.id)}
              className={`flex items-center gap-1.5 px-3 py-2 rounded-t-xl text-xs font-semibold cursor-pointer border-t border-x transition ${
                tab.id === activeTab.id
                  ? "bg-white text-teal-800 border-slate-200 -mb-px"
                  : "bg-slate-100 text-slate-500 border-transparent hover:text-slate-700"
              }`}
            >
              <span>{tab.label}</span>
              {tab.items.length > 0 && (
                <span className="px-1.5 py-0.2 rounded-full bg-teal-100 text-teal-800 text-[10px]">
                  {tab.items.reduce((s, i) => s + i.quantity, 0)}
                </span>
              )}
              {tabs.length > 1 && (
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    closeTab(tab.id);
                  }}
                  className="hover:text-rose-600"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          ))}
          <button
            onClick={addNewTab}
            title="Thêm đơn mới"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 ml-1 mb-1"
          >
            <Plus className="w-4 h-4" />
          </button>
        </div>

        {/* Customer searchable combobox + Quick Add */}
        {(() => {
          const selectedCustomer =
            customers.find((c) => c.id === activeTab.customerId) ?? null;
          const displayCustomerText = selectedCustomer
            ? `${selectedCustomer.name}${selectedCustomer.phone ? ` — ${selectedCustomer.phone}` : selectedCustomer.code ? ` — ${selectedCustomer.code}` : ""}`
            : "";
          const normQ = normalizeSearch(custQuery);
          const filteredCustomers = normQ
            ? customers.filter((c) =>
                normalizeSearch(`${c.name} ${c.phone || ""} ${c.code || ""}`).includes(normQ)
              )
            : customers;
          const showWalkIn =
            !normQ || normalizeSearch("Khách lẻ (mặc định)").includes(normQ);
          const comboOptions: Array<{ id: number | null; customer?: Customer }> = [
            ...(showWalkIn ? [{ id: null }] : []),
            ...filteredCustomers.map((c) => ({ id: c.id, customer: c })),
          ];
          const safeHighlight = Math.min(
            custHighlightIdx,
            Math.max(0, comboOptions.length - 1)
          );

          const selectCustomerOption = (id: number | null) => {
            updateActiveTab((t) => ({ ...t, customerId: id }));
            setCustQuery("");
            setCustDropdownOpen(false);
            custInputRef.current?.blur();
          };

          const openQuickAddFromQuery = () => {
            const raw = custQuery.trim();
            const isPhone = /^[\d\s+.-]{6,}$/.test(raw);
            setCustForm({
              name: isPhone ? "" : raw,
              phone: isPhone ? raw.replace(/\s+/g, "") : "",
              address: "",
            });
            setCustDropdownOpen(false);
            setCustModalOpen(true);
          };

          return (
            <div className="border-b border-slate-200">
              <div className="p-3 flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-slate-400 shrink-0" />
              <div ref={custBoxRef} className="relative flex-1 min-w-0">
                <div className="relative flex items-center">
                  <input
                    ref={custInputRef}
                    type="text"
                    value={custDropdownOpen ? custQuery : displayCustomerText}
                    placeholder="Khách lẻ (mặc định) — nhập tên hoặc SĐT..."
                    onFocus={() => {
                      setCustQuery("");
                      setCustHighlightIdx(0);
                      setCustDropdownOpen(true);
                    }}
                    onChange={(e) => {
                      setCustQuery(e.target.value);
                      setCustHighlightIdx(0);
                      if (!custDropdownOpen) setCustDropdownOpen(true);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "ArrowDown") {
                        e.preventDefault();
                        if (!custDropdownOpen) {
                          setCustDropdownOpen(true);
                        } else if (comboOptions.length > 0) {
                          setCustHighlightIdx((i) => (i + 1) % comboOptions.length);
                        }
                      } else if (e.key === "ArrowUp") {
                        e.preventDefault();
                        if (comboOptions.length > 0) {
                          setCustHighlightIdx(
                            (i) => (i - 1 + comboOptions.length) % comboOptions.length
                          );
                        }
                      } else if (e.key === "Enter" && custDropdownOpen) {
                        e.preventDefault();
                        if (comboOptions[safeHighlight]) {
                          selectCustomerOption(comboOptions[safeHighlight].id);
                        } else if (custQuery.trim()) {
                          openQuickAddFromQuery();
                        }
                      } else if (e.key === "Escape") {
                        setCustDropdownOpen(false);
                        setCustQuery("");
                        custInputRef.current?.blur();
                      }
                    }}
                    className="w-full text-sm border border-slate-200 rounded-lg pl-2.5 pr-12 py-1.5 bg-slate-50 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-600 placeholder:text-slate-600"
                  />
                  <div className="absolute right-1.5 flex items-center gap-0.5">
                    {(selectedCustomer || custQuery) && (
                      <button
                        type="button"
                        onMouseDown={(e) => e.preventDefault()}
                        onClick={() => {
                          setCustQuery("");
                          if (selectedCustomer) {
                            updateActiveTab((t) => ({ ...t, customerId: null }));
                          }
                          custInputRef.current?.focus();
                        }}
                        title="Xóa tìm kiếm"
                        className="p-1 rounded text-slate-400 hover:text-slate-700 hover:bg-slate-200/70 transition"
                      >
                        <X className="w-3.5 h-3.5" />
                      </button>
                    )}
                    <button
                      type="button"
                      onMouseDown={(e) => e.preventDefault()}
                      onClick={() => {
                        if (custDropdownOpen) {
                          setCustDropdownOpen(false);
                          setCustQuery("");
                        } else {
                          custInputRef.current?.focus();
                        }
                      }}
                      className="p-1 rounded text-slate-400 hover:text-slate-700 transition"
                    >
                      <ChevronDown
                        className={`w-3.5 h-3.5 transition-transform ${
                          custDropdownOpen ? "rotate-180" : ""
                        }`}
                      />
                    </button>
                  </div>
                </div>

                {custDropdownOpen && (
                  <div className="absolute left-0 right-0 top-full mt-1 z-40 bg-white border border-slate-200 rounded-xl shadow-lg max-h-60 overflow-y-auto py-1">
                    {comboOptions.map((opt, idx) => {
                      const active = activeTab.customerId === opt.id;
                      const highlighted = idx === safeHighlight;
                      return (
                        <button
                          key={opt.id ?? "walk-in"}
                          type="button"
                          onMouseDown={(e) => e.preventDefault()}
                          onMouseEnter={() => setCustHighlightIdx(idx)}
                          onClick={() => selectCustomerOption(opt.id)}
                          className={`w-full px-3 py-2 text-left text-xs flex items-center justify-between gap-2 transition ${
                            highlighted
                              ? "bg-teal-50 text-teal-900"
                              : "text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          <div className="min-w-0">
                            {opt.customer ? (
                              <>
                                <p className="font-semibold text-slate-900 truncate" data-no-i18n="true">
                                  {opt.customer.name}
                                </p>
                                <p className="text-[11px] text-slate-500 truncate tabular-nums">
                                  {opt.customer.phone || opt.customer.code}
                                  {opt.customer.points > 0 ? ` · ${opt.customer.points} điểm` : ""}
                                </p>
                              </>
                            ) : (
                              <p className="font-medium text-slate-700">Khách lẻ (mặc định)</p>
                            )}
                          </div>
                          {active && <Check className="w-3.5 h-3.5 text-teal-700 shrink-0" />}
                        </button>
                      );
                    })}

                    {comboOptions.length === 0 && (
                      <div className="px-3 py-2.5 text-xs text-slate-500 text-center">
                        Không tìm thấy khách hàng phù hợp
                      </div>
                    )}

                    {custQuery.trim() && (
                      <div className="border-t border-slate-100 mt-1 pt-1 px-1.5">
                        <button
                          type="button"
                          onMouseDown={(e) => e.preventDefault()}
                          onClick={openQuickAddFromQuery}
                          className="w-full flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-semibold text-teal-700 hover:bg-teal-50 transition"
                        >
                          <UserPlus className="w-3.5 h-3.5 shrink-0" />
                          <span className="truncate">
                            Thêm khách hàng "{custQuery.trim()}"
                          </span>
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => {
                  setCustForm({ name: "", phone: "", address: "" });
                  setCustModalOpen(true);
                }}
                title="Thêm khách hàng mới"
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-teal-50 hover:bg-teal-100 text-teal-800 border border-teal-200 text-xs font-semibold shrink-0 transition"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Thêm KH</span>
              </button>
              </div>
              {selectedCustomer && customerSegments[String(selectedCustomer.id)] && (() => {
                const seg = customerSegments[String(selectedCustomer.id)];
                const toneMap: Record<string, string> = {
                  emerald: "bg-emerald-50 text-emerald-800 border-emerald-200",
                  teal: "bg-teal-50 text-teal-800 border-teal-200",
                  sky: "bg-sky-50 text-sky-800 border-sky-200",
                  amber: "bg-amber-50 text-amber-800 border-amber-200",
                  slate: "bg-slate-100 text-slate-700 border-slate-200",
                };
                return (
                  <div className="px-3 pb-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                    <div className="flex items-center gap-1.5 min-w-0">
                      <span
                        className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-semibold border shrink-0 ${
                          toneMap[seg.tone] || toneMap.slate
                        }`}
                      >
                        <Sparkles className="w-3 h-3" />
                        AI: {seg.segment_label}
                      </span>
                      <span className="text-slate-500 truncate" title={seg.action_hint}>
                        {seg.action_hint}
                      </span>
                    </div>
                    {seg.suggested_discount_pct > 0 && subtotal > 0 && (
                      <button
                        type="button"
                        onClick={() => {
                          const disc = Math.round((subtotal * seg.suggested_discount_pct) / 100);
                          updateActiveTab((t) => ({ ...t, discountAmount: disc }));
                          showToast(`Đã áp dụng ưu đãi AI ${seg.suggested_discount_pct}% (${formatVND(disc)})`);
                        }}
                        className="px-2 py-0.5 rounded-lg bg-teal-700 hover:bg-teal-800 text-white font-semibold shrink-0 transition"
                      >
                        Áp ưu đãi {seg.suggested_discount_pct}%
                      </button>
                    )}
                  </div>
                );
              })()}
            </div>
          );
        })()}

        {/* Cart Items + APK floating barcode bubble right above Tổng tiền hàng */}
        <div className="relative flex-1 min-h-0 flex flex-col">
          <div
            className={`flex-1 overflow-y-auto divide-y divide-slate-100 px-3 ${
              nativeApp ? "pb-20" : ""
            }`}
          >
            {activeTab.items.length === 0 ? (
              <div className="h-full flex flex-col items-center justify-center text-slate-400 text-sm py-12 text-center px-4">
                <p className="font-medium">Chưa có sản phẩm trong đơn</p>
                <p className="text-xs mt-1">
                  {nativeApp
                    ? `Chọn sản phẩm hoặc chạm bong bóng quét mã để thêm vào ${activeTab.label}`
                    : "Chọn sản phẩm bên trái để thêm vào đơn"}
                </p>
              </div>
            ) : (
              activeTab.items.map((item) => (
                <div key={item.product.id} className="py-2.5 flex items-center gap-2">
                  <div className="flex-1 min-w-0">
                    <p className="text-xs font-semibold text-slate-900 truncate">{item.product.name}</p>
                    <p className="text-[11px] text-slate-500 tabular-nums">
                      {formatVND(item.product.sale_price)} × {item.quantity}
                    </p>
                  </div>
                  <div className="flex items-center gap-1">
                    <button
                      onClick={() => updateQty(item.product.id, -1)}
                      className="w-6 h-6 rounded-md border border-slate-200 flex items-center justify-center hover:bg-slate-100"
                    >
                      <Minus className="w-3 h-3" />
                    </button>
                    <span className="w-7 text-center text-xs font-bold tabular-nums">{item.quantity}</span>
                    <button
                      onClick={() => updateQty(item.product.id, 1)}
                      className="w-6 h-6 rounded-md border border-slate-200 flex items-center justify-center hover:bg-slate-100"
                    >
                      <Plus className="w-3 h-3" />
                    </button>
                  </div>
                  <div className="w-20 text-right text-xs font-bold text-slate-900 tabular-nums">
                    {formatVND(item.product.sale_price * item.quantity - item.discount)}
                  </div>
                  <button
                    onClick={() => removeItem(item.product.id)}
                    className="p-1 text-slate-400 hover:text-rose-600"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>

          {/* Floating Barcode Bubble (APK only) positioned on the right right above Tổng tiền hàng */}
          {nativeApp && (
            <button
              type="button"
              onClick={() => setScannerOpen(true)}
              aria-label={`Quét mã vạch vào ${activeTab.label}`}
              title={`Quét mã vạch vào ${activeTab.label}`}
              className="absolute right-4 bottom-3.5 z-20 w-14 h-14 rounded-full bg-teal-700 hover:bg-teal-800 active:scale-95 text-white shadow-lg shadow-teal-900/35 ring-4 ring-white flex items-center justify-center transition"
            >
              <ScanBarcode className="w-6 h-6" />
              <span
                className="absolute -top-1 -right-1 min-w-[22px] px-1.5 py-0.5 rounded-full bg-slate-900 text-white text-[10px] font-bold leading-none text-center shadow-xs"
                data-no-i18n="true"
              >
                {activeTab.label.replace(/^Đơn\s*/i, "#")}
              </span>
            </button>
          )}
        </div>

        {/* Summary & Payment */}
        <div className="p-3.5 border-t border-slate-200 bg-slate-50 space-y-3">
          <div className="space-y-1.5 text-sm">
            <div className="flex justify-between text-slate-600 tabular-nums">
              <span>Tổng tiền hàng</span>
              <span className="font-medium">{formatVND(subtotal)}</span>
            </div>
            <div className="flex items-center justify-between gap-2 text-slate-600">
              <span>Giảm giá (VNĐ)</span>
              <MoneyInput
                value={activeTab.discountAmount || ""}
                allowEmpty
                onChange={(val) => updateActiveTab((t) => ({ ...t, discountAmount: val }))}
                placeholder="0"
                className="w-28 text-right px-2 py-1 rounded-lg border border-slate-300 bg-white text-xs font-semibold tabular-nums"
              />
            </div>
            <div className="flex justify-between items-baseline pt-1 border-t border-slate-200">
              <span className="font-bold text-slate-900">Khách cần trả</span>
              <span className="text-xl font-bold text-teal-700 tabular-nums">{formatVND(totalAmount)}</span>
            </div>
          </div>

          {/* Payment Methods — v0.74 FR-17: Cash or verified bank transfer only */}
          <div className="grid grid-cols-2 gap-2">
            {(
              [
                { k: "CASH", label: "Tiền mặt", icon: Banknote },
                { k: "TRANSFER", label: "Chuyển khoản", icon: QrCode },
              ] as const
            ).map((pm) => {
              const Icon = pm.icon;
              const active = activeTab.paymentMethod === pm.k;
              return (
                <button
                  key={pm.k}
                  type="button"
                  onClick={() =>
                    updateActiveTab((t) => ({
                      ...t,
                      paymentMethod: pm.k,
                      transferVerified: pm.k === "TRANSFER" ? t.transferVerified : false,
                      paidAmount: "",
                    }))
                  }
                  className={`flex items-center justify-center gap-2 py-2.5 rounded-xl border text-xs font-semibold transition ${
                    active
                      ? "bg-teal-700 text-white border-teal-700"
                      : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  <span>{pm.label}</span>
                </button>
              );
            })}
          </div>

          {activeTab.paymentMethod === "TRANSFER" && (
            <label className="flex items-center gap-2 px-3 py-2 rounded-xl bg-teal-50/70 border border-teal-200 text-xs font-medium text-teal-900 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={activeTab.transferVerified}
                onChange={(e) =>
                  updateActiveTab((t) => ({ ...t, transferVerified: e.target.checked }))
                }
                className="rounded text-teal-700 focus:ring-teal-600"
              />
              <span>Đã kiểm tra tiền chuyển khoản vào tài khoản</span>
            </label>
          )}

          {/* Cash received & change */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="text-slate-600 font-medium">Khách thanh toán</span>
              <MoneyInput
                value={activeTab.paidAmount === "" ? "" : Number(activeTab.paidAmount)}
                allowEmpty
                onEmptyChange={(empty) => {
                  if (empty) updateActiveTab((t) => ({ ...t, paidAmount: "" }));
                }}
                onChange={(val) => updateActiveTab((t) => ({ ...t, paidAmount: String(val) }))}
                placeholder={formatMoneyInput(totalAmount)}
                className="w-32 text-right px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-sm font-bold tabular-nums"
              />
            </div>
            {activeTab.paymentMethod === "CASH" && totalAmount > 0 && (
              <div className="flex flex-wrap gap-1">
                {quickCashValues.slice(0, 4).map((val) => (
                  <button
                    key={val}
                    type="button"
                    onClick={() => updateActiveTab((t) => ({ ...t, paidAmount: String(val) }))}
                    className="px-2 py-1 rounded-md bg-white border border-slate-200 text-[11px] font-medium text-slate-700 hover:border-teal-500 tabular-nums"
                  >
                    {formatVND(val)}
                  </button>
                ))}
              </div>
            )}
            {changeAmount > 0 && (
              <div className="flex justify-between text-xs font-semibold text-emerald-700 tabular-nums">
                <span>Tiền thừa trả khách:</span>
                <span>{formatVND(changeAmount)}</span>
              </div>
            )}
            {debtAmount > 0 && (
              <div className="flex justify-between text-xs font-semibold text-rose-700 tabular-nums">
                <span>Ghi công nợ khách hàng:</span>
                <span>{formatVND(debtAmount)}</span>
              </div>
            )}
          </div>

          <button
            onClick={handleCheckout}
            disabled={submitting || activeTab.items.length === 0}
            className="w-full py-3 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white font-bold text-sm flex items-center justify-center gap-2 shadow-sm transition"
          >
            <CheckCircle2 className="w-5 h-5" />
            <span>{submitting ? "Đang xử lý..." : `THANH TOÁN (${formatVND(totalAmount)})`}</span>
          </button>
        </div>
      </div>

      <ReceiptModal invoice={completedInvoice} onClose={() => setCompletedInvoice(null)} />

      <Modal open={custModalOpen} onClose={() => setCustModalOpen(false)} title="Thêm khách hàng nhanh" size="sm">
        <form onSubmit={handleQuickAddCustomer} className="space-y-3.5">
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Tên khách hàng *</label>
            <input
              required
              autoFocus
              value={custForm.name}
              onChange={(e) => setCustForm({ ...custForm, name: e.target.value })}
              placeholder="VD: Nguyễn Minh Anh"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Số điện thoại</label>
            <input
              value={custForm.phone}
              onChange={(e) => setCustForm({ ...custForm, phone: e.target.value })}
              placeholder="VD: 0912345678"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Địa chỉ</label>
            <input
              value={custForm.address}
              onChange={(e) => setCustForm({ ...custForm, address: e.target.value })}
              placeholder="Không bắt buộc"
              className="w-full px-3 py-2 rounded-xl border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-600"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
            <button
              type="button"
              onClick={() => setCustModalOpen(false)}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-700"
            >
              Hủy
            </button>
            <button
              type="submit"
              disabled={custSaving || !custForm.name.trim()}
              className="px-4 py-2 rounded-xl bg-teal-700 hover:bg-teal-800 disabled:opacity-50 text-white text-sm font-semibold"
            >
              {custSaving ? "Đang lưu..." : "Lưu & Chọn"}
            </button>
          </div>
        </form>
      </Modal>

      {nativeApp && (
        <BarcodeScannerModal
          open={scannerOpen}
          onClose={() => setScannerOpen(false)}
          onDetected={handleBarcodeCode}
          continuous
          title={`Quét mã vào ${activeTab.label}`}
          subtitle="Đưa mã vạch sản phẩm vào camera hoặc chọn ảnh để thêm nhanh vào đơn đang chọn"
        />
      )}
    </div>
  );
}

export type UserRole = "ADMIN" | "MANAGER" | "PLANNER" | "CASHIER" | "WAREHOUSE";

export interface User {
  id: number;
  username: string;
  full_name: string;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  store_name?: string | null;
  parent_owner_id?: number | null;
  permissions?: string[];
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface Category {
  id: number;
  name: string;
  description?: string | null;
  color: string;
  product_count: number;
}

export interface Product {
  id: number;
  sku: string;
  barcode?: string | null;
  name: string;
  category_id?: number | null;
  category_name?: string | null;
  unit: string;
  cost_price: number;
  sale_price: number;
  stock_qty: number;
  min_stock: number;
  is_active: boolean;
  created_at: string;
}

export interface Customer {
  id: number;
  code: string;
  name: string;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  group_name: string;
  points: number;
  total_spent: number;
  debt: number;
  note?: string | null;
  created_at: string;
}

export interface Supplier {
  id: number;
  code: string;
  name: string;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  tax_code?: string | null;
  total_purchased: number;
  debt: number;
  note?: string | null;
  created_at: string;
}

export interface InvoiceItem {
  id: number;
  product_id?: number | null;
  product_name: string;
  sku: string;
  unit: string;
  quantity: number;
  unit_price: number;
  cost_price: number;
  discount: number;
  line_total: number;
}

export interface Invoice {
  cashier_id?: number | null;
  shift_id?: number | null;
  till_id?: number | null;
  shift_label?: string;
  redeemed_points?: number;
  earned_points?: number | null;
  id: number;
  code: string;
  customer_id?: number | null;
  customer_name: string;
  cashier_name: string;
  subtotal: number;
  discount_amount: number;
  total_amount: number;
  paid_amount: number;
  change_amount: number;
  debt_amount: number;
  cogs_total: number;
  payment_method: "CASH" | "TRANSFER" | "CARD" | "DEBT";
  transfer_verified?: boolean;
  event_id?: string | null;
  status: "COMPLETED" | "CANCELLED";
  note?: string | null;
  created_at: string;
  items: InvoiceItem[];
}

export interface ReturnItem {
  id: number;
  product_id?: number | null;
  product_name: string;
  sku: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  condition?: "SELLABLE" | "QUARANTINED" | "PENDING" | "MIXED";
}

export interface ReturnOrder {
  id: number;
  code: string;
  invoice_id: number;
  invoice_code: string;
  customer_name: string;
  staff_name: string;
  completed_at?: string | null;
  refund_amount: number;
  refund_history?: Array<{
    actor_name: string;
    previous_status: string;
    refund_status: string;
    refund_ref?: string | null;
    note?: string | null;
    amount: number;
    created_at: string;
  }>;
  refund_status?: "PENDING" | "REFUNDED" | "RECONCILE";
  refund_ref?: string | null;
  event_id?: string | null;
  reason?: string | null;
  status: string;
  created_at: string;
  items: ReturnItem[];
}

export interface PurchaseReceiptItem {
  id: number;
  product_id?: number | null;
  product_name: string;
  sku: string;
  quantity: number;
  unit_cost: number;
  line_total: number;
}

export interface PurchaseReceipt {
  id: number;
  code: string;
  supplier_id?: number | null;
  supplier_name: string;
  staff_name: string;
  subtotal: number;
  discount_amount: number;
  total_amount: number;
  paid_amount: number;
  debt_amount: number;
  status: string;
  note?: string | null;
  created_at: string;
  items: PurchaseReceiptItem[];
}

export interface StocktakeItem {
  id: number;
  product_id?: number | null;
  product_name: string;
  sku: string;
  system_qty: number;
  actual_qty: number;
  diff_qty: number;
  unit_cost: number;
  diff_value: number;
}

export interface Stocktake {
  id: number;
  code: string;
  staff_name: string;
  total_diff_qty: number;
  total_diff_value: number;
  status: string;
  note?: string | null;
  created_at: string;
  items: StocktakeItem[];
}

export interface StockLedger {
  id: number;
  product_id: number;
  product_name: string;
  sku: string;
  ref_type: string;
  ref_code: string;
  qty_change: number;
  qty_after: number;
  unit_cost: number;
  note?: string | null;
  staff_name: string;
  created_at: string;
}

export interface DashboardSummary {
  kpis: {
    today_revenue: number;
    today_orders: number;
    today_profit: number;
    today_returns: number;
    month_revenue: number;
    month_profit: number;
    month_orders: number;
    inventory_value: number;
    total_products: number;
    low_stock_count: number;
    total_customers: number;
  };
  revenue_chart: Array<{ date: string; label: string; revenue: number; profit: number; orders: number }>;
  top_products: Array<{ name: string; sku: string; quantity: number; revenue: number }>;
  category_revenue: Array<{ name: string; color: string; revenue: number }>;
  low_stock_products: Array<{
    id: number;
    sku: string;
    name: string;
    category_name: string;
    stock_qty: number;
    min_stock: number;
    unit: string;
  }>;
  recent_invoices: Array<{
    id: number;
    code: string;
    customer_name: string;
    cashier_name: string;
    total_amount: number;
    payment_method: string;
    status: string;
    created_at: string;
  }>;
}

export interface ReportOverview {
  period: { from: string; to: string };
  summary: {
    orders_count: number;
    returns_count: number;
    gross_revenue: number;
    total_discount: number;
    total_refunds: number;
    actual_revenue: number;
    total_cogs: number;
    gross_profit: number;
    gross_margin: number | null;
    returned_value: number;
    recovered_cost: number;
    pending_refunds: number;
    reconcile_refunds: number;
    estimated_refund_dates: number;
    missing_return_cost: number;
    inventory_value: number;
    retail_value: number;
    customer_debt: number;
    supplier_debt: number;
  };
  payment_breakdown: Array<{ method: string; amount: number }>;
  daily: Array<{ date: string; label: string; orders: number; revenue: number; cogs: number; profit: number }>;
  top_products: Array<{ sku: string; name: string; quantity: number; revenue: number; cogs: number; profit: number }>;
  inventory_items: Array<{
    sku: string;
    name: string;
    category: string;
    unit: string;
    stock_qty: number;
    min_stock: number;
    cost_price: number;
    sale_price: number;
    stock_value: number;
  }>;
}

export interface AiCrossSellItem {
  product_id: number;
  sku: string;
  name: string;
  unit: string;
  sale_price: number;
  stock_qty: number;
  category_name?: string | null;
  confidence_pct: number;
  lift?: number | null;
  support_pct?: number | null;
  score: number;
  method: "ASSOCIATION_RULE" | "TFIDF_SIMILARITY" | "POPULAR_FALLBACK";
  reason: string;
}

export interface AiCrossSellResponse {
  algorithm: string;
  total_baskets_analyzed: number;
  recommendations: AiCrossSellItem[];
}

export type CustomerSegmentKey = "VIP" | "LOYAL" | "POTENTIAL" | "AT_RISK" | "NEW";

export interface AiCustomerSegment {
  customer_id: number;
  code: string;
  name: string;
  segment: CustomerSegmentKey;
  segment_label: string;
  tier: CustomerSegmentKey;
  tier_label: string;
  tier_reason?: string;
  gross_amount?: number;
  returned_amount?: number;
  fully_returned?: number;
  next_tier?: { label: string; orders_left: number; amount_left: number } | null;
  peer_count: number | null;
  tone: "emerald" | "teal" | "sky" | "amber" | "slate";
  recency_days: number;
  frequency: number;
  monetary: number;
  rfm_score: number;
  suggested_discount_pct: number;
  action_hint: string;
}

export interface AiCustomerSegmentsResponse {
  algorithm: string;
  total_customers: number;
  active_customers_clustered: number;
  segment_counts: Record<CustomerSegmentKey, number>;
  segments_by_customer_id: Record<string, AiCustomerSegment>;
}

export interface AiOrderAnomaly {
  invoice_id: number;
  invoice_code: string;
  cashier_name: string;
  customer_name: string;
  total_amount: number;
  risk_level: "HIGH" | "MEDIUM";
  anomaly_score: number;
  iso_outlier: boolean;
  reasons: string[];
  created_at: string;
}

export interface AiOrderAnomaliesResponse {
  algorithm: string;
  summary: {
    total_checked: number;
    flagged_count: number;
    high_risk_count: number;
    medium_risk_count: number;
  };
  anomalies_by_invoice_id: Record<string, AiOrderAnomaly>;
  top_alerts: AiOrderAnomaly[];
}

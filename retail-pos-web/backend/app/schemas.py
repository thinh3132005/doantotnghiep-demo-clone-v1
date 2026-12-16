from datetime import datetime
from pydantic import BaseModel, Field


# ---------- AUTH & STAFF ----------
class LoginRequest(BaseModel):
    username: str
    password: str
    login_role: str | None = None


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    store_name: str | None = None
    parent_owner_id: int | None = None
    permissions: list[str] = Field(default_factory=list)
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class StaffCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=100)
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    store_name: str | None = None
    role: str = Field(default="CASHIER", pattern="^(ADMIN|MANAGER|PLANNER|CASHIER|WAREHOUSE)$")
    permissions: list[str] | None = None


class StaffUpdate(BaseModel):
    expected_permissions: list[str] | None = None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    store_name: str | None = None
    role: str | None = Field(default=None, pattern="^(ADMIN|MANAGER|PLANNER|CASHIER|WAREHOUSE)$")
    permissions: list[str] | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=100)


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=100)


class RegisterOtpRequest(BaseModel):
    store_name: str = Field(min_length=2, max_length=150)
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=120)
    phone: str = Field(min_length=9, max_length=20)
    date_of_birth: str = Field(min_length=8, max_length=20)
    gender: str = Field(min_length=2, max_length=20)
    address: str = Field(min_length=5, max_length=255)
    id_number: str = Field(min_length=9, max_length=30)


class RegisterVerifyRequest(RegisterOtpRequest):
    password: str = Field(min_length=6, max_length=100)
    otp_code: str = Field(min_length=6, max_length=6)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    full_name: str = Field(min_length=2, max_length=120)
    email: str | None = None
    phone: str | None = None
    password: str = Field(min_length=6, max_length=100)


class ForgotPasswordRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=120)


class ResetPasswordRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=120)
    otp_code: str = Field(min_length=6, max_length=6)
    new_password: str = Field(min_length=6, max_length=100)


# ---------- CATEGORY & PRODUCT ----------
class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    color: str = "#0f766e"


class CategoryOut(BaseModel):
    id: int
    name: str
    description: str | None = None
    color: str
    product_count: int = 0

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    sku: str = Field(min_length=2, max_length=50)
    barcode: str | None = None
    name: str = Field(min_length=1, max_length=180)
    category_id: int | None = None
    unit: str = "Cái"
    cost_price: float = Field(ge=0)
    sale_price: float = Field(ge=0)
    stock_qty: int = Field(default=0, ge=0)
    min_stock: int = Field(default=10, ge=0)
    is_active: bool = True


class ProductUpdate(BaseModel):
    sku: str | None = None
    barcode: str | None = None
    name: str | None = None
    category_id: int | None = None
    unit: str | None = None
    cost_price: float | None = Field(default=None, ge=0)
    sale_price: float | None = Field(default=None, ge=0)
    min_stock: int | None = Field(default=None, ge=0)
    is_active: bool | None = None


class ProductOut(BaseModel):
    id: int
    sku: str
    barcode: str | None = None
    name: str
    category_id: int | None = None
    category_name: str | None = None
    unit: str
    cost_price: float
    sale_price: float
    stock_qty: int
    min_stock: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ---------- CUSTOMER & SUPPLIER ----------
class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    group_name: str = "Khách lẻ"
    note: str | None = None


class CustomerUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    group_name: str | None = None
    note: str | None = None


class CustomerOut(BaseModel):
    id: int
    code: str
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    group_name: str
    points: int
    total_spent: float
    debt: float
    note: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SupplierCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_code: str | None = None
    note: str | None = None


class SupplierUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_code: str | None = None
    note: str | None = None


class SupplierOut(BaseModel):
    id: int
    code: str
    name: str
    phone: str | None = None
    email: str | None = None
    address: str | None = None
    tax_code: str | None = None
    total_purchased: float
    debt: float
    note: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class DebtPaymentCreate(BaseModel):
    amount: float = Field(gt=0)
    payment_method: str = Field(default="CASH", pattern="^(CASH|TRANSFER|CARD)$")
    note: str | None = None


# ---------- INVOICE & RETURN ----------
class InvoiceItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    unit_price: float | None = Field(default=None, ge=0)
    discount: float = Field(default=0, ge=0)


class InvoiceCreate(BaseModel):
    redeem_points: int = Field(default=0, ge=0, strict=True)
    customer_id: int | None = None
    items: list[InvoiceItemIn] = Field(min_length=1)
    discount_amount: float = Field(default=0, ge=0)
    paid_amount: float = Field(default=0, ge=0)
    payment_method: str = Field(default="CASH", pattern="^(CASH|TRANSFER|CARD|DEBT)$")
    transfer_verified: bool = False
    event_id: str | None = Field(default=None, max_length=128)
    note: str | None = None


class InvoiceItemOut(BaseModel):
    id: int
    product_id: int | None = None
    product_name: str
    sku: str
    unit: str
    quantity: int
    unit_price: float
    cost_price: float
    discount: float
    line_total: float

    model_config = {"from_attributes": True}


class InvoiceOut(BaseModel):
    cashier_id: int | None = None
    till_id: int | None = None
    shift_id: int | None = None
    shift_label: str = "Chưa có dữ liệu ca"
    redeemed_points: int = 0
    earned_points: int | None = None
    id: int
    code: str
    customer_id: int | None = None
    customer_name: str = "Khách lẻ"
    cashier_name: str = ""
    subtotal: float
    discount_amount: float
    total_amount: float
    paid_amount: float
    change_amount: float
    debt_amount: float
    cogs_total: float
    payment_method: str
    transfer_verified: bool = False
    event_id: str | None = None
    status: str
    note: str | None = None
    created_at: datetime
    items: list[InvoiceItemOut] = []


class ReturnItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    condition: str = Field(default="SELLABLE", pattern="^(SELLABLE|QUARANTINED)$")


class ReturnOrderCreate(BaseModel):
    expected_return_count: int = Field(default=0, ge=0)
    invoice_id: int
    items: list[ReturnItemIn] = Field(min_length=1)
    reason: str | None = None
    event_id: str | None = Field(default=None, max_length=128)
    refund_status: str = Field(default="PENDING", pattern="^(PENDING|REFUNDED|RECONCILE)$")
    refund_ref: str | None = Field(default=None, max_length=80)


class ReturnRefundUpdate(BaseModel):
    payout_method: str | None = Field(default=None, pattern="^(CASH|TRANSFER|CARD)$")
    note: str | None = Field(default=None, max_length=500)
    expected_status: str | None = None

    refund_status: str = Field(pattern="^(PENDING|REFUNDED|RECONCILE)$")
    refund_ref: str | None = Field(default=None, max_length=80)


class ReturnItemOut(BaseModel):
    id: int
    product_id: int | None = None
    product_name: str
    sku: str
    quantity: int
    unit_price: float
    line_total: float
    condition: str = "SELLABLE"

    model_config = {"from_attributes": True}


class RefundEventOut(BaseModel):
    model_config = {"from_attributes": True}
    actor_id: int
    actor_name: str
    previous_status: str
    refund_status: str
    refund_ref: str | None
    note: str | None
    amount: float
    created_at: datetime


class ReturnOrderOut(BaseModel):
    completed_at: datetime | None = None
    refund_history: list[RefundEventOut] = Field(default_factory=list)
    id: int
    code: str
    invoice_id: int
    invoice_code: str
    customer_name: str = "Khách lẻ"
    staff_name: str = ""
    refund_amount: float
    refund_status: str = "PENDING"
    refund_ref: str | None = None
    event_id: str | None = None
    reason: str | None = None
    status: str
    created_at: datetime
    items: list[ReturnItemOut] = []


# ---------- INVENTORY (PURCHASE, STOCKTAKE, LEDGER) ----------
class PurchaseItemIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)
    unit_cost: float = Field(ge=0)


class PurchaseReceiptCreate(BaseModel):
    supplier_id: int | None = None
    items: list[PurchaseItemIn] = Field(min_length=1)
    discount_amount: float = Field(default=0, ge=0)
    paid_amount: float = Field(default=0, ge=0)
    note: str | None = None


class PurchaseReceiptItemOut(BaseModel):
    id: int
    product_id: int | None = None
    product_name: str
    sku: str
    quantity: int
    unit_cost: float
    line_total: float

    model_config = {"from_attributes": True}


class PurchaseReceiptOut(BaseModel):
    id: int
    code: str
    supplier_id: int | None = None
    supplier_name: str = "NCC lẻ"
    staff_name: str = ""
    subtotal: float
    discount_amount: float
    total_amount: float
    paid_amount: float
    debt_amount: float
    status: str
    note: str | None = None
    created_at: datetime
    items: list[PurchaseReceiptItemOut] = []


class StocktakeItemIn(BaseModel):
    product_id: int
    actual_qty: int = Field(ge=0)


class StocktakeCreate(BaseModel):
    items: list[StocktakeItemIn] = Field(min_length=1)
    note: str | None = None


class StocktakeItemOut(BaseModel):
    id: int
    product_id: int | None = None
    product_name: str
    sku: str
    system_qty: int
    actual_qty: int
    diff_qty: int
    unit_cost: float
    diff_value: float

    model_config = {"from_attributes": True}


class StocktakeOut(BaseModel):
    id: int
    code: str
    staff_name: str = ""
    total_diff_qty: int
    total_diff_value: float
    status: str
    note: str | None = None
    created_at: datetime
    items: list[StocktakeItemOut] = []


class StockLedgerOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    sku: str
    ref_type: str
    ref_code: str
    qty_change: int
    qty_after: int
    unit_cost: float
    note: str | None = None
    staff_name: str = ""
    created_at: datetime

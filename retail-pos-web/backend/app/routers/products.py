from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import warehouse_sync as wh
from app.models import Category, Product, StockLedger, User
from app.schemas import CategoryCreate, CategoryOut, ProductCreate, ProductOut, ProductUpdate
from app.security import get_store_owner_id, is_store_owner, require_permission, require_store_owner
from app.sialite_sync import sync_inventory_snapshot_to_sialite

router = APIRouter(prefix="/api", tags=["Products & Categories"])


def _serialize_product(p: Product, mask_cost: bool = False) -> ProductOut:
    return ProductOut(
        id=p.id,
        sku=p.sku,
        barcode=p.barcode,
        name=p.name,
        category_id=p.category_id,
        category_name=p.category.name if p.category else None,
        unit=p.unit,
        cost_price=0.0 if mask_cost else p.cost_price,
        sale_price=p.sale_price,
        stock_qty=p.stock_qty,
        min_stock=p.min_stock,
        is_active=p.is_active,
        created_at=p.created_at,
    )


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos", "invoices", "customers")),
):
    oid = get_store_owner_id(current_user)
    rows = db.execute(
        select(Category, func.count(Product.id).label("cnt"))
        .outerjoin(Product, (Product.category_id == Category.id) & (Product.owner_id == oid))
        .where(Category.owner_id == oid)
        .group_by(Category.id)
        .order_by(Category.name)
    ).all()
    return [
        CategoryOut(
            id=cat.id,
            name=cat.name,
            description=cat.description,
            color=cat.color,
            product_count=cnt,
        )
        for cat, cnt in rows
    ]


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(
    body: CategoryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    exists = db.scalar(
        select(Category).where(
            Category.owner_id == current_user.id,
            func.lower(Category.name) == body.name.strip().lower(),
        )
    )
    if exists:
        raise HTTPException(status_code=400, detail="Tên danh mục đã tồn tại")
    cat = Category(
        owner_id=current_user.id,
        name=body.name.strip(),
        description=body.description,
        color=body.color,
    )
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return CategoryOut(id=cat.id, name=cat.name, description=cat.description, color=cat.color, product_count=0)


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    cat = db.scalar(select(Category).where(Category.id == category_id, Category.owner_id == current_user.id))
    if not cat:
        raise HTTPException(status_code=404, detail="Không tìm thấy danh mục")
    db.delete(cat)
    db.commit()
    return {"message": "Đã xóa danh mục"}


@router.get("/products", response_model=list[ProductOut])
def list_products(
    search: str | None = Query(default=None),
    category_id: int | None = Query(default=None),
    low_stock: bool = Query(default=False),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos", "invoices", "customers")),
):
    oid = get_store_owner_id(current_user)
    mask_cost = not is_store_owner(current_user)
    stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.owner_id == oid)
    )
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.where(or_(Product.name.ilike(q), Product.sku.ilike(q), Product.barcode.ilike(q)))
    if category_id is not None:
        stmt = stmt.where(Product.category_id == category_id)
    if low_stock and not wh.binding(oid):
        stmt = stmt.where(Product.stock_qty <= Product.min_stock)
    if active_only:
        stmt = stmt.where(Product.is_active.is_(True))
    stmt = stmt.order_by(Product.id.desc())
    products = wh.with_stock(oid, db.scalars(stmt))
    if low_stock:
        products = [p for p in products if p.stock_qty <= p.min_stock]
    return [_serialize_product(p, mask_cost=mask_cost) for p in products]


@router.post("/products", response_model=ProductOut, status_code=201)
def create_product(
    body: ProductCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    if wh.binding(current_user.id) and body.stock_qty:
        raise HTTPException(409, "Hãy nhập tồn đầu tại Kho.")
    sku = body.sku.strip().upper()
    if db.scalar(select(Product).where(Product.owner_id == current_user.id, Product.sku == sku)):
        raise HTTPException(status_code=400, detail=f"Mã SKU '{sku}' đã tồn tại trong cửa hàng của bạn")
    barcode = body.barcode.strip() if body.barcode else None
    if barcode and db.scalar(select(Product).where(Product.owner_id == current_user.id, Product.barcode == barcode)):
        raise HTTPException(status_code=400, detail=f"Mã vạch '{barcode}' đã tồn tại trong cửa hàng của bạn")

    cat_id = None
    if body.category_id is not None:
        cat = db.scalar(select(Category).where(Category.id == body.category_id, Category.owner_id == current_user.id))
        if not cat:
            raise HTTPException(status_code=404, detail="Danh mục không tồn tại")
        cat_id = cat.id

    product = Product(
        owner_id=current_user.id,
        sku=sku,
        barcode=barcode,
        name=body.name.strip(),
        category_id=cat_id,
        unit=body.unit.strip() or "Cái",
        cost_price=body.cost_price,
        sale_price=body.sale_price,
        stock_qty=body.stock_qty,
        min_stock=body.min_stock,
        is_active=body.is_active,
    )
    db.add(product)
    db.flush()

    if body.stock_qty > 0:
        db.add(
            StockLedger(
                owner_id=current_user.id,
                product_id=product.id,
                ref_type="INIT",
                ref_code=f"INIT-{sku}",
                qty_change=body.stock_qty,
                qty_after=body.stock_qty,
                unit_cost=body.cost_price,
                note="Khởi tạo tồn kho ban đầu",
                staff_id=current_user.id,
            )
        )
    db.commit()
    db.refresh(product)
    sync_inventory_snapshot_to_sialite(
        current_user,
        [
            {
                "sku": product.sku,
                "name": product.name,
                "unit": product.unit,
                "category_name": product.category.name if product.category else "Hàng hóa POS",
                "sale_price": product.sale_price,
                "cost_price": product.cost_price,
                "stock_qty": product.stock_qty,
                "qty_in_delta": body.stock_qty,
                "is_active": product.is_active,
            }
        ],
    )
    return _serialize_product(product)


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    body: ProductUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.owner_id == current_user.id))
    if not product:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")

    data = body.model_dump(exclude_unset=True)
    if wh.binding(current_user.id) and any(k in data and data[k] != getattr(product,k) for k in ("sku","unit","stock_qty")):
        raise HTTPException(409, "Cần đối soát với Kho trước khi đổi SKU, đơn vị hoặc tồn.")
    if "sku" in data and data["sku"]:
        new_sku = data["sku"].strip().upper()
        dup = db.scalar(
            select(Product).where(
                Product.owner_id == current_user.id, Product.sku == new_sku, Product.id != product_id
            )
        )
        if dup:
            raise HTTPException(status_code=400, detail="Mã SKU đã tồn tại")
        data["sku"] = new_sku
    if "barcode" in data:
        new_bc = data["barcode"].strip() if data["barcode"] else None
        if new_bc:
            dup = db.scalar(
                select(Product).where(
                    Product.owner_id == current_user.id, Product.barcode == new_bc, Product.id != product_id
                )
            )
            if dup:
                raise HTTPException(status_code=400, detail="Mã vạch đã tồn tại")
        data["barcode"] = new_bc

    for k, v in data.items():
        setattr(product, k, v)
    db.commit()
    db.refresh(product)
    sync_inventory_snapshot_to_sialite(
        current_user,
        [
            {
                "sku": product.sku,
                "name": product.name,
                "unit": product.unit,
                "category_name": product.category.name if product.category else "Hàng hóa POS",
                "sale_price": product.sale_price,
                "cost_price": product.cost_price,
                "stock_qty": product.stock_qty,
                "qty_in_delta": 0,
                "is_active": product.is_active,
            }
        ],
    )
    return _serialize_product(product)


@router.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    product = db.scalar(select(Product).where(Product.id == product_id, Product.owner_id == current_user.id))
    if not product:
        raise HTTPException(status_code=404, detail="Không tìm thấy sản phẩm")
    db.delete(product)
    db.commit()
    return {"message": "Đã xóa sản phẩm"}

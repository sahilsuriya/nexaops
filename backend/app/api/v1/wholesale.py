import re
from decimal import Decimal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Ctx, ensure_workspace, require
from app.core.errors import ValidationFailed
from app.db.session import get_db
from app.domains.wholesale import invoicing, procurement
from app.domains.wholesale import service as svc
from app.domains.wholesale.tax import valid_gstin, valid_state_code
from app.models.wholesale import (
    Customer,
    CustomerPrice,
    CustomerTaxProfile,
    InventoryMovement,
    Invoice,
    InvoiceDetail,
    Order,
    Product,
    ProductSupplier,
    ProductTaxProfile,
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
    WholesaleProfile,
)
from app.schemas.common import ok, paged
from app.services import audit
from app.services.scope import get_scoped, page_params, scoped

router = APIRouter(prefix="/wholesale", tags=["wholesale"])


def _guard(ctx: Ctx = Depends(require("read"))) -> Ctx:
    ensure_workspace(ctx, "wholesale")
    return ctx


def _write(ctx: Ctx = Depends(require("write"))) -> Ctx:
    ensure_workspace(ctx, "wholesale")
    return ctx


def _manage(ctx: Ctx = Depends(require("manage_settings"))) -> Ctx:
    ensure_workspace(ctx, "wholesale")
    return ctx


class ProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=200)
    category: str = "general"
    unit: str = "bag"
    pack_size: str = ""
    purchase_cost: Decimal = Field(ge=0)
    selling_price: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    reorder_threshold: Decimal = Field(default=Decimal("0"), ge=0)
    opening_quantity: Decimal = Field(default=Decimal("0"), ge=0)
    hsn_code: str = Field(default="", max_length=8)
    supplier_id: str | None = None


class CustomerIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact: str = ""
    address: str = ""
    credit_days: int = Field(default=0, ge=0, le=365)
    price_tier: str = "standard"
    legal_name: str = ""
    gstin: str = ""
    state_code: str = ""


class WholesaleProfileIn(BaseModel):
    legal_name: str = Field(min_length=2, max_length=200)
    gstin: str = Field(min_length=15, max_length=15)
    address: str = Field(min_length=5, max_length=500)
    state_code: str = Field(pattern=r"^[0-9]{2}$")
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=40)


class CustomerTaxProfileIn(BaseModel):
    legal_name: str = Field(default="", max_length=200)
    gstin: str = Field(default="", max_length=15)
    state_code: str = Field(pattern=r"^[0-9]{2}$")


class ProductDetailsIn(BaseModel):
    hsn_code: str = Field(pattern=r"^[0-9]{4,8}$")
    supplier_id: str | None = None


class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    contact_name: str = Field(default="", max_length=200)
    email: str = Field(default="", max_length=255)
    phone: str = Field(default="", max_length=40)
    address: str = Field(default="", max_length=500)
    gstin: str = Field(default="", max_length=15)
    state_code: str = Field(default="", max_length=2)


class MovementIn(BaseModel):
    product_id: str
    kind: str = Field(pattern="^(opening|purchase|return|adjustment)$")  # sales only come from approved orders
    quantity: Decimal
    warehouse: str = "main"
    batch: str | None = None


def _product(p: Product, qty: Decimal | None = None) -> dict:
    d = {c: getattr(p, c) for c in ("id", "sku", "name", "category", "unit", "pack_size", "purchase_cost", "selling_price", "tax_rate", "reorder_threshold")}
    if qty is not None:
        d["on_hand"] = qty
    return d


def _validate_gstin(value: str, state_code: str, *, required: bool = False) -> str:
    value = value.strip().upper()
    if not value and not required:
        return value
    if not valid_state_code(state_code) or not valid_gstin(value, state_code):
        raise ValidationFailed("Enter a valid GSTIN that matches the selected state code")
    return value


def _supplier(s: Supplier) -> dict:
    return {c: getattr(s, c) for c in ("id", "name", "contact_name", "email", "phone", "address", "gstin", "state_code", "active")}


def _product_details(db: Session, tenant_id: str, product: Product) -> dict:
    data = _product(product, svc.stock_on_hand(db, tenant_id, product.id))
    tax = db.scalar(scoped(ProductTaxProfile, tenant_id).where(ProductTaxProfile.product_id == product.id))
    supplier = db.scalar(scoped(ProductSupplier, tenant_id).where(ProductSupplier.product_id == product.id))
    data["hsn_code"] = tax.hsn_code if tax else ""
    data["supplier_id"] = supplier.supplier_id if supplier else None
    return data


@router.get("/tax-profile")
def get_tax_profile(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    profile = db.scalar(scoped(WholesaleProfile, ctx.tenant_id))
    if not profile:
        return ok({"legal_name": "", "gstin": "", "address": "", "state_code": "", "email": "", "phone": ""})
    return ok({key: getattr(profile, key) for key in ("legal_name", "gstin", "address", "state_code", "email", "phone")})


@router.put("/tax-profile")
def put_tax_profile(body: WholesaleProfileIn, ctx: Ctx = Depends(_manage), db: Session = Depends(get_db)):
    data = body.model_dump()
    data["legal_name"] = data["legal_name"].strip()
    data["gstin"] = _validate_gstin(data["gstin"], data["state_code"], required=True)
    data["address"] = data["address"].strip()
    profile = db.scalar(scoped(WholesaleProfile, ctx.tenant_id))
    if profile:
        for key, value in data.items():
            setattr(profile, key, value)
    else:
        profile = WholesaleProfile(tenant_id=ctx.tenant_id, **data)
        db.add(profile)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="wholesale.tax_profile_updated")
    db.commit()
    return ok({key: getattr(profile, key) for key in data})


def _order(o: Order, customers: dict[str, str]) -> dict:
    return {"id": o.id, "number": o.number, "status": o.status, "customer_id": o.customer_id, "customer": customers.get(o.customer_id), "subtotal": o.subtotal, "tax_total": o.tax_total, "total": o.total,
            "created_at": o.created_at, "source_text": o.source_text, "evidence": o.evidence,
            "lines": [{"product_id": l.product_id, "product": l.product_name, "quantity": l.quantity, "unit_price": l.unit_price, "price_source": l.price_source, "line_total": l.line_total} for l in o.lines]}


@router.get("/products")
def products(page: int = 1, page_size: int = 50, q: str | None = None, ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    stmt = scoped(Product, ctx.tenant_id)
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    rows = db.scalars(stmt.order_by(Product.name).offset(off).limit(size))
    return paged([_product_details(db, ctx.tenant_id, p) for p in rows], total or 0, page, size)


def _save_product_details(db: Session, tenant_id: str, product: Product, hsn_code: str, supplier_id: str | None) -> None:
    hsn_code = hsn_code.strip()
    if hsn_code and not re.fullmatch(r"[0-9]{4,8}", hsn_code):
        raise ValidationFailed("HSN code must contain 4 to 8 digits")
    tax = db.scalar(scoped(ProductTaxProfile, tenant_id).where(ProductTaxProfile.product_id == product.id))
    if hsn_code:
        if tax:
            tax.hsn_code = hsn_code
        else:
            db.add(ProductTaxProfile(tenant_id=tenant_id, product_id=product.id, hsn_code=hsn_code))
    mapping = db.scalar(scoped(ProductSupplier, tenant_id).where(ProductSupplier.product_id == product.id))
    if supplier_id:
        supplier = get_scoped(db, Supplier, supplier_id, tenant_id)
        if not supplier.active:
            raise ValidationFailed("Choose an active supplier")
        if mapping:
            mapping.supplier_id = supplier.id
        else:
            db.add(ProductSupplier(tenant_id=tenant_id, product_id=product.id, supplier_id=supplier.id))
    elif mapping:
        db.delete(mapping)


@router.post("/products", status_code=201)
def create_product(body: ProductIn, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    values = body.model_dump()
    hsn_code, supplier_id = values.pop("hsn_code"), values.pop("supplier_id")
    opening_quantity = values.pop("opening_quantity")
    p = Product(tenant_id=ctx.tenant_id, **values)
    db.add(p)
    db.flush()
    _save_product_details(db, ctx.tenant_id, p, hsn_code, supplier_id)
    if opening_quantity > 0:
        db.add(
            InventoryMovement(
                tenant_id=ctx.tenant_id,
                product_id=p.id,
                kind="opening",
                quantity=opening_quantity,
                warehouse="main",
            )
        )
        db.flush()
    procurement.create_low_stock_drafts(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, product_ids=[p.id])
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="product.created", entity_type="product", entity_id=p.id)
    db.commit()
    return ok(_product_details(db, ctx.tenant_id, p))


@router.put("/products/{product_id}/details")
def update_product_details(product_id: str, body: ProductDetailsIn, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    product = get_scoped(db, Product, product_id, ctx.tenant_id)
    _save_product_details(db, ctx.tenant_id, product, body.hsn_code, body.supplier_id)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="product.tax_and_supplier_updated", entity_type="product", entity_id=product.id)
    db.commit()
    return ok(_product_details(db, ctx.tenant_id, product))


@router.get("/customers")
def customers(page: int = 1, page_size: int = 50, ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    stmt = scoped(Customer, ctx.tenant_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    rows = list(db.scalars(stmt.order_by(Customer.name).offset(off).limit(size)))
    output = []
    for customer in rows:
        tax = db.scalar(scoped(CustomerTaxProfile, ctx.tenant_id).where(CustomerTaxProfile.customer_id == customer.id))
        output.append(
            {
                **{key: getattr(customer, key) for key in ("id", "name", "contact", "address", "credit_days", "price_tier")},
                "legal_name": tax.legal_name if tax else "",
                "gstin": tax.gstin if tax else "",
                "state_code": tax.state_code if tax else "",
            }
        )
    return paged(output, total or 0, page, size)


@router.post("/customers", status_code=201)
def create_customer(body: CustomerIn, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    values = body.model_dump()
    legal_name, gstin, state_code = values.pop("legal_name"), values.pop("gstin"), values.pop("state_code")
    if gstin:
        gstin = _validate_gstin(gstin, state_code, required=True)
    if state_code and not valid_state_code(state_code):
        raise ValidationFailed("Customer state code must be a two-digit GST state code")
    c = Customer(tenant_id=ctx.tenant_id, **values)
    db.add(c)
    db.flush()
    if legal_name or gstin or state_code:
        db.add(
            CustomerTaxProfile(
                tenant_id=ctx.tenant_id,
                customer_id=c.id,
                legal_name=legal_name.strip(),
                gstin=gstin,
                state_code=state_code,
            )
        )
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="customer.created", entity_type="customer", entity_id=c.id)
    db.commit()
    return ok({"id": c.id, "name": c.name})


@router.put("/customers/{customer_id}/tax-profile")
def update_customer_tax_profile(customer_id: str, body: CustomerTaxProfileIn, ctx: Ctx = Depends(_manage), db: Session = Depends(get_db)):
    customer = get_scoped(db, Customer, customer_id, ctx.tenant_id)
    values = body.model_dump()
    values["legal_name"] = values["legal_name"].strip()
    values["gstin"] = _validate_gstin(values["gstin"], values["state_code"]) if values["gstin"] else ""
    if not valid_state_code(values["state_code"]):
        raise ValidationFailed("Customer state code must be a two-digit GST state code")
    tax = db.scalar(scoped(CustomerTaxProfile, ctx.tenant_id).where(CustomerTaxProfile.customer_id == customer.id))
    if tax:
        for key, value in values.items():
            setattr(tax, key, value)
    else:
        tax = CustomerTaxProfile(tenant_id=ctx.tenant_id, customer_id=customer.id, **values)
        db.add(tax)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="customer.tax_profile_updated", entity_type="customer", entity_id=customer.id)
    db.commit()
    return ok({"customer_id": customer.id, **values})


@router.get("/suppliers")
def suppliers(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    rows = db.scalars(scoped(Supplier, ctx.tenant_id).order_by(Supplier.name))
    return ok([_supplier(row) for row in rows])


@router.post("/suppliers", status_code=201)
def create_supplier(body: SupplierIn, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    values = body.model_dump()
    if values["gstin"]:
        values["gstin"] = _validate_gstin(values["gstin"], values["state_code"], required=True)
    elif values["state_code"] and not valid_state_code(values["state_code"]):
        raise ValidationFailed("Supplier state code must be a two-digit GST state code")
    supplier = Supplier(tenant_id=ctx.tenant_id, **values)
    db.add(supplier)
    db.flush()
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="supplier.created", entity_type="supplier", entity_id=supplier.id)
    db.commit()
    return ok(_supplier(supplier))


@router.put("/customers/{customer_id}/prices/{product_id}")
def set_price(customer_id: str, product_id: str, body: dict, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    get_scoped(db, Customer, customer_id, ctx.tenant_id)
    get_scoped(db, Product, product_id, ctx.tenant_id)
    try:
        price = svc.money(body["price"])
        if price < 0:
            raise ValueError
    except (KeyError, ValueError, ArithmeticError):
        raise ValidationFailed("price must be a non-negative number") from None
    row = db.scalar(scoped(CustomerPrice, ctx.tenant_id).where(CustomerPrice.customer_id == customer_id, CustomerPrice.product_id == product_id))
    if row:
        row.price = price
    else:
        db.add(CustomerPrice(tenant_id=ctx.tenant_id, customer_id=customer_id, product_id=product_id, price=price))
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="price.set", entity_type="customer", entity_id=customer_id)
    db.commit()
    return ok({"customer_id": customer_id, "product_id": product_id, "price": price})


@router.get("/inventory")
def inventory(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    return ok(svc.dashboard(db, ctx.tenant_id)["stock"])


@router.post("/inventory/movements", status_code=201)
def add_movement(body: MovementIn, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    get_scoped(db, Product, body.product_id, ctx.tenant_id)
    if body.quantity == 0:
        raise ValidationFailed("Quantity cannot be zero")
    if body.kind != "adjustment" and body.quantity < 0:
        raise ValidationFailed("Only adjustments may be negative")
    m = InventoryMovement(tenant_id=ctx.tenant_id, **body.model_dump())
    db.add(m)
    db.flush()
    created_pos = procurement.create_low_stock_drafts(
        db,
        tenant_id=ctx.tenant_id,
        user_id=ctx.user.id,
        product_ids=[body.product_id],
    )
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="inventory.moved", entity_type="inventory", entity_id=m.id, detail={"kind": body.kind})
    db.commit()
    return ok({"id": m.id, "on_hand": svc.stock_on_hand(db, ctx.tenant_id, body.product_id), "purchase_order_drafts_created": len(created_pos)})


@router.get("/orders")
def orders(page: int = 1, page_size: int = 25, status: str | None = None, ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    stmt = scoped(Order, ctx.tenant_id)
    if status:
        stmt = stmt.where(Order.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    off, size = page_params(page, page_size)
    names = {c.id: c.name for c in db.scalars(scoped(Customer, ctx.tenant_id))}
    return paged([_order(o, names) for o in db.scalars(stmt.order_by(Order.created_at.desc()).offset(off).limit(size))], total or 0, page, size)


@router.get("/orders/{order_id}")
def order_detail(order_id: str, ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    names = {c.id: c.name for c in db.scalars(scoped(Customer, ctx.tenant_id))}
    return ok(_order(get_scoped(db, Order, order_id, ctx.tenant_id), names))


@router.delete("/orders/{order_id}", status_code=204)
def delete_draft(order_id: str, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    o = get_scoped(db, Order, order_id, ctx.tenant_id)
    if o.status != "draft":
        raise ValidationFailed("Only draft orders can be deleted")
    db.delete(o)
    audit.record(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, action="order.draft_deleted", entity_id=order_id)
    db.commit()


@router.post("/orders/{order_id}/invoice-request", status_code=201)
def request_invoice(order_id: str, ctx: Ctx = Depends(_write), db: Session = Depends(get_db)):
    appr = invoicing.request_invoice(db, tenant_id=ctx.tenant_id, user_id=ctx.user.id, order_id=order_id)
    db.commit()
    return ok({"approval_id": appr.id, "status": appr.status})


@router.get("/invoices")
def invoices(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    names = {c.id: c.name for c in db.scalars(scoped(Customer, ctx.tenant_id))}
    rows = db.scalars(scoped(Invoice, ctx.tenant_id).order_by(Invoice.due_date))
    return ok(
        [
            {
                "id": i.id,
                "number": i.number,
                "customer": names.get(i.customer_id),
                "order_id": i.order_id,
                "issue_date": i.issue_date,
                "due_date": i.due_date,
                "total": i.total,
                "paid": i.paid,
                "outstanding": i.total - i.paid,
                "status": i.status,
            }
            for i in rows
        ]
    )


@router.get("/invoices/{invoice_id}")
def invoice_detail(invoice_id: str, ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    invoice = get_scoped(db, Invoice, invoice_id, ctx.tenant_id)
    detail = db.scalar(scoped(InvoiceDetail, ctx.tenant_id).where(InvoiceDetail.invoice_id == invoice.id))
    if not detail:
        return ok(
            {
                "id": invoice.id,
                "number": invoice.number,
                "status": invoice.status,
                "issue_date": invoice.issue_date,
                "due_date": invoice.due_date,
                "total": invoice.total,
                "paid": invoice.paid,
                "snapshot": None,
                "missing_fields": ["Detailed GST snapshot is unavailable for this legacy invoice"],
            }
        )
    return ok(
        {
            "id": invoice.id,
            "number": invoice.number,
            "status": invoice.status,
            "issue_date": invoice.issue_date,
            "due_date": invoice.due_date,
            "total": invoice.total,
            "paid": invoice.paid,
            "snapshot": detail.snapshot,
            "missing_fields": detail.missing_fields,
        }
    )


@router.get("/purchase-orders")
def purchase_orders(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    rows = list(db.scalars(scoped(PurchaseOrder, ctx.tenant_id).order_by(PurchaseOrder.created_at.desc())))
    output = []
    for purchase_order in rows:
        supplier = get_scoped(db, Supplier, purchase_order.supplier_id, ctx.tenant_id)
        lines = list(
            db.scalars(
                scoped(PurchaseOrderLine, ctx.tenant_id).where(
                    PurchaseOrderLine.purchase_order_id == purchase_order.id
                )
            )
        )
        output.append(
            {
                "id": purchase_order.id,
                "number": purchase_order.number,
                "status": purchase_order.status,
                "supplier": supplier.name,
                "supplier_email": supplier.email,
                "total": purchase_order.total,
                "trigger": purchase_order.trigger,
                "created_at": purchase_order.created_at,
                "lines": [
                    {
                        "product": line.product_name,
                        "quantity": line.quantity,
                        "unit_cost": line.unit_cost,
                        "total": svc.money(line.quantity * line.unit_cost),
                    }
                    for line in lines
                ],
            }
        )
    return ok(output)


@router.get("/dashboard")
def dashboard(ctx: Ctx = Depends(_guard), db: Session = Depends(get_db)):
    d = svc.dashboard(db, ctx.tenant_id)
    names = {c.id: c.name for c in db.scalars(scoped(Customer, ctx.tenant_id))}
    for o in d["overdue_invoices"]:
        o["customer"] = names.get(o["customer_id"])
    d["margin_note"] = "Margin is an estimate from product purchase cost and confirmed order prices."
    return ok(d)

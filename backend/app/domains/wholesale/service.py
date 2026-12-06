"""Deterministic wholesale rules. The LLM never computes stock, prices or totals."""

import difflib
import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.wholesale import (
    Customer,
    CustomerPrice,
    InventoryMovement,
    Invoice,
    Order,
    OrderLine,
    Product,
)
from app.services.scope import scoped

CENT = Decimal("0.01")
_STOP = {"of", "the", "a", "an", "rice", "bag", "bags", "katta", "kg", "for", "to", "at", "ko", "ka", "ki"}


def money(v: Decimal | float | int | str) -> Decimal:
    return Decimal(str(v)).quantize(CENT, rounding=ROUND_HALF_UP)


def stock_on_hand(db: Session, tenant_id: str, product_id: str) -> Decimal:
    total = db.scalar(select(func.coalesce(func.sum(InventoryMovement.quantity), 0)).where(InventoryMovement.tenant_id == tenant_id, InventoryMovement.product_id == product_id))
    return Decimal(str(total))


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def match_candidates(query: str, names: list[tuple[str, str]], *, drop_stop: bool) -> list[tuple[str, str, float]]:
    """Rank (id, name) by token overlap. Returns best matches; several results mean 'ambiguous'."""
    qw = _words(query) - (_STOP if drop_stop else set())
    if not qw:
        return []
    scored = []
    for _id, name in names:
        nw = _words(name)
        overlap = len(qw & nw) / len(qw)
        fuzz = max((difflib.SequenceMatcher(None, w, x).ratio() for w in qw for x in nw), default=0)
        score = overlap if overlap > 0 else (fuzz * 0.6 if fuzz > 0.85 else 0)
        if score > 0:
            scored.append((_id, name, round(score, 3)))
    if not scored:
        return []
    top = max(s[2] for s in scored)
    return [s for s in scored if s[2] == top]


def find_customer(db: Session, tenant_id: str, text: str) -> list[Customer]:
    customers = list(db.scalars(scoped(Customer, tenant_id)))
    hits = match_candidates(text, [(c.id, c.name) for c in customers], drop_stop=False)
    by_id = {c.id: c for c in customers}
    return [by_id[h[0]] for h in hits]


def find_product(db: Session, tenant_id: str, text: str) -> list[Product]:
    products = list(db.scalars(scoped(Product, tenant_id)))
    hits = match_candidates(text, [(p.id, p.name) for p in products], drop_stop=True)
    by_id = {p.id: p for p in products}
    return [by_id[h[0]] for h in hits]


def resolve_price(db: Session, tenant_id: str, customer: Customer, product: Product, *, reference: str | None, explicit: Decimal | None) -> tuple[Decimal, str]:
    if explicit is not None:
        return money(explicit), "explicit_in_request"
    saved = db.scalar(select(CustomerPrice).where(CustomerPrice.tenant_id == tenant_id, CustomerPrice.customer_id == customer.id, CustomerPrice.product_id == product.id))
    if saved:  # a saved price always wins over the list price, whether or not the user asked for it
        return money(saved.price), "customer_saved_price"
    return money(product.selling_price), "list_price"


def compute_lines(lines: list[dict]) -> dict:
    subtotal = tax = Decimal("0")
    out = []
    for ln in lines:
        base = money(Decimal(str(ln["quantity"])) * Decimal(str(ln["unit_price"])))
        t = money(base * Decimal(str(ln.get("tax_rate", 0))) / 100)
        subtotal += base
        tax += t
        out.append({**ln, "line_total": base, "line_tax": t})
    return {"lines": out, "subtotal": money(subtotal), "tax_total": money(tax), "total": money(subtotal + tax)}


def next_number(db: Session, tenant_id: str, model, prefix: str) -> str:
    n = db.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant_id)) or 0
    return f"{prefix}-{n + 1:05d}"


def create_draft_order(db: Session, *, tenant_id: str, user_id: str, customer: Customer, lines: list[dict], source_text: str, evidence: dict, notes: str = "") -> Order:
    calc = compute_lines(lines)
    order = Order(tenant_id=tenant_id, number=next_number(db, tenant_id, Order, "SO"), customer_id=customer.id, status="draft",
                  subtotal=calc["subtotal"], tax_total=calc["tax_total"], total=calc["total"], delivery_notes=notes[:300],
                  source_text=source_text[:1000], evidence=evidence, created_by=user_id)
    db.add(order)
    db.flush()
    for ln in calc["lines"]:
        db.add(OrderLine(tenant_id=tenant_id, order_id=order.id, product_id=ln["product_id"], product_name=ln["product_name"],
                         quantity=Decimal(str(ln["quantity"])), unit_price=ln["unit_price"], price_source=ln["price_source"],
                         tax_rate=Decimal(str(ln.get("tax_rate", 0))), line_total=ln["line_total"]))
    db.flush()
    return order


def confirm_order(db: Session, order: Order) -> None:
    """Called only from an approved Approval: books the sale against inventory."""
    if order.status != "draft":
        return
    order.status = "confirmed"
    for ln in order.lines:
        db.add(InventoryMovement(tenant_id=order.tenant_id, product_id=ln.product_id, kind="sale", quantity=-ln.quantity, reference=order.number))


def dashboard(db: Session, tenant_id: str, today: date | None = None) -> dict:
    today = today or date.today()
    products = list(db.scalars(scoped(Product, tenant_id)))
    stock = []
    for p in products:
        qty = stock_on_hand(db, tenant_id, p.id)
        stock.append({"product_id": p.id, "name": p.name, "unit": p.unit, "on_hand": qty, "reorder_threshold": p.reorder_threshold, "low": qty <= p.reorder_threshold})
    confirmed = list(db.scalars(scoped(Order, tenant_id).where(Order.status == "confirmed")))
    revenue = sum((o.total for o in confirmed), Decimal("0"))
    cost_by_product = {p.id: p.purchase_cost for p in products}
    margin = sum((ln.quantity * (ln.unit_price - cost_by_product.get(ln.product_id, ln.unit_price)) for o in confirmed for ln in o.lines), Decimal("0"))
    invoices = list(db.scalars(scoped(Invoice, tenant_id).where(Invoice.status != "paid")))
    receivables = sum((i.total - i.paid for i in invoices), Decimal("0"))
    overdue = [i for i in invoices if i.due_date < today and i.total > i.paid]
    return {
        "revenue_confirmed": money(revenue), "gross_margin_estimate": money(margin), "receivables": money(receivables),
        "overdue_invoices": [{"id": i.id, "number": i.number, "customer_id": i.customer_id, "due_date": i.due_date.isoformat(), "outstanding": money(i.total - i.paid), "days_overdue": (today - i.due_date).days} for i in overdue],
        "draft_orders": len(list(db.scalars(scoped(Order, tenant_id).where(Order.status == "draft")))),
        "stock": stock,
        "reorder_suggestions": reorder_suggestions(db, tenant_id, stock),
    }


def reorder_suggestions(db: Session, tenant_id: str, stock: list[dict]) -> list[dict]:
    """Transparent rule: if on-hand <= threshold, suggest topping up to 2x threshold. An estimate, not a forecast."""
    out = []
    for s in stock:
        if s["low"]:
            qty = max(s["reorder_threshold"] * 2 - s["on_hand"], Decimal("0"))
            out.append({"product_id": s["product_id"], "name": s["name"], "suggested_quantity": qty, "basis": "rule: top up to 2x reorder threshold", "label": "estimate"})
    return out

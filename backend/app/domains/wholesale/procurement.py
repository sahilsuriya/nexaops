from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.domains.wholesale import service as svc
from app.models.platform import Approval
from app.models.wholesale import (
    Product,
    ProductSupplier,
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from app.services import approvals, audit
from app.services.scope import get_scoped, scoped


def create_low_stock_drafts(
    db: Session,
    *,
    tenant_id: str,
    user_id: str,
    product_ids: list[str] | None = None,
) -> list[PurchaseOrder]:
    stmt = scoped(Product, tenant_id)
    if product_ids is not None:
        stmt = stmt.where(Product.id.in_(product_ids))
    products = list(db.scalars(stmt))
    created: list[PurchaseOrder] = []
    for product in products:
        threshold = Decimal(product.reorder_threshold)
        if threshold <= 0:
            continue
        on_hand = svc.stock_on_hand(db, tenant_id, product.id)
        if on_hand > threshold:
            continue
        source = db.scalar(
            scoped(ProductSupplier, tenant_id).where(ProductSupplier.product_id == product.id)
        )
        if not source:
            continue
        supplier = db.scalar(
            scoped(Supplier, tenant_id).where(Supplier.id == source.supplier_id, Supplier.active.is_(True))
        )
        if not supplier:
            continue
        active_po = db.scalar(
            select(PurchaseOrder.id)
            .join(PurchaseOrderLine, PurchaseOrderLine.purchase_order_id == PurchaseOrder.id)
            .where(
                PurchaseOrder.tenant_id == tenant_id,
                PurchaseOrderLine.tenant_id == tenant_id,
                PurchaseOrderLine.product_id == product.id,
                PurchaseOrder.status.in_(("draft", "reviewed")),
            )
        )
        if active_po:
            continue
        quantity = max(threshold * 2 - on_hand, Decimal("0"))
        if quantity <= 0:
            continue
        count = db.scalar(select(func.count()).select_from(PurchaseOrder).where(PurchaseOrder.tenant_id == tenant_id)) or 0
        purchase_order = PurchaseOrder(
            tenant_id=tenant_id,
            number=f"PO-{count + 1:05d}",
            supplier_id=supplier.id,
            status="draft",
            total=svc.money(quantity * Decimal(product.purchase_cost)),
            trigger="low_stock",
        )
        db.add(purchase_order)
        db.flush()
        db.add(
            PurchaseOrderLine(
                tenant_id=tenant_id,
                purchase_order_id=purchase_order.id,
                product_id=product.id,
                product_name=product.name,
                quantity=quantity,
                unit_cost=product.purchase_cost,
            )
        )
        db.flush()
        approvals.create_approval(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            workspace="wholesale",
            action_type="wholesale.review_purchase_order",
            title=f"Review low-stock purchase order {purchase_order.number} for {supplier.name}",
            proposed={
                "purchase_order_id": purchase_order.id,
                "number": purchase_order.number,
                "supplier": supplier.name,
                "product": product.name,
                "quantity": str(quantity),
                "estimated_total": str(purchase_order.total),
            },
            original_input={"product_id": product.id, "on_hand": str(on_hand)},
            evidence=[
                {
                    "type": "low_stock",
                    "on_hand": str(on_hand),
                    "reorder_threshold": str(threshold),
                    "suggested_quantity": str(quantity),
                }
            ],
            rationale="Stock is at or below the saved reorder threshold. This draft is not sent to the supplier.",
            sources=[],
            target_type="purchase_order",
            target_id=purchase_order.id,
        )
        audit.record(
            db,
            tenant_id=tenant_id,
            user_id=user_id,
            action="purchase_order.draft_created",
            entity_type="purchase_order",
            entity_id=purchase_order.id,
            detail={"product_id": product.id, "supplier_id": supplier.id},
        )
        created.append(purchase_order)
    return created


@approvals.approval_handler("wholesale.review_purchase_order")
def _review_purchase_order(db: Session, appr: Approval) -> None:
    purchase_order = get_scoped(db, PurchaseOrder, appr.target_id or "", appr.tenant_id)
    if purchase_order.status != "draft":
        raise Conflict("This purchase order is no longer a draft")
    purchase_order.status = "reviewed"

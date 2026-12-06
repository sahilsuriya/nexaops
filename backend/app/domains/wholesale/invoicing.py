from datetime import date, timedelta

from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.domains.wholesale import service as svc
from app.domains.wholesale.tax import invoice_snapshot
from app.models.platform import Approval
from app.models.wholesale import Customer, Invoice, InvoiceDetail, Order
from app.services import approvals, audit
from app.services.scope import get_scoped, scoped


def create_draft_for_order(db: Session, *, tenant_id: str, user_id: str, order: Order) -> Invoice:
    existing = db.scalar(scoped(Invoice, tenant_id).where(Invoice.order_id == order.id))
    if existing:
        return existing
    customer = get_scoped(db, Customer, order.customer_id, tenant_id)
    today = date.today()
    invoice = Invoice(
        tenant_id=tenant_id,
        number=svc.next_number(db, tenant_id, Invoice, "INV"),
        customer_id=customer.id,
        order_id=order.id,
        issue_date=today,
        due_date=today + timedelta(days=customer.credit_days),
        total=order.total,
        status="draft",
    )
    db.add(invoice)
    db.flush()
    snapshot, missing = invoice_snapshot(db, tenant_id, invoice, order, customer)
    db.add(InvoiceDetail(tenant_id=tenant_id, invoice_id=invoice.id, snapshot=snapshot, missing_fields=missing))
    audit.record(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        action="invoice.draft_created",
        entity_type="invoice",
        entity_id=invoice.id,
        detail={"missing_fields": missing},
    )
    if not missing:
        request_issue_approval(db, tenant_id=tenant_id, user_id=user_id, invoice=invoice)
    return invoice


def request_issue_approval(db: Session, *, tenant_id: str, user_id: str, invoice: Invoice) -> Approval:
    if invoice.status != "draft":
        raise Conflict("Only draft invoices can be submitted for issue approval")
    existing = db.scalar(
        scoped(Approval, tenant_id).where(
            Approval.action_type == "wholesale.issue_invoice",
            Approval.target_id == invoice.id,
            Approval.status == "pending",
        )
    )
    if existing:
        return existing
    order = get_scoped(db, Order, invoice.order_id or "", tenant_id)
    customer = get_scoped(db, Customer, invoice.customer_id, tenant_id)
    snapshot, missing = invoice_snapshot(db, tenant_id, invoice, order, customer)
    detail = db.scalar(scoped(InvoiceDetail, tenant_id).where(InvoiceDetail.invoice_id == invoice.id))
    if not detail:
        raise ValidationFailed("Invoice details are missing")
    detail.snapshot, detail.missing_fields = snapshot, missing
    if missing:
        raise ValidationFailed("Complete the invoice tax profile before requesting issue approval")
    proposed = {
        "invoice_id": invoice.id,
        "invoice_number": invoice.number,
        "customer": detail.snapshot["buyer"]["legal_name"],
        "total": str(invoice.total),
        "tax_breakdown": {
            "cgst": detail.snapshot["cgst_total"],
            "sgst": detail.snapshot["sgst_total"],
            "igst": detail.snapshot["igst_total"],
        },
    }
    return approvals.create_approval(
        db,
        tenant_id=tenant_id,
        user_id=user_id,
        workspace="wholesale",
        action_type="wholesale.issue_invoice",
        title=f"Issue GST invoice {invoice.number}",
        proposed=proposed,
        original_input={"invoice_id": invoice.id, "order_id": invoice.order_id},
        evidence=[{"type": "invoice_snapshot", "total": str(invoice.total), "missing_fields": []}],
        rationale="Invoice amounts and GST splits are computed from the confirmed order and the organisation's saved GST profile.",
        sources=[],
        target_type="invoice",
        target_id=invoice.id,
    )


def request_invoice(db: Session, *, tenant_id: str, user_id: str, order_id: str) -> Approval:
    order = get_scoped(db, Order, order_id, tenant_id)
    if order.status != "confirmed":
        raise Conflict("Only confirmed orders can be invoiced")
    invoice = create_draft_for_order(db, tenant_id=tenant_id, user_id=user_id, order=order)
    return request_issue_approval(db, tenant_id=tenant_id, user_id=user_id, invoice=invoice)


@approvals.approval_handler("wholesale.issue_invoice")
def _issue(db: Session, appr: Approval) -> None:
    invoice = get_scoped(db, Invoice, appr.target_id or "", appr.tenant_id)
    detail = db.scalar(
        scoped(InvoiceDetail, appr.tenant_id).where(InvoiceDetail.invoice_id == invoice.id)
    )
    if invoice.status != "draft":
        raise Conflict("This invoice is no longer a draft")
    if not detail or detail.missing_fields:
        raise ValidationFailed("Invoice tax details are incomplete")
    invoice.status = "issued"
    invoice.issue_date = date.today()
    invoice.due_date = invoice.issue_date + timedelta(days=int(detail.snapshot["payment_terms_days"]))
    detail.snapshot = {
        **detail.snapshot,
        "invoice_date": invoice.issue_date.isoformat(),
        "due_date": invoice.due_date.isoformat(),
    }
    audit.record(
        db,
        tenant_id=appr.tenant_id,
        action="invoice.issued",
        entity_type="invoice",
        entity_id=invoice.id,
    )

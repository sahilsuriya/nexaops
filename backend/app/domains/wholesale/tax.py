import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.wholesale.service import money
from app.models.wholesale import (
    Customer,
    CustomerTaxProfile,
    Invoice,
    Order,
    Product,
    ProductTaxProfile,
    WholesaleProfile,
)

_GSTIN = re.compile(r"^(0[1-9]|[1-2][0-9]|3[0-8]|97)[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
_HSN = re.compile(r"^[0-9]{4,8}$")


def _gstin_ok(value: str, state_code: str) -> bool:
    return bool(_GSTIN.fullmatch(value) and value[:2] == state_code)


def valid_gstin(value: str, state_code: str) -> bool:
    return _gstin_ok(value.strip().upper(), state_code.strip())


def valid_state_code(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{2}", value.strip()))


def invoice_snapshot(db: Session, tenant_id: str, invoice: Invoice, order: Order, customer: Customer) -> tuple[dict, list[str]]:
    seller = db.scalar(select(WholesaleProfile).where(WholesaleProfile.tenant_id == tenant_id))
    buyer = db.scalar(
        select(CustomerTaxProfile).where(
            CustomerTaxProfile.tenant_id == tenant_id,
            CustomerTaxProfile.customer_id == customer.id,
        )
    )
    seller_state = seller.state_code if seller else ""
    buyer_state = buyer.state_code if buyer else ""
    missing: list[str] = []

    seller_fields = {
        "legal_name": seller.legal_name.strip() if seller else "",
        "gstin": seller.gstin.strip().upper() if seller else "",
        "address": seller.address.strip() if seller else "",
        "state_code": seller_state.strip() if seller else "",
        "email": seller.email.strip() if seller else "",
        "phone": seller.phone.strip() if seller else "",
    }
    if not seller_fields["legal_name"]:
        missing.append("Seller legal name")
    if not seller_fields["gstin"] or not _gstin_ok(seller_fields["gstin"], seller_fields["state_code"]):
        missing.append("Valid seller GSTIN matching seller state")
    if not seller_fields["address"]:
        missing.append("Seller address")
    if not seller_fields["state_code"]:
        missing.append("Seller state code")
    if not valid_state_code(buyer_state):
        missing.append("Valid customer state code")
    elif buyer and buyer.gstin and not _gstin_ok(buyer.gstin.upper(), buyer_state):
        missing.append("Valid customer GSTIN matching customer state")

    lines = []
    subtotal = Decimal("0")
    cgst_total = Decimal("0")
    sgst_total = Decimal("0")
    igst_total = Decimal("0")
    for order_line in order.lines:
        product = db.scalar(select(Product).where(Product.tenant_id == tenant_id, Product.id == order_line.product_id))
        product_tax = db.scalar(
            select(ProductTaxProfile).where(
                ProductTaxProfile.tenant_id == tenant_id,
                ProductTaxProfile.product_id == order_line.product_id,
            )
        )
        hsn = product_tax.hsn_code.strip() if product_tax else ""
        if not _HSN.fullmatch(hsn):
            missing.append(f"Valid HSN code for {order_line.product_name}")
        taxable = money(Decimal(order_line.quantity) * Decimal(order_line.unit_price))
        total_tax = money(taxable * Decimal(order_line.tax_rate) / Decimal("100"))
        cgst = sgst = igst = Decimal("0")
        if seller_state and buyer_state and seller_state == buyer_state:
            cgst = money(total_tax / Decimal("2"))
            sgst = money(total_tax - cgst)
        else:
            igst = total_tax
        subtotal += taxable
        cgst_total += cgst
        sgst_total += sgst
        igst_total += igst
        lines.append(
            {
                "description": order_line.product_name,
                "hsn_code": hsn,
                "quantity": str(order_line.quantity),
                "unit": product.unit if product else "",
                "unit_price": str(order_line.unit_price),
                "taxable_value": str(taxable),
                "gst_rate": str(order_line.tax_rate),
                "cgst": str(cgst),
                "sgst": str(sgst),
                "igst": str(igst),
                "total": str(money(taxable + total_tax)),
            }
        )

    subtotal, cgst_total, sgst_total, igst_total = map(money, (subtotal, cgst_total, sgst_total, igst_total))
    tax_total = money(cgst_total + sgst_total + igst_total)
    total = money(subtotal + tax_total)
    if total != money(order.total):
        missing.append("Order tax totals need review")

    snapshot = {
        "document_title": "TAX INVOICE",
        "invoice_number": invoice.number,
        "invoice_date": invoice.issue_date.isoformat(),
        "due_date": invoice.due_date.isoformat(),
        "currency": "INR",
        "seller": seller_fields,
        "buyer": {
            "legal_name": (buyer.legal_name.strip() if buyer and buyer.legal_name.strip() else customer.name),
            "gstin": buyer.gstin.strip().upper() if buyer and buyer.gstin.strip() else "",
            "address": customer.address,
            "state_code": buyer_state,
        },
        "place_of_supply": buyer_state,
        "reverse_charge": False,
        "lines": lines,
        "subtotal": str(subtotal),
        "cgst_total": str(cgst_total),
        "sgst_total": str(sgst_total),
        "igst_total": str(igst_total),
        "tax_total": str(tax_total),
        "total": str(total),
        "payment_terms_days": customer.credit_days,
    }
    return snapshot, list(dict.fromkeys(missing))

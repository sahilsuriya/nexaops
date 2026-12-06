import re
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, Field

from app.ai.providers.mock import mock_handler
from app.ai.workflows.base import AIWorkflow, RunContext, WorkflowOutput
from app.core.errors import ValidationFailed
from app.domains.wholesale import invoicing, procurement
from app.domains.wholesale import service as svc
from app.models.platform import Approval
from app.models.wholesale import Customer, Order
from app.services import approvals
from app.services.scope import get_scoped


class ParsedLine(BaseModel):
    product_text: str
    quantity: float
    unit: str | None = None
    price_reference: str | None = None
    explicit_price: float | None = None


class ParsedOrder(WorkflowOutput):
    customer_text: str = ""
    lines: list[ParsedLine] = Field(default_factory=list)
    delivery_notes: str = ""


_UNITS = r"(bags?|katta|kattas|kg|boxes?|cartons?|packs?|units?|pcs|pieces)"
_SAVED = re.compile(r"\b(saved|his|her|their|usual|agreed|previous|purane|purana|old|same)\b.{0,12}\b(price|rate)\b|\b(purane|purana)\s+rate\b", re.I)
_STOPWORDS = {"bhejna", "bhej", "send", "deliver", "hai", "for", "to", "at", "ko", "his", "her", "their", "of", "the", "a", "saved", "price", "rate", "please", "draft", "order", "prepare", "create", "make", "pe", "purane", "purana", "usual"}


@mock_handler("wholesale.parse_order")
def _mock_parse(ctx: dict) -> dict:
    """Rule-based stand-in for the model: handles simple English/Hinglish orders, flags the rest."""
    text = ctx["message"]
    m = re.search(rf"(\d+(?:\.\d+)?)\s*{_UNITS}\b\s*(?:of\s+)?(.*)", text, re.I)
    cust = re.search(r"\bfor\s+([A-Za-z]+(?:\s+[A-Z][a-z]+)?)", text) or re.match(r"\s*([A-Za-z]+)\s+ko\b", text)
    lines, questions = [], []
    if m:
        rest = re.split(r"\b(for|ko|at|@|bhejna|send|deliver)\b|[,.]", m.group(3), 1, flags=re.I)[0]
        words = [w for w in re.findall(r"[A-Za-z]+", rest) if w.lower() not in _STOPWORDS]
        explicit = re.search(r"(?:@|\bat\s+(?:rs\.?|₹)?\s*)(\d+(?:\.\d+)?)", text, re.I)
        ref = "saved_price" if _SAVED.search(text) else ("explicit" if explicit else None)
        lines.append({"product_text": " ".join(words) or m.group(3).strip(), "quantity": float(m.group(1)), "unit": m.group(2).lower(),
                      "price_reference": ref, "explicit_price": float(explicit.group(1)) if explicit else None})
    else:
        questions.append("How many units of which product should be ordered?")
    return {"summary": "Parsed the order request into structured fields for deterministic lookup.", "evidence_status": "partial",
            "questions": questions, "cited_source_ids": [], "customer_text": cust.group(1) if cust else "", "lines": lines, "delivery_notes": ""}


class CreateOrderDraft(AIWorkflow):
    workspace = "wholesale"
    name = "create_order_draft"
    prompt_key = "wholesale.parse_order"
    output_model = ParsedOrder

    def validate_input(self, payload: dict) -> dict:
        msg = (payload.get("message") or "").strip()
        if len(msg) < 5:
            raise ValidationFailed("Describe the order, e.g. '50 bags of premium basmati rice for Rahul at his saved price'")
        return {**payload, "message": msg[:1000]}

    def gather_context(self, rc: RunContext) -> dict:
        return {"message": rc.payload["message"]}

    def finalize(self, rc: RunContext, facts: dict, out: ParsedOrder, sources) -> dict:
        db, tid = rc.db, rc.tenant_id
        questions = list(out.questions)
        customers = [get_scoped(db, Customer, rc.payload["customer_id"], tid)] if rc.payload.get("customer_id") else svc.find_customer(db, tid, out.customer_text)
        if not customers:
            questions.append("Which customer is this order for? No saved customer matched.")
        elif len(customers) > 1:
            questions.append("Which customer did you mean: " + ", ".join(c.name for c in customers) + "?")
        if not out.lines:
            questions.append("Which product and quantity should be ordered?")
        resolved, evidence = [], []
        for ln in out.lines:
            prods = svc.find_product(db, tid, ln.product_text)
            if not prods:
                questions.append(f"No product matched \u201c{ln.product_text}\u201d. Which product is it?")
                continue
            if len(prods) > 1:
                questions.append(f"\u201c{ln.product_text}\u201d matches several products: " + ", ".join(p.name for p in prods) + ". Which one?")
                continue
            if ln.quantity <= 0:
                questions.append(f"Quantity for {prods[0].name} must be greater than zero.")
                continue
            resolved.append((ln, prods[0]))
        if questions or len(customers) != 1:
            return {"status": "needs_clarification", "questions": questions, "summary": out.summary, "parsed": out.model_dump(exclude={"summary"})}
        cust = customers[0]
        lines = []
        for ln, p in resolved:
            try:
                explicit = Decimal(str(ln.explicit_price)) if ln.explicit_price else None
            except InvalidOperation:
                explicit = None
            price, source = svc.resolve_price(db, tid, cust, p, reference=ln.price_reference, explicit=explicit)
            on_hand = svc.stock_on_hand(db, tid, p.id)
            qty = Decimal(str(ln.quantity))
            lines.append({"product_id": p.id, "product_name": p.name, "quantity": qty, "unit_price": price, "price_source": source, "tax_rate": p.tax_rate})
            evidence.append({"type": "price", "product": p.name, "unit_price": str(price), "source": source, "list_price": str(svc.money(p.selling_price))})
            evidence.append({"type": "stock", "product": p.name, "on_hand": str(on_hand), "requested": str(qty), "sufficient": on_hand >= qty})
            if on_hand < qty:
                questions.append(f"Stock shortfall for {p.name}: {on_hand} available, {qty} requested.")
        order = svc.create_draft_order(db, tenant_id=tid, user_id=rc.user_id, customer=cust, lines=lines, source_text=rc.payload["message"],
                                       evidence={"items": evidence}, notes=out.delivery_notes)
        proposed = {"order_id": order.id, "number": order.number, "customer": cust.name, "total": str(order.total), "lines": [
            {"product": l.product_name, "quantity": str(l.quantity), "unit_price": str(l.unit_price), "line_total": str(l.line_total), "price_source": l.price_source} for l in order.lines]}
        appr = approvals.create_approval(
            db, tenant_id=tid, user_id=rc.user_id, workspace="wholesale", action_type="wholesale.confirm_order",
            title=f"Confirm order {order.number} for {cust.name} (\u20b9{order.total})", proposed=proposed,
            original_input={"message": rc.payload["message"]}, evidence=evidence, run_id=rc.run_id, target_type="order", target_id=order.id,
            rationale="Customer, product, price and stock were resolved by application code from your saved records. The order stays a draft until approved.",
            sources=[], is_demo=rc.provider.is_mock)
        return {"status": "draft_created", "summary": out.summary, "questions": questions, "order_id": order.id, "approval_id": appr.id,
                "draft": proposed, "evidence": evidence}


@approvals.approval_handler("wholesale.confirm_order")
def _confirm_order(db, appr: Approval) -> None:
    order = get_scoped(db, Order, appr.target_id, appr.tenant_id)
    svc.confirm_order(db, order)
    db.flush()
    procurement.create_low_stock_drafts(
        db,
        tenant_id=appr.tenant_id,
        user_id=appr.created_by or "",
        product_ids=[line.product_id for line in order.lines],
    )
    invoicing.create_draft_for_order(
        db,
        tenant_id=appr.tenant_id,
        user_id=appr.created_by or "",
        order=order,
    )

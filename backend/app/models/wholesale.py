from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base
from app.models.base import TenantMixin


class Product(TenantMixin, Base):
    __tablename__ = "w_products"
    sku: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80), default="general")
    unit: Mapped[str] = mapped_column(String(20), default="bag")
    pack_size: Mapped[str] = mapped_column(String(40), default="")
    purchase_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    selling_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    reorder_threshold: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))


class Customer(TenantMixin, Base):
    __tablename__ = "w_customers"
    name: Mapped[str] = mapped_column(String(200))
    contact: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    credit_days: Mapped[int] = mapped_column(default=0)
    price_tier: Mapped[str] = mapped_column(String(30), default="standard")


class CustomerPrice(TenantMixin, Base):
    __tablename__ = "w_customer_prices"
    __table_args__ = (UniqueConstraint("customer_id", "product_id"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("w_customers.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"), index=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class InventoryMovement(TenantMixin, Base):
    """Signed ledger: stock on hand is always the sum of quantities, computed in code."""

    __tablename__ = "w_inventory"
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))  # opening|purchase|sale|return|adjustment
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    warehouse: Mapped[str] = mapped_column(String(60), default="main")
    batch: Mapped[str | None] = mapped_column(String(60), nullable=True)
    reference: Mapped[str | None] = mapped_column(String(60), nullable=True)


class Order(TenantMixin, Base):
    __tablename__ = "w_orders"
    number: Mapped[str] = mapped_column(String(30))
    customer_id: Mapped[str] = mapped_column(ForeignKey("w_customers.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|confirmed|cancelled
    subtotal: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    tax_total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    delivery_notes: Mapped[str] = mapped_column(String(300), default="")
    source_text: Mapped[str] = mapped_column(String(1000), default="")
    evidence: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    lines: Mapped[list["OrderLine"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class OrderLine(TenantMixin, Base):
    __tablename__ = "w_order_lines"
    order_id: Mapped[str] = mapped_column(ForeignKey("w_orders.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"))
    product_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    price_source: Mapped[str] = mapped_column(String(40))
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"))
    line_total: Mapped[Decimal] = mapped_column(Numeric(14, 2))


class Invoice(TenantMixin, Base):
    __tablename__ = "w_invoices"
    number: Mapped[str] = mapped_column(String(30))
    customer_id: Mapped[str] = mapped_column(ForeignKey("w_customers.id"), index=True)
    order_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    issue_date: Mapped[date] = mapped_column(Date)
    due_date: Mapped[date] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    status: Mapped[str] = mapped_column(String(20), default="issued")  # draft|issued|paid


class WholesaleProfile(TenantMixin, Base):
    __tablename__ = "w_profiles"
    __table_args__ = (UniqueConstraint("tenant_id"),)
    legal_name: Mapped[str] = mapped_column(String(200), default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    state_code: Mapped[str] = mapped_column(String(2), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")


class CustomerTaxProfile(TenantMixin, Base):
    __tablename__ = "w_customer_tax_profiles"
    __table_args__ = (UniqueConstraint("tenant_id", "customer_id"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("w_customers.id"), index=True)
    legal_name: Mapped[str] = mapped_column(String(200), default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    state_code: Mapped[str] = mapped_column(String(2), default="")


class ProductTaxProfile(TenantMixin, Base):
    __tablename__ = "w_product_tax_profiles"
    __table_args__ = (UniqueConstraint("tenant_id", "product_id"),)
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"), index=True)
    hsn_code: Mapped[str] = mapped_column(String(8), default="")


class Supplier(TenantMixin, Base):
    __tablename__ = "w_suppliers"
    name: Mapped[str] = mapped_column(String(200))
    contact_name: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(255), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    address: Mapped[str] = mapped_column(String(500), default="")
    gstin: Mapped[str] = mapped_column(String(15), default="")
    state_code: Mapped[str] = mapped_column(String(2), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class ProductSupplier(TenantMixin, Base):
    __tablename__ = "w_product_suppliers"
    __table_args__ = (UniqueConstraint("tenant_id", "product_id"),)
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"), index=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("w_suppliers.id"), index=True)


class InvoiceDetail(TenantMixin, Base):
    __tablename__ = "w_invoice_details"
    __table_args__ = (UniqueConstraint("tenant_id", "invoice_id"),)
    invoice_id: Mapped[str] = mapped_column(ForeignKey("w_invoices.id"), index=True)
    snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    missing_fields: Mapped[list] = mapped_column(JSON, default=list)


class PurchaseOrder(TenantMixin, Base):
    __tablename__ = "w_purchase_orders"
    number: Mapped[str] = mapped_column(String(30))
    supplier_id: Mapped[str] = mapped_column(ForeignKey("w_suppliers.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|reviewed|received|cancelled
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    trigger: Mapped[str] = mapped_column(String(40), default="low_stock")


class PurchaseOrderLine(TenantMixin, Base):
    __tablename__ = "w_purchase_order_lines"
    purchase_order_id: Mapped[str] = mapped_column(ForeignKey("w_purchase_orders.id"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("w_products.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(12, 2))


class MCPConnector(TenantMixin, Base):
    __tablename__ = "mcp_connectors"
    name: Mapped[str] = mapped_column(String(120))
    endpoint: Mapped[str] = mapped_column(String(500))
    secret_ref: Mapped[str | None] = mapped_column(String(100), nullable=True)
    available_tools: Mapped[list] = mapped_column(JSON, default=list)
    allowed_tools: Mapped[list] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)

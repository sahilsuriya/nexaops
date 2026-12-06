"use client";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { Badge, Button, Card, CardHead, DataTable, Empty, ErrorState, Field, TableSkeleton, inputCls, useToast } from "@/components/ui";
import { get, post, put } from "@/lib/api";
import { day, inr, num } from "@/lib/format";

export function WholesaleProducts() {
  const products = useQuery({ queryKey: ["w-products"], queryFn: async () => (await get("/wholesale/products?page_size=100")).data });
  const suppliers = useQuery({ queryKey: ["w-suppliers"], queryFn: async () => (await get("/wholesale/suppliers")).data });
  const qc = useQueryClient();
  const toast = useToast();
  const [productId, setProductId] = useState("");
  const [hsn, setHsn] = useState("");
  const [supplierId, setSupplierId] = useState("");
  const [newProduct, setNewProduct] = useState({ sku: "", name: "", unit: "unit", purchase_cost: "", selling_price: "", tax_rate: "0", reorder_threshold: "0", opening_quantity: "0", hsn_code: "", supplier_id: "" });
  const selected = products.data?.find((p: any) => p.id === productId);
  useEffect(() => {
    if (selected) { setHsn(selected.hsn_code || ""); setSupplierId(selected.supplier_id || ""); }
  }, [selected]);
  const save = useMutation({
    mutationFn: () => put(`/wholesale/products/${productId}/details`, { hsn_code: hsn, supplier_id: supplierId || null }),
    onSuccess: () => { toast("Product tax and supplier details saved"); qc.invalidateQueries({ queryKey: ["w-products"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  const create = useMutation({
    mutationFn: () => post("/wholesale/products", { ...newProduct, supplier_id: newProduct.supplier_id || null }),
    onSuccess: () => { toast("Product created"); setNewProduct({ sku: "", name: "", unit: "unit", purchase_cost: "", selling_price: "", tax_rate: "0", reorder_threshold: "0", opening_quantity: "0", hsn_code: "", supplier_id: "" }); qc.invalidateQueries({ queryKey: ["w-products"] }); qc.invalidateQueries({ queryKey: ["w-purchase-orders"] }); qc.invalidateQueries({ queryKey: ["approvals"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return (
    <div className="space-y-4">
      <Card><CardHead title="Products & stock" sub="Configure HSN codes and a preferred supplier for low-stock purchase-order drafts." />
        {products.isError ? <ErrorState error={products.error} retry={() => products.refetch()} /> : products.isLoading ? <TableSkeleton /> : products.data.length === 0 ? <Empty title="No products yet" /> :
          <DataTable rows={products.data} columns={[
            { key: "sku", label: "SKU" }, { key: "name", label: "Product" }, { key: "on_hand", label: "On hand", render: (r: any) => num(r.on_hand) },
            { key: "reorder_threshold", label: "Reorder at", render: (r: any) => num(r.reorder_threshold) }, { key: "hsn_code", label: "HSN" }, { key: "supplier_id", label: "Supplier", render: (r: any) => suppliers.data?.find((s: any) => s.id === r.supplier_id)?.name || "Not set" },
          ]} />}
      </Card>
      <Card><CardHead title="Add product" sub="Set the reorder threshold and preferred supplier to enable low-stock purchase-order drafts." />
        <div className="grid gap-3 p-5 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="SKU"><input className={inputCls} value={newProduct.sku} onChange={(e) => setNewProduct({ ...newProduct, sku: e.target.value })} /></Field>
          <Field label="Product name"><input className={inputCls} value={newProduct.name} onChange={(e) => setNewProduct({ ...newProduct, name: e.target.value })} /></Field>
          <Field label="Unit"><input className={inputCls} value={newProduct.unit} onChange={(e) => setNewProduct({ ...newProduct, unit: e.target.value })} /></Field>
          <Field label="Purchase cost"><input className={inputCls} type="number" min="0" step="0.01" value={newProduct.purchase_cost} onChange={(e) => setNewProduct({ ...newProduct, purchase_cost: e.target.value })} /></Field>
          <Field label="Selling price (before GST)"><input className={inputCls} type="number" min="0" step="0.01" value={newProduct.selling_price} onChange={(e) => setNewProduct({ ...newProduct, selling_price: e.target.value })} /></Field>
          <Field label="GST rate (%)"><input className={inputCls} type="number" min="0" max="100" step="0.01" value={newProduct.tax_rate} onChange={(e) => setNewProduct({ ...newProduct, tax_rate: e.target.value })} /></Field>
          <Field label="HSN code"><input className={inputCls} value={newProduct.hsn_code} onChange={(e) => setNewProduct({ ...newProduct, hsn_code: e.target.value })} /></Field>
          <Field label="Reorder threshold"><input className={inputCls} type="number" min="0" step="0.01" value={newProduct.reorder_threshold} onChange={(e) => setNewProduct({ ...newProduct, reorder_threshold: e.target.value })} /></Field>
          <Field label="Opening stock"><input className={inputCls} type="number" min="0" step="0.01" value={newProduct.opening_quantity} onChange={(e) => setNewProduct({ ...newProduct, opening_quantity: e.target.value })} /></Field>
          <Field label="Preferred supplier"><select className={inputCls} value={newProduct.supplier_id} onChange={(e) => setNewProduct({ ...newProduct, supplier_id: e.target.value })}><option value="">No supplier</option>{(suppliers.data || []).map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
          <div className="flex items-end"><Button loading={create.isPending} disabled={!newProduct.sku.trim() || newProduct.name.trim().length < 2 || !newProduct.purchase_cost || !newProduct.selling_price || (newProduct.hsn_code !== "" && !/^\d{4,8}$/.test(newProduct.hsn_code))} onClick={() => create.mutate()}>Create product</Button></div>
        </div>
      </Card>
      <Card><CardHead title="Product tax and replenishment settings" />
        <div className="grid gap-3 p-5 sm:grid-cols-3">
          <Field label="Product"><select className={inputCls} value={productId} onChange={(e) => setProductId(e.target.value)}><option value="">Select a product</option>{(products.data || []).map((p: any) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
          <Field label="HSN code" hint="4–8 digits. Required before a GST invoice can be issued."><input className={inputCls} value={hsn} onChange={(e) => setHsn(e.target.value)} /></Field>
          <Field label="Preferred supplier"><select className={inputCls} value={supplierId} onChange={(e) => setSupplierId(e.target.value)}><option value="">No supplier selected</option>{(suppliers.data || []).map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
          <div className="sm:col-span-3"><Button loading={save.isPending} disabled={!productId || !/^\d{4,8}$/.test(hsn)} onClick={() => save.mutate()}>Save product settings</Button></div>
        </div>
      </Card>
    </div>
  );
}

export function WholesaleTaxProfile({ canManage }: { canManage: boolean }) {
  const q = useQuery({ queryKey: ["w-tax-profile"], queryFn: async () => (await get("/wholesale/tax-profile")).data });
  const qc = useQueryClient();
  const toast = useToast();
  const [values, setValues] = useState({ legal_name: "", gstin: "", address: "", state_code: "", email: "", phone: "" });
  useEffect(() => { if (q.data) setValues(q.data); }, [q.data]);
  const save = useMutation({
    mutationFn: () => put("/wholesale/tax-profile", values),
    onSuccess: () => { toast("GST invoice profile saved"); qc.invalidateQueries({ queryKey: ["w-tax-profile"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return <Card><CardHead title="Wholesale GST invoice profile" sub="Required seller details are captured in each invoice draft. Verify GST treatment with a qualified tax professional." />
    {!canManage ? <p className="p-5 text-sm text-text-muted">Only organisation administrators can change GST details.</p> :
      q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : (
        <div className="grid gap-3 p-5 sm:grid-cols-2">
          <Field label="Registered legal name"><input className={inputCls} value={values.legal_name} onChange={(e) => setValues({ ...values, legal_name: e.target.value })} /></Field>
          <Field label="Seller GSTIN"><input className={inputCls} value={values.gstin} onChange={(e) => setValues({ ...values, gstin: e.target.value.toUpperCase() })} /></Field>
          <Field label="Registered address"><input className={inputCls} value={values.address} onChange={(e) => setValues({ ...values, address: e.target.value })} /></Field>
          <Field label="GST state code" hint="Two digits, e.g. 27 for Maharashtra."><input className={inputCls} value={values.state_code} onChange={(e) => setValues({ ...values, state_code: e.target.value })} /></Field>
          <Field label="Business email"><input className={inputCls} type="email" value={values.email} onChange={(e) => setValues({ ...values, email: e.target.value })} /></Field>
          <Field label="Business phone"><input className={inputCls} value={values.phone} onChange={(e) => setValues({ ...values, phone: e.target.value })} /></Field>
          <div className="sm:col-span-2"><Button loading={save.isPending} disabled={!values.legal_name.trim() || !/^\d{15}$/.test(values.gstin) || !values.address.trim() || !/^\d{2}$/.test(values.state_code)} onClick={() => save.mutate()}>Save GST profile</Button></div>
        </div>)}
  </Card>;
}

export function WholesaleCustomers() {
  const customers = useQuery({ queryKey: ["w-customers"], queryFn: async () => (await get("/wholesale/customers?page_size=100")).data });
  const qc = useQueryClient();
  const toast = useToast();
  const [customerId, setCustomerId] = useState("");
  const selected = customers.data?.find((c: any) => c.id === customerId);
  const [legalName, setLegalName] = useState("");
  const [gstin, setGstin] = useState("");
  const [stateCode, setStateCode] = useState("");
  const [newCustomer, setNewCustomer] = useState({ name: "", address: "", contact: "", legal_name: "", gstin: "", state_code: "", credit_days: "0" });
  useEffect(() => {
    if (selected) { setLegalName(selected.legal_name || ""); setGstin(selected.gstin || ""); setStateCode(selected.state_code || ""); }
  }, [selected]);
  const save = useMutation({
    mutationFn: () => put(`/wholesale/customers/${customerId}/tax-profile`, { legal_name: legalName, gstin, state_code: stateCode }),
    onSuccess: () => { toast("Customer GST details saved"); qc.invalidateQueries({ queryKey: ["w-customers"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  const create = useMutation({
    mutationFn: () => post("/wholesale/customers", { ...newCustomer, credit_days: Number(newCustomer.credit_days) }),
    onSuccess: () => { toast("Customer created"); setNewCustomer({ name: "", address: "", contact: "", legal_name: "", gstin: "", state_code: "", credit_days: "0" }); qc.invalidateQueries({ queryKey: ["w-customers"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return (
    <div className="space-y-4">
      <Card><CardHead title="Customers" sub="Customer state determines the place of supply and whether CGST/SGST or IGST is shown." />
        {customers.isError ? <ErrorState error={customers.error} retry={() => customers.refetch()} /> : customers.isLoading ? <TableSkeleton /> : customers.data.length === 0 ? <Empty title="No customers yet" /> :
          <DataTable rows={customers.data} columns={[
            { key: "name", label: "Customer" }, { key: "legal_name", label: "Legal name" }, { key: "gstin", label: "GSTIN" }, { key: "state_code", label: "State code" }, { key: "credit_days", label: "Credit days" },
          ]} />}
      </Card>
      <Card><CardHead title="Add customer" sub="Provide the customer's GST state and GSTIN where registered to prepare accurate invoice details." />
        <div className="grid gap-3 p-5 sm:grid-cols-2 lg:grid-cols-3">
          <Field label="Customer name"><input className={inputCls} value={newCustomer.name} onChange={(e) => setNewCustomer({ ...newCustomer, name: e.target.value })} /></Field>
          <Field label="Legal name"><input className={inputCls} value={newCustomer.legal_name} onChange={(e) => setNewCustomer({ ...newCustomer, legal_name: e.target.value })} /></Field>
          <Field label="Address"><input className={inputCls} value={newCustomer.address} onChange={(e) => setNewCustomer({ ...newCustomer, address: e.target.value })} /></Field>
          <Field label="Contact"><input className={inputCls} value={newCustomer.contact} onChange={(e) => setNewCustomer({ ...newCustomer, contact: e.target.value })} /></Field>
          <Field label="Customer GSTIN (optional)"><input className={inputCls} value={newCustomer.gstin} onChange={(e) => setNewCustomer({ ...newCustomer, gstin: e.target.value.toUpperCase() })} /></Field>
          <Field label="GST state code"><input className={inputCls} value={newCustomer.state_code} onChange={(e) => setNewCustomer({ ...newCustomer, state_code: e.target.value })} /></Field>
          <Field label="Credit days"><input className={inputCls} type="number" min="0" max="365" value={newCustomer.credit_days} onChange={(e) => setNewCustomer({ ...newCustomer, credit_days: e.target.value })} /></Field>
          <div className="flex items-end"><Button loading={create.isPending} disabled={newCustomer.name.trim().length < 2 || (newCustomer.gstin !== "" && !/^\d{2}$/.test(newCustomer.state_code))} onClick={() => create.mutate()}>Create customer</Button></div>
        </div>
      </Card>
      <Card><CardHead title="Customer GST details" />
        <div className="grid gap-3 p-5 sm:grid-cols-3">
          <Field label="Customer"><select className={inputCls} value={customerId} onChange={(e) => setCustomerId(e.target.value)}><option value="">Select a customer</option>{(customers.data || []).map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>
          <Field label="Legal name"><input className={inputCls} value={legalName} onChange={(e) => setLegalName(e.target.value)} /></Field>
          <Field label="GSTIN (optional)"><input className={inputCls} value={gstin} onChange={(e) => setGstin(e.target.value.toUpperCase())} /></Field>
          <Field label="GST state code" hint="Two digits, such as 27 for Maharashtra."><input className={inputCls} value={stateCode} onChange={(e) => setStateCode(e.target.value)} /></Field>
          <div className="sm:col-span-3"><Button loading={save.isPending} disabled={!customerId || !/^\d{2}$/.test(stateCode)} onClick={() => save.mutate()}>Save customer GST details</Button></div>
        </div>
      </Card>
    </div>
  );
}

export function WholesaleSuppliers() {
  const suppliers = useQuery({ queryKey: ["w-suppliers"], queryFn: async () => (await get("/wholesale/suppliers")).data });
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [address, setAddress] = useState("");
  const save = useMutation({
    mutationFn: () => post("/wholesale/suppliers", { name, email, phone, address }),
    onSuccess: () => { toast("Supplier saved"); setName(""); setEmail(""); setPhone(""); setAddress(""); qc.invalidateQueries({ queryKey: ["w-suppliers"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return (
    <div className="space-y-4">
      <Card><CardHead title="Suppliers" sub="Add suppliers, then assign one as the preferred supplier for each product." />
        {suppliers.isError ? <ErrorState error={suppliers.error} retry={() => suppliers.refetch()} /> : suppliers.isLoading ? <TableSkeleton /> : suppliers.data.length === 0 ? <Empty title="No suppliers configured" /> :
          <DataTable rows={suppliers.data} columns={[{ key: "name", label: "Supplier" }, { key: "contact_name", label: "Contact" }, { key: "email", label: "Email" }, { key: "phone", label: "Phone" }, { key: "active", label: "Status", render: (r: any) => <Badge>{r.active ? "active" : "inactive"}</Badge> }]} />}
      </Card>
      <Card><CardHead title="Add supplier" />
        <div className="grid gap-3 p-5 sm:grid-cols-2">
          <Field label="Supplier name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="Email"><input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <Field label="Phone"><input className={inputCls} value={phone} onChange={(e) => setPhone(e.target.value)} /></Field>
          <Field label="Address"><input className={inputCls} value={address} onChange={(e) => setAddress(e.target.value)} /></Field>
          <div className="sm:col-span-2"><Button loading={save.isPending} disabled={name.trim().length < 2} onClick={() => save.mutate()}>Save supplier</Button></div>
        </div>
      </Card>
    </div>
  );
}

export function WholesalePurchaseOrders() {
  const q = useQuery({ queryKey: ["w-purchase-orders"], queryFn: async () => (await get("/wholesale/purchase-orders")).data });
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  if (q.isLoading) return <Card><TableSkeleton /></Card>;
  if (q.data.length === 0) return <Card><Empty title="No purchase-order drafts" hint="When stock reaches a product's reorder threshold, NexaOps will create an in-app draft for review. It will not be sent to a supplier." /></Card>;
  return <Card><CardHead title="Purchase-order drafts" sub="Review and approve drafts in Tasks & approvals. Supplier notifications are not sent in this release." />
    <DataTable rows={q.data} columns={[
      { key: "number", label: "PO" }, { key: "supplier", label: "Supplier" }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> },
      { key: "created_at", label: "Created", render: (r: any) => day(r.created_at) }, { key: "total", label: "Estimate", align: "right", render: (r: any) => inr(r.total) },
      { key: "lines", label: "Items", render: (r: any) => r.lines.map((l: any) => `${l.product} × ${num(l.quantity)}`).join(", ") },
    ]} />
  </Card>;
}

export function WholesaleInvoices() {
  const q = useQuery({ queryKey: ["w-invoices"], queryFn: async () => (await get("/wholesale/invoices")).data });
  const qc = useQueryClient();
  const toast = useToast();
  const request = useMutation({
    mutationFn: (orderId: string) => post(`/wholesale/orders/${orderId}/invoice-request`),
    onSuccess: () => { toast("Invoice issue approval requested"); qc.invalidateQueries({ queryKey: ["approvals"] }); qc.invalidateQueries({ queryKey: ["w-invoices"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  if (q.isLoading) return <Card><TableSkeleton /></Card>;
  if (q.data.length === 0) return <Card><Empty title="No invoices yet" hint="A draft invoice is created after an order is approved, provided the tax details are complete." /></Card>;
  return <Card><CardHead title="Invoices" sub="Draft invoices require approval before issue. Print from the invoice details page." />
    <DataTable rows={q.data} columns={[
      { key: "number", label: "Invoice", render: (r: any) => <Link className="text-accent-dark underline" href={`/workspaces/wholesale/invoices/${r.id}`}>{r.number}</Link> },
      { key: "customer", label: "Customer" }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> },
      { key: "issue_date", label: "Date", render: (r: any) => day(r.issue_date) }, { key: "total", label: "Total", align: "right", render: (r: any) => inr(r.total) },
      { key: "action", label: "", render: (r: any) => r.status === "draft" && r.order_id ? <Button variant="secondary" loading={request.isPending} onClick={(e) => { e.stopPropagation(); request.mutate(r.order_id); }}>Request issue approval</Button> : null },
    ]} />
  </Card>;
}

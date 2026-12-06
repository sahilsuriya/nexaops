"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm } from "react-hook-form";
import Assistant, { DynamicFields } from "@/components/Assistant";
import { Badge, Button, Card, CardHead, DataTable, Drawer, Empty, ErrorState, PageHeader, TableSkeleton, useToast } from "@/components/ui";
import { WholesaleCustomers, WholesaleInvoices, WholesaleProducts, WholesalePurchaseOrders, WholesaleSuppliers } from "@/components/WholesaleOperations";
import { CONFIG, RecordTab } from "@/features/config";
import { api, get, post } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_LABEL, day, inr, num, title } from "@/lib/format";

const WHOLESALE_TABS = ["assistant", "dashboard", "orders", "products", "customers", "suppliers", "purchase-orders", "invoices"];

export default function WorkspacePage() {
  const { key } = useParams<{ key: string }>();
  const searchParams = useSearchParams();
  const { me, can } = useMe();
  const [tab, setTab] = useState("assistant");
  useEffect(() => {
    const requestedTab = searchParams.get("tab");
    if (key === "wholesale" && requestedTab && WHOLESALE_TABS.includes(requestedTab)) setTab(requestedTab);
  }, [key, searchParams]);
  const ws = useQuery({ queryKey: ["ws-settings", key], enabled: !!CONFIG[key] && me.workspaces.includes(key), queryFn: async () => (await get(`/workspaces/${key}/settings`)).data });
  if (!CONFIG[key]) return <Card><Empty title="Unknown workspace" /></Card>;
  if (!me.workspaces.includes(key)) return <Card><ErrorState error={{ status: 403, message: "This workspace isn't enabled for your account." }} /></Card>;
  const cfg = CONFIG[key];
  const tabs = [{ id: "assistant", label: "AI assistant" }, ...(key === "wholesale" ? [{ id: "dashboard", label: "Dashboard" }, { id: "orders", label: "Orders" }, { id: "products", label: "Products & stock" }, { id: "customers", label: "Customers" }, { id: "suppliers", label: "Suppliers" }, { id: "purchase-orders", label: "Purchase orders" }, { id: "invoices", label: "Invoices" }] : []), ...cfg.tabs.map((t) => ({ id: t.alias, label: t.label })), { id: "documents", label: "Documents" }];
  return (
    <>
      <PageHeader title={WS_LABEL[key] + " workspace"} sub={ws.data?.description} />
      <div role="tablist" aria-label="Workspace sections" className="mb-5 flex gap-1 overflow-x-auto border-b border-paper-line">
        {tabs.map((t) => <button key={t.id} role="tab" aria-selected={tab === t.id} onClick={() => setTab(t.id)} className={`whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === t.id ? "border-accent font-medium text-accent-dark" : "border-transparent text-text-muted hover:text-text"}`}>{t.label}</button>)}
      </div>
      {tab === "assistant" && <Assistant workspace={key} limits={ws.data?.limits} />}
      {key === "wholesale" && tab === "dashboard" && <WholesaleDashboard />}
      {key === "wholesale" && tab === "orders" && <WholesaleList url="/wholesale/orders" columns={[{ key: "number", label: "Order" }, { key: "customer", label: "Customer" }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> }, { key: "total", label: "Total", align: "right", render: (r: any) => inr(r.total) }, { key: "source_text", label: "Request" }]} empty="No orders yet. Draft one in the AI assistant." canInvoice={can("write")} />}
      {key === "wholesale" && tab === "products" && <WholesaleProducts />}
      {key === "wholesale" && tab === "customers" && <WholesaleCustomers />}
      {key === "wholesale" && tab === "suppliers" && <WholesaleSuppliers />}
      {key === "wholesale" && tab === "purchase-orders" && <WholesalePurchaseOrders />}
      {key === "wholesale" && tab === "invoices" && <WholesaleInvoices />}
      {cfg.tabs.filter((t) => t.alias === tab).map((t) => <RecordList key={t.alias} ws={key} tab={t} />)}
      {tab === "documents" && <DocsForWorkspace ws={key} />}
    </>
  );
}

function WholesaleDashboard() {
  const q = useQuery({ queryKey: ["w-dash"], queryFn: async () => (await get("/wholesale/dashboard")).data });
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  if (!q.data) return <TableSkeleton />;
  const d = q.data;
  return (
    <div className="space-y-5">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[["Confirmed revenue", inr(d.revenue_confirmed)], ["Gross margin (estimate)", inr(d.gross_margin_estimate)], ["Receivables", inr(d.receivables)], ["Draft orders", d.draft_orders]].map(([l, v]) => <div key={l as string} className="rounded-lg border border-paper-line bg-white p-4"><div className="text-xl font-semibold tabular-nums">{v}</div><div className="text-xs text-text-muted">{l}</div></div>)}
      </div>
      <div className="grid gap-5 lg:grid-cols-2">
        <Card><CardHead title="Stock on hand" sub="Summed from the inventory ledger" /><DataTable columns={[{ key: "name", label: "Product" }, { key: "on_hand", label: "On hand", align: "right", render: (r: any) => num(r.on_hand) }, { key: "low", label: "", render: (r: any) => (r.low ? <Badge tone="warn">at or below reorder</Badge> : null) }]} rows={d.stock} /></Card>
        <Card><CardHead title="Reorder suggestions" sub="Rule-based estimate: top up to 2× the reorder level" />{d.reorder_suggestions.length ? <DataTable columns={[{ key: "name", label: "Product" }, { key: "suggested_quantity", label: "Suggested qty", align: "right", render: (r: any) => num(r.suggested_quantity) }, { key: "label", label: "", render: () => <Badge tone="neutral">estimate</Badge> }]} rows={d.reorder_suggestions} /> : <Empty title="Nothing to reorder" />}</Card>
        <Card className="lg:col-span-2"><CardHead title="Overdue invoices" />{d.overdue_invoices.length ? <DataTable columns={[{ key: "number", label: "Invoice" }, { key: "customer", label: "Customer" }, { key: "due_date", label: "Due", render: (r: any) => day(r.due_date) }, { key: "days_overdue", label: "Days overdue", align: "right" }, { key: "outstanding", label: "Outstanding", align: "right", render: (r: any) => inr(r.outstanding) }]} rows={d.overdue_invoices} /> : <Empty title="No overdue invoices" />}</Card>
      </div>
      <p className="text-xs text-text-muted">{d.margin_note}</p>
    </div>
  );
}

function WholesaleList({ url, columns, empty, raw, canInvoice }: { url: string; columns: any[]; empty: string; raw?: boolean; canInvoice?: boolean }) {
  const q = useQuery({ queryKey: ["w", url], queryFn: async () => (await get(`${url}${raw ? "" : "?page_size=100"}`)).data });
  const toast = useToast();
  const qc = useQueryClient();
  const cols = canInvoice ? [...columns, { key: "act", label: "", render: (r: any) => (r.status === "confirmed" ? <Button variant="secondary" onClick={async (e) => { e.stopPropagation(); await post(`/wholesale/orders/${r.id}/invoice-request`); toast("Invoice draft sent to approvals"); qc.invalidateQueries(); }}>Request invoice</Button> : null) }] : columns;
  return <Card>{q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : q.data.length === 0 ? <Empty title={empty} /> : <DataTable columns={cols} rows={q.data} />}</Card>;
}

function RecordList({ ws, tab }: { ws: string; tab: RecordTab }) {
  const q = useQuery({ queryKey: ["records", ws, tab.alias], queryFn: async () => (await get(`/${ws}/${tab.alias}?page_size=100`)).data });
  const { can } = useMe();
  const [open, setOpen] = useState(false);
  const [view, setView] = useState<any>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const upload = useRef<HTMLInputElement>(null);
  const isImport = ws === "manufacturing" && tab.alias === "imports";
  const act = async (r: any) => { try { const res = await post(tab.action!.path(r.id)); toast("Review draft created — see approvals"); qc.invalidateQueries(); return res; } catch (e) { toast((e as Error).message, "bad"); } };
  const doImport = async (f: File) => {
    const fd = new FormData(); fd.append("file", f);
    try { const r = await api("/manufacturing/production/import", { method: "POST", form: fd }); toast(`Imported ${r.data.rows} rows (${r.data.data_quality_issue_count} data-quality issues)`); qc.invalidateQueries(); } catch (e) { toast((e as Error).message, "bad"); }
  };
  return (
    <>
      <Card>
        <CardHead title={tab.label} sub={tab.aiOnly ? "Created by AI workflows; approve the draft to make it official." : undefined}
          action={<div className="flex gap-2">{isImport && can("upload") && <><input ref={upload} type="file" accept=".csv,.xlsx" hidden onChange={(e) => e.target.files?.[0] && doImport(e.target.files[0])} /><Button onClick={() => upload.current?.click()}>Import CSV/XLSX</Button></>}{tab.create && can("write") && <Button onClick={() => setOpen(true)}>New</Button>}</div>} />
        {q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : q.data.length === 0 ? <Empty title={`No ${tab.label.toLowerCase()} yet`} hint={tab.aiOnly ? "Run the matching AI workflow to create one." : "Create the first one."} /> :
          <DataTable columns={[{ key: "title", label: "Title" }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> }, { key: "created_at", label: "Created", render: (r: any) => day(r.created_at) }, ...(tab.action ? [{ key: "act", label: "", render: (r: any) => <Button variant="secondary" onClick={(e) => { e.stopPropagation(); act(r); }}>{tab.action!.label}</Button> }] : [])]} rows={q.data} onRow={setView} />}
      </Card>
      <Drawer open={!!view} onClose={() => setView(null)} title={view?.title || ""}>
        {view && <><div className="mb-3 flex gap-2"><Badge>{view.status}</Badge></div><pre className="overflow-x-auto rounded-md bg-paper p-3 text-xs">{JSON.stringify(view.data, null, 2)}</pre></>}
      </Drawer>
      {tab.create && <CreateDrawer open={open} onClose={() => setOpen(false)} ws={ws} tab={tab} />}
    </>
  );
}

function CreateDrawer({ open, onClose, ws, tab }: { open: boolean; onClose: () => void; ws: string; tab: RecordTab }) {
  const form = useForm<any>();
  (form as any).workspace = ws;
  const toast = useToast();
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (v: any) => { const data = Object.fromEntries(Object.entries(v).filter(([, x]) => x !== "" && !(Array.isArray(x) && !x.length))); return post(`/${ws}/${tab.alias}`, { data }); },
    onSuccess: () => { toast("Saved"); qc.invalidateQueries({ queryKey: ["records", ws, tab.alias] }); form.reset(); onClose(); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return (
    <Drawer open={open} onClose={onClose} title={`New — ${tab.label}`} width="max-w-md">
      <form onSubmit={form.handleSubmit((v) => m.mutate(v))} className="space-y-4"><DynamicFields fields={tab.create!} form={form} /><Button type="submit" loading={m.isPending}>Save</Button></form>
    </Drawer>
  );
}

function DocsForWorkspace({ ws }: { ws: string }) {
  const q = useQuery({ queryKey: ["docs", ws], queryFn: async () => (await get(`/documents?workspace=${ws}&page_size=100`)).data, refetchInterval: (s) => (s.state.data?.some((d: any) => ["pending", "processing"].includes(d.status)) ? 2000 : false) });
  return <Card><CardHead title="Workspace documents" sub="Upload and manage files from Documents & knowledge." />{q.isError ? <ErrorState error={q.error} /> : q.isLoading ? <TableSkeleton /> : q.data.length === 0 ? <Empty title="No documents in this workspace" hint="Upload from the Documents page and choose this workspace." /> : <DataTable columns={[{ key: "filename", label: "File" }, { key: "doc_type", label: "Type", render: (r: any) => title(r.doc_type || "other") }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> }, { key: "error", label: "Note" }]} rows={q.data} />}</Card>;
}

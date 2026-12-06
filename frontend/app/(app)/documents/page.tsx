"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { Badge, Button, Card, CardHead, DataTable, Drawer, Empty, ErrorState, PageHeader, TableSkeleton, inputCls, useToast } from "@/components/ui";
import { ApiError, api, del, get, post } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_LABEL, title, when } from "@/lib/format";

function Documents() {
  const { me, can } = useMe();
  const sp = useSearchParams();
  const [ws, setWs] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState(sp.get("q") || "");
  const [uploadWs, setUploadWs] = useState(me.workspaces[0] || "");
  const [view, setView] = useState<string | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const toast = useToast();
  const qc = useQueryClient();
  const list = useQuery({
    queryKey: ["documents", ws, status], queryFn: async () => (await get(`/documents?page_size=100${ws ? `&workspace=${ws}` : ""}${status ? `&status=${status}` : ""}`)).data,
    refetchInterval: (s) => (s.state.data?.some((d: any) => ["pending", "processing"].includes(d.status)) ? 2000 : false),
  });
  const search = useQuery({ queryKey: ["doc-search", q, ws], queryFn: async () => (await get(`/documents/search?q=${encodeURIComponent(q)}${ws ? `&workspace=${ws}` : ""}`)).data, enabled: q.trim().length >= 2 });
  const detail = useQuery({ queryKey: ["doc", view], queryFn: async () => (await get(`/documents/${view}`)).data, enabled: !!view });
  const up = useMutation({
    mutationFn: async (f: File) => { const fd = new FormData(); fd.append("workspace", uploadWs); fd.append("file", f); return api("/documents/upload", { method: "POST", form: fd }); },
    onSuccess: () => { toast("Uploaded — extracting text"); qc.invalidateQueries({ queryKey: ["documents"] }); if (file.current) file.current.value = ""; },
    onError: (e: ApiError) => toast(e.message, "bad"),
  });
  const retry = async (id: string) => { try { await post(`/documents/${id}/retry`); toast("Retrying extraction"); qc.invalidateQueries({ queryKey: ["documents"] }); } catch (e) { toast((e as Error).message, "bad"); } };
  const remove = async (id: string) => { if (!confirm("Delete this document and its extracted text?")) return; await del(`/documents/${id}`); toast("Document deleted"); qc.invalidateQueries({ queryKey: ["documents"] }); };

  return (
    <>
      <PageHeader title="Documents & knowledge" sub="Uploaded files are extracted, split into page-referenced passages, and used as the only source for cited AI answers." />
      <Card className="mb-5">
        <CardHead title="Upload" sub="PDF, DOCX, XLSX, CSV, TXT or images. Images need the optional OCR engine; failures are shown, never hidden." />
        {can("upload") ? (
          <div className="flex flex-wrap items-end gap-3 p-5">
            <label className="text-sm"><span className="mb-1 block font-medium">Workspace</span><select className={inputCls} value={uploadWs} onChange={(e) => setUploadWs(e.target.value)}>{me.workspaces.map((w) => <option key={w} value={w}>{WS_LABEL[w]}</option>)}</select></label>
            <label className="text-sm"><span className="mb-1 block font-medium">File</span><input ref={file} type="file" className="block text-sm" accept=".pdf,.docx,.xlsx,.csv,.txt,.png,.jpg,.jpeg,.webp,.gif,.bmp" /></label>
            <Button loading={up.isPending} onClick={() => file.current?.files?.[0] ? up.mutate(file.current.files[0]) : toast("Choose a file first", "bad")}>Upload</Button>
          </div>) : <p className="p-5 text-sm text-text-muted">Your role can view documents but not upload them.</p>}
      </Card>
      <Card className="mb-5">
        <CardHead title="Search sources" sub="Finds passages across documents you can access." />
        <div className="p-5"><input aria-label="Search passages" className={inputCls} placeholder="e.g. waiting period, invoice number, hearing date" value={q} onChange={(e) => setQ(e.target.value)} />
          {q.trim().length >= 2 && (search.isLoading ? <TableSkeleton /> : search.data?.length === 0 ? <p className="mt-3 text-sm text-text-muted">No passages matched. Check the spelling, or confirm the document finished processing.</p> :
            <ul className="mt-3 divide-y divide-paper-line">{search.data?.map((h: any) => <li key={h.source_id} className="py-3 text-sm"><div className="flex flex-wrap items-center gap-2 font-medium">{h.filename}<Badge tone="neutral">{`page ${h.page ?? "—"}`}</Badge>{h.section && <Badge tone="neutral">{h.section}</Badge>}</div><p className="mt-1 text-text-muted">{h.snippet}</p></li>)}</ul>)}
        </div>
      </Card>
      <Card>
        <CardHead title="Library" action={<div className="flex gap-2"><select aria-label="Filter by workspace" className={inputCls + " !w-auto"} value={ws} onChange={(e) => setWs(e.target.value)}><option value="">All workspaces</option>{me.workspaces.map((w) => <option key={w} value={w}>{WS_LABEL[w]}</option>)}</select><select aria-label="Filter by status" className={inputCls + " !w-auto"} value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Any status</option>{["pending", "processing", "ready", "failed"].map((s) => <option key={s}>{s}</option>)}</select></div>} />
        {list.isError ? <ErrorState error={list.error} retry={() => list.refetch()} /> : list.isLoading ? <TableSkeleton /> : list.data.length === 0 ? <Empty title="No documents yet" hint="Upload a file above to get started." /> :
          <DataTable onRow={(r: any) => setView(r.id)} rows={list.data} columns={[
            { key: "filename", label: "File" }, { key: "workspace", label: "Workspace", render: (r: any) => WS_LABEL[r.workspace] }, { key: "doc_type", label: "Detected type", render: (r: any) => (r.doc_type ? title(r.doc_type) : "—") },
            { key: "status", label: "Status", render: (r: any) => <div><Badge>{r.status}</Badge>{r.error && <p className="mt-1 max-w-xs text-xs text-rose-700">{r.error}</p>}</div> },
            { key: "created_at", label: "Uploaded", render: (r: any) => when(r.created_at) },
            { key: "act", label: "", render: (r: any) => <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>{r.status === "failed" && can("upload") && <Button variant="secondary" onClick={() => retry(r.id)}>Retry</Button>}{can("write") && <Button variant="ghost" onClick={() => remove(r.id)}>Delete</Button>}</div> },
          ]} />}
      </Card>
      <Drawer open={!!view} onClose={() => setView(null)} title={detail.data?.filename || "Document"}>
        {detail.isLoading ? <TableSkeleton /> : detail.data && <div className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-2"><Badge>{detail.data.status}</Badge><Badge tone="neutral">{`${detail.data.page_count} page(s)`}</Badge><Badge tone="neutral">{`sha256 ${detail.data.checksum.slice(0, 10)}…`}</Badge></div>
          {detail.data.error && <p role="alert" className="rounded bg-rose-50 p-3 text-rose-800">{detail.data.error}</p>}
          {detail.data.chunks.length === 0 ? <p className="text-text-muted">No extracted text.</p> : detail.data.chunks.map((c: any) => <div key={c.source_id} className="rounded-md border border-paper-line p-3"><div className="mb-1 text-xs text-text-muted">Page {c.page ?? "—"}{c.section ? ` · ${c.section}` : ""} · <code>{c.source_id.slice(-6)}</code></div><p className="whitespace-pre-wrap">{c.text}</p></div>)}
        </div>}
      </Drawer>
    </>
  );
}
export default function Page() { return <Suspense><Documents /></Suspense>; }

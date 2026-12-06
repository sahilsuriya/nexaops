"use client";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { AiNotice, Badge, Button, Card, DataTable, Drawer, Empty, ErrorState, PageHeader, TableSkeleton, inputCls, useToast } from "@/components/ui";
import { get, patch, post } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_LABEL, when } from "@/lib/format";

const FILTERS = ["pending", "changes_requested", "approved", "rejected"];

export default function Approvals() {
  const { can } = useMe();
  const [status, setStatus] = useState("pending");
  const [open, setOpen] = useState<any>(null);
  const q = useQuery({ queryKey: ["approvals", status], queryFn: async () => (await get(`/approvals?status=${status}&page_size=100`)).data });
  return (
    <>
      <PageHeader title="Tasks & approvals" sub="Every AI-created draft waits here. Approving updates records inside NexaOps only; nothing is sent, filed, paid or ordered externally." />
      <div role="tablist" aria-label="Approval status" className="mb-4 flex flex-wrap gap-1">{FILTERS.map((f) => <button key={f} role="tab" aria-selected={status === f} onClick={() => setStatus(f)} className={`rounded-full px-3 py-1.5 text-sm ${status === f ? "bg-accent text-white" : "bg-white text-text-muted hover:bg-paper"} border border-paper-line`}>{f.replace("_", " ")}</button>)}</div>
      <Card>
        {q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : q.data.length === 0 ? <Empty title={status === "pending" ? "Nothing waiting for review" : `No ${status.replace("_", " ")} items`} hint="AI drafts that need a decision appear here." /> :
          <DataTable onRow={setOpen} rows={q.data} columns={[{ key: "title", label: "Draft" }, { key: "workspace", label: "Workspace", render: (r: any) => WS_LABEL[r.workspace] }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> }, { key: "is_demo_generated", label: "Source", render: (r: any) => (r.is_demo_generated ? <Badge tone="info">demo</Badge> : "model") }, { key: "created_at", label: "Created", render: (r: any) => when(r.created_at) }]} />}
      </Card>
      <Detail item={open} onClose={() => setOpen(null)} canApprove={can("approve")} />
    </>
  );
}

function Detail({ item, onClose, canApprove }: { item: any; onClose: () => void; canApprove: boolean }) {
  const [comment, setComment] = useState("");
  const [json, setJson] = useState("");
  const [err, setErr] = useState("");
  const toast = useToast();
  const qc = useQueryClient();
  useEffect(() => { setComment(""); setErr(""); setJson(item ? JSON.stringify(item.proposed, null, 2) : ""); }, [item]);
  const decide = useMutation({
    mutationFn: ({ path, needComment }: { path: string; needComment?: boolean }) => { if (needComment && !comment.trim()) throw new Error("Add a comment explaining your decision."); return post(`/approvals/${item.id}/${path}`, { comment }); },
    onSuccess: (_, v) => { toast(v.path === "approve" ? "Approved" : v.path === "reject" ? "Rejected" : "Changes requested"); qc.invalidateQueries(); onClose(); },
    onError: (e: Error) => setErr(e.message),
  });
  const save = async () => { try { await patch(`/approvals/${item.id}`, { proposed: JSON.parse(json) }); toast("Edits saved"); qc.invalidateQueries({ queryKey: ["approvals"] }); setErr(""); } catch (e) { setErr(e instanceof SyntaxError ? "That isn't valid JSON." : (e as Error).message); } };
  const decided = item && !["pending", "changes_requested"].includes(item.status);
  return (
    <Drawer open={!!item} onClose={onClose} title={item?.title || ""} width="max-w-3xl">
      {item && (
        <div className="space-y-5 text-sm">
          <AiNotice demo={item.is_demo_generated} />
          <div className="flex flex-wrap gap-2"><Badge>{item.status}</Badge><Badge tone="neutral">{item.action_type}</Badge></div>
          <section><h3 className="mb-1 font-semibold">Why this was proposed</h3><p className="text-text-muted">{item.rationale}</p></section>
          {Object.keys(item.original_input || {}).length > 0 && <section><h3 className="mb-1 font-semibold">Original input</h3><pre className="whitespace-pre-wrap rounded bg-paper p-3 text-xs">{JSON.stringify(item.original_input, null, 2)}</pre></section>}
          {item.evidence?.length > 0 && <section><h3 className="mb-1 font-semibold">Evidence</h3><ul className="space-y-1">{item.evidence.slice(0, 20).map((e: any, i: number) => <li key={i} className="rounded border border-paper-line px-3 py-1.5 text-xs">{Object.entries(e).filter(([k]) => k !== "items").map(([k, v]) => `${k.replace(/_/g, " ")}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ")}</li>)}</ul></section>}
          {item.sources?.length > 0 && <section><h3 className="mb-1 font-semibold">Sources</h3><ul className="space-y-2">{item.sources.map((s: any) => <li key={s.source_id} className="rounded border border-paper-line p-2.5 text-xs"><strong>{s.filename}</strong> · page {s.page ?? "—"}<p className="mt-1 text-text-muted">{s.snippet}</p></li>)}</ul></section>}
          <section>
            <h3 className="mb-1 font-semibold">Proposed action {canApprove && !decided && <span className="font-normal text-text-muted">(editable JSON)</span>}</h3>
            <textarea aria-label="Proposed content" className={inputCls + " font-mono text-xs"} rows={12} value={json} readOnly={!canApprove || decided} onChange={(e) => setJson(e.target.value)} />
            {canApprove && !decided && <Button variant="secondary" className="mt-2" onClick={save}>Save edits</Button>}
          </section>
          {decided && <section className="rounded bg-paper p-3"><strong>Decision:</strong> {item.status} {item.reviewed_at && `· ${when(item.reviewed_at)}`}{item.review_comment && <p className="mt-1">{item.review_comment}</p>}</section>}
          {!decided && (canApprove ? (
            <section className="space-y-2 border-t border-paper-line pt-4">
              <label className="block"><span className="mb-1 block font-medium">Comment</span><textarea className={inputCls} rows={2} value={comment} onChange={(e) => setComment(e.target.value)} placeholder="Required to reject or request changes" /></label>
              {err && <p role="alert" className="text-sm text-rose-700">{err}</p>}
              <div className="flex flex-wrap gap-2">
                <Button loading={decide.isPending} onClick={() => decide.mutate({ path: "approve" })}>Approve</Button>
                <Button variant="secondary" onClick={() => decide.mutate({ path: "request-changes", needComment: true })}>Request changes</Button>
                <Button variant="danger" onClick={() => decide.mutate({ path: "reject", needComment: true })}>Reject</Button>
              </div>
              <p className="text-xs text-text-muted">Approval records your name and time in the audit log and updates records inside NexaOps only.</p>
            </section>) : <p className="rounded bg-amber-50 p-3 text-amber-900">Your role can view this draft but cannot decide it. Ask a reviewer or admin.</p>)}
        </div>
      )}
    </Drawer>
  );
}

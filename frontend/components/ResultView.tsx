"use client";
import { ThumbsDown, ThumbsUp } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { post } from "@/lib/api";
import { inr, title } from "@/lib/format";
import { AiNotice, Badge, Button, Card, CardHead, DataTable, useToast } from "./ui";

const HIDDEN = new Set(["status", "notice", "is_demo_generated", "evidence_status", "safety_flags", "injection_flags", "citations", "steps", "run_id", "provider", "summary", "questions", "approval_id", "record_id", "order_id", "answer", "idempotent_replay", "facts", "parsed"]);

function Table({ rows }: { rows: any[] }) {
  if (!rows.length) return <p className="px-5 py-3 text-sm text-text-muted">None</p>;
  if (typeof rows[0] !== "object") return <ul className="list-disc space-y-1 px-9 py-3 text-sm">{rows.map((r, i) => <li key={i}>{String(r)}</li>)}</ul>;
  const keys = Object.keys(rows[0]).filter((k) => !["source_id", "document_id", "line"].includes(k)).slice(0, 7);
  return <DataTable columns={keys.map((k) => ({ key: k, label: title(k), render: (r: any) => (["status", "flag"].includes(k) ? <Badge>{String(r[k])}</Badge> : typeof r[k] === "object" && r[k] !== null ? JSON.stringify(r[k]) : String(r[k] ?? "—")) }))} rows={rows} />;
}

export default function ResultView({ result }: { result: any }) {
  const toast = useToast();
  const [rated, setRated] = useState<string | null>(null);
  const rate = async (rating: string) => { await post(`/ai/runs/${result.run_id}/feedback`, { rating }); setRated(rating); toast("Thanks — feedback saved"); };
  const sections = Object.entries(result).filter(([k, v]) => !HIDDEN.has(k) && v !== null && v !== "" && !(Array.isArray(v) && v.length === 0));
  const draft = result.draft;
  return (
    <div className="space-y-4">
      <AiNotice demo={result.is_demo_generated} />
      <Card>
        <CardHead title={result.status === "needs_clarification" ? "More information needed" : "Result"} action={<div className="flex gap-2">{result.evidence_status && <Badge>{`evidence: ${result.evidence_status}`}</Badge>}{result.provider && <Badge tone="neutral">{result.provider.name}</Badge>}</div>} />
        <div className="space-y-3 p-5 text-sm">
          {result.summary && <p className="leading-relaxed">{result.summary}</p>}
          {result.questions?.length > 0 && (
            <div><p className="mb-1 font-medium">Questions to answer</p><ul className="list-disc space-y-1 pl-5">{result.questions.map((q: string, i: number) => <li key={i}>{q}</li>)}</ul></div>
          )}
          {(result.safety_flags?.length > 0 || result.injection_flags?.length > 0) && <p className="text-xs text-amber-800">Safety filter acted: {[...result.safety_flags, ...(result.injection_flags?.length ? ["instruction-like text removed from sources"] : [])].join(", ")}</p>}
        </div>
      </Card>
      {draft && (
        <Card>
          <CardHead title={`Draft order ${draft.number}`} sub={`${draft.customer} — total ${inr(draft.total)} (computed by the application)`} />
          <DataTable columns={[{ key: "product", label: "Product" }, { key: "quantity", label: "Qty", align: "right" }, { key: "unit_price", label: "Unit price", align: "right", render: (r: any) => inr(r.unit_price) }, { key: "price_source", label: "Price source", render: (r: any) => <Badge tone="info">{r.price_source}</Badge> }, { key: "line_total", label: "Line total", align: "right", render: (r: any) => inr(r.line_total) }]} rows={draft.lines} />
          <div className="border-t border-paper-line px-5 py-3 text-xs text-text-muted">Status: <strong>draft</strong> — stock is not reserved and nothing is invoiced until the order is approved.</div>
        </Card>
      )}
      {result.evidence?.length > 0 && <Card><CardHead title="Evidence" sub="Looked up from your records by application code" /><Table rows={result.evidence} /></Card>}
      {sections.filter(([k]) => k !== "evidence" && k !== "draft").map(([k, v]) => (
        <Card key={k}><CardHead title={title(k)} />
          {Array.isArray(v) ? <Table rows={v as any[]} /> : typeof v === "object" ? <pre className="overflow-x-auto p-5 text-xs">{JSON.stringify(v, null, 2)}</pre> : <p className="px-5 py-3 text-sm">{String(v)}</p>}
        </Card>
      ))}
      {result.citations?.length > 0 && (
        <Card><CardHead title="Sources" sub="Retrieved from documents in this organisation" />
          <ul className="divide-y divide-paper-line">{result.citations.map((c: any) => (
            <li key={c.source_id} className="px-5 py-3 text-sm"><div className="flex flex-wrap items-center gap-2 font-medium">{c.filename}<Badge tone="neutral">{`page ${c.page ?? "—"}`}</Badge>{c.section && <Badge tone="neutral">{c.section}</Badge>}</div><blockquote className="mt-1 border-l-2 border-accent/40 pl-3 text-text-muted">{c.snippet}</blockquote></li>))}</ul>
        </Card>
      )}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
          <div className="flex flex-wrap items-center gap-2 text-text-muted">{result.steps?.map((s: any) => <Badge key={s.step} tone={s.status === "done" ? "good" : "neutral"}>{s.step.replace(/_/g, " ")}</Badge>)}</div>
          <div className="flex items-center gap-2 no-print">
            {result.approval_id && <Link href="/approvals" className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-dark">Review in approvals</Link>}
            <Button variant="secondary" onClick={() => window.print()}>Print</Button>
            <Button variant="ghost" aria-label="Helpful" disabled={!!rated} onClick={() => rate("helpful")}><ThumbsUp className="h-4 w-4" /></Button>
            <Button variant="ghost" aria-label="Not helpful" disabled={!!rated} onClick={() => rate("not_helpful")}><ThumbsDown className="h-4 w-4" /></Button>
          </div>
        </div>
      </Card>
    </div>
  );
}

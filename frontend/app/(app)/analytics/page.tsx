"use client";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Button, Card, CardHead, DataTable, Empty, ErrorState, PageHeader, Skeleton, useToast } from "@/components/ui";
import { get } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_LABEL, num, title, when } from "@/lib/format";

export default function Analytics() {
  const { can } = useMe();
  const toast = useToast();
  const q = useQuery({ queryKey: ["overview"], queryFn: async () => (await get("/analytics/overview")).data, enabled: can("view_reports") });
  const runs = useQuery({ queryKey: ["runs"], queryFn: async () => (await get("/ai/runs?page_size=25")).data });
  if (!can("view_reports")) return <Card><ErrorState error={{ status: 403, message: "Reports are not available for your role." }} /></Card>;
  const exportData = async () => {
    try { const r = await get("/export"); const blob = new Blob([JSON.stringify(r.data, null, 2)], { type: "application/json" }); const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "nexaops-export.json"; a.click(); toast("Export downloaded"); }
    catch (e) { toast((e as Error).message, "bad"); }
  };
  const byWs: Record<string, any> = {};
  (q.data?.runs_by_workspace || []).forEach((r: any) => { byWs[r.workspace] ??= { workspace: WS_LABEL[r.workspace], succeeded: 0, failed: 0 }; byWs[r.workspace][r.status === "failed" ? "failed" : "succeeded"] += r.count; });
  const approvals = Object.entries(q.data?.approvals_by_status || {}).map(([k, v]) => ({ status: k.replace("_", " "), count: v }));
  return (
    <>
      <PageHeader title="Reports & analytics" sub="Usage, reliability and review activity across workspaces." action={can("export") ? <Button variant="secondary" onClick={exportData}>Export data (JSON)</Button> : undefined} />
      {q.isError ? <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card> : (
        <div className="grid gap-5 lg:grid-cols-2">
          <Card><CardHead title="AI runs by workspace" />{!q.data ? <Skeleton className="m-5 h-52" /> : Object.keys(byWs).length === 0 ? <Empty title="No AI runs yet" /> : <div className="h-64 p-4" role="img" aria-label="Stacked bar chart of AI runs by workspace"><ResponsiveContainer><BarChart data={Object.values(byWs)}><CartesianGrid vertical={false} stroke="#e5eaec" /><XAxis dataKey="workspace" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} width={28} tick={{ fontSize: 11 }} /><Tooltip /><Legend /><Bar dataKey="succeeded" stackId="a" fill="#0d7c86" /><Bar dataKey="failed" stackId="a" fill="#be123c" /></BarChart></ResponsiveContainer></div>}</Card>
          <Card><CardHead title="Approvals by status" />{!q.data ? <Skeleton className="m-5 h-52" /> : approvals.length === 0 ? <Empty title="No approvals yet" /> : <div className="h-64 p-4" role="img" aria-label="Bar chart of approvals by status"><ResponsiveContainer><BarChart data={approvals}><CartesianGrid vertical={false} stroke="#e5eaec" /><XAxis dataKey="status" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} width={28} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="count" fill="#4c51bf" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div>}</Card>
          <Card className="lg:col-span-2"><CardHead title="AI run history" sub={q.data ? `${num(q.data.kpis.prompt_tokens)} prompt / ${num(q.data.kpis.completion_tokens)} completion tokens recorded` : undefined} />
            {runs.isError ? <ErrorState error={runs.error} /> : !runs.data ? <Skeleton className="m-5 h-32" /> : runs.data.length === 0 ? <Empty title="No runs yet" /> :
              <DataTable rows={runs.data} columns={[{ key: "workflow", label: "Workflow", render: (r: any) => title(r.workflow) }, { key: "workspace", label: "Workspace", render: (r: any) => WS_LABEL[r.workspace] }, { key: "status", label: "Status", render: (r: any) => <div><Badge>{r.status}</Badge>{r.error && <p className="mt-1 max-w-xs text-xs text-rose-700">{r.error}</p>}</div> }, { key: "model", label: "Provider / model", render: (r: any) => `${r.provider} / ${r.model}${r.is_mock ? " (demo)" : ""}` }, { key: "duration_ms", label: "Duration", align: "right", render: (r: any) => `${num(r.duration_ms)} ms` }, { key: "tokens", label: "Tokens", align: "right", render: (r: any) => (r.prompt_tokens != null ? num(r.prompt_tokens + (r.completion_tokens || 0)) : "—") }, { key: "feedback", label: "Feedback", render: (r: any) => r.feedback?.replace("_", " ") || "—" }, { key: "created_at", label: "When", render: (r: any) => when(r.created_at) }]} />}
          </Card>
        </div>)}
    </>
  );
}

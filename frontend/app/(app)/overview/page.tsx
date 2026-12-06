"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Badge, Card, CardHead, DataTable, Empty, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { get } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_HUE, WS_LABEL, num, title, when } from "@/lib/format";

export default function Overview() {
  const { me, can } = useMe();
  const q = useQuery({ queryKey: ["overview"], queryFn: async () => (await get("/analytics/overview")).data, enabled: can("view_reports") });
  const ws = useQuery({ queryKey: ["workspaces"], queryFn: async () => (await get("/workspaces")).data });
  const d = q.data;
  const kpis = d && [
    ["Pending approvals", d.kpis.pending_approvals, "/approvals"], ["AI runs", d.kpis.ai_runs, "/analytics"], ["Failed runs", d.kpis.failed_runs, "/analytics"],
    ["Avg latency", `${num(d.kpis.avg_latency_ms)} ms`, "/analytics"], ["Documents", d.kpis.documents, "/documents"], ["Extraction failures", d.kpis.documents_failed, "/documents"],
  ];
  return (
    <>
      <PageHeader title={`Welcome, ${me.user.full_name.split(" ")[0]}`} sub="What needs a person today, and where AI has been working." />
      <section aria-label="Quick start" className="mb-6 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {(ws.data || []).filter((w: any) => w.enabled).map((w: any) => (
          <Link key={w.key} href={`/workspaces/${w.key}`} className="rounded-lg border border-paper-line bg-white p-4 hover:border-accent">
            <div className="flex items-center gap-2 text-sm font-medium"><span className="h-2.5 w-2.5 rounded-full" style={{ background: WS_HUE[w.key] }} aria-hidden />{WS_LABEL[w.key]}</div>
            <p className="mt-1 text-xs text-text-muted">{w.pending_approvals} awaiting approval · {w.runs_7d} AI runs this week</p>
          </Link>
        ))}
        {ws.isLoading && [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-20" />)}
      </section>
      {!can("view_reports") ? <Card><Empty title="Reports aren't available for your role" hint="Open a workspace or the approvals inbox from the sidebar." /></Card> : q.isError ? <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card> : (
        <>
          <section className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-6" aria-label="Key figures">
            {q.isLoading ? [0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-20" />) : kpis!.map(([l, v, href]: any) => (
              <Link key={l} href={href} className="rounded-lg border border-paper-line bg-white p-4 hover:border-accent"><div className="text-2xl font-semibold tabular-nums">{v}</div><div className="mt-0.5 text-xs text-text-muted">{l}</div></Link>
            ))}
          </section>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card><CardHead title="Waiting for review" action={<Link href="/approvals" className="text-sm text-accent-dark underline">Open inbox</Link>} />
              {!d ? <Skeleton className="m-5 h-24" /> : d.pending_approvals.length === 0 ? <Empty title="Nothing waiting" hint="AI drafts that need a decision will appear here." /> :
                <DataTable columns={[{ key: "title", label: "Draft" }, { key: "workspace", label: "Workspace", render: (r: any) => WS_LABEL[r.workspace] }, { key: "created_at", label: "Created", render: (r: any) => when(r.created_at) }]} rows={d.pending_approvals} />}
            </Card>
            <Card><CardHead title="AI runs per day" sub="Last 14 days" />
              {!d ? <Skeleton className="m-5 h-40" /> : d.runs_per_day.length === 0 ? <Empty title="No AI runs yet" hint="Open a workspace and run a workflow." /> :
                <div className="h-56 p-4" role="img" aria-label="Bar chart of AI runs per day"><ResponsiveContainer><BarChart data={d.runs_per_day}><CartesianGrid vertical={false} stroke="#e5eaec" /><XAxis dataKey="date" tick={{ fontSize: 11 }} /><YAxis allowDecimals={false} tick={{ fontSize: 11 }} width={28} /><Tooltip /><Bar dataKey="count" fill="#0d7c86" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer></div>}
            </Card>
            <Card><CardHead title="Recent AI runs" action={<Link href="/analytics" className="text-sm text-accent-dark underline">All runs</Link>} />
              {!d ? <Skeleton className="m-5 h-24" /> : d.recent_runs.length === 0 ? <Empty title="No runs yet" /> :
                <DataTable columns={[{ key: "workflow", label: "Workflow", render: (r: any) => title(r.workflow) }, { key: "workspace", label: "Workspace", render: (r: any) => WS_LABEL[r.workspace] }, { key: "status", label: "Status", render: (r: any) => <Badge>{r.status}</Badge> }, { key: "is_mock", label: "Provider", render: (r: any) => (r.is_mock ? <Badge tone="info">demo</Badge> : "model") }]} rows={d.recent_runs} />}
            </Card>
            <Card><CardHead title="Recent activity" />
              {!d ? <Skeleton className="m-5 h-24" /> : d.recent_activity.length === 0 ? <Empty title="No activity recorded" /> :
                <ul className="divide-y divide-paper-line text-sm">{d.recent_activity.map((a: any, i: number) => <li key={i} className="flex justify-between px-5 py-2.5"><span>{a.action.replace(/[._]/g, " ")}</span><span className="text-xs text-text-muted">{when(a.created_at)}</span></li>)}</ul>}
            </Card>
          </div>
        </>
      )}
    </>
  );
}

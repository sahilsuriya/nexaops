"use client";
import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { Badge, Card, Empty, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { get } from "@/lib/api";
import { WS_HUE } from "@/lib/format";

export default function Directory() {
  const q = useQuery({ queryKey: ["workspaces"], queryFn: async () => (await get("/workspaces")).data });
  return (
    <>
      <PageHeader title="AI workspaces" sub="Each workspace has its own records, workflows, sources and safety limits. They share sign-in, documents, approvals and audit." />
      {q.isError ? <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card> : q.isLoading ? <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[...Array(6)].map((_, i) => <Skeleton key={i} className="h-40" />)}</div> : q.data.length === 0 ? <Card><Empty title="No workspaces enabled" hint="An organisation admin can enable workspaces." /></Card> : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {q.data.map((w: any) => (
            <article key={w.key} className="flex flex-col rounded-lg border border-paper-line bg-white p-5" style={{ borderTop: `3px solid ${WS_HUE[w.key]}` }}>
              <div className="flex items-start justify-between gap-2"><h2 className="text-base font-semibold">{w.name}</h2>{w.enabled ? <Badge tone="good">enabled</Badge> : <Badge tone="neutral">no access</Badge>}</div>
              <p className="mt-2 text-sm text-text-muted">{w.description}</p>
              <p className="mt-3 text-xs text-text-muted"><strong className="font-medium text-text">Limits:</strong> {w.limits}</p>
              <div className="mt-auto flex items-center justify-between pt-4 text-xs text-text-muted"><span>{w.runs_7d} runs this week · {w.pending_approvals} pending</span>{w.enabled ? <Link href={`/workspaces/${w.key}`} className="rounded-md bg-accent px-3 py-1.5 text-sm font-medium text-white hover:bg-accent-dark">Open</Link> : null}</div>
            </article>
          ))}
        </div>
      )}
    </>
  );
}

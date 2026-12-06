"use client";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Card, DataTable, Empty, ErrorState, PageHeader, TableSkeleton, inputCls } from "@/components/ui";
import { get } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { when } from "@/lib/format";

export default function Audit() {
  const { can } = useMe();
  const [prefix, setPrefix] = useState("");
  const q = useQuery({ queryKey: ["audit", prefix], queryFn: async () => (await get(`/audit-logs?page_size=100${prefix ? `&action=${prefix}` : ""}`)).data, enabled: can("view_audit") });
  if (!can("view_audit")) return <Card><ErrorState error={{ status: 403, message: "The audit log is available to admins and managers." }} /></Card>;
  return (
    <>
      <PageHeader title="Audit log" sub="Sign-ins, uploads, AI runs, record changes and approval decisions. Secrets and document text are never written here." action={<select aria-label="Filter by event" className={inputCls + " !w-auto"} value={prefix} onChange={(e) => setPrefix(e.target.value)}><option value="">All events</option>{["auth", "document", "ai", "approval", "record", "member", "provider"].map((p) => <option key={p}>{p}</option>)}</select>} />
      <Card>{q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : q.data.length === 0 ? <Empty title="No events" /> :
        <DataTable rows={q.data} columns={[{ key: "created_at", label: "When", render: (r: any) => when(r.created_at) }, { key: "action", label: "Event" }, { key: "entity_type", label: "Entity" }, { key: "detail", label: "Detail", render: (r: any) => <code className="text-xs">{Object.keys(r.detail || {}).length ? JSON.stringify(r.detail) : "—"}</code> }, { key: "request_id", label: "Request", render: (r: any) => <code className="text-xs">{r.request_id || "—"}</code> }]} />}</Card>
    </>
  );
}

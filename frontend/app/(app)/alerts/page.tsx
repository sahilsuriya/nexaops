"use client";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowUpRight, CheckCircle2, RefreshCw } from "lucide-react";
import Link from "next/link";
import { Badge, Button, Card, CardHead, ErrorState, PageHeader, Skeleton } from "@/components/ui";
import { get } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { buildBusinessAlerts, type ApprovalAlert, type FailedDocumentAlert, type LowStockAlert, type OverdueInvoiceAlert } from "@/lib/business-alerts";

type WholesaleDashboard = {
  stock: (LowStockAlert & { low: boolean })[];
  overdue_invoices: OverdueInvoiceAlert[];
};

export default function AlertsPage() {
  const { can, me } = useMe();
  const canRead = can("read");
  const approvals = useQuery({
    queryKey: ["business-alerts", "approvals"],
    queryFn: async () => {
      const response = await get<ApprovalAlert[]>("/approvals?status=pending&page_size=100");
      const total = Number(response.meta.total);
      return { items: response.data, total: Number.isFinite(total) ? total : response.data.length };
    },
    enabled: canRead,
    refetchInterval: 60_000,
  });
  const documents = useQuery({
    queryKey: ["business-alerts", "documents"],
    queryFn: async () => {
      const response = await get<FailedDocumentAlert[]>("/documents?status=failed&page_size=100");
      const total = Number(response.meta.total);
      return { items: response.data, total: Number.isFinite(total) ? total : response.data.length };
    },
    enabled: canRead,
    refetchInterval: 60_000,
  });
  const hasWholesale = me.workspaces.includes("wholesale");
  const wholesale = useQuery({
    queryKey: ["business-alerts", "wholesale"],
    queryFn: async () => (await get<WholesaleDashboard>("/wholesale/dashboard")).data,
    enabled: canRead && hasWholesale,
    refetchInterval: 60_000,
  });
  const isRefreshing = approvals.isFetching || documents.isFetching || wholesale.isFetching;
  const lastCheckedAt = Math.max(
    approvals.dataUpdatedAt,
    documents.dataUpdatedAt,
    hasWholesale ? wholesale.dataUpdatedAt : 0,
  );
  const hasError = approvals.isError || documents.isError || (hasWholesale && wholesale.isError);
  const isLoading = approvals.isLoading || documents.isLoading || (hasWholesale && wholesale.isLoading);

  const refresh = () => {
    void Promise.all([approvals.refetch(), documents.refetch(), hasWholesale ? wholesale.refetch() : Promise.resolve()]);
  };
  const alertSourcesAvailable = !isLoading;
  const alerts = alertSourcesAvailable
    ? buildBusinessAlerts({
      approvals: approvals.data?.items || [],
      approvalCount: approvals.data?.total,
      failedDocuments: documents.data?.items || [],
      failedDocumentCount: documents.data?.total,
        lowStock: (wholesale.data?.stock || []).filter((item) => item.low),
        overdueInvoices: wholesale.data?.overdue_invoices || [],
      }).filter((alert) => {
        if (alert.id === "pending-approvals") return approvals.data !== undefined;
        if (alert.id === "failed-documents") return documents.data !== undefined;
        return hasWholesale && wholesale.data !== undefined;
      })
    : [];
  const activeCount = alerts.reduce((total, alert) => total + alert.count, 0);

  return (
    <>
      <PageHeader
        title="Business action center"
        sub="A live view of items that may need follow-up across your enabled workspaces."
        action={<Button variant="secondary" loading={isRefreshing} onClick={refresh}><RefreshCw className="h-4 w-4" aria-hidden />Refresh</Button>}
      />
      <section className="mb-5 rounded-xl bg-gradient-to-r from-ink-900 via-ink-800 to-accent-dark p-5 text-white sm:p-7">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-medium text-ink-200">Organisation operations</p>
            <h2 className="mt-1 text-2xl font-semibold tracking-tight">{isLoading ? "Checking your workspace…" : hasError ? (activeCount ? `${activeCount} item${activeCount === 1 ? "" : "s"} found · checks need retry` : "Some checks need a retry") : activeCount ? `${activeCount} item${activeCount === 1 ? "" : "s"} to review` : "You’re all caught up"}</h2>
            <p className="mt-2 max-w-xl text-sm text-ink-200">These checks refresh every minute while this page is open. They do not send external notifications or take action automatically.</p>
          </div>
          {lastCheckedAt > 0 && <p className="text-xs text-ink-200">Last checked {new Date(lastCheckedAt).toLocaleTimeString()}</p>}
        </div>
      </section>

      {hasError && (
        <Card className="mb-5">
          <CardHead title="Some checks could not be completed" sub="A failed request is shown as an error, not as an all-clear result." />
          <div className="grid gap-3 p-4 md:grid-cols-3">
            {approvals.isError && <ErrorState error={approvals.error} retry={() => approvals.refetch()} />}
            {documents.isError && <ErrorState error={documents.error} retry={() => documents.refetch()} />}
            {hasWholesale && wholesale.isError && <ErrorState error={wholesale.error} retry={() => wholesale.refetch()} />}
          </div>
        </Card>
      )}

      <section aria-label="Operational alerts" className="grid gap-4 md:grid-cols-2">
        {isLoading ? [0, 1, 2, 3].map((item) => <Skeleton key={item} className="h-48 rounded-xl" />) :
          alerts.map((alert) => (
            <Card key={alert.id} className="overflow-hidden">
              <CardHead
                title={alert.title}
                action={<Badge tone={alert.count ? (alert.severity === "high" ? "bad" : "warn") : "good"}>{alert.count} {alert.count === 1 ? "item" : "items"}</Badge>}
              />
              {alert.count === 0 ? (
                <div className="flex items-center gap-2 px-5 py-6 text-sm text-emerald-800"><CheckCircle2 className="h-4 w-4" aria-hidden />No items need attention.</div>
              ) : (
                <div className="p-5">
                  <ul className="space-y-2 text-sm">
                    {alert.items.map((item, index) => <li key={`${alert.id}-${index}`} className="flex gap-2"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden /><span>{item}</span></li>)}
                  </ul>
                  {alert.count > alert.items.length && <p className="mt-2 text-xs text-text-muted">And {alert.count - alert.items.length} more.</p>}
                  <Link href={alert.href} className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-accent-dark hover:underline">
                    Open related workflow <ArrowUpRight className="h-4 w-4" aria-hidden />
                  </Link>
                </div>
              )}
            </Card>
          ))}
      </section>
      {!hasWholesale && <p className="mt-4 text-xs text-text-muted">Wholesale inventory and receivables checks are hidden because Wholesale is not enabled for your organisation.</p>}
    </>
  );
}

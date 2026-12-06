export type ApprovalAlert = {
  id: string;
  title: string;
  workspace: string;
};

export type FailedDocumentAlert = {
  id: string;
  filename: string;
  error?: string | null;
};

export type LowStockAlert = {
  product_id: string;
  name: string;
  on_hand: number | string;
  reorder_threshold: number | string;
};

export type OverdueInvoiceAlert = {
  id: string;
  number: string;
  customer?: string | null;
  due_date: string;
  days_overdue: number;
};

export type BusinessAlert = {
  id: string;
  title: string;
  href: string;
  severity: "high" | "medium";
  count: number;
  items: string[];
};

export function buildBusinessAlerts(input: {
  approvals: ApprovalAlert[];
  approvalCount?: number;
  failedDocuments: FailedDocumentAlert[];
  failedDocumentCount?: number;
  lowStock: LowStockAlert[];
  overdueInvoices: OverdueInvoiceAlert[];
}): BusinessAlert[] {
  const approvals = input.approvals;
  const failedDocuments = input.failedDocuments;
  const lowStock = input.lowStock;
  const overdueInvoices = input.overdueInvoices;

  return [
    {
      id: "overdue-invoices",
      title: "Overdue invoices",
      href: "/workspaces/wholesale?tab=invoices",
      severity: "high",
      count: overdueInvoices.length,
      items: overdueInvoices.slice(0, 3).map((invoice) =>
        `${invoice.number} · ${invoice.customer || "Customer"} · ${invoice.days_overdue} days overdue`,
      ),
    },
    {
      id: "low-stock",
      title: "Low-stock products",
      href: "/workspaces/wholesale?tab=products",
      severity: "high",
      count: lowStock.length,
      items: lowStock.slice(0, 3).map((product) =>
        `${product.name} · ${product.on_hand} on hand, reorder at ${product.reorder_threshold}`,
      ),
    },
    {
      id: "pending-approvals",
      title: "Pending approvals",
      href: "/approvals",
      severity: "medium",
      count: input.approvalCount ?? approvals.length,
      items: approvals.slice(0, 3).map((approval) => `${approval.title} · ${approval.workspace}`),
    },
    {
      id: "failed-documents",
      title: "Documents needing attention",
      href: "/documents",
      severity: "medium",
      count: input.failedDocumentCount ?? failedDocuments.length,
      items: failedDocuments.slice(0, 3).map((document) =>
        `${document.filename}${document.error ? ` · ${document.error}` : ""}`,
      ),
    },
  ];
}

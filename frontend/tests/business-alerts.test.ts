import { describe, expect, it } from "vitest";
import { buildBusinessAlerts } from "@/lib/business-alerts";

describe("business action center alerts", () => {
  it("summarizes actionable operational records and keeps links to their workflows", () => {
    const alerts = buildBusinessAlerts({
      approvals: [{ id: "a1", title: "Review order", workspace: "Wholesale" }],
      failedDocuments: [{ id: "d1", filename: "invoice.pdf", error: "Could not extract text" }],
      lowStock: [{ product_id: "p1", name: "Rice", on_hand: "2", reorder_threshold: "10" }],
      overdueInvoices: [{ id: "i1", number: "INV-001", customer: "Rahul Stores", due_date: "2026-12-01", days_overdue: 4 }],
    });

    expect(alerts.find((alert) => alert.id === "overdue-invoices")).toMatchObject({
      count: 1,
      severity: "high",
      href: "/workspaces/wholesale?tab=invoices",
    });
    expect(alerts.find((alert) => alert.id === "low-stock")).toMatchObject({
      href: "/workspaces/wholesale?tab=products",
      items: expect.arrayContaining([expect.stringContaining("2 on hand")]),
    });
    expect(alerts.find((alert) => alert.id === "pending-approvals")?.href).toBe("/approvals");
    expect(alerts.find((alert) => alert.id === "failed-documents")?.items[0]).toContain("Could not extract text");
  });

  it("limits preview rows while preserving the total alert count", () => {
    const alerts = buildBusinessAlerts({
      approvals: Array.from({ length: 5 }, (_, i) => ({ id: `${i}`, title: `Approval ${i}`, workspace: "Legal" })),
      approvalCount: 123,
      failedDocuments: [],
      lowStock: [],
      overdueInvoices: [],
    });
    const approvalAlert = alerts.find((alert) => alert.id === "pending-approvals");

    expect(approvalAlert?.count).toBe(123);
    expect(approvalAlert?.items).toHaveLength(3);
  });
});

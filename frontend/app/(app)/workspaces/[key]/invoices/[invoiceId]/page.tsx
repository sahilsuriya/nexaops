"use client";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { Badge, Button, Card, Empty, ErrorState, PageHeader, TableSkeleton } from "@/components/ui";
import { get } from "@/lib/api";
import { inr } from "@/lib/format";

export default function InvoicePage() {
  const { invoiceId } = useParams<{ invoiceId: string }>();
  const q = useQuery({ queryKey: ["w-invoice", invoiceId], queryFn: async () => (await get(`/wholesale/invoices/${invoiceId}`)).data });
  if (q.isError) return <Card><ErrorState error={q.error} retry={() => q.refetch()} /></Card>;
  if (q.isLoading) return <TableSkeleton />;
  const invoice = q.data;
  const d = invoice.snapshot;
  return (
    <div className="space-y-4">
      <PageHeader title={`Invoice ${invoice.number}`} sub="Review the saved tax snapshot. Verify the details with your tax professional before issuing." />
      <div className="flex items-center justify-between print:hidden">
        <Badge tone={invoice.status === "issued" ? "good" : "warn"}>{invoice.status}</Badge>
        <Button onClick={() => window.print()}>Print / Save as PDF</Button>
      </div>
      {invoice.missing_fields.length > 0 && <Card className="border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <strong>Invoice needs setup before it can be issued:</strong>
        <ul className="mt-2 list-inside list-disc">{invoice.missing_fields.map((field: string) => <li key={field}>{field}</li>)}</ul>
      </Card>}
      {!d ? <Card><Empty title="Invoice snapshot unavailable" /></Card> : (
        <Card className="p-6 print:border-0 print:shadow-none">
          {invoice.status !== "issued" && <div className="mb-4 text-center text-lg font-bold tracking-widest text-amber-700">DRAFT — NOT A TAX INVOICE</div>}
          <div className="mb-6 flex items-start justify-between border-b border-paper-line pb-4">
            <div><h1 className="text-2xl font-bold">{d.document_title}</h1><p className="mt-1 text-sm text-text-muted">Invoice No: {d.invoice_number}</p></div>
            <dl className="text-right text-sm"><dt>Date: {d.invoice_date}</dt><dd>Due: {d.due_date}</dd><dd>Status: {invoice.status}</dd></dl>
          </div>
          <div className="mb-6 grid gap-6 sm:grid-cols-2">
            <section><h2 className="mb-1 font-semibold">Supplier</h2><p>{d.seller.legal_name || "Not configured"}</p><p className="whitespace-pre-line text-sm">{d.seller.address}</p><p className="text-sm">GSTIN: {d.seller.gstin || "Not configured"}</p><p className="text-sm">State code: {d.seller.state_code || "—"}</p></section>
            <section><h2 className="mb-1 font-semibold">Bill to</h2><p>{d.buyer.legal_name}</p><p className="whitespace-pre-line text-sm">{d.buyer.address}</p><p className="text-sm">GSTIN: {d.buyer.gstin || "Unregistered / not provided"}</p><p className="text-sm">Place of supply: {d.place_of_supply || "—"}</p></section>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead><tr className="border-y border-paper-line text-left"><th className="p-2">Item / HSN</th><th className="p-2 text-right">Qty</th><th className="p-2 text-right">Rate</th><th className="p-2 text-right">Taxable</th><th className="p-2 text-right">GST</th><th className="p-2 text-right">CGST</th><th className="p-2 text-right">SGST</th><th className="p-2 text-right">IGST</th><th className="p-2 text-right">Total</th></tr></thead>
              <tbody>{d.lines.map((line: any, i: number) => <tr key={`${line.hsn_code}-${i}`} className="border-b border-paper-line">
                <td className="p-2">{line.description}<div className="text-xs text-text-muted">HSN {line.hsn_code || "missing"}</div></td><td className="p-2 text-right">{line.quantity} {line.unit}</td><td className="p-2 text-right">{inr(line.unit_price)}</td><td className="p-2 text-right">{inr(line.taxable_value)}</td><td className="p-2 text-right">{line.gst_rate}%</td><td className="p-2 text-right">{inr(line.cgst)}</td><td className="p-2 text-right">{inr(line.sgst)}</td><td className="p-2 text-right">{inr(line.igst)}</td><td className="p-2 text-right">{inr(line.total)}</td>
              </tr>)}</tbody>
            </table>
          </div>
          <div className="mt-5 ml-auto max-w-xs space-y-1 text-sm">
            <div className="flex justify-between"><span>Taxable value</span><strong>{inr(d.subtotal)}</strong></div>
            {Number(d.cgst_total) > 0 && <div className="flex justify-between"><span>CGST</span><span>{inr(d.cgst_total)}</span></div>}
            {Number(d.sgst_total) > 0 && <div className="flex justify-between"><span>SGST</span><span>{inr(d.sgst_total)}</span></div>}
            {Number(d.igst_total) > 0 && <div className="flex justify-between"><span>IGST</span><span>{inr(d.igst_total)}</span></div>}
            <div className="flex justify-between border-t border-paper-line pt-2 text-base"><span>Total payable</span><strong>{inr(d.total)}</strong></div>
            <p className="pt-2 text-xs text-text-muted">Payment terms: {d.payment_terms_days} days · Reverse charge: {d.reverse_charge ? "Yes" : "No"}</p>
          </div>
          <p className="mt-8 border-t border-paper-line pt-3 text-xs text-text-muted">Tax details are calculated from organisation and product records. Confirm applicable GST rules and invoice requirements before use.</p>
        </Card>
      )}
    </div>
  );
}

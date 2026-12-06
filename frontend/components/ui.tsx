"use client";
import clsx from "clsx";
import { AlertTriangle, Inbox, Loader2, X } from "lucide-react";
import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { ApiError } from "@/lib/api";

export function Button({ variant = "primary", loading, className, children, ...p }: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost"; loading?: boolean }) {
  const v = { primary: "bg-accent text-white hover:bg-accent-dark", secondary: "bg-white border border-paper-line text-text hover:bg-paper", danger: "bg-rose-700 text-white hover:bg-rose-800", ghost: "text-text-muted hover:bg-paper" }[variant];
  return (
    <button {...p} disabled={p.disabled || loading} className={clsx("inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed", v, className)}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" aria-hidden />}{children}
    </button>
  );
}

export const Card = ({ className, children }: { className?: string; children: React.ReactNode }) => <section className={clsx("rounded-lg border border-paper-line bg-paper-card", className)}>{children}</section>;
export const CardHead = ({ title, action, sub }: { title: string; action?: React.ReactNode; sub?: string }) => (
  <div className="flex items-start justify-between gap-3 border-b border-paper-line px-5 py-3.5"><div><h2 className="text-[15px] font-semibold">{title}</h2>{sub && <p className="mt-0.5 text-xs text-text-muted">{sub}</p>}</div>{action}</div>
);

const TONES: Record<string, string> = { neutral: "bg-slate-100 text-slate-700", good: "bg-emerald-50 text-emerald-800", warn: "bg-amber-50 text-amber-800", bad: "bg-rose-50 text-rose-800", info: "bg-accent-soft text-accent-dark" };
const STATUS_TONE: Record<string, string> = { ready: "good", approved: "good", succeeded: "good", paid: "good", supported: "good", provided: "good", met: "good", confirmed: "good", issued: "info", active: "info", pending: "warn", processing: "warn", draft: "warn", partial: "warn", changes_requested: "warn", unknown: "warn", running: "warn", failed: "bad", rejected: "bad", insufficient: "bad", missing: "bad", not_met: "bad" };
export const Badge = ({ tone, children }: { tone?: string; children: React.ReactNode }) => {
  const key = tone || STATUS_TONE[String(children).toLowerCase().replace(/ /g, "_")] || "neutral";
  return <span className={clsx("inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium", TONES[key] || TONES.neutral)}>{String(children).replace(/_/g, " ")}</span>;
};

export const Skeleton = ({ className }: { className?: string }) => <div className={clsx("animate-pulse rounded bg-slate-200/70", className)} aria-hidden />;
export const TableSkeleton = () => <div className="space-y-2 p-5" role="status" aria-label="Loading"><Skeleton className="h-5 w-full" /><Skeleton className="h-5 w-11/12" /><Skeleton className="h-5 w-10/12" /></div>;

export function Empty({ title, hint, action }: { title: string; hint?: string; action?: React.ReactNode }) {
  return <div className="flex flex-col items-center gap-2 px-6 py-12 text-center"><Inbox className="h-8 w-8 text-slate-400" aria-hidden /><p className="font-medium">{title}</p>{hint && <p className="max-w-sm text-sm text-text-muted">{hint}</p>}{action}</div>;
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const e = error as ApiError;
  const denied = e?.status === 403;
  return (
    <div role="alert" className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <AlertTriangle className={clsx("h-8 w-8", denied ? "text-amber-500" : "text-rose-500")} aria-hidden />
      <p className="font-medium">{denied ? "You don't have access to this" : e?.status === 0 ? "You appear to be offline" : "Something went wrong"}</p>
      <p className="max-w-md text-sm text-text-muted">{e?.message || "Try again in a moment."}{denied && " Ask an organisation admin to change your role or workspace access."}</p>
      {retry && !denied && <Button variant="secondary" onClick={retry}>Try again</Button>}
    </div>
  );
}

export const Field = ({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: React.ReactNode }) => (
  <label className="block text-sm"><span className="mb-1 block font-medium">{label}</span>{children}{hint && <span className="mt-1 block text-xs text-text-muted">{hint}</span>}{error && <span role="alert" className="mt-1 block text-xs text-rose-700">{error}</span>}</label>
);
export const inputCls = "w-full rounded-md border border-paper-line bg-white px-3 py-2 text-sm placeholder:text-slate-400 focus:border-accent";

export function Drawer({ open, onClose, title, children, width = "max-w-2xl" }: { open: boolean; onClose: () => void; title: string; children: React.ReactNode; width?: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h); ref.current?.focus();
    return () => window.removeEventListener("keydown", h);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-40 flex justify-end bg-ink-950/40" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div ref={ref} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title} className={clsx("flex h-full w-full flex-col bg-white shadow-xl", width)}>
        <div className="flex items-center justify-between border-b border-paper-line px-5 py-3.5"><h2 className="text-base font-semibold">{title}</h2><button onClick={onClose} aria-label="Close panel" className="rounded p-1 hover:bg-paper"><X className="h-5 w-5" /></button></div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}

const ToastCtx = createContext<(msg: string, tone?: "good" | "bad") => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<{ id: number; msg: string; tone: string }[]>([]);
  const push = useCallback((msg: string, tone: "good" | "bad" = "good") => {
    const id = Date.now() + Math.random();
    setItems((i) => [...i, { id, msg, tone }]);
    setTimeout(() => setItems((i) => i.filter((x) => x.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 space-y-2" role="status" aria-live="polite">
        {items.map((t) => <div key={t.id} className={clsx("max-w-sm rounded-md px-4 py-2.5 text-sm text-white shadow-lg", t.tone === "bad" ? "bg-rose-700" : "bg-ink-800")}>{t.msg}</div>)}
      </div>
    </ToastCtx.Provider>
  );
}

export function DataTable<T extends Record<string, any>>({ columns, rows, onRow }: { columns: { key: string; label: string; render?: (r: T) => React.ReactNode; align?: "right" }[]; rows: T[]; onRow?: (r: T) => void }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead><tr className="border-b border-paper-line text-xs text-text-muted">{columns.map((c) => <th key={c.key} scope="col" className={clsx("px-5 py-2.5 font-medium", c.align === "right" && "text-right")}>{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id ?? i} className={clsx("border-b border-paper-line/70 last:border-0", onRow && "cursor-pointer hover:bg-paper/70")} onClick={() => onRow?.(r)} tabIndex={onRow ? 0 : undefined} onKeyDown={(e) => onRow && e.key === "Enter" && onRow(r)}>
              {columns.map((c) => <td key={c.key} className={clsx("px-5 py-3 align-top", c.align === "right" && "text-right tabular-nums")}>{c.render ? c.render(r) : String(r[c.key] ?? "—")}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export const AiNotice = ({ demo }: { demo?: boolean }) => (
  <div className="flex flex-wrap items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-900">
    <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden /><span><strong>AI-generated — verify before acting.</strong> Nothing is sent, filed, paid or confirmed without human approval.</span>
    {demo && <Badge tone="info">demo output (mock provider)</Badge>}
  </div>
);

export const PageHeader = ({ title, sub, action }: { title: string; sub?: string; action?: React.ReactNode }) => (
  <div className="mb-6 flex flex-wrap items-end justify-between gap-3"><div><h1 className="text-2xl font-semibold tracking-tight">{title}</h1>{sub && <p className="mt-1 max-w-2xl text-sm text-text-muted">{sub}</p>}</div>{action}</div>
);

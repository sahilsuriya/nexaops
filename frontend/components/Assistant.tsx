"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Sparkles } from "lucide-react";
import { ApiError, get, post } from "@/lib/api";
import { CONFIG, FieldSpec } from "@/features/config";
import { Badge, Button, Card, CardHead, Field, inputCls, useToast, AiNotice } from "./ui";
import ResultView from "./ResultView";

export function DynamicFields({ fields, form }: { fields: FieldSpec[]; form: ReturnType<typeof useForm<any>> }) {
  const { register, formState: { errors } } = form;
  return (
    <>
      {fields.map((f) => (
        <Field key={f.name} label={f.label + (f.required ? "" : "")} hint={f.hint} error={errors[f.name] ? `${f.label} is required` : undefined}>
          {f.type === "textarea" || f.type === "kv" ? <textarea rows={f.type === "kv" ? 3 : 4} className={inputCls} {...register(f.name, { required: f.required })} />
            : f.type === "select" ? <select className={inputCls} {...register(f.name)}><option value="">Select…</option>{f.options!.map((o) => <option key={o}>{o}</option>)}</select>
            : f.type === "doc" || f.type === "docs" ? <DocSelect spec={f} form={form} />
            : f.type === "record" ? <RecordSelect spec={f} form={form} />
            : <input type={f.type === "number" ? "number" : "text"} step="any" className={inputCls} {...register(f.name, { required: f.required })} />}
        </Field>
      ))}
    </>
  );
}

function DocSelect({ spec, form }: { spec: FieldSpec; form: ReturnType<typeof useForm<any>> }) {
  const q = useQuery({ queryKey: ["docs-ready", spec.workspace], queryFn: async () => (await get(`/documents?workspace=${spec.workspace}&status=ready&page_size=100`)).data });
  const multi = spec.type === "docs";
  return (
    <select multiple={multi} size={multi ? 4 : undefined} className={inputCls} {...form.register(spec.name, { required: spec.required })}>
      {!multi && <option value="">{q.isLoading ? "Loading…" : "Select a document…"}</option>}
      {(q.data || []).map((d: any) => <option key={d.id} value={d.id}>{d.filename} ({d.doc_type || "document"})</option>)}
    </select>
  );
}

function RecordSelect({ spec, form }: { spec: FieldSpec; form: ReturnType<typeof useForm<any>> }) {
  const ws = (form as any).workspace;
  const q = useQuery({ queryKey: ["rec-select", ws, spec.alias], queryFn: async () => (await get(`/${ws}/${spec.alias}?page_size=100`)).data });
  return (
    <select className={inputCls} {...form.register(spec.name, { required: spec.required })}>
      <option value="">{q.isLoading ? "Loading…" : "Select…"}</option>
      {(q.data || []).map((r: any) => <option key={r.id} value={r.id}>{r.title}</option>)}
    </select>
  );
}

export default function Assistant({ workspace, limits }: { workspace: string; limits?: string }) {
  const cfg = CONFIG[workspace];
  const [wfName, setWfName] = useState(cfg.workflows[0].name);
  const wf = cfg.workflows.find((w) => w.name === wfName)!;
  const form = useForm<any>();
  (form as any).workspace = workspace;
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const qc = useQueryClient();

  const run = form.handleSubmit(async (v) => {
    setBusy(true); setError(null); setResult(null);
    const input: any = { ...v };
    if (typeof input.answers === "string") input.answers = Object.fromEntries(input.answers.split("\n").map((l: string) => l.split("=").map((s) => s.trim())).filter((p: string[]) => p[0] && p[1]));
    if (input.progress_percent === "") delete input.progress_percent;
    try {
      const r = await post(`/ai/workspaces/${workspace}/run`, { workflow: wf.name, input }, { "Idempotency-Key": crypto.randomUUID() });
      setResult(r.data);
      qc.invalidateQueries();
    } catch (e) { setError(e as ApiError); toast((e as Error).message, "bad"); }
    finally { setBusy(false); }
  });

  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,26rem)_1fr]">
      <Card className="self-start">
        <CardHead title="AI assistant" sub={limits} action={<Sparkles className="h-4 w-4 text-accent" aria-hidden />} />
        <form onSubmit={run} className="space-y-4 p-5">
          {cfg.workflows.length > 1 && (
            <div role="tablist" aria-label="Workflow" className="flex gap-1 rounded-md bg-paper p-1">
              {cfg.workflows.map((w) => <button type="button" role="tab" aria-selected={w.name === wfName} key={w.name} onClick={() => { setWfName(w.name); setResult(null); form.reset(); }} className={`flex-1 rounded px-2 py-1.5 text-sm ${w.name === wfName ? "bg-white font-medium shadow-sm" : "text-text-muted"}`}>{w.label}</button>)}
            </div>
          )}
          <p className="text-xs text-text-muted">{wf.help}</p>
          <DynamicFields key={wf.name} fields={wf.fields} form={form} />
          <Button type="submit" loading={busy} className="w-full">{busy ? "Working…" : wf.label}</Button>
        </form>
      </Card>
      <div className="min-w-0 space-y-4">
        {!result && !error && !busy && <Card><div className="p-8 text-center text-sm text-text-muted">Run a workflow to see its steps, evidence, sources and any draft waiting for approval.<div className="mt-4"><AiNotice /></div></div></Card>}
        {busy && <Card><div className="p-8 text-center text-sm text-text-muted" role="status">Gathering records, retrieving sources and drafting…</div></Card>}
        {error && <Card><div role="alert" className="p-5 text-sm"><Badge tone="bad">failed</Badge><p className="mt-2">{error.message}</p><p className="mt-1 text-xs text-text-muted">The failed attempt is recorded in AI run history. Nothing was saved.</p></div></Card>}
        {result && <ResultView result={result} />}
      </div>
    </div>
  );
}

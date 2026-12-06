"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useForm } from "react-hook-form";
import { Badge, Button, Card, CardHead, ErrorState, Field, PageHeader, Skeleton, inputCls, useToast } from "@/components/ui";
import { API_URL, del, get, post, put } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WholesaleTaxProfile } from "@/components/WholesaleOperations";

export default function Settings() {
  const { me, can } = useMe();
  const toast = useToast();
  const qc = useQueryClient();
  const prov = useQuery({ queryKey: ["provider"], queryFn: async () => (await get("/settings/provider")).data, enabled: can("manage_settings") });
  const health = useQuery({ queryKey: ["health"], queryFn: async () => (await fetch(`${API_URL}/api/v1/health/ready`)).json() });
  const form = useForm<any>({ defaultValues: { provider: "groq", model: "llama-3.3-70b-versatile", endpoint: "", secret_ref: "GROQ_API_KEY" } });
  const [test, setTest] = useState<any>(null);
  useEffect(() => { const c = prov.data?.configured; if (c) form.reset({ provider: c.provider, model: c.model, endpoint: c.endpoint || "", secret_ref: c.secret_ref || "" }); }, [prov.data, form]);
  const save = form.handleSubmit(async (v) => {
    try { await put("/settings/provider", { ...v, endpoint: v.endpoint || null, secret_ref: v.secret_ref || null }); toast("Provider saved"); qc.invalidateQueries({ queryKey: ["provider"] }); } catch (e) { toast((e as Error).message, "bad"); }
  });
  const runTest = async () => { setTest(null); try { setTest((await post("/settings/provider/test")).data); } catch (e) { setTest({ ok: false, message: (e as Error).message }); } };
  const reset = async () => { await del("/settings/provider"); toast("Using the environment default again"); qc.invalidateQueries({ queryKey: ["provider"] }); };
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card><CardHead title="Organisation" /><dl className="grid grid-cols-[8rem_1fr] gap-y-2 p-5 text-sm"><dt className="text-text-muted">Name</dt><dd>{me.tenant.name}</dd><dt className="text-text-muted">Plan</dt><dd>{me.tenant.plan}</dd><dt className="text-text-muted">Your role</dt><dd>{me.role.replace("_", " ")}</dd><dt className="text-text-muted">Workspaces</dt><dd className="flex flex-wrap gap-1">{me.workspaces.map((w) => <Badge key={w} tone="neutral">{w}</Badge>)}</dd></dl></Card>
        {me.workspaces.includes("wholesale") && <WholesaleTaxProfile canManage={can("manage_settings")} />}
        <Card><CardHead title="System status" />{health.isLoading ? <Skeleton className="m-5 h-24" /> : health.isError ? <ErrorState error={health.error} retry={() => health.refetch()} /> : <ul className="divide-y divide-paper-line text-sm">{Object.entries(health.data.checks).map(([k, v]: any) => <li key={k} className="flex items-center justify-between px-5 py-2.5"><span className="capitalize">{k.replace("_", " ")}</span><Badge tone={v.status === "ok" ? "good" : v.status === "down" ? "bad" : "neutral"}>{v.status.replace("_", " ")}</Badge></li>)}</ul>}</Card>
        <Card className="lg:col-span-2"><CardHead title="AI model provider" sub="Mock mode is always available and needs no key. API keys are never stored or shown here — set them as environment variables on the server and reference the variable name." />
          {!can("manage_settings") ? <ErrorState error={{ status: 403, message: "Only admins can change provider settings." }} /> : prov.isLoading ? <Skeleton className="m-5 h-32" /> : (
            <div className="grid gap-6 p-5 lg:grid-cols-2">
              <form onSubmit={save} className="space-y-3">
                <Field label="Provider"><select className={inputCls} {...form.register("provider")}>{(prov.data?.supported || []).map((p: string) => <option key={p}>{p}</option>)}</select></Field>
                <Field label="Model ID" hint="Use a model available on your account; nothing is assumed."><input className={inputCls} {...form.register("model", { required: true })} /></Field>
                <Field label="Endpoint (optional)" hint="Leave blank for the provider default."><input className={inputCls} placeholder="https://api.groq.com/openai/v1" {...form.register("endpoint")} /></Field>
                <Field label="Secret reference" hint="Name of the server environment variable holding the key, e.g. GROQ_API_KEY."><input className={inputCls} {...form.register("secret_ref")} /></Field>
                <div className="flex flex-wrap gap-2"><Button type="submit" loading={form.formState.isSubmitting}>Save provider</Button><Button type="button" variant="secondary" onClick={runTest}>Test connection</Button>{prov.data?.configured && <Button type="button" variant="ghost" onClick={reset}>Use server default</Button>}</div>
              </form>
              <div className="space-y-3 text-sm">
                <div className="rounded-md bg-paper p-4"><p className="font-medium">Currently in use</p><p className="mt-1">{prov.data?.effective.provider} · {prov.data?.effective.model} {prov.data?.effective.is_mock && <Badge tone="info">demo mode</Badge>}</p>{prov.data?.configured && <p className="mt-2 text-xs text-text-muted">Secret {prov.data.configured.secret_ref ? (prov.data.configured.secret_present ? "found on the server" : "NOT found on the server") : "not referenced"}.</p>}</div>
                {test && <p role="status" className={`rounded-md p-3 ${test.ok ? "bg-emerald-50 text-emerald-900" : "bg-rose-50 text-rose-900"}`}>{test.message}</p>}
              </div>
            </div>)}
        </Card>
      </div>
    </>
  );
}

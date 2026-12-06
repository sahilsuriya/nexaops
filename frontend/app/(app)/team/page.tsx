"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Badge, Button, Card, CardHead, DataTable, ErrorState, Field, PageHeader, TableSkeleton, inputCls, useToast } from "@/components/ui";
import { del, get, patch, post } from "@/lib/api";
import { useMe } from "@/lib/auth";

const ROLES = [["tenant_admin", "Tenant admin"], ["manager", "Manager"], ["operator", "Operator / analyst"], ["reviewer", "Reviewer / approver"]];
const DESC: Record<string, string> = { tenant_admin: "Everything, including members and settings", manager: "Read records, reports, audit log and exports", operator: "Create records, upload documents, run AI workflows", reviewer: "Read everything and approve or reject AI drafts" };

export default function Team() {
  const { me, can } = useMe();
  const admin = can("manage_members");
  const qc = useQueryClient();
  const toast = useToast();
  const q = useQuery({ queryKey: ["members"], queryFn: async () => (await get(`/tenants/${me.tenant.id}/members`)).data });
  const [invite, setInvite] = useState<string>("");
  const form = useForm<{ email: string; role: string }>({ defaultValues: { role: "operator" } });
  const send = form.handleSubmit(async (v) => {
    try { const r = await post(`/tenants/${me.tenant.id}/members/invite`, v); setInvite(r.data.dev_invite_token || ""); toast(`Invitation created for ${v.email}`); form.reset({ role: "operator", email: "" }); } catch (e) { toast((e as Error).message, "bad"); }
  });
  const setRole = async (id: string, role: string) => { try { await patch(`/tenants/${me.tenant.id}/members/${id}`, { role }); toast("Role updated"); qc.invalidateQueries({ queryKey: ["members"] }); } catch (e) { toast((e as Error).message, "bad"); } };
  const remove = async (id: string) => { if (!confirm("Remove this member? They lose access immediately.")) return; try { await del(`/tenants/${me.tenant.id}/members/${id}`); toast("Member removed"); qc.invalidateQueries({ queryKey: ["members"] }); } catch (e) { toast((e as Error).message, "bad"); } };
  return (
    <>
      <PageHeader title="Team & access" sub="Roles are enforced by the server on every request, not just hidden in the interface." />
      <div className="grid gap-5 xl:grid-cols-[1fr_22rem]">
        <Card><CardHead title="Members" />
          {q.isError ? <ErrorState error={q.error} retry={() => q.refetch()} /> : q.isLoading ? <TableSkeleton /> : <DataTable rows={q.data} columns={[{ key: "full_name", label: "Name" }, { key: "email", label: "Email" },
            { key: "role", label: "Role", render: (r: any) => admin && r.user_id !== me.user.id ? <select aria-label={`Role for ${r.email}`} className={inputCls + " !w-auto"} value={r.role} onChange={(e) => setRole(r.id, e.target.value)}>{ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select> : <Badge tone="info">{r.role.replace("_", " ")}</Badge> },
            { key: "act", label: "", render: (r: any) => (admin && r.user_id !== me.user.id ? <Button variant="ghost" onClick={() => remove(r.id)}>Remove</Button> : null) }]} />}
        </Card>
        <div className="space-y-5">
          {admin && <Card><CardHead title="Invite a teammate" /><form onSubmit={send} className="space-y-3 p-5"><Field label="Email"><input type="email" required className={inputCls} {...form.register("email", { required: true })} /></Field>
            <Field label="Role" hint={DESC[form.watch("role")]}><select className={inputCls} {...form.register("role")}>{ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
            <Button type="submit" loading={form.formState.isSubmitting}>Create invitation</Button>
            {invite && <p className="rounded bg-amber-50 p-3 text-xs text-amber-900">Development mode: no email is sent. Give this code to the invitee; they use it on the sign-in page via the API <code>/auth/accept-invite</code>.<br /><code className="break-all font-semibold">{invite}</code></p>}</form></Card>}
          <Card><CardHead title="Role guide" /><dl className="space-y-2 p-5 text-sm">{ROLES.map(([v, l]) => <div key={v}><dt className="font-medium">{l}</dt><dd className="text-text-muted">{DESC[v]}</dd></div>)}</dl></Card>
        </div>
      </div>
    </>
  );
}

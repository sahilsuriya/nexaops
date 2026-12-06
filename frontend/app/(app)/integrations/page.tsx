"use client";
import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Badge, Button, Card, CardHead, Empty, ErrorState, Field, PageHeader, Skeleton, inputCls, useToast } from "@/components/ui";
import { del, get, post, put } from "@/lib/api";
import { useMe } from "@/lib/auth";

const ITEMS = [
  ["Groq / OpenAI / Gemini", "Language models behind the AI gateway", "Configured on the server with LLM_PROVIDER and an API key; selectable in Settings."],
  ["Speech-to-text", "Voice orders for the Wholesale workspace", "Adapter interface only. Typed orders work today; connect a transcription service to enable voice."],
  ["Weather provider", "Weather-aware reminders in Agriculture", "Not configured. No weather advice is shown without a real provider."],
  ["Legal research source", "Approved statute and case-law connector", "Not configured. Legal answers use only documents uploaded by your organisation."],
  ["Government knowledge base", "Official, date-stamped requirement sources", "Demo catalogue only. Replace with a maintained official source before real use."],
  ["Object storage (S3-compatible)", "File storage for uploads", "Local disk storage is active. The storage interface is ready for an S3 adapter."],
  ["Vector search (Qdrant)", "Semantic retrieval", "Keyword retrieval is active. The retriever interface is the adapter boundary."],
  ["Email", "Invitations and password resets", "Mocked in development: codes are shown on screen instead of being emailed."],
];

type Connector = {
  id: string;
  name: string;
  endpoint: string;
  secret_ref: string | null;
  available_tools: { name: string; description: string }[];
  allowed_tools: string[];
  enabled: boolean;
};

export default function Integrations() {
  const { can } = useMe();
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [endpoint, setEndpoint] = useState("");
  const [secretRef, setSecretRef] = useState("");
  const connectors = useQuery({ queryKey: ["mcp-connectors"], queryFn: async () => (await get("/integrations/mcp")).data, enabled: can("manage_settings") });
  const create = useMutation({
    mutationFn: () => post("/integrations/mcp", { name, endpoint, secret_ref: secretRef || null }),
    onSuccess: () => { toast("MCP connector saved. Discover its tools to continue."); setName(""); setEndpoint(""); setSecretRef(""); qc.invalidateQueries({ queryKey: ["mcp-connectors"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return (
    <>
      <PageHeader title="Integrations" sub="Configure organisation-specific connectors. External actions are not automatically run by the AI." />
      <div className="mb-5 grid gap-4 md:grid-cols-2">{ITEMS.map(([n, d, s]) => <Card key={n} className="p-5"><div className="flex items-start justify-between gap-2"><h2 className="font-semibold">{n}</h2><Badge tone="neutral">{n.startsWith("Groq") ? "server-configured" : "not connected"}</Badge></div><p className="mt-1 text-sm text-text-muted">{d}</p><p className="mt-3 text-sm">{s}</p></Card>)}</div>
      <Card className="mb-5"><CardHead title="Remote MCP connectors" sub="Connect to HTTPS Streamable HTTP MCP servers. The server operator must allow-list each host with MCP_ALLOWED_HOSTS." />
        {!can("manage_settings") ? <p className="p-5 text-sm text-text-muted">Only organisation administrators can configure connectors.</p> :
          <div className="grid gap-3 p-5 sm:grid-cols-2">
            <Field label="Connector name"><input className={inputCls} value={name} onChange={(e) => setName(e.target.value)} placeholder="Inventory system" /></Field>
            <Field label="MCP endpoint"><input className={inputCls} value={endpoint} onChange={(e) => setEndpoint(e.target.value)} placeholder="https://mcp.example.com/mcp" /></Field>
            <Field label="Bearer token secret reference" hint="Optional environment-variable name, never the token itself."><input className={inputCls} value={secretRef} onChange={(e) => setSecretRef(e.target.value)} placeholder="INVENTORY_MCP_TOKEN" /></Field>
            <div className="flex items-end"><Button loading={create.isPending} disabled={name.trim().length < 2 || !endpoint.startsWith("https://")} onClick={() => create.mutate()}>Add connector</Button></div>
          </div>}
      </Card>
      {can("manage_settings") && (connectors.isError ? <Card><ErrorState error={connectors.error} retry={() => connectors.refetch()} /></Card> : connectors.isLoading ? <Skeleton className="h-40" /> : connectors.data.length === 0 ? <Card><Empty title="No MCP connectors configured" hint="Add an allow-listed HTTPS endpoint above." /></Card> :
        <div className="space-y-4">{connectors.data.map((connector: Connector) => <ConnectorCard key={connector.id} connector={connector} />)}</div>)}
    </>
  );
}

function ConnectorCard({ connector }: { connector: Connector }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [tools, setTools] = useState(connector.allowed_tools);
  const [enabled, setEnabled] = useState(connector.enabled);
  useEffect(() => { setTools(connector.allowed_tools); setEnabled(connector.enabled); }, [connector]);
  const discover = useMutation({
    mutationFn: () => post(`/integrations/mcp/${connector.id}/discover`),
    onSuccess: () => { toast("MCP tools discovered"); qc.invalidateQueries({ queryKey: ["mcp-connectors"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  const save = useMutation({
    mutationFn: () => put(`/integrations/mcp/${connector.id}`, { allowed_tools: tools, enabled }),
    onSuccess: () => { toast("Connector tool allowlist saved"); qc.invalidateQueries({ queryKey: ["mcp-connectors"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  const remove = useMutation({
    mutationFn: () => del(`/integrations/mcp/${connector.id}`),
    onSuccess: () => { toast("Connector removed"); qc.invalidateQueries({ queryKey: ["mcp-connectors"] }); },
    onError: (e: Error) => toast(e.message, "bad"),
  });
  return <Card><CardHead title={connector.name} sub={connector.endpoint} action={<Badge tone={connector.enabled ? "good" : "neutral"}>{connector.enabled ? "enabled" : "disabled"}</Badge>} />
    <div className="space-y-4 p-5">
      {connector.secret_ref && <p className="text-xs text-text-muted">Auth token reference: {connector.secret_ref} (secret remains on the server).</p>}
      <div className="flex flex-wrap gap-2"><Button variant="secondary" loading={discover.isPending} onClick={() => discover.mutate()}>Test connection & discover tools</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Remove connector</Button></div>
      {connector.available_tools.length > 0 ? <fieldset><legend className="mb-2 text-sm font-medium">Allowed tools</legend><div className="space-y-2">{connector.available_tools.map((tool) => <label key={tool.name} className="flex gap-2 rounded border border-paper-line p-2 text-sm">
        <input type="checkbox" checked={tools.includes(tool.name)} onChange={() => setTools((current) => current.includes(tool.name) ? current.filter((x) => x !== tool.name) : [...current, tool.name])} />
        <span><strong>{tool.name}</strong>{tool.description && <span className="block text-xs text-text-muted">{tool.description}</span>}</span>
      </label>)}</div>
        <label className="mt-3 flex items-center gap-2 text-sm"><input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />Enable this connector for future approved workflows</label>
        <Button className="mt-3" loading={save.isPending} onClick={() => save.mutate()}>Save tool allowlist</Button>
      </fieldset> : <p className="text-sm text-text-muted">Discover tools before enabling this connector. Discovered tools are not invoked automatically in this release.</p>}
    </div>
  </Card>;
}

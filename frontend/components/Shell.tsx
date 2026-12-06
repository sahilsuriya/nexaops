"use client";
import clsx from "clsx";
import { Bell, BookOpen, ChevronDown, ClipboardCheck, FileText, Gauge, HelpCircle, LayoutGrid, LogOut, Menu, Plug, ScrollText, Search, Settings, Users, WifiOff } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { get, post, tokens } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { WS_HUE, WS_LABEL } from "@/lib/format";

const NAV = [
  { href: "/overview", label: "Overview", icon: Gauge },
  { href: "/alerts", label: "Action center", icon: Bell },
  { href: "/documents", label: "Documents & knowledge", icon: FileText },
  { href: "/approvals", label: "Tasks & approvals", icon: ClipboardCheck },
  { href: "/analytics", label: "Reports & analytics", icon: BookOpen, perm: "view_reports" },
  { href: "/team", label: "Team & access", icon: Users },
  { href: "/integrations", label: "Integrations", icon: Plug },
  { href: "/settings", label: "Settings", icon: Settings },
  { href: "/audit", label: "Audit log", icon: ScrollText, perm: "view_audit" },
];

function useOnline() {
  const [on, setOn] = useState(true);
  useEffect(() => {
    setOn(navigator.onLine);
    const a = () => setOn(true), b = () => setOn(false);
    window.addEventListener("online", a); window.addEventListener("offline", b);
    return () => { window.removeEventListener("online", a); window.removeEventListener("offline", b); };
  }, []);
  return on;
}

export default function Shell({ children }: { children: React.ReactNode }) {
  const { me, can, logout } = useMe();
  const path = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [menu, setMenu] = useState(false);
  const [q, setQ] = useState("");
  const online = useOnline();
  const pending = useQuery({ queryKey: ["approvals", "pending-count"], queryFn: async () => (await get("/approvals?status=pending&page_size=1")).meta.total as number, refetchInterval: 30_000 });
  useEffect(() => setOpen(false), [path]);

  const switchTenant = async (id: string) => {
    const r = await post("/auth/switch-tenant", { tenant_id: id });
    tokens.save(r.data); window.location.href = "/overview";
  };

  const nav = (
    <nav aria-label="Main" className="flex h-full flex-col gap-1 overflow-y-auto px-3 py-4 text-sm">
      <div className="px-2 pb-4"><div className="text-lg font-semibold tracking-tight text-white">NexaOps AI</div><div className="truncate text-xs text-ink-300">{me.tenant.name}</div></div>
      {NAV.slice(0, 2).map((n) => <NavLink key={n.href} {...n} path={path} badge={n.href === "/alerts" ? pending.data : undefined} />)}
      <div className="mt-3 px-2 pb-1 text-xs font-medium text-ink-300">AI workspaces</div>
      {me.workspaces.map((w) => (
        <Link key={w} href={`/workspaces/${w}`} className={clsx("flex items-center gap-2.5 rounded-md px-2.5 py-2 text-ink-300 hover:bg-ink-800 hover:text-white", path === `/workspaces/${w}` && "bg-ink-800 text-white")}>
          <span className="h-2.5 w-2.5 rounded-full" style={{ background: WS_HUE[w] }} aria-hidden />{WS_LABEL[w]}
        </Link>
      ))}
      <Link href="/workspaces" className="rounded-md px-2.5 py-1.5 text-xs text-ink-300 hover:text-white">All workspaces</Link>
      <div className="mt-3 px-2 pb-1 text-xs font-medium text-ink-300">Platform</div>
      {NAV.slice(2).filter((n) => !n.perm || can(n.perm)).map((n) => <NavLink key={n.href} {...n} path={path} />)}
    </nav>
  );

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 bg-ink-900 lg:block">{nav}</aside>
      {open && <div className="fixed inset-0 z-30 lg:hidden"><div className="absolute inset-0 bg-ink-950/50" onClick={() => setOpen(false)} /><aside className="relative h-full w-64 bg-ink-900">{nav}</aside></div>}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex items-center gap-3 border-b border-paper-line bg-white/95 px-4 py-2.5 backdrop-blur-none">
          <button className="rounded p-1.5 hover:bg-paper lg:hidden" onClick={() => setOpen(true)} aria-label="Open navigation"><Menu className="h-5 w-5" /></button>
          <form className="relative max-w-md flex-1" role="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) router.push(`/documents?q=${encodeURIComponent(q.trim())}`); }}>
            <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" aria-hidden />
            <input value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search documents" placeholder="Search documents and sources" className="w-full rounded-md border border-paper-line bg-paper py-2 pl-9 pr-3 text-sm" />
          </form>
          <div className="ml-auto flex items-center gap-1">
            <Link href="/alerts" className="relative rounded p-2 hover:bg-paper" aria-label={`Business action center: ${pending.data ?? 0} approvals waiting`}>
              <Bell className="h-5 w-5" />{!!pending.data && <span className="absolute right-1 top-1 rounded-full bg-accent px-1 text-[10px] font-semibold text-white">{pending.data}</span>}
            </Link>
            <a href="https://github.com/" onClick={(e) => { e.preventDefault(); router.push("/integrations"); }} className="rounded p-2 hover:bg-paper" aria-label="Help"><HelpCircle className="h-5 w-5" /></a>
            <div className="relative">
              <button onClick={() => setMenu(!menu)} aria-expanded={menu} className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-paper">
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-accent text-xs font-semibold text-white">{me.user.full_name.slice(0, 1).toUpperCase()}</span>
                <span className="hidden text-left leading-tight sm:block"><span className="block text-sm">{me.user.full_name}</span><span className="block text-xs text-text-muted">{me.role.replace("_", " ")}</span></span><ChevronDown className="h-4 w-4" />
              </button>
              {menu && (
                <div className="absolute right-0 mt-1 w-64 rounded-md border border-paper-line bg-white p-1 shadow-lg">
                  <div className="px-3 py-2 text-xs text-text-muted">{me.user.email}</div>
                  {me.tenants.length > 1 && me.tenants.map((t) => <button key={t.id} onClick={() => switchTenant(t.id)} className={clsx("block w-full rounded px-3 py-1.5 text-left text-sm hover:bg-paper", t.id === me.tenant.id && "font-semibold")}>{t.name}</button>)}
                  <button onClick={logout} className="flex w-full items-center gap-2 rounded px-3 py-2 text-left text-sm hover:bg-paper"><LogOut className="h-4 w-4" />Sign out</button>
                </div>
              )}
            </div>
          </div>
        </header>
        {!online && <div role="alert" className="flex items-center gap-2 bg-amber-100 px-4 py-2 text-sm text-amber-900"><WifiOff className="h-4 w-4" />You're offline. Changes can't be saved until the connection returns.</div>}
        {me.tenant.is_demo && <div className="bg-accent-soft px-4 py-1.5 text-xs text-accent-dark">Demo organisation — all data is synthetic.</div>}
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">{children}</main>
      </div>
    </div>
  );
}

function NavLink({ href, label, icon: Icon, path, badge }: { href: string; label: string; icon: any; path: string; badge?: number }) {
  const active = path === href || path.startsWith(href + "/");
  return (
    <Link href={href} aria-current={active ? "page" : undefined} className={clsx("flex items-center gap-2.5 rounded-md px-2.5 py-2 text-ink-300 hover:bg-ink-800 hover:text-white", active && "bg-ink-800 text-white")}>
      <Icon className="h-4 w-4" aria-hidden /><span className="flex-1">{label}</span>{!!badge && <span className="rounded-full bg-accent px-1.5 text-xs font-semibold text-white">{badge}</span>}
    </Link>
  );
}

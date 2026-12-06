"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { createContext, useContext, useEffect } from "react";
import { ApiError, get, post, tokens } from "./api";

export type Me = {
  user: { id: string; email: string; full_name: string };
  tenant: { id: string; name: string; is_demo: boolean; plan: string };
  role: string; permissions: string[]; workspaces: string[];
  tenants: { id: string; name: string; role: string }[];
};

const Ctx = createContext<{ me: Me; can: (p: string) => boolean; logout: () => Promise<void> } | null>(null);
export const useMe = () => { const c = useContext(Ctx); if (!c) throw new Error("useMe outside AuthGate"); return c; };

export function AuthGate({ children, fallback }: { children: React.ReactNode; fallback: React.ReactNode }) {
  const router = useRouter();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["me"], queryFn: async () => (await get<Me>("/auth/me")).data, retry: false, enabled: typeof window !== "undefined" && !!tokens.access });
  const unauth = typeof window !== "undefined" && (!tokens.access || (q.error instanceof ApiError && q.error.status === 401));
  useEffect(() => { if (unauth) router.replace("/login"); }, [unauth, router]);
  if (q.isLoading || unauth || !q.data) {
    if (q.error && !unauth) return <div className="p-8 text-text-muted">{(q.error as Error).message}</div>;
    return <>{fallback}</>;
  }
  const me = q.data;
  const can = (p: string) => me.permissions.includes("*") || me.permissions.includes(p);
  const logout = async () => {
    try { if (tokens.refresh) await post("/auth/logout", { refresh_token: tokens.refresh }); } catch { /* ignore */ }
    tokens.clear(); qc.clear(); router.replace("/login");
  };
  return <Ctx.Provider value={{ me, can, logout }}>{children}</Ctx.Provider>;
}

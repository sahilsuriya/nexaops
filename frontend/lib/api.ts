export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const BASE = `${API_URL}/api/v1`;

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public fields: { field: string; message: string }[] = []) {
    super(message);
  }
}

const store = {
  get: (k: string) => (typeof window === "undefined" ? null : window.localStorage.getItem(k)),
  set: (k: string, v: string) => window.localStorage.setItem(k, v),
  del: (k: string) => window.localStorage.removeItem(k),
};

export const tokens = {
  save(t: { access_token: string; refresh_token: string }) { store.set("nx_access", t.access_token); store.set("nx_refresh", t.refresh_token); },
  clear() { store.del("nx_access"); store.del("nx_refresh"); },
  get access() { return store.get("nx_access"); },
  get refresh() { return store.get("nx_refresh"); },
};

let refreshing: Promise<boolean> | null = null;
async function refreshTokens(): Promise<boolean> {
  if (!tokens.refresh) return false;
  refreshing ??= fetch(`${BASE}/auth/refresh`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ refresh_token: tokens.refresh }) })
    .then(async (r) => { if (!r.ok) return false; tokens.save((await r.json()).data); return true; })
    .catch(() => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

export type Resp<T = any> = { data: T; meta: Record<string, any> };

export async function api<T = any>(path: string, opts: { method?: string; body?: any; form?: FormData; headers?: Record<string, string>; auth?: boolean } = {}, retry = true): Promise<Resp<T>> {
  const headers: Record<string, string> = { ...(opts.headers || {}) };
  if (opts.auth !== false && tokens.access) headers.authorization = `Bearer ${tokens.access}`;
  if (opts.body !== undefined) headers["content-type"] = "application/json";
  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { method: opts.method || "GET", headers, body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined) });
  } catch {
    throw new ApiError(0, "network", "Cannot reach the server. Check your connection and that the API is running.");
  }
  if (res.status === 401 && retry && opts.auth !== false && (await refreshTokens())) return api<T>(path, opts, false);
  if (res.status === 204) return { data: null as T, meta: {} };
  const json = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = json.error || {};
    if (res.status === 401 && opts.auth !== false) tokens.clear();
    throw new ApiError(res.status, e.code || "error", e.message || `Request failed (${res.status})`, e.details?.fields || []);
  }
  return json;
}

export const get = <T = any>(p: string) => api<T>(p);
export const post = <T = any>(p: string, body: any = {}, headers?: Record<string, string>) => api<T>(p, { method: "POST", body, headers });
export const put = <T = any>(p: string, body: any = {}) => api<T>(p, { method: "PUT", body });
export const patch = <T = any>(p: string, body: any = {}) => api<T>(p, { method: "PATCH", body });
export const del = (p: string) => api(p, { method: "DELETE" });

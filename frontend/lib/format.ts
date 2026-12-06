export const WS_LABEL: Record<string, string> = { wholesale: "Wholesale", construction: "Construction", legal: "Legal", agriculture: "Agriculture", insurance: "Insurance", government: "Government", manufacturing: "Manufacturing" };
export const WS_HUE: Record<string, string> = { wholesale: "#0d7c86", construction: "#b7791f", legal: "#4c51bf", agriculture: "#2f855a", insurance: "#c05621", government: "#2b6cb0", manufacturing: "#6b46c1" };
export const inr = (v: any) => (v === null || v === undefined || v === "" ? "—" : new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 }).format(Number(v)));
export const num = (v: any) => (v === null || v === undefined ? "—" : new Intl.NumberFormat("en-IN").format(Number(v)));
export const when = (s?: string) => (s ? new Date(s).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "—");
export const day = (s?: string) => (s ? new Date(s).toLocaleDateString(undefined, { dateStyle: "medium" }) : "—");
export const title = (s: string) => s.replace(/[_-]/g, " ").replace(/^\w/, (c) => c.toUpperCase());

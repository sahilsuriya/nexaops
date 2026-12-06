"use client";
import Shell from "@/components/Shell";
import { Skeleton } from "@/components/ui";
import { AuthGate } from "@/lib/auth";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  return (
    <AuthGate fallback={<div className="p-10"><Skeleton className="mb-4 h-8 w-64" /><Skeleton className="h-40 w-full" /></div>}>
      <Shell>{children}</Shell>
    </AuthGate>
  );
}

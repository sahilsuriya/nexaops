import "./globals.css";
import type { Metadata } from "next";
import Providers from "@/components/Providers";

export const metadata: Metadata = { title: "NexaOps AI", description: "Seven focused AI workspaces for operations teams" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="font-sans antialiased"><Providers>{children}</Providers></body>
    </html>
  );
}

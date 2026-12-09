import type { Metadata } from "next";
import Link from "next/link";
import { JetBrains_Mono } from "next/font/google";
import { ModeBadge } from "@/components/ModeBadge";
import "./globals.css";

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-jetbrains-mono",
});

export const metadata: Metadata = {
  title: "NegSpace — Whole-System Negative-Space Bug & Executable Proof Engine",
  description:
    "4M-context negative-space defect discovery, SubQ Snap 1.3 triage, and air-gapped RED->GREEN executable proofs.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className={`${jetbrainsMono.variable} min-h-screen bg-[#090B10] text-slate-100 antialiased`}>
        <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#090B10]/90 backdrop-blur">
          <div className="mx-auto flex max-w-[1600px] items-center justify-between px-4 py-3">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-2.5">
                <span className="inline-block h-2.5 w-2.5 rounded-full bg-cyan-400 shadow-[0_0_12px_#22D3EE]" />
                <span className="font-mono-code text-sm font-bold tracking-wider text-white">
                  NEGSPACE
                </span>
                <span className="rounded border border-cyan-500/30 bg-cyan-500/10 px-1.5 py-0.5 font-mono-code text-[10px] text-cyan-300">
                  4M CONTEXT
                </span>
              </Link>
              <nav className="flex items-center gap-1 text-xs font-medium">
                <Link
                  href="/"
                  className="rounded-md px-3 py-1.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
                >
                  Evidence Graph
                </Link>
                <Link
                  href="/bench"
                  className="rounded-md px-3 py-1.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
                >
                  NegSpaceBench
                </Link>
                <Link
                  href="/audit"
                  className="rounded-md px-3 py-1.5 text-slate-300 transition hover:bg-slate-800/70 hover:text-white"
                >
                  Live Audit
                </Link>
              </nav>
            </div>
            <div className="flex items-center gap-3">
              <ModeBadge />
              <span className="font-mono-code hidden text-[11px] text-slate-400 sm:inline">
                subq-savant-1.4 · subq-snap-1.3 · air-gapped PoC
              </span>
            </div>
          </div>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}

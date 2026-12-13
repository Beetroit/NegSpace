"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BarChart3, Moon, Network, Sun, Terminal } from "lucide-react";

import { NgLogo } from "@/components/NgLogo";
import { useTheme } from "@/components/ThemeProvider";

const NAV_ITEMS = [
  { href: "/", label: "Explorer", shortLabel: "Explorer", icon: Network },
  { href: "/bench", label: "Benchmarks", shortLabel: "Bench", icon: BarChart3 },
  { href: "/audit", label: "Audit", shortLabel: "Audit", icon: Terminal },
] as const;

export function TopNav() {
  const pathname = usePathname();
  const { theme, toggleTheme } = useTheme();

  return (
    <header className="sticky top-0 z-50 h-12 w-full border-b border-[var(--border-hairline)] bg-[var(--bg-surface)]">
      <div className="flex h-full w-full items-center justify-between gap-2 px-3 sm:px-5">
        <div className="flex h-full min-w-0 items-center gap-3 sm:gap-6">
          <Link href="/" className="shrink-0 text-[var(--ink-primary)]" aria-label="NegSpace">
            <NgLogo size={26} showWordmark />
          </Link>

          <nav aria-label="Primary" className="flex h-full items-center gap-0.5 sm:gap-2">
            {NAV_ITEMS.map(({ href, label, shortLabel, icon: Icon }) => {
              const active = href === "/" ? pathname === "/" : pathname?.startsWith(href);
              return (
                <Link
                  key={href}
                  href={href}
                  className={`relative inline-flex h-full items-center gap-1.5 px-2 text-xs font-medium transition-colors duration-150 sm:px-2.5 sm:text-[13px] ${
                    active
                      ? "text-[var(--ink-primary)]"
                      : "text-[var(--ink-tertiary)] hover:text-[var(--ink-primary)]"
                  }`}
                >
                  <Icon
                    className={`h-3.5 w-3.5 shrink-0 ${
                      active ? "text-[var(--accent)]" : "text-[var(--ink-tertiary)]"
                    }`}
                  />
                  <span className="sm:hidden">{shortLabel}</span>
                  <span className="hidden sm:inline">{label}</span>
                  {active ? (
                    <span
                      aria-hidden="true"
                      className="absolute inset-x-1 bottom-0 h-[2px] bg-[var(--accent)]"
                    />
                  ) : null}
                </Link>
              );
            })}
          </nav>
        </div>

        <button
          type="button"
          onClick={toggleTheme}
          aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}
          title={theme === "dark" ? "Light mode" : "Dark mode"}
          className="inline-flex shrink-0 items-center gap-1.5 rounded-md border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-1.5 text-xs font-medium text-[var(--ink-secondary)] transition-colors duration-150 hover:border-[var(--border-strong)] hover:text-[var(--ink-primary)] sm:px-2.5 sm:py-1.5"
        >
          {theme === "dark" ? (
            <>
              <Sun className="h-3.5 w-3.5 text-amber-400" />
              <span className="hidden sm:inline">Light</span>
            </>
          ) : (
            <>
              <Moon className="h-3.5 w-3.5 text-[var(--accent)]" />
              <span className="hidden sm:inline">Dark</span>
            </>
          )}
        </button>
      </div>
    </header>
  );
}

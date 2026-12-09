"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Bot, Menu } from "lucide-react";
import { ThemeToggle } from "@/components/theme-toggle";
import { Badge } from "@/components/ui/badge";
import { useCurrentUser } from "@/hooks/use-repositories";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/", label: "Overview" },
  { href: "/dashboard", label: "Dashboard" },
  { href: "/repositories", label: "Repositories" },
  { href: "/evaluation", label: "Evaluation" },
  { href: "/settings", label: "Settings" },
];

export function SiteHeader() {
  const pathname = usePathname();
  const userQuery = useCurrentUser();

  return (
    <header className="sticky top-0 z-40 border-b border-[var(--border-subtle)] bg-[var(--bg-canvas)]/90 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
        <div className="flex items-center gap-6">
          <Link
            href="/"
            className="inline-flex items-center gap-2 font-semibold tracking-tight text-[var(--text-primary)]"
          >
            <span className="inline-flex h-7 w-7 items-center justify-center rounded-md bg-[var(--color-accent)] text-white">
              <Bot className="h-4 w-4" aria-hidden="true" />
            </span>
            <span>DevPilot</span>
          </Link>

          <nav aria-label="Primary" className="hidden md:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "rounded-md px-3 py-1.5 text-sm font-medium transition-colors min-h-9 inline-flex items-center",
                    active
                      ? "bg-[var(--bg-elevated)] text-[var(--text-primary)] underline decoration-[var(--color-accent)] decoration-2 underline-offset-4"
                      : "text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-elevated)]/60",
                  )}
                >
                  {item.label}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          {userQuery.data && (
            <Badge
              variant={userQuery.data.auth_mode === "github" ? "success" : "warning"}
              className="hidden sm:inline-flex"
            >
              @{userQuery.data.github_login}
            </Badge>
          )}
          <ThemeToggle />

          <Link
            href="/dashboard"
            className="hidden sm:inline-flex items-center justify-center rounded-lg bg-[var(--color-accent)] px-3.5 py-1.5 text-xs font-medium text-white hover:opacity-90 min-h-9"
          >
            Open Dashboard
          </Link>

          <div className="md:hidden">
            <button
              type="button"
              popoverTarget="mobile-site-menu"
              popoverTargetAction="toggle"
              aria-controls="mobile-site-menu"
              className="inline-flex min-h-9 min-w-9 items-center justify-center rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] text-[var(--text-primary)]"
              aria-label="Menu"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <ul
              id="mobile-site-menu"
              popover="auto"
              className="m-0 mt-2 mr-4 ml-auto w-60 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-2 shadow-xl"
            >
              {NAV_ITEMS.map((item) => {
                const active =
                  item.href === "/" ? pathname === "/" : pathname?.startsWith(item.href);
                return (
                  <li key={item.href}>
                    <Link
                      href={item.href}
                      aria-current={active ? "page" : undefined}
                      className={cn(
                        "flex min-h-10 items-center rounded-lg px-3 text-sm font-medium",
                        active
                          ? "bg-[var(--bg-elevated)] text-[var(--text-primary)]"
                          : "text-[var(--text-secondary)] hover:bg-[var(--bg-elevated)]",
                      )}
                    >
                      {item.label}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        </div>
      </div>
    </header>
  );
}

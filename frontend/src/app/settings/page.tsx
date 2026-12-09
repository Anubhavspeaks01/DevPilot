"use client";

import * as React from "react";
import { Palette, Settings2, Shield, UserCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useHealthStatus } from "@/hooks/use-platform";
import { useCurrentUser } from "@/hooks/use-repositories";
import type { ColorSchemePreference } from "@/components/theme-toggle";

export default function SettingsPage() {
  const health = useHealthStatus();
  const userQuery = useCurrentUser();
  const [themePref, setThemePref] = React.useState<ColorSchemePreference>("dark");

  React.useEffect(() => {
    try {
      const saved = window.localStorage.getItem("color-scheme");
      if (saved === "dark" || saved === "light" || saved === "light dark") {
        setThemePref(saved);
      }
    } catch {
      // Ignore storage errors.
    }
  }, []);

  const updateThemePreference = (next: ColorSchemePreference) => {
    setThemePref(next);
    const meta = document.querySelector<HTMLMetaElement>('meta[name="color-scheme"]');
    if (meta) meta.content = next;
    try {
      if (next === "light dark") {
        window.localStorage.setItem("color-scheme", "light dark");
      } else {
        window.localStorage.setItem("color-scheme", next);
      }
    } catch {
      // Ignore storage errors.
    }
  };

  return (
    <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <div>
        <h1 id="main-content" tabIndex={-1} className="text-2xl font-semibold tracking-tight">
          Platform Settings
        </h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Manage appearance, GitHub connection state, LLM provider readiness, and execution limits.
        </p>
      </div>

      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <UserCheck className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
              <CardTitle>GitHub Account</CardTitle>
            </div>
            <CardDescription>
              Access tokens are encrypted at rest and never returned to browser clients.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            {userQuery.data ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-secondary)]">Signed in as</span>
                  <span className="font-mono font-medium">@{userQuery.data.github_login}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-[var(--text-secondary)]">Session mode</span>
                  <Badge variant={userQuery.data.auth_mode === "github" ? "success" : "warning"}>
                    {userQuery.data.auth_mode === "github" ? "GitHub OAuth" : "Local Demo"}
                  </Badge>
                </div>
              </>
            ) : (
              <p className="text-xs text-[var(--text-secondary)]">
                Not signed in. Visit the Repositories page to connect GitHub or enter Local Demo
                Mode.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Settings2 className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
              <CardTitle>Integrations &amp; LLM Configuration</CardTitle>
            </div>
            <CardDescription>Environment capability status reported by the backend.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">GitHub OAuth</span>
              <Badge variant={health.data?.github_configured ? "success" : "warning"}>
                {health.data?.github_configured ? "Configured" : "Not configured"}
              </Badge>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-[var(--text-secondary)]">LLM API Key</span>
              <Badge variant={health.data?.llm_configured ? "success" : "warning"}>
                {health.data?.llm_configured ? "Configured" : "Not configured"}
              </Badge>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Palette className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
              <CardTitle>Theme Preference</CardTitle>
            </div>
            <CardDescription>Choose explicit dark, light, or follow your OS theme.</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap gap-2" role="group" aria-label="Color theme">
              {(
                [
                  { value: "dark", label: "Dark (Default)" },
                  { value: "light", label: "Light" },
                  { value: "light dark", label: "System" },
                ] as const
              ).map((option) => (
                <Button
                  key={option.value}
                  variant={themePref === option.value ? "primary" : "secondary"}
                  size="sm"
                  aria-pressed={themePref === option.value}
                  onClick={() => updateThemePreference(option.value)}
                >
                  {option.label}
                </Button>
              ))}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Shield className="h-4 w-4 text-[var(--color-success)]" aria-hidden="true" />
              <CardTitle>Execution Guardrails</CardTitle>
            </div>
            <CardDescription>Default isolation policy for sandboxed test execution.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs text-[var(--text-secondary)]">
            <div className="flex justify-between">
              <span>Network access</span>
              <span className="font-mono text-[var(--text-primary)]">disabled (--network=none)</span>
            </div>
            <div className="flex justify-between">
              <span>Max self-repair attempts</span>
              <span className="font-mono text-[var(--text-primary)]">3</span>
            </div>
            <div className="flex justify-between">
              <span>Auto-merge PRs</span>
              <span className="font-mono text-[var(--text-primary)]">never (human approval)</span>
            </div>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

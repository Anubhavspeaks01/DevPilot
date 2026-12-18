"use client";

import Link from "next/link";
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  FolderGit2,
  GitBranch,
  PlayCircle,
  Server,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDashboardSummary, useHealthStatus, useReadinessStatus } from "@/hooks/use-platform";

function StatusBadge({ status }: { status: string }) {
  if (status === "completed" || status === "ok" || status === "ready") {
    return <Badge variant="success">{status}</Badge>;
  }
  if (status === "failed" || status === "unavailable") {
    return <Badge variant="danger">{status}</Badge>;
  }
  if (status === "degraded" || status === "pending") {
    return <Badge variant="warning">{status}</Badge>;
  }
  return <Badge variant="accent">{status}</Badge>;
}

export default function DashboardPage() {
  const health = useHealthStatus();
  const readiness = useReadinessStatus();
  const summary = useDashboardSummary();

  const stats = [
    {
      label: "Connected Repositories",
      value: summary.data?.total_repositories ?? 0,
      icon: FolderGit2,
    },
    {
      label: "Total Tasks",
      value: summary.data?.total_tasks ?? 0,
      icon: Activity,
    },
    {
      label: "Running Tasks",
      value: summary.data?.running_tasks ?? 0,
      icon: PlayCircle,
    },
    {
      label: "Completed Tasks",
      value: summary.data?.completed_tasks ?? 0,
      icon: CheckCircle2,
    },
    {
      label: "Failed Tasks",
      value: summary.data?.failed_tasks ?? 0,
      icon: AlertCircle,
    },
  ];

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 id="main-content" tabIndex={-1} className="text-2xl font-semibold tracking-tight">
            Engineering Dashboard
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Live platform telemetry, connected repositories, and autonomous issue execution state.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Link
            href="/repositories"
            className="inline-flex min-h-9 items-center gap-2 rounded-lg bg-[var(--color-accent)] px-4 text-sm font-medium text-white hover:opacity-90"
          >
            <GitBranch className="h-4 w-4" aria-hidden="true" />
            Connect Repository
          </Link>
        </div>
      </div>

      {/* Platform Health Strip */}
      <Card className="mt-6">
        <CardHeader className="pb-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
              <CardTitle className="text-sm">Backend &amp; Infrastructure Status</CardTitle>
            </div>
            {health.isLoading ? (
              <Badge variant="neutral">Checking backend…</Badge>
            ) : health.isError ? (
              <Badge variant="danger">Backend unreachable</Badge>
            ) : (
              <Badge variant="success">API Online (v{health.data?.version})</Badge>
            )}
          </div>
        </CardHeader>
        <CardContent>
          {health.isError ? (
            <p className="text-xs text-[var(--color-danger)]">
              Could not reach FastAPI backend at{" "}
              <code className="font-mono">
                {process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}
              </code>
              . Start the backend server or run <code className="font-mono">docker-compose up</code>.
            </p>
          ) : (
            <div className="grid gap-3 pt-1 sm:grid-cols-2 lg:grid-cols-4">
              <div className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">Database</span>
                <StatusBadge status={readiness.data?.database.status ?? "checking"} />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">Redis Queue</span>
                <StatusBadge status={readiness.data?.redis.status ?? "checking"} />
              </div>
              <div className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">GitHub OAuth</span>
                <Badge variant={health.data?.github_configured ? "success" : "warning"}>
                  {health.data?.github_configured ? "configured" : "setup required"}
                </Badge>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2 text-xs">
                <span className="text-[var(--text-secondary)]">LLM Provider</span>
                <Badge variant={health.data?.llm_configured ? "success" : "warning"}>
                  {health.data?.llm_configured ? "configured" : "setup required"}
                </Badge>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Task & Repo KPIs */}
      <section aria-label="Task statistics" className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <Card key={stat.label}>
              <CardHeader className="pb-1">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[var(--text-secondary)]">
                    {stat.label}
                  </span>
                  <Icon className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-semibold">
                  {summary.isLoading ? "—" : stat.value}
                </div>
              </CardContent>
            </Card>
          );
        })}
      </section>

      {/* Main Content Grid */}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Connected Repositories</CardTitle>
            <CardDescription>Repositories authorized for autonomous issue resolution.</CardDescription>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? (
              <p className="text-sm text-[var(--text-muted)]">Loading repositories…</p>
            ) : summary.isError ? (
              <p className="text-sm text-[var(--color-danger)]">
                Failed to load repositories from backend.
              </p>
            ) : (summary.data?.repositories.length ?? 0) === 0 ? (
              <div className="rounded-lg border border-dashed border-[var(--border-strong)] p-6 text-center">
                <FolderGit2
                  className="mx-auto h-7 w-7 text-[var(--text-muted)]"
                  aria-hidden="true"
                />
                <p className="mt-2 text-sm font-medium">No repositories connected yet</p>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Connect a GitHub repository from the Repositories page to browse open issues and
                  start a run.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {summary.data?.repositories.map((repo) => (
                  <li key={repo.id} className="flex items-center justify-between py-3 text-sm">
                    <div>
                      <div className="font-medium">{repo.full_name}</div>
                      <div className="font-mono text-xs text-[var(--text-muted)]">
                        branch: {repo.default_branch}
                      </div>
                    </div>
                    <Badge variant="neutral">Connected</Badge>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent Autonomous Tasks</CardTitle>
            <CardDescription>Issue-to-PR pipeline runs recorded in the database.</CardDescription>
          </CardHeader>
          <CardContent>
            {summary.isLoading ? (
              <p className="text-sm text-[var(--text-muted)]">Loading tasks…</p>
            ) : summary.isError ? (
              <p className="text-sm text-[var(--color-danger)]">
                Failed to load tasks from backend.
              </p>
            ) : (summary.data?.recent_tasks.length ?? 0) === 0 ? (
              <div className="rounded-lg border border-dashed border-[var(--border-strong)] p-6 text-center">
                <Clock className="mx-auto h-7 w-7 text-[var(--text-muted)]" aria-hidden="true" />
                <p className="mt-2 text-sm font-medium">No tasks executed yet</p>
                <p className="mt-1 text-xs text-[var(--text-secondary)]">
                  Select a GitHub issue to launch Repository Analysis, Planning, Coding, Sandbox
                  Testing, and PR creation.
                </p>
              </div>
            ) : (
              <ul className="divide-y divide-[var(--border-subtle)]">
                {summary.data?.recent_tasks.map((task) => (
                  <li key={task.id} className="py-3 text-sm">
                    <Link
                      href={`/tasks/${task.id}`}
                      className="flex items-center justify-between gap-3 rounded-md hover:opacity-85"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium">
                          #{task.issue_number} {task.issue_title}
                        </div>
                        <div className="font-mono text-xs text-[var(--text-muted)]">
                          {task.repository_name}
                        </div>
                      </div>
                      <StatusBadge status={task.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </main>
  );
}

"use client";

import * as React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileCode2,
  GitPullRequest,
  Loader2,
  StopCircle,
  Terminal,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useCancelTask, useTaskDetail, useTaskEvents, useTaskTests } from "@/hooks/use-repositories";

const TIMELINE_STEPS = [
  { key: "cloning", label: "Cloning repository", node: "cloning" },
  { key: "analyzing", label: "Analyzing codebase", node: "repository_analyzer" },
  { key: "planning", label: "Planning implementation", node: "planner" },
  { key: "coding", label: "Generating code", node: "coder" },
  { key: "testing", label: "Running tests", node: "tester" },
  { key: "reviewing", label: "Reviewing changes", node: "reviewer" },
  { key: "creating_pr", label: "Creating pull request", node: "github_pr" },
];

function formatElapsed(createdAt: string, updatedAt: string, isTerminal: boolean): string {
  const start = new Date(createdAt).getTime();
  const end = isTerminal ? new Date(updatedAt).getTime() : Date.now();
  const seconds = Math.max(0, Math.floor((end - start) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const mins = Math.floor(seconds / 60);
  const rem = seconds % 60;
  return `${mins}m ${rem}s`;
}

export default function TaskExecutionPage() {
  const params = useParams<{ id: string }>();
  const taskId = params?.id ?? "";
  const taskQuery = useTaskDetail(taskId);
  const testsQuery = useTaskTests(taskId);
  const cancelMutation = useCancelTask(taskId);

  const task = taskQuery.data;
  const isTerminal =
    task?.status === "completed" || task?.status === "failed" || task?.status === "cancelled";
  const sse = useTaskEvents(taskId, Boolean(task && !isTerminal));

  const runsByNode = React.useMemo(() => {
    const map = new Map<string, string>();
    for (const run of task?.agent_runs ?? []) {
      map.set(run.node_name, run.status);
    }
    return map;
  }, [task?.agent_runs]);

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
            <Link href="/dashboard" className="hover:underline">
              Dashboard
            </Link>
            <span>/</span>
            <span className="font-mono">{taskId}</span>
          </div>
          <h1 id="main-content" tabIndex={-1} className="mt-1 text-2xl font-semibold tracking-tight">
            {task ? `#${task.issue_number} ${task.issue_title}` : "Task Execution"}
          </h1>
          {task && (
            <p className="mt-1 font-mono text-xs text-[var(--text-secondary)]">
              {task.repository_name} • Elapsed:{" "}
              {formatElapsed(task.created_at, task.updated_at, isTerminal)}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {sse.connected && (
            <Badge variant="success">Live SSE</Badge>
          )}
          {task && (
            <Badge
              variant={
                task.status === "completed"
                  ? "success"
                  : task.status === "failed"
                    ? "danger"
                    : task.status === "cancelled" || task.status === "pending"
                      ? "warning"
                      : "accent"
              }
            >
              {task.status}
            </Badge>
          )}
          <Link
            href={`/tasks/${taskId}/changes`}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[var(--border-strong)] px-3 text-xs font-medium hover:bg-[var(--bg-elevated)]"
          >
            <FileCode2 className="h-3.5 w-3.5" aria-hidden="true" />
            Code Changes
          </Link>
          <Link
            href={`/tasks/${taskId}/pull-request`}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-[var(--border-strong)] px-3 text-xs font-medium hover:bg-[var(--bg-elevated)]"
          >
            <GitPullRequest className="h-3.5 w-3.5" aria-hidden="true" />
            Pull Request
          </Link>
          {task && !isTerminal && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => cancelMutation.mutate()}
              disabled={cancelMutation.isPending || task.cancel_requested}
            >
              <StopCircle className="h-3.5 w-3.5" aria-hidden="true" />
              {task.cancel_requested ? "Cancelling…" : "Cancel Task"}
            </Button>
          )}
        </div>
      </div>

      {taskQuery.isLoading ? (
        <p className="mt-6 text-sm text-[var(--text-muted)]">Loading task execution details…</p>
      ) : taskQuery.isError ? (
        <Card className="mt-6">
          <CardContent className="p-6 text-sm text-[var(--color-danger)]">
            {taskQuery.error instanceof Error
              ? taskQuery.error.message
              : "Could not load task details."}
          </CardContent>
        </Card>
      ) : (
        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Left: 7-Stage Pipeline Timeline */}
          <div className="space-y-6 lg:col-span-5">
            <Card>
              <CardHeader>
                <CardTitle>Execution Timeline</CardTitle>
                <CardDescription>Autonomous workflow progression across LangGraph nodes.</CardDescription>
              </CardHeader>
              <CardContent>
                <ol className="space-y-3">
                  {TIMELINE_STEPS.map((step, index) => {
                    const nodeStatus = runsByNode.get(step.node);
                    const isCurrent = task?.status === step.key;
                    const isDone = nodeStatus === "completed" || task?.status === "completed";
                    const isFailed = nodeStatus === "failed";

                    return (
                      <li
                        key={step.key}
                        className="flex items-center justify-between rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] px-3 py-2.5 text-sm"
                      >
                        <div className="flex items-center gap-2.5">
                          {isFailed ? (
                            <AlertCircle
                              className="h-4 w-4 text-[var(--color-danger)]"
                              aria-hidden="true"
                            />
                          ) : isDone ? (
                            <CheckCircle2
                              className="h-4 w-4 text-[var(--color-success)]"
                              aria-hidden="true"
                            />
                          ) : isCurrent || nodeStatus === "running" ? (
                            <Loader2
                              className="h-4 w-4 animate-spin text-[var(--color-accent)]"
                              aria-hidden="true"
                            />
                          ) : (
                            <Clock
                              className="h-4 w-4 text-[var(--text-muted)]"
                              aria-hidden="true"
                            />
                          )}
                          <span className="font-medium">
                            {index + 1}. {step.label}
                          </span>
                        </div>
                        <span className="font-mono text-xs text-[var(--text-muted)]">
                          {nodeStatus ?? (isCurrent ? "running" : "pending")}
                        </span>
                      </li>
                    );
                  })}
                </ol>

                {task?.error_message && (
                  <div
                    role="alert"
                    className="mt-4 rounded-lg border border-[var(--color-danger)]/40 bg-[var(--color-danger)]/10 p-3 text-xs text-[var(--color-danger)]"
                  >
                    <strong>Error:</strong> {task.error_message}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right: Agent Activity & Sandbox Test Logs */}
          <div className="space-y-6 lg:col-span-7">
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Terminal className="h-4 w-4 text-[var(--color-accent)]" aria-hidden="true" />
                  <CardTitle>Sandbox Test Results &amp; Logs</CardTitle>
                </div>
                <CardDescription>
                  Isolated Docker test runs captured across initial and repair attempts.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {(testsQuery.data?.length ?? 0) === 0 ? (
                  <p className="text-sm text-[var(--text-secondary)]">
                    No sandbox test results recorded yet.
                  </p>
                ) : (
                  testsQuery.data?.map((tr) => (
                    <div
                      key={tr.id}
                      className="space-y-2 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                        <span className="font-semibold">Attempt #{tr.attempt}</span>
                        <div className="flex gap-2">
                          <Badge variant={tr.failed === 0 ? "success" : "danger"}>
                            {tr.passed}/{tr.total_tests} passed
                          </Badge>
                          {tr.failed > 0 && <Badge variant="danger">{tr.failed} failed</Badge>}
                        </div>
                      </div>
                      <pre className="max-h-56 overflow-auto rounded-md bg-[var(--bg-canvas)] p-3 font-mono text-xs text-[var(--text-primary)]">
                        {tr.execution_logs || "No output captured."}
                      </pre>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Agent Activity Log</CardTitle>
                <CardDescription>Structured inputs and outputs from each workflow node.</CardDescription>
              </CardHeader>
              <CardContent>
                {(task?.agent_runs.length ?? 0) === 0 ? (
                  <p className="text-sm text-[var(--text-secondary)]">
                    Waiting for background worker to claim this task.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {task?.agent_runs.map((run) => (
                      <li
                        key={run.id}
                        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs"
                      >
                        <div className="flex items-center justify-between font-medium">
                          <span className="font-mono">{run.node_name}</span>
                          <Badge
                            variant={
                              run.status === "completed"
                                ? "success"
                                : run.status === "failed"
                                  ? "danger"
                                  : "accent"
                            }
                          >
                            {run.status}
                          </Badge>
                        </div>
                        {run.output_summary && (
                          <p className="mt-1.5 break-all font-mono text-[var(--text-secondary)]">
                            {run.output_summary}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </main>
  );
}

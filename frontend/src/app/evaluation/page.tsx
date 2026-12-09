"use client";

import { Activity, BarChart3, CheckCircle2, Coins, Clock, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useBenchmarkDataset, useEvaluationMetrics } from "@/hooks/use-platform";

function formatRate(val: number | null | undefined): string {
  if (val === null || val === undefined) return "—";
  return `${val}%`;
}

export default function EvaluationPage() {
  const metricsQuery = useEvaluationMetrics();
  const datasetQuery = useBenchmarkDataset();
  const m = metricsQuery.data;

  const kpis = [
    {
      label: "Issue Resolution Rate",
      value: formatRate(m?.issue_resolution_rate),
      detail: m ? `${m.resolved_tasks} / ${m.total_runs} runs` : "No runs yet",
      icon: CheckCircle2,
    },
    {
      label: "Test Pass Rate",
      value: formatRate(m?.test_pass_rate),
      detail: m ? `${m.passing_test_runs} / ${m.total_test_runs} test runs` : "No test runs",
      icon: Activity,
    },
    {
      label: "PR Creation Rate",
      value: formatRate(m?.pr_creation_success_rate),
      detail: m ? `${m.pr_created_count} PRs created` : "No PRs yet",
      icon: BarChart3,
    },
    {
      label: "Repair Success Rate",
      value: formatRate(m?.repair_success_rate),
      detail: m ? `${m.repair_succeeded_tasks} / ${m.repair_attempted_tasks} repaired` : "No repairs",
      icon: RefreshCw,
    },
    {
      label: "Avg Execution Time",
      value: m?.average_execution_seconds != null ? `${m.average_execution_seconds}s` : "—",
      detail: "Derived from completed/failed tasks",
      icon: Clock,
    },
    {
      label: "Est. Cost / Task",
      value:
        m?.estimated_cost_per_task_usd != null
          ? `$${m.estimated_cost_per_task_usd.toFixed(4)}`
          : "—",
      detail: m ? `${m.total_tokens.toLocaleString()} total tokens` : "0 tokens",
      icon: Coins,
    },
  ];

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 id="main-content" tabIndex={-1} className="text-2xl font-semibold tracking-tight">
            Evaluation &amp; Benchmarks
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Metrics derived strictly from actual task executions stored in the database.
          </p>
        </div>
        <Badge variant={m && m.total_runs > 0 ? "success" : "neutral"}>
          {m && m.total_runs > 0 ? `${m.total_runs} recorded runs` : "Awaiting first run"}
        </Badge>
      </div>

      <section aria-label="Evaluation metrics" className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {kpis.map((kpi) => {
          const Icon = kpi.icon;
          return (
            <Card key={kpi.label}>
              <CardHeader className="pb-1">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[var(--text-secondary)]">
                    {kpi.label}
                  </span>
                  <Icon className="h-4 w-4 text-[var(--text-muted)]" aria-hidden="true" />
                </div>
              </CardHeader>
              <CardContent>
                <div className="font-mono text-2xl font-semibold">
                  {metricsQuery.isLoading ? "—" : kpi.value}
                </div>
                <p className="mt-1 text-xs text-[var(--text-muted)]">{kpi.detail}</p>
              </CardContent>
            </Card>
          );
        })}
      </section>

      <Card className="mt-8">
        <CardHeader>
          <CardTitle>Sample Benchmark Issue Dataset</CardTitle>
          <CardDescription>
            Standardized GitHub issues for measuring DevPilot resolution accuracy and repair loops.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {datasetQuery.isLoading ? (
            <p className="text-sm text-[var(--text-muted)]">Loading benchmark dataset…</p>
          ) : datasetQuery.isError ? (
            <p className="text-sm text-[var(--color-danger)]">Failed to load benchmark dataset.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <caption className="visually-hidden">
                  Sample GitHub benchmark issues for DevPilot evaluation
                </caption>
                <thead>
                  <tr className="border-b border-[var(--border-subtle)] text-xs text-[var(--text-secondary)]">
                    <th scope="col" className="py-2 pr-4 font-medium">
                      ID
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Issue
                    </th>
                    <th scope="col" className="py-2 pr-4 font-medium">
                      Category
                    </th>
                    <th scope="col" className="py-2 font-medium">
                      Expected Files
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--border-subtle)]">
                  {datasetQuery.data?.map((item) => (
                    <tr key={item.id}>
                      <td className="py-3 pr-4 font-mono text-xs text-[var(--text-muted)]">
                        {item.id}
                      </td>
                      <td className="py-3 pr-4">
                        <div className="font-medium">
                          #{item.issue_number} {item.title}
                        </div>
                        <p className="mt-0.5 text-xs text-[var(--text-secondary)]">
                          {item.description}
                        </p>
                      </td>
                      <td className="py-3 pr-4">
                        <Badge variant="neutral">{item.category}</Badge>
                      </td>
                      <td className="py-3 font-mono text-xs text-[var(--text-secondary)]">
                        {item.expected_files.join(", ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  );
}

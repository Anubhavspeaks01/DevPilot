"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, ExternalLink, GitBranch, GitPullRequest, ShieldAlert } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useTaskPullRequest, useTaskTests } from "@/hooks/use-repositories";

export default function PullRequestDetailsPage() {
  const params = useParams<{ id: string }>();
  const taskId = params?.id ?? "";
  const prQuery = useTaskPullRequest(taskId);
  const testsQuery = useTaskTests(taskId);

  const pr = prQuery.data;
  const latestTest = testsQuery.data?.[testsQuery.data.length - 1];

  return (
    <main className="mx-auto max-w-5xl px-4 py-8 sm:px-6">
      <div>
        <Link
          href={`/tasks/${taskId}`}
          className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to Task Execution
        </Link>
        <h1 id="main-content" tabIndex={-1} className="mt-1 text-2xl font-semibold tracking-tight">
          Pull Request Details
        </h1>
      </div>

      {prQuery.isLoading ? (
        <p className="mt-6 text-sm text-[var(--text-muted)]">Loading Pull Request details…</p>
      ) : prQuery.isError || !pr ? (
        <Card className="mt-6">
          <CardContent className="p-8 text-center text-sm text-[var(--text-secondary)]">
            <GitPullRequest
              className="mx-auto mb-2 h-7 w-7 text-[var(--text-muted)]"
              aria-hidden="true"
            />
            Pull Request has not been created yet. Complete testing and code review first.
          </CardContent>
        </Card>
      ) : (
        <div className="mt-6 space-y-6">
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <CardTitle className="text-lg">
                    #{pr.pr_number} {pr.title}
                  </CardTitle>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-[var(--text-secondary)]">
                    <span className="inline-flex items-center gap-1 font-mono">
                      <GitBranch className="h-3.5 w-3.5" aria-hidden="true" />
                      {pr.branch_name}
                    </span>
                    <a
                      href={pr.pr_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 text-[var(--color-accent)] hover:underline"
                    >
                      View on GitHub
                      <ExternalLink className="h-3 w-3" aria-hidden="true" />
                    </a>
                  </div>
                </div>
                <Badge variant={pr.status === "open" ? "success" : "warning"}>{pr.status}</Badge>
              </div>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="rounded-lg border border-[var(--color-warning)]/40 bg-[var(--color-warning)]/10 p-3 text-xs">
                <div className="flex items-center gap-2 font-semibold text-[var(--color-warning)]">
                  <ShieldAlert className="h-4 w-4" aria-hidden="true" />
                  Human Review Required Before Merge
                </div>
                <p className="mt-1 text-[var(--text-secondary)]">
                  DevPilot never automatically merges Pull Requests. Review the diff and test
                  report before approving on GitHub.
                </p>
              </div>

              <div>
                <h2 className="text-sm font-semibold">AI Code Review Summary</h2>
                <div className="mt-2 flex items-center gap-2 text-xs">
                  <CheckCircle2
                    className={`h-4 w-4 ${
                      pr.review_approved
                        ? "text-[var(--color-success)]"
                        : "text-[var(--color-danger)]"
                    }`}
                    aria-hidden="true"
                  />
                  <span>
                    AI Review Status:{" "}
                    <strong>{pr.review_approved ? "Approved for Human Review" : "Changes Requested"}</strong>
                  </span>
                </div>
                <p className="mt-2 whitespace-pre-wrap rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs leading-relaxed text-[var(--text-secondary)]">
                  {pr.review_summary || "No review summary provided."}
                </p>
              </div>

              {latestTest && (
                <div>
                  <h2 className="text-sm font-semibold">Latest Sandbox Test Report</h2>
                  <div className="mt-2 flex flex-wrap gap-2 text-xs">
                    <Badge variant={latestTest.failed === 0 ? "success" : "danger"}>
                      {latestTest.passed}/{latestTest.total_tests} passed
                    </Badge>
                    <Badge variant="neutral">Attempt #{latestTest.attempt}</Badge>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </main>
  );
}

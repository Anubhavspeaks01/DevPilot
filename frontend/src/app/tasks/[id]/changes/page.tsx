"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, FileDiff } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useTaskChanges } from "@/hooks/use-repositories";

function DiffLines({ diff }: { diff: string }) {
  const lines = diff.split("\n");
  return (
    <pre className="overflow-x-auto rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-canvas)] p-3 font-mono text-xs leading-relaxed">
      {lines.map((line, idx) => {
        let cls = "text-[var(--text-secondary)]";
        if (line.startsWith("+") && !line.startsWith("+++")) {
          cls = "bg-[var(--color-success)]/15 text-[var(--color-success)]";
        } else if (line.startsWith("-") && !line.startsWith("---")) {
          cls = "bg-[var(--color-danger)]/15 text-[var(--color-danger)]";
        } else if (line.startsWith("@@")) {
          cls = "text-[var(--color-accent)]";
        }
        return (
          <div key={idx} className={`px-1 ${cls}`}>
            {line || " "}
          </div>
        );
      })}
    </pre>
  );
}

export default function CodeChangesPage() {
  const params = useParams<{ id: string }>();
  const taskId = params?.id ?? "";
  const changesQuery = useTaskChanges(taskId);

  const changes = changesQuery.data ?? [];
  const counts = {
    modified: changes.filter((c) => c.change_type === "modified").length,
    added: changes.filter((c) => c.change_type === "added").length,
    deleted: changes.filter((c) => c.change_type === "deleted").length,
  };

  return (
    <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <Link
            href={`/tasks/${taskId}`}
            className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
            Back to Task Execution
          </Link>
          <h1 id="main-content" tabIndex={-1} className="mt-1 text-2xl font-semibold tracking-tight">
            Code Changes &amp; Diff Viewer
          </h1>
        </div>

        <div className="flex flex-wrap gap-2">
          <Badge variant="accent">{counts.modified} modified</Badge>
          <Badge variant="success">{counts.added} added</Badge>
          <Badge variant="danger">{counts.deleted} deleted</Badge>
        </div>
      </div>

      {changesQuery.isLoading ? (
        <p className="mt-6 text-sm text-[var(--text-muted)]">Loading code changes…</p>
      ) : changesQuery.isError ? (
        <Card className="mt-6">
          <CardContent className="p-6 text-sm text-[var(--color-danger)]">
            {changesQuery.error instanceof Error
              ? changesQuery.error.message
              : "Failed to load code changes."}
          </CardContent>
        </Card>
      ) : changes.length === 0 ? (
        <Card className="mt-6">
          <CardContent className="p-8 text-center text-sm text-[var(--text-secondary)]">
            <FileDiff className="mx-auto mb-2 h-7 w-7 text-[var(--text-muted)]" aria-hidden="true" />
            No code modifications recorded for this task yet.
          </CardContent>
        </Card>
      ) : (
        <div className="mt-6 space-y-6">
          {changes.map((change) => (
            <Card key={change.id}>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="font-mono text-sm">{change.file_path}</CardTitle>
                  <Badge
                    variant={
                      change.change_type === "added"
                        ? "success"
                        : change.change_type === "deleted"
                          ? "danger"
                          : "accent"
                    }
                  >
                    {change.change_type}
                  </Badge>
                </div>
                {change.summary && <CardDescription>{change.summary}</CardDescription>}
              </CardHeader>
              <CardContent>
                <DiffLines diff={change.diff} />
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </main>
  );
}

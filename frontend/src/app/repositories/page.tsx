"use client";

import * as React from "react";
import Link from "next/link";
import { useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  CheckCircle2,
  ExternalLink,
  FolderGit2,
  GitBranch,
  LogOut,
  Play,
  Search,
  Sparkles,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useHealthStatus } from "@/hooks/use-platform";
import {
  useConnectRepository,
  useCreateTask,
  useCurrentUser,
  useRepositories,
  useRepositoryIssues,
  useStartAuth,
} from "@/hooks/use-repositories";
import { authService } from "@/services/github";
import type { GitHubIssue, TaskOut } from "@/types/api";

const GITHUB_URL_REGEX = /^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(?:\.git)?\/?$/;

export default function RepositoriesPage() {
  const queryClient = useQueryClient();
  const health = useHealthStatus();
  const userQuery = useCurrentUser();
  const startAuth = useStartAuth();
  const isAuthenticated = Boolean(userQuery.data);

  const reposQuery = useRepositories(isAuthenticated);
  const connectRepo = useConnectRepository();
  const createTask = useCreateTask();

  const [selectedRepoId, setSelectedRepoId] = React.useState<string | null>(null);
  const [repoUrl, setRepoUrl] = React.useState("");
  const [urlTouched, setUrlTouched] = React.useState(false);
  const [urlError, setUrlError] = React.useState<string | null>(null);

  const [searchInput, setSearchInput] = React.useState("");
  const [debouncedSearch, setDebouncedSearch] = React.useState("");
  const [labelFilter, setLabelFilter] = React.useState("");
  const [stateFilter, setStateFilter] = React.useState<"open" | "closed" | "all">("open");
  const [createdTask, setCreatedTask] = React.useState<TaskOut | null>(null);

  React.useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedSearch(searchInput), 200);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  React.useEffect(() => {
    if (!selectedRepoId && reposQuery.data && reposQuery.data.length > 0) {
      setSelectedRepoId(reposQuery.data[0].id);
    }
  }, [reposQuery.data, selectedRepoId]);

  const issuesQuery = useRepositoryIssues(isAuthenticated ? selectedRepoId : null, {
    q: debouncedSearch,
    label: labelFilter,
    state: stateFilter,
  });

  const selectedRepo = reposQuery.data?.find((r) => r.id === selectedRepoId) ?? null;

  const validateRepoUrl = (value: string): string | null => {
    const trimmed = value.trim();
    if (!trimmed) return "Enter a GitHub repository URL.";
    if (!GITHUB_URL_REGEX.test(trimmed)) {
      return "Enter an HTTPS URL matching https://github.com/owner/repo.";
    }
    return null;
  };

  const handleOAuthConnect = async () => {
    const result = await startAuth.mutateAsync("oauth");
    if (result.authorize_url) {
      window.location.assign(result.authorize_url);
    }
  };

  const handleDemoLogin = async () => {
    await startAuth.mutateAsync("demo");
  };

  const handleSignOut = () => {
    authService.logout();
    setSelectedRepoId(null);
    setCreatedTask(null);
    queryClient.removeQueries({ queryKey: ["auth", "me"] });
    queryClient.removeQueries({ queryKey: ["repositories"] });
  };

  const handleConnectSubmit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setUrlTouched(true);
    const validationMsg = validateRepoUrl(repoUrl);
    if (validationMsg) {
      setUrlError(validationMsg);
      return;
    }
    setUrlError(null);
    const connected = await connectRepo.mutateAsync({ repository_url: repoUrl.trim() });
    setRepoUrl("");
    setUrlTouched(false);
    setSelectedRepoId(connected.id);
  };

  const handleConnectDemoRepo = async () => {
    const connected = await connectRepo.mutateAsync({ use_demo: true });
    setSelectedRepoId(connected.id);
  };

  const handleCreateTask = async (issue: GitHubIssue) => {
    if (!selectedRepo) return;
    const created = await createTask.mutateAsync({
      repository_id: selectedRepo.id,
      issue_number: issue.number,
      issue_title: issue.title,
      issue_description: issue.body,
    });
    setCreatedTask(created);
  };

  const allLabels = React.useMemo(() => {
    const set = new Set<string>();
    for (const issue of issuesQuery.data?.issues ?? []) {
      for (const lbl of issue.labels) set.add(lbl);
    }
    return Array.from(set).sort();
  }, [issuesQuery.data]);

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 id="main-content" tabIndex={-1} className="text-2xl font-semibold tracking-tight">
            Repositories &amp; Issues
          </h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Authenticate with GitHub, connect repositories, and select open issues for DevPilot.
          </p>
        </div>

        {userQuery.data && (
          <div className="flex items-center gap-2">
            <Badge variant={userQuery.data.auth_mode === "github" ? "success" : "warning"}>
              {userQuery.data.auth_mode === "github" ? "GitHub OAuth" : "Local Demo Mode"} • @
              {userQuery.data.github_login}
            </Badge>
            <Button variant="secondary" size="sm" onClick={handleSignOut}>
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              Sign out
            </Button>
          </div>
        )}
      </div>

      {/* Authentication Gate */}
      {!userQuery.data ? (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>Connect Your GitHub Account</CardTitle>
            <CardDescription>
              Sign in with GitHub OAuth to connect live repositories, or enter Local Demo Mode if
              OAuth credentials are not configured yet.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              <Button
                onClick={handleOAuthConnect}
                disabled={startAuth.isPending || !health.data?.github_configured}
              >
                <GitBranch className="h-4 w-4" aria-hidden="true" />
                Connect with GitHub
              </Button>
              <Button variant="secondary" onClick={handleDemoLogin} disabled={startAuth.isPending}>
                <Sparkles className="h-4 w-4" aria-hidden="true" />
                Enter Local Demo Mode
              </Button>
            </div>

            {!health.data?.github_configured && (
              <p className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-3 text-xs text-[var(--text-secondary)]">
                <strong>GitHub OAuth Setup Notice:</strong>{" "}
                <code className="font-mono">GITHUB_CLIENT_ID</code> and{" "}
                <code className="font-mono">GITHUB_CLIENT_SECRET</code> are not set in{" "}
                <code className="font-mono">.env</code>. You can use{" "}
                <strong>Enter Local Demo Mode</strong> now to explore repository connection,
                issue filtering, and task creation.
              </p>
            )}

            {startAuth.isError && (
              <p role="alert" className="text-xs text-[var(--color-danger)]">
                {startAuth.error instanceof Error
                  ? startAuth.error.message
                  : "Authentication request failed."}
              </p>
            )}
          </CardContent>
        </Card>
      ) : (
        <div className="mt-6 grid gap-6 lg:grid-cols-12">
          {/* Left Column: Connect Repo + Connected Repos */}
          <div className="space-y-6 lg:col-span-5">
            <Card>
              <CardHeader>
                <CardTitle>Connect Repository</CardTitle>
                <CardDescription>
                  Link any accessible HTTPS GitHub repository or load the built-in sample repo.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <form onSubmit={handleConnectSubmit} noValidate className="space-y-3">
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="repo-url" className="text-xs font-medium">
                      GitHub Repository URL
                    </label>
                    <span id="repo-url-hint" className="text-xs text-[var(--text-muted)]">
                      Format: https://github.com/owner/repo
                    </span>
                    <input
                      id="repo-url"
                      name="repository_url"
                      type="url"
                      required
                      value={repoUrl}
                      onChange={(e) => {
                        setRepoUrl(e.target.value);
                        if (urlError) setUrlError(null);
                      }}
                      onBlur={() => {
                        if (urlTouched || repoUrl.trim()) {
                          setUrlTouched(true);
                          setUrlError(validateRepoUrl(repoUrl));
                        }
                      }}
                      autoCorrect="off"
                      autoCapitalize="none"
                      spellCheck={false}
                      aria-invalid={urlError ? "true" : "false"}
                      aria-describedby={urlError ? "repo-url-hint repo-url-error" : "repo-url-hint"}
                      placeholder="https://github.com/fastapi/fastapi"
                      className="min-h-10 w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                    />
                    {urlError && (
                      <p
                        id="repo-url-error"
                        role="alert"
                        className="flex items-center gap-1 text-xs text-[var(--color-danger)]"
                      >
                        <AlertCircle className="h-3.5 w-3.5" aria-hidden="true" />
                        {urlError}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button type="submit" disabled={connectRepo.isPending}>
                      <FolderGit2 className="h-4 w-4" aria-hidden="true" />
                      {connectRepo.isPending ? "Connecting…" : "Connect Repository"}
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={handleConnectDemoRepo}
                      disabled={connectRepo.isPending}
                    >
                      <Sparkles className="h-4 w-4" aria-hidden="true" />
                      Connect Demo Repo
                    </Button>
                  </div>

                  {connectRepo.isError && (
                    <p role="alert" className="text-xs text-[var(--color-danger)]">
                      {connectRepo.error instanceof Error
                        ? connectRepo.error.message
                        : "Could not connect repository."}
                    </p>
                  )}
                </form>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Connected Repositories</CardTitle>
                <CardDescription>Select a repository to browse and filter its issues.</CardDescription>
              </CardHeader>
              <CardContent>
                {reposQuery.isLoading ? (
                  <p className="text-sm text-[var(--text-muted)]">Loading repositories…</p>
                ) : (reposQuery.data?.length ?? 0) === 0 ? (
                  <p className="text-sm text-[var(--text-secondary)]">
                    No repositories connected yet. Connect a public GitHub URL or click{" "}
                    <strong>Connect Demo Repo</strong>.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {reposQuery.data?.map((repo) => {
                      const active = repo.id === selectedRepoId;
                      return (
                        <li key={repo.id}>
                          <button
                            type="button"
                            onClick={() => setSelectedRepoId(repo.id)}
                            aria-current={active ? "true" : undefined}
                            className={`flex w-full items-center justify-between gap-3 rounded-lg border p-3 text-left transition-colors min-h-12 cursor-pointer ${
                              active
                                ? "border-[var(--color-accent)] bg-[var(--color-accent-soft)]"
                                : "border-[var(--border-subtle)] bg-[var(--bg-elevated)] hover:border-[var(--border-strong)]"
                            }`}
                          >
                            <div className="min-w-0">
                              <div className="truncate text-sm font-medium">{repo.full_name}</div>
                              <div className="font-mono text-xs text-[var(--text-muted)]">
                                default branch: {repo.default_branch}
                              </div>
                            </div>
                            <Badge variant={repo.is_demo ? "warning" : "success"}>
                              {repo.is_demo ? "Demo" : "GitHub"}
                            </Badge>
                          </button>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </CardContent>
            </Card>
          </div>

          {/* Right Column: Issue Explorer */}
          <div className="lg:col-span-7">
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle>
                      {selectedRepo ? `${selectedRepo.full_name} Issues` : "Repository Issues"}
                    </CardTitle>
                    <CardDescription>
                      Search, filter, and select an issue to queue an autonomous DevPilot task.
                    </CardDescription>
                  </div>
                  {issuesQuery.data && (
                    <Badge variant={issuesQuery.data.source === "demo" ? "warning" : "accent"}>
                      Source: {issuesQuery.data.source === "demo" ? "Local Demo" : "GitHub REST API"}
                    </Badge>
                  )}
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {createdTask && (
                  <div
                    role="status"
                    className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[var(--color-success)]/40 bg-[var(--color-success)]/10 p-3 text-xs"
                  >
                    <span className="flex items-center gap-2 font-medium text-[var(--color-success)]">
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      Queued task for #{createdTask.issue_number}: {createdTask.issue_title} (
                      {createdTask.status})
                    </span>
                    <Link
                      href={`/tasks/${createdTask.id}`}
                      className="font-semibold underline underline-offset-4 hover:opacity-80"
                    >
                      Inspect Task Timeline
                    </Link>
                  </div>
                )}

                {selectedRepo ? (
                  <>
                    <div role="search" aria-label="Filter repository issues">
                      <form
                        onSubmit={(e) => e.preventDefault()}
                        className="grid gap-3 sm:grid-cols-12"
                      >
                        <div className="sm:col-span-6">
                          <label htmlFor="issue-search" className="visually-hidden">
                            Search issues
                          </label>
                          <div className="relative flex items-center">
                            <Search
                              className="pointer-events-none absolute left-3 h-4 w-4 text-[var(--text-muted)]"
                              aria-hidden="true"
                            />
                            <input
                              id="issue-search"
                              type="search"
                              value={searchInput}
                              onChange={(e) => setSearchInput(e.target.value)}
                              placeholder="Search by #number, title, or keyword…"
                              autoCorrect="off"
                              autoCapitalize="none"
                              spellCheck={false}
                              className="min-h-10 w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] pr-3 pl-9 text-sm text-[var(--text-primary)] placeholder:text-[var(--text-muted)]"
                            />
                          </div>
                        </div>

                        <div className="sm:col-span-3">
                          <label htmlFor="issue-label" className="visually-hidden">
                            Filter by label
                          </label>
                          <select
                            id="issue-label"
                            value={labelFilter}
                            onChange={(e) => setLabelFilter(e.target.value)}
                            className="min-h-10 w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            <option value="">All labels</option>
                            {allLabels.map((lbl) => (
                              <option key={lbl} value={lbl}>
                                {lbl}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="sm:col-span-3">
                          <label htmlFor="issue-state" className="visually-hidden">
                            Issue state
                          </label>
                          <select
                            id="issue-state"
                            value={stateFilter}
                            onChange={(e) =>
                              setStateFilter(e.target.value as "open" | "closed" | "all")
                            }
                            className="min-h-10 w-full rounded-lg border border-[var(--border-strong)] bg-[var(--bg-canvas)] px-3 text-sm text-[var(--text-primary)]"
                          >
                            <option value="open">Open</option>
                            <option value="closed">Closed</option>
                            <option value="all">All states</option>
                          </select>
                        </div>
                      </form>
                    </div>

                    {issuesQuery.isLoading ? (
                      <p className="text-sm text-[var(--text-muted)]">Loading issues…</p>
                    ) : issuesQuery.isError ? (
                      <p role="alert" className="text-sm text-[var(--color-danger)]">
                        {issuesQuery.error instanceof Error
                          ? issuesQuery.error.message
                          : "Failed to load issues from repository."}
                      </p>
                    ) : (issuesQuery.data?.issues.length ?? 0) === 0 ? (
                      <div className="rounded-lg border border-dashed border-[var(--border-strong)] p-6 text-center text-sm text-[var(--text-secondary)]">
                        No matching issues found for the current filters.
                      </div>
                    ) : (
                      <ul className="space-y-3">
                        {issuesQuery.data?.issues.map((issue) => (
                          <li
                            key={issue.number}
                            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-elevated)] p-4"
                          >
                            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                              <div className="min-w-0 space-y-1.5">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="font-mono text-xs text-[var(--text-muted)]">
                                    #{issue.number}
                                  </span>
                                  <h3 className="text-sm font-semibold text-[var(--text-primary)]">
                                    {issue.title}
                                  </h3>
                                </div>

                                {issue.body && (
                                  <p className="line-clamp-2 text-xs leading-relaxed text-[var(--text-secondary)]">
                                    {issue.body}
                                  </p>
                                )}

                                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                                  <Badge
                                    variant={issue.state === "open" ? "success" : "neutral"}
                                  >
                                    {issue.state}
                                  </Badge>
                                  {issue.labels.map((lbl) => (
                                    <Badge key={lbl} variant="neutral">
                                      {lbl}
                                    </Badge>
                                  ))}
                                  <a
                                    href={issue.html_url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="inline-flex items-center gap-1 text-xs text-[var(--text-muted)] hover:text-[var(--text-primary)]"
                                  >
                                    GitHub
                                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                                  </a>
                                </div>
                              </div>

                              <Button
                                size="sm"
                                onClick={() => handleCreateTask(issue)}
                                disabled={createTask.isPending}
                                className="shrink-0"
                              >
                                <Play className="h-3.5 w-3.5" aria-hidden="true" />
                                Create Task
                              </Button>
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                ) : (
                  <p className="text-sm text-[var(--text-secondary)]">
                    Connect and select a repository on the left to inspect its issues.
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}
    </main>
  );
}

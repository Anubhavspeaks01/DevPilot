import { apiFetch, setStoredToken } from "@/services/api-client";
import type {
  AuthSessionResponse,
  CodeChangeOut,
  GitHubAuthInitResponse,
  PullRequestOut,
  Repository,
  RepositoryIssuesResponse,
  TaskDetailOut,
  TaskOut,
  TestResultOut,
  UserPublic,
} from "@/types/api";

export const authService = {
  initGitHubAuth: async (mode: "oauth" | "demo"): Promise<GitHubAuthInitResponse> => {
    const result = await apiFetch<GitHubAuthInitResponse>("/api/auth/github", {
      method: "POST",
      body: JSON.stringify({ mode }),
    });
    if (result.access_token) {
      setStoredToken(result.access_token);
    }
    return result;
  },

  completeOAuthCallback: async (code: string, state: string): Promise<AuthSessionResponse> => {
    const params = new URLSearchParams({ code, state });
    const result = await apiFetch<AuthSessionResponse>(`/api/auth/callback?${params.toString()}`);
    if (result.access_token) {
      setStoredToken(result.access_token);
    }
    return result;
  },

  getMe: (): Promise<UserPublic> => apiFetch<UserPublic>("/api/auth/me"),

  logout: (): void => {
    setStoredToken(null);
  },
};

export const repositoryService = {
  list: (): Promise<Repository[]> => apiFetch<Repository[]>("/api/repositories"),

  connect: (payload: { repository_url?: string; use_demo?: boolean }): Promise<Repository> =>
    apiFetch<Repository>("/api/repositories/connect", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  get: (repoId: string): Promise<Repository> => apiFetch<Repository>(`/api/repositories/${repoId}`),

  listIssues: (
    repoId: string,
    filters: { q?: string; label?: string; state?: "open" | "closed" | "all" } = {},
  ): Promise<RepositoryIssuesResponse> => {
    const params = new URLSearchParams();
    if (filters.q) params.set("q", filters.q);
    if (filters.label) params.set("label", filters.label);
    if (filters.state) params.set("state", filters.state);
    const qs = params.toString();
    return apiFetch<RepositoryIssuesResponse>(
      `/api/repositories/${repoId}/issues${qs ? `?${qs}` : ""}`,
    );
  },
};

export const taskService = {
  create: (payload: {
    repository_id: string;
    issue_number: number;
    issue_title: string;
    issue_description: string;
  }): Promise<TaskOut> =>
    apiFetch<TaskOut>("/api/tasks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  list: (): Promise<TaskOut[]> => apiFetch<TaskOut[]>("/api/tasks"),

  get: (taskId: string): Promise<TaskDetailOut> =>
    apiFetch<TaskDetailOut>(`/api/tasks/${taskId}`),

  cancel: (taskId: string): Promise<TaskOut> =>
    apiFetch<TaskOut>(`/api/tasks/${taskId}/cancel`, { method: "POST" }),

  getChanges: (taskId: string): Promise<CodeChangeOut[]> =>
    apiFetch<CodeChangeOut[]>(`/api/tasks/${taskId}/changes`),

  getTests: (taskId: string): Promise<TestResultOut[]> =>
    apiFetch<TestResultOut[]>(`/api/tasks/${taskId}/tests`),

  getPullRequest: (taskId: string): Promise<PullRequestOut> =>
    apiFetch<PullRequestOut>(`/api/tasks/${taskId}/pull-request`),
};

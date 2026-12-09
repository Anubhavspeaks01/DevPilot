"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiClientError, getStoredToken } from "@/services/api-client";
import { authService, repositoryService, taskService } from "@/services/github";

export function useCurrentUser() {
  return useQuery({
    queryKey: ["auth", "me"],
    queryFn: authService.getMe,
    enabled: typeof window !== "undefined" && Boolean(getStoredToken()),
    retry: (failureCount, error) => {
      if (error instanceof ApiClientError && error.status === 401) {
        return false;
      }
      return failureCount < 1;
    },
  });
}

export function useStartAuth() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (mode: "oauth" | "demo") => authService.initGitHubAuth(mode),
    onSuccess: (data) => {
      if (data.user) {
        queryClient.setQueryData(["auth", "me"], data.user);
      }
      void queryClient.invalidateQueries({ queryKey: ["repositories"] });
    },
  });
}

export function useRepositories(enabled: boolean) {
  return useQuery({
    queryKey: ["repositories"],
    queryFn: repositoryService.list,
    enabled,
    retry: 1,
  });
}

export function useConnectRepository() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { repository_url?: string; use_demo?: boolean }) =>
      repositoryService.connect(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["repositories"] });
      void queryClient.invalidateQueries({ queryKey: ["platform", "dashboard-summary"] });
    },
  });
}

export function useRepositoryIssues(
  repoId: string | null,
  filters: { q: string; label: string; state: "open" | "closed" | "all" },
) {
  return useQuery({
    queryKey: ["repositories", repoId, "issues", filters],
    queryFn: () =>
      repositoryService.listIssues(repoId!, {
        q: filters.q,
        label: filters.label,
        state: filters.state,
      }),
    enabled: Boolean(repoId),
    retry: 1,
  });
}

export function useCreateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: taskService.create,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["platform", "dashboard-summary"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks"] });
    },
  });
}

export function useTaskDetail(taskId: string) {
  return useQuery({
    queryKey: ["tasks", taskId],
    queryFn: () => taskService.get(taskId),
    enabled: Boolean(taskId),
    refetchInterval: 3000,
    retry: 1,
  });
}

export function useCancelTask(taskId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => taskService.cancel(taskId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["platform", "dashboard-summary"] });
    },
  });
}

export function useTaskChanges(taskId: string) {
  return useQuery({
    queryKey: ["tasks", taskId, "changes"],
    queryFn: () => taskService.getChanges(taskId),
    enabled: Boolean(taskId),
    retry: 1,
  });
}

export function useTaskTests(taskId: string) {
  return useQuery({
    queryKey: ["tasks", taskId, "tests"],
    queryFn: () => taskService.getTests(taskId),
    enabled: Boolean(taskId),
    refetchInterval: 4000,
    retry: 1,
  });
}

export function useTaskPullRequest(taskId: string) {
  return useQuery({
    queryKey: ["tasks", taskId, "pull-request"],
    queryFn: () => taskService.getPullRequest(taskId),
    enabled: Boolean(taskId),
    retry: false,
  });
}

export function useTaskEvents(taskId: string, enabled: boolean) {
  const queryClient = useQueryClient();
  const [connected, setConnected] = React.useState(false);

  React.useEffect(() => {
    if (!enabled || !taskId || typeof EventSource === "undefined") {
      setConnected(false);
      return;
    }

    const base = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://localhost:8000";
    const token = getStoredToken();
    const qs = token ? `?token=${encodeURIComponent(token)}` : "";
    const source = new EventSource(`${base}/api/tasks/${taskId}/events${qs}`, {
      withCredentials: true,
    });

    const handleEvent = () => {
      void queryClient.invalidateQueries({ queryKey: ["tasks", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["tasks", taskId, "tests"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks", taskId, "changes"] });
      void queryClient.invalidateQueries({ queryKey: ["tasks", taskId, "pull-request"] });
    };

    source.onopen = () => setConnected(true);
    source.addEventListener("snapshot", handleEvent);
    source.addEventListener("task_update", handleEvent);
    source.onerror = () => setConnected(false);

    return () => {
      setConnected(false);
      source.close();
    };
  }, [enabled, queryClient, taskId]);

  return { connected };
}

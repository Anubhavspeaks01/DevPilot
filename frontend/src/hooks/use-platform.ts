"use client";

import { useQuery } from "@tanstack/react-query";
import { platformService } from "@/services/platform";

export function useHealthStatus() {
  return useQuery({
    queryKey: ["platform", "health"],
    queryFn: platformService.getHealth,
    refetchInterval: 30_000,
    retry: 1,
  });
}

export function useReadinessStatus() {
  return useQuery({
    queryKey: ["platform", "readiness"],
    queryFn: platformService.getReadiness,
    refetchInterval: 30_000,
    retry: 1,
  });
}

export function useDashboardSummary() {
  return useQuery({
    queryKey: ["platform", "dashboard-summary"],
    queryFn: platformService.getDashboardSummary,
    refetchInterval: 15_000,
    retry: 1,
  });
}

export function useBenchmarkDataset() {
  return useQuery({
    queryKey: ["eval", "dataset"],
    queryFn: platformService.getBenchmarkDataset,
    retry: 1,
  });
}

export function useEvaluationMetrics() {
  return useQuery({
    queryKey: ["eval", "metrics"],
    queryFn: platformService.getEvaluationMetrics,
    refetchInterval: 30_000,
    retry: 1,
  });
}

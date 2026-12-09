import { apiFetch } from "@/services/api-client";
import type {
  BenchmarkIssue,
  DashboardSummary,
  EvaluationMetrics,
  HealthStatus,
  ReadinessStatus,
} from "@/types/api";

export const platformService = {
  getHealth: (): Promise<HealthStatus> => apiFetch<HealthStatus>("/api/health"),
  getReadiness: (): Promise<ReadinessStatus> => apiFetch<ReadinessStatus>("/api/health/ready"),
  getDashboardSummary: (): Promise<DashboardSummary> =>
    apiFetch<DashboardSummary>("/api/dashboard/summary"),
  getBenchmarkDataset: (): Promise<BenchmarkIssue[]> =>
    apiFetch<BenchmarkIssue[]>("/api/eval/dataset"),
  getEvaluationMetrics: (): Promise<EvaluationMetrics> =>
    apiFetch<EvaluationMetrics>("/api/eval/metrics"),
};

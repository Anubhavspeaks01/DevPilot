export interface HealthStatus {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  github_configured: boolean;
  llm_configured: boolean;
  timestamp: string;
}

export interface DependencyStatus {
  status: "ok" | "unavailable" | "not_configured";
  detail?: string | null;
}

export interface ReadinessStatus {
  status: "ready" | "degraded";
  database: DependencyStatus;
  redis: DependencyStatus;
  timestamp: string;
}

export interface ConnectedRepositorySummary {
  id: string;
  name: string;
  full_name: string;
  default_branch: string;
  repository_url: string;
}

export interface RecentTaskSummary {
  id: string;
  repository_id: string;
  repository_name: string;
  issue_number: number;
  issue_title: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface DashboardSummary {
  total_repositories: number;
  total_tasks: number;
  completed_tasks: number;
  failed_tasks: number;
  running_tasks: number;
  pending_tasks: number;
  repositories: ConnectedRepositorySummary[];
  recent_tasks: RecentTaskSummary[];
}

export interface UserPublic {
  id: string;
  email?: string | null;
  github_id: number;
  github_login: string;
  avatar_url?: string | null;
  auth_mode: "github" | "demo";
  created_at: string;
}

export interface GitHubAuthInitResponse {
  mode: "oauth" | "demo";
  github_configured: boolean;
  authorize_url?: string | null;
  state?: string | null;
  access_token?: string | null;
  user?: UserPublic | null;
}

export interface AuthSessionResponse {
  access_token: string;
  token_type: "bearer";
  mode: "github" | "demo";
  user: UserPublic;
}

export interface Repository {
  id: string;
  github_repo_id: number;
  name: string;
  full_name: string;
  repository_url: string;
  default_branch: string;
  is_demo: boolean;
  created_at: string;
}

export interface GitHubIssue {
  number: number;
  title: string;
  body: string;
  state: string;
  labels: string[];
  html_url: string;
  author_login: string;
  created_at: string;
  updated_at: string;
  is_demo: boolean;
}

export interface RepositoryIssuesResponse {
  repository_id: string;
  full_name: string;
  source: "github" | "demo";
  total: number;
  issues: GitHubIssue[];
}

export interface TaskOut {
  id: string;
  repository_id: string;
  repository_name: string;
  issue_number: number;
  issue_title: string;
  issue_description: string;
  status: string;
  error_message?: string | null;
  cancel_requested?: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentRunOut {
  id: string;
  node_name: string;
  status: string;
  input_summary?: string | null;
  output_summary?: string | null;
  started_at: string;
  completed_at?: string | null;
}

export interface TaskDetailOut extends TaskOut {
  agent_runs: AgentRunOut[];
}

export interface CodeChangeOut {
  id: string;
  file_path: string;
  diff: string;
  change_type: "added" | "modified" | "deleted";
  summary?: string | null;
  created_at: string;
}

export interface TestResultOut {
  id: string;
  attempt: number;
  total_tests: number;
  passed: number;
  failed: number;
  execution_logs: string;
  created_at: string;
}

export interface PullRequestOut {
  id: string;
  pr_number: number;
  pr_url: string;
  branch_name: string;
  title: string;
  status: string;
  review_approved: boolean;
  review_summary?: string | null;
  human_review_required: boolean;
  created_at: string;
}

export interface BenchmarkIssue {
  id: string;
  repository_url: string;
  issue_number: number;
  title: string;
  description: string;
  category: string;
  expected_files: string[];
}

export interface EvaluationMetrics {
  total_runs: number;
  resolved_tasks: number;
  issue_resolution_rate: number | null;
  total_test_runs: number;
  passing_test_runs: number;
  test_pass_rate: number | null;
  pr_created_count: number;
  pr_creation_success_rate: number | null;
  average_execution_seconds: number | null;
  repair_attempted_tasks: number;
  repair_succeeded_tasks: number;
  repair_success_rate: number | null;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  estimated_cost_total_usd: number;
  estimated_cost_per_task_usd: number | null;
}

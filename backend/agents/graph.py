"""LangGraph workflow orchestrating Analysis, Planning, Coding, Testing, Review, and PR."""

from collections.abc import Callable
from typing import Any

from app.core.config import Settings
from github.branches import GitBranchManager
from github.pull_requests import GitHubPullRequestClient
from langgraph.graph import END, START, StateGraph
from repository.analyzer import RepositoryAnalyzer
from sandbox.executor import SandboxExecutor

from agents.coder import CodingAgent
from agents.llm import LLMClient
from agents.planner import ImplementationPlan, PlannerAgent
from agents.reviewer import CodeReviewAgent
from agents.state import AgentState
from agents.tester import TestingAgent

NodeEventCallback = Callable[[str, str, dict[str, Any]], None]


def _accumulate_usage(
    state: AgentState, prompt_tokens: int, completion_tokens: int, total: int
) -> dict[str, int]:
    default_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    current = dict(state.get("token_usage") or default_usage)
    current["prompt_tokens"] += prompt_tokens
    current["completion_tokens"] += completion_tokens
    current["total_tokens"] += total
    return current


def build_agent_graph(
    settings: Settings,
    *,
    llm_client: LLMClient | None = None,
    sandbox_executor: SandboxExecutor | None = None,
    branch_manager: GitBranchManager | None = None,
    pr_client: GitHubPullRequestClient | None = None,
    on_node_event: NodeEventCallback | None = None,
    enable_testing: bool = True,
    enable_review_and_pr: bool = True,
):
    """Build and compile the full DevPilot LangGraph workflow."""
    client = llm_client or LLMClient(settings)
    analyzer = RepositoryAnalyzer(settings.workspace_root)
    planner = PlannerAgent(client)
    coder = CodingAgent(client)
    executor = sandbox_executor or SandboxExecutor(settings)
    tester = TestingAgent(executor)
    reviewer = CodeReviewAgent(client)
    branches = branch_manager or GitBranchManager()
    prs = pr_client or GitHubPullRequestClient()

    def _emit(node: str, status: str, payload: dict[str, Any]) -> None:
        if on_node_event:
            on_node_event(node, status, payload)

    def analyze_repository_node(state: AgentState) -> AgentState:
        _emit("repository_analyzer", "running", {"issue_number": state["issue_number"]})
        analysis = analyzer.clone_and_analyze(
            repository_url=state["repository_url"],
            task_id=state["task_id"],
            issue_title=state["issue_title"],
            issue_description=state.get("issue_description", ""),
            branch=state.get("default_branch"),
            access_token=state.get("access_token"),
        )
        context = analysis.to_prompt_context()
        _emit(
            "repository_analyzer",
            "completed",
            {
                "relevant_files": [rf.file_path for rf in analysis.relevant_files],
                "frameworks": analysis.structure.frameworks,
            },
        )
        return {
            "workspace_path": str(analysis.workspace_path),
            "analysis_context": context,
            "repair_attempts": state.get("repair_attempts", 0),
            "max_repair_attempts": state.get(
                "max_repair_attempts", settings.sandbox_max_repair_attempts
            ),
            "current_node": "repository_analyzer",
            "status": "analyzing",
        }

    def plan_implementation_node(state: AgentState) -> AgentState:
        _emit("planner", "running", {})
        plan, usage = planner.plan(
            issue_number=state["issue_number"],
            issue_title=state["issue_title"],
            issue_description=state.get("issue_description", ""),
            analysis_context=state["analysis_context"],
            demo_mode=bool(state.get("demo_mode")),
        )
        plan_dict = plan.model_dump()
        _emit("planner", "completed", {"files_to_modify": plan.files_to_modify})
        return {
            "plan": plan_dict,
            "current_node": "planner",
            "status": "planning",
            "token_usage": _accumulate_usage(
                state, usage.prompt_tokens, usage.completion_tokens, usage.total_tokens
            ),
        }

    def generate_code_node(state: AgentState) -> AgentState:
        attempt_num = state.get("repair_attempts", 0)
        _emit("coder", "running", {"repair_attempt": attempt_num})
        plan = ImplementationPlan.model_validate(state["plan"])
        failure_logs = None
        if state.get("test_result") and not state["test_result"].get("success", False):
            failure_logs = state["test_result"].get("execution_logs")

        result = coder.implement(
            workspace_path=state["workspace_path"],
            issue_number=state["issue_number"],
            issue_title=state["issue_title"],
            issue_description=state.get("issue_description", ""),
            plan=plan,
            test_failure_logs=failure_logs,
            demo_mode=bool(state.get("demo_mode")),
        )
        serialized_changes = [
            {
                "file_path": c.file_path,
                "change_type": c.change_type,
                "diff": c.diff,
            }
            for c in result.changes
        ]
        _emit(
            "coder",
            "completed",
            {
                "modified_files": [c["file_path"] for c in serialized_changes],
                "repair_attempt": attempt_num,
                "summary": result.summary,
            },
        )
        return {
            "code_summary": result.summary,
            "code_changes": serialized_changes,
            "diff_patch": result.diff_patch,
            "current_node": "coder",
            "status": "coding",
            "token_usage": _accumulate_usage(
                state,
                result.usage.prompt_tokens,
                result.usage.completion_tokens,
                result.usage.total_tokens,
            ),
        }

    def run_tests_node(state: AgentState) -> AgentState:
        _emit("tester", "running", {"repair_attempt": state.get("repair_attempts", 0)})
        report = tester.run(state["workspace_path"])
        report_dict = report.to_dict()
        _emit(
            "tester",
            "completed" if report.success else "failed",
            report_dict,
        )
        return {
            "test_result": report_dict,
            "current_node": "tester",
            "status": "testing",
        }

    def prepare_repair_node(state: AgentState) -> AgentState:
        next_attempt = state.get("repair_attempts", 0) + 1
        _emit("repair", "running", {"attempt": next_attempt})
        return {
            "repair_attempts": next_attempt,
            "current_node": "repair",
            "status": "coding",
        }

    def mark_test_failure_node(state: AgentState) -> AgentState:
        max_attempts = state.get("max_repair_attempts", settings.sandbox_max_repair_attempts)
        msg = f"Tests failed after {max_attempts} repair attempts."
        _emit("tester", "exhausted", {"max_repair_attempts": max_attempts})
        return {
            "status": "failed",
            "error_message": msg,
        }

    def review_code_node(state: AgentState) -> AgentState:
        _emit("reviewer", "running", {})
        review, usage = reviewer.review(
            issue_number=state["issue_number"],
            issue_title=state["issue_title"],
            diff_patch=state.get("diff_patch", ""),
            test_summary=state.get("test_result") or {},
            demo_mode=bool(state.get("demo_mode")),
        )
        review_dict = review.model_dump()
        _emit(
            "reviewer",
            "completed" if review.approved else "failed",
            review_dict,
        )
        return {
            "review_result": review_dict,
            "current_node": "reviewer",
            "status": "reviewing",
            "token_usage": _accumulate_usage(
                state, usage.prompt_tokens, usage.completion_tokens, usage.total_tokens
            ),
        }

    def mark_review_failure_node(state: AgentState) -> AgentState:
        summary = (state.get("review_result") or {}).get(
            "summary"
        ) or "Code review rejected changes."
        return {
            "status": "failed",
            "error_message": summary,
        }

    def create_pull_request_node(state: AgentState) -> AgentState:
        _emit("github_pr", "running", {})
        commit_msg = f"fix: {state['issue_title']} (#{state['issue_number']})"
        branch_res = branches.create_branch_commit_and_push(
            workspace_path=state["workspace_path"],
            repository_url=state["repository_url"],
            task_id=state["task_id"],
            issue_number=state["issue_number"],
            commit_message=commit_msg,
            access_token=state.get("access_token"),
        )
        modified_files = [c["file_path"] for c in state.get("code_changes") or []]
        plan_summary = (state.get("plan") or {}).get("problem_description", "")
        review_summary = (state.get("review_result") or {}).get("summary", "")
        pr_res = prs.create_pull_request(
            repository_url=state["repository_url"],
            branch_name=branch_res.branch_name,
            base_branch=state.get("default_branch") or "main",
            issue_number=state["issue_number"],
            issue_title=state["issue_title"],
            plan_summary=plan_summary,
            modified_files=modified_files,
            test_result=state.get("test_result") or {},
            review_summary=review_summary,
            access_token=state.get("access_token"),
        )
        pr_dict = {
            "pr_number": pr_res.pr_number,
            "pr_url": pr_res.pr_url,
            "branch_name": pr_res.branch_name,
            "title": pr_res.title,
            "body": pr_res.body,
            "status": pr_res.status,
            "is_demo": pr_res.is_demo,
            "commit_sha": branch_res.commit_sha,
            "pushed": branch_res.pushed,
        }
        _emit("github_pr", "completed", pr_dict)
        return {
            "pull_request": pr_dict,
            "current_node": "github_pr",
            "status": "completed",
        }

    def route_after_tests(state: AgentState) -> str:
        report = state.get("test_result") or {}
        if report.get("success"):
            return "passed"
        attempts = state.get("repair_attempts", 0)
        max_attempts = state.get("max_repair_attempts", settings.sandbox_max_repair_attempts)
        if attempts < max_attempts:
            return "repair"
        return "exhausted"

    def route_after_review(state: AgentState) -> str:
        review = state.get("review_result") or {}
        return "approved" if review.get("approved") else "rejected"

    graph = StateGraph(AgentState)
    graph.add_node("analyze_repository", analyze_repository_node)
    graph.add_node("plan_implementation", plan_implementation_node)
    graph.add_node("generate_code", generate_code_node)

    graph.add_edge(START, "analyze_repository")
    graph.add_edge("analyze_repository", "plan_implementation")
    graph.add_edge("plan_implementation", "generate_code")

    if enable_testing:
        graph.add_node("run_tests", run_tests_node)
        graph.add_node("prepare_repair", prepare_repair_node)
        graph.add_node("mark_test_failure", mark_test_failure_node)

        graph.add_edge("generate_code", "run_tests")
        graph.add_edge("prepare_repair", "generate_code")
        graph.add_edge("mark_test_failure", END)

        if enable_review_and_pr:
            graph.add_node("review_code", review_code_node)
            graph.add_node("mark_review_failure", mark_review_failure_node)
            graph.add_node("create_pull_request", create_pull_request_node)

            graph.add_conditional_edges(
                "run_tests",
                route_after_tests,
                {
                    "passed": "review_code",
                    "repair": "prepare_repair",
                    "exhausted": "mark_test_failure",
                },
            )
            graph.add_conditional_edges(
                "review_code",
                route_after_review,
                {
                    "approved": "create_pull_request",
                    "rejected": "mark_review_failure",
                },
            )
            graph.add_edge("mark_review_failure", END)
            graph.add_edge("create_pull_request", END)
        else:
            graph.add_conditional_edges(
                "run_tests",
                route_after_tests,
                {
                    "passed": END,
                    "repair": "prepare_repair",
                    "exhausted": "mark_test_failure",
                },
            )
    else:
        graph.add_edge("generate_code", END)

    return graph.compile()

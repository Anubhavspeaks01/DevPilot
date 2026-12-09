"""Evaluation metrics derived strictly from actual task executions in the database."""

import json
from dataclasses import dataclass

from app.models.domain import Task, TaskStatus
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

# Default blended token pricing (USD per 1M tokens) when estimating cost from recorded usage.
DEFAULT_PROMPT_PRICE_PER_1M = 2.50
DEFAULT_COMPLETION_PRICE_PER_1M = 10.00


@dataclass(slots=True)
class EvaluationMetrics:
    """Aggregated agent performance metrics computed from actual DB runs."""

    total_runs: int
    resolved_tasks: int
    issue_resolution_rate: float | None
    total_test_runs: int
    passing_test_runs: int
    test_pass_rate: float | None
    pr_created_count: int
    pr_creation_success_rate: float | None
    average_execution_seconds: float | None
    repair_attempted_tasks: int
    repair_succeeded_tasks: int
    repair_success_rate: float | None
    total_prompt_tokens: int
    total_completion_tokens: int
    total_tokens: int
    estimated_cost_total_usd: float
    estimated_cost_per_task_usd: float | None

    def to_dict(self) -> dict:
        return {
            "total_runs": self.total_runs,
            "resolved_tasks": self.resolved_tasks,
            "issue_resolution_rate": self.issue_resolution_rate,
            "total_test_runs": self.total_test_runs,
            "passing_test_runs": self.passing_test_runs,
            "test_pass_rate": self.test_pass_rate,
            "pr_created_count": self.pr_created_count,
            "pr_creation_success_rate": self.pr_creation_success_rate,
            "average_execution_seconds": self.average_execution_seconds,
            "repair_attempted_tasks": self.repair_attempted_tasks,
            "repair_succeeded_tasks": self.repair_succeeded_tasks,
            "repair_success_rate": self.repair_success_rate,
            "total_prompt_tokens": self.total_prompt_tokens,
            "total_completion_tokens": self.total_completion_tokens,
            "total_tokens": self.total_tokens,
            "estimated_cost_total_usd": self.estimated_cost_total_usd,
            "estimated_cost_per_task_usd": self.estimated_cost_per_task_usd,
        }


def _rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round((numerator / denominator) * 100.0, 2)


def compute_evaluation_metrics(db: Session) -> EvaluationMetrics:
    """Compute platform benchmark metrics strictly from persisted Task/Test/PR/AgentRun rows."""
    terminal_statuses = (TaskStatus.COMPLETED, TaskStatus.FAILED)
    tasks = db.scalars(
        select(Task)
        .where(Task.status.in_(terminal_statuses))
        .options(
            selectinload(Task.test_results),
            selectinload(Task.pull_request),
            selectinload(Task.agent_runs),
        )
    ).all()

    total_runs = len(tasks)
    resolved_tasks = sum(1 for t in tasks if t.status == TaskStatus.COMPLETED)
    pr_created_count = sum(1 for t in tasks if t.pull_request is not None)

    total_test_runs = 0
    passing_test_runs = 0
    repair_attempted_tasks = 0
    repair_succeeded_tasks = 0
    durations: list[float] = []
    prompt_tokens = 0
    completion_tokens = 0
    total_tokens = 0

    for task in tasks:
        if task.created_at and task.updated_at:
            elapsed = max(0.0, (task.updated_at - task.created_at).total_seconds())
            durations.append(elapsed)

        for tr in task.test_results:
            total_test_runs += 1
            if tr.failed == 0 and tr.total_tests > 0:
                passing_test_runs += 1

        # A task attempted repair if more than 1 test attempt was needed or repair node ran.
        had_repair = len(task.test_results) > 1 or any(
            r.node_name == "repair" for r in task.agent_runs
        )
        if had_repair:
            repair_attempted_tasks += 1
            if task.status == TaskStatus.COMPLETED:
                repair_succeeded_tasks += 1

        for run in task.agent_runs:
            if run.node_name == "workflow_summary" and run.output_summary:
                try:
                    payload = json.loads(run.output_summary)
                    usage = payload.get("token_usage") or {}
                    prompt_tokens += int(usage.get("prompt_tokens", 0))
                    completion_tokens += int(usage.get("completion_tokens", 0))
                    total_tokens += int(usage.get("total_tokens", 0))
                except Exception:
                    pass

    avg_exec = round(sum(durations) / len(durations), 2) if durations else None
    total_cost = round(
        (prompt_tokens / 1_000_000) * DEFAULT_PROMPT_PRICE_PER_1M
        + (completion_tokens / 1_000_000) * DEFAULT_COMPLETION_PRICE_PER_1M,
        6,
    )
    cost_per_task = round(total_cost / total_runs, 6) if total_runs > 0 else None

    return EvaluationMetrics(
        total_runs=total_runs,
        resolved_tasks=resolved_tasks,
        issue_resolution_rate=_rate(resolved_tasks, total_runs),
        total_test_runs=total_test_runs,
        passing_test_runs=passing_test_runs,
        test_pass_rate=_rate(passing_test_runs, total_test_runs),
        pr_created_count=pr_created_count,
        pr_creation_success_rate=_rate(pr_created_count, total_runs),
        average_execution_seconds=avg_exec,
        repair_attempted_tasks=repair_attempted_tasks,
        repair_succeeded_tasks=repair_succeeded_tasks,
        repair_success_rate=_rate(repair_succeeded_tasks, repair_attempted_tasks),
        total_prompt_tokens=prompt_tokens,
        total_completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        estimated_cost_total_usd=total_cost,
        estimated_cost_per_task_usd=cost_per_task,
    )

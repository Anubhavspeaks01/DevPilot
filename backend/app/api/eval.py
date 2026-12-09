"""Evaluation dataset and real-run metrics endpoints."""

from eval.dataset import BENCHMARK_ISSUES
from eval.metrics import compute_evaluation_metrics
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database.session import get_db

router = APIRouter(prefix="/eval", tags=["Evaluation"])


class BenchmarkIssueOut(BaseModel):
    """Serialized benchmark dataset issue."""

    id: str
    repository_url: str
    issue_number: int
    title: str
    description: str
    category: str
    expected_files: list[str]


class EvaluationMetricsOut(BaseModel):
    """Metrics derived strictly from actual task executions."""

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


@router.get("/dataset", response_model=list[BenchmarkIssueOut], summary="List benchmark issues")
def list_benchmark_dataset() -> list[BenchmarkIssueOut]:
    """Return the sample GitHub issues dataset used for DevPilot evaluation."""
    return [
        BenchmarkIssueOut(
            id=item.id,
            repository_url=item.repository_url,
            issue_number=item.issue_number,
            title=item.title,
            description=item.description,
            category=item.category,
            expected_files=item.expected_files,
        )
        for item in BENCHMARK_ISSUES
    ]


@router.get("/metrics", response_model=EvaluationMetricsOut, summary="Get real-run metrics")
def get_evaluation_metrics(db: Session = Depends(get_db)) -> EvaluationMetricsOut:
    """Compute and return evaluation metrics from actual executed tasks in the database."""
    metrics = compute_evaluation_metrics(db)
    return EvaluationMetricsOut(**metrics.to_dict())

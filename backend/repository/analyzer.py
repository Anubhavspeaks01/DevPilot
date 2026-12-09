"""Repository Analyzer orchestrating cloning, static inspection, and relevant-file retrieval."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

from repository.clone import RepositoryCloner
from repository.code_search import RetrievedFile, build_import_graph, retrieve_relevant_files
from repository.file_tree import RepoStructureSummary, inspect_repository_structure

logger = get_logger(__name__)

_PROMPT_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(system|developer)\s+(prompt|instructions)", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
    re.compile(r"</?untrusted_data[^>]*>", re.IGNORECASE),
]


def sanitize_untrusted_text(text: str, *, source: str, max_chars: int = 8000) -> str:
    """Wrap untrusted repository or issue text in explicit delimiters and neutralize tag escapes."""
    cleaned = text[:max_chars]
    injection_flagged = False
    for pattern in _PROMPT_INJECTION_PATTERNS:
        if pattern.search(cleaned):
            injection_flagged = True
            cleaned = pattern.sub("[FILTERED_UNTRUSTED_DIRECTIVE]", cleaned)

    if injection_flagged:
        logger.warning("prompt_injection_pattern_sanitized", source=source)

    return f'<untrusted_data source="{source}">\n{cleaned}\n</untrusted_data>'


@dataclass(slots=True)
class RepositoryAnalysisResult:
    """Complete repository analysis output consumed by Planner and Coding agents."""

    workspace_path: Path
    structure: RepoStructureSummary
    import_graph: dict[str, list[str]] = field(default_factory=dict)
    relevant_files: list[RetrievedFile] = field(default_factory=list)

    def to_prompt_context(self) -> dict[str, Any]:
        """Serialize compact, prompt-safe repository context without sending the whole repo."""
        return {
            "languages": self.structure.languages,
            "frameworks": self.structure.frameworks,
            "dependencies": self.structure.dependencies[:40],
            "entry_points": self.structure.entry_points,
            "test_directories": self.structure.test_directories,
            "test_files": self.structure.test_files[:20],
            "file_tree": self.structure.file_tree,
            "relevant_files": [
                {
                    "file_path": rf.file_path,
                    "score": rf.score,
                    "reasons": rf.reasons,
                    "imports": rf.imports,
                    "content": sanitize_untrusted_text(
                        rf.content, source=f"repo_file:{rf.file_path}"
                    ),
                }
                for rf in self.relevant_files
            ],
        }


class RepositoryAnalyzer:
    """Clones and analyzes a repository to extract architecture metadata and relevant files."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.cloner = RepositoryCloner(workspace_root)

    def analyze_workspace(
        self,
        workspace_path: Path,
        *,
        issue_title: str,
        issue_description: str,
        max_relevant_files: int = 8,
    ) -> RepositoryAnalysisResult:
        """Run static analysis and relevant-file retrieval on an existing workspace."""
        structure = inspect_repository_structure(workspace_path)
        import_graph = build_import_graph(workspace_path, structure.files)
        relevant = retrieve_relevant_files(
            workspace_path,
            structure.files,
            import_graph,
            structure.test_files,
            issue_title,
            issue_description,
            max_files=max_relevant_files,
        )

        logger.info(
            "repository_analyzed",
            total_files=len(structure.files),
            languages=list(structure.languages.keys()),
            frameworks=structure.frameworks,
            relevant_count=len(relevant),
        )
        return RepositoryAnalysisResult(
            workspace_path=workspace_path,
            structure=structure,
            import_graph=import_graph,
            relevant_files=relevant,
        )

    def clone_and_analyze(
        self,
        *,
        repository_url: str,
        task_id: str,
        issue_title: str,
        issue_description: str,
        branch: str | None = None,
        access_token: str | None = None,
        max_relevant_files: int = 8,
    ) -> RepositoryAnalysisResult:
        """Clone repository safely and run RepositoryAnalyzer."""
        workspace = self.cloner.clone(
            repository_url,
            task_id,
            branch=branch,
            access_token=access_token,
        )
        return self.analyze_workspace(
            workspace,
            issue_title=issue_title,
            issue_description=issue_description,
            max_relevant_files=max_relevant_files,
        )

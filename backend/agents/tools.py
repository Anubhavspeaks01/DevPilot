"""Controlled workspace tools for the Coding Agent with strict path sandboxing."""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.exceptions import ValidationError
from repository.clone import resolve_safe_path
from repository.code_search import search_code as repo_search_code
from repository.file_tree import collect_repo_files

from agents.llm import ToolSpec


@dataclass(slots=True)
class FileChangeRecord:
    """Tracked modification performed inside the task workspace."""

    file_path: str
    change_type: str
    diff: str


class WorkspaceTools:
    """Strictly workspace-scoped file inspection and editing tools."""

    def __init__(self, workspace_root: str | Path) -> None:
        self.workspace_root = Path(workspace_root).resolve()
        self._touched_files: dict[str, str] = {}

    def _safe_file_path(self, relative_path: str) -> Path:
        if not relative_path or relative_path.startswith("/") or relative_path.startswith("\\"):
            raise ValidationError("Tool paths must be relative to the workspace root")
        norm_parts = Path(relative_path).parts
        if ".git" in norm_parts:
            raise ValidationError("Access to .git metadata is prohibited")
        return resolve_safe_path(self.workspace_root, relative_path)

    def list_files(self, directory: str = ".") -> list[str]:
        """List non-ignored files within the workspace or a subdirectory."""
        target = self.workspace_root if directory in {"", "."} else self._safe_file_path(directory)
        if not target.is_dir():
            raise ValidationError(f"Directory does not exist: {directory}")
        all_files = collect_repo_files(self.workspace_root)
        if directory in {"", "."}:
            return all_files
        prefix = target.relative_to(self.workspace_root).as_posix().rstrip("/") + "/"
        return [f for f in all_files if f.startswith(prefix)]

    def read_file(self, file_path: str, start_line: int = 1, end_line: int = 250) -> str:
        """Read a bounded line range from a file inside the workspace."""
        target = self._safe_file_path(file_path)
        if not target.is_file():
            raise ValidationError(f"File not found: {file_path}")
        lines = target.read_text(encoding="utf-8", errors="ignore").splitlines()
        start = max(1, start_line)
        end = min(len(lines), max(start, end_line))
        numbered = [f"{idx}: {lines[idx - 1]}" for idx in range(start, end + 1)]
        return "\n".join(numbered)

    def search_code(self, query: str) -> list[dict[str, Any]]:
        """Search workspace files for a text pattern."""
        files = collect_repo_files(self.workspace_root)
        matches = repo_search_code(self.workspace_root, files, query, max_matches=40)
        return [
            {
                "file_path": m.file_path,
                "line_number": m.line_number,
                "line_text": m.line_text,
            }
            for m in matches
        ]

    def write_file(self, file_path: str, content: str) -> str:
        """Create or overwrite a file inside the workspace."""
        target = self._safe_file_path(file_path)
        existed = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        rel = target.relative_to(self.workspace_root).as_posix()
        self._touched_files.setdefault(rel, "modified" if existed else "added")
        return f"{'Updated' if existed else 'Created'} {rel} ({len(content)} chars)"

    def edit_file(self, file_path: str, target: str, replacement: str) -> str:
        """Replace an exact snippet in an existing workspace file."""
        resolved = self._safe_file_path(file_path)
        if not resolved.is_file():
            raise ValidationError(f"File not found: {file_path}")
        original = resolved.read_text(encoding="utf-8")
        occurrences = original.count(target)
        if occurrences == 0:
            raise ValidationError(f"Target snippet not found in {file_path}")
        if occurrences > 1:
            raise ValidationError(
                f"Target snippet matched {occurrences} times in {file_path}; provide more context"
            )
        updated = original.replace(target, replacement, 1)
        resolved.write_text(updated, encoding="utf-8")
        rel = resolved.relative_to(self.workspace_root).as_posix()
        self._touched_files.setdefault(rel, "modified")
        return f"Edited {rel}"

    def inspect_diff(self, file_path: str | None = None) -> str:
        """Inspect git unified diff for all changes or a specific file."""
        cmd = ["git", "diff", "--no-color"]
        if file_path:
            safe = self._safe_file_path(file_path)
            rel = safe.relative_to(self.workspace_root).as_posix()
            cmd.extend(["--", rel])
        proc = subprocess.run(
            cmd,
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        diff_parts = [proc.stdout.strip()] if proc.stdout.strip() else []

        # Include untracked newly added files if not yet staged.
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        for line in status_proc.stdout.splitlines():
            if line.startswith("?? "):
                rel = line[3:].strip()
                if file_path and rel != file_path:
                    continue
                content = (self.workspace_root / rel).read_text(encoding="utf-8", errors="ignore")
                added_lines = "\n".join(f"+{ln}" for ln in content.splitlines())
                diff_parts.append(f"--- /dev/null\n+++ b/{rel}\n{added_lines}")

        return "\n\n".join(diff_parts) or "No changes detected."

    def collect_change_records(self) -> list[FileChangeRecord]:
        """Return structured per-file diff records for all modified/added files."""
        status_proc = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=self.workspace_root,
            capture_output=True,
            text=True,
            check=False,
        )
        records: list[FileChangeRecord] = []
        seen: set[str] = set()
        for line in status_proc.stdout.splitlines():
            if len(line) < 4:
                continue
            code = line[:2]
            rel = line[3:].strip()
            if rel in seen:
                continue
            seen.add(rel)
            if "?" in code or "A" in code:
                change_type = "added"
            elif "D" in code:
                change_type = "deleted"
            else:
                change_type = "modified"
            records.append(
                FileChangeRecord(
                    file_path=rel,
                    change_type=change_type,
                    diff=self.inspect_diff(rel),
                )
            )
        return records

    def tool_specs(self) -> list[ToolSpec]:
        """Return provider-neutral JSON schemas for the controlled toolset."""
        return [
            ToolSpec(
                name="list_files",
                description="List files in the repository workspace or a subdirectory.",
                parameters={
                    "type": "object",
                    "properties": {
                        "directory": {"type": "string", "description": "Relative directory path"}
                    },
                },
            ),
            ToolSpec(
                name="read_file",
                description="Read lines from a file inside the workspace.",
                parameters={
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                        "start_line": {"type": "integer"},
                        "end_line": {"type": "integer"},
                    },
                    "required": ["file_path"],
                },
            ),
            ToolSpec(
                name="search_code",
                description="Search repository source files for a text query.",
                parameters={
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                },
            ),
            ToolSpec(
                name="write_file",
                description="Create or overwrite a file in the workspace.",
                parameters={
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["file_path", "content"],
                },
            ),
            ToolSpec(
                name="edit_file",
                description="Replace a unique target text block in an existing workspace file.",
                parameters={
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                        "target": {"type": "string"},
                        "replacement": {"type": "string"},
                    },
                    "required": ["file_path", "target", "replacement"],
                },
            ),
            ToolSpec(
                name="inspect_diff",
                description="Inspect the current unified git diff in the workspace.",
                parameters={
                    "type": "object",
                    "properties": {"file_path": {"type": "string"}},
                },
            ),
        ]

    def dispatch(self, name: str, arguments: dict[str, Any]) -> str:
        """Execute a named workspace tool safely and return JSON-serialized output."""
        try:
            if name == "list_files":
                return json.dumps(self.list_files(arguments.get("directory", ".")))
            if name == "read_file":
                return self.read_file(
                    arguments["file_path"],
                    int(arguments.get("start_line", 1)),
                    int(arguments.get("end_line", 250)),
                )
            if name == "search_code":
                return json.dumps(self.search_code(arguments["query"]))
            if name == "write_file":
                return self.write_file(arguments["file_path"], arguments["content"])
            if name == "edit_file":
                return self.edit_file(
                    arguments["file_path"],
                    arguments["target"],
                    arguments["replacement"],
                )
            if name == "inspect_diff":
                return self.inspect_diff(arguments.get("file_path"))
            return json.dumps({"error": f"Unknown tool: {name}"})
        except Exception as exc:
            return json.dumps({"error": str(exc)})

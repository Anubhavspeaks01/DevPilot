"""Repository file tree, language, dependency, entry point, and test directory detection."""

import json
import os
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

IGNORED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".next",
    "dist",
    "build",
    "coverage",
    ".mypy_cache",
}

EXTENSION_TO_LANGUAGE = {
    ".py": "Python",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".java": "Java",
    ".rb": "Ruby",
    ".sql": "SQL",
}

KNOWN_ENTRY_POINTS = {
    "main.py",
    "app.py",
    "server.py",
    "manage.py",
    "wsgi.py",
    "asgi.py",
    "app/main.py",
    "src/main.py",
    "src/app.py",
    "index.ts",
    "index.js",
    "src/index.ts",
    "src/index.js",
    "src/server.ts",
    "app/page.tsx",
    "src/app/page.tsx",
}

KNOWN_FRAMEWORKS = {
    "fastapi": "FastAPI",
    "django": "Django",
    "flask": "Flask",
    "sqlalchemy": "SQLAlchemy",
    "pydantic": "Pydantic",
    "pytest": "Pytest",
    "langgraph": "LangGraph",
    "next": "Next.js",
    "react": "React",
    "express": "Express",
    "vitest": "Vitest",
    "jest": "Jest",
    "tailwindcss": "Tailwind CSS",
}


@dataclass(slots=True)
class RepoStructureSummary:
    """Structural overview of a cloned repository."""

    files: list[str] = field(default_factory=list)
    file_tree: str = ""
    languages: dict[str, int] = field(default_factory=dict)
    dependencies: list[str] = field(default_factory=list)
    frameworks: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    test_directories: list[str] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)


def collect_repo_files(repo_root: Path, max_files: int = 2000) -> list[str]:
    """Walk repo_root safely, skipping ignored directories and escaping symlinks."""
    root_resolved = repo_root.resolve()
    collected: list[str] = []

    for dirpath, dirnames, filenames in os.walk(root_resolved, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        current_dir = Path(dirpath)
        for filename in sorted(filenames):
            full_path = current_dir / filename
            if full_path.is_symlink():
                try:
                    resolved = full_path.resolve()
                    if root_resolved not in resolved.parents:
                        continue
                except OSError:
                    continue
            rel = full_path.relative_to(root_resolved).as_posix()
            collected.append(rel)
            if len(collected) >= max_files:
                return collected
    return collected


def build_file_tree(files: list[str], max_lines: int = 250) -> str:
    """Render a compact ASCII file tree from relative file paths."""
    lines = [f"- {path}" for path in files[:max_lines]]
    if len(files) > max_lines:
        lines.append(f"... ({len(files) - max_lines} more files truncated)")
    return "\n".join(lines)


def _extract_python_dependencies(repo_root: Path) -> list[str]:
    deps: list[str] = []
    pyproject_path = repo_root / "pyproject.toml"
    if pyproject_path.is_file():
        try:
            data = tomllib.loads(pyproject_path.read_text(encoding="utf-8"))
            project = data.get("project", {})
            for spec in project.get("dependencies", []):
                name = str(spec).split(">=")[0].split("==")[0].split("[")[0].strip()
                if name:
                    deps.append(name)
            for group_deps in project.get("optional-dependencies", {}).values():
                for spec in group_deps:
                    name = str(spec).split(">=")[0].split("==")[0].split("[")[0].strip()
                    if name:
                        deps.append(name)
        except Exception:
            pass

    for req_name in ("requirements.txt", "requirements-dev.txt"):
        req_path = repo_root / req_name
        if req_path.is_file():
            for line in req_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                cleaned = line.strip()
                if not cleaned or cleaned.startswith("#") or cleaned.startswith("-"):
                    continue
                name = cleaned.split(">=")[0].split("==")[0].split("[")[0].strip()
                if name:
                    deps.append(name)
    return deps


def _extract_node_dependencies(repo_root: Path) -> list[str]:
    deps: list[str] = []
    for pkg_path in (repo_root / "package.json", repo_root / "frontend" / "package.json"):
        if not pkg_path.is_file():
            continue
        try:
            data = json.loads(pkg_path.read_text(encoding="utf-8"))
            for section in ("dependencies", "devDependencies"):
                for pkg_name in data.get(section, {}):
                    deps.append(str(pkg_name))
        except Exception:
            pass
    return deps


def inspect_repository_structure(repo_root: Path) -> RepoStructureSummary:
    """Analyze file tree, languages, dependencies, frameworks, entry points, and tests."""
    files = collect_repo_files(repo_root)
    lang_counts: Counter[str] = Counter()
    entry_points: list[str] = []
    test_dirs: set[str] = set()
    test_files: list[str] = []

    for rel in files:
        path_obj = Path(rel)
        ext = path_obj.suffix.lower()
        if ext in EXTENSION_TO_LANGUAGE:
            lang_counts[EXTENSION_TO_LANGUAGE[ext]] += 1

        if rel in KNOWN_ENTRY_POINTS:
            entry_points.append(rel)

        parts = path_obj.parts
        name = path_obj.name
        is_test_dir = any(p in {"tests", "test", "__tests__"} for p in parts[:-1])
        is_test_file = (
            name.startswith("test_")
            or name.endswith("_test.py")
            or ".test." in name
            or ".spec." in name
        )
        if is_test_dir:
            for idx, part in enumerate(parts[:-1]):
                if part in {"tests", "test", "__tests__"}:
                    test_dirs.add("/".join(parts[: idx + 1]))
        if is_test_dir or is_test_file:
            test_files.append(rel)

    raw_deps = _extract_python_dependencies(repo_root) + _extract_node_dependencies(repo_root)
    seen: set[str] = set()
    dependencies: list[str] = []
    for dep in raw_deps:
        low = dep.lower()
        if low not in seen:
            seen.add(low)
            dependencies.append(dep)

    frameworks = sorted(
        {
            KNOWN_FRAMEWORKS[dep.lower()]
            for dep in dependencies
            if dep.lower() in KNOWN_FRAMEWORKS
        }
    )

    return RepoStructureSummary(
        files=files,
        file_tree=build_file_tree(files),
        languages=dict(lang_counts.most_common()),
        dependencies=dependencies,
        frameworks=frameworks,
        entry_points=sorted(entry_points),
        test_directories=sorted(test_dirs),
        test_files=sorted(test_files),
    )

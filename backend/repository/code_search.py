"""Import graph analysis, keyword code search, and relevant-file retrieval."""

import ast
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "when",
    "that",
    "this",
    "from",
    "into",
    "missing",
    "currently",
    "returns",
    "return",
    "should",
    "expected",
    "behavior",
    "ensure",
    "existing",
    "appropriate",
    "broken",
    "internal",
    "server",
    "error",
    "issue",
    "field",
    "http",
}

_JS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[^'"]*from\s+)?['"]([^'"]+)['"]|require\(['"]([^'"]+)['"]\)"""
)


@dataclass(slots=True)
class CodeMatch:
    """Single search hit inside a repository file."""

    file_path: str
    line_number: int
    line_text: str


@dataclass(slots=True)
class RetrievedFile:
    """Relevant source or test file selected for downstream planning/coding."""

    file_path: str
    score: float
    reasons: list[str] = field(default_factory=list)
    imports: list[str] = field(default_factory=list)
    content: str = ""


def _resolve_python_module(module_name: str, file_set: set[str]) -> str | None:
    if not module_name:
        return None
    parts = module_name.split(".")
    candidates = [
        "/".join(parts) + ".py",
        "/".join(parts) + "/__init__.py",
    ]
    # Also support repos rooted under backend/ or src/
    for prefix in ("backend/", "src/"):
        candidates.append(prefix + "/".join(parts) + ".py")
        candidates.append(prefix + "/".join(parts) + "/__init__.py")
    for cand in candidates:
        if cand in file_set:
            return cand
    return None


def _resolve_js_import(importer: str, target: str, file_set: set[str]) -> str | None:
    if not target.startswith("."):
        return None
    base_dir = Path(importer).parent
    joined = (base_dir / target).as_posix()
    normalized = Path(joined).as_posix()
    for ext in ("", ".ts", ".tsx", ".js", ".jsx", "/index.ts", "/index.tsx", "/index.js"):
        cand = normalized + ext
        if cand in file_set:
            return cand
    return None


def build_import_graph(repo_root: Path, files: list[str]) -> dict[str, list[str]]:
    """Build a mapping from each internal source file to the internal files it imports."""
    file_set = set(files)
    graph: dict[str, list[str]] = defaultdict(list)

    for rel in files:
        full_path = repo_root / rel
        if not full_path.is_file():
            continue
        suffix = Path(rel).suffix.lower()
        targets: set[str] = set()

        if suffix == ".py":
            try:
                source = full_path.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(source)
            except (SyntaxError, OSError):
                continue
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        resolved = _resolve_python_module(alias.name, file_set)
                        if resolved and resolved != rel:
                            targets.add(resolved)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    resolved = _resolve_python_module(node.module, file_set)
                    if resolved and resolved != rel:
                        targets.add(resolved)

        elif suffix in {".ts", ".tsx", ".js", ".jsx"}:
            try:
                source = full_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for match in _JS_IMPORT_RE.finditer(source):
                raw_target = match.group(1) or match.group(2)
                if raw_target:
                    resolved = _resolve_js_import(rel, raw_target, file_set)
                    if resolved and resolved != rel:
                        targets.add(resolved)

        if targets:
            graph[rel] = sorted(targets)

    return dict(graph)


def extract_issue_keywords(issue_title: str, issue_description: str) -> list[str]:
    """Extract ranked search keywords and identifiers from an issue title and description."""
    combined = f"{issue_title} {issue_description}"
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_/-]{2,}", combined)
    seen: set[str] = set()
    keywords: list[str] = []
    for raw in tokens:
        for part in re.split(r"[/_-]+", raw):
            low = part.lower()
            if len(low) < 3 or low in _STOPWORDS or low in seen:
                continue
            seen.add(low)
            keywords.append(low)
    return keywords[:20]


def search_code(
    repo_root: Path,
    files: list[str],
    query: str,
    *,
    max_matches: int = 50,
) -> list[CodeMatch]:
    """Search repository text files for case-insensitive occurrences of query."""
    needle = query.strip().lower()
    if not needle:
        return []

    matches: list[CodeMatch] = []
    for rel in files:
        full_path = repo_root / rel
        if not full_path.is_file():
            continue
        try:
            text = full_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if needle in line.lower():
                matches.append(
                    CodeMatch(
                        file_path=rel,
                        line_number=idx,
                        line_text=line.strip()[:200],
                    )
                )
                if len(matches) >= max_matches:
                    return matches
    return matches


def retrieve_relevant_files(
    repo_root: Path,
    files: list[str],
    import_graph: dict[str, list[str]],
    test_files: list[str],
    issue_title: str,
    issue_description: str,
    *,
    max_files: int = 8,
    max_chars_per_file: int = 6000,
) -> list[RetrievedFile]:
    """Rank and retrieve files relevant to the issue using path, keyword, and import signals."""
    keywords = extract_issue_keywords(issue_title, issue_description)
    title_keywords = set(extract_issue_keywords(issue_title, ""))
    scores: dict[str, float] = defaultdict(float)
    reasons: dict[str, list[str]] = defaultdict(list)

    # Reverse import index so files imported by matched files also surface.
    reverse_graph: dict[str, list[str]] = defaultdict(list)
    for src, targets in import_graph.items():
        for tgt in targets:
            reverse_graph[tgt].append(src)

    for rel in files:
        rel_lower = rel.lower()
        for kw in keywords:
            if kw in rel_lower:
                weight = 4.0 if kw in title_keywords else 2.5
                scores[rel] += weight
                reasons[rel].append(f"path matches '{kw}'")

        full_path = repo_root / rel
        if not full_path.is_file():
            continue
        try:
            if full_path.stat().st_size > 200_000:
                continue
            content = full_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        content_lower = content.lower()
        for kw in keywords:
            count = content_lower.count(kw)
            if count > 0:
                weight = (2.0 if kw in title_keywords else 1.0) * min(count, 5)
                scores[rel] += weight
                reasons[rel].append(f"content matches '{kw}' ({count}x)")

    # Import graph propagation from top-scoring source files.
    top_seeds = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:5]
    test_set = set(test_files)
    for seed_file, seed_score in top_seeds:
        if seed_score <= 0:
            continue
        for imported in import_graph.get(seed_file, []):
            scores[imported] += seed_score * 0.4
            reasons[imported].append(f"imported by {seed_file}")
        for importer in reverse_graph.get(seed_file, []):
            boost = 0.55 if importer in test_set else 0.3
            scores[importer] += seed_score * boost
            reasons[importer].append(
                f"tests {seed_file}" if importer in test_set else f"imports {seed_file}"
            )

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:max_files]
    results: list[RetrievedFile] = []
    for rel, score in ranked:
        if score <= 0:
            continue
        content = (repo_root / rel).read_text(encoding="utf-8", errors="ignore")
        if len(content) > max_chars_per_file:
            content = content[:max_chars_per_file] + "\n... [truncated]"
        dedup_reasons = list(dict.fromkeys(reasons[rel]))[:5]
        results.append(
            RetrievedFile(
                file_path=rel,
                score=round(score, 2),
                reasons=dedup_reasons,
                imports=import_graph.get(rel, []),
                content=content,
            )
        )
    return results

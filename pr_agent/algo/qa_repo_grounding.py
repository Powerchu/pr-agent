"""On-demand repository file grounding for interactive PR Q&A (/ask)."""

from __future__ import annotations

import posixpath
import re
from typing import Iterable

_EXPLICIT_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_./:-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.[A-Za-z0-9]{1,10})(?![A-Za-z0-9_/-])"
)
_PY_FROM_IMPORT_RE = re.compile(r"^\+\s*from\s+([A-Za-z0-9_.]+)\s+import\b", re.MULTILINE)
_JS_REL_IMPORT_RE = re.compile(r"""^\+.*\bfrom\s+['"](\.\.?/[^'"]+)['"]""", re.MULTILINE)
_CODE_EXTENSIONS = (".py", ".ts", ".tsx", ".js", ".jsx")


def _normalize_safe_relpath(raw_path: str) -> str | None:
    if not raw_path or raw_path.startswith(("/", "\\", "~")) or ":" in raw_path.split("/")[0]:
        return None
    norm = posixpath.normpath(raw_path.replace("\\", "/"))
    if norm in ("", ".") or norm.startswith("../") or norm == ".." or norm.startswith("/"):
        return None
    return norm


def extract_referenced_paths(question: str, diff_files: Iterable[object]) -> list[str]:
    """Return safe repo-relative file paths outside the PR diff referenced by question or added imports."""
    diff_list = list(diff_files or ())
    diff_names = {
        _normalize_safe_relpath(getattr(f, "filename", "") or "")
        for f in diff_list
        if getattr(f, "filename", None)
    }
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(path: str | None) -> None:
        norm = _normalize_safe_relpath(path or "")
        if not norm or norm in diff_names or norm in seen:
            return
        seen.add(norm)
        candidates.append(norm)

    for match in _EXPLICIT_PATH_RE.findall(question or ""):
        _add(match)

    for file_info in diff_list:
        filename = getattr(file_info, "filename", None) or ""
        patch = getattr(file_info, "patch", None) or ""
        if not filename or not patch:
            continue
        file_dir = posixpath.dirname(filename.replace("\\", "/"))
        for mod in _PY_FROM_IMPORT_RE.findall(patch):
            if mod.startswith("."):
                continue
            mod_path = mod.replace(".", "/")
            _add(f"{mod_path}.py")
            _add(f"{mod_path}/__init__.py")
        for rel in _JS_REL_IMPORT_RE.findall(patch):
            joined = posixpath.normpath(posixpath.join(file_dir, rel))
            if "." in posixpath.basename(joined):
                _add(joined)
            else:
                for ext in _CODE_EXTENSIONS:
                    _add(f"{joined}{ext}")

    return candidates


def _get_head_ref(git_provider) -> str | None:
    for attr in ("get_pr_head_sha",):
        fn = getattr(git_provider, attr, None)
        if callable(fn):
            try:
                sha = fn()
                if sha:
                    return sha
            except Exception:
                pass
    pr = getattr(git_provider, "pr", None)
    head = getattr(pr, "head", None)
    return getattr(head, "sha", None) or getattr(head, "ref", None)


def build_qa_repo_grounding(
    git_provider,
    question: str,
    diff_files: Iterable[object],
    max_files: int = 5,
    max_lines: int = 400,
) -> str:
    """Fetch bounded non-diff repository files referenced by the question or diff imports."""
    fetcher = getattr(git_provider, "get_pr_file_content", None)
    if not callable(fetcher) or max_files <= 0 or max_lines <= 0:
        return ""

    head_ref = _get_head_ref(git_provider)
    candidates = extract_referenced_paths(question, diff_files)
    if not candidates:
        return ""

    sections: list[str] = []
    for path in candidates:
        if len(sections) >= max_files:
            break
        try:
            content = fetcher(path, head_ref)
        except Exception:
            continue
        if isinstance(content, bytes):
            content = content.decode("utf-8", errors="replace")
        if not isinstance(content, str) or not content.strip():
            continue
        lines = content.splitlines()
        clipped = "\n".join(lines[:max_lines])
        if len(lines) > max_lines:
            clipped += f"\n...(truncated at {max_lines} of {len(lines)} lines)"
        sections.append(f"#### `{path}`\n```text\n{clipped}\n```")

    return "\n\n".join(sections)

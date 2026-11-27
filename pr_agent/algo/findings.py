"""Shared internal representation for review findings."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from pr_agent.algo.utils import _as_line

_SUGGESTION_FENCE_RE = re.compile(r"```[ \t]*suggestion\b", re.IGNORECASE)

SEVERITY_BADGES = {
    "critical": "🔴 Critical",
    "warning": "🟠 Warning",
    "info": "⚪ Info",
}
SEVERITY_RANK = {"critical": 0, "warning": 1, "info": 2}


def normalize_severity(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower()
    mapping = {
        "critical": "critical",
        "red": "critical",
        "high": "critical",
        "blocker": "critical",
        "bug": "critical",
        "security": "critical",
        "warning": "warning",
        "warn": "warning",
        "orange": "warning",
        "medium": "warning",
        "info": "info",
        "gray": "info",
        "grey": "info",
        "low": "info",
        "nit": "info",
        "minor": "info",
    }
    return mapping.get(cleaned)


@dataclass(frozen=True)
class Finding:
    path: str
    body: str
    line_start: int | None = None
    line_end: int | None = None
    header: str | None = None
    label: str | None = None
    existing_code: str | None = None
    improved_code: str | None = None
    score: int | float | str | None = None
    confidence: int | None = None
    reply: str | None = None
    severity: str | None = None

    @property
    def severity_rank(self) -> int:
        return SEVERITY_RANK.get(self.severity or "", 3)

    @property
    def rendered_body(self) -> str:
        badge = SEVERITY_BADGES.get(self.severity or "")
        if badge and self.header:
            return f"{badge} — **{self.header}**\n\n{self.body}"
        if badge:
            return f"{badge}\n\n{self.body}"
        if self.header:
            return f"**{self.header}**\n\n{self.body}"
        return self.body

    @classmethod
    def from_review_issue(cls, issue: object) -> Finding | None:
        if not isinstance(issue, Mapping):
            return None
        path = str(issue.get("relevant_file") or issue.get("path") or "").strip()
        body = _SUGGESTION_FENCE_RE.sub(
            "```text", str(issue.get("issue_content") or issue.get("body") or "").strip()
        )
        header = str(issue.get("issue_header") or "").strip()
        if header.lower() == "possible bug":
            header = "Possible Issue"
        if not path or not body:
            return None

        start = _as_line(issue.get("start_line"))
        end = (_as_line(issue.get("end_line")) or start) if start is not None else None
        confidence = issue.get("confidence")
        if isinstance(confidence, bool) or not isinstance(confidence, int):
            confidence = None
        existing_code = issue.get("existing_code")
        improved_code = issue.get("improved_code")
        severity = normalize_severity(issue.get("severity"))
        return cls(
            path=path,
            body=body,
            line_start=start,
            line_end=end,
            header=header or None,
            existing_code=existing_code if isinstance(existing_code, str) else None,
            improved_code=improved_code if isinstance(improved_code, str) else None,
            confidence=confidence,
            severity=severity,
        )


    def to_inline_comment(
        self,
        body: str,
        *,
        fallback_to_pr_comment: bool | None = None,
        original_suggestion: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        comment = {
            "body": body,
            "relevant_file": self.path,
            "relevant_lines_start": self.line_start,
            "relevant_lines_end": self.line_end,
        }
        if fallback_to_pr_comment is not None:
            comment["fallback_to_pr_comment"] = fallback_to_pr_comment
        if original_suggestion is not None:
            comment["original_suggestion"] = original_suggestion
        return comment

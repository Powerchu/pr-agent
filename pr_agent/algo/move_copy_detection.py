"""Deterministic cross-file and intra-file move & copy detection from PR unified diffs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Iterable, Literal

_HUNK_HEADER_RE = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class _DiffBlock:
    filename: str
    start_line: int
    end_line: int
    raw_lines: tuple[str, ...]
    norm_lines: tuple[str, ...]

    @property
    def normalized_text(self) -> str:
        return "\n".join(self.norm_lines)


@dataclass(frozen=True)
class MoveCopyMatch:
    kind: Literal["moved", "moved_modified", "copied"]
    source_file: str
    source_start: int
    source_end: int
    target_file: str
    target_start: int
    target_end: int
    line_count: int
    similarity: float
    changed_lines: int = 0


def _flush_block(
    out: list[_DiffBlock],
    filename: str,
    buf: list[tuple[int, str]],
    min_lines: int,
) -> None:
    if not buf:
        return
    norm = tuple(text.strip() for _, text in buf if text.strip())
    if len(norm) >= min_lines:
        out.append(
            _DiffBlock(
                filename=filename,
                start_line=buf[0][0],
                end_line=buf[-1][0],
                raw_lines=tuple(text for _, text in buf),
                norm_lines=norm,
            )
        )
    buf.clear()


def _extract_blocks(
    diff_files: Iterable[object], min_lines: int
) -> tuple[list[_DiffBlock], list[_DiffBlock]]:
    removed_blocks: list[_DiffBlock] = []
    added_blocks: list[_DiffBlock] = []

    for file_info in diff_files or ():
        filename = getattr(file_info, "filename", None) or ""
        patch = getattr(file_info, "patch", None) or ""
        if not filename or not patch:
            continue

        old_line = 0
        new_line = 0
        rem_buf: list[tuple[int, str]] = []
        add_buf: list[tuple[int, str]] = []

        for line in patch.splitlines():
            hunk_match = _HUNK_HEADER_RE.match(line)
            if hunk_match:
                _flush_block(removed_blocks, filename, rem_buf, min_lines)
                _flush_block(added_blocks, filename, add_buf, min_lines)
                old_line = int(hunk_match.group(1))
                new_line = int(hunk_match.group(2))
                continue

            if line.startswith("-") and not line.startswith("---"):
                _flush_block(added_blocks, filename, add_buf, min_lines)
                rem_buf.append((old_line, line[1:]))
                old_line += 1
            elif line.startswith("+") and not line.startswith("+++"):
                _flush_block(removed_blocks, filename, rem_buf, min_lines)
                add_buf.append((new_line, line[1:]))
                new_line += 1
            elif line.startswith("\\"):
                continue
            else:
                _flush_block(removed_blocks, filename, rem_buf, min_lines)
                _flush_block(added_blocks, filename, add_buf, min_lines)
                old_line += 1
                new_line += 1

        _flush_block(removed_blocks, filename, rem_buf, min_lines)
        _flush_block(added_blocks, filename, add_buf, min_lines)

    return removed_blocks, added_blocks


def _is_in_place_edit(rem: _DiffBlock, add: _DiffBlock) -> bool:
    if rem.filename != add.filename:
        return False
    # Adjacent or overlapping line ranges in the same file represent an in-place rewrite, not a move.
    return not (add.end_line + 3 < rem.start_line or rem.end_line + 3 < add.start_line)


def _count_changed_lines(rem: _DiffBlock, add: _DiffBlock) -> int:
    matcher = SequenceMatcher(None, rem.norm_lines, add.norm_lines, autojunk=False)
    changed = 0
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "equal":
            changed += max(i2 - i1, j2 - j1)
    return changed


def detect_moves_and_copies(
    diff_files: Iterable[object],
    min_lines: int = 4,
    similarity_threshold: float = 0.80,
) -> list[MoveCopyMatch]:
    """Detect moved, edited-move, and duplicated code blocks across PR diff hunks."""
    removed_blocks, added_blocks = _extract_blocks(diff_files, min_lines=min_lines)
    matches: list[MoveCopyMatch] = []
    used_removed: set[int] = set()
    matched_added: set[int] = set()

    # Pass 1: exact moves against removed blocks
    exact_removed: dict[str, list[int]] = {}
    for idx, rem in enumerate(removed_blocks):
        exact_removed.setdefault(rem.normalized_text, []).append(idx)

    for a_idx, add in enumerate(added_blocks):
        candidates = exact_removed.get(add.normalized_text, [])
        for r_idx in candidates:
            if r_idx in used_removed:
                continue
            rem = removed_blocks[r_idx]
            if _is_in_place_edit(rem, add):
                continue
            used_removed.add(r_idx)
            matched_added.add(a_idx)
            matches.append(
                MoveCopyMatch(
                    kind="moved",
                    source_file=rem.filename,
                    source_start=rem.start_line,
                    source_end=rem.end_line,
                    target_file=add.filename,
                    target_start=add.start_line,
                    target_end=add.end_line,
                    line_count=len(add.norm_lines),
                    similarity=1.0,
                    changed_lines=0,
                )
            )
            break

    # Pass 2: fuzzy moved+modified matches against remaining removed blocks
    for a_idx, add in enumerate(added_blocks):
        if a_idx in matched_added:
            continue
        best_r_idx: int | None = None
        best_ratio = 0.0
        for r_idx, rem in enumerate(removed_blocks):
            if r_idx in used_removed or _is_in_place_edit(rem, add):
                continue
            ratio = SequenceMatcher(None, rem.norm_lines, add.norm_lines, autojunk=False).ratio()
            if ratio >= similarity_threshold and ratio > best_ratio:
                best_ratio = ratio
                best_r_idx = r_idx
        if best_r_idx is not None:
            rem = removed_blocks[best_r_idx]
            used_removed.add(best_r_idx)
            matched_added.add(a_idx)
            matches.append(
                MoveCopyMatch(
                    kind="moved_modified",
                    source_file=rem.filename,
                    source_start=rem.start_line,
                    source_end=rem.end_line,
                    target_file=add.filename,
                    target_start=add.start_line,
                    target_end=add.end_line,
                    line_count=len(add.norm_lines),
                    similarity=round(best_ratio, 3),
                    changed_lines=_count_changed_lines(rem, add),
                )
            )

    # Pass 3: exact copies among added blocks
    seen_added: dict[str, _DiffBlock] = {}
    for a_idx, add in enumerate(added_blocks):
        if a_idx in matched_added:
            continue
        key = add.normalized_text
        first = seen_added.get(key)
        if first is None:
            seen_added[key] = add
            continue
        matches.append(
            MoveCopyMatch(
                kind="copied",
                source_file=first.filename,
                source_start=first.start_line,
                source_end=first.end_line,
                target_file=add.filename,
                target_start=add.start_line,
                target_end=add.end_line,
                line_count=len(add.norm_lines),
                similarity=1.0,
                changed_lines=0,
            )
        )

    return matches


def render_move_copy_markdown(matches: list[MoveCopyMatch]) -> str:
    """Render a concise Markdown summary table for /describe."""
    if not matches:
        return ""
    lines = [
        "### 📦 Moved & Copied Code",
        "",
        "| Type | Source | Destination | Lines | Details |",
        "| :--- | :--- | :--- | ---: | :--- |",
    ]
    kind_labels = {
        "moved": "Moved verbatim",
        "moved_modified": "Moved + modified",
        "copied": "Copied block",
    }
    for m in matches[:15]:
        src = f"`{m.source_file}#L{m.source_start}-L{m.source_end}`"
        dst = f"`{m.target_file}#L{m.target_start}-L{m.target_end}`"
        detail = (
            "Unchanged logic (safe to skim)"
            if m.kind == "moved"
            else (
                f"{int(round(m.similarity * 100))}% similar (~{m.changed_lines} line(s) edited)"
                if m.kind == "moved_modified"
                else "Duplicate logic introduced"
            )
        )
        lines.append(f"| {kind_labels[m.kind]} | {src} | {dst} | {m.line_count} | {detail} |")
    if len(matches) > 15:
        lines.append(f"\n*...and {len(matches) - 15} more moved/copied block(s).*")
    return "\n".join(lines) + "\n"


def render_move_copy_prompt_context(matches: list[MoveCopyMatch]) -> str:
    """Render compact guidance for /review so moved code isn't redundantly flagged."""
    if not matches:
        return ""
    lines = [
        "Deterministic copy & move detection found the following structural relocations in this PR:"
    ]
    for m in matches[:15]:
        src = f"{m.source_file}:L{m.source_start}-{m.source_end}"
        dst = f"{m.target_file}:L{m.target_start}-{m.target_end}"
        if m.kind == "moved":
            lines.append(f"- VERBATIM MOVE ({m.line_count} lines): `{src}` -> `{dst}` (unchanged; skip trivial restatements)")
        elif m.kind == "moved_modified":
            lines.append(
                f"- MODIFIED MOVE ({m.line_count} lines, {int(round(m.similarity * 100))}% match, "
                f"~{m.changed_lines} edited lines): `{src}` -> `{dst}` (focus review on the modified lines)"
            )
        else:
            lines.append(f"- COPIED BLOCK ({m.line_count} lines): `{src}` -> `{dst}` (note duplication if non-trivial)")
    return "\n".join(lines)

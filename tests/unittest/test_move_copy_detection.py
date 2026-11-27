from types import SimpleNamespace

from pr_agent.algo.move_copy_detection import (
    detect_moves_and_copies,
    render_move_copy_markdown,
    render_move_copy_prompt_context,
)


def test_detects_verbatim_cross_file_move():
    src = SimpleNamespace(
        filename="old_module.py",
        patch=(
            "@@ -10,6 +10,1 @@\n"
            " def keep():\n"
            "-def compute_score(x, y):\n"
            "-    total = x + y\n"
            "-    if total < 0:\n"
            "-        return 0\n"
            "-    return total\n"
        ),
    )
    dst = SimpleNamespace(
        filename="new_module.py",
        patch=(
            "@@ -1,0 +1,5 @@\n"
            "+    def compute_score(x, y):\n"
            "+        total = x + y\n"
            "+        if total < 0:\n"
            "+            return 0\n"
            "+        return total\n"
        ),
    )
    matches = detect_moves_and_copies([src, dst])
    assert len(matches) == 1
    m = matches[0]
    assert m.kind == "moved"
    assert m.source_file == "old_module.py"
    assert m.target_file == "new_module.py"
    assert m.line_count == 5
    assert m.similarity == 1.0
    md = render_move_copy_markdown(matches)
    assert "Moved verbatim" in md
    assert "old_module.py#L11-L15" in md
    assert "VERBATIM MOVE" in render_move_copy_prompt_context(matches)


def test_detects_modified_move_and_counts_edits():
    src = SimpleNamespace(
        filename="a.py",
        patch=(
            "@@ -1,6 +1,0 @@\n"
            "-def process_items(items):\n"
            "-    out = []\n"
            "-    for item in items:\n"
            "-        if item is not None:\n"
            "-            out.append(item)\n"
            "-    return out\n"
        ),
    )
    dst = SimpleNamespace(
        filename="b.py",
        patch=(
            "@@ -20,0 +20,6 @@\n"
            "+def process_items(items):\n"
            "+    out = []\n"
            "+    for item in items:\n"
            "+        if item is not None:\n"
            "+            out.append(item.strip())\n"
            "+    return out\n"
        ),
    )
    matches = detect_moves_and_copies([src, dst])
    assert len(matches) == 1
    m = matches[0]
    assert m.kind == "moved_modified"
    assert m.changed_lines == 1
    assert 0.8 <= m.similarity < 1.0


def test_detects_copied_block_and_ignores_short_blocks():
    short_file = SimpleNamespace(
        filename="short.py",
        patch="@@ -1,0 +1,2 @@\n+x = 1\n+y = 2\n",
    )
    f1 = SimpleNamespace(
        filename="c1.py",
        patch=(
            "@@ -1,0 +1,4 @@\n"
            "+def validate_user(u):\n"
            "+    if not u:\n"
            "+        raise ValueError('missing')\n"
            "+    return True\n"
        ),
    )
    f2 = SimpleNamespace(
        filename="c2.py",
        patch=(
            "@@ -5,0 +5,4 @@\n"
            "+def validate_user(u):\n"
            "+    if not u:\n"
            "+        raise ValueError('missing')\n"
            "+    return True\n"
        ),
    )
    matches = detect_moves_and_copies([short_file, f1, f2])
    assert len(matches) == 1
    assert matches[0].kind == "copied"

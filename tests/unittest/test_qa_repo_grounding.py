from types import SimpleNamespace

from pr_agent.algo.qa_repo_grounding import build_qa_repo_grounding, extract_referenced_paths


def test_extract_referenced_paths_filters_diff_and_traversal():
    diff_files = [
        SimpleNamespace(
            filename="src/handler.py",
            patch="+from src.helpers import normalize\n+from ..secrets import leak\n",
        )
    ]
    question = (
        "How does src/handler.py interact with pkg/store.py "
        "and ../../etc/passwd or /etc/shadow?"
    )
    paths = extract_referenced_paths(question, diff_files)
    assert "pkg/store.py" in paths
    assert "src/helpers.py" in paths
    assert "src/handler.py" not in paths
    assert all("etc/passwd" not in p and "etc/shadow" not in p for p in paths)


def test_build_qa_repo_grounding_fetches_and_caps_lines():
    class FakeGitProvider:
        def get_pr_head_sha(self):
            return "abc1234"

        def get_pr_file_content(self, path, sha):
            if path == "pkg/store.py":
                return "\n".join(f"line_{i}" for i in range(1, 20))
            return None

    diff_files = [SimpleNamespace(filename="src/handler.py", patch="+pass\n")]
    out = build_qa_repo_grounding(
        FakeGitProvider(),
        "Please check pkg/store.py and pkg/missing.py",
        diff_files,
        max_files=2,
        max_lines=5,
    )
    assert "#### `pkg/store.py`" in out
    assert "line_5" in out
    assert "line_6" not in out
    assert "truncated at 5 of 19 lines" in out
    assert "pkg/missing.py" not in out

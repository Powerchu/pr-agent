from pr_agent.algo.findings import Finding
from pr_agent.algo.output_models import (
    KeyIssuesComponentLink,
    LogicalChangeGroup,
    PRDescription,
    PRType,
)
from pr_agent.config_loader import get_settings


def test_default_configuration_uses_gemini_4_hydrogen_and_devin_parity_flags():
    settings = get_settings()
    assert settings.config.model == "gemini/gemini-4-hydrogen"
    assert settings.config.fallback_models == []
    assert settings.config.enable_move_copy_detection is True
    assert settings.pr_reviewer.require_severity_tiers is True
    assert settings.pr_description.enable_logical_change_groups is True
    assert settings.pr_questions.enable_repo_file_grounding is True


def test_key_issue_severity_normalization_and_finding_badge():
    link = KeyIssuesComponentLink(
        relevant_file="app.py",
        issue_header="SQL Injection",
        issue_content="Unsanitized query.",
        start_line=10,
        end_line=12,
        severity="RED",
    )
    assert link.severity == "critical"

    finding = Finding.from_review_issue(link.model_dump())
    assert finding is not None
    assert finding.severity == "critical"
    assert finding.severity_rank == 0
    assert finding.rendered_body.startswith("🔴 Critical — **SQL Injection**")

    finding_no_sev = Finding.from_review_issue(
        {
            "relevant_file": "app.py",
            "issue_header": "Style",
            "issue_content": "Minor detail.",
            "start_line": 1,
            "end_line": 1,
        }
    )
    assert finding_no_sev is not None
    assert finding_no_sev.severity is None
    assert finding_no_sev.rendered_body == "**Style**\n\nMinor detail."


def test_pr_description_accepts_logical_change_groups():
    desc = PRDescription(
        type=[PRType.ENHANCEMENT],
        title="Add caching layer",
        logical_groups=[
            LogicalChangeGroup(
                group_title="Core cache store",
                intent="Implements in-memory LRU cache.",
                files=["src/cache.py"],
            )
        ],
    )
    assert desc.logical_groups is not None
    assert desc.logical_groups[0].group_title == "Core cache store"

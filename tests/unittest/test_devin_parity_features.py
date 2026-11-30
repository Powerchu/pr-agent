import pytest

from pr_agent.algo.ai_handlers import litellm_ai_handler as litellm_handler
from pr_agent.algo.findings import Finding
from pr_agent.algo.output_models import (
    KeyIssuesComponentLink,
    LogicalChangeGroup,
    PRDescription,
    PRType,
)
from pr_agent.algo.token_budget import get_max_tokens
from pr_agent.config_loader import get_settings


def test_default_configuration_uses_minimax_primary_and_xiaomi_fallback():
    settings = get_settings()
    assert settings.config.model == "minimax/MiniMax-M3.1-Flash"
    assert settings.config.fallback_models == ["xiaomi_mimo/mimo-v2.6-flash"]
    assert settings.config.max_model_tokens == 64000
    assert settings.config.ai_timeout == 180
    assert settings.config.retry_same_model_on_timeout is False
    assert settings.config.enable_move_copy_detection is True
    assert settings.pr_reviewer.require_severity_tiers is True
    assert settings.pr_description.enable_logical_change_groups is True
    assert settings.pr_questions.enable_repo_file_grounding is True


def test_minimax_m3_1_flash_and_xiaomi_v2_6_flash_max_tokens(monkeypatch):
    fake_settings = type(
        "",
        (),
        {
            "config": type(
                "",
                (),
                {"custom_model_max_tokens": 0, "max_model_tokens": 0},
            )()
        },
    )()
    monkeypatch.setattr("pr_agent.algo.token_budget.get_settings", lambda: fake_settings)
    assert get_max_tokens("minimax/MiniMax-M3.1-Flash") == 1000000
    assert get_max_tokens("xiaomi_mimo/mimo-v2.6-flash") == 1048576


@pytest.mark.asyncio
async def test_minimax_and_xiaomi_env_keys_and_optional_api_base(monkeypatch):
    from unittest.mock import MagicMock

    captured = []

    def make_response():
        payload = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        resp = MagicMock()
        resp.__getitem__ = lambda _self, key: payload[key]
        resp.dict.return_value = payload
        return resp

    async def fake_acompletion(**kwargs):
        captured.append(kwargs)
        return make_response()

    monkeypatch.setattr(litellm_handler, "acompletion", fake_acompletion)
    monkeypatch.setattr(
        litellm_handler,
        "get_settings",
        lambda: get_settings(),
    )

    monkeypatch.setenv("MINIMAX_API_KEY", "mm-test-key")
    monkeypatch.setenv("XIAOMI_MIMO_API_KEY", "xm-test-key")
    monkeypatch.setenv("MINIMAX_API_BASE", "")
    monkeypatch.setenv("XIAOMI_MIMO_API_BASE", "")

    handler = litellm_handler.LiteLLMAIHandler()
    await handler.chat_completion(model="minimax/MiniMax-M3.1-Flash", system="sys", user="hi")
    await handler.chat_completion(model="xiaomi_mimo/mimo-v2.6-flash", system="sys", user="hi")

    assert captured[0]["api_key"] == "mm-test-key"
    assert "api_base" not in captured[0]
    assert captured[1]["api_key"] == "xm-test-key"
    assert captured[1]["api_base"] == "https://token-plan-sgp.xiaomimimo.com/v1"

    monkeypatch.setenv("MINIMAX_API_BASE", "https://api.minimaxi.com/v1")
    monkeypatch.setenv("XIAOMI_MIMO_API_BASE", "https://api.xiaomimimo.com/v1")

    handler_custom = litellm_handler.LiteLLMAIHandler()
    await handler_custom.chat_completion(model="minimax/MiniMax-M3.1-Flash", system="sys", user="hi")
    await handler_custom.chat_completion(model="xiaomi_mimo/mimo-v2.6-flash", system="sys", user="hi")

    assert captured[2]["api_base"] == "https://api.minimaxi.com/v1"
    assert captured[3]["api_base"] == "https://api.xiaomimimo.com/v1"


@pytest.mark.asyncio
async def test_xiaomi_mimo_skips_generic_reasoning_effort_and_disables_default_thinking(monkeypatch):
    from unittest.mock import MagicMock

    captured = []

    def make_response():
        payload = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
        resp = MagicMock()
        resp.__getitem__ = lambda _self, key: payload[key]
        resp.dict.return_value = payload
        return resp

    async def fake_acompletion(**kwargs):
        captured.append(kwargs)
        return make_response()

    monkeypatch.setattr(litellm_handler, "acompletion", fake_acompletion)
    monkeypatch.setenv("XIAOMI_MIMO_API_KEY", "xm-test-key")
    monkeypatch.delenv("XIAOMI_MIMO_API_BASE", raising=False)

    settings = get_settings()
    original_effort = settings.config.get("reasoning_effort")
    original_additional = settings.config.get("additional_reasoning_effort_models", [])
    try:
        settings.set("config.reasoning_effort", "medium")
        settings.set("config.additional_reasoning_effort_models", [])

        handler = litellm_handler.LiteLLMAIHandler()
        await handler.chat_completion(model="xiaomi_mimo/mimo-v2.6-flash", system="sys", user="hi")
        assert "reasoning_effort" not in captured[0]
        assert captured[0]["extra_body"]["thinking"] == {"type": "disabled"}

        settings.set("config.additional_reasoning_effort_models", ["xiaomi_mimo/mimo-v2.6-flash"])
        handler_opted_in = litellm_handler.LiteLLMAIHandler()
        await handler_opted_in.chat_completion(model="xiaomi_mimo/mimo-v2.6-flash", system="sys", user="hi")
        assert captured[1]["reasoning_effort"] == "medium"
        assert "thinking" not in (captured[1].get("extra_body") or {})
    finally:
        settings.set("config.reasoning_effort", original_effort)
        settings.set("config.additional_reasoning_effort_models", original_additional)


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

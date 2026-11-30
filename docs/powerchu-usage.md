# Powerchu PR-Agent Usage (MiniMax M3.1 Flash + Xiaomi MiMo V2.6 Flash)

Add `.github/workflows/pr-agent.yml` to any repository (e.g. `Powerchu/OpenMausBot`) with `MINIMAX_API_KEY` and `XIAOMI_MIMO_API_KEY` stored in repository or organization Actions secrets (plus optional `MINIMAX_API_BASE` / `XIAOMI_MIMO_API_BASE` repository variables when using regional or Token Plan endpoints):

```yaml
name: PR Agent Review

on:
  pull_request:
    types: [opened, reopened, synchronize]
  issue_comment:
    types: [created]
  pull_request_review_comment:
    types: [created]

permissions:
  issues: write
  pull-requests: write
  contents: read

jobs:
  pr_agent:
    runs-on: ubuntu-latest
    if: >-
      github.event_name == 'pull_request' ||
      startsWith(github.event.comment.body, '/')
    steps:
      - uses: Powerchu/pr-agent@main
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          MINIMAX_API_KEY: ${{ secrets.MINIMAX_API_KEY }}
          MINIMAX_API_BASE: ${{ vars.MINIMAX_API_BASE }}
          XIAOMI_MIMO_API_KEY: ${{ secrets.XIAOMI_MIMO_API_KEY }}
          XIAOMI_MIMO_API_BASE: ${{ vars.XIAOMI_MIMO_API_BASE }}
```

## Defaults Enabled in This Fork
- **Primary LLM:** `minimax/MiniMax-M3.1-Flash` (`1M` token context window).
- **Fallback LLM:** `xiaomi_mimo/mimo-v2.6-flash` (`1M` token context window, default endpoint `https://token-plan-sgp.xiaomimimo.com/v1`; override via `XIAOMI_MIMO_API_BASE`).
- **Logical Change Grouping (`/describe`):** Intent-ordered groups explaining the review flow.
- **Copy & Move Detection (`/describe` & `/review`):** Deterministic detection of verbatim moves, edited moves, and duplicated blocks so reviewers focus on real logic edits.
- **Severity-Tiered Findings (`/review`):** `🔴 Critical`, `🟠 Warning`, and `⚪ Info` badges + committable `suggestion` blocks.
- **Repo-Grounded Q&A (`/ask` & `/ask_line`):** Fetches referenced/imported files outside the diff read-only at head SHA.

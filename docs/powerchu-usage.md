# Powerchu PR-Agent Usage (Gemini 4 Hydrogen)

Add `.github/workflows/pr-agent.yml` to any repository (e.g. `Powerchu/OpenMausBot`) with `GEMINI_API_KEY` stored in repository or organization Actions secrets:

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
          GOOGLE_AI_STUDIO.GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}
```

## Defaults Enabled in This Fork
- **LLM:** `gemini/gemini-4-hydrogen` (`1M` token context window).
- **Logical Change Grouping (`/describe`):** Intent-ordered groups explaining the review flow.
- **Copy & Move Detection (`/describe` & `/review`):** Deterministic detection of verbatim moves, edited moves, and duplicated blocks so reviewers focus on real logic edits.
- **Severity-Tiered Findings (`/review`):** `🔴 Critical`, `🟠 Warning`, and `⚪ Info` badges + committable `suggestion` blocks.
- **Repo-Grounded Q&A (`/ask` & `/ask_line`):** Fetches referenced/imported files outside the diff read-only at head SHA.

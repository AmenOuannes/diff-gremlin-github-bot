# 👹 Diff Gremlin

A GitHub Action that reviews a pull request diff with AI. Comment `@diff-gremlin review` on a PR and the gremlin posts one markdown summary. It never changes code.

## Use it in your repository

1. Add the AI key as a secret: `gh secret set OPENAI_API_KEY --repo OWNER/REPO`
2. Add the reviewers as a variable: `gh variable set DIFF_GREMLIN_ALLOWED_USERS --repo OWNER/REPO --body "alice,bob"`
3. Add `.github/workflows/diff-gremlin.yml` **on the default branch**:

```yaml
name: Diff Gremlin
on:
  issue_comment:
    types: [created]
permissions: {}
concurrency:
  group: diff-gremlin-${{ github.event.comment.id }}
  cancel-in-progress: false
jobs:
  review:
    if: >-
      github.event.issue.pull_request != null
      && startsWith(github.event.comment.body, '@diff-gremlin review')
      && contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)
    runs-on: ubuntu-latest
    timeout-minutes: 5
    permissions:
      contents: read
      pull-requests: write
    steps:
      # Pin to a full commit SHA, not a branch.
      - uses: AmenOuannes/diff-gremlin-github-bot@<COMMIT_SHA>
        with:
          github-token: ${{ github.token }}
          allowed-users: ${{ vars.DIFF_GREMLIN_ALLOWED_USERS }}
          openai-api-key: ${{ secrets.OPENAI_API_KEY }}
```

## Behavior

- Reviews only on the exact command, from an allowlisted user who still has write access.
- Reviews the diff only. It never checks out or runs PR code.
- Skips diffs over `max-diff-bytes` (default 100,000) and posts a notice. Nothing is sent to the AI.
- One review per command comment. A retried event does not post twice.
- The model is `gpt-6-luna` by default. Change it with the `model` input.

## Privacy

The PR diff is sent to OpenAI. Do not enable this on repositories whose code must not leave your control.

## Develop

```sh
uv sync
uv run pytest
git diff main | PYTHONPATH=src uv run python -m diff_gremlin.dry_run   # needs OPENAI_API_KEY in .env
```

`infra/` holds Terraform for the repository and each project's reviewer allowlist.

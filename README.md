<p align="center">
  <img src="assets/banner.svg" alt="Diff Gremlin: a little gremlin for your GitHub workflows" width="100%">
</p>

<p align="center">
  <b>Comment <code>@diff-gremlin review</code> on a pull request. Get one AI review. No code is changed.</b>
</p>

## What it does

Diff Gremlin is a GitHub Action. An approved reviewer comments on a pull request, and the gremlin reads the diff and posts one Markdown summary of the specific problems it found.

- **On demand.** It runs only on the exact command. It never reviews every PR on its own.
- **Diff only.** It never checks out or runs PR code.
- **Safe by default.** Only allowlisted users with write access can trigger it. The diff is treated as untrusted input.
- **One review per command.** A retried event does not post twice.
- **Cheap.** Diffs over 100 KB are skipped before any AI call.
- **Release notes too.** Push a version tag and it drafts the release notes from your commits.

## See it in action

A real review of [a demo pull request with three intentional bugs](https://github.com/AmenOuannes/Bixi-predict-next-hour-trips/pull/2):

![Diff Gremlin review comment listing three findings in a table with severity, issue, and file](assets/review-example.png)

### Release notes from a tag

Push a tag like `v1.2.3`. The Action reads the commits since the previous version tag and creates a **draft** GitHub Release with grouped notes. You read it, then publish it. A real draft from a demo repository, made by [this workflow](https://github.com/AmenOuannes/Bixi-predict-next-hour-trips/blob/main/.github/workflows/diff-gremlin-release.yml):

![A draft GitHub Release titled v0.1.0, with the notes grouped under New and Maintenance](assets/release-example.png)

To turn it on, add [`diff-gremlin-release.yml`](.github/workflows/diff-gremlin-release.yml) to your default branch. It needs `contents: write` and the same AI key as reviews.

## Quick start

> **Bring your own AI key.** Use an Anthropic or an OpenAI key. The Action uses the key stored in *your* repository. Nobody else's key, including the author's, is ever used.

1. Add your key as a secret. Set one. If you set both, Anthropic is used:
   ```sh
   gh secret set ANTHROPIC_API_KEY --repo OWNER/REPO   # Claude (default model: claude-sonnet-5-5)
   gh secret set OPENAI_API_KEY --repo OWNER/REPO      # or OpenAI (default model: gpt-6-luna)
   ```
2. Choose who can request a review:
   ```sh
   gh variable set DIFF_GREMLIN_ALLOWED_USERS --repo OWNER/REPO --body "alice,bob"
   ```
3. Add `.github/workflows/diff-gremlin.yml` **on the default branch**. GitHub runs `issue_comment` workflows only from there.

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
      # Pinned to a full commit SHA (v0.1.0). Do not use a branch name.
      - uses: AmenOuannes/diff-gremlin-github-bot@f5429c8c732a75adc9eb0ba0ead1fe7950808775
        with:
          github-token: ${{ github.token }}
          allowed-users: ${{ vars.DIFF_GREMLIN_ALLOWED_USERS }}
          anthropic-api-key: ${{ secrets.ANTHROPIC_API_KEY }}
          openai-api-key: ${{ secrets.OPENAI_API_KEY }}
```

4. Open a pull request and comment `@diff-gremlin review`.

### Options

| Input | Default | Purpose |
|:--|:--|:--|
| `provider` | `auto` | `auto` uses the provider that has a key (Anthropic if both). Or set `anthropic` or `openai`. |
| `model` | empty | Empty uses `claude-sonnet-5-5` (Anthropic) or `gpt-6-luna` (OpenAI). |
| `max-diff-bytes` | `100000` | Skip diffs larger than this |

## Privacy

The pull request diff is sent to the AI provider you configure (Anthropic or OpenAI). Do not enable Diff Gremlin on a repository whose code must not leave your control. Logs contain run metadata only, never the diff or the review text.

## What's next

- **Now:** pull request reviews on command, and release notes from a tag.
- **Next:** more AI tasks for GitHub workflows. The list is not decided yet.
- **Later:** a short video demo.

## Develop

```sh
uv sync
uv run pytest
git diff main | uv run python src/dry_run.py   # needs a key in .env
```

`infra/` holds the Terraform for the repository and each project's reviewer allowlist. Python 3.11+, standard library only at runtime.

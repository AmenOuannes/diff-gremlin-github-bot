"""Local test: review a diff from stdin and print the comment. Nothing is posted.

    git diff main | PYTHONPATH=src uv run python -m diff_gremlin.dry_run [--inline]

Each run is saved in .dry-runs/<timestamp>/ (git ignores it): diff.patch, review.md, meta.json.
"""

import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from .__main__ import review_diff
from .llm import ProviderError
from .providers import choose

LOG_DIR = Path(".dry-runs")


def load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def save_run(diff: str, review: str, model: str, seconds: float) -> Path:
    folder = LOG_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    folder.mkdir(parents=True)
    (folder / "diff.patch").write_text(diff)
    (folder / "review.md").write_text(review)
    meta = {
        "model": model,
        "diff_bytes": len(diff.encode()),
        "review_chars": len(review),
        "seconds": round(seconds, 2),
    }
    (folder / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return folder


if __name__ == "__main__":
    load_env(Path(".env"))
    try:
        provider = choose(dict(os.environ))
    except ProviderError as err:
        sys.exit(f"{err} (set ANTHROPIC_API_KEY or OPENAI_API_KEY in .env)")
    diff = sys.stdin.read()
    start = time.monotonic()
    inline = "--inline" in sys.argv
    review, comment = review_diff(diff, provider, inline)
    folder = save_run(diff, review, provider.model, time.monotonic() - start)
    print(review)
    if comment:
        print(f"\n[inline comment on {comment.file}:{comment.line}]\n{comment.body}")
    print(f"\n[saved to {folder}]", file=sys.stderr)

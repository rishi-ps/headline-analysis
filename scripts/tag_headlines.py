"""Tag every unique headline in headline-only tests with Claude.

Results are appended to data/processed/llm_tags.jsonl, one JSON object per
headline, so the script can be stopped and resumed without re-paying for work.

    python scripts/tag_headlines.py --dry-run     # count headlines and requests, no API calls
    python scripts/tag_headlines.py               # tag everything not yet tagged
    python scripts/tag_headlines.py --limit 200   # tag a small sample first

Credentials come from ANTHROPIC_API_KEY (or an `ant auth login` profile).
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import anthropic

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analysis.data import build_tables  # noqa: E402
from analysis.features import LLM_TAGS  # noqa: E402

TOPICS = ["politics_government", "social_justice", "health", "science_tech", "family_parenting",
          "environment", "money_economy", "entertainment_culture", "other"]

SYSTEM = """You label news headlines from Upworthy (2013-2015) for a study of which \
headline features drive clicks. Label each headline on its own wording only; do not \
guess the article's content beyond what the headline says.

Definitions:
- curiosity_gap: the headline deliberately withholds the key fact or outcome so the \
reader has to click to find out (e.g. "You Won't Believe What She Did Next"). \
A headline that states its main point plainly is false.
- emotional_tone: the dominant feeling the headline aims to evoke: positive \
(inspiring, heartwarming, funny), negative (outrage, sadness, fear), mixed, or neutral.
- emotional_intensity: low, medium or high, for how strongly the wording pushes that feeling.
- personal_story: framed around a specific individual's experience or action.
- surprise_or_twist: promises an unexpected outcome, reversal, or counterintuitive fact.
- promised_reaction: tells the reader how they will feel or react \
(e.g. "will make you cry", "you'll want to share this").
- hyperbole: uses superlatives or exaggeration ("best ever", "most amazing", "everything").
- names_known_person: names a well-known person, organization or brand.
- topic: the single best-fitting topic from the allowed list."""

TAG_SCHEMA = {
    "type": "object",
    "properties": {
        "tags": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "curiosity_gap": {"type": "boolean"},
                    "emotional_tone": {"type": "string", "enum": ["positive", "negative", "mixed", "neutral"]},
                    "emotional_intensity": {"type": "string", "enum": ["low", "medium", "high"]},
                    "personal_story": {"type": "boolean"},
                    "surprise_or_twist": {"type": "boolean"},
                    "promised_reaction": {"type": "boolean"},
                    "hyperbole": {"type": "boolean"},
                    "names_known_person": {"type": "boolean"},
                    "topic": {"type": "string", "enum": TOPICS},
                },
                "required": ["id", "curiosity_gap", "emotional_tone", "emotional_intensity", "personal_story",
                             "surprise_or_twist", "promised_reaction", "hyperbole", "names_known_person", "topic"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["tags"],
    "additionalProperties": False,
}

_write_lock = threading.Lock()


def headlines_to_tag() -> list[str]:
    arms, tests = build_tables()
    ids = set(tests.loc[tests["test_type"] == "headline_only", "test_id"])
    return sorted(arms.loc[arms["test_id"].isin(ids), "headline"].unique())


def already_tagged(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["headline"] for line in path.read_text().splitlines() if line.strip()}


def tag_batch(client: anthropic.Anthropic, model: str, effort: str, batch: list[str]) -> list[dict]:
    listing = "\n".join(f"{i}: {h}" for i, h in enumerate(batch))
    response = client.messages.create(
        model=model,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": f"Label each of these {len(batch)} headlines. "
                                              f"Return one entry per id.\n\n{listing}"}],
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": TAG_SCHEMA}},
    )
    if response.stop_reason == "refusal":
        category = response.stop_details.category if response.stop_details else None
        raise RuntimeError(f"request declined (category: {category})")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("response hit max_tokens; use a smaller --batch-size")
    text = next(b.text for b in response.content if b.type == "text")
    tags = json.loads(text)["tags"]
    out = []
    for t in tags:
        if 0 <= t["id"] < len(batch):
            t = dict(t, headline=batch[t.pop("id")], model=response.model)
            out.append(t)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high"],
                    help="classification works well at low effort")
    ap.add_argument("--batch-size", type=int, default=50, help="headlines per request")
    ap.add_argument("--workers", type=int, default=4, help="parallel requests")
    ap.add_argument("--limit", type=int, help="tag at most this many headlines")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    todo_all = headlines_to_tag()
    done = already_tagged(LLM_TAGS)
    todo = [h for h in todo_all if h not in done]
    if args.limit:
        todo = todo[: args.limit]
    batches = [todo[i: i + args.batch_size] for i in range(0, len(todo), args.batch_size)]
    print(f"{len(todo_all)} unique headlines in headline-only tests; {len(done)} already tagged; "
          f"{len(todo)} to tag in {len(batches)} requests with {args.model}.")
    if args.dry_run or not batches:
        return

    client = anthropic.Anthropic(max_retries=4)
    LLM_TAGS.parent.mkdir(parents=True, exist_ok=True)
    failed = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool, LLM_TAGS.open("a") as f:
        futures = {pool.submit(tag_batch, client, args.model, args.effort, b): i for i, b in enumerate(batches)}
        for n, fut in enumerate(as_completed(futures), 1):
            try:
                rows = fut.result()
            except anthropic.AuthenticationError:
                sys.exit("Authentication failed: set ANTHROPIC_API_KEY or run `ant auth login`, then try again.")
            except anthropic.RateLimitError as e:
                failed += 1
                print(f"  batch {futures[fut]}: rate limited after retries ({e}); rerun later to fill gaps")
                continue
            except (anthropic.APIStatusError, anthropic.APIConnectionError, RuntimeError, json.JSONDecodeError) as e:
                failed += 1
                print(f"  batch {futures[fut]} failed: {e}")
                continue
            with _write_lock:
                for r in rows:
                    f.write(json.dumps(r) + "\n")
                f.flush()
            if n % 10 == 0 or n == len(batches):
                print(f"  {n}/{len(batches)} requests done")
    print(f"Done. {failed} requests failed" + ("; rerun the script to retry them." if failed else "."))


if __name__ == "__main__":
    main()

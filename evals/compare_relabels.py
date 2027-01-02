"""
Intra-rater check: compare the relabels against the original labels.

"blind" = the first label given to each answer (before any --redo).
"corrected" = the latest label for each answer (after --redo).
Also reports agreement without the four answers discussed in review, since
those could be remembered rather than re-judged.

Run from the repo root:  uv run python -m evals.compare_relabels
"""

import json
import statistics
from pathlib import Path

LABELS_PATH = Path("evals/labels/labels.jsonl")
RELABELS_PATH = Path("evals/labels/relabels.jsonl")
DISCUSSED = {4, 6, 20, 26}


def read_jsonl(path):
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def first_and_latest(rows):
    first, latest = {}, {}
    for row in rows:
        key = (row["question_id"], row["repeat"])
        if key not in first:
            first[key] = row
        latest[key] = row
    return first, latest


def agreement(relabels, originals, skip_orders=()):
    pairs = [
        (r, originals[k]) for k, r in relabels.items()
        if r["order"] not in skip_orders
    ]
    same = sum(1 for r, o in pairs if r["grounded"] == o["grounded"])
    return same, len(pairs)


def main():
    blind, corrected = first_and_latest(read_jsonl(LABELS_PATH))
    _, relabels = first_and_latest(read_jsonl(RELABELS_PATH))

    drawn = sorted(r["order"] for r in relabels.values())
    print("relabelled:", len(relabels), "orders:", drawn)
    print("discussed answers in the draw:", sorted(DISCUSSED & set(drawn)))

    for name, originals in (("blind", blind), ("corrected", corrected)):
        same, n = agreement(relabels, originals)
        same_x, n_x = agreement(relabels, originals, DISCUSSED)
        print(f"agreement vs {name:<9}: {same}/{n}   without discussed: {same_x}/{n_x}")

    counts = {}
    for r in relabels.values():
        counts[r["grounded"]] = counts.get(r["grounded"], 0) + 1
    print("relabel verdicts:", counts)
    print("median seconds per relabel:", statistics.median(r["seconds"] for r in relabels.values()))

    print("\ndisagreements (relabel vs blind / corrected):")
    for key, r in sorted(relabels.items(), key=lambda kv: kv[1]["order"]):
        b, c = blind[key], corrected[key]
        if r["grounded"] != b["grounded"] or r["grounded"] != c["grounded"]:
            print(f"  order {r['order']} {key}: relabel={r['grounded']} {r['tags']} "
                  f"blind={b['grounded']} corrected={c['grounded']}")
            print(f"    relabel note: {r['note']}")
            print(f"    original note: {c['note']}")


if __name__ == "__main__":
    main()
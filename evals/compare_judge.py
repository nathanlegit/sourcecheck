"""
Compare a judge's verdicts with the hand labels.

Run health (parse errors, mismatches, broken outputs) is reported for all
judged answers. Agreement is reported on the dev split only: held-out stays
unseen until the judge prompts are frozen.

Run from the repo root:  uv run python -m evals.compare_judge
"""

import json
from collections import Counter
from pathlib import Path

SAMPLE_PATH = Path("evals/labels/sample.jsonl")
LABELS_PATH = Path("evals/labels/labels.jsonl")
JUDGE_PATH = Path("evals/results/judge_claude.jsonl")
ERROR_PATH = Path("evals/results/judge_claude_errors.jsonl")


def read_jsonl(path):
    if not path.exists():
        return []
    with open(path, "r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def first_and_latest(rows):
    first, latest = {}, {}
    for row in rows:
        key = (row["question_id"], row["repeat"])
        first.setdefault(key, row)
        latest[key] = row
    return first, latest


def main():
    split = {(s["question_id"], s["repeat"]): s["split"] for s in read_jsonl(SAMPLE_PATH)}
    blind, corrected = first_and_latest(read_jsonl(LABELS_PATH))
    _, judged = first_and_latest(read_jsonl(JUDGE_PATH))
    errors = read_jsonl(ERROR_PATH)

    print("judged:", len(judged), "| error rows:", len(errors))
    print("broken_output:", sum(j["broken_output"] for j in judged.values()))
    print("model/computed mismatches:", sum(j["mismatch"] for j in judged.values()))
    print("judge verdicts (all):", Counter(j["grounded"] for j in judged.values()))

    dev = {k: j for k, j in judged.items() if split[k] == "dev"}
    print("\nDEV ONLY,", len(dev), "answers")
    for name, labels in (("blind", blind), ("corrected", corrected)):
        same = sum(1 for k, j in dev.items() if j["grounded"] == labels[k]["grounded"])
        print(f"agreement vs {name:<9}: {same}/{len(dev)}")

    print("\ndev disagreements:")
    for key, j in sorted(dev.items(), key=lambda kv: kv[1]["order"]):
        b, c = blind[key]["grounded"], corrected[key]["grounded"]
        if j["grounded"] != b or j["grounded"] != c:
            print(f"\n  {key[0]} r{key[1]} (order {j['order']}): judge={j['grounded']} {j['tags']} "
                  f"blind={b} corrected={c}")
            for s in j["sentences"]:
                if s["verdict"] == "unsupported":
                    print(f"    - {s['tags']} {s['sentence'][:120]}")
                    print(f"      reason: {s['reason'][:200]}")


if __name__ == "__main__":
    main()
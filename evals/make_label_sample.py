"""
Draw the labelling sample from the answer pool.

100 answers: every edge and adversarial answer (60), plus 40 normal answers
(2 per normal question, then 4 extra). Easy questions are mostly grounded, and a
sample that is mostly "yes" makes kappa unstable, so the hard categories are
oversampled.

Questions, not answers, are split into dev and held-out, because the repeats of
one question are near-copies and would leak between the splits.

The order in the output file is shuffled with a fixed seed, so any prefix is a
random mix and the category is not obvious while labelling.

Run from the repo root:  uv run python -m evals.make_label_sample
"""

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

SEED = 20261229
N_NORMAL_ANSWERS = 40

POOL_PATH = Path("evals/results/answer_pool.jsonl")
SAMPLE_PATH = Path("evals/labels/sample.jsonl")


def load_pool():
    rows = []
    with open(POOL_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def assign_splits(rows_by_question, rng):
    """Within each category, shuffle the questions and put half in dev and half
    in held-out. Splitting by QUESTION keeps the repeats of one question together."""
    questions_by_category = defaultdict(list)
    for question_id, rows in rows_by_question.items():
        questions_by_category[rows[0]["category"]].append(question_id)

    split_of = {}
    for category in sorted(questions_by_category):
        question_ids = sorted(questions_by_category[category])
        rng.shuffle(question_ids)
        half = len(question_ids) // 2
        for question_id in question_ids[:half]:
            split_of[question_id] = "dev"
        for question_id in question_ids[half:]:
            split_of[question_id] = "heldout"
    return split_of


def pick_normal_answers(normal_rows_by_question, rng, n_total):
    """Take 2 answers per normal question, then add single extra answers from
    randomly chosen questions until n_total is reached."""
    picked = []
    leftovers = []
    for question_id in sorted(normal_rows_by_question):
        rows = sorted(normal_rows_by_question[question_id], key=lambda r: r["repeat"])
        rng.shuffle(rows)
        picked.extend(rows[:2])
        leftovers.extend(rows[2:])
    rng.shuffle(leftovers)
    picked.extend(leftovers[: n_total - len(picked)])
    return picked


def make_sample():
    rows = load_pool()
    rows_by_question = defaultdict(list)
    for row in rows:
        rows_by_question[row["question_id"]].append(row)

    rng = random.Random(SEED)
    split_of = assign_splits(rows_by_question, rng)

    normal_by_question = {
        question_id: question_rows
        for question_id, question_rows in rows_by_question.items()
        if question_rows[0]["category"] == "normal"
    }
    chosen = pick_normal_answers(normal_by_question, rng, N_NORMAL_ANSWERS)
    chosen.extend(row for row in rows if row["category"] != "normal")

    chosen.sort(key=lambda r: (r["question_id"], r["repeat"]))  # fixed order before the shuffle
    rng.shuffle(chosen)

    SAMPLE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SAMPLE_PATH, "w", encoding="utf-8") as f:
        for order, row in enumerate(chosen, start=1):
            f.write(json.dumps({
                "order": order,
                "question_id": row["question_id"],
                "repeat": row["repeat"],
                "category": row["category"],
                "split": split_of[row["question_id"]],
            }) + "\n")

    print("answers:", len(chosen))
    print("by category:", dict(Counter(r["category"] for r in chosen)))
    print("by split (answers):", dict(Counter(split_of[r["question_id"]] for r in chosen)))
    print("by split (questions):", dict(Counter(split_of.values())))
    print("first 50 by category:", dict(Counter(r["category"] for r in chosen[:50])))


if __name__ == "__main__":
    make_sample()
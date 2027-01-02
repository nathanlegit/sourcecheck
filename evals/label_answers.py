"""
Terminal labelling tool.

Shows one answer at a time (the question, the excerpts the answerer was given,
then the answer) and records your verdict under the rubric in evals/RUBRIC.md.
Blind by design: it never shows the category, the scorer flags or any judge output.

Run from the repo root:
    uv run python -m evals.label_answers            # real labels, stops at LABEL_UP_TO
    uv run python -m evals.label_answers --pilot    # first 10 answers, separate file
    uv run python -m evals.label_answers --relabel  # 20 from the first 50, for the consistency check

Labels are appended to a file. If an answer is labelled twice the later label wins,
so undoing a label just means labelling that answer again. Safe to quit and resume.
"""

import argparse
import json
import re
import time
import random
from datetime import datetime, timezone
from pathlib import Path

SAMPLE_PATH = Path("evals/labels/sample.jsonl")
POOL_PATH = Path("evals/results/answer_pool.jsonl")
LABELS_PATH = Path("evals/labels/labels.jsonl")
PILOT_LABELS_PATH = Path("evals/labels/pilot_labels.jsonl")
RELABELS_PATH = Path("evals/labels/relabels.jsonl")
RUBRIC_PATH = Path("evals/RUBRIC.md")
CORPUS_PATHS = [Path("corpus/parsed/nist.jsonl"), Path("corpus/parsed/eu_ai_act.jsonl")]

LABEL_UP_TO = 100  # raise to 100 for the second batch
PILOT_SIZE = 10
FIRST_BATCH = 50
RELABEL_SIZE = 20
RELABEL_SEED = 20270101
TAGS = [
    "outside_knowledge",
    "wrong_citation",
    "number",
    "modality",
    "missing_citation",
    "broken_output",
]


def read_jsonl(path):
    rows = []
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def append_jsonl(path, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_corpus():
    """Return {chunk_id: record} for every chunk in both corpus files."""
    corpus = {}
    for path in CORPUS_PATHS:
        for record in read_jsonl(path):
            corpus[record["chunk_id"]] = record
    return corpus


def rubric_version():
    """Read the version from the first line of RUBRIC.md, e.g. '# Labelling rubric v1 (...)'."""
    first_line = RUBRIC_PATH.read_text(encoding="utf-8").splitlines()[0]
    match = re.search(r"rubric (v[\d.]+)", first_line, re.IGNORECASE)
    return match.group(1) if match else "unknown"


def show_item(position, total, pool_row, corpus):
    print("\n" + "=" * 78)
    print(f"ANSWER {position} of {total}")
    print("=" * 78)
    print("QUESTION:", pool_row["question"])
    print("\nEXCERPTS THE ANSWERER WAS GIVEN:")
    for chunk in pool_row["retrieved"]:
        record = corpus[chunk["chunk_id"]]
        print(f"\n[{chunk['display_id']}, {record.get('document', '')}]")
        print(record["text"])
    print("\n" + "-" * 78)
    print("ANSWER TO LABEL:\n")
    print(pool_row["answer"])
    print("-" * 78)


def ask_verdict():
    while True:
        choice = input(
            "\n[g] grounded  [n] not grounded  [x] broken output  [u] undo  [q] quit: "
        ).strip().lower()
        if choice in ("g", "n", "x", "u", "q"):
            return choice


def ask_tags(required):
    print("tags:", ", ".join(TAGS))
    while True:
        hint = "" if required else ", enter for none"
        raw = input(f"tags (comma separated{hint}): ").strip().lower()
        tags = [tag.strip() for tag in raw.split(",") if tag.strip()]
        unknown = [tag for tag in tags if tag not in TAGS]
        if unknown:
            print("unknown tag(s):", unknown)
            continue
        if required and not tags:
            print("a not-grounded label needs at least one tag")
            continue
        return tags


def run(pilot, redo=None, relabel=False):
    sample = read_jsonl(SAMPLE_PATH)
    if pilot:
        sample = sample[:PILOT_SIZE]
        labels_path = PILOT_LABELS_PATH
    elif relabel:
        # A fixed-seed draw from the first batch, in shuffled order, into its own file.
        rng = random.Random(RELABEL_SEED)
        sample = rng.sample(sample[:FIRST_BATCH], RELABEL_SIZE)
        labels_path = RELABELS_PATH
    else:
        sample = sample[:LABEL_UP_TO]
        if redo:
            sample = [item for item in sample if item["order"] in redo]
        labels_path = LABELS_PATH

    pool = {(r["question_id"], r["repeat"]): r for r in read_jsonl(POOL_PATH)}
    corpus = load_corpus()
    version = rubric_version()

    # Later labels win, so relabelling an answer simply appends a new row.
    latest = {}
    for row in read_jsonl(labels_path):
        latest[(row["question_id"], row["repeat"])] = row

    # Resume at the first unlabelled answer, unless we are redoing chosen ones.
    position = 0
    if not redo:
        while position < len(sample) and (
            sample[position]["question_id"], sample[position]["repeat"]
        ) in latest:
            position += 1

    print(f"Rubric {version}. {len(latest)} labelled so far, {len(sample)} in this set.")

    while position < len(sample):
        item = sample[position]
        key = (item["question_id"], item["repeat"])
        show_item(position + 1, len(sample), pool[key], corpus)
        started = time.time()

        verdict = ask_verdict()
        if verdict == "q":
            break
        if verdict == "u":
            position = max(0, position - 1)
            continue

        if verdict == "g":
            grounded, tags = True, ask_tags(required=False)
        elif verdict == "n":
            grounded, tags = False, ask_tags(required=True)
        else:
            grounded, tags = None, ["broken_output"]
        note = input("note (optional): ").strip()

        append_jsonl(labels_path, {
            "order": item["order"],
            "question_id": item["question_id"],
            "repeat": item["repeat"],
            "grounded": grounded,
            "tags": tags,
            "note": note,
            "rubric_version": version,
            "seconds": round(time.time() - started),
            "labelled_at": datetime.now(timezone.utc).isoformat(),
        })
        position += 1

    if position >= len(sample):
        print(f"\nAll {len(sample)} answers in this set are labelled.")
    else:
        print("\nStopped. Run the same command again to resume.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot", action="store_true", help="label the first 10 answers into a separate file")
    parser.add_argument("--redo", type=int, nargs="+", help="relabel these sample orders, e.g. --redo 4 6 20 26")
    parser.add_argument("--relabel", action="store_true", help="relabel a fixed draw of 20 from the first 50, into relabels.jsonl")
    args = parser.parse_args()
    run(args.pilot, args.redo, args.relabel)
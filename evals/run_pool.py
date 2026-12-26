"""
Generates the answer pool: every eval question asked REPEATS times and saved to one JSONL file.
Scorers, judges and hand labels all read this file so everything is measured on the same frozen 
answers.

Run from the repo root: uv run python -m evals.run_pool
Safe to stop and restart: rows already saved are skipped.
"""

import json
from datetime import datetime, timezone
from pathlib import Path

from agents.answerer import EFFORT, MAX_TOKENS, MODEL, answer
from agents.retriever import retrieve
from evals.questions import QUESTIONS

REPEATS = 5
N_RESULTS = 5
MAX_CONSECUTIVE_ERRORS = 5 #stops if something systematic is broken

POOL_PATH = Path("evals/results/answer_pool.jsonl")
ERROR_PATH = Path("evals/results/answer_pool_errors.jsonl")

def load_done_keys(path):
    """Return the set of (question_id, repeat) pairs already saved."""
    done = set()
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    row = json.loads(line)
                    done.add((row["question_id"], row["repeat"]))
    return done

def append_row(path, row):
    """Adds one JSON line to the file, closing the file after each row means a crash will not lose
    a row that has been written"""
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")

def run_pool():
    POOL_PATH.parent.mkdir(parents=True, exist_ok=True)
    done = load_done_keys(POOL_PATH)
    total = len(QUESTIONS) * REPEATS
    print(f"{len(done)}/{total} already saved. Model {MODEL}, effort {EFFORT}.")

    #Retrieval is deterministic, so it is done once per question and reused across repeats. 
    retrieved = {}
    for q in QUESTIONS:
        retrieved[q["id"]] = retrieve(q["question"], n_results=N_RESULTS)

    consecutive_errors = 0

    for repeat in range(1, REPEATS + 1):
        for q in QUESTIONS:
            key = (q["id"], repeat)
            if key in done:
                continue

            chunks = retrieved[q["id"]]

            try:
                answer_text = answer(q["question"], chunks)
            except Exception as error:
                consecutive_errors += 1
                append_row(ERROR_PATH, {
                    "question_id": q["id"],
                    "repeat": repeat,
                    "error": f"{type(error).__name__}: {error}",
                    "at": datetime.now(timezone.utc).isoformat(),
                })
                print(f"ERROR {q["id"]} repeat {repeat}: {error}")
                if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                    print("Too many errors in a row, stopping.")
                    return
                continue

            consecutive_errors = 0

            append_row(POOL_PATH, {
                "question_id": q["id"],
                "category": q["category"],
                "repeat": repeat,
                "question": q["question"],
                "expected_source": q["expected_source"],
                "retrieved": [
                    {
                        "chunk_id": c["chunk_id"],
                        "display_id": c["display_id"],
                        "distance": c["distance"],
                    }
                    for c in chunks
                ],
                "answer": answer_text,
                "model": MODEL,
                "effort": EFFORT,
                "max_tokens": MAX_TOKENS,
                "n_results": N_RESULTS,
                "generated_at": datetime.now(timezone.utc).isoformat(),
            })
            done.add(key)
            print(f"[{len(done)}/{total}] {q['id']} repeat {repeat}")

    print(f"Finished. {len(done)}/{total} saved.")

if __name__ == "__main__":
    run_pool()
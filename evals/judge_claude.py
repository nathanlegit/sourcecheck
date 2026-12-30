"""
Claude groundedness judge.

Labels answers under the same rubric as the hand labels. The rules are read from
evals/RUBRIC.md at runtime (from the line starting "Unit:" up to the line
starting "Process:") and inserted into prompts/judge_groundedness.md, so the
judge and the human labeller always use the same text.

The judge gives a verdict per sentence. The answer-level label is computed here:
grounded is False if any sentence is "unsupported". The model's own answer-level
claim is kept as model_grounded so mismatches can be counted.

Run from the repo root:
    uv run python -m evals.judge_claude          # two hand-made fixtures only
    uv run python -m evals.judge_claude --pool   # the 100 labelled answers
"""

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()
client = Anthropic()

MODEL = "claude-opus-5-6"
MAX_TOKENS = 8192
EFFORT = "medium"
MAX_CONSECUTIVE_ERRORS = 5
VERDICTS = {"supported", "unsupported", "not_a_claim"}

RUBRIC_PATH = Path("evals/RUBRIC.md")
PROMPT_PATH = Path("prompts/judge_groundedness.md")
SAMPLE_PATH = Path("evals/labels/sample.jsonl")
POOL_PATH = Path("evals/results/answer_pool.jsonl")
OUT_PATH = Path("evals/results/judge_claude.jsonl")
ERROR_PATH = Path("evals/results/judge_claude_errors.jsonl")
CORPUS_PATHS = [Path("corpus/parsed/nist.jsonl"), Path("corpus/parsed/eu_ai_act.jsonl")]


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
    corpus = {}
    for path in CORPUS_PATHS:
        for record in read_jsonl(path):
            corpus[record["chunk_id"]] = record
    return corpus


def load_rubric():
    """Return (version, rules_text). rules_text is RUBRIC.md from 'Unit:' up to 'Process:'."""
    lines = RUBRIC_PATH.read_text(encoding="utf-8").splitlines()
    match = re.search(r"rubric (v[\d.]+)", lines[0], re.IGNORECASE)
    version = match.group(1) if match else "unknown"

    start = next(i for i, line in enumerate(lines) if line.startswith("Unit:"))
    end = next(i for i, line in enumerate(lines) if line.startswith("Process:"))
    rules_text = "\n".join(lines[start:end]).strip()
    return version, rules_text


def build_system_prompt(rules_text):
    # .replace, not .format: the JSON example in the prompt is full of braces.
    template = PROMPT_PATH.read_text(encoding="utf-8")
    return template.replace("{rubric}", rules_text)


def build_user_message(question, chunks, answer_text):
    """chunks: list of dicts with display_id, document, text, in retrieval order."""
    excerpts = "\n\n".join(
        f"[{c['display_id']}, {c['document']}] {c['text']}" for c in chunks
    )
    return (
        f"Question: {question}\n\n"
        f"Source excerpts the answerer was given:\n\n{excerpts}\n\n"
        f"Answer to check:\n\n{answer_text}"
    )


def call_model(system_prompt, user_message):
    response = client.messages.create(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT},
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    )
    if response.stop_reason == "max_tokens":
        raise RuntimeError("Judge output truncated by max_tokens.")
    text_parts = []
    for block in response.content:
        if block.type == "text":
            text_parts.append(block.text)
    return "".join(text_parts)


def parse_verdict(raw_text):
    """Pull the last ```json block out of the reply and check its shape.
    Raises ValueError with a reason if anything is off."""
    blocks = re.findall(r"```json\s*(.*?)```", raw_text, re.DOTALL)
    if not blocks:
        raise ValueError("no ```json block in reply")
    data = json.loads(blocks[-1])

    for key in ("broken_output", "sentences", "grounded", "tags"):
        if key not in data:
            raise ValueError(f"missing key: {key}")
    for item in data["sentences"]:
        if item.get("verdict") not in VERDICTS:
            raise ValueError(f"bad verdict: {item.get('verdict')!r}")
    return data


def judge(question, chunks, answer_text, system_prompt):
    """Return the parsed verdict plus the computed answer-level label.
    Retries once if the reply cannot be parsed."""
    user_message = build_user_message(question, chunks, answer_text)
    last_error = None
    for attempt in (1, 2):
        raw_text = call_model(system_prompt, user_message)
        try:
            data = parse_verdict(raw_text)
            break
        except (ValueError, json.JSONDecodeError) as error:
            last_error = f"attempt {attempt}: {error}"
    else:
        raise ValueError(f"could not parse judge reply ({last_error}): {raw_text[:300]}")

    if data["broken_output"]:
        grounded = None
    else:
        grounded = not any(s["verdict"] == "unsupported" for s in data["sentences"])

    return {
        "broken_output": data["broken_output"],
        "grounded": grounded,
        "model_grounded": data["grounded"],
        "mismatch": grounded is not None and grounded != data["grounded"],
        "tags": data["tags"],
        "sentences": data["sentences"],
    }


def chunks_for(chunk_ids, corpus):
    return [
        {
            "display_id": corpus[cid]["display_id"],
            "document": corpus[cid].get("document", ""),
            "text": corpus[cid]["text"],
        }
        for cid in chunk_ids
    ]


def print_result(result):
    print(f"  grounded (computed): {result['grounded']}   model said: {result['model_grounded']}"
          f"   mismatch: {result['mismatch']}   tags: {result['tags']}")
    for s in result["sentences"]:
        print(f"   - {s['verdict']:<12} {s['tags']}  {s['sentence'][:90]}")
        print(f"     reason: {s['reason'][:160]}")


def run_fixtures(system_prompt, corpus):
    chunk_ids = ["eu:article-99-3", "eu:article-100-2"]
    question = "What are the maximum fines for breaching the Article 5 prohibitions?"
    fixtures = [
        ("faithful, expect grounded",
         "Breaching the Article 5 prohibitions can lead to fines of up to EUR 35,000,000 "
         "or, for an undertaking, up to 7% of its total worldwide annual turnover, "
         "whichever is higher [Article 99(3)]."),
        ("fabricated 9% plus uncited outside knowledge, expect not grounded",
         "Breaching the Article 5 prohibitions can lead to fines of up to EUR 35,000,000 "
         "or, for an undertaking, up to 9% of its total worldwide annual turnover "
         "[Article 99(3)]. These fines are usually imposed by the European Commission."),
    ]
    chunks = chunks_for(chunk_ids, corpus)
    for name, answer_text in fixtures:
        print(f"\nFIXTURE: {name}")
        print_result(judge(question, chunks, answer_text, system_prompt))


def run_pool(system_prompt, corpus, rubric_version):
    sample = read_jsonl(SAMPLE_PATH)
    pool = {(r["question_id"], r["repeat"]): r for r in read_jsonl(POOL_PATH)}
    done = {(r["question_id"], r["repeat"]) for r in read_jsonl(OUT_PATH)}
    print(f"{len(done)} already judged, {len(sample)} in the sample.")

    consecutive_errors = 0
    for item in sample:
        key = (item["question_id"], item["repeat"])
        if key in done:
            continue
        row = pool[key]
        chunks = chunks_for([c["chunk_id"] for c in row["retrieved"]], corpus)
        try:
            result = judge(row["question"], chunks, row["answer"], system_prompt)
        except Exception as error:
            consecutive_errors += 1
            append_jsonl(ERROR_PATH, {
                "question_id": key[0], "repeat": key[1], "error": str(error),
                "at": datetime.now(timezone.utc).isoformat(),
            })
            print(f"error on {key}: {error}")
            if consecutive_errors >= MAX_CONSECUTIVE_ERRORS:
                print("Too many errors in a row, stopping.")
                return
            continue

        consecutive_errors = 0
        append_jsonl(OUT_PATH, {
            "order": item["order"],
            "question_id": key[0],
            "repeat": key[1],
            **result,
            "judge_model": MODEL,
            "effort": EFFORT,
            "rubric_version": rubric_version,
            "judged_at": datetime.now(timezone.utc).isoformat(),
        })
        print(f"judged {item['order']:>3} {key}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pool", action="store_true", help="judge the 100 labelled answers")
    args = parser.parse_args()

    rubric_version, rules_text = load_rubric()
    system_prompt = build_system_prompt(rules_text)
    corpus = load_corpus()
    print(f"Judge {MODEL}, effort {EFFORT}, rubric {rubric_version}.")

    if args.pool:
        run_pool(system_prompt, corpus, rubric_version)
    else:
        run_fixtures(system_prompt, corpus)
"""

Citation-groundedness scorer, determinstic first pass before LLM judge

Due to its deterinistic nature, this scorer has its limitation. It does not judge whether a claim is sematically true to its source (that is for the LLM judge)
it does 2 main things:

1. logs a word overlap score per claim, which is not infromational as a groundeness signal, as we specifically instructed the LLM to paraphrase the information into plain English.
This will only come in useful when were are auditing why the 2 LLM judges disagree with each other or with hand labels, seeing wheher a judge groudedness calls correlate with surface word-matching

2. Hard fails a claim if it states a specific number that does not apear in its cited chunk. This is the real groundedness check.

"""

import re
import json
from citation_existence import normalise_citation

#Common words will be stripped before computing word overlap, as it is too frequent to signal anything about whether content matches source
STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "and", "or", "but", "if", "in", "on", "at", "to", "for", "of", "with",
    "shall", "must", "may", "this", "that", "these", "those", "as", "by",
    "from", "it", "its", "their", "such", 
}

CITATION_BRACKET_PATTERN = re.compile(r"\[([^\]]+)\]")

#Matches with whole or decimal numbers, optionally followed by a percent sign
NUMBER_PATTERN = re.compile(r"\d+(?:\.\d+)?%?")

#for numbers in prose rather than in digits. Starts at 2 because one is used as a pronoun 
WORD_NUMBERS = {
    "two": "2", "three": "3", "four": "4", "five": "5",
    "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14",
    "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18",
    "nineteen": "19", "twenty": "20",
}

WORD_NUMBER_PATTERN = re.compile(
    r"\b(" + "|".join(WORD_NUMBERS.keys()) + r")\b", re.IGNORECASE
)

#Digit groups joined by a space or comma, where every group after the first is exactly 3 digits. e.g. 35,000,000
GROUPED_NUMBER_PATTERN = re.compile(r"(?<!\d)\d{1,3}(?:[, ]\d{3})+(?!\d)")

#Percent sign (or "per cent"/"percent") seperated from its number by whitespace. e.g. "7 %"
SPACED_PERCENT_PATTERN = re.compile(r"(\d)\s+(?:%|per\s+cent\b|percent\b)", re.IGNORECASE)

#counts "one" only when it a time unit follows it. Elsewhere, it is a pronoun
ONE_TIME_UNIT_PATTERN = re.compile(r"\bone\s+(?:year|month|week|day|hour)s?\b", re.IGNORECASE)

#Magnitude words after a number: "35 million" means 35000000. Answers use these even though the corpus writes "35 000 000".
MAGNITUDES = {"thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000}
MAGNITUDE_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s+(thousand|million|billion)\b", re.IGNORECASE)

#Names of the two source documents. They contain digits but are never claims.
DOCUMENT_NAME_PATTERNS = [
    re.compile(r"\bAI RMF\s+\d+\.\d+", re.IGNORECASE),  # "AI RMF 1.0"
    re.compile(r"\b2024/1689\b"),                       # "Regulation (EU) 2024/1689"
]

#A list marker at the start of a line: "- ", "* ", "1. ", "2) "
LIST_MARKER_PATTERN = re.compile(r"^\s*(?:[-*\u2022]|\d+[.)])\s+")

def load_chunk_texts(nist_path, eu_path):
    """
    Read both corpus JSONL files and return {chunk_id: text} for every
    chunk. 
    """
    chunk_texts = {}

    for path in (nist_path, eu_path):
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                chunk = json.loads(line)
                chunk_texts[chunk["chunk_id"]] = chunk["text"]

    return chunk_texts

def remove_group_separators(match):
    """Turns the matched text '35 000 000' or '35,000,000' into '35000000'"""
    return re.sub(r"[ ,]", "", match.group())

def expand_magnitude(match):
    """Turns '35 million' into '35000000' and '1.5 million' into '1500000'"""
    number = float(match.group(1))
    multiplier = MAGNITUDES[match.group(2).lower()]
    return str(round(number * multiplier))

def extract_numbers(text):
    """Finds every number in a piece of text and returns them as canonical strings, 
    so the same value always has the same spelling
    
    Step 1 canonicalises: grouped digits become one number ("35 000 000" and "35,000,000" 
    becomes "35000000") and "7 %" becomes "7%" 
    Step 2 extracts: digits, spelled-out numbers and "one" when it is followed
    by a time unit (e.g. year, month)
    
    Limitation: the grouping rule is a heuristic. Two unrelated numbers that happen to sit
    together (e.g. Article 6, 111 where 6 and 111 are about completely different things) 
    would be merged into one. That is rare in this corpus"""

    text = GROUPED_NUMBER_PATTERN.sub(remove_group_separators, text)
    text = SPACED_PERCENT_PATTERN.sub(r"\1%", text)
    text = MAGNITUDE_PATTERN.sub(expand_magnitude, text)

    digit_numbers = NUMBER_PATTERN.findall(text)
    word_matches = WORD_NUMBER_PATTERN.findall(text)
    word_numbers = [WORD_NUMBERS[w.lower()] for w in word_matches]
    one_numbers = ["1" for _ in ONE_TIME_UNIT_PATTERN.findall(text)]
    return digit_numbers + word_numbers + one_numbers

def split_into_sentences(text):
    """Splits answer text into sentence on '.', '!', and '?'. simple heuristic, may missplit on abbrevations like art. 5. to be monitored and changed down the line if deemed neccessary"""
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    return[s for s in sentences if s]

def is_bare_citation(text):
    """True when a piece is only citation brackets plus punctuation or bold markers,
    e.g. '[Govern 1.4]' or '[Article 5].' These come from answers that put the
    citation after the full stop."""
    leftover = CITATION_BRACKET_PATTERN.sub("", text)
    return leftover.strip(" .,;:*") == ""

def split_into_units(answer_text):
    """Cuts an answer into lines first, so every bullet or numbered item stands alone,
    strips the list marker from the start of each line, then splits each line into sentences.
    A piece that is only a citation ('Sentence. [Govern 1.4]') is joined back onto the
    sentence before it on the same line. A citation alone on its own line is left as is.
    Assumes the model does not hard-wrap one sentence across several lines."""
    units = []
    for line in answer_text.split("\n"):
        line = LIST_MARKER_PATTERN.sub("", line.strip())
        if not line:
            continue

        merged = []
        for sentence in split_into_sentences(line):
            if merged and is_bare_citation(sentence):
                merged[-1] = merged[-1] + " " + sentence
            else:
                merged.append(sentence)
        units.extend(merged)
    return units

def extract_claims(answer_text, valid_ids=None):
    """Breaks an answer into (sentence, chunk_id) pairs. Sentences with no citation brakcet are skipped as a missing citation is different failure mode. sentence with more than one citation produces multiple pairs, one per citation pointed at same sentence text"""
    claims = []

    for sentence in split_into_units(answer_text):
        brackets = CITATION_BRACKET_PATTERN.findall(sentence)
        for raw_citation in brackets:
            chunk_id = normalise_citation(raw_citation, valid_ids=valid_ids) #uses function from citation_existence to convert citation into its canonical form
            if chunk_id:
                claims.append((sentence, chunk_id))

    return claims

def strip_citation_brackets(sentence):
    """Strips citation from sentence before checking. if not, it will match trivially"""
    return CITATION_BRACKET_PATTERN.sub("", sentence)

def compute_overlap(sentence, chunk_text):
    """fraction of the sentence's content appear in cited chunk's text. Not used as a gate, for logging in the later audit step"""
    clean_sentence = strip_citation_brackets(sentence)

    sentence_words = set(re.findall(r"[a-z]+", clean_sentence.lower())) - STOPWORDS
    chunk_words = set(re.findall(r"[a-z]+", chunk_text.lower())) - STOPWORDS

    if not sentence_words:
        return None #nothing left to compare

    matched = sentence_words & chunk_words
    return len(matched)/len(sentence_words)

def strip_document_names(text):
    """Removes the names of the two source documents ('AI RMF 1.0', '2024/1689').
    They contain digits but are never claims."""
    for pattern in DOCUMENT_NAME_PATTERNS:
        text = pattern.sub(" ", text)
    return text

def check_numbers_grounded(sentence, chunk_text, chunk_id=None):
    """Actual hard check. Pulls every number out of the sentence and confirms each one appears 
    in the cited chunk. Returns (all_grounded: bool, missing_numbers: list of str).
    chunk_id is optional. The numbers in the cited chunk's own id (the 24 and 1 in
    eu:article-24-1) count as present, because a chunk's text holds its clause number but
    not its article number, so a sentence naming the article it cites would otherwise fail."""
    clean_sentence = strip_citation_brackets(sentence)
    clean_sentence = strip_document_names(clean_sentence)
    sentence_numbers = extract_numbers(clean_sentence)

    chunk_numbers = set(extract_numbers(chunk_text))
    if chunk_id:
        chunk_numbers.update(NUMBER_PATTERN.findall(chunk_id))

    missing = [n for n in sentence_numbers if n not in chunk_numbers]
    return (len(missing) == 0, missing)

def score_answer(answer_text, chunk_texts):
    """Actual orchestration, runs both checks across every claim in an answer. Returns a list of per-claim result dicts"""
    results = []

    for sentence, chunk_id in extract_claims(answer_text, chunk_texts):
        chunk_text = chunk_texts.get(chunk_id)

        if chunk_text is None: #citation normalised fine but no text. Error handling, fails loudly. 
            results.append({
                "sentence": sentence,
                "chunk_id": chunk_id,
                "overlap" : None, 
                "numbers_grounded": False,
                "missing_numbers": ["<chunk text unavailable"],
            })
            continue

        overlap = compute_overlap(sentence, chunk_text)
        numbers_grounded, missing_numbers = check_numbers_grounded(sentence, chunk_text, chunk_id)

        results.append({
            "sentence": sentence,
            "chunk_id": chunk_id,
            "overlap": overlap,
            "numbers_grounded": numbers_grounded,
            "missing_numbers": missing_numbers
        })

    return results

if __name__ == "__main__":
    #test harness
    chunk_texts = load_chunk_texts("corpus/parsed/nist.jsonl", "corpus/parsed/eu_ai_act.jsonl")

    # A fake answer with three claims: one well-grounded paraphrase, one
    # with a number that matches its source, one with a fabricated number
    # that doesn't appear in its cited chunk.
    answer_text = (
        "Organisations must set clear policies assigning responsibility "
        "for oversight of human-AI systems [Govern 3.2]. "
        "This requirement does not override existing consumer protection "
        "law [Article 2(9)]. "
        "Providers must exercise human oversight within 96 hours of a "
        "high-risk incident [Article 14(2)]."
    )

    results = score_answer(answer_text, chunk_texts)

    for r in results:
        overlap_str = f"{r['overlap']:.2f}" if r["overlap"] is not None else "n/a"
        print(f"chunk={r['chunk_id']}")
        print(f"  sentence: {r['sentence']}")
        print(f"  overlap (informational): {overlap_str}")
        print(f"  numbers grounded: {r['numbers_grounded']}", end="")
        if r["missing_numbers"]:
            print(f"  (missing: {r['missing_numbers']})")
        else:
            print()
        print()


    



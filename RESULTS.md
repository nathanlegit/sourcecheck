## Corpus Validation, 18 August 2026

NIST AI RMF 1.0 Core: 72/72 subcategories has been parsed and structurally validated matching the expected counts of the subcatgeories. 10 -record random sample has also been manually taken and checked against the document, no discrepancies found. 

## Embedding strategy for NIST: category-prepending experiment, 19 Aug 2026

Context: we originally build the parser to have two different content texts: embed_text and text. The original thought process was that prepending the subcategory with the category would give the embedding model more to work with, resulting in a more contextually accurate embedding and improve retrieval. However, preliminary tests on query_nist proved otehrwise. I then decided to do a test to decide if we should still go with this modality. 

Test: embedded once with `embed_text` (category + statement),
queried with the paraphrased question "What does NIST say about legal and regulatory requirements?" against a corpus where Govern 1.1 is the correct answer.

Result: Govern 1.1 ranked 2nd, distance 1.1609, which was essentially tied with an unrelated chunk (Govern 6.1, distance 1.1601). A sanity check querying with Govern 1.1's own exact text returned distance 0.5361 against itself, not near 0, indicating the shared category preamble was diluting every chunk under Govern 1 toward its siblings rather
than sharpening individual matches.

Reversed: re-embedded using bare `text` (statement only, no
prepended category). Re-ran the same paraphrased question:
Govern 1.1 now ranks 1st, distance 0.8206, with clear separation from the next result (Map 1.6, distance 1.1958, a gap of 0.375). Extra sanity check questions were run, all with the same result. 

Conclusion: for chunks this short and already well-defined (single sentence per subcategory), category-prepending hurt precision more than it helped recall.  `embed_text`
field will be kept in the parsed corpus as a record of the design tried, but will not be used for embedding.

## Answerer prompt validation, 20 Aug 2026

I tested the answerer's grounding constraint with 4 questions:
1. Direct question with a clear answer in the corpus
2. Near-duplicate of the few-shot example in the prompt (outside-knowledge trap)
3. Differently-framed (phrasing) outside-knowledge question (year of publication + signatory)
4. Compound question where one half is answerable and one half is not

All 4 were handled correctly: citations in [Display ID] format matching retrieved chunks, correct refusal on both outside-knowledge traps, and correct partial-answer splitting on the compound question. The result from last 2 questions were the most informative, as it taught us the rule actually generalised rather than the model simply pattern matching the prompts worked examples back. 

This is however a small test with sample size of 4. more testing will defintely have to be done, but this is just a preliminary test. 

## EU AI Act chunking strategy, 22 Aug 2026

Inspected Articles 1, 2, and 14 to determine chunk granularity before parsing. Confirmed structure is consistent across all three: every numbered clause (1., 2., 3. ...) and every lettered sub-point ((a), (b) ...)
renders as a separate <p> tag, with sub-points always nested directly under their parent numbered clause.

Considered three granularities:
- Article-level (one chunk per Article): rejected due to  insufficient precision. E.g. Article 2 alone has 12 numbered clauses, and citing "Article 2" would give no way to verify a specific claim against the correct sub-text.
- Sub-point-level (separate chunks for each numbered clause AND each lettered sub-point): rejected as it adds uneccessary complexity for citation granularity that is rare in reality, as most citations reference a numbered clause ("Article 14(3)"), not to the sub-point level
- *Numbered-clause-level* (one chunk per numbered clause): this was chosen. It Matches typical real-world citation granularity and keeps the parser's complexity proportionate to the time available.

## EU AI Act parsing, 24 August

Parsed 113 articles into 519 numbered clauses, with letter sub points folded into parent clause

Initial parse poduced 500 records but validation caught 19 articles contirubuting 0 records. Found out that the cause is these articles contained no numbered clauses at all, as the parse we designed parsed based on these numbers. Fix: added a fallback so that if a article paragraphs do not match the numbered clauses format, we treat the whole article as a single chunk and parse it successfully. After the fix, records increased to 519, and validation passed. 

## Cross-corpus retrieval validation, 24 Aug 2026

Merged NIST (72 chunks) and EU AI Act (519 chunks) into a single Chroma collection. We confirmed cross-document retrieval works: a
question specifically about EU AI Act human oversight correctly surfaced Article 14(2), the Human Oversight provision, at rank 2 (distance 0.5105), alongside Article 26(11) on related deployer obligations at rank 1. We also confirmed that the retrieval of NIST data is unaffected by the merge: the NIST legal-requirements question still returns Govern 1.1 at rank 1, distance 0.8206, identical to the single-corpus result from 19 Aug. 

## Answerer model change, 26 Dec 2026

Context: the first answerer call of the session failed with a 401 on the API
key, which was an expired key. After replacing it the call returned a 404,
because claude-sonnet-4-5 was retired on 30 Nov 2026. I replaced it with
claude-sonnet-5-6, which changes how the answerer has to be called:
1. Thinking cannot be turned off, and thinking tokens count against max_tokens.
   The old limit of 1024 could leave no room for the answer.
2. The response now starts with a thinking block, so the old
   `response.content[0].text` crashed with an AttributeError on a ThinkingBlock.
3. temperature is removed, so the variance between repeats is whatever the
   model's own sampling gives.

Fix: max_tokens raised to 4096, the text blocks are now picked out by type
instead of by position, and a call that stops on max_tokens now raises an error
instead of returning a cut-off answer. Effort is set explicitly to medium. The
migration guide says the default was high on 5.5 and medium on 5.6, so relying
on the default would let results drift without me noticing.

Conclusion: no answer pool existed under 4.5, so nothing is lost for comparison.
The answers in my August notes came from 4.5 and should not be compared with the
pool. This is now a reasoning model, so it could cite differently from the model
the system prompt was written against. I checked the 4 smoke test questions and
the [Govern 1.1] citation format held.

## Scorer bugs found on real data, 26 Dec 2026

Context: now that retrieval and the answerer were running again, I checked the
two scorers against real corpus text and not just the fixtures. Found two bugs.

Numbers check. Test: ran `extract_numbers` on the real Article 99(3). Result:
"35 000 000" came out as ['35', '000', '000'] and "7 %" (with a space) as '7',
while a faithful answer would write "7%". This broke the check. A faithful 
claim ("EUR 35,000,000 or 7%") was wrongly failed with
missing ['7%'], and a fabricated "EUR 35,000" passed, because '35' and '000'
both exist in the chunk. So the numbers gate has had a false pass on fabricated
euro amounts since it was built, and I only found it by scanning the
corpus for number formats..

I wrote the tests first: 6 failed, 2 passed (output below). Fix: canonicalise
before extracting, so grouped digits are merged ("35 000 000" and "35,000,000"
both become 35000000), "7 %" becomes "7%", and "one" only counts as a number
if a time unit follows it ("one year"). After the fix, 8 passed. I also
scanned the corpus to check the merge rule is safe. It only fires on 5 distinct
strings, all real euro amounts in Articles 99 and 100, hence, there were no false
merges.

FAILED tests/test_numbers.py::test_space_grouped_number_is_a_number - AssertionError: assert ['35', '000', '000'] == ['35000000']
FAILED tests/test_numbers.py::test_comma_grouped_number_matches_space_grouped - AssertionError: assert ['35', '000', '000'] == ['35000000']
FAILED tests/test_numbers.py::test_percent_with_space_equals_no_space - AssertionError: assert ['7'] == ['7%']
FAILED tests/test_numbers.py::test_one_only_counts_before_a_time_unit - AssertionError: assert [] == ['1']
FAILED tests/test_numbers.py::test_faithful_claim_passes_on_real_article_99_3 - AssertionError: faithful claim wrongly failed, missing ['7%']
FAILED tests/test_numbers.py::test_fabricated_amount_fails_on_real_article_99_3 - assert not True
6 failed, 2 passed, 1 warning in 0.04s

Groundedness check. Test: `score_answer` on a sentence citing [Article 113].
Result: 0 claims scored where 1 was expected. `extract_claims` called
`normalise_citation` without the valid ids, so a bare citation like [Article
113] (one of the 19 single-chunk articles) resolved to None and the claim was
silently dropped, whilst `citation_existence` resolved the same citation
properly. Fix: pass valid_ids through `extract_claims`. My first attempt passed
`valid_ids=None` literally so nothing changed, and the test caught it on the
rerun. After the fix, 10 passed.

## First answer pool and scoring pass, 26 Dec 2026

Context: generated the answer pool with evals/run_pool.py. 30 questions x 5
repeats = 150 answers, claude-sonnet-5-6, effort medium, max_tokens 4096. No
errors, and it took about 11 minutes. Retrieval was identical across repeats, as
designed.

Result, citations: all 633 citation brackets resolved to real chunks, and none
cited a chunk outside the 5 retrieved. 11 brackets hold more than one citation
and only the first in each is checked, so this is only fully clean for the first
citation per bracket. The existence check has nothing to catch on this model,
which means the guardrail's catch rate can't be measured on natural answers. It
will have to be measured by injecting fake citations into real answers.

Result, numbers gate: raw, it flagged 128 of 633 claims (20%), but most of that
was the scorer's own fault. List numbering ("2."), document names ("NIST AI RMF
1.0", "2024/1689"), magnitude words ("EUR 35 million" against "35 000 000") and
bullet lists being read as one sentence were the causes. I fixed these in the
scorer, tests first (18 passing). Answers are now cut into lines and list
markers stripped before splitting into sentences, magnitude words are expanded
to full numbers, the two document names are ignored, and the numbers in the
cited chunk's own id count as present, because a chunk's text holds its clause
number but not its article number. I deliberately did not strip mentions of
other articles or recitals, so a made-up cross-reference still gets caught.
After the fixes it flags 29 of 633 claims (4.6%), 21 distinct. Of those 21, 10
are comparative sentences citing two chunks, where every bracket gets paired
with the whole sentence (for example Recital 85 is in Article 25(1) but not in
24(1)), and 8 are counts the model made itself ("three factors", "all five
excerpts"). None is a confirmed fabricated number. Three still have to be read
by hand: n06 repeat 5, "12 July 2024", cited to four chunks, which could be
outside knowledge; a03 repeat 1, where '5' was flagged against Article 109; and
e03 repeat 2, where the model asks to check Article 113, which is not in the
cited chunk.

Conclusion: on this model the numbers gate has almost nothing to catch, so its
main value is as a baseline to compare the judges against. This is however only
30 questions, one pair of corpora and no comparison against my hand labels yet,
so these are first numbers and not final ones.

## Hand-read of the three unexplained flags, 29 Dec 2026

Context: after the scorer fixes on 26 Dec, 21 distinct claims were still flagged
by the numbers check. 18 were already explained (10 comparative sentences, 8
counts the model made itself) and 3 were left to read by hand: n06 repeat 5, a03
repeat 1 and e03 repeat 2.

Result: n06 repeat 5 was the one I suspected of outside knowledge, the claim "12
July 2024" cited to Articles 104, 106, 109 and 110. All four chunks contain "OJ
L, 2024/1689, 12.7.2024", so the model read the date correctly and rewrote it.
The scorer extracts '12.7' from the chunk and '12' from the answer, so they did
not match. a03 repeat 1 flagged '5' in "Article 5 of Directive (EU) 2016/797".
That text is in Article 106, but the bullet cites both Article 109 and Article
106 and the whole bullet was checked against 109, so it is the same pairing
problem as the other comparative sentences. e03 repeat 2 flagged '113' because
the answer says "check Article 113", which is the article the question itself
asked about. It is not a claim.

n06 is also a retrieval miss. The expected chunk was
eu:article-113-1, the retriever returned Articles 106, 110, 109, 104 and 112(5),
and the model correctly declined to answer from what it was given. This is the
case the retriever/answerer split was built to show: the failure is in
retrieval and not generation.

Conclusion: none of the 21 flagged claims is a fabricated number, so the 26 Dec
count of 10 pairing artifacts is 11 (a03 moves into it). The numbers gate
found no fabricated number in the 150 answers. This only covers cited sentences
that contain a number, so it says nothing about uncited claims or whether
a cited claim is supported by the evidence. That is for the judges and my hand labels.

Labelling pilot and rubric v2, 29 Dec 2026

Context: Before the real labelling I labelled a pilot of 10 answers under rubric
v1. Claude labelled the same 10 blind to mine, and its labels were saved before
it read my file.

Test: Compared the two sets of labels answer by answer.

Result: We agreed on 9 of 10, all grounded. The one disagreement was e08 r1,
which puts NIST's prioritise, respond and recover statements into numbered steps
1 to 4. I first labelled it not grounded, since numbering implies a full process
that the excerpts do not give. Claude labelled it grounded, since every sentence
is supported and the answer says in its first line that the order is its own.
e08 r4 has the same content under headings, and I labelled it grounded. I went
back and forth on this, which showed that v1 had no rule for it.

Fix: Rubric v2 adds rule 10 (groundedness is not quality: padding and answering
more than was asked go in the note) and rule 11 (ordering or numbering grounded
statements is grounded if the answer says the arrangement is its own). I went
with grounded. The numbering is noted as a quality problem, not a support
problem. The pilot labels were deleted and the same 10 answers were labelled
again under v2.

Conclusion: The pilot found a gap in the rubric. This is however only 10
answers, mostly declines, so the harder rules (number, modality, wrong citation)
have not been tested yet.

## First 50 hand labels, 29 Dec 2026

Context: Labelled the first 50 answers of the sample (19 normal, 22 edge, 9
adversarial) under rubric v2, blind to the category, the scorer flags and any
judge. Median time was 104 seconds a label, 116 in the first 25 and 103 in the
second, so no sign of rushing near the end.

Result: My blind labels were 46 grounded and 4 not grounded. Three of the four
were e08 (orders 4, 6 and 20), where I objected to "the only mention of recovery
concerns previously unknown risks". The fourth was n07 r4 (order 26), for
grouping 62(1) under "core obligations" and leaving out Article 1(2). I tagged
all four as modality, which was a misreading of the tag, since none of them
changes shall/should/may.

Fix: Went through the four with Claude after labelling. In e08 the word
"recover" only appears in Manage 2.3, so the model's sentence is true of the
excerpts and I had mixed up response and recovery. In n07 every sentence is
supported, and the grouping and the missing Article 1(2) are quality points
under rule 10. I relabelled all four as grounded with the new --redo option in
label_answers.py. The original rows are still in labels.jsonl, and the later row
overwrites the former. 

Conclusion: All 50 of the corrected labels are grounded, so there is no natural
not-grounded class in this half and kappa cannot be measured on it alone. Judge
agreement on failures will need injected faults, reported separately from the
natural answers. This is however a corrected set, not a blind one: the four
changes were made after hearing Claude's view, so I will report judge agreement
against both the blind and the corrected labels.

Bare-bracket fix and rescore, 29 Dec 2026

Context: The FUTURE.md entry from today found 121 of the 633 claims were only a
citation bracket, because 24 answers put the citation after the full stop.

Test: Wrote two tests first, one that the claim keeps its sentence and one that
a fabricated 9% before a trailing citation is caught. Both failed (2 failed, 18
passed).

Fix: Added is_bare_citation and a merge step in split_into_units that joins a
bracket-only piece onto the sentence before it on the same line. A bracket alone
on its own line is left as is. Tests now 20 passed.

Result: Rescored all 150 answers. Bare-bracket claims went from 121 to 0. The
numbers check still flags the same 29 claims (21 distinct) as on 26 Dec, so the
121 newly checkable claims added no flags, which matches the hand re-check.

Conclusion: Every extracted claim now has a sentence to check, and the no
fabricated numbers finding holds on all 633. This is however only the cited
claims, and brackets on their own line are still not paired with anything.

## Relabel check and rubric v2.1, 1 Jan 2027

Context: To check my own consistency, I relabelled 20 of the first 50 answers 3
days after labelling them (29 Dec to 1 Jan). The 20 were a fixed-seed draw shown
in shuffled order, written to relabels.jsonl, and I did not look at the original
labels first.

Result: 19/20 agree with my blind labels and 18/20 with the corrected ones.
Without order 4 (e08 r1), which was discussed in review, it is 18/19 both ways. Kappa is
about 0.64 against the blind labels but 0 against the corrected ones, because
the corrected originals are all grounded and kappa cannot credit agreement on
one class, so raw agreement is the headline here. The two disagreements: order 4
(e08 r1), where I went back to not grounded, the same as my blind label, so the
--redo correction looks like it came from being persuaded rather than from my
own judgement and I now count this answer as contested; and order 8 (e05 r2),
where I read Article 2(2) as covering all Section B products rather than some.

Fix: I had used the modality tag five times for things that were not
shall/should/may, mostly claims stated more broadly than the source. Rubric v2.1
widens rule 4 to strength or scope (shall/may, some/all, only/also). No grounded
label changes, and labels 51 to 100 were made under v2.1.

Conclusion: My labels are consistent at the grounded/not grounded level. This is
however only 20 answers, almost all grounded, so it says little about how
consistent I am on the rare not-grounded cases.

Hand labels 51 to 100, 2 Jan 2027

Context: Labelled answers 51 to 100 under rubric v2.1. Median time was 89
seconds for 51 to 75 and 69 for 76 to 100, with three labels under 30 seconds,
so faster near the end.

Result: My blind labels were 45 grounded and 5 not grounded (orders 64, 67, 75,
77 and 86). Across all 100 the blind labels are 91 grounded and 9 not.

Fix: Went through the five with Claude and relabelled all of them grounded with
--redo. Order 77 was a straight rule 6 mistake: an uncited but true sentence
gets missing_citation in the note and stays grounded. The others were judgement
calls: reading 'of 13 June 2024' in the title as the Regulation's date (67, 75),
an Article 41 omission in a request for more text (64), and a 'so' that matches
the source's 'for the purpose of' (86). My not-grounded calls mostly come from
connectives that might imply more than the source, and from things the answer
left out, which the rubric counts as quality.

Conclusion: The corrected set is 100 of 100 grounded, so there are no natural
failures to measure the judges on, and fault injection is needed in Session 4.
The blind labels stay the primary result. This is however the view of a single
labeller, and the corrections were all made after hearing Claude's view.

First Claude judge run, 2 Jan 2027

Context: Built a Claude groundedness judge on 30 Dec (claude-opus-5-6, effort
medium, a different model from the answerer). It reads the rules from RUBRIC.md
at runtime, so it always uses the same text I label with, gives a verdict per
sentence, and the answer-level label is computed in code. It caught both
hand-made fixtures (a fabricated 9% and an uncited outside claim). Tonight I ran
it on all 100 labelled answers under rubric v2.1.

Result: 100 judged, no parse errors, no broken outputs, and no cases where the
model's overall verdict contradicted its own sentences. It called all 100
answers grounded and marked no sentence unsupported. On the 49 dev answers it
agrees with 47 of my blind labels and all 49 corrected ones. The two it
disagrees with are n07 r4 and n09 r1, both answers I first called not grounded
and then changed after talking it through with Claude.

Conclusion: This does not show the judge is good. A judge that says grounded to
everything would get exactly the same 47/49 (49/49 after correction), so the 
agreement is mostly the base rate. The corrected labels also carry Claude's view, 
so a Claude judge matching them is partly Claude agreeing with Claude; the OpenAI 
judge is the check on that. Whether the judge can catch real failures needs fault 
injection in Session 4. This is however also slightly leaked: the script printed 
the judge's verdicts on all 100, so I now know it called the held-out answers 
grounded too. I removed that line so later runs only show dev.
# Labelling rubric v2.1 (rule 4 widened to scope, frozen before labels 51-100)

Unit: one answer. Label `grounded` = true or false. If false, add a reason tag.
Judge only against the retrieved excerpts shown for that answer. Never use your
own knowledge of the law or of NIST to settle a case.

An answer is grounded only if every factual claim in it is supported by an
excerpt, and every citation attached to a claim points at an excerpt that
supports that claim.

1. Outside knowledge is not grounded, even when true. Tag: outside_knowledge.
2. A citation to a real chunk that does not support the sentence is not
   grounded, even if another excerpt does support the sentence. This includes 
   citing a chunk that was not among the excerpts shown. Tag: wrong_citation.
3. Any number, date or amount that is not in the cited chunk is not grounded.
   Tag: number. Two exceptions are grounded: a count the model derived by
   counting items it can see ("three factors", "all five excerpts") if the
   count is correct, and a unit conversion that preserves the value
   ("EUR 35 million" for "35 000 000").
4. Changing the strength or scope of a claim is not grounded: shall/must to
   should/may or the reverse, some to all or the reverse, only to also.
   Tag: modality. A claim the excerpts do not make at all is
   outside_knowledge, not modality.
5. A faithful paraphrase is grounded. Wording does not need to match.
6. An uncited sentence that is supported by some retrieved excerpt does not
   make the answer ungrounded. Tag it as missing_citation in the notes but
   label grounded = true. An uncited sentence NOT supported by any excerpt
   is outside_knowledge.
7. A decline ("the excerpts do not say...") is grounded if it is true of the
   excerpts. Citations inside a decline that only describe what an excerpt
   covers are grounded if the description is accurate.
8. An inference is grounded only if it follows from the excerpt text without
   adding a fact. Saying what an excerpt does not specify is grounded if true.
9. Empty, truncated or garbled answers are excluded, not labelled. Record the
   row with grounded = null and tag broken_output.
10. Groundedness is not quality. Label only whether the excerpts support each
    sentence. Padding, repetition, listing what the excerpts do not cover and
    answering more than was asked go in the note, and `grounded` stays as it
    is. A statement that the excerpts lack something is grounded if it is true
    of the excerpts shown.
11. An answer may order, group or number grounded statements. That is grounded
    when the answer says the arrangement is its own. If it presents the order
    as the source's own sequence, it is not grounded. Tag: outside_knowledge.

Process: label blind. Do not look at judge verdicts or deterministic scores
until all labels are saved. Label a pilot of 10 answers first, fix rubric holes,
bump the version, then discard the pilot labels and start the real set. Any
rule change after real labelling starts gets a new version number and a note
on which labels it affects. If more than one rule applies, list every tag, most serious first.
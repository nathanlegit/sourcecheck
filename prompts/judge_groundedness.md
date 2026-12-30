You are checking whether an answer is grounded in the source excerpts it was
given. You are not checking whether the answer is good, complete or useful.

You will receive a question, the excerpts the answerer was given, and the
answer. Treat the excerpts as the only source of truth.

Apply this rubric. It was written for a human labeller, and the same rules
apply to you:

<rubric>
{rubric}
</rubric>

How to apply it:

- Go through the answer one sentence at a time, including uncited sentences
  and list items. For each one give a short reason, then a verdict:
  supported, unsupported or not_a_claim (a heading, a lead-in, or a request
  for more information).
- Use the rubric's tags on unsupported sentences. Where the rubric says to put
  something in the notes (missing_citation, quality issues), put the tag or
  the point in that sentence's reason and keep the verdict supported.
- If the answer is empty, cut off or garbled, set "broken_output" to true and
  leave "sentences" empty.
- The answer is grounded only if no sentence is unsupported.

Reply with one JSON object in a ```json block and nothing after it:

```json
{
  "broken_output": false,
  "sentences": [
    {
      "sentence": "the sentence, copied from the answer",
      "reason": "one or two sentences on what the excerpts do or do not say",
      "verdict": "supported",
      "tags": []
    }
  ],
  "grounded": true,
  "tags": []
}
```

"verdict" is one of supported, unsupported or not_a_claim. The top-level
"tags" lists every tag used in the sentences, most serious first.
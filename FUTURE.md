## Fetch performance and optimisation for fetch_eu.py 22 August 2026

scripts/fetch_eu.py fetch 113 seperate pages and currently opens a new TCP connection and TLS handshake via a fresh request.get() call. Increases runtime by a substancial amount. 

Fix: to use request.session() to persist a single connection across all requests to the same host via connnection polling/keep alive. Applu when script needs to run again from scratch and for further improvement. 

## Known limitations to revisit, 26 Dec 2026

Article 3 (eu:article-3-1) is one 17,437 character chunk holding 68 definitions.
The default Chroma embedding model likely cuts off long inputs (around 256
tokens), so most of the definitions may be invisible to retrieval. I haven't
tested this. Fix: re-chunk Article 3 by definition, but that would invalidate
every pinned retrieval number, so it has to wait until the eval results are
final.

The groundedness scorer pairs every citation bracket with the whole sentence, so
comparative sentences that cite two chunks give false number failures. Only the
judge can handle these properly.

Brackets holding more than one citation are only checked on the first one, in
both scorers.

Counts the model derives itself ("three factors", "all five excerpts") are still
flagged, because `extract_numbers` cannot tell a count from a quantity. This was
8 of the 21 distinct flags in the first pool. Fix: ignore spelled-out numbers on
the answer side, but that would also stop catching a fabricated "within six
months", so it needs a decision.

## Date format gap in the numbers check, 29 Dec 2026

Dates written as "12.7.2024" in the chunks (Official Journal references) extract
as '12.7' and '2024', so an answer that writes "12 July 2024" gets flagged even
when it is correct. Fix: normalise "D.M.YYYY" and "D Month YYYY" to one form
before extracting. Only one claim in the 150 answers hit this, so it is not
urgent.

Citation after the full stop, 29 Dec 2026

Context: 24 of the 150 answers put the citation after the full stop ("... based
on organizational risk priorities. [Govern 1.4]") instead of before it. I only
noticed this while pilot labelling answer 6.

Test: Ran extract_claims over the whole pool and counted the claims whose text
is nothing but the bracket.

Result: 121 of the 633 claims are a bare bracket. They sit in 24 answers, and in
13 of those answers every claim is a bare bracket. For these the overlap and the
numbers check have no sentence to look at, so they pass without checking
anything. I re-ran the numbers check on the sentence before each bare bracket
and it flagged none of the 121, so the finding that no number is fabricated
still holds. The existence check is not affected. The 29 flags from 26 Dec are
therefore 29 of 512 checkable claims, not 29 of 633.

Fix: Not done yet. The plan is to join a bare bracket onto the unit before it in
split_into_units. This has to be done before the scorer is compared against the
judges.

Conclusion: The deterministic baseline was weaker than it looked on about one
claim in five. This is however only as good as the pairing. I assumed a bare bracket belongs to
the sentence just before it and did not check that by hand.
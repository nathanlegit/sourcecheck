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
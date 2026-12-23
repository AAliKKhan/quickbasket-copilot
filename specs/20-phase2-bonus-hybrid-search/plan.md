# Plan: Phase 2 Hybrid Search Bonus

## Approach

Keep `HelpSearch.search()` as the single public search seam. Retrieve dense vector scores for the indexed help chunks, add a local keyword relevance signal computed over the same chunks, and rank by a bounded hybrid score. No new dependencies, settings, endpoints, or network calls are needed.

## Search helpers (`copilot/knowledge.py`)

- Add `KEYWORD_BOOST = 0.6`, a small English question/function-word stop list, and token normalization:
  - lowercase and extract word tokens;
  - drop stop words;
  - normalize simple plural forms (`refunds`/`refund`, `policies`/`policy`).
- Add `keyword_tokens(text: str) -> list[str]`.
- Add `keyword_scores(query: str, documents: list[str]) -> list[float]`:
  - tokenize the query into unique terms;
  - compute document frequency and inverse document frequency over the supplied help chunks;
  - score each document by the IDF-weighted share of query terms it contains, bounded from 0 to 1;
  - return zeros for empty queries, empty documents, or no token overlap.
- Add `hybrid_score(dense_score: float, keyword_score: float) -> float`:
  - clamp inputs to 0..1;
  - return `min(1.0, dense + KEYWORD_BOOST * keyword)`.
  - Dense-only relevance is preserved, strong keyword matches can lift weak vector matches, and every score stays bounded.

## Hybrid retrieval (`HelpSearch.search`)

- Validate the collection/client first so existing missing-collection and unavailable-client errors keep their clear message.
- Read every help point with payload through paginated `client.scroll(...)`; decode `page_content` and metadata (`source`, `file`).
- Run dense vector search for all points (at least three requested) and map dense scores by `(text, source, file)`.
- Combine each indexed point with its keyword score, using `keyword` text built from the chunk source/title/heading plus chunk body.
- Rank candidates by hybrid score descending with deterministic tie-breaking, keep at most three, and return the existing result shape: `text`, `source`, `file`, `score`.
- Apply the existing `min_score` cutoff to the best hybrid score: below cutoff returns not found with no results; score equal to cutoff counts as found.
- Catch all retrieval/decoding failures and return the existing `{"found": False, "results": [], "error": "Help center is unavailable: ..."}` result.
- Preserve all non-search behavior and settings.

## Tests (`tests/test_phase2_hybrid_search_bonus.py`)

- Tokenization: casing, punctuation, stop words, simple plurals.
- Keyword scoring: informative terms outrank partial matches, unrelated chunks score zero, unknown terms do not create matches, empty inputs are safe.
- Hybrid score: bounded, dense-only preserved, keyword boost lifts weak dense matches and caps at one.
- Integration with in-memory Qdrant and fake embeddings:
  - exact chunk query stays first above 0.99 with at most three sorted results;
  - keyword-relevant help page is returned when dense similarity alone is below the cutoff;
  - unrelated query still returns not found;
  - unavailable collection/client still returns a clear error without crashing.
- Run the complete offline suite to confirm all prior Phase 1 and Phase 2 tests still pass.

## Documentation

- Mark `specs/20-phase2-bonus-hybrid-search` Done after the full suite passes.

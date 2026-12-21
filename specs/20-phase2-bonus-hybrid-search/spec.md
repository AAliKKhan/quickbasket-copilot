# Phase 2 Bonus: Hybrid Help Search

- Status: Draft

## Goal

Improve help-center search by combining the existing vector similarity search with keyword matching, so customers find the right help section even when their wording contains exact terms the embedding alone ranks weakly. Keep the existing `HelpSearch.search()` result shape, three-result limit, cutoff behavior, and offline testability unchanged.

## Requirements

- HS1. Tokenization for keyword matching is case-insensitive, splits words and numbers, ignores common English question words, and normalizes simple plural forms so `refund` and `refunds` match.
- HS2. Keyword scoring uses all indexed help chunks, weights query terms by how rare they are across the help collection, and returns a bounded relevance value where matching more informative query terms scores higher. Unknown query terms do not match any chunk.
- HS3. Hybrid search combines the dense vector score with a keyword boost over keyword-relevant chunks as well as the vector candidates. The final score stays between 0 and 1, and a chunk that was already relevant to vector search never drops below its dense score.
- HS4. A strongly matching keyword query can rescue a relevant chunk whose dense score is slightly below the cutoff, while unrelated queries and very weak dense matches still return not found.
- HS5. Exact chunk text still returns that chunk first with score above 0.99, results stay best-first and capped at three, and score equal to the cutoff still counts as found.
- HS6. If the vector store or keyword lookup fails, search still returns `found: false`, empty results, and a clear error without crashing.
- HS7. The search result contract stays `{"found", "results", "error"}` with each result containing `text`, `source`, `file`, and `score`; no new settings, packages, network calls in tests, or changes to other features are required.
- HS8. Automated tests cover tokenization, keyword scoring, hybrid ranking/rescue, cutoff and unrelated-query behavior, exact-match ordering, failure handling, and the full existing suite stays green.

## Acceptance

- A query with meaningful exact terms ranks the matching help page ahead of unrelated pages and brings back a relevant result.
- Exact chunk queries still score above 0.99 and return at most three ordered sources with unchanged fields.
- Unrelated queries still report not found, unavailable collections return a clear error, and `uv run pytest` passes offline.

# Plan: Help center knowledge base (Phase 2 Feature 4)

- Spec: specs/12-phase2-help-rag/spec.md

> A plan says HOW. Do not add new rules here. If a rule is missing, add it to the spec first.

## 1. Approach
Add the Phase 2 RAG dependencies and given help/customer/eval data without touching Phase 1 data. `copilot/config.py` reads embedding and Qdrant settings and is the only place where embedding/vector clients are created. `copilot/knowledge.py` loads Markdown pages, splits them at `##` headings and then by size with overlap, indexes chunks in a named Qdrant collection, and searches with a score cutoff. `copilot.cli` adds `rebuild-index`; `copilot.config rag` checks the embedding length and Qdrant connection. All automated tests use deterministic fake embeddings and in-memory Qdrant.

## 2. Files
| File | New or changed | What it does |
|---|---|---|
| `pyproject.toml` | Changed | Adds `langchain-qdrant` and `langchain-text-splitters` (FastAPI, Uvicorn and httpx are already present) |
| `uv.lock` | Changed | Records the new dependency resolution through `uv sync` |
| `.env.example` | Changed | Keeps Phase 1 settings and adds the Phase 2 embedding, Qdrant, database, frontend-origin and chat-limit settings |
| `.gitignore` | Changed | Ignores `db/` and `qdrant_data/` |
| `data/help/*.md` | New | Copies the 20 given help pages unchanged |
| `data/customers.json` | New | Copies the given customer data unchanged |
| `evals/help_cases.jsonl`, `evals/handover_cases.jsonl`, `evals/attacks_phase2.jsonl` | New | Copies the given Phase 2 eval cases without overwriting Phase 1 files |
| `copilot/config.py` | Changed | Adds `get_embeddings()`, `get_vector_client()` and the `rag` check while preserving the existing chat-model command |
| `copilot/knowledge.py` | New | Adds `load_help_pages`, `split_pages`, `build_index`, `HelpSearch` |
| `copilot/cli.py` | Changed | Adds the `rebuild-index` command while preserving existing commands |
| `tests/fakes.py` | Changed | Adds `fake_embeddings()` and `memory_qdrant()` |
| `tests/test_phase2_setup.py` | New | Offline setup/config tests for P1 to P6 |
| `tests/test_knowledge.py` | New | Offline RAG tests for K1 to K8 |
| `specs/12-phase2-help-rag/*` | Changed | Spec, plan and task tracking |

## 3. Data
Help pages are loaded as LangChain `Document` objects:
```python
Document(
    page_content="# Refund policy\n\n## Who can get a refund\nOnly delivered orders...",
    metadata={"file": "07-refund-policy.md", "title": "Refund policy"},
)
```
Chunks add `heading` and `source`:
```python
Document(
    page_content="## Who can get a refund\nOnly delivered orders can get a refund...",
    metadata={
        "file": "07-refund-policy.md",
        "title": "Refund policy",
        "heading": "Who can get a refund",
        "source": "Refund policy › Who can get a refund",
    },
)
```
Search result shape:
```python
{
    "found": True,
    "results": [
        {
            "text": "## Who can get a refund\nOnly delivered orders...",
            "source": "Refund policy › Who can get a refund",
            "file": "07-refund-policy.md",
            "score": 0.91,
        }
    ],
    "error": None,
}
```
On no match: `{"found": False, "results": [], "error": None}`. On store failure: `{"found": False, "results": [], "error": "Help center ..."}`.

## 4. Functions
| Function | Input | Output | Rules |
|---|---|---|---|
| `get_embeddings()` | none; reads `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `GOOGLE_API_KEY` | `GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL, output_dimensionality=EMBEDDING_DIM)` | P3, K3 |
| `get_vector_client()` | none; reads `QDRANT_URL`, `QDRANT_API_KEY`, `QDRANT_PATH` | `QdrantClient(url=..., api_key=...)` when URL is set, else `QdrantClient(path=...)` | P3, K4 |
| `python -m copilot.config rag` | command argument | Prints the embedding vector length and `Qdrant OK`; errors clearly if config/connection fails | P3 |
| `load_help_pages(folder="data/help")` | folder path | Sorted list of `Document`s, one per `.md`, metadata `file`, `title` from the first `# ` heading | K1 |
| `split_pages(pages, max_chars=800)` | documents and max size | Chunks split at `## ` headings, then long sections split with small overlap; metadata `file`, `title`, `heading`, `source` = `"Title › Heading"` | K2 |
| `build_index(client, embeddings, collection="quickbasket_help", folder="data/help")` | client, embeddings, collection, folder | Deletes existing collection, creates it with embedding size, stores all chunks, returns `{"pages": int, "chunks": int}` | K3, K4, K5 |
| `HelpSearch(client, embeddings, collection="quickbasket_help", min_score=0.6)` | client, embeddings, collection, cutoff | Search object | K4, K6, K7, K8 |
| `HelpSearch.search(query)` | text | `{"found", "results", "error"}` with at most 3 results, best first, score cutoff applied, errors caught | K6, K7, K8 |
| `python -m copilot.cli rebuild-index` | command | Calls `build_index` with configured collection and prints page/chunk counts; returns non-zero on setup error | K5 |
| `fake_embeddings()` | none | `DeterministicFakeEmbedding(size=64)` | P4 |
| `memory_qdrant()` | none | `QdrantClient(":memory:")` | P4 |

Configuration defaults when a Phase 2 setting is absent: `EMBEDDING_MODEL=gemini-embedding-001`, `EMBEDDING_DIM=768`, `QDRANT_PATH=qdrant_data`, `QDRANT_COLLECTION=quickbasket_help`, `MIN_SCORE=0.6`. `QDRANT_URL` and `QDRANT_API_KEY` default to empty. FastEmbed is not added because the configured Gemini key is used.

## 5. Screens
None in this feature. The terminal commands are checks for setup and index rebuilding; the customer web chat arrives in Feature 7.

## 6. Test plan
| Test name | Checks criterion | Test file |
|---|---|---|
| `test_P2_env_example_has_phase2_settings_and_phase1_settings` | P2-a | `tests/test_phase2_setup.py` |
| `test_P3_get_embeddings_builds_google_embeddings_without_network` | P3-a | `tests/test_phase2_setup.py` |
| `test_P3_get_embeddings_missing_key_or_bad_dim_raises` | P3-b | `tests/test_phase2_setup.py` |
| `test_P3_get_vector_client_cloud_or_local_path` | P3-c | `tests/test_phase2_setup.py` |
| `test_P3_rag_check_prints_length_and_qdrant_ok` | P3 | `tests/test_phase2_setup.py` |
| `test_P4_fake_embeddings_are_deterministic_and_64_dimensional` | P4-a | `tests/test_phase2_setup.py` |
| `test_P4_memory_qdrant_is_in_memory` | P4-b | `tests/test_phase2_setup.py` |
| `test_P5_gitignore_ignores_db_and_qdrant_data` | P5-a | `tests/test_phase2_setup.py` |
| `test_P1_no_langchain_community_dependency` | P1-a | `tests/test_phase2_setup.py` |
| `test_K1_load_help_pages_reads_all_twenty_pages_with_metadata` | K1-a | `tests/test_knowledge.py` |
| `test_K2_split_pages_records_heading_and_source` | K2-a | `tests/test_knowledge.py` |
| `test_K2_long_section_is_split_to_max_size_with_overlap` | K2-b | `tests/test_knowledge.py` |
| `test_K2_chunks_never_exceed_800_chars_for_given_help` | K2-b | `tests/test_knowledge.py` |
| `test_K3_K4_build_index_creates_collection_with_embedding_size` | K3-a, K4-a | `tests/test_knowledge.py` |
| `test_K5_build_index_returns_pages_and_chunks_and_stores_all` | K5-a | `tests/test_knowledge.py` |
| `test_K5_rebuild_twice_has_same_counts_and_no_duplicates` | K5-b | `tests/test_knowledge.py` |
| `test_K6_search_returns_at_most_three_best_first_with_source_and_score` | K6-a | `tests/test_knowledge.py` |
| `test_K7_search_below_cutoff_reports_not_found` | K7-a | `tests/test_knowledge.py` |
| `test_K8_search_failure_returns_clear_error_without_crash` | K8-a | `tests/test_knowledge.py` |
| `test_K8_search_missing_collection_returns_error` | K8-a | `tests/test_knowledge.py` |
| `test_cli_rebuild_index_prints_pages_and_chunks` | K5 | `tests/test_knowledge.py` |
| Full existing Phase 1 suite | P7-a | `tests/` |

## 7. Risks
- Qdrant client package APIs differ by version: inspect the installed version before writing `build_index`; verify with an in-memory client in tests.
- Google embedding construction must not make a network request or set `task_type`: test construction with a fake key and avoid live calls in pytest.
- Local Qdrant can lock files on Windows: tests use `memory_qdrant()`; close clients in tests where needed.
- Deterministic fake embeddings score exact chunk text near 1 but unrelated text low; use exact chunk text for K6 and a high cutoff for K7 to keep tests stable.
- Splitting must not lose section headings or exceed `max_chars`; test long synthetic sections and every given help page.
- Live `rag` verification needs the configured Google key and network; keep all automated tests offline and record live output separately.

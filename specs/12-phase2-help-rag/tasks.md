# Tasks: Help center knowledge base (Phase 2 Feature 4)

- Plan: specs/12-phase2-help-rag/plan.md

> Each task takes 30 minutes or less. Write tests before code. Tick [x] only when the check passes.

- [x] 1 (P1, P2, P4, P5, P6): Add the given help, customer and Phase 2 eval files; merge `.env.example` and `.gitignore`; add Phase 2 dependencies; add `fake_embeddings()` and `memory_qdrant()`; write offline setup tests | Files: `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`, `data/help/`, `data/customers.json`, `evals/`, `tests/fakes.py`, `tests/test_phase2_setup.py` | Done when: new setup tests are written first, then pass offline with no real keys
- [x] 2 (P3): Write config RAG tests and implement `get_embeddings()`, `get_vector_client()` and the `python -m copilot.config rag` check without breaking the existing chat-model command | Files: `copilot/config.py`, `tests/test_phase2_setup.py` | Done when: all config/setup tests pass
- [x] 3 (K1, K2): Write page-loading and splitting tests; implement `load_help_pages()` and `split_pages()` | Files: `copilot/knowledge.py`, `tests/test_knowledge.py` | Done when: K1/K2 tests pass and metadata includes file, title, heading and source
- [x] 4 (K3-K8): Write index, rebuild, search and error tests; implement `build_index()` and `HelpSearch` | Files: `copilot/knowledge.py`, `tests/test_knowledge.py` | Done when: K3-K8 tests pass using fake embeddings and in-memory Qdrant
- [ ] 5 (K5): Add the `rebuild-index` CLI command and its test | Files: `copilot/cli.py`, `tests/test_knowledge.py` | Done when: CLI test passes and existing CLI behavior is unchanged
- [ ] 6 (P3, K5): Run live `rag` check and `rebuild-index` with the configured Gemini key and Qdrant; verify counts and no duplicate chunks | Files: none (manual verification) | Done when: `uv run python -m copilot.config rag` prints the embedding length and `Qdrant OK`, and `rebuild-index` prints 20 pages with a stable chunk count
- [ ] Last: run `uv run pytest`, set the spec status to Done | Done when: all tests are green, including every Phase 1 test

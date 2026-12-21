# Spec: Help center knowledge base (Phase 2 Feature 4)

- Feature: 12 Phase 2 Feature 4: Help center knowledge base (RAG)
- Status: Draft
<!-- Draft = being written. Checked = you checked it against the brief. Done = merged. -->

> A spec says WHAT and WHY. Do not write code, file names or libraries here.

## 1. Goal
Customers need trustworthy answers from QuickBasket's help center, not guesses from the AI. This feature loads the help center pages, stores searchable knowledge chunks, and returns the best matching sections with their sources so the customer assistant can answer only from approved help content.

## 2. User stories
- As a customer, I want the assistant to find the right help-center section for my question, so that I get an accurate answer with a source.
- As a support lead, I want help pages rebuilt into a fresh index with one command, so that updated help content is searchable without duplicates.
- As a developer, I want to check the embedding model and vector store independently, so that setup problems are found before chat testing.

## 3. Rules
- P1: The Phase 2 project adds the required RAG and backend dependencies without removing Phase 1 dependencies or changing the Phase 1 feature contracts.
- P2: The new Phase 2 settings from the technical requirements are present in `.env.example` and in the active environment, while Phase 1 settings remain unchanged.
- P3: Configuration provides an embedding model from the settings and a vector-store client that uses Qdrant Cloud when a URL is set or a local folder otherwise. A setup check prints one embedding's length and confirms that Qdrant is reachable.
- P4: Tests can use a deterministic fake embedding model and an in-memory Qdrant client without network access.
- P5: The database folder and local Qdrant folder are never committed to version control.
- P6: At least three new setup tests work with Wi-Fi off.
- P7: All Phase 1 tests still pass unchanged.
- K1: The help pages in `data/help/` are the only source for help answers. Each page is a Markdown file with a title and sections.
- K2: Pages are split into chunks at their section headings. Long sections are split again into chunks of at most 800 characters with a small overlap. Each chunk remembers its page file, page title and section heading.
- K3: Every chunk is embedded with the embedding model named in the settings, and searches use the same model.
- K4: Chunks and embeddings are stored in the Qdrant collection named in the settings. A configured Qdrant Cloud address is used; otherwise a local folder is used.
- K5: Rebuilding deletes the collection, creates it again and stores every chunk. It prints the number of pages and chunks. Running it twice gives the same counts and no duplicates.
- K6: Searching returns at most the 3 best chunks, best first, each with its text, source label such as `Refund policy › Fresh items`, file and score.
- K7: When even the best chunk scores below the configured cutoff, the search reports "not found" with no weak results.
- K8: If the help center cannot be reached, the search returns a clear error and never crashes.

## 4. Acceptance criteria
- P1-a: Given the project is synced, when dependencies are checked, then all required Phase 2 packages are installed and no forbidden legacy package is required.
- P2-a: Given `.env.example`, when read, then every Phase 2 setting is documented and Phase 1 settings remain present.
- P3-a: Given a valid embedding key and embedding dimension, when the embedding model is created, then it uses the configured Google embedding model with the configured output dimension and does not call the network during construction.
- P3-b: Given a missing Google key or invalid embedding dimension, when embeddings are requested, then a clear configuration error is raised.
- P3-c: Given `QDRANT_URL` is set, when the vector client is created, then it uses that URL and API key; given `QDRANT_URL` is empty, then it uses the configured local path.
- P4-a: Given the fake embedding helper, when the same text is embedded twice, then the vectors are identical and have 64 dimensions.
- P4-b: Given the in-memory Qdrant helper, when it is created, then it is an in-memory Qdrant client that needs no disk or network.
- P5-a: Given `.gitignore`, when read, then `db/` and `qdrant_data/` are ignored.
- P6-a: Given the new setup tests, when they run with no network and no real keys, then all pass.
- P7-a: Given the full suite, when tests run, then every Phase 1 test still passes.
- K1-a: Given the help folder with 20 Markdown pages, when loaded, then 20 documents are returned with each file name, page title and full page text.
- K2-a: Given a help page with `##` sections, when split, then each chunk has the page file, page title, section heading and source `"Title › Heading"`.
- K2-b: Given a long section, when split, then every chunk is at most 800 characters, multiple chunks are produced when needed, and adjacent chunks overlap.
- K3-a: Given the fake embedding model, when the index is built, then every chunk is embedded with that same model and searching uses the same model.
- K4-a: Given the configured collection and fake in-memory client, when the index is built, then the collection exists with the embedding vector size.
- K5-a: Given the help folder, when the index is built, then the result reports 20 pages and the stored chunk count matches the generated chunks.
- K5-b: Given an existing index, when it is rebuilt, then the page and chunk counts are the same and the stored point count equals the chunk count with no duplicates.
- K6-a: Given an indexed help folder, when searching exact text from one chunk, then that chunk is among at most 3 results, results are best first, and each has text, source, file and score.
- K7-a: Given a query whose best score is below the cutoff, when searched, then the answer has `found` false, no results, and no error.
- K8-a: Given the Qdrant collection is missing or the client raises, when searched, then the answer has `found` false, a clear error and no exception.

## 5. Edge cases
- A help page with only one section still produces a titled chunk.
- Empty queries return "not found" without crashing.
- Rebuilding when no collection exists creates it; rebuilding when it exists deletes and replaces it.
- Very long sections must never produce a chunk over the configured maximum size.
- Search scores equal to the cutoff count as found.
- Missing or malformed embedding settings fail with a clear setup error, not a stack trace.

## 6. Not included
- Answering customer questions with the chat model (Feature 5).
- Creating ticket, handover or refund behavior (Feature 6).
- Uploading or editing help pages from the website.
- Hybrid keyword search, streaming, deployment or other bonuses.
- Using `data/policies.md` for customer help answers.

## 7. Questions and client answers
| Question | Client's answer |
|---|---|
| Should live RAG setup run with Gemini or the FastEmbed backup? | Use the configured Google key with `gemini-embedding-001`; FastEmbed is backup only if the lead asks. |
| Should rebuilding an existing index append or replace? | Delete and recreate the collection, then store all chunks so reruns do not duplicate. |

## 8. Change log
- v1 (2026-12-21): first version for Phase 2 Feature 4 based on the client brief and technical requirements.

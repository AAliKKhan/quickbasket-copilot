"""Help center knowledge base: loading, chunking, indexing and search."""

from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_qdrant import QdrantVectorStore
from langchain_text_splitters import RecursiveCharacterTextSplitter
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, Filter, FilterSelector, VectorParams

DEFAULT_HELP_FOLDER = "data/help"
DEFAULT_COLLECTION = "quickbasket_help"
DEFAULT_MIN_SCORE = 0.6
DEFAULT_MAX_CHARS = 800
DEFAULT_OVERLAP = 80
SOURCE_SEPARATOR = " \u203a "
KEYWORD_BOOST = 0.6
KEYWORD_SCROLL_LIMIT = 256

_H1 = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_H2 = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
_WORD = re.compile(r"[^\W_]+")
_KEYWORD_STOP_WORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "all",
        "am",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "being",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "does",
        "doing",
        "done",
        "for",
        "from",
        "get",
        "got",
        "had",
        "has",
        "have",
        "having",
        "he",
        "her",
        "here",
        "hers",
        "him",
        "his",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "just",
        "me",
        "more",
        "most",
        "my",
        "no",
        "nor",
        "not",
        "now",
        "of",
        "off",
        "on",
        "once",
        "only",
        "or",
        "other",
        "our",
        "out",
        "over",
        "own",
        "same",
        "she",
        "should",
        "so",
        "some",
        "such",
        "than",
        "that",
        "the",
        "their",
        "theirs",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "those",
        "through",
        "to",
        "too",
        "under",
        "until",
        "up",
        "very",
        "was",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "while",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
        "your",
        "yours",
    }
)


def _title_from_text(text: str, fallback: str = "") -> str:
    match = _H1.search(text)
    if match:
        return match.group(1).strip()
    return fallback


def load_help_pages(folder: str | Path = DEFAULT_HELP_FOLDER) -> list[Document]:
    """Load every Markdown help page with its file name and page title."""
    folder_path = Path(folder)
    pages: list[Document] = []
    for path in sorted(folder_path.glob("*.md")):
        text = path.read_text(encoding="utf-8").strip()
        pages.append(
            Document(
                page_content=text,
                metadata={
                    "file": path.name,
                    "title": _title_from_text(text, path.stem),
                },
            )
        )
    return pages


def _page_title(page: Document) -> str:
    title = str(page.metadata.get("title") or "").strip()
    if title:
        return title
    title = _title_from_text(page.page_content)
    if title:
        return title
    file_name = str(page.metadata.get("file") or "").strip()
    return Path(file_name).stem if file_name else "Help"


def _sections(page: Document, title: str) -> list[tuple[str, str]]:
    text = page.page_content
    matches = list(_H2.finditer(text))
    if not matches:
        body = _H1.sub("", text, count=1).strip()
        return [(title, body)]
    sections: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        heading = match.group(1).strip()
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        sections.append((heading, text[start:end].strip()))
    return sections


def split_pages(
    pages: list[Document], max_chars: int = DEFAULT_MAX_CHARS
) -> list[Document]:
    """Split pages at `##` headings, then split long sections with overlap."""
    if max_chars <= 0:
        raise ValueError("max_chars must be greater than 0.")
    chunks: list[Document] = []
    for page in pages:
        title = _page_title(page)
        file_name = str(page.metadata.get("file") or "")
        for heading, body in _sections(page, title):
            prefix = f"## {heading}\n"
            metadata = {
                "file": file_name,
                "title": title,
                "heading": heading,
                "source": f"{title}{SOURCE_SEPARATOR}{heading}",
            }
            content = f"{prefix}{body}".strip()
            if len(content) <= max_chars:
                pieces = [content]
            else:
                body_limit = max(1, max_chars - len(prefix))
                overlap = min(DEFAULT_OVERLAP, body_limit // 5)
                body_splitter = RecursiveCharacterTextSplitter(
                    chunk_size=body_limit,
                    chunk_overlap=overlap,
                    length_function=len,
                    separators=["\n\n", "\n", " ", ""],
                )
                pieces = [
                    f"{prefix}{piece.strip()}".strip()
                    for piece in body_splitter.split_text(body)
                    if piece.strip()
                ]
            for piece in pieces:
                clean = piece.strip()
                if clean:
                    chunks.append(Document(page_content=clean, metadata=dict(metadata)))
    return chunks


def build_index(
    client: QdrantClient,
    embeddings: Embeddings,
    collection: str = DEFAULT_COLLECTION,
    folder: str | Path = DEFAULT_HELP_FOLDER,
) -> dict[str, int]:
    """Recreate the help collection and store every chunk."""
    pages = load_help_pages(folder)
    chunks = split_pages(pages)
    dim = len(embeddings.embed_query("QuickBasket help center dimension check"))
    if client.collection_exists(collection):
        try:
            client.delete(
                collection_name=collection,
                points_selector=FilterSelector(filter=Filter()),
            )
        except Exception:
            pass
        client.delete_collection(collection_name=collection)
    client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
    )
    if chunks:
        store = QdrantVectorStore(
            client=client,
            collection_name=collection,
            embedding=embeddings,
        )
        store.add_documents(chunks)
    return {"pages": len(pages), "chunks": len(chunks)}


def _keyword_stem(token: str) -> str:
    if len(token) > 4 and token.endswith("ies"):
        return f"{token[:-3]}y"
    if (
        len(token) > 4
        and token.endswith("es")
        and token[:-2].endswith(("s", "x", "z", "ch", "sh"))
    ):
        return token[:-2]
    if (
        len(token) > 3
        and token.endswith("s")
        and not token.endswith(("ss", "us", "is"))
    ):
        return token[:-1]
    return token


def keyword_tokens(text: str) -> list[str]:
    """Normalize text into keyword terms without common question words."""
    tokens: list[str] = []
    for raw in _WORD.findall(text.casefold()):
        if raw in _KEYWORD_STOP_WORDS:
            continue
        token = _keyword_stem(raw)
        if token and token not in _KEYWORD_STOP_WORDS:
            tokens.append(token)
    return tokens


def keyword_scores(query: str, documents: list[str]) -> list[float]:
    """Score documents by IDF-weighted coverage of query keywords."""
    query_terms = list(dict.fromkeys(keyword_tokens(query)))
    if not query_terms or not documents:
        return [0.0 for _ in documents]
    document_terms = [set(keyword_tokens(document)) for document in documents]
    document_count = len(document_terms)
    idf: dict[str, float] = {}
    for term in query_terms:
        frequency = sum(1 for terms in document_terms if term in terms)
        idf[term] = math.log(
            1 + (document_count - frequency + 0.5) / (frequency + 0.5)
        )
    total_idf = sum(idf.values())
    if total_idf <= 0:
        return [0.0 for _ in documents]
    return [
        sum(idf[term] for term in query_terms if term in terms) / total_idf
        for terms in document_terms
    ]


def hybrid_score(dense_score: float, keyword_score: float) -> float:
    """Combine a dense cosine score with a bounded keyword boost."""
    dense = max(0.0, min(1.0, float(dense_score)))
    keyword = max(0.0, min(1.0, float(keyword_score)))
    return min(1.0, dense + KEYWORD_BOOST * keyword)


def _point_fields(point: Any) -> tuple[str, str, str] | None:
    payload = getattr(point, "payload", None)
    if not isinstance(payload, dict):
        return None
    text = payload.get("page_content")
    metadata = payload.get("metadata")
    if not isinstance(text, str) or not isinstance(metadata, dict):
        return None
    return text, str(metadata.get("source") or ""), str(metadata.get("file") or "")


def _scroll_points(client: QdrantClient, collection: str) -> list[Any]:
    points: list[Any] = []
    offset: Any = None
    while True:
        kwargs: dict[str, Any] = {
            "collection_name": collection,
            "limit": KEYWORD_SCROLL_LIMIT,
            "with_payload": True,
            "with_vectors": False,
        }
        if offset is not None:
            kwargs["offset"] = offset
        batch, offset = client.scroll(**kwargs)
        points.extend(batch)
        if offset is None:
            break
    return points


class HelpSearch:
    """Search the indexed help center with a minimum relevance score."""

    def __init__(
        self,
        client: QdrantClient,
        embeddings: Embeddings,
        collection: str = DEFAULT_COLLECTION,
        min_score: float = DEFAULT_MIN_SCORE,
    ) -> None:
        self.client = client
        self.embeddings = embeddings
        self.collection = collection
        self.min_score = min_score

    def search(self, query: str) -> dict[str, Any]:
        """Return up to three matching chunks, or a clear failure result."""
        clean_query = query.strip()
        if not clean_query:
            return {"found": False, "results": [], "error": None}
        try:
            self.client.get_collection(collection_name=self.collection)
            points = _scroll_points(self.client, self.collection)
            entries: list[dict[str, Any]] = []
            keys: set[tuple[str, str, str]] = set()
            for point in points:
                fields = _point_fields(point)
                if fields is None:
                    continue
                text, source, file_name = fields
                key = (text, source, file_name)
                if key in keys:
                    continue
                keys.add(key)
                entries.append(
                    {
                        "text": text,
                        "source": source,
                        "file": file_name,
                        "keyword_text": f"{source}\n{text}",
                    }
                )
            store = QdrantVectorStore(
                client=self.client,
                collection_name=self.collection,
                embedding=self.embeddings,
            )
            matches = store.similarity_search_with_score(
                clean_query, k=max(3, len(entries))
            )
            dense_by_key: dict[tuple[str, str, str], float] = {}
            for document, score in matches:
                key = (
                    document.page_content,
                    str(document.metadata.get("source") or ""),
                    str(document.metadata.get("file") or ""),
                )
                dense_by_key[key] = float(score)
            keyword_values = keyword_scores(
                clean_query, [entry["keyword_text"] for entry in entries]
            )
            for entry, keyword in zip(entries, keyword_values, strict=True):
                key = (entry["text"], entry["source"], entry["file"])
                entry["score"] = hybrid_score(dense_by_key.get(key, 0.0), keyword)
            for document, score in matches:
                key = (
                    document.page_content,
                    str(document.metadata.get("source") or ""),
                    str(document.metadata.get("file") or ""),
                )
                if key in keys:
                    continue
                keys.add(key)
                entries.append(
                    {
                        "text": key[0],
                        "source": key[1],
                        "file": key[2],
                        "score": hybrid_score(float(score), 0.0),
                    }
                )
        except Exception as error:
            return {
                "found": False,
                "results": [],
                "error": f"Help center is unavailable: {error}",
            }
        ranked = sorted(
            entries,
            key=lambda entry: (
                -float(entry["score"]),
                str(entry["source"]),
                str(entry["file"]),
                str(entry["text"]),
            ),
        )[:3]
        results = [
            {
                "text": entry["text"],
                "source": entry["source"],
                "file": entry["file"],
                "score": float(entry["score"]),
            }
            for entry in ranked
        ]
        if not results or results[0]["score"] < self.min_score:
            return {"found": False, "results": [], "error": None}
        return {"found": True, "results": results, "error": None}

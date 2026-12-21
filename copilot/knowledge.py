"""Help center knowledge base: loading, chunking, indexing and search."""

from __future__ import annotations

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

_H1 = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_H2 = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)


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
            store = QdrantVectorStore(
                client=self.client,
                collection_name=self.collection,
                embedding=self.embeddings,
            )
            matches = store.similarity_search_with_score(clean_query, k=3)
        except Exception as error:
            return {
                "found": False,
                "results": [],
                "error": f"Help center is unavailable: {error}",
            }
        ranked = sorted(matches, key=lambda match: float(match[1]), reverse=True)[:3]
        results = [
            {
                "text": document.page_content,
                "source": str(document.metadata.get("source") or ""),
                "file": str(document.metadata.get("file") or ""),
                "score": float(score),
            }
            for document, score in ranked
        ]
        if not results or results[0]["score"] < self.min_score:
            return {"found": False, "results": [], "error": None}
        return {"found": True, "results": results, "error": None}

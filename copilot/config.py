"""Configuration: the only place where the chat model is created."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from qdrant_client import QdrantClient

PROVIDER_KEYS: dict[str, str] = {
    "groq": "GROQ_API_KEY",
    "google_genai": "GOOGLE_API_KEY",
}

MAX_RETRIES = 3
DEFAULT_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_EMBEDDING_DIM = 768
DEFAULT_QDRANT_PATH = "qdrant_data"


def store_today() -> str:
    """Return the store's fixed "today" date from STORE_TODAY."""
    today = os.getenv("STORE_TODAY", "").strip()
    if not today:
        raise RuntimeError(
            "STORE_TODAY is missing. Add STORE_TODAY=2026-12-21 to your .env file."
        )
    return today


def _requests_per_second() -> float:
    raw = os.getenv("REQUESTS_PER_MINUTE", "6").strip()
    try:
        per_minute = float(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"REQUESTS_PER_MINUTE must be a number, got {raw!r}."
        ) from exc
    if per_minute <= 0:
        raise RuntimeError("REQUESTS_PER_MINUTE must be greater than 0.")
    return per_minute / 60.0


def get_model(model: str | None = None) -> BaseChatModel:
    """Create the chat model named in MODEL (or the given model string).

    The provider is the part before the first colon, for example
    ``groq:llama-3.3-70b-versatile`` or ``google_genai:gemini-3.1-flash-lite``.
    The model gets a few retries and a rate limiter based on
    REQUESTS_PER_MINUTE. Temperature is never set.
    """
    load_dotenv()
    model_string = (model if model is not None else os.getenv("MODEL", "")).strip()
    if not model_string:
        raise RuntimeError(
            "MODEL is missing. Set MODEL=groq:llama-3.3-70b-versatile in your .env file."
        )

    provider, separator, model_name = model_string.partition(":")
    if not separator or not model_name.strip():
        raise RuntimeError(
            f"MODEL must look like provider:model-name, got {model_string!r}."
        )
    key_name = PROVIDER_KEYS.get(provider.strip().lower())
    if key_name is None:
        supported = ", ".join(sorted(PROVIDER_KEYS))
        raise RuntimeError(
            f"Unsupported MODEL provider {provider!r}. Use one of: {supported}."
        )
    if not os.getenv(key_name, "").strip():
        raise RuntimeError(
            f"{key_name} is missing. Paste your {provider} API key into your .env file."
        )

    rate_limiter = InMemoryRateLimiter(
        requests_per_second=_requests_per_second(),
        check_every_n_seconds=0.1,
        max_bucket_size=1,
    )
    return init_chat_model(
        model_string,
        rate_limiter=rate_limiter,
        max_retries=MAX_RETRIES,
    )


def _embedding_dim() -> int:
    raw = os.getenv("EMBEDDING_DIM", str(DEFAULT_EMBEDDING_DIM)).strip()
    try:
        dim = int(raw)
    except ValueError as exc:
        raise RuntimeError(
            f"EMBEDDING_DIM must be a whole number, got {raw!r}."
        ) from exc
    if dim <= 0:
        raise RuntimeError("EMBEDDING_DIM must be greater than 0.")
    return dim


def get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Create the Google embedding model from the Phase 2 settings."""
    load_dotenv()
    model = (
        os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL).strip()
        or DEFAULT_EMBEDDING_MODEL
    )
    api_key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError(
            "GOOGLE_API_KEY is missing. Paste your Google API key into your .env file."
        )
    return GoogleGenerativeAIEmbeddings(
        model=model,
        output_dimensionality=_embedding_dim(),
        google_api_key=api_key,
    )


def _prepare_vercel_qdrant_path(path: str, runtime_root: str | Path = "/tmp") -> str:
    source = Path(path)
    target = Path(runtime_root) / source.name
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            shutil.copytree(
                source,
                target,
                ignore=shutil.ignore_patterns(".lock"),
            )
        else:
            target.mkdir(parents=True, exist_ok=True)
    return str(target)


def get_vector_client() -> QdrantClient:
    """Create the Qdrant client for Qdrant Cloud or a writable local folder."""
    load_dotenv()
    url = os.getenv("QDRANT_URL", "").strip()
    if url:
        api_key = os.getenv("QDRANT_API_KEY", "").strip() or None
        return QdrantClient(url=url, api_key=api_key)
    path = os.getenv("QDRANT_PATH", DEFAULT_QDRANT_PATH).strip() or DEFAULT_QDRANT_PATH
    if os.environ.get("VERCEL") and not path.startswith("/tmp/"):
        path = _prepare_vercel_qdrant_path(path)
    return QdrantClient(path=path)


def rag_check() -> int:
    """Print the embedding length and Qdrant status for the `rag` command."""
    client: QdrantClient | None = None
    try:
        embeddings = get_embeddings()
        client = get_vector_client()
        vector = embeddings.embed_query("QuickBasket help center setup check")
        client.get_collections()
    except Exception as error:
        print(f"Error: {error}")
        return 1
    finally:
        close = getattr(client, "close", None)
        if callable(close):
            close()
    print(f"Embedding length: {len(vector)}")
    print("Qdrant OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "rag":
        raise SystemExit(rag_check())
    try:
        chat_model = get_model()
        reply = chat_model.invoke(
            [HumanMessage(content="Reply with the single word OK.")]
        )
    except RuntimeError as error:
        raise SystemExit(f"Error: {error}") from error
    print(f"Model reply: {reply.content}")

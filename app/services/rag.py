import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from typing import Any

from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings

_STOP_WORDS = {
    "a",
    "about",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "can",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "my",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "when",
    "where",
    "which",
    "with",
    "you",
    "your",
}


@contextmanager
def _policy_index():
    settings.rag_index_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(settings.rag_index_path)) as connection:
        with connection:
            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS policy_chunks USING fts5(
                    content,
                    document_id UNINDEXED,
                    source UNINDEXED,
                    page UNINDEXED,
                    chunk_index UNINDEXED
                )
                """
            )
            yield connection


def ingest_pdf(path: Path, document_id: int, filename: str) -> int:
    loader = PyPDFLoader(str(path))
    pages = loader.load()
    text_pages = [page for page in pages if (page.page_content or "").strip()]
    if not text_pages:
        raise ValueError("The PDF contains no extractable text. Please upload a text-based PDF.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=150,
        length_function=len,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(text_pages)
    rows = [
        (
            chunk.page_content,
            str(document_id),
            filename,
            int(chunk.metadata.get("page", 0)) + 1,
            index,
        )
        for index, chunk in enumerate(chunks)
    ]

    with _policy_index() as connection:
        connection.execute("DELETE FROM policy_chunks WHERE document_id = ?", (str(document_id),))
        connection.executemany(
            """
            INSERT INTO policy_chunks (content, document_id, source, page, chunk_index)
            VALUES (?, ?, ?, ?, ?)
            """,
            rows,
        )
    return len(chunks)


def delete_document_chunks(document_id: int) -> None:
    with _policy_index() as connection:
        connection.execute("DELETE FROM policy_chunks WHERE document_id = ?", (str(document_id),))


def search_policy(query: str, k: int | None = None) -> list[dict[str, Any]]:
    terms = [
        term
        for term in re.findall(r"[^\W_]+", query.casefold())
        if len(term) > 2 and term not in _STOP_WORDS
    ]
    if not terms:
        return []

    match_query = " OR ".join(f'"{term}"' for term in dict.fromkeys(terms))
    with _policy_index() as connection:
        rows = connection.execute(
            """
            SELECT content, source, page
            FROM policy_chunks
            WHERE policy_chunks MATCH ?
            ORDER BY bm25(policy_chunks)
            LIMIT ?
            """,
            (match_query, k or settings.rag_top_k),
        ).fetchall()

    citations: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None, str]] = set()
    for content, source, page in rows:
        snippet = " ".join((content or "").split())
        source = str(source or "policy")
        page = int(page) if page is not None else None
        key = (source, page, snippet[:120])
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            {
                "source": source,
                "page": page,
                "snippet": snippet[:700],
            }
        )
    return citations

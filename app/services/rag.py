import threading
from pathlib import Path
from typing import Any

from langchain_chroma import Chroma
from langchain_community.document_loaders import PyPDFLoader
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.config import settings

_embeddings: HuggingFaceEmbeddings | None = None
_vectorstore: Chroma | None = None
_lock = threading.Lock()


def get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        with _lock:
            if _embeddings is None:
                _embeddings = HuggingFaceEmbeddings(
                    model=settings.embedding_model,
                    model_kwargs={"device": "cpu"},
                    encode_kwargs={"normalize_embeddings": True},
                )
    return _embeddings


def get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is None:
        with _lock:
            if _vectorstore is None:
                _vectorstore = Chroma(
                    collection_name="intellisupport_policies",
                    embedding_function=get_embeddings(),
                    persist_directory=str(settings.chroma_dir),
                )
    return _vectorstore


def reset_rag_state() -> None:
    global _embeddings, _vectorstore
    _embeddings = None
    _vectorstore = None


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

    for index, chunk in enumerate(chunks):
        page_number = int(chunk.metadata.get("page", 0)) + 1
        chunk.metadata.update(
            {
                "document_id": str(document_id),
                "source": filename,
                "page": page_number,
                "chunk_index": index,
            }
        )

    store = get_vectorstore()
    store.delete(where={"document_id": str(document_id)})
    ids = [f"doc-{document_id}-chunk-{index}" for index in range(len(chunks))]
    store.add_documents(chunks, ids=ids)
    return len(chunks)


def delete_document_chunks(document_id: int) -> None:
    try:
        get_vectorstore().delete(where={"document_id": str(document_id)})
    except Exception:
        pass


def search_policy(query: str, k: int | None = None) -> list[dict[str, Any]]:
    store = get_vectorstore()
    try:
        if store._collection.count() == 0:
            return []
    except Exception:
        return []

    results = store.similarity_search_with_score(query, k=k or settings.rag_top_k)
    citations: list[dict[str, Any]] = []
    seen: set[tuple[str, int | None, str]] = set()
    for doc, distance in results:
        if float(distance) > settings.rag_max_distance:
            continue
        metadata = doc.metadata or {}
        snippet = " ".join((doc.page_content or "").split())
        source = str(metadata.get("source", "policy"))
        page = metadata.get("page")
        page = int(page) if isinstance(page, int) else None
        key = (source, page, snippet[:120])
        if key in seen:
            continue
        seen.add(key)
        citations.append(
            {
                "source": source,
                "page": page,
                "snippet": snippet[:700],
                "score": round(float(distance), 3),
            }
        )
    return citations

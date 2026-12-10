"""Thin wrapper around Chroma.

Per-user isolation: every chunk is stored with `user_id` in its metadata, and
EVERY query in this file adds a `user_id` filter. Routes never talk to Chroma
directly, so this is the one place the rule has to be right (and it's tested
in tests/test_retrieval.py::test_user_isolation).
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import chromadb

from app.core.config import get_settings
from app.services.chunking import Chunk
from app.services.embeddings import get_embedder


@dataclass
class StoredChunk:
    document_id: int
    filename: str
    page: int | None
    chunk_index: int
    text: str
    similarity: float  # cosine similarity in [-1, 1]; higher = more similar


class VectorStore:
    def __init__(self, path: str, collection: str, embedder_name: str):
        self.client = chromadb.PersistentClient(path=path) if path else chromadb.EphemeralClient()
        # Vectors from different embedding models are not comparable, so each
        # model gets its own collection (e.g. "doc_chunks_onnx-all-MiniLM-L6-v2").
        safe = re.sub(r"[^a-zA-Z0-9._-]", "-", f"{collection}_{embedder_name}")[:60]
        self.collection_name = safe
        self.collection = self._get_collection()

    def _get_collection(self):
        return self.client.get_or_create_collection(
            self.collection_name, metadata={"hnsw:space": "cosine"}, embedding_function=None
        )

    def add_chunks(
        self, *, user_id: int, document_id: int, filename: str, chunks: list[Chunk], embeddings: list[list[float]]
    ) -> None:
        if not chunks:
            return
        metadatas: list[dict[str, Any]] = [
            {
                "user_id": user_id,
                "document_id": document_id,
                "filename": filename,
                "page": c.page if c.page is not None else -1,  # Chroma metadata can't be None
                "chunk_index": c.chunk_index,
            }
            for c in chunks
        ]
        self.collection.add(
            ids=[f"{document_id}-{c.chunk_index}" for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=metadatas,
        )

    def query(
        self, *, user_id: int, embedding: list[float], n_results: int, document_ids: list[int] | None = None
    ) -> list[StoredChunk]:
        where: dict[str, Any] = {"user_id": user_id}
        if document_ids:
            where = {"$and": [{"user_id": user_id}, {"document_id": {"$in": document_ids}}]}
        res = self.collection.query(query_embeddings=[embedding], n_results=n_results, where=where)
        out: list[StoredChunk] = []
        for text, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0], strict=True):
            page = int(meta["page"])
            out.append(
                StoredChunk(
                    document_id=int(meta["document_id"]),
                    filename=str(meta["filename"]),
                    page=None if page < 0 else page,
                    chunk_index=int(meta["chunk_index"]),
                    text=text,
                    similarity=1.0 - float(dist),  # Chroma returns cosine *distance*
                )
            )
        return out

    def delete_document(self, *, user_id: int, document_id: int) -> None:
        self.collection.delete(where={"$and": [{"user_id": user_id}, {"document_id": document_id}]})

    def reset(self) -> None:
        """Drop everything (tests / evaluation only)."""
        self.client.delete_collection(self.collection_name)
        self.collection = self._get_collection()


@lru_cache
def get_vector_store() -> VectorStore:
    s = get_settings()
    return VectorStore(s.chroma_path, s.chroma_collection, get_embedder().name)

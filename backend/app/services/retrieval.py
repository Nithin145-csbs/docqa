"""Retrieval: question -> the most relevant chunks of the user's documents.

Two stages:
  1. Vector search: fetch `fetch_k` candidates by embedding similarity.
  2. Rerank (optional): re-score candidates with a hybrid score
         score = alpha * vector_similarity + (1 - alpha) * keyword_overlap
     and keep the best `top_k`.

Why add keywords? Small embedding models are good at meaning but weak at exact
tokens like "clause 12", "Rs. 18,000" or "Koramangala". Keyword overlap rescues
those. Example for "What is the lock-in period?":

    chunk A  vector=0.52 keywords=1.00 (mentions "lock-in period") -> 0.66
    chunk B  vector=0.55 keywords=0.00 (about "notice period")     -> 0.39

Plain vector search ranks B first; the hybrid ranks A first.
"""

import re
from dataclasses import dataclass

from app.core.config import get_settings
from app.services.cache import TTLCache
from app.services.chunking import with_header
from app.services.embeddings import Embedder, get_embedder
from app.services.vector_store import StoredChunk, VectorStore, get_vector_store

_WORD = re.compile(r"[a-z0-9]+(?:[-'][a-z0-9]+)*")
_STOPWORDS = set(
    """a an the is are was were be been being of to in on at for from by with about as into and or not no
    what which who whom whose when where why how do does did can could should would will shall may might must
    i me my we our you your he she it its they them their this that these those there here any all
    have has had if then than so such per under over up down out off much many tell please""".split()
)

_embedding_cache = TTLCache(max_items=get_settings().cache_max_items, ttl_seconds=get_settings().cache_ttl_seconds)


@dataclass(frozen=True)
class RetrievalConfig:
    top_k: int = 4
    fetch_k: int = 12
    rerank: bool = True
    alpha: float = 0.7
    doc_header: bool = True  # include the file name when keyword-scoring (see chunking.with_header)

    @classmethod
    def from_settings(cls) -> "RetrievalConfig":
        s = get_settings()
        return cls(top_k=s.top_k, fetch_k=s.fetch_k, rerank=s.rerank, alpha=s.rerank_alpha)


@dataclass
class RetrievedChunk(StoredChunk):
    score: float = 0.0  # final ranking score (hybrid if reranked, else = similarity)


def terms(text: str) -> set[str]:
    out: set[str] = set()
    for w in _WORD.findall(text.lower()):
        if w in _STOPWORDS or len(w) < 2:
            continue
        out.add(w[:-1] if len(w) > 3 and w.endswith("s") else w)  # crude plural stemming
    return out


def keyword_overlap(query: str, passage: str) -> float:
    """Fraction of the question's content words that appear in the passage (0..1)."""
    q = terms(query)
    if not q:
        return 0.0
    return len(q & terms(passage)) / len(q)


def embed_query(text: str, embedder: Embedder) -> list[float]:
    key = (embedder.name, text)
    if get_settings().cache_enabled and (hit := _embedding_cache.get(key)) is not None:
        return hit
    vec = embedder.embed([text])[0]
    _embedding_cache.set(key, vec)
    return vec


def rerank(query: str, candidates: list[StoredChunk], alpha: float, doc_header: bool = True) -> list[RetrievedChunk]:
    scored = []
    for c in candidates:
        keywords = keyword_overlap(query, with_header(c.filename, c.text) if doc_header else c.text)
        scored.append(RetrievedChunk(**vars(c), score=alpha * c.similarity + (1 - alpha) * keywords))
    return sorted(scored, key=lambda c: c.score, reverse=True)


def retrieve(
    user_id: int,
    query: str,
    config: RetrievalConfig | None = None,
    document_ids: list[int] | None = None,
    store: VectorStore | None = None,
    embedder: Embedder | None = None,
) -> list[RetrievedChunk]:
    config = config or RetrievalConfig.from_settings()
    store = store or get_vector_store()
    embedder = embedder or get_embedder()

    vec = embed_query(query, embedder)
    n = max(config.fetch_k, config.top_k) if config.rerank else config.top_k
    candidates = store.query(user_id=user_id, embedding=vec, n_results=n, document_ids=document_ids)
    if config.rerank:
        ranked = rerank(query, candidates, config.alpha, config.doc_header)
    else:
        ranked = [RetrievedChunk(**vars(c), score=c.similarity) for c in candidates]
    return ranked[: config.top_k]


def clear_embedding_cache() -> None:
    _embedding_cache.clear()

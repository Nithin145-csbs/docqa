"""Embedding providers behind one small interface.

An embedding turns text into a list of numbers (a vector) so that texts with
similar meaning end up close together:

    embed("How much is the deposit?")   ~ close to ~   embed("Security deposit: Rs. 50,000")
    embed("How much is the deposit?")   ~  far from ~  embed("Pets are not allowed")

Providers:
  - OnnxEmbedder:   all-MiniLM-L6-v2 (384 dims) running locally. Free, no API key.
  - VoyageEmbedder: Voyage AI API (Anthropic's recommended embeddings partner).
  - HashEmbedder:   bag-of-words hashing. NOT semantic, but deterministic and
                    instant - perfect for unit tests and CI.
"""

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

_TOKEN = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str]) -> list[list[float]]: ...


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class HashEmbedder:
    name = "hash"

    def __init__(self, dims: int = 512):
        self.dims = dims

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for text in texts:
            vec = [0.0] * self.dims
            for tok in _TOKEN.findall(text.lower()):
                h = int(hashlib.md5(tok.encode()).hexdigest(), 16)
                vec[h % self.dims] += 1.0 if (h >> 8) % 2 else -1.0
            out.append(_normalize(vec))
        return out


class OnnxEmbedder:
    name = "onnx-all-MiniLM-L6-v2"

    def __init__(self) -> None:
        # Imported lazily: loading onnxruntime takes ~1s and isn't needed in tests.
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        self._fn = ONNXMiniLM_L6_V2()

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [[float(x) for x in v] for v in self._fn(texts)]


class VoyageEmbedder:
    name = "voyage"

    def __init__(self, api_key: str, model: str) -> None:
        import httpx

        if not api_key:
            raise RuntimeError("VOYAGE_API_KEY is required when EMBEDDING_PROVIDER=voyage")
        self._client = httpx.Client(
            base_url="https://api.voyageai.com/v1", headers={"Authorization": f"Bearer {api_key}"}, timeout=30
        )
        self.model = model
        self.name = f"voyage-{model}"

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.post("/embeddings", json={"input": texts, "model": self.model})
        resp.raise_for_status()
        return [item["embedding"] for item in resp.json()["data"]]


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    if s.embedding_provider == "hash":
        return HashEmbedder()
    if s.embedding_provider == "voyage":
        return VoyageEmbedder(s.voyage_api_key, s.voyage_model)
    return OnnxEmbedder()

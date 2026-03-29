"""Lazy-loaded embedding manager using sentence-transformers.

Model loads only on first use (~80MB download on first run, ~1-2s load time).
Uses all-MiniLM-L6-v2: 22M params, 384-dim, CPU-friendly, well-proven.
"""
from __future__ import annotations

import threading

import numpy as np
import structlog

log = structlog.get_logger()

_instance: EmbeddingManager | None = None
_instance_lock = threading.Lock()


class EmbeddingManager:
    """Thread-safe, lazy-loaded embedding model with caching."""

    def __init__(self, model_name: str = "all-MiniLM-L6-v2"):
        self.model_name = model_name
        self._model = None
        self._load_lock = threading.Lock()
        self._cache: dict[str, np.ndarray] = {}

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        with self._load_lock:
            if self._model is not None:
                return
            log.info("embeddings.loading", model=self.model_name)
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
            log.info("embeddings.loaded", model=self.model_name)

    def embed(self, text: str) -> np.ndarray:
        """Embed a single text string. Returns L2-normalized 384-dim float32 array.

        Results are cached by text string for the process lifetime.
        """
        if text in self._cache:
            return self._cache[text]
        self._ensure_loaded()
        result = self._model.encode(
            text, normalize_embeddings=True, show_progress_bar=False
        )
        self._cache[text] = result
        return result

    def embed_batch(self, texts: list[str]) -> np.ndarray:
        """Batch-embed multiple texts. Returns shape (N, 384).

        Checks cache first, only encodes uncached texts.
        """
        if not texts:
            return np.empty((0, 384), dtype=np.float32)

        results = [None] * len(texts)
        uncached_indices = []
        uncached_texts = []

        for i, text in enumerate(texts):
            if text in self._cache:
                results[i] = self._cache[text]
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if uncached_texts:
            self._ensure_loaded()
            encoded = self._model.encode(
                uncached_texts,
                normalize_embeddings=True,
                batch_size=64,
                show_progress_bar=False,
            )
            for idx, text, emb in zip(uncached_indices, uncached_texts, encoded):
                self._cache[text] = emb
                results[idx] = emb

        return np.array(results, dtype=np.float32)

    @staticmethod
    def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
        """Cosine similarity between two L2-normalized embeddings (= dot product)."""
        return float(np.dot(a, b))

    @staticmethod
    def cosine_similarity_matrix(
        query: np.ndarray, corpus: np.ndarray
    ) -> np.ndarray:
        """Cosine similarities between a query and a corpus matrix.

        Args:
            query: shape (384,)
            corpus: shape (N, 384)

        Returns:
            shape (N,) of similarity scores
        """
        return corpus @ query

    @staticmethod
    def to_bytes(embedding: np.ndarray) -> bytes:
        """Serialize embedding for SQLite BLOB storage."""
        return embedding.astype(np.float32).tobytes()

    @staticmethod
    def from_bytes(blob: bytes) -> np.ndarray:
        """Deserialize embedding from SQLite BLOB."""
        return np.frombuffer(blob, dtype=np.float32).copy()


def get_embedding_manager(model_name: str = "all-MiniLM-L6-v2") -> EmbeddingManager:
    """Return the singleton EmbeddingManager instance."""
    global _instance
    if _instance is not None:
        return _instance
    with _instance_lock:
        if _instance is not None:
            return _instance
        _instance = EmbeddingManager(model_name)
        return _instance
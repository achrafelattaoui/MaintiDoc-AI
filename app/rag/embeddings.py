"""Embedding providers for text (BGE-M3) and visual items (CLIP ViT-B-32)."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Protocol

from PIL import Image

from app.core.config import get_settings


class TextEmbedderProtocol(Protocol):
    """Protocol for text embedding generation."""

    def embed_text(self, text: str) -> list[float]:
        """Generate a dense embedding vector for a single text."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embedding vectors for a list of texts."""
        ...


class VisualEmbedderProtocol(Protocol):
    """Protocol for visual and cross-modal embedding generation."""

    def embed_image(self, image_data: bytes | Path | str) -> list[float]:
        """Generate an embedding vector for an image."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding vector for a text query in the visual space."""
        ...


class MockTextEmbedder:
    """Deterministic hash-based text embedder for fast unit testing without models."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or get_settings().TEXT_EMBEDDING_DIM

    def embed_text(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        vec = []
        for i in range(self.dim):
            byte_val = digest[i % len(digest)]
            vec.append((float(byte_val) / 128.0) - 1.0)
        norm = sum(x * x for x in vec) ** 0.5 or 1.0
        return [round(x / norm, 6) for x in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self.embed_text(t) for t in texts]


class MockVisualEmbedder:
    """Deterministic hash-based visual embedder for fast unit testing without models."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or get_settings().VISUAL_EMBEDDING_DIM

    def embed_image(self, image_data: bytes | Path | str) -> list[float]:
        if isinstance(image_data, (str, Path)):
            raw = Path(image_data).read_bytes()
        else:
            raw = image_data
        digest = hashlib.sha256(raw).digest()
        vec = []
        for i in range(self.dim):
            byte_val = digest[i % len(digest)]
            vec.append((float(byte_val) / 128.0) - 1.0)
        norm = sum(x * x for x in vec) ** 0.5 or 1.0
        return [round(x / norm, 6) for x in vec]

    def embed_query(self, query: str) -> list[float]:
        digest = hashlib.sha256(query.encode("utf-8")).digest()
        vec = []
        for i in range(self.dim):
            byte_val = digest[i % len(digest)]
            vec.append((float(byte_val) / 128.0) - 1.0)
        norm = sum(x * x for x in vec) ** 0.5 or 1.0
        return [round(x / norm, 6) for x in vec]


class BgeM3TextEmbedder:
    """BGE-M3 text embedder loading sentence-transformers or falling back to mock."""

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu") -> None:
        self.model_name = model_name
        self.device = device
        self._model = None
        self._fallback = MockTextEmbedder()

    def _get_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name, device=self.device)
            except Exception:
                self._model = False
        return self._model

    def embed_text(self, text: str) -> list[float]:
        model = self._get_model()
        if model is False:
            return self._fallback.embed_text(text)
        vec = model.encode(text, normalize_embeddings=True)
        return [float(x) for x in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        if model is False:
            return self._fallback.embed_texts(texts)
        vecs = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [[float(x) for x in v] for v in vecs]


class ClipVisualEmbedder:
    """CLIP ViT-B/32 visual embedder for images and visual text queries."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/clip-ViT-B-32",
        device: str = "cpu",
    ) -> None:
        self.model_name = model_name
        self.device = device
        self._model = None
        self._fallback = MockVisualEmbedder()

    def _get_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.model_name, device=self.device)
            except Exception:
                self._model = False
        return self._model

    def embed_image(self, image_data: bytes | Path | str) -> list[float]:
        model = self._get_model()
        if model is False:
            return self._fallback.embed_image(image_data)
        if isinstance(image_data, (str, Path)):
            im = Image.open(image_data).convert("RGB")
        else:
            im = Image.open(io.BytesIO(image_data)).convert("RGB")

        vec = model.encode(im, normalize_embeddings=True, show_progress_bar=False)
        return [float(x) for x in vec]

    def embed_query(self, query: str) -> list[float]:
        model = self._get_model()
        if model is False:
            return self._fallback.embed_query(query)
        vec = model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return [float(x) for x in vec]


def get_text_embedder(mock: bool = False) -> TextEmbedderProtocol:
    """Return text embedder instance."""
    if mock:
        return MockTextEmbedder()
    try:
        return BgeM3TextEmbedder()
    except Exception:
        # Fallback to mock embedder if heavy dependencies/weights are not installed
        return MockTextEmbedder()


def get_visual_embedder(mock: bool = False) -> VisualEmbedderProtocol:
    """Return visual embedder instance."""
    if mock:
        return MockVisualEmbedder()
    try:
        return ClipVisualEmbedder()
    except Exception:
        # Fallback to mock embedder if heavy dependencies/weights are not installed
        return MockVisualEmbedder()

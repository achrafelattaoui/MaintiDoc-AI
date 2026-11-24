"""Embedding providers for text (BGE-M3) and visual items (CLIP ViT-B-32).

Strictly enforces zero silent mock fallbacks:
Outside unit tests requesting mock=True, missing libraries or failed weight
loading raise explicit RuntimeErrors. Exact Hugging Face model revisions are tracked.
"""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from PIL import Image

from app.core.config import get_settings


def resolve_huggingface_revision(model_obj: Any, model_name: str) -> str:
    """Extract exact commit hash or revision identifier of a loaded HuggingFace model."""
    # 1. Inspect Hugging Face config._commit_hash
    config = getattr(model_obj, "config", None)
    if config is None and hasattr(model_obj, "_first_module"):
        try:
            first_module = model_obj._first_module()
            auto_model = getattr(first_module, "auto_model", None)
            config = getattr(auto_model, "config", None)
        except Exception:
            pass

    if config and getattr(config, "_commit_hash", None):
        return str(config._commit_hash)

    # 2. Check local Hugging Face cache refs/main (works completely offline)
    try:
        from huggingface_hub.constants import HUGGINGFACE_HUB_CACHE

        repo_folder = f"models--{model_name.replace('/', '--')}"
        ref_file = Path(HUGGINGFACE_HUB_CACHE) / repo_folder / "refs" / "main"
        if ref_file.is_file():
            commit = ref_file.read_text(encoding="utf-8").strip()
            if commit:
                return commit

        # Check snapshots directory
        snapshots_dir = Path(HUGGINGFACE_HUB_CACHE) / repo_folder / "snapshots"
        if snapshots_dir.is_dir():
            snaps = [d.name for d in snapshots_dir.iterdir() if d.is_dir()]
            if snaps:
                return snaps[-1]
    except Exception:
        pass

    # 3. Try huggingface_hub model_info (cached or online metadata)
    try:
        from huggingface_hub import model_info

        info = model_info(model_name)
        if getattr(info, "sha", None):
            return str(info.sha)
    except Exception:
        pass

    # 4. Fallback to model directory snapshot folder name if available
    try:
        for mod in getattr(model_obj, "_modules", {}).values():
            mdir = getattr(mod, "model_dir", None)
            if mdir and Path(mdir).is_dir():
                return Path(mdir).name
    except Exception:
        pass

    return "main"


@runtime_checkable
class TextEmbedderProtocol(Protocol):
    """Protocol for text embedding generation."""

    @property
    def model_name(self) -> str:
        """Name or Hugging Face repository ID of the model."""
        ...

    @property
    def model_version(self) -> str:
        """Exact commit hash or version identifier of the model."""
        ...

    def embed_text(self, text: str) -> list[float]:
        """Generate a dense embedding vector for a single text."""
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Generate dense embedding vectors for a list of texts."""
        ...


@runtime_checkable
class VisualEmbedderProtocol(Protocol):
    """Protocol for visual and cross-modal embedding generation."""

    @property
    def model_name(self) -> str:
        """Name or Hugging Face repository ID of the model."""
        ...

    @property
    def model_version(self) -> str:
        """Exact commit hash or version identifier of the model."""
        ...

    def embed_image(self, image_data: bytes | Path | str) -> list[float]:
        """Generate an embedding vector for an image."""
        ...

    def embed_query(self, query: str) -> list[float]:
        """Generate an embedding vector for a text query in the visual space."""
        ...


class MockTextEmbedder:
    """Deterministic hash-based text embedder for fast offline unit testing."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or get_settings().TEXT_EMBEDDING_DIM
        self._model_name = "MockTextEmbedder"
        self._model_version = "mock-1.0"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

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
    """Deterministic hash-based visual embedder for fast offline unit testing."""

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or get_settings().VISUAL_EMBEDDING_DIM
        self._model_name = "MockVisualEmbedder"
        self._model_version = "mock-1.0"

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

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
    """BGE-M3 text embedder loading sentence-transformers.

    Strictly forbids silent fallback to mock.
    """

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "cpu") -> None:
        self._model_name = model_name
        self.device = device
        self._model = None
        self._model_version = "unknown"

        try:
            import torch
            torch.set_num_threads(1)
            from sentence_transformers import SentenceTransformer

            # Prefer cached files if offline / network not available
            try:
                self._model = SentenceTransformer(
                    self._model_name, device=self.device, local_files_only=True
                )
            except Exception:
                self._model = SentenceTransformer(self._model_name, device=self.device)
            self._model_version = resolve_huggingface_revision(self._model, self._model_name)
        except Exception as exc:
            raise RuntimeError(
                f"BgeM3TextEmbedder failed to initialize '{self._model_name}': {exc}. "
                "Ensure 'sentence-transformers' and PyTorch are installed and weights accessible. "
                "Silent fallback to mock is strictly forbidden."
            ) from exc

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    def embed_text(self, text: str) -> list[float]:
        vec = self._model.encode(text, normalize_embeddings=True)
        return [float(x) for x in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [[float(x) for x in v] for v in vecs]


class ClipVisualEmbedder:
    """CLIP ViT-B/32 visual embedder for images and cross-modal queries.

    Strictly forbids silent fallback to mock.
    """

    def __init__(
        self,
        model_name: str = "sentence-transformers/clip-ViT-B-32",
        device: str = "cpu",
    ) -> None:
        self._model_name = model_name
        self.device = device
        self._model = None
        self._model_version = "unknown"

        try:
            import torch
            torch.set_num_threads(1)
            from sentence_transformers import SentenceTransformer

            # Prefer cached files if offline / network not available
            try:
                self._model = SentenceTransformer(
                    self._model_name, device=self.device, local_files_only=True
                )
            except Exception:
                self._model = SentenceTransformer(self._model_name, device=self.device)
            self._model_version = resolve_huggingface_revision(self._model, self._model_name)
        except Exception as exc:
            raise RuntimeError(
                f"ClipVisualEmbedder failed to initialize '{self._model_name}': {exc}. "
                "Ensure 'sentence-transformers', PyTorch and Pillow are installed. "
                "Silent fallback to mock is strictly forbidden."
            ) from exc

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    def embed_image(self, image_data: bytes | Path | str) -> list[float]:
        if isinstance(image_data, (str, Path)):
            im = Image.open(image_data).convert("RGB")
        else:
            im = Image.open(io.BytesIO(image_data)).convert("RGB")

        vec = self._model.encode(im, normalize_embeddings=True, show_progress_bar=False)
        return [float(x) for x in vec]

    def embed_query(self, query: str) -> list[float]:
        vec = self._model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        return [float(x) for x in vec]


def get_text_embedder(mock: bool = False) -> TextEmbedderProtocol:
    """Return text embedder instance.

    Args:
        mock: When True, explicitly instantiates MockTextEmbedder for offline tests.

    Raises:
        RuntimeError: If mock is False and real BGE-M3 model cannot be loaded.
    """
    if mock:
        return MockTextEmbedder()
    return BgeM3TextEmbedder()


def get_visual_embedder(mock: bool = False) -> VisualEmbedderProtocol:
    """Return visual embedder instance.

    Args:
        mock: When True, explicitly instantiates MockVisualEmbedder for offline tests.

    Raises:
        RuntimeError: If mock is False and real CLIP model cannot be loaded.
    """
    if mock:
        return MockVisualEmbedder()
    return ClipVisualEmbedder()

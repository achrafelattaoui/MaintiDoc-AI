"""Qdrant vector indexing and search engine with RBAC pre-filtering."""

from __future__ import annotations

import hashlib
import uuid
from typing import Protocol

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import Settings, get_settings
from app.rag.schemas import DocumentChunk

DENSE_VECTOR_DIM = 1024


class BaseEmbedder(Protocol):
    """Protocol for generating dense and sparse embeddings."""

    def embed_text_dense(self, text: str) -> list[float]:
        """Compute 1024-dimensional dense vector."""
        ...

    def embed_text_sparse(self, text: str) -> tuple[list[int], list[float]]:
        """Compute lexical sparse representation (indices, values)."""
        ...


class DeterministicEmbedder:
    """Deterministic hash-based embedder for offline indexing and testing."""

    def __init__(self, dim: int = DENSE_VECTOR_DIM) -> None:
        self.dim = dim

    def embed_text_dense(self, text: str) -> list[float]:
        """Generate a reproducible normalized float vector based on sha256."""
        seed_hash = hashlib.sha256(text.encode("utf-8")).digest()
        # Expand 32 bytes into 1024 floats
        raw_values = []
        for i in range(self.dim):
            byte_val = seed_hash[i % len(seed_hash)]
            raw_values.append((float(byte_val) / 128.0) - 1.0)

        # L2-normalize
        norm = sum(x * x for x in raw_values) ** 0.5 or 1.0
        return [round(x / norm, 6) for x in raw_values]

    def embed_text_sparse(self, text: str) -> tuple[list[int], list[float]]:
        """Generate reproducible token-like indices and weights."""
        words = set(text.lower().split())
        indices: list[int] = []
        values: list[float] = []

        for word in sorted(words):
            if not word.isalnum():
                continue
            idx = int(hashlib.md5(word.encode("utf-8")).hexdigest()[:4], 16) % 30000
            if idx not in indices:
                indices.append(idx)
                values.append(round(1.0 / (1.0 + (len(word) % 5)), 4))

        return indices, values


class QdrantIndexer:
    """Manages Qdrant collections, payloads, and RBAC pre-filtering queries."""

    COLLECTION_MAP = {
        "pompes": "pompes_collection",
        "compresseurs": "compresseurs_collection",
    }

    def __init__(
        self,
        settings: Settings | None = None,
        client: QdrantClient | None = None,
        embedder: BaseEmbedder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.client = client or QdrantClient(url=self.settings.qdrant_url)
        self.embedder = embedder or DeterministicEmbedder()

    def get_collection_name(self, famille: str) -> str:
        """Resolve collection name from equipment family."""
        clean_fam = famille.lower().strip()
        if clean_fam not in self.COLLECTION_MAP:
            raise ValueError(f"Unknown equipment family: '{famille}'.")
        return self.COLLECTION_MAP[clean_fam]

    def ensure_collections_exist(self) -> None:
        """Create collections with dense vector configs and payload indexes."""
        for col_name in self.COLLECTION_MAP.values():
            if not self.client.collection_exists(col_name):
                self.client.create_collection(
                    collection_name=col_name,
                    vectors_config=qmodels.VectorParams(
                        size=DENSE_VECTOR_DIM,
                        distance=qmodels.Distance.COSINE,
                    ),
                    sparse_vectors_config={
                        "sparse": qmodels.SparseVectorParams(
                            index=qmodels.SparseIndexParams(on_disk=False)
                        )
                    },
                )

                # Create payload indexes for fast RBAC pre-filtering
                self.client.create_payload_index(
                    collection_name=col_name,
                    field_name="access_groups",
                    field_schema=qmodels.PayloadSchemaType.KEYWORD,
                )
                self.client.create_payload_index(
                    collection_name=col_name,
                    field_name="document_id",
                    field_schema=qmodels.PayloadSchemaType.KEYWORD,
                )

    def index_chunks(self, chunks: list[DocumentChunk]) -> int:
        """Index a batch of document chunks into their respective collections."""
        if not chunks:
            return 0

        self.ensure_collections_exist()
        points_by_collection: dict[str, list[qmodels.PointStruct]] = {
            c: [] for c in self.COLLECTION_MAP.values()
        }

        for chunk in chunks:
            col_name = self.get_collection_name(chunk.famille)
            dense_vec = self.embedder.embed_text_dense(chunk.text_content)
            sparse_indices, sparse_values = self.embedder.embed_text_sparse(chunk.text_content)

            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk.chunk_id))
            payload = {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "famille": chunk.famille,
                "modele": chunk.modele,
                "version": chunk.version,
                "page_number": chunk.page_number,
                "chunk_index": chunk.chunk_index,
                "text_content": chunk.text_content,
                "access_groups": chunk.access_groups,
                "licence": chunk.licence,
                "is_figure": chunk.is_figure,
                "figure_id": chunk.figure_id,
                "minio_object_key": chunk.minio_object_key,
            }

            points_by_collection[col_name].append(
                qmodels.PointStruct(
                    id=point_id,
                    vector={
                        "": dense_vec,
                        "sparse": qmodels.SparseVector(
                            indices=sparse_indices,
                            values=sparse_values,
                        ),
                    },
                    payload=payload,
                )
            )

        total_inserted = 0
        for col_name, points in points_by_collection.items():
            if points:
                self.client.upsert(collection_name=col_name, points=points)
                total_inserted += len(points)

        return total_inserted

    def search_with_rbac(
        self,
        query: str,
        famille: str,
        user_groups: list[str],
        top_k: int = 5,
    ) -> list[qmodels.ScoredPoint]:
        """Perform dense vector search with mandatory RBAC pre-filtering.

        The pre-filter enforces that at least one of the user's groups matches
        the 'access_groups' list in the point payload.
        """
        col_name = self.get_collection_name(famille)
        dense_vec = self.embedder.embed_text_dense(query)

        # RBAC pre-filter
        rbac_filter = qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="access_groups",
                    match=qmodels.MatchAny(any=user_groups),
                )
            ]
        )

        search_result = self.client.search(
            collection_name=col_name,
            query_vector=dense_vec,
            query_filter=rbac_filter,
            limit=top_k,
        )
        return search_result


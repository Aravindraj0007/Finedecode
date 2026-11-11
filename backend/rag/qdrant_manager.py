# =============================================================================
# FinDecode - Qdrant Manager
# =============================================================================
# This module manages the Qdrant vector database client, connections,
# and collection operations. Qdrant runs in embedded (local) mode,
# meaning no separate server is required.
#
# Responsibilities:
#   - Initialize and manage the Qdrant client connection (singleton).
#   - Create and configure vector collections with correct dimensions.
#   - Batch upsert child embeddings with their payloads.
#   - Search for similar vectors (cosine similarity).
#   - Delete collections for rebuilds.
#   - Report collection statistics.
#
# Collections:
#   - bank_knowledge       : Pre-indexed official banking documents.
#   - uploaded_documents   : User-uploaded documents for custom Q&A.
#
# Vector Configuration:
#   - Dimensions : Determined from the BAAI/bge-m3 model output (1024).
#   - Distance   : Cosine similarity.
#
# Dependencies:
#   - qdrant_client : QdrantClient, models (VectorParams, Distance, etc.)
#   - config        : QDRANT_PATH, collection names, QDRANT_BATCH_SIZE
# =============================================================================

import logging
import uuid
from typing import Optional

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Module-level singleton for the Qdrant client.
# Created once on first call to get_qdrant_client().
# ---------------------------------------------------------------------------
_client: Optional[QdrantClient] = None


def get_qdrant_client() -> QdrantClient:
    """
    Initialize and return a Qdrant client in embedded (local) mode.

    Uses the QDRANT_PATH from settings for local persistent storage.
    The client is created once and cached for subsequent calls.

    Returns:
        A QdrantClient instance connected to the local storage.
    """
    global _client

    if _client is not None:
        return _client

    logger.info("Initializing Qdrant client at path: %s", settings.QDRANT_PATH)

    _client = QdrantClient(path=settings.QDRANT_PATH, timeout=settings.QDRANT_TIMEOUT_SECONDS)

    logger.info("Qdrant client initialized ✓")
    return _client


def create_collection(
    collection_name: str,
    vector_size: int,
) -> None:
    """
    Create a Qdrant collection with Cosine distance.

    If the collection already exists, this function skips creation
    and logs a message.

    Args:
        collection_name : Name of the collection to create.
        vector_size     : Dimension of the embedding vectors.
    """
    client = get_qdrant_client()

    # Check if collection already exists
    existing = [c.name for c in client.get_collections().collections]
    if collection_name in existing:
        logger.info(
            "Collection '%s' already exists — skipping creation.",
            collection_name,
        )
        return

    logger.info(
        "Creating collection '%s' (vector_size=%d, distance=Cosine)...",
        collection_name,
        vector_size,
    )

    client.create_collection(
        collection_name=collection_name,
        vectors_config=VectorParams(
            size=vector_size,
            distance=Distance.COSINE,
        ),
    )

    logger.info("Collection '%s' created ✓", collection_name)


def upsert_vectors(
    collection_name: str,
    ids: list[str],
    vectors: list,
    payloads: list[dict],
    batch_size: int | None = None,
) -> int:
    """
    Batch upsert vectors into a Qdrant collection.

    Vectors are inserted in batches to avoid holding the full dataset
    in memory and to prevent Qdrant timeouts on large uploads.

    Args:
        collection_name : Target collection name.
        ids             : Unique string identifiers for each vector point.
        vectors         : List of embedding vectors (list of floats or numpy).
        payloads        : List of metadata dicts for each vector.
        batch_size      : Number of points per upsert batch (default from config).

    Returns:
        Total number of points upserted.
    """
    client = get_qdrant_client()
    batch_size = batch_size or settings.QDRANT_BATCH_SIZE

    total_points = len(ids)
    upserted = 0

    logger.info(
        "Upserting %d vectors into '%s' (batch_size=%d)...",
        total_points,
        collection_name,
        batch_size,
    )

    # -------------------------------------------------------------------------
    # Process in batches
    # -------------------------------------------------------------------------
    for start in range(0, total_points, batch_size):
        end = min(start + batch_size, total_points)

        batch_points = []
        for i in range(start, end):
            # Use a UUID derived from the string ID for Qdrant's internal ID
            # but store the original string ID in the payload
            point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, ids[i]))
            vector = vectors[i]

            # Convert numpy arrays to lists if needed
            if hasattr(vector, "tolist"):
                vector = vector.tolist()

            payload = {**payloads[i], "point_string_id": ids[i]}

            batch_points.append(
                PointStruct(
                    id=point_id,
                    vector=vector,
                    payload=payload,
                )
            )

        client.upsert(
            collection_name=collection_name,
            points=batch_points,
        )

        upserted += len(batch_points)
        logger.debug(
            "Upserted batch %d-%d (%d/%d)",
            start + 1,
            end,
            upserted,
            total_points,
        )

    logger.info(
        "Upserted %d vectors into '%s' ✓",
        upserted,
        collection_name,
    )
    return upserted


def delete_document_points(
    collection_name: str,
    institution: str,
    document_name: str,
) -> None:
    """
    Delete every point belonging to one document of one institution.

    Called before re-ingesting a document: point IDs depend on chunk
    position, so a changed document would otherwise leave stale chunks.
    Does nothing if the collection does not exist yet.
    """
    client = get_qdrant_client()

    existing = [c.name for c in client.get_collections().collections]
    if collection_name not in existing:
        return

    document_filter = Filter(
        must=[
            FieldCondition(key="institution", match=MatchValue(value=institution)),
            FieldCondition(key="document_name", match=MatchValue(value=document_name)),
        ]
    )
    client.delete(
        collection_name=collection_name,
        points_selector=FilterSelector(filter=document_filter),
    )
    logger.info(
        "Deleted existing points for %s/%s in '%s'",
        institution,
        document_name,
        collection_name,
    )


def search_vectors(
    collection_name: str,
    query_vector: list,
    top_k: int = 5,
    query_filter: object = None,
) -> list[dict]:
    """
    Search for the most similar vectors in a Qdrant collection.

    Args:
        collection_name : Collection to search.
        query_vector    : The query embedding vector.
        top_k           : Number of results to return.
        query_filter    : Optional Qdrant Filter object for metadata filtering.

    Returns:
        A list of result dicts, each containing:
            - "id" (str)       : Point ID
            - "score" (float)  : Cosine similarity score
            - "payload" (dict) : Stored metadata and text
    """
    client = get_qdrant_client()

    # Convert numpy to list if needed
    if hasattr(query_vector, "tolist"):
        query_vector = query_vector.tolist()

    results = client.query_points(
        collection_name=collection_name,
        query=query_vector,
        limit=top_k,
        query_filter=query_filter,
    )

    # Convert to simple dicts
    output = []
    for point in results.points:
        output.append({
            "id": str(point.id),
            "score": point.score,
            "payload": point.payload,
        })

    return output


def get_collection_info(collection_name: str) -> dict:
    """
    Get information about a Qdrant collection.

    Args:
        collection_name: Name of the collection.

    Returns:
        A dict with:
            - "name" (str)          : Collection name
            - "points_count" (int)  : Number of stored points
            - "vector_size" (int)   : Dimension of stored vectors
            - "exists" (bool)       : Whether the collection exists
    """
    client = get_qdrant_client()

    existing = [c.name for c in client.get_collections().collections]
    if collection_name not in existing:
        return {
            "name": collection_name,
            "points_count": 0,
            "vector_size": 0,
            "exists": False,
        }

    info = client.get_collection(collection_name)
    return {
        "name": collection_name,
        "points_count": info.points_count,
        "vector_size": info.config.params.vectors.size,
        "exists": True,
    }


def delete_collection(collection_name: str) -> None:
    """
    Delete a Qdrant collection and all its data.

    Args:
        collection_name: Name of the collection to delete.
    """
    client = get_qdrant_client()

    existing = [c.name for c in client.get_collections().collections]
    if collection_name not in existing:
        logger.info(
            "Collection '%s' does not exist — nothing to delete.",
            collection_name,
        )
        return

    logger.warning("Deleting collection '%s'...", collection_name)
    client.delete_collection(collection_name)
    logger.info("Collection '%s' deleted ✓", collection_name)

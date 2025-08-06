from qdrant_client import QdrantClient
from qdrant_client.http.models import PointGroup, Filter, FieldCondition, MatchValue
from dependencies.vector_db import collection_name
from typing import List


def create_collection(db: QdrantClient, coll_name: str):
    db.create_collection(
        collection_name=coll_name,
        vectors_config={
            "size": 1536,  # → Each vector you store in this collection should have 1536 dimensions.
            #                        This size is typically used for OpenAI text-embedding-ada-002 vectors.
            "distance": "Cosine",  # distance: "Cosine" → The distance metric used for similarity search.
            # Cosine similarity is good for comparing the angle between vectors,
            # useful when magnitude doesn't matter.
        },
    )
    
    # Create indexes for resume collection
    if coll_name == "resume_collection":
        # Create index for resumeId field
        db.create_payload_index(
            collection_name=coll_name,
            field_name="resumeId",
            field_schema="keyword"
        )
        # Create index for id field
        db.create_payload_index(
            collection_name=coll_name,
            field_name="id",
            field_schema="keyword"
        )
    
    return {"message": "Collection created successfully"}


def add_points(db: QdrantClient, points: list, collection_name: str):
    db.upsert(collection_name=collection_name, points=points)


def retrieve_points(db: QdrantClient, collection_name: str, ids: List[str]):
    return db.retrieve(
        collection_name=collection_name, ids=ids, with_payload=True, with_vectors=True
    )


def scroll_points(db: QdrantClient, collection_name: str, id: str):
    points, _ = db.scroll(
        collection_name=collection_name,
        scroll_filter=Filter(
            must=[
                FieldCondition(
                    key="resumeId",
                    match=MatchValue(value=id),
                )
            ]
        ),
        with_vectors=True,
    )
    
    if not points:
        # Handle case when no data is found
        return []  # or raise an exception or return a default structure
    return points

def get_points_grouped_by_id(
    db: QdrantClient, collection_name: str, query_vector: list[float], jobId: str
) -> list[PointGroup]:
    return db.search_groups(
        collection_name=collection_name,
        query_vector=query_vector,
        group_by="resumeId",
        query_filter=Filter(
            must=[FieldCondition(key="id", match=MatchValue(value=jobId))]
        ),
        limit=3,
        with_payload=True,
        score_threshold=0.7,
    ).groups


def get_collections(db: QdrantClient):
    return db.get_collections()

from fastapi import APIRouter, Depends, Query, Body
from qdrant_client import QdrantClient
from typing import Annotated, List
from dependencies.db import get_vector_db
from crud import collection as crud
from dependencies.vector_db import collection_name, jd_collection_name
import base64
import pickle
from utils.answer import Answer, Conversation

router = APIRouter(prefix="/collection", tags=["collection"])


@router.get("/")
def create_collections(db: Annotated[QdrantClient, Depends(get_vector_db)]):
    resume_response = crud.create_collection(db, coll_name=collection_name)
    jd_response = crud.create_collection(db, coll_name=jd_collection_name)
    return {"resume_collection": resume_response, "jd_collection": jd_response}


@router.delete("/{collection_name}")
def delete_collection(
    collection_name: str,
    db: Annotated[QdrantClient, Depends(get_vector_db)]
):
    try:
        db.delete_collection(collection_name=collection_name)
        return {"message": f"Collection {collection_name} deleted successfully"}
    except Exception as e:
        return {"error": str(e)}


@router.get("/allcollections")
def get_collections(db: Annotated[QdrantClient, Depends(get_vector_db)]):
    return crud.get_collections(db)


def decode_pickled_id(encoded_id: str) -> str:
    return pickle.loads(base64.b64decode(encoded_id))


@router.get("/fetchPoints")
def retrieve_Collection_points(
    db: Annotated[QdrantClient, Depends(get_vector_db)],
    collection_name: str = Query(...),
    ids: List[str] = Query(...),
):
    decoded_ids = [decode_pickled_id(eid) for eid in ids]
    return crud.retrieve_points(db, collection_name, decoded_ids)


@router.post("/fetchPointsById")
def retrieve_Collection_points(
    conversation: Annotated[Conversation, Body()],
    db: Annotated[QdrantClient, Depends(get_vector_db)],
    question: str,
    jobId: str = Query(...),
):
    return Answer(jobId, db, conversation).retrieve_text_sources(question)


@router.get("/scrollPoints")
def scroll_Collection_points(
    db: Annotated[QdrantClient, Depends(get_vector_db)],
    collection_name: str = Query(...),
    id: str = Query(...),
):
    return crud.scroll_points(db, collection_name, id)

import os
import time
import fitz
import json
from fastapi import UploadFile
from config.env import env
from fastapi import Body
from qdrant_client import QdrantClient
from collections import defaultdict
import tiktoken
from langchain_core.messages import AIMessage, HumanMessage
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.embeddings import Embeddings
from qdrant_client.http.models import PointStruct, PointGroup, ScoredPoint, GroupsResult
import uuid
from typing import Dict
from utils import Models as models
from crud import collection as crud
from typing import List, Optional, Annotated, Literal
from dependencies.vector_db import collection_name
from langchain_core.runnables import (
    RunnableParallel,
    RunnablePassthrough,
    RunnableLambda,
)
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from services.mongodb_service import mongodb, generate_content_hash
import re
from typing import List, Optional, Annotated

from typing import Literal

from pydantic import BaseModel


class Document:
    def __init__(
        self, file: UploadFile, vector_db: QdrantClient, job: Dict, resumeId: str
    ):
        self.file = file
        self.job = job
        self.doc_content: list[str] = []
        self.doc_metadata: list[str] = []
        self.batch_indexes: list[str] = []
        self.vectors_by_models: list[list[float]] = []
        self.vector_db = vector_db
        self.models = models
        self.resumeId = resumeId

    async def store_file(self) -> None:
        """Stores the received file in the designated directory of the logged-in user."""
        uploader_file_directory = env.document_storage_path + "/"

        if not os.path.exists(uploader_file_directory):
            os.makedirs(uploader_file_directory)

        content = await self.file.read()
        with open(uploader_file_directory + self.file.filename, "wb") as f:
            f.write(content)

    async def load(self) -> None:
        file_path = env.document_storage_path + "/" + self.file.filename
        doc = fitz.open(file_path)
        metadata = {
            "id": str(self.job["_id"]),
            "title": self.job["title"],
            "description": self.job["description"],
            "tenantId": str(self.job["tenantId"]),
            "resumeId": self.resumeId,
        }
        for chunk in doc:
            self.doc_content.append(chunk.get_text())
            self.doc_metadata.append(
                {
                    **metadata,
                    **{
                        "document_page": chunk.number + 1,
                        "document_page_count": len(doc),
                    },
                }
            )

    async def split(self) -> None:
        tokenizer = tiktoken.get_encoding("cl100k_base")
        text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=40,
            length_function=len,
            is_separator_regex=False,
            keep_separator=True,
            separators=["\n\n", "\n", " ", ""],
        )
        ""
        doc_content: list[str] = []
        doc_metadata: list[str] = []
        total_tokens = 0
        for content, metadata in zip(self.doc_content, self.doc_metadata):
            for chunk in text_splitter.split_text(content):
                doc_content.append(chunk)
                doc_metadata.append(metadata)
                token = len(tokenizer.encode(chunk))
                total_tokens += token
                if total_tokens > 100000:
                    self.batch_indexes.append(len(doc_content) - 1)
                    total_tokens = token
        if total_tokens > 0:
            self.batch_indexes.append(len(doc_content))
        self.doc_content, self.doc_metadata = doc_content, doc_metadata

    def embed(self) -> None:
        """
        Method that creates the embeddings for the text content.
        Calls the embedding API in batches to comply with the rate limit.
        """

        embedding_model: Embeddings = models.embeddingModel()
        previous_idx = 0
        embedded_docs: list[list[float]] = []
        for end_idx in self.batch_indexes:
            embedded_docs.extend(
                embedding_model.embed_documents(self.doc_content[previous_idx:end_idx])
            )
            previous_idx = end_idx
            if end_idx != self.batch_indexes[-1]:
                time.sleep(61)

        self.vectors_by_models = embedded_docs

    def store(self) -> None:
        """
        Method that creates a qdrant point for each available
        text context with the associated metadata and vectors.
        A unique id for each point is generated using UUID.
        The list of points is then added to the vector database.
        """

        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                payload={
                    **self.doc_metadata[i],
                    **{"content": self.doc_content[i]},
                },
                vector=self.vectors_by_models[i],
            )
            for i in range(len(self.doc_content))
        ]
        crud.add_points(self.vector_db, points, collection_name)

    async def check(self):
        try:
            result = crud.scroll_points(self.vector_db, "resume_collection", self.resumeId)
            existing_points = result[0] if result else []
            if existing_points:
                print(f"Embeddings already exist for resume ID: {self.resumeId}. Skipping embedding and storage.")
                return
            self.embed()
            self.store()
        except Exception as e:
            print(f"Error during embedding check: {str(e)}")
            raise

    async def run(self):
        await self.store_file()
        await self.load()
        await self.split()
        await self.check()

        # self.create_answer()
        # self.getScore()
        # self.top5Resumes()

    # def getScore(self):
    #     return ""
    # def retrieve_text_sources(self):  # default to top 5 if not provided
    #     points, _ = crud.scroll_points(self.vector_db, "jd_collection", self.job["_id"])
    #     if not points:
    #         return {
    #             "score": 0,
    #             "matches": [],
    #             "message": "No job description vectors found in the database.",
    #         }
    #     jd_vectors = [point.vector for point in points]
    #     text_sources = []
    #     for jd_vector in jd_vectors:
    #         response = self.vector_db.search_groups(
    #             collection_name="resume_collection",
    #             query_vector=jd_vector,
    #             group_by="id",
    #             with_payload=True,
    #             score_threshold=0.7,
    #         )
    #         text_sources.append(response)
    #     return text_sources

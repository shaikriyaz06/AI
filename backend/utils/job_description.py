import time
from qdrant_client import QdrantClient
import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.embeddings import Embeddings
from qdrant_client.http.models import PointStruct
import uuid
from utils import Models as models
from crud import collection as crud
from typing import Dict
from dependencies.vector_db import jd_collection_name

class JobDescription:
    def __init__(
        self, 
        job: Dict,
        vector_db: QdrantClient
        ):
        self.job = job
        self.description: str = self.job['description']  # Now expecting a string
        self.doc_metadata: list[dict] = []
        self.doc_content: list[str] = []
        self.batch_indexes: list[int] = []
        self.vectors_by_models: list[list[float]] = []
        self.vector_db = vector_db

    def load(self) -> None:
        """Load the job description text into doc_content with metadata"""
        metadata = {
            "id": str(self.job['_id']),  # Convert ObjectId to string
            "status": self.job.get('status', ''),
            "experiencelevel": self.job.get('experienceLevel', ''),
            "title": self.job.get('title', '')
        }
        # Add the entire description as one piece of content initially
        self.doc_content.append(self.description)
        self.doc_metadata.append(metadata)

    # def split(self) -> None:
    #     """Split the job description into smaller chunks for processing"""
    #     tokenizer = tiktoken.get_encoding('cl100k_base')
    #     text_splitter = RecursiveCharacterTextSplitter(
    #         chunk_size=500,
    #         chunk_overlap=40,
    #         length_function=len,
    #         is_separator_regex=False,
    #         keep_separator=True,
    #         separators=["\n\n", "\n", " ", ""],
    #     )

    #     doc_content: list[str] = []
    #     doc_metadata: list[dict] = []
    #     total_tokens = 0

    #     # Split each content piece while preserving metadata
    #     for content, metadata in zip(self.doc_content, self.doc_metadata):
    #         chunks = text_splitter.split_text(content)
    #         for chunk in chunks:
    #             doc_content.append(chunk)
    #             doc_metadata.append(metadata)
    #             token = len(tokenizer.encode(chunk))
    #             total_tokens += token
    #             if total_tokens > 100000:
    #                 self.batch_indexes.append(len(doc_content) - 1)
    #                 total_tokens = token

    #     if total_tokens > 0:
    #         self.batch_indexes.append(len(doc_content))
        
    #     self.doc_content, self.doc_metadata = doc_content, doc_metadata
    def embed(self) -> None:
        embedding_model: Embeddings = models.embeddingModel()
        self.vectors_by_models = embedding_model.embed_documents(self.doc_content)
    # def embed(self) -> None:
    #     """Create embeddings for the text content in batches"""
    #     embedding_model: Embeddings = models.embeddingModel()
    #     previous_idx = 0
    #     embedded_docs: list[list[float]] = []

    #     # If there are no batch indexes, process everything at once
    #     if not self.batch_indexes:
    #         self.batch_indexes.append(len(self.doc_content))

    #     for end_idx in self.batch_indexes:
    #         embedded_docs.extend(
    #             embedding_model.embed_documents(
    #                 self.doc_content[previous_idx:end_idx]
    #             )
    #         )
    #         previous_idx = end_idx
    #         if end_idx != self.batch_indexes[-1]:
    #             time.sleep(61)  # Rate limiting pause between batches

    #     self.vectors_by_models = embedded_docs

    def store(self) -> None:
        """Store the embedded job description chunks in the vector database"""
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                payload={
                    **self.doc_metadata[i],
                    "content": self.doc_content[i],
                    "chunk_index": i  # Add chunk index for ordering
                },
                vector=self.vectors_by_models[i],
            )
            for i in range(len(self.doc_content))
        ]
        crud.add_points(self.vector_db, points, jd_collection_name)

    def run(self):
        """Execute the full pipeline"""
        self.load()
        # self.split()
        self.embed()
        self.store()
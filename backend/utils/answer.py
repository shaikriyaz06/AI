from fastapi import APIRouter, Depends, UploadFile, File, HTTPException, status, Form
from qdrant_client import QdrantClient
from typing import Annotated
from dependencies.db import get_vector_db
from crud import collection as crud
from utils.document import Document

from fastapi import APIRouter, HTTPException, Depends, Body
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Literal
from services.openai_service import (
    analyze_resume,
    get_feedback,
    extract_email_from_resume,
)
from services.email_service import send_email
from services.mongodb_service import mongodb, generate_content_hash

import logging
from langchain_core.runnables import (
    RunnableParallel,
    RunnablePassthrough,
    RunnableLambda,
)
from utils import Models as models
from qdrant_client.http.models import PointStruct, PointGroup, ScoredPoint, GroupsResult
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


class TextSource(BaseModel):
    resumeId: str
    # title: str
    content: str
    # jobId: str
    score: float | None = None


class Datapoint(BaseModel):
    time: int
    value: float


class TimeSeries(BaseModel):
    name: str
    datapoints: list[Datapoint]


class Message(BaseModel):
    id: int
    role: Literal["human", "ai"]
    content: str
    text_sources: list[TextSource] | None = None

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "id": 1,
                    "role": "ai",
                    "content": "How can I help you?",
                    "text_sources": [],
                }
            ]
        }
    }


class Conversation(BaseModel):
    messages: list[Message]

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "messages": [
                        {
                            "id": 0,
                            "role": "ai",
                            "content": "How can I help you?",
                            "text_sources": [],
                        }
                    ],
                },
            ]
        }
    }


class Answer:
    def __init__(self, jobId: str, vector_db: QdrantClient, conversation: Conversation):
        self.jobId = jobId
        self.vector_db = vector_db
        self.models = models
        self.conversation = conversation

    def retrieve_text_sources(self, question: str | dict) -> list[PointGroup]:
        embedded_question: list[float] = self.models.embeddingModel().embed_query(
            question
        )
        return crud.get_points_grouped_by_id(
            self.vector_db, "resume_collection", embedded_question, self.jobId
        )

    def parse_text_source(self, question_context: dict[str, str | list[PointGroup]]):
        return self._parse_text_source(question_context["context"])

    def parse_context(self, question_context: dict[str, str | list[PointGroup]]):
        return self._parse_context(question_context["context"])

    def _parse_text_source(self, groups: list[PointGroup]) -> list[TextSource]:
        """Creates a Text Source object from each ScoredPoint object. The title consists of first 10 content words."""

        def create_text_source(point: ScoredPoint):
            return TextSource(
                resumeId=point.payload["resumeId"],
                # title=point.payload["title"],
                content=point.payload["content"],
                # jobId=point.payload["id"],
                score=point.score,
            )

        return [
            create_text_source(scored_point)
            for point_group in groups
            for scored_point in point_group.hits
        ]

    def prompt(self):
        return ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are a helpful AI assistant that answers questions using provided text chunks. "
                    "Always ensure that your answers are grounded in the given content.",
                ),
                (
                    "system",
                    "Each text chunk is preceded by its source. Only use information explicitly present in the text chunks. "
                    "If the answer is not clearly supported by the content, respond with: `I don't find the matched resumes.`",
                ),
                (
                    "system",
                    "If the answer can be determined from the text chunks, respond in the following JSON format:\n"
                    '\n["resume_id_1", "resume_id_2", ...]\n\n\n'
                    "If the answer is not clearly supported by the content, respond with:\n"
                    "`I don't find the matched resumes.`",
                ),
                (
                    "system",
                    "Do not make assumptions or fabricate details. Your responses should be concise, well-structured, and reference the relevant sources when applicable.",
                ),
                MessagesPlaceholder(variable_name="history"),
                ("human", "Context:\n\n{context}\n\nQuestion: {question}\n\nAnswer:"),
            ]
        )

    def _parse_context(self, groups: list[PointGroup]) -> str:
        """Creates one string with the content of all fetched ScoredPoints."""
        source_separator: str = "\n\n\n"

        def format_source(point: ScoredPoint) -> str:
            """Format the ScoredPoint data into a string based on a template."""
            return f"Source from ItemNo: {point.payload['id']}\n description is : {point.payload['content']} Score is: {point.score} "

        sources: list[str] = [
            format_source(scored_point)
            for point_group in groups
            for scored_point in point_group.hits
        ]
        return source_separator.join(sources)

    def create_answer(self):
        """Method for answering the user's question."""
        # Convert conversation history to the format expected by the prompt
        history = [
            HumanMessage(content=msg.content)
            if msg.role == "human"
            else AIMessage(content=msg.content)
            for msg in self.conversation.messages[:-1]
        ]

        # Step 1: Prepare the prompt chain
        answer = (
            RunnableParallel(
                question=RunnablePassthrough(),
                context=self.parse_context,
                history=lambda _: history,
            )
            | self.prompt()
            | self.models.chatModel()
        )

        # Step 2: Create the main chain
        chain = (
            RunnableParallel(
                question=RunnablePassthrough(),
                context=self.retrieve_text_sources,
                history=lambda _: history,
            )
            | RunnableParallel(answer=answer, text_sources=self.parse_text_source)
            | self.parse_answer
        )

        return chain.invoke(self.conversation.messages[-1].content)

    def parse_answer(
        self, answer_sources: dict[str, AIMessage | str | list[TextSource]]
    ):
        """Receives a dictionary with answer and text sources and unpacks it into multiple arguments."""
        return self._parse_answer(
            answer_sources["answer"], answer_sources["text_sources"]
        )

    def _parse_answer(
        self, answer: AIMessage | str, text_sources: list[TextSource]
    ) -> Message:
        """Method for parsing the model output into a Message object."""
        return Message(
            id=self.conversation.messages[-1].id + 1,
            role="ai",
            content=answer if isinstance(answer, str) else answer.content,
            text_sources=text_sources,
        )


# def _parse_text_source(self, groups_result_list: GroupsResult):
#     grouped_text_sources = defaultdict(list)
#     for (
#         groups_result
#     ) in groups_result_list:  # Loop through the list of GroupsResult
#         for group in groups_result.groups:
#             for hit in group.hits:
#                 resume_id = group.id
#                 grouped_text_sources[resume_id].append(hit)
#     text_sources = []
#     for resume_id, hits in grouped_text_sources.items():
#         for hit in hits:
#             text_sources.append(
#                 {
#                     "score": hit.score,
#                     "resume_id": resume_id,
#                     "text": hit.payload["content"],
#                     "metadata": hit.payload,
#                 }
#             )
#         # formatted = {
#         #     resume_id: {
#         #         "scores": scores,
#         #         "avg_score": sum(scores) / len(scores),
#         #         "matched_chunks": len(scores),
#         #         "description": " ".join(resume_texts[resume_id]),  # Concatenate
#         #     }
#         #     for resume_id, scores in resume_scores.items()
#         # }
#     return text_sources

# def parse_answer(self, input: dict) -> dict:
#     """
#     Extracts the analysis from the model output and saves it to MongoDB.
#     """
#     answer = input.content
#     if not answer:
#         return {"error": "No answer from model."}

#     try:
#         # Convert string to dict if needed
#         # Remove ```json ... ``` or similar formatting
#         cleaned = re.sub(
#             r"^```(?:json)?\s*|\s*```$", "", answer.strip(), flags=re.IGNORECASE
#         )

#         # Try to parse JSON
#         analysis = json.loads(cleaned)

#     except json.JSONDecodeError:
#         return {"error": "Answer is not valid JSON."}

#     # Save to MongoDB
#     try:
#         resume_id = mongodb.save_resume(
#             tenant_id=self.job["tenantId"],
#             job_id=self.job["_id"],
#             file_name=self.file.filename,
#             resume_text="self.doc_content",
#             content_hash="content_hash",
#         )
#         mongodb.save_candidate_analysis(
#             tenant_id=self.job["tenantId"],
#             job_id=self.job["_id"],
#             resume_id=resume_id,
#             candidate_name=analysis.get("candidate_name"),
#             candidate_phone_number=analysis.get("candidate_phone_number"),
#             analysis=analysis,
#         )
#     except Exception as e:
#         return {"error": f"Failed to save to DB: {str(e)}"}

#     return {"analysis": analysis}

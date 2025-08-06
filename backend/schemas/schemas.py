from pydantic import BaseModel
from typing import Literal
class Message(BaseModel):
    id:int
    role:Literal["human","ai"]
    content:str
class Conversation(BaseModel):
    messages:list[Message]
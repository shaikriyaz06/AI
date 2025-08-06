from langchain_openai import ChatOpenAI, OpenAIEmbeddings,AzureChatOpenAI,AzureOpenAIEmbeddings
from langchain_core.embeddings import Embeddings
from config.env import env
def chatModel():
    return ChatOpenAI(
        api_key=env.openai_api_key,
        base_url=env.openai_base_url,
        model=env.openai_model,
        temperature=0.7
    )
def embeddingModel() -> Embeddings:
    return OpenAIEmbeddings(
        api_key=env.openai_api_key,
        base_url=env.openai_base_url,
        model=env.embedding_model
    )

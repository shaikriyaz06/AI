from qdrant_client import QdrantClient
from functools import lru_cache
from config.env import env

@lru_cache()
def get_vector_db()->QdrantClient:
    if env.vector_db_server_mode:
        return QdrantClient(url=env.vector_database_url,api_key=env.vector_database_api_key)
    else:
        return QdrantClient(path=env.vector_database_path)
from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    vector_db_server_mode: bool 
    vector_database_url: str 
    vector_database_path: str 
    # mongodb_uri: str 
    # mongodb_db_name: str 
    openai_api_key: str 
    port: int 
    host: str 
    smtp_server: str
    smtp_port: int
    smtp_username: str
    smtp_password: str
    from_email: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_phone_number: str
    base_url: str
    deepgram_api_key: str
    embedding_model: str
    openai_model: str
    document_storage_path: str
    openai_base_url: str
    vapi_api_key:str
    google_client_id:str
    google_client_secret:str
    google_project_id:str
    vector_database_api_key:str
    model_config = SettingsConfigDict(env_file=".env")
    
@lru_cache()
def get_settings() -> Settings:
    return Settings()
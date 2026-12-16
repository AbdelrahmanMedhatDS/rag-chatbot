from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Literal

class Settings(BaseSettings):
    
    APP_NAME : str
    APP_VERSION : str
    
    # file
    FILE_VALIDE_TYPES:List[str]
    FILE_MAX_SIZE:int
    MAX_CHUNK_SIZE:int
    OCR_ENABLED: bool = False
    OCR_LANGUAGES: str = "ara+eng"
    OCR_TESSDATA: str | None = None
    OCR_MAX_PAGES: int = 120
    OCR_MIN_NATIVE_CHARS: int = 32

    # database
    MONGODB_URL:str
    MONGODB_DATABASE:str
    ASSETS_ROOT: str | None = None
    TEMPORAL_ADDRESS: str | None = None
    TEMPORAL_NAMESPACE: str = "default"
    TEMPORAL_TASK_QUEUE: str = "legal-rag-ingestion"

    # llm  
    GENERATION_BACKEND: str
    EMBEDDING_BACKEND: str
    GENERATION_ENABLED: bool = True
    EMBEDDING_ENABLED: bool = True

    OPENAI_API_KEY: str | None = None
    OPENAI_API_URL: str | None = None
    COHERE_API_KEY: str | None = None

    GENERATION_MODEL_ID: str | None = None
    WEB_SEARCH_API_KEY: str | None = None
    WEB_SEARCH_DOMAINS: list[str] = ["gov.eg"]
    SEMANTIC_CACHE_ENABLED: bool = False
    SMALL_GENERATION_MODEL_ID: str | None = None
    LLM_TOKEN_PRICES: dict[str, tuple[float, float]] = {}
    EMBEDDING_MODEL_ID: str | None = None
    EMBEDDING_MODEL_SIZE: int | None = None
    INPUT_DAFAULT_MAX_CHARACTERS: int = 24000
    GENERATION_DAFAULT_MAX_TOKENS: int = 500
    GENERATION_DAFAULT_TEMPERATURE: float = 0.2
    
    # vector db
    RERANKER_MODE: Literal["none", "legal_reference", "cohere"] = "none"
    RERANKER_MODEL: str = "rerank-v3.5"
    RETRIEVAL_MODE: Literal["dense", "hybrid"] = "dense"
    PINECONE_INDEX: str | None = None
    PINECONE_API_KEY: str | None = None
    PGVECTOR_DSN: str | None = None
    QDRANT_URL: str | None = None
    QDRANT_API_KEY: str | None = None
    VECTOR_DB_BACKEND : str
    VECTOR_DB_PATH : str
    VECTOR_DB_DISTANCE_METHOD: str | None = None

    # system reserved collections
    VECTOR_DB_COLLECTION_PREFIX: str = "collection_"
    SYSTEM_RESERVED_PROJECT_IDS: List[str] = ["1", "2", "3", "4", "5"]
    SYSTEM_ALLOW_RESERVED_WRITES: bool = False

    # chat memory
    CHAT_HISTORY_MAX_MESSAGES: int = 20
    CHAT_HISTORY_MAX_CHARS: int = 6000
    CHAT_CONTEXT_MAX_CHARS: int = 12000

    
    # default system propmt language
    PRIMARY_LANGUAGE:str = "en"
    DEFAULT_LANGUAGE:str = "en"


    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8"
    )

def get_settings():
    return Settings()
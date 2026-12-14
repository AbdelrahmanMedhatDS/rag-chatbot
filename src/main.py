import asyncio
from contextlib import AsyncExitStack, asynccontextmanager

import httpx
from fastapi import FastAPI
from motor.motor_asyncio import AsyncIOMotorClient

from controllers.reranking import Reranker
from controllers.semantic_cache import SemanticCache
from controllers.web_search import BraveSearch
from helpers.config import get_settings
from jobs.api import jobs_router
from routes import base_router, conversation_router, data_router, nlp_router, vectors_router
from stores.llm.LLMProviderFactory import LLMProviderFactory
from stores.llm.templates import TemplateParser
from stores.vectordb.VectorDBProviderFactory import VectorDBProviderFactory
from utils import setup_metrics


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    async with AsyncExitStack() as resources:
        mongo = AsyncIOMotorClient(settings.MONGODB_URL, serverSelectionTimeoutMS=3000)
        resources.callback(mongo.close)
        app.temporal_client = None
        app.temporal_lock = asyncio.Lock()
        app.mongo_conn = mongo
        app.db_client = mongo[settings.MONGODB_DATABASE]

        app.vectordb_client = VectorDBProviderFactory(settings).create(settings.VECTOR_DB_BACKEND)
        app.vectordb_client.connect()
        resources.callback(app.vectordb_client.disconnect)

        llms = LLMProviderFactory(settings)
        app.generation_client = None
        app.small_generation_client = None
        app.embedding_client = None
        if settings.GENERATION_ENABLED:
            app.generation_client = llms.create(settings.GENERATION_BACKEND)
            app.generation_client.set_generation_model(settings.GENERATION_MODEL_ID)
            if settings.SMALL_GENERATION_MODEL_ID:
                app.small_generation_client = llms.create(settings.GENERATION_BACKEND)
                app.small_generation_client.set_generation_model(settings.SMALL_GENERATION_MODEL_ID)
        if settings.EMBEDDING_ENABLED:
            app.embedding_client = llms.create(settings.EMBEDDING_BACKEND)
            app.embedding_client.set_embedding_model(settings.EMBEDDING_MODEL_ID, settings.EMBEDDING_MODEL_SIZE)
        http = await resources.enter_async_context(httpx.AsyncClient(timeout=8.0))
        if settings.RERANKER_MODE == "cohere" and not settings.COHERE_API_KEY:
            raise ValueError("COHERE_API_KEY is required for Cohere reranking")
        app.web_search = BraveSearch(http, settings.WEB_SEARCH_API_KEY, settings.WEB_SEARCH_DOMAINS) if settings.WEB_SEARCH_API_KEY else None
        app.semantic_cache = SemanticCache() if settings.SEMANTIC_CACHE_ENABLED else None
        app.reranker = Reranker(settings.RERANKER_MODE, settings.RERANKER_MODEL, settings.COHERE_API_KEY, http)
        app.template_parser = TemplateParser(
            language=settings.PRIMARY_LANGUAGE, default_language=settings.DEFAULT_LANGUAGE
        )
        yield


app = FastAPI(lifespan=lifespan, title="Legal RAG Chatbot API")
setup_metrics(app)
for router in (base_router, data_router, nlp_router, conversation_router, vectors_router, jobs_router):
    app.include_router(router)

import logging
import requests
from typing import List, Dict, Any

from core.config import CHROMA_HOST, CHROMA_PORT, CHROMA_COLLECTION_LAW, EMBEDDINGS_MODEL

logger = logging.getLogger("LawLabBackend")

_embeddings = None
_chroma_client = None
_chroma_status_cache = {"online": False, "checked_at": 0}

def get_embeddings():
    global _embeddings
    if _embeddings is None:
        logger.info(f"Cargando modelo SentenceTransformer {EMBEDDINGS_MODEL} de forma global en caché...")
        from langchain_community.embeddings import HuggingFaceEmbeddings
        _embeddings = HuggingFaceEmbeddings(model_name=EMBEDDINGS_MODEL)
    return _embeddings

def check_chromadb_status() -> bool:
    """Checks ChromaDB health with a 30-second cache to avoid redundant HTTP calls."""
    import time as _time
    now = _time.time()
    if now - _chroma_status_cache["checked_at"] < 30:
        return _chroma_status_cache["online"]
    try:
        response = requests.get(f"http://{CHROMA_HOST}:{CHROMA_PORT}/api/v2/heartbeat", timeout=2)
        online = response.status_code == 200
    except requests.RequestException:
        online = False
    _chroma_status_cache["online"] = online
    _chroma_status_cache["checked_at"] = now
    return online

def get_chroma_client():
    """Returns a singleton ChromaDB HTTP client, avoiding reconnection on every query."""
    global _chroma_client
    if _chroma_client is None:
        import chromadb
        _chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
    return _chroma_client

def get_retrieved_context(query: str, collection_name: str, k: int = 3) -> List[Dict[str, str]]:
    """
    Attempts to connect to ChromaDB and retrieve the most relevant chunks from the specified collection.
    If ChromaDB is not running or has no matches, returns an empty list.
    """
    if not check_chromadb_status():
        logger.warning("ChromaDB is offline. Skipping RAG retrieval.")
        return []
    
    try:
        embeddings = get_embeddings()
        client = get_chroma_client()
        
        collections = [col.name for col in client.list_collections()]
        if collection_name not in collections:
            logger.info(f"Collection '{collection_name}' not found in ChromaDB. RAG context is empty.")
            return []

        from langchain_community.vectorstores import Chroma
        db = Chroma(
            client=client,
            collection_name=collection_name,
            embedding_function=embeddings
        )
        
        docs_and_scores = db.similarity_search_with_score(query, k=k)
        
        filtered_chunks = []
        for doc, score in docs_and_scores:
            logger.info(f"[{collection_name}] Retrieved chunk with distance score: {score:.4f}")
            if score <= 1.2:  # slightly relaxed threshold for better retrieval
                doc_id = doc.metadata.get("source", "Desconocido")
                filtered_chunks.append({"id": doc_id, "text": doc.page_content})
            else:
                logger.info(f"[{collection_name}] Discarding chunk due to poor similarity score: {score:.4f}")
                
        return filtered_chunks
    except Exception as e:
        logger.error(f"Error in RAG context retrieval for {collection_name}: {str(e)}")
        return []


# Compatibilidad: la calculadora y la extracción viven en sus módulos.
# Se re-exportan aquí para no romper imports antiguos.
from services.calculator import calculate_seniority_months, calculate_spanish_severance  # noqa: E402,F401
from services.case_extraction import extract_case_parameters  # noqa: E402,F401

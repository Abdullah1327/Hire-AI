"""
rag/retriever.py
Retrieval and Q&A pipeline:
  - Embeds the query
  - Retrieves top-k chunks from ChromaDB
  - Injects context into Groq LLM to generate an answer

⚠️  DEPRECATED — superseded by backend/langgraph_agents/rag/retrieval_graph.py
    All active RAG retrieval (chat endpoint) now flows through the LangGraph
    retrieval_graph. This file is kept for reference only.
"""
import os
from typing import List, Dict
from dotenv import load_dotenv, find_dotenv
from groq import Groq
import chromadb

# Load environment fresh from root .env
load_dotenv(find_dotenv(), override=True)

CHROMA_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")
# Do NOT create client at module level — create it fresh on each call
# so .env changes always take effect
MODEL  = os.getenv("GROQ_MODEL", "llama3-8b-8192")

# ── ChromaDB client ───────────────────────────────────────────────
_chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
_collection    = _chroma_client.get_or_create_collection(name="hr_knowledge")


_embedding_model = None

def _get_embedding_model():
    """Lazy-load the embedding model to improve response times."""
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedding_model


def _embed_query(text: str) -> List[float]:
    """Embed a single query string using cached model."""
    model = _get_embedding_model()
    return model.encode(text, show_progress_bar=False).tolist()


def retrieve_and_answer(query: str, top_k: int = 3) -> Dict:
    """
    1. Retrieve context from ChromaDB
    2. Format prompt with context
    3. Get answer from Groq
    """
    query_embedding = _embed_query(query)
    
    # Retrieve
    results = _collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k
    )
    
    contexts = results.get("documents", [[]])[0]
    metadatas = results.get("metadatas", [[]])[0]
    
    context_str = "\n\n".join(contexts) if contexts else "No relevant policy information found."
    
    # Generate
    system_prompt = f"""You are an expert HR assistant. Answer the employee's question based ONLY on the provided HR policy context.
If the context doesn't contain the answer, say "I don't have enough information in the HR policies to answer that. Please contact HR directly."

CONTEXT:
{context_str}
"""

    try:
        load_dotenv(find_dotenv(), override=True)
        api_key = os.getenv("GROQ_API_KEY")
        model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        if not api_key:
            return {"answer": "❌ GROQ_API_KEY not set in .env file. Please add it.", "sources": []}
        groq_client = Groq(api_key=api_key)
        response = groq_client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": query}
            ],
            temperature=0.2,
            max_tokens=800
        )
        answer = response.choices[0].message.content
        
        sources = [m.get("title", "Unknown Source") for m in metadatas]
        return {
            "answer": answer,
            "sources": list(set(sources))
        }
    except Exception as e:
        return {
            "answer": f"I encountered an error while processing your request: {str(e)}",
            "sources": []
        }

"""
backend/langgraph_agents/rag/retrieval_graph.py

LangGraph-based RAG retrieval pipeline.
Replaces rag/retriever.py — same logic, restructured as a StateGraph.

Pipeline:  embed_query_node → retrieve_chunks_node → generate_answer_node → END

Public API (backwards-compatible):
    retrieve_and_answer(query, top_k) -> dict
"""
import os
from typing import Dict

from dotenv import load_dotenv, find_dotenv
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import RetrievalState

load_dotenv(find_dotenv(), override=True)

CHROMA_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")

# ── Lazy singletons ───────────────────────────────────────────────────────────
_chroma_client   = None
_collection      = None
_embedding_model = None


def _get_collection():
    global _chroma_client, _collection
    if _collection is None:
        import chromadb
        _chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
        _collection = _chroma_client.get_or_create_collection(name="hr_knowledge")
    return _collection


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedding_model


# ── Graph nodes ───────────────────────────────────────────────────────────────

def embed_query_node(state: RetrievalState) -> RetrievalState:
    """Embed the user query using sentence-transformers."""
    model     = _get_embedding_model()
    embedding = model.encode(state["query"], show_progress_bar=False).tolist()
    return {**state, "query_embedding": embedding}


def retrieve_chunks_node(state: RetrievalState) -> RetrievalState:
    """Query ChromaDB for the top-k most relevant chunks."""
    collection = _get_collection()
    top_k      = state.get("top_k", 3)

    results   = collection.query(
        query_embeddings=[state["query_embedding"]],
        n_results=top_k,
    )
    contexts  = results.get("documents",  [[]])[0]
    metadatas = results.get("metadatas",  [[]])[0]

    return {**state, "contexts": contexts, "metadatas": metadatas}


def generate_answer_node(state: RetrievalState) -> RetrievalState:
    """Build RAG prompt and call Groq to generate a grounded answer."""
    load_dotenv(find_dotenv(), override=True)

    contexts     = state.get("contexts", [])
    metadatas    = state.get("metadatas", [])
    context_str  = "\n\n".join(contexts) if contexts else "No relevant policy information found."
    sources      = list({m.get("title", "Unknown Source") for m in metadatas})

    system_prompt = (
        "You are an expert HR assistant. Answer the employee's question based ONLY on the "
        "provided HR policy context.\n"
        "If the context doesn't contain the answer, say: "
        "'I don't have enough information in the HR policies to answer that. "
        "Please contact HR directly.'\n\n"
        f"CONTEXT:\n{context_str}"
    )

    try:
        from groq import Groq
        api_key = os.getenv("GROQ_API_KEY")
        model   = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

        if not api_key:
            return {**state, "answer": "❌ GROQ_API_KEY not set in .env file.", "sources": []}

        client   = Groq(api_key=api_key)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": state["query"]},
            ],
            temperature=0.2,
            max_tokens=800,
        )
        answer = response.choices[0].message.content
        return {**state, "answer": answer, "sources": sources}

    except Exception as e:
        return {
            **state,
            "answer":  f"I encountered an error while processing your request: {str(e)}",
            "sources": [],
        }


# ── Build & compile graph ─────────────────────────────────────────────────────

def _build_retrieval_graph() -> StateGraph:
    builder = StateGraph(RetrievalState)
    builder.add_node("embed_query",    embed_query_node)
    builder.add_node("retrieve_chunks", retrieve_chunks_node)
    builder.add_node("generate_answer", generate_answer_node)

    builder.set_entry_point("embed_query")
    builder.add_edge("embed_query",     "retrieve_chunks")
    builder.add_edge("retrieve_chunks", "generate_answer")
    builder.add_edge("generate_answer", END)

    return builder.compile()


retrieval_graph = _build_retrieval_graph()


# ── Public API (backwards-compatible with original retriever.py) ──────────────

def retrieve_and_answer(query: str, top_k: int = 3) -> Dict:
    """
    Retrieve HR policy context from ChromaDB and generate a Groq answer.
    Returns: { "answer": str, "sources": list[str] }
    """
    initial_state: RetrievalState = {
        "query":           query,
        "top_k":           top_k,
        "query_embedding": [],
        "contexts":        [],
        "metadatas":       [],
        "answer":          "",
        "sources":         [],
    }
    final_state = retrieval_graph.invoke(initial_state)
    return {
        "answer":  final_state.get("answer", ""),
        "sources": final_state.get("sources", []),
    }

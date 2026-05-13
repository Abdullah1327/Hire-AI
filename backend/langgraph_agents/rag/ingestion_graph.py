"""
backend/langgraph_agents/rag/ingestion_graph.py

LangGraph-based document ingestion pipeline.
Replaces rag/ingestor.py — same logic, restructured as a StateGraph.

Pipeline:  chunk_node → embed_node → store_node → END

Public API (backwards-compatible):
    ingest_text(text, metadata, doc_id) -> int
    ingest_pdf(pdf_path, metadata)      -> int
    ingest_default_policies()
"""
import os
import uuid
from typing import Optional

from dotenv import load_dotenv
from langgraph.graph import StateGraph, END

from backend.langgraph_agents.state import IngestionState

load_dotenv()

CHROMA_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")

# ── Lazy singletons ───────────────────────────────────────────────────────────
_chroma_client = None
_collection    = None
_embedding_model = None


def _get_collection():
    global _chroma_client, _collection
    if _collection is None:
        import chromadb
        _chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
        _collection = _chroma_client.get_or_create_collection(
            name="hr_knowledge",
            metadata={"hnsw:space": "cosine"},
        )
    return _collection


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        print("[RAG Ingestor] Loading sentence-transformer model (all-MiniLM-L6-v2)...")
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedding_model


# ── Graph nodes ───────────────────────────────────────────────────────────────

def chunk_node(state: IngestionState) -> IngestionState:
    """Split raw text into overlapping chunks."""
    from langchain.text_splitter import RecursiveCharacterTextSplitter
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        separators=["\n\n", "\n", ".", " "],
    )
    chunks = splitter.split_text(state["text"])
    return {**state, "chunks": chunks}


def embed_node(state: IngestionState) -> IngestionState:
    """Embed all chunks using sentence-transformers."""
    model = _get_embedding_model()
    embeddings = model.encode(state["chunks"], show_progress_bar=False).tolist()
    return {**state, "embeddings": embeddings}


def store_node(state: IngestionState) -> IngestionState:
    """Upsert chunks + embeddings into ChromaDB."""
    collection = _get_collection()
    chunks     = state["chunks"]
    embeddings = state["embeddings"]
    doc_id     = state["doc_id"]
    metadata   = state["metadata"]

    if not chunks:
        return {**state, "num_chunks": 0}

    ids   = [f"{doc_id}_chunk{i}" for i in range(len(chunks))]
    metas = [metadata for _ in chunks]

    collection.upsert(
        documents=chunks,
        embeddings=embeddings,
        ids=ids,
        metadatas=metas,
    )
    return {**state, "num_chunks": len(chunks)}


# ── Build & compile graph ─────────────────────────────────────────────────────

def _build_ingestion_graph() -> StateGraph:
    builder = StateGraph(IngestionState)
    builder.add_node("chunk", chunk_node)
    builder.add_node("embed", embed_node)
    builder.add_node("store", store_node)

    builder.set_entry_point("chunk")
    builder.add_edge("chunk", "embed")
    builder.add_edge("embed", "store")
    builder.add_edge("store", END)

    return builder.compile()


ingestion_graph = _build_ingestion_graph()


# ── Public API (backwards-compatible with original ingestor.py) ───────────────

def ingest_text(
    text:     str,
    metadata: Optional[dict] = None,
    doc_id:   Optional[str]  = None,
) -> int:
    """Chunk and ingest raw text into ChromaDB. Returns number of chunks stored."""
    if not text or not text.strip():
        return 0
    initial_state: IngestionState = {
        "text":       text,
        "metadata":   metadata or {},
        "doc_id":     doc_id or str(uuid.uuid4()),
        "chunks":     [],
        "embeddings": [],
        "num_chunks": 0,
    }
    final_state = ingestion_graph.invoke(initial_state)
    return final_state.get("num_chunks", 0)


def ingest_pdf(pdf_path: str, metadata: Optional[dict] = None) -> int:
    """Extract text from a PDF file and ingest it."""
    import pdfplumber
    with pdfplumber.open(pdf_path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    doc_id = os.path.basename(pdf_path).replace(" ", "_")
    return ingest_text(text, metadata=metadata or {"source": pdf_path}, doc_id=doc_id)


def ingest_default_policies() -> None:
    """Seed ChromaDB with built-in HR policy documents on first run."""
    collection = _get_collection()
    if collection.count() > 0:
        print(f"[RAG Ingestor] Vector store already has {collection.count()} items. Skipping default seeding.")
        return

    defaults = [
        {
            "title":   "Leave Policy",
            "content": (
                "Employees are entitled to 15 days of annual leave, 10 days of sick leave, "
                "and 5 days of casual leave per year. Leave must be applied at least 2 days in advance "
                "except in medical emergencies. Leave requests are approved by the HR manager. "
                "Unused annual leave can be carried forward up to 10 days."
            ),
        },
        {
            "title":   "Attendance Policy",
            "content": (
                "Employees must mark attendance daily before 9:30 AM. "
                "More than 3 late arrivals in a month will result in a half-day deduction. "
                "Remote work is allowed on Wednesdays and Fridays with manager approval. "
                "Attendance records are reviewed monthly by HR."
            ),
        },
        {
            "title":   "Code of Conduct",
            "content": (
                "All employees must maintain professional behavior at all times. "
                "Harassment, discrimination, or misconduct will not be tolerated. "
                "Complaints can be raised anonymously through the HR complaint system. "
                "Violations may result in disciplinary action including termination."
            ),
        },
        {
            "title":   "Recruitment Policy",
            "content": (
                "All job openings must be posted internally for 5 days before external posting. "
                "CVs are ranked by the AI system based on job description match score. "
                "Candidates with a score above 70 are shortlisted for interviews. "
                "Interview results are communicated within 3 business days."
            ),
        },
        {
            "title":   "Compensation Policy",
            "content": (
                "Salaries are disbursed on the 28th of each month. "
                "Performance bonuses are awarded bi-annually based on KPI scores. "
                "Salary increments are processed during the annual review in December. "
                "Employees can raise salary discrepancies through the complaint system."
            ),
        },
    ]

    print("[RAG Ingestor] Seeding default HR policies into ChromaDB...")
    for policy in defaults:
        ingest_text(
            text=f"Policy: {policy['title']}\n\n{policy['content']}",
            metadata={"source": "default_policy", "title": policy["title"]},
            doc_id=f"default_{policy['title'].lower().replace(' ', '_')}",
        )
    print(f"[RAG Ingestor] Seeded {len(defaults)} default HR policies.")

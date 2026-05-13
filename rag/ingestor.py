"""
rag/ingestor.py
Document ingestion pipeline:
  - Accepts raw text or a PDF file path
  - Chunks the text
  - Embeds using sentence-transformers
  - Stores in ChromaDB

⚠️  DEPRECATED — superseded by backend/langgraph_agents/rag/ingestion_graph.py
    All active ingestion (startup seeding + policy creation) now flows through
    the LangGraph ingestion_graph. This file is kept for reference only.
"""
import os
import uuid
from typing import Optional
from dotenv import load_dotenv
import chromadb
from chromadb.config import Settings
from langchain.text_splitter import RecursiveCharacterTextSplitter

load_dotenv()

CHROMA_PATH = os.getenv("CHROMA_DB_PATH", "./chroma_db")

# ── ChromaDB client (persistent) ──────────────────────────────────
_chroma_client = chromadb.PersistentClient(path=CHROMA_PATH)
_collection    = _chroma_client.get_or_create_collection(
    name="hr_knowledge",
    metadata={"hnsw:space": "cosine"},
)

# ── Text splitter ─────────────────────────────────────────────────
_splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", ".", " "],
)

# ── Embedding Model (Lazy Loading) ───────────────────────────────
_embedding_model = None

def get_embedding_model():
    global _embedding_model
    if _embedding_model is None:
        from sentence_transformers import SentenceTransformer
        print("[RAG] Loading sentence-transformer model (all-MiniLM-L6-v2)...")
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
    return _embedding_model


def _embed(texts: list[str]) -> list[list[float]]:
    """Embed a list of texts using sentence-transformers (local, no API cost)."""
    model = get_embedding_model()
    return model.encode(texts, show_progress_bar=False).tolist()


def ingest_text(
    text:     str,
    metadata: Optional[dict] = None,
    doc_id:   Optional[str]  = None,
) -> int:
    """
    Chunk and ingest raw text into ChromaDB.
    Returns the number of chunks stored.
    """
    chunks = _splitter.split_text(text)
    if not chunks:
        return 0

    embeddings = _embed(chunks)
    ids        = [doc_id + f"_chunk{i}" if doc_id else str(uuid.uuid4()) for i in range(len(chunks))]
    metas      = [metadata or {} for _ in chunks]

    _collection.upsert(
        documents=chunks,
        embeddings=embeddings,
        ids=ids,
        metadatas=metas,
    )
    return len(chunks)


def ingest_pdf(pdf_path: str, metadata: Optional[dict] = None) -> int:
    """Extract text from a PDF file and ingest it."""
    import pdfplumber
    with pdfplumber.open(pdf_path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    doc_id = os.path.basename(pdf_path).replace(" ", "_")
    return ingest_text(text, metadata=metadata or {"source": pdf_path}, doc_id=doc_id)


def ingest_default_policies():
    """Seed ChromaDB with built-in HR policy documents on first run."""
    defaults = [
        {
            "title": "Leave Policy",
            "content": (
                "Employees are entitled to 15 days of annual leave, 10 days of sick leave, "
                "and 5 days of casual leave per year. Leave must be applied at least 2 days in advance "
                "except in medical emergencies. Leave requests are approved by the HR manager. "
                "Unused annual leave can be carried forward up to 10 days."
            ),
        },
        {
            "title": "Attendance Policy",
            "content": (
                "Employees must mark attendance daily before 9:30 AM. "
                "More than 3 late arrivals in a month will result in a half-day deduction. "
                "Remote work is allowed on Wednesdays and Fridays with manager approval. "
                "Attendance records are reviewed monthly by HR."
            ),
        },
        {
            "title": "Code of Conduct",
            "content": (
                "All employees must maintain professional behavior at all times. "
                "Harassment, discrimination, or misconduct will not be tolerated. "
                "Complaints can be raised anonymously through the HR complaint system. "
                "Violations may result in disciplinary action including termination."
            ),
        },
        {
            "title": "Recruitment Policy",
            "content": (
                "All job openings must be posted internally for 5 days before external posting. "
                "CVs are ranked by the AI system based on job description match score. "
                "Candidates with a score above 70 are shortlisted for interviews. "
                "Interview results are communicated within 3 business days."
            ),
        },
        {
            "title": "Compensation Policy",
            "content": (
                "Salaries are disbursed on the 28th of each month. "
                "Performance bonuses are awarded bi-annually based on KPI scores. "
                "Salary increments are processed during the annual review in December. "
                "Employees can raise salary discrepancies through the complaint system."
            ),
        },
    ]

    # Check if we already have data to avoid redundant work
    if _collection.count() > 0:
        print(f"[RAG] Vector store already has {_collection.count()} items. Skipping default seeding.")
        return

    print("[RAG] Seeding default HR policies into ChromaDB...")
    for policy in defaults:
        ingest_text(
            text=f"Policy: {policy['title']}\n\n{policy['content']}",
            metadata={"source": "default_policy", "title": policy["title"]},
            doc_id=f"default_{policy['title'].lower().replace(' ', '_')}",
        )
    print(f"[RAG] Seeded {len(defaults)} default HR policies into ChromaDB.")

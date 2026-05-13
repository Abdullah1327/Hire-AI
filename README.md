# AI-Powered HR Automation System Using Agentic RAG

This is a production-ready, modular HR system featuring an Agentic RAG architecture for automated policy Q&A and task execution.

## 🚀 Features
- **Auth**: JWT-based login/signup with Employee/HR roles.
- **Unified Chat**: Toggle between **Chatbot** (RAG Q&A) and **Agent** (Actions).
- **Agents**: Specialized agents for Leave, Attendance, Interviews, CVs, and Complaints.
- **RAG Pipeline**: ChromaDB-backed retrieval using Groq (llama3) and sentence-transformers.
- **CV Intelligence**: Batch upload up to 50 PDFs and AI ranking against Job Descriptions.
- **Dashboard**: Premium UI matching the HireAI design system.

---

## 🛠️ Step 9: Setup & Installation

### 1. Prerequisites
- Python 3.9+
- A [Groq API Key](https://console.groq.com/)

### 2. Environment Configuration
1. Clone or copy the project files.
2. Create a `.env` file from the `.env.example`:
   ```bash
   cp .env.example .env
   ```
3. Update `.env` with your **GROQ_API_KEY**.

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Run the Backend (FastAPI)
```bash
python -m backend.main
```
The API will be available at `http://localhost:8000`. On startup, it will automatically seed the RAG vector store with default HR policies.

### 5. Run the Frontend (Streamlit)
Open a new terminal and run:
```bash
streamlit run frontend/app.py
```
The dashboard will open in your browser at `http://localhost:8501`.

---

## 🏗️ Project Structure
- `backend/`: FastAPI application, routes, models, and agents.
- `frontend/`: Streamlit UI, custom components, and pages.
- `rag/`: Ingestion and retrieval logic for the HR knowledge base.
- `utils/`: Shared utilities including the API client.
- `chroma_db/`: Local vector database storage.
- `uploaded_cvs/`: Storage for candidate resumes.

---

## 🤖 Using the AI Assistant
- **Chatbot Mode**: Ask questions like "What is our leave policy?" or "How do I mark attendance?".
- **Agent Mode**: Execute tasks like "Apply for sick leave for next Monday" or "Mark me as present for today". HR users can also say "Rank the current candidates for a Data Scientist role".

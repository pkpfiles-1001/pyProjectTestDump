# AGENTS.md — Project Handoff

This file is the working handoff for the next agent or developer. Read it before changing code.

## Project

**Name:** Resolvix · IntelliSupport AI  
**Type:** Training sprint MVP, evaluated by an SME  
**Goal:** Agentic customer support with document-grounded RAG and human-in-the-loop approval.

Source BRDs (in repository root):

- `brdMain.docx` — the document shown to the SME
- `IntelliSupport_AI_BRD 2 (1).docx` — full implementation requirements

## Decisions already made

- Frontend: **React + Vite + TypeScript**, because `brdMain.docx` specifies React. The full BRD mentions Streamlit; React wins.
- Backend: **FastAPI + Pydantic**.
- Database: **SQLite + SQLAlchemy**.
- Agent: **LangChain `create_agent`**.
- LLM: OpenAI-compatible `ChatOpenAI` using:
  - `GENAI_BASE_URL`
  - `GENAI_API_KEY`
  - `GENAI_MODEL=gemini-4-neon`
- RAG: `PyPDFLoader` → recursive splitter → `sentence-transformers/all-MiniLM-L6-v2` → ChromaDB.
- Human approval: `HumanInTheLoopMiddleware` with `interrupt_mode="per_call"` and a LangGraph `SqliteSaver` checkpointer.
- Observability: LangSmith integration was removed at user request. The `langsmith` package remains installed only as a transitive dependency of `langchain-core`; no tracing is configured or used.
- Keep the feature set focused on the BRD. Do not add payments, fulfillment, real auth, etc.
- UI should be polished enough to impress the SME, but do not overbuild beyond the BRD.

The user will provide the real GENAI API key later. Do not commit any real key.

## Current status

- Backend is implemented.
- React frontend is implemented and builds successfully.
- `frontend/dist` has been built.
- `README.md` exists with setup and run instructions.
- LangSmith integration has been removed from app config, dependencies, `.env.example`, tests and docs. The `langsmith` package remains installed only transitively through `langchain-core`.
- `.env` does **not** exist yet. `.env.example` is present.
- No commit has been made for the implementation. `git status` shows the whole project as untracked. Do not commit unless the user asks.
- Backend tests:
  - Last completed run: **11 passed, 3 failed**.
  - The 3 failures were all in `tests/test_documents_rag.py` due to a helper bug: `make_pdf()` returned a string instead of a `Path`.
  - That helper bug has been fixed, but the test suite has **not** been rerun successfully since.
  - The follow-up run hung because of the RAG lock deadlock described below.
- Post-LangSmith-removal checks: `ruff` passes, and the 9 non-RAG tests pass. RAG tests were not rerun because the deadlock below is still present.

## Critical blocker to fix first

**File:** `app/services/rag.py`

`get_vectorstore()` acquires `_lock`, then calls `get_embeddings()`. When embeddings are not loaded yet, `get_embeddings()` tries to acquire the same non-reentrant `_lock`. This deadlocks on the first PDF upload or RAG search.

Relevant code:

```python
_lock = threading.Lock()

def get_embeddings() -> HuggingFaceEmbeddings:
    global _embeddings
    if _embeddings is None:
        with _lock:
            if _embeddings is None:
                ...

def get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is None:
        with _lock:
            if _vectorstore is None:
                _vectorstore = Chroma(
                    embedding_function=get_embeddings(),  # deadlocks here
                    ...
                )
```

**Recommended fix:** resolve embeddings before taking the vectorstore lock:

```python
def get_vectorstore() -> Chroma:
    global _vectorstore
    if _vectorstore is None:
        embeddings = get_embeddings()
        with _lock:
            if _vectorstore is None:
                _vectorstore = Chroma(
                    collection_name="intellisupport_policies",
                    embedding_function=embeddings,
                    persist_directory=str(settings.chroma_dir),
                )
    return _vectorstore
```

Alternatively use `threading.RLock()`, but the explicit ordering is clearer.

**After the fix:**

1. Run the RAG tests with a generous timeout:
   ```powershell
   .venv\Scripts\python.exe -m pytest tests/test_documents_rag.py -q
   ```
   The first run may download the embedding model and take several minutes. That is expected.

2. Run the full suite:
   ```powershell
   .venv\Scripts\python.exe -m pytest -q
   ```

3. Run backend lint:
   ```powershell
   .venv\Scripts\python.exe -m ruff check app tests
   ```

4. Run the frontend build:
   ```powershell
   cd frontend
   npm run build
   ```

## Remaining work after the blocker

1. Fix the RAG deadlock.
2. Rerun RAG tests, full pytest, ruff, and frontend build.
3. Add a sample text-based warranty PDF for the demo if desired, for example `samples/warranty_policy.pdf`. The README currently tells the user to upload any text-based policy PDF; no sample file exists yet.
4. Start both services and verify the complete flow with the real GENAI key once the user provides it:
   - Create a customer and a ticket.
   - Upload a warranty PDF.
   - Ask a policy question and verify citations.
   - Ask for a replacement.
   - Verify the ticket stays unchanged while the approval is pending.
   - Approve, reject and edit from the manager console.
   - Verify the final customer-visible response and ticket status.
5. Check FastAPI static serving at `http://localhost:8000/` after `frontend/dist` exists.
6. Update `README.md` only if behavior or commands change.
7. Update this handoff file after major changes.

## How to run

### Environment

Create `.env` from `.env.example`:

```powershell
Copy-Item .env.example .env
```

Set the real values later:

```env
GENAI_BASE_URL=...
GENAI_API_KEY=...
GENAI_MODEL=gemini-4-neon
MANAGER_API_KEY=manager-demo-key
```

### Backend

```powershell
uv sync --python 3.11
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

- Health: `http://localhost:8000/health`
- Swagger: `http://localhost:8000/docs`

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

- Dev UI: `http://localhost:5173`
- The Vite dev server proxies API calls to `http://127.0.0.1:8000`.

### Built UI

`frontend/dist` already exists. After starting the backend, `http://localhost:8000/` serves the built UI because `app/main.py` mounts `frontend/dist` when it exists at import time. Restart uvicorn after rebuilding.

## Key implementation notes

### Backend layout

```text
app/
  main.py          FastAPI app, CORS, static frontend, /health, /manager/verify
  config.py        pydantic-settings config; GENAI_* variables
  db.py            SQLAlchemy engine, SessionLocal, Base
  models.py        Customer, Ticket, Approval, Document
  schemas.py       Pydantic schemas
  deps.py          X-Manager-Key authorization
  routers/
    customers.py   Customer CRUD
    tickets.py     Ticket CRUD
    chat.py        Agent invocation, pending approval creation, history
    documents.py   Manager-only PDF upload/list/delete
    approvals.py   Manager-only approval list/decision endpoints
  services/
    agent.py       Agent tools, dynamic prompt, LLM, checkpointer
    rag.py         PDF ingestion, Chroma retrieval (contains the deadlock)
    approvals.py   Approval validation and resume logic
```

### Agent tools

- `get_ticket_status(ticket_id)`
- `create_ticket(subject, description)`
- `search_warranty_policy(query)`
- `approve_replacement(ticket_id, customer_id, justification)`

The current customer ID is supplied through `SupportContext`; tools enforce ownership server-side.

### Human-in-the-loop behavior

- `HumanInTheLoopMiddleware` gates only `approve_replacement`.
- `interrupt_mode="per_call"` is used.
- The interrupt ID is stored in `Approval.interrupt_id`.
- Manager decisions resume with:
  ```python
  Command(resume={approval.interrupt_id: decision_payload})
  ```
- Approve payload: `{"type": "approve"}`
- Reject payload: `{"type": "reject", "message": "..."}`
- Edit payload:
  ```python
  {
      "type": "edit",
      "edited_action": {
          "name": "approve_replacement",
          "args": {"ticket_id": ..., "customer_id": ..., "justification": "..."}
      }
  }
  ```
- Pending approvals do not change ticket state.
- Rejections never execute the tool.
- Duplicate decisions return `409`.
- Ticket status becomes `replacement_approved` only after execution.

### Thread IDs

- Generated as `cust-{customer_id}-{random}`.
- `GET /chat/{thread_id}/history` checks the thread prefix against `customer_id`.
- Checkpoints persist to `data/checkpoints.db` via `SqliteSaver`.

### LLM

- `ChatOpenAI` is configured with `use_responses_api=False` for compatibility with the provided OpenAI-compatible gateway.
- If `GENAI_*` is not configured, chat returns `503`.

### Test setup

- `tests/conftest.py` sets all runtime paths to a temporary test directory before importing the app.
- Manager test key: `test-manager-key`.
- Agent approval tests monkeypatch `agent_service._agent` with a fake tool-calling model and `InMemorySaver`.
- The fake model class in `tests/test_agent_approvals.py` subclasses `GenericFakeChatModel` and overrides `bind_tools`.

## Environment variables

| Variable | Purpose |
|---|---|
| `GENAI_BASE_URL` | OpenAI-compatible gateway base URL |
| `GENAI_API_KEY` | Gateway API key |
| `GENAI_MODEL` | Model name, currently `gemini-4-neon` |
| `MANAGER_API_KEY` | Manager authorization key |
| `DATABASE_URL` | Default `sqlite:///data/intellisupport.db` |
| `CHROMA_DIR` | Default `data/chroma_db` |
| `UPLOAD_DIR` | Default `documents/uploads` |
| `CHECKPOINT_PATH` | Default `data/checkpoints.db` |
| `EMBEDDING_MODEL` | Default `sentence-transformers/all-MiniLM-L6-v2` |
| `ALLOWED_ORIGINS` | CORS origins |
| `VITE_API_BASE_URL` | Optional frontend API base URL |

## Important constraints

- Do not commit `.env`, `data/`, `documents/uploads/`, `node_modules/`, `frontend/dist/` or `.venv/`.
- Do not hardcode the GENAI key into frontend or source files.
- Do not replace React with Streamlit.
- Keep changes focused on the BRD and SME demo.
- The user prefers concise communication and wants a working, polished sprint project.
- The next agent should update this file after completing the blocker and verification.

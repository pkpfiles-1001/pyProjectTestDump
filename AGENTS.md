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
- RAG: `PyPDFLoader` → recursive splitter → local SQLite FTS5 with BM25 ranking. No embeddings or external retrieval service.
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
- Backend tests: **14 passed** after migrating policy retrieval to local SQLite FTS5. `ruff check app tests` passes.
- The previous Hugging Face model download and Chroma vector store are no longer used. Existing Chroma data is not migrated; re-upload PDFs to build the FTS5 index.

## RAG implementation

- `app/services/rag.py` extracts PDF text, splits it into page-aware chunks, and indexes those chunks in `data/policy_index.sqlite3`.
- Search uses SQLite FTS5 with BM25 ranking. It is local and requires no embedding model downloads or external retrieval service.
- FTS5 is included in the project's Python SQLite build. The current environment confirmed FTS5 support.
- Retrieval is keyword-based, not semantic; questions should include terms from the policy.
- After changing RAG behavior, run the focused RAG tests, full pytest suite, Ruff, and frontend build.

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
    rag.py         PDF ingestion and local SQLite FTS5/BM25 retrieval
    approvals.py   Approval validation and resume logic
  tickets.py     Customer-owned ticket closure rules
```

### Agent tools

- `get_ticket_status(ticket_id)`
- `create_ticket(subject, description)`
- `close_ticket(ticket_id)`
- `search_warranty_policy(query)`
- `approve_replacement(ticket_id, customer_id, justification)`

The current customer ID is supplied through `SupportContext`; tools enforce ownership server-side.
Ticket closure requires explicit customer intent and is limited to open or in-progress tickets
without a pending replacement approval.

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
| `RAG_INDEX_PATH` | Default `data/policy_index.sqlite3` |
| `UPLOAD_DIR` | Default `documents/uploads` |
| `CHECKPOINT_PATH` | Default `data/checkpoints.db` |
| `ALLOWED_ORIGINS` | CORS origins |
| `VITE_API_BASE_URL` | Optional frontend API base URL |

## Important constraints

- Do not commit `.env`, `data/`, `documents/uploads/`, `node_modules/`, `frontend/dist/` or `.venv/`.
- Do not hardcode the GENAI key into frontend or source files.
- Do not replace React with Streamlit.
- Keep changes focused on the BRD and SME demo.
- The user prefers concise communication and wants a working, polished sprint project.
- `study.md` is the detailed SME study guide; keep it aligned with the implementation when code changes.

# Resolvix · IntelliSupport AI

Agentic customer support with document-grounded RAG and human-in-the-loop approval.

Customers create and track support tickets and chat with an AI assistant that answers from uploaded policy PDFs. When the assistant proposes a product replacement, the agent pauses before executing the sensitive tool call. A support manager reviews the evidence and approves, edits or rejects the proposal. Every decision is recorded, and the agent resumes from a persisted checkpoint.

The project implements the requirements in `brdMain.docx` and `IntelliSupport_AI_BRD 2 (1).docx`.

---

## Features

- Customer and ticket CRUD APIs with validation
- Customer dashboard for tickets, status tracking and AI chat
- Manager dashboard for PDF uploads and replacement approvals
- PDF ingestion with page-aware chunking and embeddings
- Semantic policy search backed by ChromaDB
- LangChain tool-calling agent with four tools
- Human approval middleware that pauses `approve_replacement`
- Approve, edit and reject flows with audit records
- LangGraph SQLite checkpoints so pending approvals survive restarts
- Optional LangSmith tracing for agent, tool and retrieval activity

## Architecture

```text
React + Vite
     |
     v
FastAPI + Pydantic
     |
     |-- SQLAlchemy ------> SQLite (customers, tickets, approvals, documents)
     |
     |-- LangChain create_agent
     |     |-- get_ticket_status
     |     |-- create_ticket
     |     |-- search_warranty_policy ---> ChromaDB
     |     |                               ^
     |     |                               |
     |     |                     Sentence Transformers
     |     |                               ^
     |     |                               |
     |     |                     PDF chunks from PyPDFLoader
     |     |
     |     |-- HumanInTheLoopMiddleware
     |     |-- LangGraph SQLite checkpointer
     |
     |-- LangSmith traces (optional)
```

## Tech stack

| Layer | Technology |
|---|---|
| Backend | FastAPI, Pydantic |
| Database | SQLite, SQLAlchemy |
| Agent | LangChain `create_agent` |
| LLM | OpenAI-compatible `ChatOpenAI` gateway |
| RAG | PyPDFLoader, recursive text splitter, Sentence Transformers, ChromaDB |
| Human approval | `HumanInTheLoopMiddleware`, LangGraph SQLite checkpointer |
| Frontend | React, TypeScript, Vite |
| Observability | LangSmith (optional) |
| Runtime | Python 3.11, `uv`, Node.js |

## Requirements

- Python 3.11 (use the `uv`-managed interpreter)
- [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- An OpenAI-compatible GENAI endpoint, base URL, API key and model name
- A text-based PDF policy document for the demo

Python 3.15 is not recommended because some machine-learning dependencies may not provide compatible wheels yet.

## Quick start

### 1. Create the environment file

Copy the example file and edit it:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set your GENAI gateway values. You can leave them blank while setting up the UI, but chat will return `503` until they are configured.

```env
GENAI_BASE_URL=https://your-genai-gateway.example.com/v1
GENAI_API_KEY=your-api-key
GENAI_MODEL=gemini-4-neon

MANAGER_API_KEY=manager-demo-key
```

Optional tracing:

```env
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=your-langsmith-key
LANGSMITH_PROJECT=intellisupport-ai
```

`.env` is gitignored. Never commit real keys.

### 2. Install Python dependencies

From the repository root:

```powershell
uv sync --python 3.11
```

This creates `.venv` with Python 3.11 and installs the locked dependencies.

### 3. Start the backend

```powershell
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Useful URLs:

- API health: <http://localhost:8000/health>
- Swagger API docs: <http://localhost:8000/docs>

On macOS/Linux, activate the virtual environment first or run `.venv/bin/python -m uvicorn ...`.

### 4. Start the frontend

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open <http://localhost:5173>.

The Vite dev server proxies API requests to `http://127.0.0.1:8000`.

### Production-style single server

Build the frontend once:

```powershell
cd frontend
npm run build
cd ..
```

Then restart the backend. FastAPI serves `frontend/dist` at <http://localhost:8000/>.

## Environment variables

| Variable | Description |
|---|---|
| `GENAI_BASE_URL` | OpenAI-compatible gateway base URL |
| `GENAI_API_KEY` | Gateway API key |
| `GENAI_MODEL` | Chat model name, for example `gemini-4-neon` |
| `MANAGER_API_KEY` | Manager key for document uploads and approval actions |
| `LANGSMITH_TRACING` | Enable LangSmith tracing with `true` |
| `LANGSMITH_API_KEY` | LangSmith API key |
| `LANGSMITH_PROJECT` | LangSmith project name |
| `DATABASE_URL` | SQLite URL, default `sqlite:///data/intellisupport.db` |
| `CHROMA_DIR` | Chroma persistence directory, default `data/chroma_db` |
| `UPLOAD_DIR` | Uploaded PDF directory, default `documents/uploads` |
| `CHECKPOINT_PATH` | LangGraph checkpoint database, default `data/checkpoints.db` |
| `EMBEDDING_MODEL` | Sentence Transformers model, default `sentence-transformers/all-MiniLM-L6-v2` |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins |
| `VITE_API_BASE_URL` | Optional frontend API base URL; empty means same origin |

The first embedding run downloads the Sentence Transformers model. This can take several minutes.

## Using the application

### Customer portal

1. Open the customer portal.
2. Create a customer profile, or use an existing one.
3. Create a ticket describing the issue.
4. Ask the assistant about warranty coverage, a ticket status or a replacement.
5. Answers grounded in uploaded policies display source citations with page numbers.
6. If the agent proposes a replacement, the request appears as awaiting manager approval.
7. The ticket remains unchanged until a manager decides.
8. The final outcome appears in the conversation and the ticket status updates after approval.

### Manager console

1. Open the manager console.
2. Enter the value of `MANAGER_API_KEY` to unlock it.
3. Upload a text-based policy PDF. The PDF is chunked, embedded and stored in ChromaDB.
4. Open the pending approval queue.
5. Inspect the proposed tool arguments, agent justification and retrieved evidence.
6. Choose:
   - **Approve**: resume the agent and execute `approve_replacement`.
   - **Edit and approve**: change the ticket ID or justification, then resume with the edited arguments.
   - **Reject**: resume the agent without executing the sensitive tool.
7. Review the audit history for the reviewer, notes, timestamps and final agent response.

### Recommended demo scenario

1. Upload a warranty policy PDF that states the battery warranty rules.
2. Create a customer and a ticket such as "Laptop battery draining rapidly".
3. Ask: "My laptop battery is failing. What does my warranty cover?"
4. Confirm the answer cites the uploaded PDF.
5. Ask: "Check my ticket and request a replacement if the policy allows it."
6. Show that the ticket has not changed while the approval is pending.
7. Approve or reject from the manager console.
8. Refresh the customer portal and show the final ticket status and agent response.

## API overview

Manager endpoints require the `X-Manager-Key` header matching `MANAGER_API_KEY`.

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | API and LLM configuration status |
| GET | `/manager/verify` | Validate the manager key |
| POST | `/customers` | Create a customer |
| GET | `/customers` | List customers |
| GET | `/customers/{id}` | Get one customer |
| PATCH | `/customers/{id}` | Update a customer |
| DELETE | `/customers/{id}` | Delete a customer without tickets |
| POST | `/tickets` | Create a ticket |
| GET | `/tickets` | List tickets, optionally by `customer_id` and `status` |
| GET | `/tickets/{id}` | Get one ticket |
| PATCH | `/tickets/{id}` | Update ticket fields or status |
| DELETE | `/tickets/{id}` | Delete a ticket |
| POST | `/chat` | Send a message to the agent |
| GET | `/chat/{thread_id}/history` | Load conversation state and latest approval |
| POST | `/documents/upload` | Upload and index a PDF (manager only) |
| GET | `/documents` | List indexed documents (manager only) |
| DELETE | `/documents/{id}` | Remove a document and its chunks (manager only) |
| GET | `/approvals` | List approvals, optionally by `status` (manager only) |
| GET | `/approvals/{id}` | Get an approval (manager only) |
| POST | `/approvals/{id}/approve` | Approve and resume (manager only) |
| POST | `/approvals/{id}/edit` | Edit arguments and resume (manager only) |
| POST | `/approvals/{id}/reject` | Reject without executing (manager only) |

## How the approval flow works

1. The chat request invokes the agent with a server-side customer context.
2. The agent checks the ticket and searches the policy documents.
3. The agent calls `approve_replacement(ticket_id, customer_id, justification)`.
4. `HumanInTheLoopMiddleware` interrupts before the tool executes.
5. The backend validates ownership and creates a pending approval record.
6. The ticket status is not changed at this point.
7. A manager approves, edits or rejects the proposal in the UI.
8. FastAPI resumes the same LangGraph thread with a `Command(resume=...)`.
9. Approved or edited actions execute the tool; rejected actions do not.
10. The approval record stores the reviewer, decision, notes, edited arguments and final response.

## Project structure

```text
app/
  main.py              FastAPI application, CORS, static frontend
  config.py            Environment configuration
  db.py                SQLAlchemy engine and session
  models.py            Customer, Ticket, Approval, Document
  schemas.py           Pydantic request and response models
  deps.py              Manager-key authorization
  routers/
    customers.py
    tickets.py
    chat.py
    documents.py
    approvals.py
  services/
    agent.py           Agent tools, prompt, model and checkpointer
    rag.py             PDF ingestion and Chroma retrieval
    approvals.py       Validation and resume logic

frontend/
  src/
    App.tsx
    api.ts
    types.ts
    components/
      CustomerDashboard.tsx
      ManagerDashboard.tsx
      Modal.tsx
      StatusBadge.tsx
      Toasts.tsx
    styles.css

tests/                 Backend API, RAG and approval tests
data/                  Runtime SQLite, Chroma and checkpoints (gitignored)
documents/uploads/     Uploaded policy PDFs (gitignored)
```

## Data storage

| Data | Location |
|---|---|
| Customers, tickets, approvals, documents | `data/intellisupport.db` |
| Uploaded policy PDFs | `documents/uploads/` |
| Embeddings and chunk metadata | `data/chroma_db/` |
| Paused agent threads | `data/checkpoints.db` |
| Agent traces | LangSmith, when enabled |

## Testing and checks

Backend tests:

```powershell
.venv\Scripts\python.exe -m pytest -q
```

Backend lint:

```powershell
.venv\Scripts\python.exe -m ruff check app tests
```

Frontend typecheck and build:

```powershell
cd frontend
npm run build
```

The first RAG test can be slow because the embedding model is loaded and may be downloaded once. Later runs use the local cache.

## Troubleshooting

| Problem | Fix |
|---|---|
| Agent returns `503` and says GENAI variables are required | Set `GENAI_BASE_URL`, `GENAI_API_KEY` and `GENAI_MODEL` in `.env`, then restart the backend |
| Manager console says the key is not accepted | Enter the exact `MANAGER_API_KEY` value from `.env` |
| Browser cannot reach the API | Make sure uvicorn is running on port 8000; the Vite dev server proxies to it |
| CORS error in development | Add your frontend origin to `ALLOWED_ORIGINS` and restart the backend |
| PDF upload returns `422` | Use a text-based PDF; scanned image-only PDFs have no extractable text |
| PDF upload or first RAG search is slow | The embedding model is downloading/loading for the first time |
| Frontend served from FastAPI shows old files | Rebuild with `npm run build`, then restart the backend |
| Database needs a clean reset | Stop the backend and delete the relevant files under `data/` |

## MVP limitations

This is an educational sprint MVP, not a production deployment.

- Customer identity is selected in the UI; there is no end-user authentication.
- Manager access uses a shared API key, not role-based accounts.
- Payments, refunds, inventory, shipping and notifications are out of scope.
- SQLite and local Chroma storage are intended for local demonstration.
- LangSmith tracing is optional and should not receive production personal data.

## References

- [FastAPI](https://fastapi.tiangolo.com/)
- [LangChain](https://python.langchain.com/)
- [LangGraph](https://langchain-ai.github.io/langgraph/)
- [Chroma](https://www.trychroma.com/)
- [Sentence Transformers](https://www.sbert.net/)
- [Vite](https://vite.dev/)

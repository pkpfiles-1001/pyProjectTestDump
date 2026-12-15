# Resolvix / IntelliSupport AI — Study Guide

## 1. Project stack and SME questions

### Project in one sentence

Resolvix is a customer-support app: customers manage tickets and ask questions about uploaded policies; an AI agent retrieves policy evidence and pauses for manager approval before sensitive replacement actions.

### Tech stack and what each part does

- **Frontend — React, TypeScript, Vite, CSS, lucide-react:** React renders the customer and manager screens; TypeScript checks UI code; Vite runs the dev server and builds the frontend.
- **Backend — Python, FastAPI, Uvicorn:** FastAPI exposes the HTTP API; Uvicorn runs it.
- **Validation — Pydantic:** Checks API request and response data, including ticket and approval fields.
- **Application database — SQLite + SQLAlchemy:** Stores customers, tickets, documents, and approval records. SQLAlchemy maps Python models to database operations.
- **LLM — `ChatOpenAI` via an OpenAI-compatible gateway:** Sends chat requests to the configured model using `GENAI_BASE_URL`, `GENAI_API_KEY`, and `GENAI_MODEL`. Chat needs a working provider account and quota.
- **Agent — LangChain `create_agent`:** Lets the model choose from approved backend tools: `get_ticket_status`, `create_ticket`, `close_ticket`, `search_warranty_policy`, and `approve_replacement`.
- **PDF ingestion — PyPDFLoader + recursive text splitter:** Extracts text from PDFs and splits it into page-aware chunks.
- **Policy search — SQLite FTS5 + BM25:** Indexes and ranks text chunks locally. Search does not need an embedding service or model download.
- **Human approval — `HumanInTheLoopMiddleware` + `interrupt_mode="per_call"`:** Pauses the `approve_replacement` tool before it executes. A manager can approve, edit, or reject.
- **Workflow persistence — LangGraph + SQLite checkpointer:** Saves the paused agent conversation so the backend can resume it after a manager decision or restart.
- **Tests and code quality — pytest, HTTPX, Ruff:** Test backend behavior and check Python style.

### Key concepts to explain

- **CRUD:** Create, Read, Update, Delete. The customer and ticket APIs support these operations. The UI calls the API; SQLAlchemy persists changes in SQLite.
- **RAG:** Retrieval-Augmented Generation. The agent searches policy text first, then uses matching evidence to answer. Policy answers can include source and page citations.
- **Embeddings:** Turn text into numeric vectors for meaning-based similarity search. **Not used here.**
- **Vector database:** Stores and searches embeddings. **Not used here; policy chunks are stored in SQLite FTS5.**
- **Reranking:** Reorders an initial set of search results with another model or scoring step. **Not used here.** FTS5’s BM25 ranks keyword matches.
- **BM25:** A text-search ranking method. It scores results based on query-term matches and their frequency, rather than semantic similarity.
- **Agent tools:** Backend functions the model can request. The server validates and executes them; the model does not directly access the database.
- **Ticket closure:** Customers can close open or in-progress tickets in the UI or explicitly ask the agent to close a specified ticket. The agent must not infer closure; tickets with pending replacement approval, approved replacement, or terminal statuses are not eligible.
- **Human-in-the-loop:** A safety check before a sensitive action. A pending approval does not change the ticket; approval or an edited action can execute the replacement tool. Rejection does not execute it.
- **Checkpoint/resume:** LangGraph saves the interrupted conversation state, then resumes the same thread with the manager’s decision.
- **API key:** The manager UI uses a shared demo key. Customers do not have real account authentication in this MVP.

### Questions the SME may ask

**Why did you choose SQLite FTS5 instead of embeddings?**  
It keeps retrieval local and avoids model downloads or a separate vector service. The trade-off is keyword-based search: users should include policy terms in their questions.

**Does this project use embeddings or reranking?**  
No. It uses SQLite FTS5 full-text search ranked with BM25. It does not do semantic vector search or a second reranking step.

**How does the AI answer from the policy?**  
The agent calls the policy-search tool. The tool returns matching chunks and source details; the model uses that retrieved evidence to form its answer.

**What happens when the agent requests a replacement?**  
The middleware interrupts that tool call before execution. The backend records a pending approval, and the manager reviews it. The ticket stays unchanged until the decision is applied.

**What does `interrupt_mode="per_call"` mean here?**  
Each gated tool call pauses for its own manager decision rather than being approved as part of a larger batch.

**How does approval survive a restart?**  
LangGraph saves the agent thread’s checkpoint in SQLite. The approval record stores the pending decision and links to the interrupted call.

**What happens if the manager rejects?**  
The replacement tool does not run, and the ticket does not become replacement-approved.

**Is the app production-ready?**  
No. It is an educational sprint MVP. Customer identity is selected in the UI, and manager access uses a shared key—not individual authenticated accounts.

**What depends on the LLM quota?**  
Live chat generation and agent tool selection need the configured LLM provider. PDF indexing and FTS5 policy search run locally.

**What are the main limitations?**  
Policy search is lexical, so it can miss relevant passages with different wording. Scanned image-only PDFs need OCR, which is not included.

**Short SME summary:** “We built a React and FastAPI support app. LangChain lets an LLM use controlled support tools. Policy answers use local PDF text search with SQLite FTS5 and BM25. A LangGraph checkpoint and LangChain human-approval middleware pause replacement actions until a manager decides.”

Not used: embeddings, vector database, reranker, or LangSmith.

## 2. Backend and AI topics

### Application architecture

- **Client–server architecture:** React UI sends HTTP requests; FastAPI handles them and returns JSON.
- **REST API:** Routes use HTTP methods such as `GET`, `POST`, `PATCH`, and `DELETE`.
- **Separation of concerns:** Routers handle API requests; services handle agent, RAG, and approval logic; models define stored data; schemas validate API data.
- **Dependency injection:** FastAPI provides database sessions and manager-key checks to route handlers.
- **OpenAPI / Swagger:** FastAPI generates API documentation at `/docs`.
- **CORS:** Configured to allow the frontend’s development origin to call the backend.
- **Startup lifecycle:** FastAPI creates required directories and initializes database tables at startup.
- **Health endpoint:** `/health` reports API status, LLM configuration presence, and document count. It does **not** make a live test request to the LLM provider.

### API, validation, and CRUD

- **CRUD:** Create, Read, Update, Delete operations for customers and tickets.
- **Pydantic schemas:** Validate incoming requests and shape outgoing responses.
- **Field validation:** Required fields, string length limits, email format, allowed ticket statuses, and positive IDs.
- **Pydantic ORM serialization:** Response schemas can read values from SQLAlchemy model objects.
- **HTTP status and error handling:** API routes return appropriate success or error responses; duplicate approval decisions are rejected.
- **File upload:** `python-multipart` supports PDF uploads.
- **Configuration:** `pydantic-settings` loads values such as database paths, CORS origins, and LLM settings from environment variables.
- **LLM-unavailable behavior:** Chat needs `GENAI_BASE_URL`, `GENAI_API_KEY`, and `GENAI_MODEL`; without them, it cannot call the model.

### Database and persistence

- **SQLite:** Local database engine. No separate database server is required for the demo.
- **SQLAlchemy ORM:** Maps Python classes to database tables and handles database sessions and queries.
- **Relational models:** Customer, Ticket, Approval, and Document tables.
- **Relationships and foreign keys:** Tickets link to customers; approvals link to tickets and customers.
- **Indexes:** Used on fields such as customer IDs, ticket statuses, and approval statuses to help lookups.
- **JSON columns:** Approval records store proposed arguments, evidence, and edited arguments.
- **UTC timestamps:** Records include creation and decision timestamps.
- **Three separate SQLite stores:**
  - App database: customers, tickets, approvals, and document metadata.
  - Policy index: searchable PDF text chunks.
  - LangGraph checkpoint database: saved agent conversation state.

### Agent and LLM

- **LangChain `create_agent`:** Builds the tool-using support agent.
- **OpenAI-compatible model interface:** `ChatOpenAI` calls the configured gateway; the gateway can expose a non-OpenAI model through that interface.
- **Model settings:** Temperature is `0`; retries are limited; requests have a timeout; Responses API mode is disabled for gateway compatibility.
- **System prompt:** Gives the agent rules for policy lookup, ticket operations, citations, and replacement approvals.
- **Dynamic prompt:** Adds the current customer’s name and ID to the agent context.
- **Runtime context:** `SupportContext` passes trusted customer and database information to tools.
- **Tool calling:** The model requests a named function; backend code validates and executes it.
- **Tools in this project:**
  - `get_ticket_status`
  - `create_ticket`
  - `close_ticket`
  - `search_warranty_policy`
  - `approve_replacement`
- **Server-side ownership checks:** Ticket tools verify that a ticket belongs to the current customer. The model does not get direct database access.
- **Agent memory:** Conversation messages are associated with a customer-prefixed thread ID.

### RAG and document search

- **RAG:** Retrieval-Augmented Generation. The agent retrieves policy passages, then uses them to answer.
- **PDF parsing:** `PyPDFLoader` extracts text and page metadata.
- **Chunking:** `RecursiveCharacterTextSplitter` splits page-aware text into chunks of about 1,000 characters, with 150-character overlap.
- **SQLite FTS5:** SQLite’s full-text search extension indexes policy chunks and their source/page metadata.
- **BM25 ranking:** Ranks matching chunks by text relevance.
- **Query processing:** The project lowercases terms, removes configured stop words and short terms, then searches matching terms with an OR query.
- **Top-k retrieval:** Search returns a limited number of high-ranking chunks.
- **Citations:** Results include source filename, page number, and a text snippet.
- **Grounding rule:** The prompt tells the agent to use retrieved policy evidence, cite it, and avoid claiming eligibility when no evidence is found.
- **Local retrieval:** Indexing and search do not call an external embedding service.

#### Not used

- **Embeddings:** Not used. Text is not converted into vectors.
- **Vector database:** Not used. There is no Chroma or other vector store.
- **Semantic search:** Not used. Search depends on matching words, so different wording can miss relevant passages.
- **Reranking:** Not used. BM25 ranks the search results; no second model reorders them.
- **OCR:** Not included. Scanned image-only PDFs may have no extractable text.
- **External retrieval service:** Not used.

### Human approval and workflow safety

- **Human-in-the-loop:** A manager must review the sensitive replacement action.
- **`HumanInTheLoopMiddleware`:** Gates the `approve_replacement` tool.
- **`interrupt_mode="per_call"`:** Each gated call pauses for its own decision.
- **Three decisions:** Approve, edit, or reject.
- **Pending approval record:** Stores the proposed tool arguments, justification, retrieved evidence, thread ID, and interrupt ID.
- **No premature state change:** Creating a pending approval does not change the ticket.
- **Validation before resume:** The backend checks the customer, ticket ownership, required justification, and whether a replacement was already approved.
- **Reject behavior:** The replacement tool does not execute.
- **Edit behavior:** The manager’s edited arguments are validated before the tool resumes.
- **Duplicate-decision protection:** A decided approval cannot be decided again.
- **Audit trail:** The approval record stores reviewer, decision, note, edited arguments, and resolution message.

### LangGraph checkpointing

- **LangGraph:** Provides the stateful workflow behind the agent.
- **SQLite checkpointer:** Persists the interrupted graph state.
- **Interrupt and resume:** Manager decision resumes the same thread using `Command(resume=...)`.
- **Why it matters:** The app can continue the paused agent workflow instead of starting a new conversation after approval.

### Security and MVP boundaries

- **Manager API key:** Shared key protects manager-only document and approval actions.
- **Customer ownership checks:** Ticket and chat-thread access are scoped to the customer ID.
- **No real customer authentication:** Customer identity is selected in the UI for this MVP.
- **No individual manager accounts or roles:** Manager access uses a shared key.
- **Not production-hardened:** The project is a training/demo MVP, not a fully authenticated production support platform.

### Runtime and testing tools

- **Python 3.11+ and `uv`:** Backend runtime and dependency management.
- **Uvicorn:** ASGI server for FastAPI.
- **Node.js and npm:** Frontend dependency management and build tools; not core backend concepts.
- **pytest and HTTPX:** Backend and API tests.
- **Ruff:** Python linting and formatting checks.
- **LangSmith:** Not configured or used for tracing.

### Concise answer for the SME

“We use FastAPI and Pydantic for validated APIs, SQLAlchemy and SQLite for application data, and LangChain tools for ticket and policy actions. PDF text is split into chunks and searched locally with SQLite FTS5 and BM25; we do not use embeddings, a vector database, or reranking. A LangChain human-approval middleware pauses replacement calls, and LangGraph checkpoints let the manager’s decision resume the same workflow.”

## 3. Website workflow walkthrough

### 1. Start the app

- Start the FastAPI backend and React website.
- The website calls `/health` to show whether the API is available and whether LLM settings are configured.
- The API uses the configured `GENAI_*` values to call the model. Chat requires a working provider account and quota.

**Say:** “The website is the client. FastAPI serves the API, validates requests, and connects to the database and agent.”

### 2. Manager uploads a policy PDF

- Open the manager console and enter the shared manager key.
- Upload a text-based policy PDF.
- The backend extracts text and page metadata, splits text into overlapping chunks, then indexes them in local SQLite FTS5.
- BM25 ranks matching chunks when the agent searches.

**Say:** “Policy search is local and keyword-based. We do not use embeddings, a vector database, or a reranker.”

### 3. Customer creates or views a ticket

- Select a customer and create a ticket, or ask the assistant to create one.
- The backend validates the request with Pydantic and saves the ticket through SQLAlchemy to SQLite.
- A new ticket starts as `open`.
- The customer can view or update their tickets through the ticket API.

**Say:** “This demonstrates CRUD: the API creates, reads, updates, and deletes customer and ticket records.”

### 4. Customer asks a policy or ticket question

- The chat request includes the customer ID, message, and conversation thread.
- LangChain sends the message and customer context to the configured LLM.
- The agent chooses a tool based on the request:
  - Ticket question → `get_ticket_status`
  - New issue to track → `create_ticket`
  - Explicit request to close an open or in-progress ticket → `close_ticket`
  - Policy question → `search_warranty_policy`
- The policy tool searches SQLite FTS5, returns matching passages with source and page details, and the agent uses those passages to answer with citations.
- If no useful policy passage is found, the agent should say it lacks supporting policy evidence.

**Say:** “The LLM chooses from limited tools. The server checks customer and ticket ownership; the model does not query the database directly.”

### 5. Agent requests a replacement

- For replacement eligibility, the agent checks the ticket and searches the policy first.
- If it proposes a replacement, it calls `approve_replacement` with the ticket, customer, and evidence-based justification.
- `HumanInTheLoopMiddleware` intercepts that call before it runs.
- The backend creates a separate pending approval record and saves the paused agent state.
- The ticket remains `open`; a pending approval is **not** the same as an `in_progress` ticket status.

**Say:** “The sensitive action is paused before execution. The pending request is stored separately from the ticket.”

### 6. Manager reviews the request

- The approval appears in the manager’s pending queue.
- The manager reviews the proposed action, justification, and retrieved policy evidence.
- The manager can approve, edit, or reject.
- The backend validates the decision and resumes the same LangGraph thread from its SQLite checkpoint.

### 7. Show the outcome

- **Approve:** The replacement tool runs; the ticket becomes `replacement_approved`.
- **Edit:** The manager’s edited arguments are validated, then the tool runs.
- **Reject:** The tool does not run; the ticket stays unchanged.
- The approval record stores the decision, reviewer, notes, and final response.

**Say:** “LangGraph persists the interrupted workflow. The manager’s decision resumes that same conversation, and the tool changes ticket status only after approval.”

### Suggested demo order

1. Upload a policy PDF as manager.
2. Create or select a customer ticket.
3. Ask a policy question and show its citation.
4. Ask the agent to check the ticket and request a replacement if policy allows.
5. Show the pending approval while ticket status remains `open`.
6. Approve or reject as manager.
7. Return to the customer view and show the final response and ticket status.

Live agent steps need LLM quota. PDF indexing, ticket CRUD, and local policy search do not need an external embedding service.

### Limitations to mention

- This walkthrough covers backend behavior and user flow, not detailed UI design.
- FTS5 is keyword search, so query wording can affect retrieval.
- Scanned image-only PDFs need OCR, which is not included.
- Customer login and individual manager accounts are not implemented; this is a training/demo MVP.

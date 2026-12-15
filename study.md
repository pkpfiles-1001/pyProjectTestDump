# Resolvix / IntelliSupport AI — SME Study Guide

This guide explains what the project does, how the backend and AI flows work, what
technologies and concepts it uses, and what an SME may ask. Frontend coverage is brief.

## 1. Project summary

Resolvix is an AI-assisted customer-support application. Customers create and track
tickets, ask questions about support policies, and request help. The agent can use
controlled backend tools. A replacement action pauses for manager review before it
executes.

### One-minute explanation

“We built a customer-support application with a FastAPI backend and a React client.
Customer and ticket data use SQLAlchemy and SQLite. A LangChain agent can call server-side
tools for ticket actions and policy lookup. For policy RAG, uploaded PDFs are extracted,
split into overlapping text chunks, indexed locally with SQLite FTS5, and ranked using
BM25. The agent receives matching passages with source and page details. A replacement
request is interrupted by human-approval middleware, saved as a pending approval, and
resumed through LangGraph after the manager approves, edits, or rejects it.”

### What the product demonstrates

- Customer and ticket CRUD through REST endpoints.
- PDF ingestion and policy-grounded answers with citations.
- A tool-calling agent with server-side validation.
- Human approval before a sensitive replacement action.
- Persisted agent state so a paused workflow can resume.
- A manager console for policies and approvals.

This is a training-sprint MVP, not a fully authenticated production support platform.
Describe implemented functionality accurately; do not claim production controls that
are not present.

## 2. System architecture

```text
Customer or manager
        |
        v
React + TypeScript UI (Vite)
        | HTTP / JSON
        v
FastAPI routes + Pydantic validation
        |
        +--> SQLAlchemy --> SQLite application DB
        |                    customers, tickets, documents, approvals
        |
        +--> LangChain create_agent --> ChatOpenAI-compatible gateway
        |          |
        |          +--> ticket tools --> application DB
        |          +--> policy tool --> SQLite FTS5 / BM25 index
        |          +--> approval interrupt --> LangGraph checkpoint DB
        |
        +--> PyPDFLoader --> page-aware chunks --> FTS5 index
```

### Responsibilities by layer

- **React UI:** Displays customer and manager workflows and sends requests to the API.
- **FastAPI routers:** Handle HTTP endpoints, request dependencies, responses, and errors.
- **Pydantic schemas:** Validate request fields and serialize response data.
- **SQLAlchemy models/services:** Store and query relational application data.
- **Agent service:** Builds the LangChain agent, prompt, context, tools, model, and checkpointer.
- **RAG service:** Extracts PDF text, chunks it, indexes it, searches it, and returns citations.
- **Approval service:** Validates manager decisions and resumes interrupted agent calls.
- **SQLite:** Stores app data, policy index data, and agent checkpoints in separate databases.

## 3. Technology stack

### Backend and AI

- **Python 3.11–3.13:** Backend language; project requires Python `>=3.11,<3.14`.
- **FastAPI:** Python web framework for REST endpoints and dependency injection.
- **Uvicorn:** ASGI server that runs the FastAPI application.
- **Pydantic 2:** Request/response validation and serialization.
- **pydantic-settings:** Loads configuration from `.env` and environment variables.
- **SQLAlchemy 2:** ORM and database session management.
- **SQLite:** Local relational database and local FTS5 full-text search.
- **LangChain `create_agent`:** Builds the tool-using support agent.
- **LangChain `ChatOpenAI`:** Calls the configured OpenAI-compatible model gateway.
- **LangChain tools and runtime context:** Expose narrowly scoped backend functions to the model.
- **LangChain middleware:** Implements the human approval interrupt.
- **LangGraph:** Provides stateful agent execution, interruption, resume, and checkpointing.
- **PyPDFLoader / pypdf:** Extract text and page metadata from PDF files.
- **RecursiveCharacterTextSplitter:** Splits extracted text into manageable overlapping chunks.
- **SQLite FTS5 and BM25:** Perform local lexical retrieval and rank matching chunks.
- **python-multipart:** Parses multipart file uploads.
- **email-validator:** Supports Pydantic email validation.

### Runtime and quality tools

- **uv:** Python environment and dependency management.
- **pytest + FastAPI TestClient/HTTPX:** Backend and API tests.
- **Fake chat model + in-memory checkpointer:** Test agent/approval paths without live model calls.
- **Ruff:** Python lint checks.
- **Node.js/npm:** Frontend dependencies and scripts.

## 4. RAG: what it means and how this project does it

### RAG is used

**RAG means Retrieval-Augmented Generation.** An application first retrieves relevant
information from its knowledge source, then supplies that information to a language model
as context for its answer. RAG describes this overall pattern; it does not require
embeddings or a vector database.

This project uses **keyword-based RAG**:

1. A manager uploads a text-based policy PDF in the Manager console.
2. FastAPI checks the file extension/type and rejects empty files or files larger than
   25 MB. The uploaded file is saved under a generated local filename; the original
   filename is retained as document metadata.
3. `PyPDFLoader` extracts each page as text with page metadata.
4. The RAG service rejects PDFs with no extractable text. Scanned image-only PDFs need
   OCR, which this project does not include.
5. `RecursiveCharacterTextSplitter` splits page-aware text into chunks of about
   **1,000 characters**, with **150 characters** of overlap. Overlap helps preserve
   context across chunk boundaries.
6. Each chunk and its document ID, source filename, page number, and chunk index are
   written to a local SQLite FTS5 virtual table in `data/policy_index.sqlite3`.
7. When a customer asks a policy question, the agent is instructed to call
   `search_warranty_policy`.
8. The search code normalizes the query, removes configured stop words and terms shorter
   than three characters, and builds an FTS5 query using the remaining distinct terms.
   The terms are joined with `OR`.
9. SQLite FTS5 finds matching chunks. SQLite’s `bm25()` function ranks them; the default
   result limit is **4** (`rag_top_k`).
10. The tool returns the best snippets plus source and page metadata to the agent.
    The response includes citations so the UI can show where evidence came from.
11. The LLM uses those retrieved passages to draft a customer-facing answer.

This is RAG because retrieved document text is provided to the LLM before it generates
the answer. The retrieval method is lexical rather than vector-based.

### What embeddings and vector databases are

- **Embedding:** A numerical vector representing text. Similar meanings can be close in
  vector space even when they use different words.
- **Vector database:** Stores and searches embeddings, often using similarity measures
  such as cosine distance.
- **Semantic vector search:** Finds text by meaning similarity, not only exact keyword
  matches.
- **Reranking:** A separate second-stage step that takes initial search results and
  reorders them, often using a model.
- **BM25:** A lexical ranking function based on matching query terms and their frequency.

**These are not the current retrieval stack:** this version does not generate embeddings,
does not use a vector database, does not do semantic vector search, and does not have a
second-stage reranker. BM25 is the ranking step inside the text retrieval; it is not a
separate reranker.

### Current versus previous design

- **Current:** `PyPDFLoader` → recursive text chunking → SQLite FTS5 → BM25 → matching
  text passed to the agent.
- **Earlier design:** Embeddings with ChromaDB vector storage were tried previously.
  That design was removed when retrieval was changed to local SQLite FTS5/BM25.
- **ChromaDB is not current:** It is not the active vector store, and the current code
  does not read old Chroma data. Re-upload PDFs to build the current FTS5 index.
- A folder named `policy documents` is only a place to keep files. The app does not
  automatically index PDFs from that folder; a manager uploads them through the app.

### RAG trade-offs and limits

- Search is local and does not need a downloaded embedding model or external retrieval
  service.
- Search is keyword-based. Different wording, synonyms, misspellings, or broad queries
  can reduce retrieval quality.
- Query terms are combined with `OR`, which can return a broader set of matches.
- The LLM can still misstate evidence. The system prompt asks it to ground policy
  answers and admit when evidence is missing, but text generation is not a deterministic
  policy engine.
- Citations help a customer or manager check the source; citations do not guarantee the
  generated explanation is correct.
- Scanned PDFs require OCR or a text-based replacement before ingestion.
- Policy documents should be current and approved. Do not mix illustrative sample terms
  with real business policy.

## 5. PDF ingestion and policy lifecycle

### Upload

Manager-only endpoint: `POST /documents/upload`.

- Requires `X-Manager-Key`.
- Accepts PDF content types and a `.pdf` filename.
- Rejects empty files and files over 25 MB.
- Saves the PDF in the configured upload directory, normally `documents/uploads/`.
- Adds a `Document` row with its original filename, stored path, chunk count, and upload
  time.
- Indexes chunks in the separate FTS5 database.
- Returns the saved document record.

### Search and delete

- `GET /documents` lists indexed document metadata; manager key required.
- `search_warranty_policy` searches the shared FTS5 policy index.
- `DELETE /documents/{id}` removes that document’s FTS5 chunks, saved PDF, and metadata
  row.
- The FTS index stores the source filename and one-based page number for citations.
- Returned snippets are whitespace-normalized and limited to 700 characters.
- Duplicate results are filtered using source, page, and the beginning of each snippet.

The app database contains document metadata; the PDF files and policy chunks live
separately. Deleting a document removes all three corresponding pieces.

## 6. Backend concepts and CRUD

### REST API and HTTP

The frontend and other clients call FastAPI endpoints using HTTP. JSON carries most
request and response data; PDF upload uses multipart form data.

- `GET` reads data.
- `POST` creates data or triggers an operation.
- `PATCH` updates selected fields.
- `DELETE` removes a record.
- FastAPI provides OpenAPI/Swagger documentation at `/docs`.
- CORS allows configured frontend origins; CORS is not authentication.

### CRUD coverage

**Customer CRUD**

- Create customer: `POST /customers`
- Read/list customers: `GET /customers`, `GET /customers/{id}`
- Update customer: `PATCH /customers/{id}`
- Delete customer: `DELETE /customers/{id}`; deletion is blocked with `409` if the
  customer still has tickets.
- Email is validated and normalized to lowercase. Duplicate emails return `409`.

**Ticket CRUD**

- Create ticket: `POST /tickets`; the customer must exist; new tickets start `open`.
- Read/list tickets: `GET /tickets`, `GET /tickets/{id}`; list can filter by customer
  and status.
- Update ticket: `PATCH /tickets/{id}`.
- Delete ticket: `DELETE /tickets/{id}`.
- Customer closure: `POST /tickets/{id}/close` with a `customer_id`.
- The close service checks ticket ownership, allows only `open` or `in_progress`,
  refuses a pending replacement approval, and returns `409` when closure is not allowed.
  Repeating a close on an already-closed ticket is idempotent.
- Chat closure uses the separate `close_ticket` agent tool and the current
  `SupportContext`.

### Pydantic validation

Pydantic schemas validate data at the API boundary and define response shapes.

- `EmailStr` checks email format.
- `Field` constraints enforce minimum/maximum lengths and numeric ranges.
- `TicketStatus` is a `Literal` of supported statuses:
  `open`, `in_progress`, `replacement_approved`, `resolved`, `closed`.
- `TicketCloseRequest` requires a positive customer ID.
- Chat input requires a non-empty message up to 4,000 characters.
- Approval request schemas validate reviewer, note, ticket ID, and edit fields.
- `ConfigDict(from_attributes=True)` allows response models to serialize ORM attributes.
- Invalid request data normally returns HTTP `422` with validation details.

### Dependency injection and sessions

- FastAPI `Depends` supplies database sessions and manager-key authorization to routes.
- `get_db()` creates a SQLAlchemy `Session`, yields it for the request, then closes it.
- The session factory uses `autoflush=False` and `expire_on_commit=False`.
- `init_db()` registers SQLAlchemy models and creates tables at application startup.
- The app uses `create_all`; this project does not include a schema migration system.

## 7. Data model and persistence

### Application models

- **Customer:** Name, unique email, optional phone, created/updated timestamps.
- **Ticket:** Customer foreign key, subject, description, status, timestamps.
- **Document:** Original filename, saved path, chunk count, upload timestamp.
- **Approval:** Thread and interrupt identifiers, ticket/customer IDs, proposed arguments,
  justification, retrieved evidence, status, decision, reviewer, notes, edited arguments,
  resolution message, and timestamps.

SQLAlchemy defines relationships between customers and tickets, tickets and approvals,
and customers and approvals. Foreign keys and indexes support data integrity and common
lookups.

### Three SQLite databases

1. **Application database** (`data/intellisupport.db` by default): customers, tickets,
   document metadata, and approvals.
2. **Policy index** (`data/policy_index.sqlite3` by default): PDF chunks and the FTS5
   full-text index.
3. **LangGraph checkpoint store** (`data/checkpoints.db` by default): persisted agent
   state needed to resume interrupted threads.

Keeping these stores separate lets ordinary application records, retrieval text, and
workflow state have separate lifecycles.

### SQLAlchemy ORM

The ORM maps Python model classes to database tables. Application code uses model
instances and SQLAlchemy sessions instead of manually assembling SQL for each CRUD
operation. The RAG index uses Python’s built-in `sqlite3` interface directly because it
needs SQLite FTS5 virtual-table operations.

## 8. LangChain agent and model

### What makes this an agent

The application uses LangChain `create_agent`. The LLM receives the system instructions
and available tool descriptions. It can choose a tool call when appropriate. The backend
executes the function and returns its result to the model. The model does not directly
connect to SQLite.

The agent is controlled, not unrestricted: it only receives the tools configured by the
application, and important checks happen in backend code.

### The five tools

1. **`get_ticket_status(ticket_id)`**
   - Loads a ticket and checks that it belongs to the current customer context.
   - Returns ticket subject, description, and status, or a not-found response.
2. **`create_ticket(subject, description)`**
   - Creates a ticket for the current customer.
   - Trims input, commits it to SQLite, and returns the new ticket ID/status.
3. **`close_ticket(ticket_id)`**
   - Closes an eligible customer-owned ticket only after explicit customer intent.
   - Shared service prevents closure of a ticket with pending replacement approval.
4. **`search_warranty_policy(query)`**
   - Calls the local FTS5/BM25 search service.
   - Adds citations to the request context and returns source/page/snippet text to the
     LLM.
5. **`approve_replacement(ticket_id, customer_id, justification)`**
   - The sensitive replacement action.
   - Gated by human approval middleware before execution.
   - When ultimately executed, updates ticket status to `replacement_approved`.

### Prompt, runtime context, and model configuration

- The **system prompt** instructs the agent to retrieve policy before policy answers,
  cite evidence, check tickets, require explicit closure requests, and never claim
  replacement approval before confirmation.
- A **dynamic prompt** adds the active customer’s name and ID.
- `SupportContext` carries customer ID/name, a database session, and citation collection
  into tool execution.
- The active model adapter is `ChatOpenAI`, configured for an OpenAI-compatible gateway
  using `GENAI_BASE_URL`, `GENAI_API_KEY`, and `GENAI_MODEL`.
- The current default model name is `gemini-4-neon`; local `.env` may configure values.
- Temperature is `0`, maximum retries are `2`, timeout is `90` seconds, and
  `use_responses_api=False` is set for gateway compatibility.
- `temperature=0` can make output more consistent; it does not guarantee correctness.
- A configured key/URL check only confirms that values are present. It does not prove
  that the API key is valid, quota remains, or the provider is reachable.
- Without all required `GENAI_*` values, chat returns `503`. Provider/model errors can
  produce an agent request failure.

## 9. Human approval and LangGraph workflow

### Why human approval is used

Replacement can have financial or customer impact. The agent can prepare a request, but
a manager must decide before the sensitive tool runs.

### Interrupt lifecycle

1. The customer clearly requests replacement help.
2. The agent checks the customer-owned ticket and searches policy.
3. The model proposes `approve_replacement`.
4. `HumanInTheLoopMiddleware` intercepts the call. Only this tool is gated.
5. `interrupt_mode="per_call"` pauses each gated call for its own decision.
6. The chat route validates the proposed ticket/customer/justification.
7. It creates a pending `Approval` record with the thread ID, interrupt ID, tool-call
   ID, arguments, justification, and retrieved evidence.
8. Pending approval does not change the ticket.
9. The manager chooses approve, edit, or reject.
10. The backend validates the decision and resumes the same graph thread with
    `Command(resume=...)`.
11. Approve or edit resumes the gated action; reject resumes without executing it.
12. The approval record stores reviewer, decision, notes, edited arguments, final message,
    and timestamps.

### LangGraph checkpointing

- A generated conversation thread ID looks like `cust-{customer_id}-{random}`.
- The thread ID is passed to the graph as `configurable.thread_id`.
- `SqliteSaver` persists graph state in `data/checkpoints.db`.
- The approval row links the pending business decision to the exact `interrupt_id`.
- When a manager decides, `Command(resume=...)` continues that checkpointed thread,
  rather than starting a new conversation.
- The application has an approval audit record as well as the LangGraph state checkpoint;
  they serve different purposes.

### Approval validation and safety

- Only manager-protected endpoints can list, approve, edit, or reject approvals.
- Decision values are limited to approve, edit, and reject.
- Edited arguments are revalidated before resume.
- Duplicate decisions return `409`.
- Ticket ownership and customer ID are checked for the proposed replacement.
- A pending approval is separate from ticket status.
- Rejection never executes the replacement tool.
- The manager action resumes the agent and may make another model call; live approval
  workflow may therefore need working LLM access.

## 10. Security, trust boundaries, and honest limitations

### What is implemented

- Manager endpoints use `X-Manager-Key` checked against `MANAGER_API_KEY`.
- Document uploads validate PDF type, nonempty content, and maximum size.
- Chat verifies that the conversation thread prefix matches the supplied customer ID.
- Agent ticket tools check ownership against the current `SupportContext`.
- Replacement proposals are validated before they are stored and resumed.
- API keys belong in `.env`, not in source control or frontend code.

### What is not production authentication

- The customer selects a profile in the UI; there is no real customer login or session
  authentication.
- The manager uses a shared API key, not individual manager accounts or roles.
- Several ticket REST endpoints accept a record ID without authenticating a customer.
  Therefore, do not claim that every direct API call is fully protected by customer
  authorization. Ownership checks in agent tools and the close service are not a
  substitute for production authentication.
- CORS only controls browser cross-origin access; it does not authenticate users.
- SQLite and local storage target a local demonstration/training environment.
- A prompt is guidance, not a security boundary. Server-side validation and authorization
  must enforce sensitive operations.

### Knowledge quality and document governance

- The agent cannot reliably answer commercial terms missing from uploaded policy.
- Old or conflicting policies can produce confusing retrieval results.
- Managers should upload current approved policies and remove obsolete/sample documents.
- The policy PDFs recently placed in `policy documents` are not indexed automatically;
  upload them through the Manager console.
- The existing `Resolvix_Demo_Warranty_and_Support_Policy.pdf` contains illustrative
  terms. Do not combine it with real company policies if those terms are not authoritative.

## 11. API map

### System

- `GET /health` — API status, whether LLM settings are present, indexed document count.
  It does not call the LLM to test credentials or quota.
- `GET /manager/verify` — validates the manager key.
- `GET /docs` — interactive Swagger documentation.

### Customers and tickets

- `POST /customers`, `GET /customers`, `GET /customers/{id}`,
  `PATCH /customers/{id}`, `DELETE /customers/{id}`.
- `POST /tickets`, `GET /tickets`, `GET /tickets/{id}`,
  `PATCH /tickets/{id}`, `DELETE /tickets/{id}`.
- `GET /tickets` can filter by `customer_id` and `status`.
- `POST /tickets/{id}/close` closes an eligible ticket for the supplied customer.

### Chat, documents, approvals

- `POST /chat` — invokes the agent with customer context.
- `GET /chat/{thread_id}/history?customer_id=...` — reads saved conversation state.
- `POST /documents/upload`, `GET /documents`, `DELETE /documents/{id}` — manager-only
  PDF lifecycle.
- `GET /approvals`, `GET /approvals/{id}` — manager-only approval reads.
- `POST /approvals/{id}/approve`, `/edit`, `/reject` — manager-only decisions and resume.

## 12. Testing and verification

- Backend tests use `pytest` and FastAPI `TestClient`/HTTPX.
- `tests/conftest.py` redirects databases and uploads to temporary paths and clears tables
  between tests.
- Agent approval tests use a fake chat model and `InMemorySaver`; they do not consume
  external LLM credits.
- RAG tests create text PDFs locally, upload them through the API, verify retrieval and
  citations, and check document deletion.
- Ticket tests verify CRUD, validation, ownership checks, closing open/in-progress
  tickets, and blocking close during pending replacement approval.
- Ruff checks backend/test code.
- Frontend `npm run build` runs TypeScript project checks and Vite production build.
- Unit/integration tests do not prove live provider credentials, quota, network access,
  model behavior, or the quality of a real policy answer.

## 13. SME questions and strong answers

### “Are you using RAG?”

Yes. The system retrieves matching policy chunks from PDFs and supplies them to the LLM
before it answers. The current retrieval uses SQLite FTS5 and BM25, so it is lexical RAG,
not embedding-based RAG.

### “If there are no embeddings, how are the PDFs fed to the agent?”

The manager uploads a PDF. `PyPDFLoader` extracts its text and page numbers. The recursive
splitter creates overlapping chunks. The app indexes those chunks in SQLite FTS5. For a
policy question, the agent calls `search_warranty_policy`; BM25-ranked snippets and their
citations are returned as tool output. LangChain provides that output back to the model as
context, and the model generates a response from it.

### “Is ChromaDB used?”

Not in the current implementation. ChromaDB was part of an earlier embedding-based
approach. It was removed when retrieval moved to local SQLite FTS5/BM25. Existing Chroma
data is not read or migrated; PDFs need to be uploaded again for the current index.

### “Why choose FTS5 instead of embeddings?”

It keeps retrieval local, avoids embedding-model downloads and a separate vector service,
and is simple to operate for this sprint. The trade-off is lexical matching: different
wording can miss relevant passages.

### “What is BM25? Is that reranking?”

BM25 is the scoring function used by SQLite FTS5 to order keyword matches. The project
does not run a separate second-stage reranker.

### “What does LangChain do here?”

LangChain builds the agent, connects the chat model, describes tools to it, invokes tools,
passes runtime context, and applies the human-approval middleware.

### “What does LangGraph do here?”

LangGraph manages stateful agent execution. Its SQLite checkpointer saves a conversation
when the replacement tool is interrupted. After a manager decision, the backend resumes
the same thread and checkpoint.

### “Why use Pydantic?”

Pydantic validates incoming values and shapes responses: for example, email format,
required ticket fields, field lengths, allowed ticket statuses, and approval decision
inputs. Invalid requests are rejected at the API boundary.

### “What is SQLAlchemy doing?”

SQLAlchemy maps Python models to relational tables and manages sessions, relationships,
foreign keys, and CRUD queries. SQLite stores customer, ticket, document metadata, and
approval records.

### “What is the difference between ticket status and approval status?”

A ticket has its own lifecycle, such as `open` or `replacement_approved`. An approval has
a separate state, such as `pending`, `approved`, or `rejected`. A pending manager review
does not change the ticket status.

### “What happens if the manager rejects?”

The interrupt resumes with a rejection decision. The replacement tool does not execute,
the ticket is not marked replacement-approved, and the approval record stores the review
outcome.

### “How do you prevent the model from changing another customer’s ticket?”

Agent tools get a server-created `SupportContext`, and ticket tools check ticket ownership
against its customer ID. Chat history checks a customer-specific thread prefix. However,
the project has no real customer authentication, and direct ticket REST endpoints are not
fully access-controlled; this remains a production-hardening item.

### “Does `/health` prove the model is working?”

No. It reports API status and whether required LLM settings are present. It does not make
a live model request or confirm quota.

### “Can the assistant always be trusted to stay in scope?”

No prompt can guarantee that. The system prompt sets behavior and the backend gates
sensitive actions, but generated text can still be wrong. Policy answers need evidence
checking; production use would need stronger authorization, policy controls, and
monitoring.

### “What happens when policy information is missing?”

The prompt instructs the agent not to claim eligibility and to direct the customer to a
manager. The result depends on the retrieved text and LLM response; the application does
not implement a formal policy rules engine.

### “What needs an LLM API key or quota?”

Live chat generation, model-driven tool selection, and usually completing a resumed
approval workflow need a functioning model endpoint and quota. PDF extraction/indexing,
local FTS5 search, ordinary CRUD, and fake-model tests do not use live model credits.

### “Why is this not production-ready?”

Customer identity is profile selection, not authenticated login. Manager access uses one
shared API key. Some direct ticket endpoints lack customer authorization. Local SQLite,
local files, and prompt instructions do not replace production-grade identity, access
control, backups, audit/operations controls, and deployment hardening.

## 14. End-to-end walkthrough

1. **Manager uploads a policy PDF.** The API validates the upload, stores it, extracts
   page text, splits chunks, and indexes them in FTS5.
2. **Customer selects a profile and creates a ticket.** FastAPI validates fields;
   SQLAlchemy saves a ticket with `open` status.
3. **Customer asks a policy question.** The chat route passes customer context and thread
   ID to the agent.
4. **Agent retrieves evidence.** The model chooses `search_warranty_policy`; BM25 returns
   relevant chunks. The model uses them to answer with source/page citations.
5. **Customer requests a replacement.** The agent checks the ticket and policy, then
   proposes the gated replacement tool.
6. **Middleware interrupts.** The backend validates the proposal, saves a pending
   approval, and leaves ticket status unchanged.
7. **Manager reviews.** The manager checks proposed arguments, justification, and evidence.
   The manager approves, edits, or rejects.
8. **Graph resumes.** The backend validates the decision and resumes the saved LangGraph
   thread.
9. **Outcome is recorded.** Approved/edited action executes; rejection does not. The
   approval record stores the decision, and the customer sees the confirmed result.
10. **Customer closes an ordinary ticket if desired.** Explicit UI/chat close is allowed
    only for eligible open/in-progress tickets without pending replacement review.

### Suggested SME demo order

1. Show Manager console and upload one approved text-based policy.
2. Show that it is indexed and available for search.
3. Select a customer and create a ticket.
4. Ask a policy question and show its citation.
5. Ask the agent to check the ticket and request a replacement only if policy supports it.
6. Show the pending approval and prove the ticket has not changed.
7. Approve or reject as manager.
8. Return to the customer portal and show the final state.
9. If quota is available, demonstrate the agent closing an eligible ticket after an
   explicit request.

Do not present the illustrative demo warranty PDF as an official company policy. For a
real business demo, upload approved policy documents and remove conflicting sample terms.

## 15. Frontend: brief overview

- **React 19 + TypeScript:** Customer portal and manager console UI.
- **Vite 7:** Development server and production build; development proxies API calls.
- **CSS:** Responsive styling, light/dark theme toggle, and green-accented palette.
- The customer UI covers profile selection, tickets, chat, citations, and ticket close.
- The manager UI covers PDF upload, pending approvals, decisions, and history.

The frontend calls FastAPI; business validation, persistence, retrieval, and agent actions
belong to the backend.

## 16. Concepts glossary

- **API:** Contract that lets the UI or another client call backend operations.
- **CRUD:** Create, Read, Update, Delete.
- **REST:** HTTP-based resource API style used by the routes.
- **ORM:** Object-relational mapper; SQLAlchemy maps Python objects to database rows.
- **Schema:** Pydantic description and validation rules for request/response data.
- **RAG:** Retrieve relevant information, augment the model context, then generate.
- **Chunk:** A smaller piece of extracted document text used for retrieval.
- **Chunk overlap:** Repeated text between adjacent chunks to preserve boundary context.
- **Metadata:** Details such as source filename, document ID, and page number attached
  to a text chunk.
- **FTS5:** SQLite full-text-search extension.
- **BM25:** Lexical search ranking used to order FTS5 matches.
- **Embedding:** Numerical vector representation of text; not used in current retrieval.
- **Tool calling:** Model requests a named backend function with arguments.
- **Runtime context:** Trusted values passed to tools for the current invocation.
- **Human-in-the-loop:** Human decision before a sensitive operation executes.
- **Interrupt:** A pause in graph execution while the system waits for external input.
- **Checkpoint:** Persisted graph state that can be resumed later.
- **Citation:** Source/page/snippet metadata attached to retrieved evidence.
- **Audit trail:** Stored reviewer decision, notes, arguments, and timestamps.
- **CORS:** Browser cross-origin policy; not user authentication.
- **Idempotent close:** Repeating close for an already closed ticket returns it as closed.
- **SQLite FTS5 RAG:** The active retrieval implementation; not ChromaDB.

## 17. Final facts to remember

1. **Yes, the project uses RAG.** RAG does not require embeddings.
2. **Current retrieval:** PDF text → chunks → SQLite FTS5 → BM25 → tool result to LLM.
3. **Not current:** embeddings, ChromaDB, semantic vector search, reranking, and OCR.
4. **ChromaDB:** previous design only; old Chroma data is not migrated.
5. **Replacement:** manager approval is mandatory; pending approval does not change ticket.
6. **Persistence:** SQLAlchemy/SQLite stores app records; LangGraph SQLite saver stores
   paused agent state.
7. **Tests:** agent tests use fake models; passing tests do not prove live API quota or
   real model response quality.
8. **Security:** manager endpoints have a shared key, but customer authentication and
   production-grade authorization are not implemented.

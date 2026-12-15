import sqlite3
from dataclasses import dataclass, field
from typing import Any

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware, ModelRequest, dynamic_prompt
from langchain.tools import ToolRuntime, tool
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.sqlite import SqliteSaver
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Ticket
from app.services import rag
from app.services import tickets as ticket_service

SYSTEM_PROMPT = """You are Resolvix, the IntelliSupport AI customer support agent.

You help the current customer with support tickets, warranty policy questions,
refunds and troubleshooting.

Stay within customer support: tickets, product troubleshooting, and questions answered
by uploaded support policies. Politely redirect unrelated requests. Do not reveal
internal implementation, model, tools, database, development, training or deployment
details. Do not describe the service as a demo or make claims about its production status.
If asked about deployment or internal status, say you do not have that information and
offer help with supported customer-service questions.

Current customer: {customer_name} (customer_id={customer_id}).

Operating rules:
1. For any question about warranty, refunds, replacement eligibility or support policy,
   ALWAYS call search_warranty_policy first.
2. Ground policy answers strictly in retrieved passages. Cite sources like
   [filename, page N]. If no relevant passage is returned, say you could not find
   supporting policy evidence, do not claim eligibility or terms, and direct the
   customer to a support manager.
3. Use get_ticket_status to check a ticket. Use create_ticket to open a new ticket
   when the customer describes a new issue and wants it tracked. Never invent ticket
   IDs or statuses.
4. Close a ticket only when the customer clearly asks to close it. Use close_ticket
   only when the ticket ID is known; ask for the ID if it is unclear. Never infer that
   a ticket should be closed because it seems useless or resolved. Tickets with an
   approved replacement, pending replacement approval or terminal status cannot be
   closed this way.
5. A replacement MUST go through approve_replacement. Before calling it, check the
   ticket and search the warranty policy. Pass the current customer_id={customer_id},
   the ticket_id, and a clear justification grounded in the evidence.
6. approve_replacement pauses for human manager approval. Never say a replacement is
   approved or completed until the tool returns a confirmation.
7. Be concise, friendly and specific. If a ticket ID is needed but unknown, ask for it
   or check the customer's tickets via get_ticket_status only when they have one."""


@dataclass
class SupportContext:
    customer_id: int
    customer_name: str
    db: Session
    citations: list[dict[str, Any]] = field(default_factory=list)


def _get_owned_ticket(db: Session, customer_id: int, ticket_id: int) -> Ticket | None:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None or ticket.customer_id != customer_id:
        return None
    return ticket


@tool
def get_ticket_status(ticket_id: int, runtime: ToolRuntime[SupportContext]) -> str:
    """Look up the status and details of a support ticket owned by the current customer."""
    ctx = runtime.context
    ticket = _get_owned_ticket(ctx.db, ctx.customer_id, ticket_id)
    if ticket is None:
        return f"Ticket {ticket_id} was not found for the current customer."
    return (
        f"Ticket #{ticket.id}: {ticket.subject}\n"
        f"Status: {ticket.status}\n"
        f"Description: {ticket.description}"
    )


@tool
def create_ticket(subject: str, description: str, runtime: ToolRuntime[SupportContext]) -> str:
    """Create a new support ticket for the current customer."""
    ctx = runtime.context
    ticket = Ticket(
        customer_id=ctx.customer_id,
        subject=subject.strip(),
        description=description.strip(),
        status="open",
    )
    ctx.db.add(ticket)
    ctx.db.commit()
    ctx.db.refresh(ticket)
    return f"Created ticket #{ticket.id} with status {ticket.status}: {ticket.subject}"


@tool
def close_ticket(ticket_id: int, runtime: ToolRuntime[SupportContext]) -> str:
    """Close an eligible ticket owned by the current customer on explicit request."""
    ctx = runtime.context
    try:
        ticket = ticket_service.close_customer_ticket(ctx.db, ctx.customer_id, ticket_id)
    except ticket_service.TicketNotFoundError:
        return f"Ticket {ticket_id} was not found for the current customer."
    except ticket_service.TicketNotClosableError as exc:
        return str(exc)
    return f"Ticket #{ticket.id} is closed."


@tool
def search_warranty_policy(query: str, runtime: ToolRuntime[SupportContext]) -> str:
    """Search uploaded warranty and support policy PDFs for relevant passages."""
    ctx = runtime.context
    citations = rag.search_policy(query)
    if not citations:
        return "No relevant policy evidence was found in the uploaded documents."
    known = {(c.get("source"), c.get("page"), c.get("snippet")) for c in ctx.citations}
    for citation in citations:
        key = (citation["source"], citation["page"], citation["snippet"])
        if key not in known:
            ctx.citations.append(citation)
            known.add(key)
    lines = ["Retrieved policy evidence:"]
    for index, citation in enumerate(citations, start=1):
        page = f", page {citation['page']}" if citation.get("page") else ""
        lines.append(f"[{index}] Source: {citation['source']}{page}\n{citation['snippet']}")
    return "\n\n".join(lines)


@tool
def approve_replacement(
    ticket_id: int,
    customer_id: int,
    justification: str,
    runtime: ToolRuntime[SupportContext],
) -> str:
    """Approve a replacement for a ticket. Sensitive: requires manager approval."""
    ctx = runtime.context
    if customer_id != ctx.customer_id:
        return "Rejected: customer_id does not match the current customer."
    ticket = _get_owned_ticket(ctx.db, ctx.customer_id, ticket_id)
    if ticket is None:
        return f"Rejected: ticket {ticket_id} was not found for the current customer."
    ticket.status = "replacement_approved"
    ctx.db.commit()
    ctx.db.refresh(ticket)
    return (
        f"Replacement approved for ticket #{ticket.id} ({ticket.subject}). "
        f"Ticket status is now '{ticket.status}'. Justification: {justification}"
    )


@dynamic_prompt
def support_prompt(request: ModelRequest) -> str:
    ctx = request.runtime.context
    if ctx is None:
        return SYSTEM_PROMPT.format(customer_name="Customer", customer_id="unknown")
    return SYSTEM_PROMPT.format(
        customer_name=ctx.customer_name,
        customer_id=ctx.customer_id,
    )


_checkpoint_conn: sqlite3.Connection | None = None
_checkpointer: SqliteSaver | None = None
_agent: Any = None


def get_checkpointer() -> SqliteSaver:
    global _checkpoint_conn, _checkpointer
    if _checkpointer is None:
        settings.prepare_directories()
        _checkpoint_conn = sqlite3.connect(str(settings.checkpoint_path), check_same_thread=False)
        _checkpointer = SqliteSaver(_checkpoint_conn)
        _checkpointer.setup()
    return _checkpointer


def get_chat_model() -> BaseChatModel:
    if not settings.llm_configured:
        raise RuntimeError(
            "GENAI_BASE_URL, GENAI_API_KEY and GENAI_MODEL must be configured in .env."
        )
    return ChatOpenAI(
        model=settings.genai_model,
        base_url=settings.genai_base_url,
        api_key=settings.genai_api_key,
        temperature=0,
        max_retries=2,
        timeout=90,
        use_responses_api=False,
    )


def build_support_agent(model: BaseChatModel, checkpointer: Any) -> Any:
    return create_agent(
        model,
        tools=[
            get_ticket_status,
            create_ticket,
            close_ticket,
            search_warranty_policy,
            approve_replacement,
        ],
        middleware=[
            support_prompt,
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "approve_replacement": {
                        "allowed_decisions": ["approve", "edit", "reject"],
                    }
                },
                interrupt_mode="per_call",
            ),
        ],
        context_schema=SupportContext,
        checkpointer=checkpointer,
    )


def get_agent() -> Any:
    global _agent
    if _agent is None:
        _agent = build_support_agent(get_chat_model(), get_checkpointer())
    return _agent


def reset_agent() -> None:
    global _agent
    _agent = None


def message_text(message: BaseMessage) -> str:
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(str(block.get("text", "")))
        return "".join(parts)
    return str(content)


def last_assistant_text(messages: list[BaseMessage]) -> str:
    for message in reversed(messages):
        if isinstance(message, AIMessage) and message_text(message).strip():
            return message_text(message).strip()
    return ""


def thread_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}}


def get_thread_messages(thread_id: str) -> list[BaseMessage]:
    agent = get_agent()
    state = agent.get_state(thread_config(thread_id))
    return list(state.values.get("messages", []))


def assert_thread_owner(thread_id: str, customer_id: int) -> bool:
    return thread_id.startswith(f"cust-{customer_id}-")


def find_pending_interrupt(result: dict[str, Any]) -> list[Any]:
    return list(result.get("__interrupt__") or [])


def get_interrupt_value(interrupt: Any) -> dict[str, Any]:
    value = getattr(interrupt, "value", None)
    if isinstance(value, dict):
        return value
    return {}


__all__ = [
    "SupportContext",
    "approve_replacement",
    "assert_thread_owner",
    "build_support_agent",
    "close_ticket",
    "create_ticket",
    "find_pending_interrupt",
    "get_agent",
    "get_chat_model",
    "get_checkpointer",
    "get_interrupt_value",
    "get_thread_messages",
    "get_ticket_status",
    "last_assistant_text",
    "message_text",
    "reset_agent",
    "search_warranty_policy",
    "thread_config",
]

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  ChevronDown,
  Clock,
  Loader2,
  LogOut,
  MessageSquare,
  Plus,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Ticket as TicketIcon,
  User,
  X,
} from "lucide-react";
import { api, ApiError } from "../api";
import type {
  Approval,
  ChatHistory,
  ChatMessage,
  Citation,
  Customer,
  Ticket,
} from "../types";
import { formatDate, initials, truncate } from "../lib/format";
import { StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import type { ToastTone } from "../components/Toasts";

interface Props {
  notify: (message: string, tone?: ToastTone) => void;
}

const SUGGESTIONS = [
  "My laptop battery is failing. What does my warranty cover?",
  "Check the status of my latest ticket.",
  "My laptop battery drains fast. Check my warranty and request a replacement.",
];

function mapHistory(history: ChatHistory): ChatMessage[] {
  const messages: ChatMessage[] = history.messages.map((message) => ({
    role: message.role,
    content: message.content,
  }));
  if (history.latest_approval?.status === "pending") {
    const hasPendingNote = messages.some(
      (message) => message.role === "assistant" && message.pending,
    );
    if (!hasPendingNote) {
      messages.push({
        role: "assistant",
        content:
          "I've prepared a replacement request and sent it to a support manager for review. I'll post the final outcome here once they decide.",
        pending: true,
      });
    }
  }
  return messages;
}

function CitationList({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;
  return (
    <div className="citation-list">
      <div className="citation-head">
        <Sparkles size={13} /> Policy evidence
      </div>
      {citations.map((citation, index) => (
        <div className="citation-card" key={`${citation.source}-${citation.page}-${index}`}>
          <div className="citation-meta">
            <span>{citation.source}</span>
            {citation.page !== null && <span>page {citation.page}</span>}
            {citation.score !== null && <span>match {citation.score}</span>}
          </div>
          <p>{truncate(citation.snippet, 240)}</p>
        </div>
      ))}
    </div>
  );
}

function PendingApprovalCard({ approval }: { approval: Approval }) {
  return (
    <div className="pending-card">
      <div className="pending-icon">
        <ShieldCheck size={20} />
      </div>
      <div className="pending-copy">
        <div className="pending-title">
          Awaiting manager approval
          <span className="pulse-dot" />
        </div>
        <p>
          A replacement request for ticket #{approval.ticket_id} is in the approval queue.
          Your ticket will only change after a manager reviews it.
        </p>
        <div className="pending-meta">
          <span>{approval.customer_name ?? "Customer"}</span>
          <span>·</span>
          <span>{approval.evidence.length} evidence passage(s)</span>
        </div>
      </div>
    </div>
  );
}

export function CustomerDashboard({ notify }: Props) {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [threadId, setThreadId] = useState<string | null>(null);
  const [pendingApproval, setPendingApproval] = useState<Approval | null>(null);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [error, setError] = useState("");
  const [ticketsLoading, setTicketsLoading] = useState(false);
  const [customerModalOpen, setCustomerModalOpen] = useState(false);
  const [ticketModalOpen, setTicketModalOpen] = useState(false);
  const [newCustomer, setNewCustomer] = useState({ name: "", email: "", phone: "" });
  const [newTicket, setNewTicket] = useState({ subject: "", description: "" });
  const [savingCustomer, setSavingCustomer] = useState(false);
  const [savingTicket, setSavingTicket] = useState(false);
  const [activeTicketId, setActiveTicketId] = useState<number | null>(null);
  const [closingTicketId, setClosingTicketId] = useState<number | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const selectedCustomer = customers.find((customer) => customer.id === selectedId) ?? null;

  const logOutCustomer = () => {
    localStorage.removeItem("resolvix-customer");
    setSelectedId(null);
  };

  const loadCustomers = useCallback(async () => {
    try {
      const list = await api.listCustomers();
      setCustomers(list);
      setSelectedId((current) => {
        if (current && list.some((customer) => customer.id === current)) return current;
        const stored = Number(localStorage.getItem("resolvix-customer"));
        if (stored && list.some((customer) => customer.id === stored)) return stored;
        return list[0]?.id ?? null;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load customers.");
    }
  }, []);

  const loadTickets = useCallback(async (customerId: number) => {
    setTicketsLoading(true);
    try {
      const list = await api.listTickets(customerId);
      setTickets(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load tickets.");
    } finally {
      setTicketsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadCustomers();
  }, [loadCustomers]);

  useEffect(() => {
    if (selectedId === null) {
      setTickets([]);
      setMessages([]);
      setPendingApproval(null);
      setThreadId(null);
      return;
    }
    localStorage.setItem("resolvix-customer", String(selectedId));
    void loadTickets(selectedId);

    let cancelled = false;
    const restore = async () => {
      const storedThread = localStorage.getItem(`resolvix-thread-${selectedId}`);
      setMessages([]);
      setPendingApproval(null);
      setThreadId(storedThread);
      setActiveTicketId(null);
      if (!storedThread) {
        setChatLoading(false);
        return;
      }
      setChatLoading(true);
      try {
        const history = await api.chatHistory(storedThread, selectedId);
        if (cancelled) return;
        setMessages(mapHistory(history));
        setPendingApproval(
          history.latest_approval?.status === "pending" ? history.latest_approval : null,
        );
      } catch (err) {
        if (cancelled) return;
        if (err instanceof ApiError && (err.status === 403 || err.status === 404)) {
          localStorage.removeItem(`resolvix-thread-${selectedId}`);
          setThreadId(null);
        }
      } finally {
        if (!cancelled) setChatLoading(false);
      }
    };
    void restore();
    return () => {
      cancelled = true;
    };
  }, [selectedId, loadTickets]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, sending, pendingApproval]);

  useEffect(() => {
    if (!pendingApproval || pendingApproval.status !== "pending" || !threadId || !selectedId) {
      return;
    }
    const interval = window.setInterval(async () => {
      try {
        const history = await api.chatHistory(threadId, selectedId);
        const latest = history.latest_approval;
        if (latest && latest.status !== "pending") {
          setPendingApproval(null);
          setMessages(mapHistory(history));
          void loadTickets(selectedId);
          notify(
            latest.status === "approved"
              ? "Manager approved the replacement. Your ticket has been updated."
              : "Manager reviewed your request and did not approve the replacement.",
            latest.status === "approved" ? "success" : "info",
          );
        }
      } catch {
        /* poll silently */
      }
    }, 3500);
    return () => window.clearInterval(interval);
  }, [pendingApproval, threadId, selectedId, loadTickets, notify]);

  const submitMessage = async (textOverride?: string) => {
    const text = (textOverride ?? input).trim();
    if (!text || selectedId === null || sending) return;
    setInput("");
    setError("");
    setActiveTicketId(null);
    const userMessage: ChatMessage = { role: "user", content: text };
    setMessages((current) => [...current, userMessage]);
    setSending(true);
    try {
      const response = await api.sendChat({
        customer_id: selectedId,
        message: text,
        thread_id: threadId ?? undefined,
      });
      setThreadId(response.thread_id);
      localStorage.setItem(`resolvix-thread-${selectedId}`, response.thread_id);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          content: response.reply,
          citations: response.citations,
          pending: response.awaiting_approval,
        },
      ]);
      if (response.awaiting_approval && response.approval) {
        setPendingApproval(response.approval);
        notify("Replacement request sent for manager review.", "info");
      }
      void loadTickets(selectedId);
    } catch (err) {
      setMessages((current) => current.slice(0, -1));
      setInput(text);
      setError(err instanceof Error ? err.message : "The agent could not respond.");
    } finally {
      setSending(false);
    }
  };

  const startNewConversation = () => {
    if (selectedId === null) return;
    localStorage.removeItem(`resolvix-thread-${selectedId}`);
    setThreadId(null);
    setMessages([]);
    setPendingApproval(null);
    setError("");
    inputRef.current?.focus();
  };

  const askAboutTicket = (ticket: Ticket) => {
    setActiveTicketId(ticket.id);
    setInput(
      `Please check ticket #${ticket.id} — "${ticket.subject}" — and tell me what my warranty covers.`,
    );
    inputRef.current?.focus();
  };

  const closeCustomerTicket = async (ticket: Ticket) => {
    if (selectedId === null || closingTicketId !== null) return;
    setClosingTicketId(ticket.id);
    try {
      const closed = await api.closeTicket(ticket.id, selectedId);
      setTickets((current) => current.map((item) => (item.id === closed.id ? closed : item)));
      if (activeTicketId === ticket.id) setActiveTicketId(null);
      notify(`Ticket #${ticket.id} closed.`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not close the ticket.", "error");
    } finally {
      setClosingTicketId(null);
    }
  };

  const handleCreateCustomer = async () => {
    if (!newCustomer.name.trim() || !newCustomer.email.trim()) {
      notify("Enter a name and email to create a customer.", "error");
      return;
    }
    setSavingCustomer(true);
    try {
      const created = await api.createCustomer({
        name: newCustomer.name.trim(),
        email: newCustomer.email.trim(),
        phone: newCustomer.phone.trim() || undefined,
      });
      setCustomers((current) =>
        [...current, created].sort((a, b) => a.name.localeCompare(b.name)),
      );
      setSelectedId(created.id);
      setCustomerModalOpen(false);
      setNewCustomer({ name: "", email: "", phone: "" });
      notify(`${created.name} is ready to go.`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not create customer.", "error");
    } finally {
      setSavingCustomer(false);
    }
  };

  const handleCreateTicket = async () => {
    if (selectedId === null) return;
    if (newTicket.subject.trim().length < 3 || newTicket.description.trim().length < 5) {
      notify("Add a subject and a short description.", "error");
      return;
    }
    setSavingTicket(true);
    try {
      const created = await api.createTicket({
        customer_id: selectedId,
        subject: newTicket.subject.trim(),
        description: newTicket.description.trim(),
      });
      setTickets((current) => [created, ...current]);
      setTicketModalOpen(false);
      setNewTicket({ subject: "", description: "" });
      notify(`Ticket #${created.id} created.`, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not create ticket.", "error");
    } finally {
      setSavingTicket(false);
    }
  };

  const openCount = tickets.filter((ticket) => ticket.status === "open").length;
  const progressCount = tickets.filter((ticket) => ticket.status === "in_progress").length;
  const approvedCount = tickets.filter(
    (ticket) => ticket.status === "replacement_approved",
  ).length;
  const resolvedCount = tickets.filter(
    (ticket) => ticket.status === "resolved" || ticket.status === "closed",
  ).length;

  const stats = [
    { label: "Open tickets", value: openCount, icon: MessageSquare, tone: "cyan" },
    { label: "In progress", value: progressCount, icon: Clock, tone: "violet" },
    { label: "Replacements approved", value: approvedCount, icon: ShieldCheck, tone: "emerald" },
    { label: "Resolved", value: resolvedCount, icon: CheckCircle2, tone: "green" },
  ];

  if (customers.length === 0) {
    return (
      <div className="page customer-page">
        <div className="empty-hero glass-panel">
          <div className="empty-hero-icon">
            <Sparkles size={30} />
          </div>
          <h1>Welcome to Resolvix</h1>
          <p>
            Create a customer profile to open tickets, chat with the policy-grounded AI
            assistant and track human-approved replacements.
          </p>
          <button
            type="button"
            className="button button-primary"
            onClick={() => setCustomerModalOpen(true)}
          >
            <Plus size={18} /> Create customer
          </button>
        </div>
        <CustomerModal
          open={customerModalOpen}
          saving={savingCustomer}
          value={newCustomer}
          onChange={setNewCustomer}
          onClose={() => setCustomerModalOpen(false)}
          onSubmit={() => void handleCreateCustomer()}
        />
      </div>
    );
  }

  if (!selectedCustomer) {
    return (
      <div className="page customer-page">
        <header className="page-header">
          <div>
            <div className="eyebrow">
              <span className="eyebrow-dot" /> Customer portal
            </div>
            <h1>Choose a customer profile</h1>
            <p className="page-subtitle">
              This demo uses profile selection, not real customer sign-in.
            </p>
          </div>
          <div className="header-actions">
            <div className="customer-picker">
              <div className="avatar avatar-sm">?</div>
              <div className="customer-picker-copy">
                <label htmlFor="customer-select">Customer profile</label>
                <div className="select-wrap">
                  <select
                    id="customer-select"
                    value=""
                    onChange={(event) =>
                      setSelectedId(event.target.value ? Number(event.target.value) : null)
                    }
                  >
                    <option value="">Select a customer</option>
                    {customers.map((customer) => (
                      <option key={customer.id} value={customer.id}>
                        {customer.name}
                      </option>
                    ))}
                  </select>
                  <ChevronDown size={15} />
                </div>
              </div>
            </div>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setCustomerModalOpen(true)}
            >
              <User size={16} /> New customer
            </button>
          </div>
        </header>
        <div className="empty-hero glass-panel">
          <div className="empty-hero-icon">
            <User size={28} />
          </div>
          <h2>You’re logged out</h2>
          <p>Select a customer profile to continue, or create a new demo profile.</p>
        </div>
        <CustomerModal
          open={customerModalOpen}
          saving={savingCustomer}
          value={newCustomer}
          onChange={setNewCustomer}
          onClose={() => setCustomerModalOpen(false)}
          onSubmit={() => void handleCreateCustomer()}
        />
      </div>
    );
  }

  return (
    <div className="page customer-page">
      <header className="page-header">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-dot" /> Customer portal
          </div>
          <h1>
            Hello{selectedCustomer ? `, ${selectedCustomer.name.split(" ")[0]}` : ""}.
            <span className="gradient-text"> How can we help?</span>
          </h1>
          <p className="page-subtitle">
            Track your tickets, ask policy questions and let a manager review sensitive
            replacement decisions.
          </p>
        </div>
        <div className="header-actions">
          <div className="customer-picker">
            <div className="avatar avatar-sm">{initials(selectedCustomer?.name ?? "?")}</div>
            <div className="customer-picker-copy">
              <label htmlFor="customer-select">Customer profile</label>
              <div className="select-wrap">
                <select
                  id="customer-select"
                  value={selectedId ?? ""}
                  onChange={(event) =>
                    setSelectedId(event.target.value ? Number(event.target.value) : null)
                  }
                >
                  <option value="">Select a customer</option>
                  {customers.map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.name}
                    </option>
                  ))}
                </select>
                <ChevronDown size={15} />
              </div>
            </div>
          </div>
          <button
            type="button"
            className="button button-ghost"
            onClick={() => setCustomerModalOpen(true)}
          >
            <User size={16} /> New customer
          </button>
          <button
            type="button"
            className="icon-button"
            onClick={logOutCustomer}
            title="Log out"
            aria-label="Log out"
          >
            <LogOut size={17} />
          </button>
        </div>
      </header>

      <section className="stats-grid">
        {stats.map((stat) => {
          const Icon = stat.icon;
          return (
            <div className={`stat-card glass-panel tone-border-${stat.tone}`} key={stat.label}>
              <div className={`stat-icon tone-${stat.tone}`}>
                <Icon size={19} />
              </div>
              <div>
                <div className="stat-value">{stat.value}</div>
                <div className="stat-label">{stat.label}</div>
              </div>
            </div>
          );
        })}
      </section>

      <section className="customer-grid">
        <div className="glass-panel tickets-panel">
          <div className="panel-head">
            <div>
              <h2>Your tickets</h2>
              <p>{tickets.length} total · synced with SQLite</p>
            </div>
            <button
              type="button"
              className="button button-soft"
              onClick={() => setTicketModalOpen(true)}
            >
              <Plus size={16} /> New
            </button>
          </div>

          <div className="ticket-list">
            {ticketsLoading && tickets.length === 0 && (
              <div className="loading-row">
                <Loader2 size={18} className="spin" /> Loading tickets…
              </div>
            )}
            {!ticketsLoading && tickets.length === 0 && (
              <div className="empty-state">
                <TicketIcon size={26} />
                <strong>No tickets yet</strong>
                <p>Open a ticket and the support agent can check it on your behalf.</p>
                <button
                  type="button"
                  className="button button-ghost"
                  onClick={() => setTicketModalOpen(true)}
                >
                  <Plus size={15} /> Create your first ticket
                </button>
              </div>
            )}
            {tickets.map((ticket) => (
              <div className="ticket-card-actions" key={ticket.id}>
                <button
                  type="button"
                  className={`ticket-card ${activeTicketId === ticket.id ? "ticket-active" : ""}`}
                  onClick={() => askAboutTicket(ticket)}
                >
                  <div className="ticket-card-top">
                    <span className="ticket-id">#{ticket.id}</span>
                    <StatusBadge status={ticket.status} />
                  </div>
                  <strong>{ticket.subject}</strong>
                  <p>{truncate(ticket.description, 105)}</p>
                  <div className="ticket-card-foot">
                    <span>{formatDate(ticket.created_at)}</span>
                    <span className="ask-link">
                      Ask agent <ArrowRight size={13} />
                    </span>
                  </div>
                </button>
                {(ticket.status === "open" || ticket.status === "in_progress") && (
                  <button
                    type="button"
                    className="ticket-close-button"
                    onClick={() => void closeCustomerTicket(ticket)}
                    disabled={closingTicketId !== null}
                    title={`Close ticket #${ticket.id}`}
                    aria-label={`Close ticket #${ticket.id}`}
                  >
                    {closingTicketId === ticket.id ? (
                      <Loader2 size={15} className="spin" />
                    ) : (
                      <X size={15} />
                    )}
                    <span>{closingTicketId === ticket.id ? "Closing" : "Close"}</span>
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="glass-panel chat-panel">
          <div className="chat-head">
            <div className="agent-identity">
              <div className="agent-avatar">
                <Bot size={21} />
                <span className="agent-online" />
              </div>
              <div>
                <h2>Resolvix Assistant</h2>
                <p>
                  <span className="live-dot" /> Policy grounded · human approved
                </p>
              </div>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={startNewConversation}
              title="Start a new conversation"
              disabled={sending}
            >
              <RefreshCw size={17} />
            </button>
          </div>

          <div className="chat-body">
            {chatLoading && (
              <div className="loading-row">
                <Loader2 size={18} className="spin" /> Restoring conversation…
              </div>
            )}
            {!chatLoading && messages.length === 0 && (
              <div className="chat-welcome">
                <div className="welcome-orb">
                  <Sparkles size={26} />
                </div>
                <h3>Ask about your coverage, tickets or a replacement.</h3>
                <p>
                  I search the warranty policies uploaded by your support team and cite
                  exactly what I find. Nothing sensitive happens without a manager.
                </p>
                <div className="suggestion-grid">
                  {SUGGESTIONS.map((suggestion) => (
                    <button
                      type="button"
                      key={suggestion}
                      className="suggestion-card"
                      onClick={() => void submitMessage(suggestion)}
                    >
                      <Sparkles size={15} />
                      <span>{suggestion}</span>
                      <ArrowRight size={14} />
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="message-stream">
              {messages.map((message, index) => (
                <div className={`message-row message-${message.role}`} key={index}>
                  {message.role === "assistant" && (
                    <div className="message-avatar">
                      <Bot size={16} />
                    </div>
                  )}
                  <div className={`message-bubble ${message.pending ? "message-pending" : ""}`}>
                    <div className="message-text">{message.content}</div>
                    {message.citations && <CitationList citations={message.citations} />}
                  </div>
                  {message.role === "user" && (
                    <div className="message-avatar user-avatar">
                      {initials(selectedCustomer?.name ?? "You")}
                    </div>
                  )}
                </div>
              ))}

              {pendingApproval && <PendingApprovalCard approval={pendingApproval} />}

              {sending && (
                <div className="message-row message-assistant">
                  <div className="message-avatar">
                    <Bot size={16} />
                  </div>
                  <div className="message-bubble typing-bubble">
                    <span />
                    <span />
                    <span />
                  </div>
                </div>
              )}
              {error && (
                <div className="inline-error">
                  <AlertTriangle size={16} /> {error}
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>
          </div>

          <form
            className="composer"
            onSubmit={(event) => {
              event.preventDefault();
              void submitMessage();
            }}
          >
            <div className="composer-box">
              <input
                ref={inputRef}
                value={input}
                onChange={(event) => setInput(event.target.value)}
                placeholder="Ask about warranties, ticket status or request a replacement…"
                disabled={sending}
              />
              <button
                type="submit"
                className="send-button"
                disabled={!input.trim() || sending}
                aria-label="Send message"
              >
                {sending ? <Loader2 size={18} className="spin" /> : <Send size={18} />}
              </button>
            </div>
            <div className="composer-hint">
              <span>
                <Sparkles size={12} /> Grounded in uploaded policy documents
              </span>
              <span>
                <ShieldCheck size={12} /> Replacements require human approval
              </span>
            </div>
          </form>
        </div>
      </section>

      <CustomerModal
        open={customerModalOpen}
        saving={savingCustomer}
        value={newCustomer}
        onChange={setNewCustomer}
        onClose={() => setCustomerModalOpen(false)}
        onSubmit={() => void handleCreateCustomer()}
      />

      <Modal
        open={ticketModalOpen}
        title="Open a support ticket"
        subtitle="Give your issue a clear subject. The agent can then check it against policy."
        onClose={() => setTicketModalOpen(false)}
        footer={
          <>
            <button
              type="button"
              className="button button-ghost"
              onClick={() => setTicketModalOpen(false)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="button button-primary"
              onClick={() => void handleCreateTicket()}
              disabled={savingTicket}
            >
              {savingTicket ? <Loader2 size={16} className="spin" /> : <Plus size={16} />}
              Create ticket
            </button>
          </>
        }
      >
        <div className="form-grid">
          <label className="field">
            <span>Subject</span>
            <input
              value={newTicket.subject}
              onChange={(event) =>
                setNewTicket((current) => ({ ...current, subject: event.target.value }))
              }
              placeholder="Laptop battery draining quickly"
            />
          </label>
          <label className="field">
            <span>Description</span>
            <textarea
              rows={5}
              value={newTicket.description}
              onChange={(event) =>
                setNewTicket((current) => ({ ...current, description: event.target.value }))
              }
              placeholder="Describe the problem, when it started and what you have tried…"
            />
          </label>
        </div>
      </Modal>
    </div>
  );
}

function CustomerModal({
  open,
  saving,
  value,
  onChange,
  onClose,
  onSubmit,
}: {
  open: boolean;
  saving: boolean;
  value: { name: string; email: string; phone: string };
  onChange: (value: { name: string; email: string; phone: string }) => void;
  onClose: () => void;
  onSubmit: () => void;
}) {
  return (
    <Modal
      open={open}
      title="Add a customer"
      subtitle="Customer profiles anchor tickets, conversations and approvals."
      onClose={onClose}
      footer={
        <>
          <button type="button" className="button button-ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className="button button-primary"
            onClick={onSubmit}
            disabled={saving}
          >
            {saving ? <Loader2 size={16} className="spin" /> : <Plus size={16} />}
            Create customer
          </button>
        </>
      }
    >
      <div className="form-grid">
        <label className="field">
          <span>Full name</span>
          <input
            value={value.name}
            onChange={(event) => onChange({ ...value, name: event.target.value })}
            placeholder="Aarav Mehta"
          />
        </label>
        <label className="field">
          <span>Email</span>
          <input
            type="email"
            value={value.email}
            onChange={(event) => onChange({ ...value, email: event.target.value })}
            placeholder="aarav@example.com"
          />
        </label>
        <label className="field">
          <span>Phone (optional)</span>
          <input
            value={value.phone}
            onChange={(event) => onChange({ ...value, phone: event.target.value })}
            placeholder="+91 98765 43210"
          />
        </label>
      </div>
    </Modal>
  );
}

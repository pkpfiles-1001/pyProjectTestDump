import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  Database,
  FileText,
  History,
  Inbox,
  Loader2,
  Lock,
  LogOut,
  Pencil,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Upload,
  XCircle,
} from "lucide-react";
import { api, ApiError } from "../api";
import type { Approval, DocumentRecord, Ticket } from "../types";
import { formatDateTime, timeAgo, truncate } from "../lib/format";
import { ApprovalBadge, StatusBadge } from "../components/StatusBadge";
import { Modal } from "../components/Modal";
import type { ToastTone } from "../components/Toasts";

interface Props {
  notify: (message: string, tone?: ToastTone) => void;
}

type DecisionMode = "approve" | "edit" | "reject";

interface DecisionState {
  approval: Approval;
  mode: DecisionMode;
}

const KEY_STORAGE = "resolvix-manager-key";
const REVIEWER_STORAGE = "resolvix-reviewer";

export function ManagerDashboard({ notify }: Props) {
  const [managerKey, setManagerKey] = useState(
    () => sessionStorage.getItem(KEY_STORAGE) ?? "",
  );
  const [keyInput, setKeyInput] = useState("");
  const [unlocked, setUnlocked] = useState(false);
  const [checking, setChecking] = useState(Boolean(sessionStorage.getItem(KEY_STORAGE)));
  const [gateError, setGateError] = useState("");
  const [reviewer, setReviewer] = useState(
    () => localStorage.getItem(REVIEWER_STORAGE) ?? "Support Manager",
  );
  const [approvals, setApprovals] = useState<Approval[]>([]);
  const [documents, setDocuments] = useState<DocumentRecord[]>([]);
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [loading, setLoading] = useState(false);
  const [tab, setTab] = useState<"pending" | "history">("pending");
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [decision, setDecision] = useState<DecisionState | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const lockConsole = useCallback(() => {
    sessionStorage.removeItem(KEY_STORAGE);
    setManagerKey("");
    setUnlocked(false);
    setApprovals([]);
    setDocuments([]);
    setTickets([]);
    setGateError("");
  }, []);

  useEffect(() => {
    localStorage.setItem(REVIEWER_STORAGE, reviewer);
  }, [reviewer]);

  useEffect(() => {
    if (!managerKey) {
      setChecking(false);
      return;
    }
    let cancelled = false;
    setChecking(true);
    api
      .verifyManager(managerKey)
      .then(() => {
        if (cancelled) return;
        setUnlocked(true);
        setGateError("");
      })
      .catch((err) => {
        if (cancelled) return;
        setUnlocked(false);
        if (err instanceof ApiError && err.status === 401) {
          sessionStorage.removeItem(KEY_STORAGE);
          setManagerKey("");
          setGateError("That manager key was not accepted. Check MANAGER_API_KEY in .env.");
        } else {
          setGateError(err instanceof Error ? err.message : "Could not verify the manager key.");
        }
      })
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, [managerKey]);

  const refreshAll = useCallback(async () => {
    if (!managerKey) return;
    setLoading(true);
    try {
      const [approvalList, documentList, ticketList] = await Promise.all([
        api.listApprovals(managerKey),
        api.listDocuments(managerKey),
        api.listTickets(),
      ]);
      setApprovals(approvalList);
      setDocuments(documentList);
      setTickets(ticketList);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        lockConsole();
        setGateError("Your session is no longer authorized. Enter the manager key again.");
      } else {
        notify(err instanceof Error ? err.message : "Could not load manager data.", "error");
      }
    } finally {
      setLoading(false);
    }
  }, [managerKey, notify, lockConsole]);

  useEffect(() => {
    if (unlocked) void refreshAll();
  }, [unlocked, refreshAll]);

  const handleUnlock = async () => {
    const candidate = keyInput.trim();
    if (!candidate) {
      setGateError("Enter the manager key configured in your .env file.");
      return;
    }
    setChecking(true);
    setGateError("");
    try {
      await api.verifyManager(candidate);
      sessionStorage.setItem(KEY_STORAGE, candidate);
      setManagerKey(candidate);
      setKeyInput("");
      setUnlocked(true);
    } catch (err) {
      setGateError(
        err instanceof ApiError && err.status === 401
          ? "That manager key was not accepted. Check MANAGER_API_KEY in .env."
          : err instanceof Error
            ? err.message
            : "Could not verify the manager key.",
      );
    } finally {
      setChecking(false);
    }
  };

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      notify("Upload a PDF policy document.", "error");
      return;
    }
    setUploading(true);
    try {
      const document = await api.uploadDocument(managerKey, file);
      setDocuments((current) => [document, ...current]);
      notify(
        `${document.filename} indexed into ${document.chunk_count} searchable chunks.`,
        "success",
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Upload failed.", "error");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDeleteDocument = async (document: DocumentRecord) => {
    if (!window.confirm(`Remove ${document.filename} and its indexed chunks?`)) return;
    try {
      await api.deleteDocument(managerKey, document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
      notify("Policy document removed.", "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not delete the document.", "error");
    }
  };

  const visibleApprovals =
    tab === "pending"
      ? approvals.filter((approval) => approval.status === "pending")
      : approvals.filter((approval) => approval.status !== "pending");
  const pendingCount = approvals.filter((approval) => approval.status === "pending").length;
  const approvedCount = approvals.filter((approval) => approval.status === "approved").length;
  const openTickets = tickets.filter(
    (ticket) => ticket.status === "open" || ticket.status === "in_progress",
  ).length;

  if (!unlocked) {
    return (
      <div className="page manager-gate-page">
        <div className="gate-card glass-panel">
          <div className="gate-orb">
            <Lock size={30} />
          </div>
          <div className="eyebrow">
            <span className="eyebrow-dot" /> Manager console
          </div>
          <h1>Review the decisions that need a human.</h1>
          <p>
            Enter the manager key from your environment configuration. You will review
            replacement proposals, inspect policy evidence and approve, edit or reject.
          </p>
          <div className="gate-form">
            <label className="field">
              <span>Manager key</span>
              <input
                type="password"
                value={keyInput}
                onChange={(event) => setKeyInput(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter") void handleUnlock();
                }}
                placeholder="X-Manager-Key"
                autoFocus
              />
            </label>
            <button
              type="button"
              className="button button-primary button-full"
              onClick={() => void handleUnlock()}
              disabled={checking}
            >
              {checking ? <Loader2 size={18} className="spin" /> : <Lock size={17} />}
              Unlock console
            </button>
            {gateError && (
              <div className="inline-error">
                <AlertTriangle size={16} /> {gateError}
              </div>
            )}
          </div>
          <div className="gate-foot">
            <ShieldCheck size={15} /> Human-in-the-loop approval · audit logged
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page manager-page">
      <header className="page-header">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-dot" /> Manager console
          </div>
          <h1>
            Approval <span className="gradient-text">command center</span>
          </h1>
          <p className="page-subtitle">
            Review sensitive replacement calls, check the retrieved policy evidence and
            keep every decision auditable.
          </p>
        </div>
        <div className="header-actions">
          <div className="reviewer-chip">
            <div className="reviewer-avatar">{reviewer.slice(0, 1).toUpperCase()}</div>
            <div>
              <label htmlFor="reviewer-name">Reviewing as</label>
              <input
                id="reviewer-name"
                value={reviewer}
                onChange={(event) => setReviewer(event.target.value)}
                placeholder="Your name"
              />
            </div>
          </div>
          <button type="button" className="icon-button" onClick={lockConsole} title="Lock console">
            <LogOut size={17} />
          </button>
        </div>
      </header>

      <section className="stats-grid manager-stats">
        <div className="stat-card glass-panel tone-border-amber">
          <div className="stat-icon tone-amber">
            <Clock3 size={19} />
          </div>
          <div>
            <div className="stat-value">{pendingCount}</div>
            <div className="stat-label">Awaiting review</div>
          </div>
        </div>
        <div className="stat-card glass-panel tone-border-emerald">
          <div className="stat-icon tone-emerald">
            <ShieldCheck size={19} />
          </div>
          <div>
            <div className="stat-value">{approvedCount}</div>
            <div className="stat-label">Approved replacements</div>
          </div>
        </div>
        <div className="stat-card glass-panel tone-border-cyan">
          <div className="stat-icon tone-cyan">
            <FileText size={19} />
          </div>
          <div>
            <div className="stat-value">{documents.length}</div>
            <div className="stat-label">Policy documents</div>
          </div>
        </div>
        <div className="stat-card glass-panel tone-border-violet">
          <div className="stat-icon tone-violet">
            <Inbox size={19} />
          </div>
          <div>
            <div className="stat-value">{openTickets}</div>
            <div className="stat-label">Active tickets</div>
          </div>
        </div>
      </section>

      <section className="manager-grid">
        <div className="glass-panel documents-panel">
          <div className="panel-head">
            <div>
              <h2>Policy library</h2>
              <p>PDFs are split into searchable text chunks and indexed locally with SQLite FTS5 and BM25.</p>
            </div>
            <button
              type="button"
              className="icon-button"
              onClick={() => void refreshAll()}
              title="Refresh"
              disabled={loading}
            >
              <RefreshCw size={16} className={loading ? "spin" : ""} />
            </button>
          </div>

          <div
            className={`upload-zone ${dragOver ? "upload-zone-active" : ""}`}
            onDragOver={(event) => {
              event.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragOver(false);
              void handleFile(event.dataTransfer.files[0]);
            }}
            onClick={() => fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(event) => {
              if (event.key === "Enter" || event.key === " ") fileInputRef.current?.click();
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              hidden
              onChange={(event) => void handleFile(event.target.files?.[0])}
            />
            <div className="upload-icon">
              {uploading ? <Loader2 size={22} className="spin" /> : <Upload size={22} />}
            </div>
            <strong>{uploading ? "Indexing policy…" : "Drop a policy PDF here"}</strong>
            <p>or click to browse · max 25 MB</p>
          </div>

          <div className="document-list">
            {documents.length === 0 && (
              <div className="empty-state compact">
                <Database size={24} />
                <strong>No policies indexed</strong>
                <p>Upload the warranty policy so answers can cite real evidence.</p>
              </div>
            )}
            {documents.map((document) => (
              <div className="document-card" key={document.id}>
                <div className="document-icon">
                  <FileText size={18} />
                </div>
                <div className="document-copy">
                  <strong>{document.filename}</strong>
                  <span>
                    {document.chunk_count} chunks · {formatDateTime(document.uploaded_at)}
                  </span>
                </div>
                <button
                  type="button"
                  className="icon-button danger"
                  title="Delete document"
                  onClick={() => void handleDeleteDocument(document)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            ))}
          </div>
        </div>

        <div className="glass-panel approvals-panel">
          <div className="panel-head approvals-head">
            <div>
              <h2>Replacement approvals</h2>
              <p>Paused agent actions waiting for an accountable decision.</p>
            </div>
            <div className="tab-switch">
              <button
                type="button"
                className={tab === "pending" ? "active" : ""}
                onClick={() => setTab("pending")}
              >
                Pending
                {pendingCount > 0 && <span className="count-pill">{pendingCount}</span>}
              </button>
              <button
                type="button"
                className={tab === "history" ? "active" : ""}
                onClick={() => setTab("history")}
              >
                <History size={14} /> History
              </button>
            </div>
          </div>

          <div className="approval-list">
            {loading && approvals.length === 0 && (
              <div className="loading-row">
                <Loader2 size={18} className="spin" /> Loading approvals…
              </div>
            )}
            {!loading && visibleApprovals.length === 0 && (
              <div className="empty-state">
                {tab === "pending" ? <CheckCircle2 size={28} /> : <History size={28} />}
                <strong>
                  {tab === "pending" ? "The queue is clear" : "No decisions yet"}
                </strong>
                <p>
                  {tab === "pending"
                    ? "When the agent proposes a replacement, it pauses here for your review."
                    : "Approved and rejected replacement requests will appear here."}
                </p>
              </div>
            )}
            {visibleApprovals.map((approval) =>
              tab === "pending" ? (
                <PendingApproval
                  key={approval.id}
                  approval={approval}
                  onDecision={(mode) => setDecision({ approval, mode })}
                />
              ) : (
                <HistoryApproval key={approval.id} approval={approval} />
              ),
            )}
          </div>
        </div>
      </section>

      {decision && (
        <DecisionModal
          state={decision}
          reviewer={reviewer}
          onClose={() => setDecision(null)}
          onSubmitted={async (message) => {
            setDecision(null);
            notify(message, "success");
            await refreshAll();
          }}
          notify={notify}
          managerKey={managerKey}
        />
      )}
    </div>
  );
}

function PendingApproval({
  approval,
  onDecision,
}: {
  approval: Approval;
  onDecision: (mode: DecisionMode) => void;
}) {
  return (
    <article className="approval-card approval-pending">
      <div className="approval-top">
        <div>
          <div className="approval-eyebrow">
            <span className="pulse-dot" /> Replacement review · {timeAgo(approval.created_at)}
          </div>
          <h3>{approval.ticket_subject ?? `Ticket #${approval.ticket_id}`}</h3>
          <p className="approval-customer">
            {approval.customer_name} · ticket #{approval.ticket_id}
          </p>
        </div>
        <ApprovalBadge status={approval.status} />
      </div>

      <div className="justification-block">
        <span>Agent justification</span>
        <p>{approval.justification}</p>
      </div>

      <div className="arg-row">
        <span className="arg-chip">ticket_id · {approval.proposed_args.ticket_id}</span>
        <span className="arg-chip">customer_id · {approval.proposed_args.customer_id}</span>
        <span className="arg-chip arg-chip-tool">approve_replacement()</span>
      </div>

      <div className="evidence-block">
        <div className="evidence-head">
          <ShieldCheck size={14} /> Retrieved evidence
          <span>{approval.evidence.length}</span>
        </div>
        {approval.evidence.length === 0 && (
          <p className="evidence-empty">
            No policy passages were attached. Reject or edit if evidence is required.
          </p>
        )}
        {approval.evidence.map((citation, index) => (
          <div className="evidence-card" key={`${citation.source}-${index}`}>
            <div className="evidence-meta">
              <FileText size={13} />
              <span>{citation.source}</span>
              {citation.page !== null && <span>page {citation.page}</span>}
              {citation.score !== null && <span>match {citation.score}</span>}
            </div>
            <p>{truncate(citation.snippet, 230)}</p>
          </div>
        ))}
      </div>

      <div className="approval-actions">
        <button
          type="button"
          className="button button-success"
          onClick={() => onDecision("approve")}
        >
          <CheckCircle2 size={16} /> Approve
        </button>
        <button
          type="button"
          className="button button-soft"
          onClick={() => onDecision("edit")}
        >
          <Pencil size={15} /> Edit & approve
        </button>
        <button
          type="button"
          className="button button-danger-ghost"
          onClick={() => onDecision("reject")}
        >
          <XCircle size={16} /> Reject
        </button>
      </div>
    </article>
  );
}

function HistoryApproval({ approval }: { approval: Approval }) {
  const approved = approval.status === "approved";
  return (
    <article className={`approval-card approval-history ${approved ? "is-approved" : "is-rejected"}`}>
      <div className="approval-top">
        <div>
          <div className="approval-eyebrow">
            {approved ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
            {approval.decision === "edit" ? "Edited & approved" : approval.decision} ·{" "}
            {timeAgo(approval.decided_at)}
          </div>
          <h3>{approval.ticket_subject ?? `Ticket #${approval.ticket_id}`}</h3>
          <p className="approval-customer">
            {approval.customer_name} · reviewed by {approval.reviewer ?? "Manager"}
          </p>
        </div>
        <ApprovalBadge status={approval.status} />
      </div>
      {approval.decision_note && (
        <div className="history-note">
          <span>Reviewer note</span>
          <p>{approval.decision_note}</p>
        </div>
      )}
      {approval.resolution_message && (
        <div className="history-resolution">
          <ArrowRight size={14} />
          <p>{approval.resolution_message}</p>
        </div>
      )}
      <div className="history-foot">
        <span>{formatDateTime(approval.decided_at)}</span>
        {approval.ticket_status && <StatusBadge status={approval.ticket_status} />}
        {approval.edited_args && <span className="arg-chip">arguments edited</span>}
      </div>
    </article>
  );
}

function DecisionModal({
  state,
  reviewer,
  managerKey,
  onClose,
  onSubmitted,
  notify,
}: {
  state: DecisionState;
  reviewer: string;
  managerKey: string;
  onClose: () => void;
  onSubmitted: (message: string) => Promise<void>;
  notify: (message: string, tone?: ToastTone) => void;
}) {
  const { approval, mode } = state;
  const [note, setNote] = useState("");
  const [justification, setJustification] = useState(approval.justification);
  const [ticketId, setTicketId] = useState(String(approval.ticket_id));
  const [submitting, setSubmitting] = useState(false);

  const title =
    mode === "approve"
      ? "Approve this replacement?"
      : mode === "edit"
        ? "Edit and approve"
        : "Reject this replacement";
  const subtitle =
    mode === "approve"
      ? "The paused agent action will resume and update the ticket immediately."
      : mode === "edit"
        ? "Adjust the arguments before the action resumes. The edit is audit logged."
        : "The sensitive tool will not execute. Tell the agent why.";

  const submit = async () => {
    setSubmitting(true);
    try {
      if (mode === "approve") {
        const response = await api.approve(managerKey, approval.id, {
          reviewer: reviewer.trim() || "Manager",
          note: note.trim() || undefined,
        });
        await onSubmitted(response.message || "Replacement approved.");
      } else if (mode === "reject") {
        if (!note.trim()) {
          notify("Add a short reason for rejecting the request.", "error");
          setSubmitting(false);
          return;
        }
        const response = await api.reject(managerKey, approval.id, {
          reviewer: reviewer.trim() || "Manager",
          note: note.trim(),
        });
        await onSubmitted(response.message || "Replacement rejected.");
      } else {
        const numericTicket = Number(ticketId);
        if (!Number.isInteger(numericTicket) || numericTicket < 1) {
          notify("Ticket ID must be a positive number.", "error");
          setSubmitting(false);
          return;
        }
        if (justification.trim().length < 3) {
          notify("Add a justification of at least 3 characters.", "error");
          setSubmitting(false);
          return;
        }
        const response = await api.edit(managerKey, approval.id, {
          reviewer: reviewer.trim() || "Manager",
          note: note.trim() || undefined,
          ticket_id: numericTicket,
          justification: justification.trim(),
        });
        await onSubmitted(response.message || "Edited replacement approved.");
      }
    } catch (err) {
      notify(err instanceof Error ? err.message : "Decision failed.", "error");
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open
      title={title}
      subtitle={subtitle}
      onClose={onClose}
      wide={mode === "edit"}
      footer={
        <>
          <button type="button" className="button button-ghost" onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={
              mode === "reject"
                ? "button button-danger"
                : mode === "approve"
                  ? "button button-success"
                  : "button button-primary"
            }
            onClick={() => void submit()}
            disabled={submitting}
          >
            {submitting ? (
              <Loader2 size={16} className="spin" />
            ) : mode === "reject" ? (
              <XCircle size={16} />
            ) : mode === "approve" ? (
              <CheckCircle2 size={16} />
            ) : (
              <Pencil size={15} />
            )}
            {mode === "reject" ? "Reject request" : mode === "edit" ? "Approve edited" : "Approve"}
          </button>
        </>
      }
    >
      <div className="decision-summary">
        <div>
          <span>Ticket</span>
          <strong>
            #{approval.ticket_id} · {approval.ticket_subject}
          </strong>
        </div>
        <div>
          <span>Customer</span>
          <strong>{approval.customer_name}</strong>
        </div>
        <div>
          <span>Evidence</span>
          <strong>{approval.evidence.length} passage(s)</strong>
        </div>
      </div>

      {mode === "edit" && (
        <div className="form-grid">
          <label className="field">
            <span>Ticket ID</span>
            <input value={ticketId} onChange={(event) => setTicketId(event.target.value)} />
          </label>
          <label className="field">
            <span>Justification</span>
            <textarea
              rows={4}
              value={justification}
              onChange={(event) => setJustification(event.target.value)}
            />
          </label>
        </div>
      )}

      <label className="field">
        <span>{mode === "reject" ? "Rejection reason" : "Reviewer note (optional)"}</span>
        <textarea
          rows={mode === "reject" ? 3 : 2}
          value={note}
          onChange={(event) => setNote(event.target.value)}
          placeholder={
            mode === "reject"
              ? "Explain why this replacement should not proceed…"
              : "Add context for the audit trail…"
          }
        />
      </label>
    </Modal>
  );
}

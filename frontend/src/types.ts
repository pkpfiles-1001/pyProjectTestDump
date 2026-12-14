export type TicketStatus =
  | "open"
  | "in_progress"
  | "replacement_approved"
  | "resolved"
  | "closed";

export interface Customer {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  created_at: string;
  updated_at: string;
}

export interface Ticket {
  id: number;
  customer_id: number;
  subject: string;
  description: string;
  status: TicketStatus;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  source: string;
  page: number | null;
  snippet: string;
  score: number | null;
}

export interface Approval {
  id: number;
  thread_id: string;
  interrupt_id: string;
  ticket_id: number;
  customer_id: number;
  proposed_args: {
    ticket_id?: number;
    customer_id?: number;
    justification?: string;
  };
  justification: string;
  evidence: Citation[];
  status: "pending" | "approved" | "rejected";
  decision: "approve" | "edit" | "reject" | null;
  reviewer: string | null;
  decision_note: string | null;
  edited_args: Record<string, unknown> | null;
  resolution_message: string | null;
  created_at: string;
  decided_at: string | null;
  customer_name: string | null;
  ticket_subject: string | null;
  ticket_status: TicketStatus | null;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  pending?: boolean;
}

export interface ChatResponse {
  thread_id: string;
  reply: string;
  awaiting_approval: boolean;
  approval: Approval | null;
  citations: Citation[];
}

export interface ChatHistory {
  thread_id: string;
  messages: Array<{ role: "user" | "assistant"; content: string }>;
  latest_approval: Approval | null;
}

export interface DocumentRecord {
  id: number;
  filename: string;
  stored_path: string;
  chunk_count: number;
  uploaded_at: string;
}

export interface Health {
  status: string;
  llm_configured: boolean;
  documents: number;
}

export interface ApprovalDecisionResponse {
  approval: Approval;
  message: string;
}

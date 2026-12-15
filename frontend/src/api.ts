import type {
  Approval,
  ApprovalDecisionResponse,
  ChatHistory,
  ChatResponse,
  Customer,
  DocumentRecord,
  Health,
  Ticket,
  TicketStatus,
} from "./types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function errorMessage(data: unknown, fallback: string): string {
  if (typeof data === "object" && data !== null && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      if (first?.msg) return first.msg;
    }
  }
  return fallback;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  managerKey?: string,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (managerKey) headers.set("X-Manager-Key", managerKey);

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(
      "Cannot reach the API. Make sure the FastAPI backend is running on port 8000.",
      0,
    );
  }

  if (!response.ok) {
    let data: unknown = null;
    try {
      data = await response.json();
    } catch {
      data = null;
    }
    throw new ApiError(
      errorMessage(data, `Request failed with status ${response.status}.`),
      response.status,
    );
  }

  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const api = {
  health: () => request<Health>("/health"),

  listCustomers: () => request<Customer[]>("/customers"),
  createCustomer: (payload: { name: string; email: string; phone?: string }) =>
    request<Customer>("/customers", { method: "POST", body: JSON.stringify(payload) }),

  listTickets: (customerId?: number) =>
    request<Ticket[]>(
      customerId ? `/tickets?customer_id=${customerId}` : "/tickets",
    ),
  createTicket: (payload: {
    customer_id: number;
    subject: string;
    description: string;
  }) => request<Ticket>("/tickets", { method: "POST", body: JSON.stringify(payload) }),
  updateTicket: (ticketId: number, payload: { status: TicketStatus }) =>
    request<Ticket>(`/tickets/${ticketId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  closeTicket: (ticketId: number, customerId: number) =>
    request<Ticket>(`/tickets/${ticketId}/close`, {
      method: "POST",
      body: JSON.stringify({ customer_id: customerId }),
    }),

  sendChat: (payload: { customer_id: number; message: string; thread_id?: string }) =>
    request<ChatResponse>("/chat", { method: "POST", body: JSON.stringify(payload) }),
  chatHistory: (threadId: string, customerId: number) =>
    request<ChatHistory>(
      `/chat/${encodeURIComponent(threadId)}/history?customer_id=${customerId}`,
    ),

  verifyManager: (managerKey: string) =>
    request<{ ok: boolean; manager: string }>("/manager/verify", {}, managerKey),

  listDocuments: (managerKey: string) =>
    request<DocumentRecord[]>("/documents", {}, managerKey),
  uploadDocument: (managerKey: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<DocumentRecord>(
      "/documents/upload",
      { method: "POST", body: form },
      managerKey,
    );
  },
  deleteDocument: (managerKey: string, documentId: number) =>
    request<void>(`/documents/${documentId}`, { method: "DELETE" }, managerKey),

  listApprovals: (managerKey: string, status?: Approval["status"]) =>
    request<Approval[]>(
      `/approvals${status ? `?status=${status}` : ""}`,
      {},
      managerKey,
    ),
  approve: (
    managerKey: string,
    approvalId: number,
    payload: { reviewer: string; note?: string },
  ) =>
    request<ApprovalDecisionResponse>(
      `/approvals/${approvalId}/approve`,
      { method: "POST", body: JSON.stringify(payload) },
      managerKey,
    ),
  reject: (
    managerKey: string,
    approvalId: number,
    payload: { reviewer: string; note?: string },
  ) =>
    request<ApprovalDecisionResponse>(
      `/approvals/${approvalId}/reject`,
      { method: "POST", body: JSON.stringify(payload) },
      managerKey,
    ),
  edit: (
    managerKey: string,
    approvalId: number,
    payload: {
      reviewer: string;
      note?: string;
      ticket_id?: number;
      justification?: string;
    },
  ) =>
    request<ApprovalDecisionResponse>(
      `/approvals/${approvalId}/edit`,
      { method: "POST", body: JSON.stringify(payload) },
      managerKey,
    ),
};

import type { TicketStatus } from "../types";
import { STATUS_LABELS, STATUS_TONE } from "../lib/format";

export function StatusBadge({ status }: { status: TicketStatus | string }) {
  const tone = STATUS_TONE[status as TicketStatus] ?? "muted";
  const label = STATUS_LABELS[status as TicketStatus] ?? status;
  return <span className={`status-badge tone-${tone}`}>{label}</span>;
}

export function ApprovalBadge({ status }: { status: string }) {
  const tone =
    status === "pending" ? "amber" : status === "approved" ? "emerald" : "rose";
  return (
    <span className={`status-badge tone-${tone} status-badge-capitalize`}>
      {status}
    </span>
  );
}

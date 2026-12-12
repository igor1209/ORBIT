import { Badge, type Tone } from "../../components/ui/StatusDot";
import type { ExecutionStatus, StepStatus } from "../../lib/api";

const TONE: Record<ExecutionStatus | StepStatus, Tone> = {
  CREATED: "idle",
  PENDING: "idle",
  QUEUED: "info",
  RUNNING: "info",
  WAITING: "warn",
  PAUSED: "warn",
  COMPLETED: "ok",
  FAILED: "danger",
  CANCELLED: "idle",
  SKIPPED: "idle",
  TIMED_OUT: "danger",
};

const LABEL: Record<ExecutionStatus | StepStatus, string> = {
  CREATED: "Created",
  PENDING: "Pending",
  QUEUED: "Queued",
  RUNNING: "Running",
  WAITING: "Waiting",
  PAUSED: "Paused",
  COMPLETED: "Completed",
  FAILED: "Failed",
  CANCELLED: "Cancelled",
  SKIPPED: "Skipped",
  TIMED_OUT: "Timed out",
};

export const statusTone = (s: ExecutionStatus | StepStatus) => TONE[s];
export const statusLabel = (s: ExecutionStatus | StepStatus) => LABEL[s];

export function StatusBadge({ status }: { status: ExecutionStatus | StepStatus }) {
  return (
    <Badge tone={TONE[status]} pulse={status === "RUNNING"}>
      {LABEL[status]}
    </Badge>
  );
}

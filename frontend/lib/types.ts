export interface TraceRecord {
  step: number;
  node: string;
  reasoning: string;
  action: string;
  inputs: string;
  result: string;
  next_plan: string;
}

export interface ConflictSource {
  value: string;
  source_quote: string;
  location: string;
}
export interface Conflict {
  field: string;
  sources: ConflictSource[];
  note?: string | null;
}
export interface Escalation {
  category: string;
  severity: string;
  reason: string;
  evidence: string;
}

export interface RunResult {
  patient_id: string;
  status: string;
  steps: number;
  max_steps: number;
  backend: string;
  model?: string;
  draft_markdown: string;
  conflicts: Conflict[];
  escalations: Escalation[];
  trace: TraceRecord[];
}

export type StreamEvent =
  | { type: "start"; patient_id: string; backend: string; model: string }
  | { type: "step"; record: TraceRecord }
  | { type: "complete"; result: RunResult }
  | { type: "error"; message: string };

export type RunStatus = "idle" | "streaming" | "done" | "error";

export const MISSING_FLAG = "MISSING/PENDING - FLAG FOR CLINICIAN REVIEW";
export const CONFLICT_FLAG = "CONFLICT - FLAG FOR CLINICIAN REVIEW";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE?.replace(/\/$/, "") || "http://localhost:8000";

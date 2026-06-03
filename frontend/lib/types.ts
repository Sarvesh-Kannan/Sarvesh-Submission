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

/* ---- structured discharge summary (mirrors app/schemas.py) ---- */
export type FieldStatus = "SOURCED" | "MISSING" | "CONFLICT";

export interface SourcedField {
  value: string | null;
  source_quote: string | null;
  location: string | null;
  status: FieldStatus;
}
export interface MedicationEntry {
  name: string;
  dose: string | null;
  frequency: string | null;
  duration: string | null;
  source_quote: string | null;
  location: string | null;
}
export type MedChange = "ADDED" | "STOPPED" | "CHANGED" | "CONTINUED";
export interface MedReconItem {
  name: string;
  change: MedChange;
  reason_documented: boolean;
  flagged: boolean;
  note: string | null;
}
export interface DischargeSummary {
  patient_id: string;
  demographics: SourcedField;
  admission_date: SourcedField;
  discharge_date: SourcedField;
  principal_diagnosis: SourcedField;
  secondary_diagnoses: SourcedField[];
  hospital_course: SourcedField;
  procedures: SourcedField[];
  discharge_medications: MedicationEntry[];
  medication_reconciliation: { items: MedReconItem[] };
  allergies: SourcedField;
  follow_up: SourcedField;
  pending_results: SourcedField[];
  discharge_condition: SourcedField;
  conflicts: Conflict[];
  escalations: Escalation[];
}

export interface RunResult {
  patient_id: string;
  status: string;
  steps: number;
  max_steps: number;
  backend: string;
  model?: string;
  draft_markdown: string;
  summary: DischargeSummary;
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

export interface NodeStyle {
  label: string;
  dot: string; // tailwind bg for the timeline dot
  text: string; // tailwind text color
  ring: string; // tailwind ring color
}

const STYLES: Record<string, NodeStyle> = {
  supervisor: { label: "Supervisor", dot: "bg-blue-600", text: "text-blue-700", ring: "ring-blue-100" },
  extractor: { label: "Extraction", dot: "bg-sky-500", text: "text-sky-700", ring: "ring-sky-100" },
  verifier: { label: "Verifier · No-Fabrication Gate", dot: "bg-violet-500", text: "text-violet-700", ring: "ring-violet-100" },
  reconciler: { label: "Medication Reconciliation", dot: "bg-teal-500", text: "text-teal-700", ring: "ring-teal-100" },
  tools: { label: "Drug-Interaction Tool", dot: "bg-emerald-500", text: "text-emerald-700", ring: "ring-emerald-100" },
  escalate: { label: "Clinician Escalation", dot: "bg-red-500", text: "text-red-700", ring: "ring-red-100" },
  composer: { label: "Drafting", dot: "bg-indigo-500", text: "text-indigo-700", ring: "ring-indigo-100" },
};

const FALLBACK: NodeStyle = { label: "Node", dot: "bg-slate-400", text: "text-slate-600", ring: "ring-slate-100" };

export function nodeStyle(node: string): NodeStyle {
  return STYLES[node] ?? FALLBACK;
}

/** Safety-critical moments get amber/red emphasis in the timeline. */
export function stepSeverity(node: string, action: string, result: string): "critical" | "warn" | "normal" {
  if (node === "escalate") return "critical";
  const blob = `${action} ${result}`.toLowerCase();
  if (blob.includes("conflict")) return "critical";
  if (blob.includes("interaction") || blob.includes("flag") || blob.includes("downgraded") || blob.includes("dropped"))
    return "warn";
  return "normal";
}

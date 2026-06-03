export interface NodeStyle {
  color: string; // hex for the rail dot / accents (dynamic -> inline style)
  label: string; // short team label
  team: string;
}

const STYLES: Record<string, NodeStyle> = {
  supervisor: { color: "#3df58b", label: "SUPERVISOR", team: "routing" },
  extractor: { color: "#39d0ff", label: "EXTRACTION", team: "extraction" },
  verifier: { color: "#ffb020", label: "VERIFY·GATE", team: "clinical_reconciliation" },
  reconciler: { color: "#7dffbb", label: "RECONCILE", team: "clinical_reconciliation" },
  tools: { color: "#3df58b", label: "TOOLS", team: "clinical_reconciliation" },
  escalate: { color: "#ff3b5c", label: "ESCALATE", team: "clinical_reconciliation" },
  composer: { color: "#7dffbb", label: "DRAFTING", team: "drafting" },
};

const FALLBACK: NodeStyle = { color: "#5f7a6c", label: "NODE", team: "—" };

export function nodeStyle(node: string): NodeStyle {
  return STYLES[node] ?? FALLBACK;
}

/** Steps that represent a safety-critical moment get extra emphasis in the console. */
export function isCriticalStep(node: string, action: string, result: string): boolean {
  if (node === "escalate") return true;
  const blob = `${action} ${result}`.toLowerCase();
  return blob.includes("conflict") || blob.includes("interaction") || blob.includes("flag");
}

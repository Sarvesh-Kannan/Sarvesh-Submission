"use client";

import { RunStatus } from "@/lib/types";

interface Props {
  patients: string[];
  selected: string;
  onSelect: (p: string) => void;
  useVision: boolean;
  onVision: (v: boolean) => void;
  maxSteps: number;
  onMaxSteps: (n: number) => void;
  onRun: () => void;
  status: RunStatus;
  backend?: string;
  model?: string;
}

function StatusPill({ status }: { status: RunStatus }) {
  const map: Record<RunStatus, { c: string; t: string }> = {
    idle: { c: "#5f7a6c", t: "idle" },
    streaming: { c: "#39d0ff", t: "running" },
    done: { c: "#3df58b", t: "complete" },
    error: { c: "#ff3b5c", t: "error" },
  };
  const { c, t } = map[status];
  return (
    <span className="flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider" style={{ color: c }}>
      <span className={`h-1.5 w-1.5 rounded-full ${status === "streaming" ? "pulse-dot" : ""}`} style={{ background: c, boxShadow: `0 0 8px ${c}` }} />
      {t}
    </span>
  );
}

export function Controls(p: Props) {
  const running = p.status === "streaming";
  return (
    <header className="flex flex-wrap items-center justify-between gap-4 border-b border-line bg-black/50 px-5 py-3 backdrop-blur-md">
      {/* wordmark */}
      <div className="flex items-center gap-3">
        <svg width="30" height="22" viewBox="0 0 120 26" aria-hidden>
          <path
            d="M0,13 L26,13 L31,4 L36,22 L41,13 L120,13"
            fill="none"
            stroke="#3df58b"
            strokeWidth="2"
            style={{ filter: "drop-shadow(0 0 5px rgba(61,245,139,0.7))" }}
          />
        </svg>
        <div>
          <div className="font-mono text-[15px] font-semibold tracking-wide text-vital glow-text">
            DISCHARGE<span className="text-mut">//</span>AGENT
          </div>
          <div className="label">clinical vitals terminal · zero-fabrication</div>
        </div>
      </div>

      {/* controls */}
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2">
          <span className="label">patient</span>
          <select
            value={p.selected}
            onChange={(e) => p.onSelect(e.target.value)}
            disabled={running}
            className="rounded-md border border-line bg-panel px-2.5 py-1.5 font-mono text-[12px] text-vital outline-none focus:border-vital/50 disabled:opacity-50"
          >
            {p.patients.length === 0 && <option value="">— no patients —</option>}
            {p.patients.map((pt) => (
              <option key={pt} value={pt}>
                {pt}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-center gap-2">
          <span className="label">cap</span>
          <input
            type="number"
            min={1}
            max={40}
            value={p.maxSteps}
            onChange={(e) => p.onMaxSteps(Math.max(1, Number(e.target.value) || 15))}
            disabled={running}
            className="w-16 rounded-md border border-line bg-panel px-2 py-1.5 font-mono text-[12px] text-[#cfeede] outline-none focus:border-vital/50 disabled:opacity-50"
          />
        </label>

        <button
          type="button"
          onClick={() => p.onVision(!p.useVision)}
          disabled={running}
          className={`group flex items-center gap-2 rounded-md border px-2.5 py-1.5 font-mono text-[11px] uppercase tracking-wider transition disabled:opacity-50 ${
            p.useVision ? "border-info/50 bg-info/10 text-info" : "border-line bg-panel text-mut"
          }`}
          title="Read the scanned PDF with the vision model (slower, uses API quota). Off = fast text extraction."
        >
          <span className={`h-1.5 w-1.5 rounded-full ${p.useVision ? "bg-info" : "bg-mut"}`} />
          vision
        </button>

        <button
          type="button"
          onClick={p.onRun}
          disabled={running || !p.selected}
          className="relative overflow-hidden rounded-md border border-vital/60 bg-vital/15 px-5 py-1.5 font-mono text-[12px] font-semibold uppercase tracking-wider text-vital shadow-vital transition hover:bg-vital/25 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {running ? "running…" : "▸ run agent"}
        </button>
      </div>

      {/* status + backend */}
      <div className="flex items-center gap-4">
        <div className="text-right">
          <div className="label">engine</div>
          <div className="font-mono text-[11px] text-[#9fd9bd]">
            {p.backend ? `${p.backend}${p.model ? " · " + p.model : ""}` : "—"}
          </div>
        </div>
        <StatusPill status={p.status} />
      </div>
    </header>
  );
}

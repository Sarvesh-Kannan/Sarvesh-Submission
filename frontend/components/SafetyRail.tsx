"use client";

import { RunResult, RunStatus } from "@/lib/types";

function Stat({
  label,
  value,
  color,
  pulse,
}: {
  label: string;
  value: string | number;
  color: string;
  pulse?: boolean;
}) {
  return (
    <div className="rounded-md border border-line bg-black/40 px-3 py-2">
      <div className="label">{label}</div>
      <div
        className={`mt-0.5 font-mono text-lg font-semibold ${pulse ? "pulse-dot" : ""}`}
        style={{ color }}
      >
        {value}
      </div>
    </div>
  );
}

const STATUS_COLOR: Record<string, string> = {
  COMPLETED: "#3df58b",
  RUNNING: "#39d0ff",
  STOPPED_STEP_CAP: "#ffb020",
};

export function SafetyRail({ result, status }: { result: RunResult | null; status: RunStatus }) {
  const nConflicts = result?.conflicts.length ?? 0;
  const nEsc = result?.escalations.length ?? 0;
  const runStatus = result?.status ?? (status === "streaming" ? "RUNNING" : "—");
  const statusColor = STATUS_COLOR[runStatus] ?? "#5f7a6c";

  return (
    <div className="rounded-lg border border-line bg-panel/70 p-3 backdrop-blur-sm">
      <div className="mb-2 flex items-center gap-2 px-1">
        <span className="h-1.5 w-1.5 rounded-full bg-vital shadow-vital" />
        <span className="label">guardrail vitals · no fabrication · hard step cap</span>
      </div>
      <div className="grid grid-cols-4 gap-2">
        <Stat label="status" value={runStatus} color={statusColor} />
        <Stat
          label="steps / cap"
          value={result ? `${result.steps}/${result.max_steps}` : "—"}
          color="#7dffbb"
        />
        <Stat label="conflicts" value={nConflicts} color={nConflicts ? "#ffb020" : "#5f7a6c"} pulse={nConflicts > 0} />
        <Stat label="escalations" value={nEsc} color={nEsc ? "#ff3b5c" : "#5f7a6c"} pulse={nEsc > 0} />
      </div>

      {result && (nConflicts > 0 || nEsc > 0) && (
        <div className="mt-3 space-y-1.5">
          {result.conflicts.map((c, i) => (
            <div
              key={`c-${i}`}
              className="flex items-start gap-2 rounded-md border border-warn/30 bg-warn/[0.07] px-2.5 py-1.5"
            >
              <span className="mt-0.5 font-mono text-[9px] font-bold tracking-wider text-warn">
                CONFLICT
              </span>
              <div className="min-w-0">
                <div className="font-mono text-[11px] text-warn-soft">{c.field}</div>
                <div className="truncate text-[11px] text-mut">
                  {c.sources.map((s) => s.value).join("  ·  ")}
                </div>
              </div>
            </div>
          ))}
          {result.escalations.map((e, i) => (
            <div
              key={`e-${i}`}
              className="flex items-start gap-2 rounded-md border border-crit/30 bg-crit/[0.07] px-2.5 py-1.5"
            >
              <span className="mt-0.5 font-mono text-[9px] font-bold tracking-wider text-crit">
                {e.severity}
              </span>
              <div className="min-w-0">
                <div className="font-mono text-[11px] text-crit-soft">{e.category}</div>
                <div className="truncate text-[11px] text-mut">{e.reason}</div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

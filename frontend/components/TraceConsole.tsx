"use client";

import { useEffect, useRef } from "react";
import { RunStatus, TraceRecord } from "@/lib/types";
import { isCriticalStep, nodeStyle } from "@/lib/nodeStyle";

function EcgSweep() {
  return (
    <div className="ecg-track w-24 opacity-80" aria-hidden>
      <svg className="ecg-svg h-full w-full" viewBox="0 0 120 26" preserveAspectRatio="none">
        <path d="M0,13 L18,13 L23,13 L27,4 L31,22 L36,13 L54,13 L59,13 L63,6 L67,20 L72,13 L120,13" />
      </svg>
    </div>
  );
}

export function TraceConsole({
  steps,
  status,
}: {
  steps: TraceRecord[];
  status: RunStatus;
}) {
  const bodyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = bodyRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [steps.length]);

  return (
    <section className="flex min-h-0 flex-col rounded-lg border border-line bg-panel/70 backdrop-blur-sm">
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <div className="flex items-center gap-3">
          <span className="pulse-dot inline-block h-2 w-2 rounded-full bg-vital shadow-vital" />
          <div>
            <div className="font-mono text-[13px] font-semibold tracking-wide text-vital glow-text">
              THE&nbsp;BRAIN
            </div>
            <div className="label">supervisor · live reasoning trace</div>
          </div>
        </div>
        <div className="flex items-center gap-4">
          <span className="label">
            {steps.length.toString().padStart(2, "0")} steps
          </span>
          {status === "streaming" && <EcgSweep />}
        </div>
      </header>

      <div ref={bodyRef} className="scroll-vital min-h-0 flex-1 overflow-y-auto px-4 py-3 font-mono text-[12.5px] leading-relaxed">
        {steps.length === 0 && (
          <div className="flex h-full items-center justify-center text-center">
            <p className="max-w-xs text-mut">
              <span className="text-vital/70">◦</span> awaiting dispatch
              <br />
              <span className="text-[11px]">select a patient and run the agent</span>
              {status === "streaming" && <span className="caret" />}
            </p>
          </div>
        )}

        {steps.map((s, i) => {
          const st = nodeStyle(s.node);
          const critical = isCriticalStep(s.node, s.action, s.result);
          return (
            <div key={i} className="logline group mb-2.5 flex gap-3">
              <div className="flex flex-col items-center pt-1">
                <span
                  className="h-2 w-2 rounded-full"
                  style={{ background: st.color, boxShadow: `0 0 8px ${st.color}` }}
                />
                {i < steps.length - 1 && <span className="mt-1 w-px flex-1 bg-line" />}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-mut">[{s.step.toString().padStart(2, "0")}]</span>
                  <span
                    className="rounded px-1.5 py-0.5 text-[10px] font-semibold tracking-wider"
                    style={{
                      color: st.color,
                      background: `${st.color}14`,
                      border: `1px solid ${st.color}33`,
                    }}
                  >
                    {st.label}
                  </span>
                  <span className="truncate text-[#bfe9d3]">{s.action}</span>
                  {critical && (
                    <span className="rounded bg-crit/15 px-1.5 py-0.5 text-[9px] font-bold tracking-wider text-crit">
                      SAFETY
                    </span>
                  )}
                </div>
                <div className="mt-0.5 pl-1 text-[11.5px] text-mut">
                  <span className="text-vital/60">↳ </span>
                  {s.reasoning}
                </div>
                <div className="pl-1 text-[11.5px]">
                  <span className="text-mut">= </span>
                  <span style={{ color: critical ? "#ff7d93" : "#86c9a4" }}>{s.result}</span>
                </div>
              </div>
            </div>
          );
        })}

        {status === "streaming" && steps.length > 0 && (
          <div className="pl-5 text-vital">
            <span className="caret" />
          </div>
        )}
      </div>
    </section>
  );
}

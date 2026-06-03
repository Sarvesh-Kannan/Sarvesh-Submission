"use client";

import { useEffect, useRef } from "react";
import { RunStatus, TraceRecord } from "@/lib/types";
import { nodeStyle, stepSeverity } from "@/lib/nodeStyle";

interface Props {
  open: boolean;
  steps: TraceRecord[];
  status: RunStatus;
  onClose: () => void;
}

export function TraceDrawer({ open, steps, status, onClose }: Props) {
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (open) bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [steps.length, open]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    if (open) window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Agent step trace">
      <div className="absolute inset-0 bg-slate-900/20 backdrop-blur-[1px]" onClick={onClose} aria-hidden />
      <aside className="absolute right-0 top-0 flex h-full w-full max-w-[440px] animate-slide-in-right flex-col border-l border-slate-200 bg-white shadow-lift">
        {/* header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              Agent Step Trace
              {status === "streaming" && (
                <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-600">
                  <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" /> live
                </span>
              )}
            </div>
            <div className="text-[11px] text-slate-500">reasoning → action → result · observability for evaluators</div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close trace"
            className="grid h-8 w-8 place-items-center rounded-lg text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
              <path d="M6 6l12 12M18 6 6 18" />
            </svg>
          </button>
        </div>

        {/* timeline */}
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {steps.length === 0 ? (
            <div className="grid h-full place-items-center text-center">
              <p className="max-w-[240px] text-[13px] text-slate-400">
                Run the agent to watch it plan, extract, verify, reconcile, call tools, and escalate — step by step.
              </p>
            </div>
          ) : (
            <ol className="relative">
              {steps.map((rec, i) => {
                const ns = nodeStyle(rec.node);
                const sev = stepSeverity(rec.node, rec.action, rec.result);
                const isLast = i === steps.length - 1;
                return (
                  <li key={i} className="relative flex gap-3 pb-4">
                    {/* rail */}
                    <div className="relative flex w-4 flex-col items-center">
                      <span className={`z-10 mt-1 h-3 w-3 rounded-full ${ns.dot} ring-4 ${ns.ring}`} />
                      {!isLast && <span className="absolute top-4 h-[calc(100%-0.5rem)] w-px bg-slate-200" />}
                    </div>
                    {/* content */}
                    <div
                      className={`min-w-0 flex-1 rounded-lg border p-2.5 ${
                        sev === "critical"
                          ? "border-red-200 bg-red-50/60"
                          : sev === "warn"
                          ? "border-amber-200 bg-amber-50/50"
                          : "border-slate-200 bg-white"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className={`text-[12px] font-semibold ${ns.text}`}>{ns.label}</span>
                        <span className="font-mono text-[10px] text-slate-400">#{rec.step}</span>
                      </div>
                      <div className="mt-0.5 font-mono text-[11px] text-slate-500">{rec.action}</div>
                      {rec.reasoning && (
                        <p className="mt-1 text-[12px] leading-snug text-slate-600">{rec.reasoning}</p>
                      )}
                      {rec.result && (
                        <p
                          className={`mt-1 text-[12px] font-medium leading-snug ${
                            sev === "critical" ? "text-red-700" : sev === "warn" ? "text-amber-700" : "text-slate-800"
                          }`}
                        >
                          → {rec.result}
                        </p>
                      )}
                    </div>
                  </li>
                );
              })}
              <div ref={bottomRef} />
            </ol>
          )}
        </div>

        <div className="border-t border-slate-200 px-5 py-2.5 text-[11px] text-slate-400">
          {steps.length} steps · status: <span className="font-medium text-slate-600">{status}</span>
        </div>
      </aside>
    </div>
  );
}

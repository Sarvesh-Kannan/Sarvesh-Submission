"use client";

interface HeaderProps {
  backend?: string;
  model?: string;
  stepCount: number;
  streaming: boolean;
  drawerOpen: boolean;
  onToggleDrawer: () => void;
}

function backendDot(backend?: string) {
  if (backend === "gemini") return "bg-blue-500";
  if (backend === "anthropic") return "bg-amber-500";
  return "bg-slate-400";
}

export function Header({ backend, model, stepCount, streaming, drawerOpen, onToggleDrawer }: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-[1560px] items-center gap-4 px-4 py-3 lg:px-6">
        <div className="flex items-center gap-3">
          <div className="grid h-9 w-9 place-items-center rounded-lg bg-brand text-white shadow-sm">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12h4l2 5 4-12 2 7h6" />
            </svg>
          </div>
          <div className="leading-tight">
            <div className="text-[15px] font-semibold tracking-tight text-slate-900">
              Discharge Summary Agent
            </div>
            <div className="text-[11px] text-slate-500">
              Clinical drafting · zero-fabrication guardrail
            </div>
          </div>
        </div>

        <div className="ml-auto flex items-center gap-2.5">
          {backend && (
            <span className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 sm:inline-flex">
              <span className={`h-1.5 w-1.5 rounded-full ${backendDot(backend)}`} />
              <span className="uppercase tracking-wide">{backend}</span>
              {model && <span className="text-slate-400">· {model}</span>}
            </span>
          )}

          <button
            type="button"
            onClick={onToggleDrawer}
            aria-pressed={drawerOpen}
            aria-label="Toggle agent step trace"
            className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[13px] font-medium transition ${
              drawerOpen
                ? "border-brand/30 bg-brand-soft text-brand-dark"
                : "border-slate-200 bg-white text-slate-700 hover:border-slate-300 hover:bg-slate-50"
            }`}
          >
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12h3l2-7 4 14 2-7h7" />
            </svg>
            Agent Trace
            {stepCount > 0 && (
              <span className="rounded-full bg-slate-900 px-1.5 py-0.5 text-[10px] font-semibold leading-none text-white">
                {stepCount}
              </span>
            )}
            {streaming && <span className="h-3.5 w-3.5 rounded-full border-2 border-brand/30 border-t-brand spin" />}
          </button>
        </div>
      </div>
    </header>
  );
}

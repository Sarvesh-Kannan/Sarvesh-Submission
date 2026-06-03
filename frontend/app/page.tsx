"use client";

import { useEffect, useState } from "react";
import { Controls } from "@/components/Controls";
import { TraceConsole } from "@/components/TraceConsole";
import { DraftView } from "@/components/DraftView";
import { SafetyRail } from "@/components/SafetyRail";
import { useTraceStream } from "@/lib/useTraceStream";
import { API_BASE } from "@/lib/types";

export default function Home() {
  const [patients, setPatients] = useState<string[]>([]);
  const [selected, setSelected] = useState("");
  const [useVision, setUseVision] = useState(false);
  const [maxSteps, setMaxSteps] = useState(15);
  const [health, setHealth] = useState<{ backend: string; model: string } | null>(null);

  const { status, steps, result, error, meta, run } = useTraceStream();

  useEffect(() => {
    fetch(`${API_BASE}/api/patients`)
      .then((r) => r.json())
      .then((d) => {
        setPatients(d.patients || []);
        setSelected((s) => s || d.patients?.[0] || "");
      })
      .catch(() => setPatients([]));
    fetch(`${API_BASE}/api/health`)
      .then((r) => r.json())
      .then((d) => setHealth({ backend: d.backend, model: d.model }))
      .catch(() => setHealth(null));
  }, []);

  const backend = meta?.backend ?? health?.backend;
  const model = meta?.model ?? health?.model;

  return (
    <main className="flex h-screen flex-col">
      <Controls
        patients={patients}
        selected={selected}
        onSelect={setSelected}
        useVision={useVision}
        onVision={setUseVision}
        maxSteps={maxSteps}
        onMaxSteps={setMaxSteps}
        onRun={() => selected && run(selected, { useVision, maxSteps })}
        status={status}
        backend={backend}
        model={model}
      />

      {error && (
        <div className="flex items-center gap-2 border-b border-crit/30 bg-crit/10 px-5 py-2 font-mono text-[12px] text-crit-soft">
          <span className="font-bold">ERROR</span> {error}
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-2">
        {/* LEFT — the brain */}
        <TraceConsole steps={steps} status={status} />

        {/* RIGHT — guardrails + output */}
        <div className="flex min-h-0 flex-col gap-4">
          <SafetyRail result={result} status={status} />
          <div className="min-h-0 flex-1">
            <DraftView result={result} status={status} />
          </div>
        </div>
      </div>
    </main>
  );
}

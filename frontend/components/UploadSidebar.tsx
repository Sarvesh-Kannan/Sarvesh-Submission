"use client";

import { useRef, useState } from "react";

export interface SourceDoc {
  name: string;
  status: "Uploaded" | "Processed" | "Sample" | "Processing";
}

interface Props {
  docs: SourceDoc[];
  onFiles: (files: File[]) => void;
  onUseSample: () => void;
  onGenerate: () => void;
  onClear: () => void;
  canGenerate: boolean;
  streaming: boolean;
  uploading: boolean;
  isUpload: boolean;
  useVision: boolean;
  setUseVision: (b: boolean) => void;
  maxSteps: number;
  setMaxSteps: (n: number) => void;
  maxPages: number | null;
  setMaxPages: (n: number | null) => void;
  error?: string | null;
}

function statusChip(status: SourceDoc["status"]) {
  switch (status) {
    case "Processed":
      return "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200";
    case "Sample":
      return "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200";
    case "Processing":
      return "bg-amber-50 text-amber-700 ring-1 ring-amber-200";
    default:
      return "bg-blue-50 text-blue-700 ring-1 ring-blue-200";
  }
}

export function UploadSidebar(p: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);

  function pick(files: FileList | null) {
    if (!files) return;
    const pdfs = Array.from(files).filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (pdfs.length) p.onFiles(pdfs);
  }

  return (
    <div className="flex flex-col gap-4">
      {/* ingestion card */}
      <section className="card p-4" aria-label="Source documents">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-sm font-semibold text-slate-900">Source Documents</h2>
          {p.docs.length > 0 && (
            <button onClick={p.onClear} className="text-[11px] font-medium text-slate-400 hover:text-slate-600">
              Clear
            </button>
          )}
        </div>

        <div
          role="button"
          tabIndex={0}
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && inputRef.current?.click()}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            pick(e.dataTransfer.files);
          }}
          className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-7 text-center transition ${
            drag ? "border-brand bg-brand-soft" : "border-slate-300 bg-slate-50 hover:border-brand/60 hover:bg-brand-soft/60"
          }`}
        >
          <div className="grid h-10 w-10 place-items-center rounded-full bg-white text-brand shadow-card">
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M12 16V4m0 0L8 8m4-4 4 4" />
              <path d="M4 16v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
            </svg>
          </div>
          <div className="text-[13px] font-medium text-slate-700">
            {p.uploading ? "Uploading…" : "Drop PDF files here"}
          </div>
          <div className="text-[11px] text-slate-400">or click to browse · multiple allowed</div>
          <input
            ref={inputRef}
            type="file"
            accept="application/pdf,.pdf"
            multiple
            className="hidden"
            onChange={(e) => pick(e.target.files)}
          />
        </div>

        <button
          onClick={p.onUseSample}
          className="mt-2 w-full rounded-lg px-2 py-1.5 text-[12px] font-medium text-brand-dark hover:bg-brand-soft"
        >
          Or load the bundled sample chart (patient_2)
        </button>

        {p.error && (
          <p className="mt-2 rounded-lg bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700 ring-1 ring-red-200">
            {p.error}
          </p>
        )}

        {/* ingested list */}
        {p.docs.length > 0 && (
          <ul className="mt-3 space-y-1.5">
            {p.docs.map((d, i) => (
              <li key={`${d.name}-${i}`} className="flex items-center gap-2.5 rounded-lg border border-slate-200 bg-white px-2.5 py-2">
                <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-red-500" fill="none" stroke="currentColor" strokeWidth="1.8">
                  <path d="M7 3h7l5 5v13a0 0 0 0 1 0 0H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
                  <path d="M14 3v5h5" />
                </svg>
                <span className="min-w-0 flex-1 truncate text-[12px] text-slate-700" title={d.name}>
                  {d.name}
                </span>
                <span className={`chip ${statusChip(d.status)}`}>{d.status}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* run options */}
      <section className="card p-4" aria-label="Run options">
        <h2 className="mb-3 text-sm font-semibold text-slate-900">Run Options</h2>

        <label className="flex items-center justify-between py-1.5">
          <span className="text-[13px] text-slate-700">Read PDFs with vision</span>
          <button
            role="switch"
            aria-checked={p.useVision}
            onClick={() => p.setUseVision(!p.useVision)}
            className={`relative h-5 w-9 rounded-full transition ${p.useVision ? "bg-brand" : "bg-slate-300"}`}
          >
            <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${p.useVision ? "left-[18px]" : "left-0.5"}`} />
          </button>
        </label>
        <p className="-mt-0.5 mb-2 text-[11px] text-slate-400">
          {p.isUpload ? "Uploaded scans need vision to be read." : "Sample uses pre-extracted text (no vision needed)."}
        </p>

        {p.useVision && (
          <label className="mt-1 flex items-center justify-between py-1.5">
            <span className="text-[13px] text-slate-700">Max pages (cost cap)</span>
            <input
              type="number"
              min={1}
              placeholder="all"
              value={p.maxPages ?? ""}
              onChange={(e) => p.setMaxPages(e.target.value ? Number(e.target.value) : null)}
              className="w-20 rounded-md border border-slate-300 px-2 py-1 text-right text-[13px] focus:border-brand focus:outline-none"
            />
          </label>
        )}

        <label className="flex items-center justify-between py-1.5">
          <span className="text-[13px] text-slate-700">Max agent steps</span>
          <input
            type="number"
            min={1}
            value={p.maxSteps}
            onChange={(e) => p.setMaxSteps(Math.max(1, Number(e.target.value) || 15))}
            className="w-20 rounded-md border border-slate-300 px-2 py-1 text-right text-[13px] focus:border-brand focus:outline-none"
          />
        </label>
      </section>

      <button
        onClick={p.onGenerate}
        disabled={!p.canGenerate || p.streaming}
        className="inline-flex items-center justify-center gap-2 rounded-xl bg-brand px-4 py-3 text-[14px] font-semibold text-white shadow-sm transition hover:bg-brand-dark disabled:cursor-not-allowed disabled:opacity-50"
      >
        {p.streaming ? (
          <>
            <span className="h-4 w-4 rounded-full border-2 border-white/40 border-t-white spin" />
            Generating…
          </>
        ) : (
          <>
            <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M5 12h14M13 6l6 6-6 6" />
            </svg>
            Generate Discharge Summary
          </>
        )}
      </button>
      <p className="-mt-1 px-1 text-center text-[11px] text-slate-400">
        Output is a <span className="font-semibold text-slate-500">draft for clinician review</span> — never auto-finalized.
      </p>
    </div>
  );
}

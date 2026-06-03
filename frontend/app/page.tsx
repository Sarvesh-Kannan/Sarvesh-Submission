"use client";

import { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { SourceDoc, UploadSidebar } from "@/components/UploadSidebar";
import { SummaryView } from "@/components/SummaryView";
import { TraceDrawer } from "@/components/TraceDrawer";
import { useTraceStream } from "@/lib/useTraceStream";
import { fetchHealth, uploadFiles } from "@/lib/api";

const SAMPLE_ID = "patient_2";

export default function Home() {
  const [patientId, setPatientId] = useState<string | null>(null);
  const [docs, setDocs] = useState<SourceDoc[]>([]);
  const [isUpload, setIsUpload] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const [useVision, setUseVision] = useState(false);
  const [maxSteps, setMaxSteps] = useState(15);
  const [maxPages, setMaxPages] = useState<number | null>(12);

  const [drawerOpen, setDrawerOpen] = useState(false);
  const [health, setHealth] = useState<{ backend: string; model: string } | null>(null);

  const { status, steps, result, error, meta, run, reset } = useTraceStream();

  useEffect(() => {
    fetchHealth().then(setHealth);
  }, []);

  const backend = meta?.backend ?? health?.backend;
  const model = meta?.model ?? health?.model;
  const streaming = status === "streaming";

  async function handleFiles(files: File[]) {
    reset(); // abort any in-flight run + clear the previous result
    setUploading(true);
    setUploadError(null);
    try {
      const res = await uploadFiles(files);
      setPatientId(res.patient_id);
      setIsUpload(true);
      setUseVision(true); // uploaded scans need vision to be read
      setDocs(res.files.map((name) => ({ name, status: "Processed" as const })));
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : "Upload failed. Is the API running?");
    } finally {
      setUploading(false);
    }
  }

  function handleUseSample() {
    reset();
    setPatientId(SAMPLE_ID);
    setIsUpload(false);
    setUseVision(false);
    setUploadError(null);
    setDocs([{ name: "patient_2 — bundled clinical chart", status: "Sample" }]);
  }

  function handleClear() {
    reset();
    setPatientId(null);
    setDocs([]);
    setIsUpload(false);
    setUploadError(null);
  }

  function handleGenerate() {
    if (!patientId) return;
    setDrawerOpen(true); // surface the live trace for evaluators
    run(patientId, { useVision, maxSteps, maxPages: useVision ? maxPages : null });
  }

  return (
    <div className="min-h-screen">
      <Header
        backend={backend}
        model={model}
        stepCount={steps.length}
        streaming={streaming}
        drawerOpen={drawerOpen}
        onToggleDrawer={() => setDrawerOpen((o) => !o)}
      />

      {error && (
        <div className="border-b border-red-200 bg-red-50 px-4 py-2 text-center text-[13px] text-red-700 lg:px-6">
          <span className="font-semibold">Connection error:</span> {error}
        </div>
      )}

      <div className="mx-auto flex max-w-[1560px] flex-col gap-5 px-4 py-6 lg:flex-row lg:px-6">
        <aside className="w-full shrink-0 lg:w-[330px]">
          <div className="lg:sticky lg:top-[76px]">
            <UploadSidebar
              docs={docs}
              onFiles={handleFiles}
              onUseSample={handleUseSample}
              onClear={handleClear}
              onGenerate={handleGenerate}
              canGenerate={!!patientId}
              streaming={streaming}
              uploading={uploading}
              isUpload={isUpload}
              useVision={useVision}
              setUseVision={setUseVision}
              maxSteps={maxSteps}
              setMaxSteps={setMaxSteps}
              maxPages={maxPages}
              setMaxPages={setMaxPages}
              error={uploadError}
            />
          </div>
        </aside>

        <main className="min-w-0 flex-1">
          <SummaryView result={result} status={status} steps={steps} />
        </main>
      </div>

      <TraceDrawer open={drawerOpen} steps={steps} status={status} onClose={() => setDrawerOpen(false)} />
    </div>
  );
}

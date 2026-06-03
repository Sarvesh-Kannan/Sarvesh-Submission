"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_BASE, RunResult, RunStatus, StreamEvent, TraceRecord } from "./types";

export interface RunOptions {
  useVision: boolean;
  maxSteps: number;
  maxPages?: number | null;
}

/**
 * Consumes the backend's /api/stream_trace SSE endpoint. Each `step` event appends
 * a trace record (the agent thinking live); the `complete` event delivers the
 * assembled draft. EventSource is closed on complete/error so it never auto-reconnects
 * (which would re-run the agent).
 */
export function useTraceStream() {
  const [status, setStatus] = useState<RunStatus>("idle");
  const [steps, setSteps] = useState<TraceRecord[]>([]);
  const [result, setResult] = useState<RunResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [meta, setMeta] = useState<{ backend: string; model: string } | null>(null);
  const esRef = useRef<EventSource | null>(null);

  const stop = useCallback(() => {
    esRef.current?.close();
    esRef.current = null;
  }, []);

  const run = useCallback(
    (patientId: string, opts: RunOptions) => {
      stop();
      setSteps([]);
      setResult(null);
      setError(null);
      setMeta(null);
      setStatus("streaming");

      const params = new URLSearchParams({
        patient_id: patientId,
        use_vision: String(opts.useVision),
        max_steps: String(opts.maxSteps),
      });
      if (opts.maxPages) params.set("max_pages", String(opts.maxPages));
      const es = new EventSource(`${API_BASE}/api/stream_trace?${params.toString()}`);
      esRef.current = es;

      es.onmessage = (ev) => {
        let event: StreamEvent;
        try {
          event = JSON.parse(ev.data);
        } catch {
          return;
        }
        if (event.type === "start") {
          setMeta({ backend: event.backend, model: event.model });
        } else if (event.type === "step") {
          setSteps((prev) => [...prev, event.record]);
        } else if (event.type === "complete") {
          setResult(event.result);
          setStatus("done");
          stop();
        } else if (event.type === "error") {
          setError(event.message);
          setStatus("error");
          stop();
        }
      };

      es.onerror = () => {
        // Normal end-of-stream also surfaces here; only treat as error if unfinished.
        setStatus((s) => {
          if (s === "streaming") {
            setError("connection lost — is the API running on " + API_BASE + " ?");
            stop();
            return "error";
          }
          return s;
        });
      };
    },
    [stop],
  );

  // Clear everything AND tear down any in-flight stream (used when the user
  // switches patient / clears, so a late `complete` can't repopulate the view).
  const reset = useCallback(() => {
    stop();
    setStatus("idle");
    setSteps([]);
    setResult(null);
    setError(null);
    setMeta(null);
  }, [stop]);

  // Close the SSE connection if the component unmounts mid-stream.
  useEffect(() => () => stop(), [stop]);

  return { status, steps, result, error, meta, run, stop, reset };
}

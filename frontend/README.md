# Discharge//Agent — Web UI (Phase 3)

A Next.js 14 (App Router, React, TypeScript, Tailwind) **Clinical Vitals Terminal**:
a pure-black ops console with vibrant ECG-green, a live supervisor-trace console on
the left and the generated discharge summary on the right — with `MISSING/PENDING`
fields and conflicts highlighted to prove the no-fabrication guardrails.

## Run (two terminals)

**1. Backend** (from the repo root — Phase 2 API):
```bash
# real Gemini extraction (needs GEMINI_API_KEY in .env):
uvicorn app.api.main:app --reload --port 8000
# or fully offline / deterministic (no key, all fields MISSING, conflicts still shown):
LLM_BACKEND=mock uvicorn app.api.main:app --port 8000
```

**2. Frontend** (from `frontend/`):
```bash
cp .env.local.example .env.local   # NEXT_PUBLIC_API_BASE=http://localhost:8000
npm install
npm run dev                        # http://localhost:3000
```

Open http://localhost:3000, pick a patient, hit **▸ RUN AGENT**. The left pane streams
the supervisor delegating to its sub-agents live (SSE `/api/stream_trace`); the right
pane renders the draft + a guardrail-vitals strip (status, step-cap, conflicts,
escalations).

## Layout
- **Left — THE BRAIN**: live reasoning trace, colour-coded by sub-agent
  (supervisor / extraction / verify-gate / reconcile / tools / escalate / drafting),
  safety-critical steps badged.
- **Right — THE OUTPUT**: the discharge summary as a clinical document; `MISSING/PENDING`
  fields become pulsing red chips, the conflict section turns amber, escalations are
  listed in the safety strip.

## Stack / design
- Next.js 14 + React 18 + TypeScript, Tailwind v3 + bespoke CSS (ECG sweep, scanlines,
  grain, staggered reveals).
- Fonts: IBM Plex Mono (console) · IBM Plex Sans (UI) · Newsreader (the document).
- SSE via native `EventSource` (`lib/useTraceStream.ts`); closes on completion so it
  never auto-reconnects/re-runs.

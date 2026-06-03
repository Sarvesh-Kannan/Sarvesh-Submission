"use client";

import React from "react";
import { CONFLICT_FLAG, MISSING_FLAG, RunResult, RunStatus } from "@/lib/types";

function escapeReg(s: string) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

const FLAG_RE = new RegExp(`(${escapeReg(MISSING_FLAG)}|${escapeReg(CONFLICT_FLAG)})`, "g");

function boldify(text: string, key: string): React.ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, i) => {
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={`${key}-${i}`} className="font-semibold text-[#eafff4]">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return <React.Fragment key={`${key}-${i}`}>{part}</React.Fragment>;
  });
}

/** Inline highlighter: turns the safety flag strings into pulsing chips. */
function highlight(text: string, key: string): React.ReactNode[] {
  const out: React.ReactNode[] = [];
  text.split(FLAG_RE).forEach((seg, i) => {
    if (seg === MISSING_FLAG) {
      out.push(
        <span
          key={`${key}-m${i}`}
          className="pulse-crit mx-0.5 inline-flex items-center gap-1 rounded border border-crit/40 bg-crit/10 px-2 py-0.5 align-middle font-mono text-[11px] font-semibold tracking-wide text-crit-soft"
        >
          <span className="pulse-dot h-1.5 w-1.5 rounded-full bg-crit" />
          {seg}
        </span>,
      );
    } else if (seg === CONFLICT_FLAG) {
      out.push(
        <span
          key={`${key}-c${i}`}
          className="mx-0.5 inline-flex items-center rounded border border-warn/40 bg-warn/10 px-2 py-0.5 align-middle font-mono text-[11px] font-semibold tracking-wide text-warn"
        >
          {seg}
        </span>,
      );
    } else if (seg) {
      out.push(...boldify(seg, `${key}-t${i}`));
    }
  });
  return out;
}

function renderMarkdown(md: string): React.ReactNode[] {
  const lines = md.split("\n");
  const blocks: React.ReactNode[] = [];
  let list: string[] = [];
  let k = 0;

  const flushList = () => {
    if (!list.length) return;
    const items = [...list];
    list = [];
    blocks.push(
      <ul key={`ul-${k++}`} className="my-2 space-y-1.5">
        {items.map((it, i) => (
          <li key={i} className="flex gap-2 leading-relaxed text-[#cfeede]">
            <span className="mt-2 h-1 w-1 shrink-0 rounded-full bg-vital/50" />
            <span>{highlight(it, `li-${k}-${i}`)}</span>
          </li>
        ))}
      </ul>,
    );
  };

  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (line.startsWith("# ")) {
      flushList();
      blocks.push(
        <h1 key={k++} className="font-serif text-2xl font-semibold tracking-tight text-[#eafff4]">
          {highlight(line.slice(2), `h1-${k}`)}
        </h1>,
      );
    } else if (line.startsWith("## ")) {
      flushList();
      const text = line.slice(3);
      const isConflict = /conflict|⚠/i.test(text);
      const isEsc = /escalation/i.test(text);
      const color = isConflict ? "#ffb020" : isEsc ? "#ff3b5c" : "#3df58b";
      blocks.push(
        <h2
          key={k++}
          className="mt-6 mb-1 flex items-center gap-2 font-mono text-[11px] font-semibold uppercase tracking-[0.18em]"
          style={{ color }}
        >
          <span className="h-px w-5" style={{ background: color }} />
          {highlight(text, `h2-${k}`)}
        </h2>,
      );
    } else if (line.startsWith("> ")) {
      flushList();
      blocks.push(
        <p
          key={k++}
          className="my-3 rounded-md border border-vital/25 bg-vital/[0.06] px-3 py-2 font-mono text-[11px] uppercase tracking-wider text-vital"
        >
          {line.replace(/^>\s*\**/, "").replace(/\**$/, "")}
        </p>,
      );
    } else if (line.startsWith("- ")) {
      list.push(line.slice(2));
    } else if (line.trim() === "") {
      flushList();
    } else {
      flushList();
      blocks.push(
        <p key={k++} className="font-serif text-[15px] leading-relaxed text-[#d4efe1]">
          {highlight(line, `p-${k}`)}
        </p>,
      );
    }
  }
  flushList();
  return blocks;
}

export function DraftView({ result, status }: { result: RunResult | null; status: RunStatus }) {
  return (
    <section className="flex min-h-0 flex-col rounded-lg border border-line bg-panel2/60 backdrop-blur-sm">
      <header className="flex items-center justify-between border-b border-line px-4 py-3">
        <div>
          <div className="font-mono text-[13px] font-semibold tracking-wide text-vital-bright">
            THE&nbsp;OUTPUT
          </div>
          <div className="label">discharge summary · draft for clinician review</div>
        </div>
        {result && (
          <span className="font-mono text-[10px] uppercase tracking-wider text-mut">
            {result.patient_id}
          </span>
        )}
      </header>

      <div className="scroll-vital min-h-0 flex-1 overflow-y-auto px-6 py-5">
        {!result && status !== "streaming" && (
          <div className="flex h-full items-center justify-center text-center text-mut">
            <p className="max-w-xs text-[13px]">
              the generated discharge summary will appear here — with{" "}
              <span className="text-crit-soft">MISSING</span> fields and{" "}
              <span className="text-warn">conflicts</span> highlighted to prove the
              no-fabrication guardrails.
            </p>
          </div>
        )}
        {!result && status === "streaming" && (
          <div className="flex h-full items-center justify-center text-mut">
            <p className="font-mono text-[12px]">
              agent drafting<span className="caret" />
            </p>
          </div>
        )}
        {result && <article className="rise max-w-2xl">{renderMarkdown(result.draft_markdown)}</article>}
      </div>
    </section>
  );
}

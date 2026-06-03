"use client";

import {
  Conflict,
  DischargeSummary,
  Escalation,
  MedReconItem,
  MedicationEntry,
  RunResult,
  RunStatus,
  SourcedField,
  TraceRecord,
} from "@/lib/types";

/* ---------------- small presentational helpers ---------------- */

function MissingBadge() {
  return (
    <span className="chip bg-red-50 text-red-700 ring-1 ring-red-200">
      <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2">
        <path d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      </svg>
      MISSING / PENDING — FLAG FOR REVIEW
    </span>
  );
}

function Field({ field }: { field?: SourcedField }) {
  if (!field || field.status !== "SOURCED" || !field.value) {
    return <MissingBadge />;
  }
  return (
    <span className="text-[14px] leading-relaxed text-slate-900" title={field.source_quote ? `“${field.source_quote}” @ ${field.location ?? ""}` : undefined}>
      {field.value}
    </span>
  );
}

function FieldList({ items }: { items: SourcedField[] }) {
  const sourced = items.filter((f) => f.status === "SOURCED" && f.value);
  if (sourced.length === 0) return <MissingBadge />;
  return (
    <ul className="space-y-1.5">
      {sourced.map((f, i) => (
        <li key={i} className="flex gap-2 text-[14px] text-slate-900">
          <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300" />
          <span title={f.source_quote ? `“${f.source_quote}” @ ${f.location ?? ""}` : undefined}>{f.value}</span>
        </li>
      ))}
    </ul>
  );
}

function Card({ title, children, span2 = false }: { title: string; children: React.ReactNode; span2?: boolean }) {
  return (
    <section className={`card animate-fade-up p-5 ${span2 ? "lg:col-span-2" : ""}`}>
      <h3 className="kicker mb-2.5">{title}</h3>
      {children}
    </section>
  );
}

function humanize(s: string) {
  return s
    .replace(/_/g, " ")
    .replace(/\bvs\b/gi, "vs")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

const changeChip: Record<MedReconItem["change"], string> = {
  ADDED: "bg-blue-50 text-blue-700 ring-1 ring-blue-200",
  STOPPED: "bg-slate-100 text-slate-600 ring-1 ring-slate-200",
  CHANGED: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
  CONTINUED: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

/* ---------------- safety banner ---------------- */

function SafetyBanner({ result }: { result: RunResult }) {
  const nConf = result.conflicts.length;
  const nEsc = result.escalations.length;
  const capHit = result.status === "STOPPED_STEP_CAP";
  const tone = nConf > 0 || nEsc > 0 || capHit ? "alert" : "ok";
  return (
    <div
      className={`card animate-fade-up flex flex-wrap items-center gap-x-6 gap-y-3 border-l-4 p-4 ${
        tone === "alert" ? "border-l-amber-500" : "border-l-emerald-500"
      }`}
    >
      <div className="flex items-center gap-2.5">
        <span className={`chip ${result.status === "COMPLETED" ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-amber-50 text-amber-700 ring-1 ring-amber-200"}`}>
          {result.status.replace(/_/g, " ")}
        </span>
        <span className="chip bg-slate-100 text-slate-600 ring-1 ring-slate-200">DRAFT — clinician review</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-[13px] text-slate-600">
        <Stat label="Conflicts" value={nConf} tone={nConf ? "amber" : "ok"} />
        <Stat label="Escalations" value={nEsc} tone={nEsc ? "red" : "ok"} />
        <Stat label="Agent steps" value={`${result.steps}/${result.max_steps}`} tone="slate" />
      </div>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: string | number; tone: "ok" | "amber" | "red" | "slate" }) {
  const color =
    tone === "amber" ? "text-amber-700" : tone === "red" ? "text-red-700" : tone === "ok" ? "text-emerald-700" : "text-slate-900";
  return (
    <span className="inline-flex items-baseline gap-1.5">
      <span className={`text-[16px] font-semibold tabular-nums ${color}`}>{value}</span>
      <span className="text-[12px] text-slate-400">{label}</span>
    </span>
  );
}

/* ---------------- conflicts & escalations ---------------- */

function Conflicts({ conflicts }: { conflicts: Conflict[] }) {
  if (conflicts.length === 0) return null;
  return (
    <section className="card animate-fade-up border-l-4 border-l-amber-500 p-5 lg:col-span-2">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-amber-800">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
          <path d="M12 9v4m0 4h.01" />
        </svg>
        Conflicts flagged for reconciliation ({conflicts.length})
      </h3>
      <div className="space-y-3">
        {conflicts.map((c, i) => (
          <div key={i} className="rounded-lg bg-amber-50/70 p-3 ring-1 ring-amber-200">
            <div className="mb-1.5 text-[13px] font-semibold text-amber-900">{humanize(c.field)}</div>
            <ul className="space-y-1">
              {c.sources.map((s, j) => (
                <li key={j} className="text-[13px] text-slate-700">
                  <span className="font-medium text-slate-900">{s.value}</span>
                  <span className="text-slate-400"> — “{s.source_quote}” @ {s.location}</span>
                </li>
              ))}
            </ul>
            {c.note && <p className="mt-1.5 text-[12px] italic text-amber-700">{c.note}</p>}
          </div>
        ))}
      </div>
    </section>
  );
}

function severityChip(sev: string) {
  const s = sev.toUpperCase();
  if (s === "HIGH") return "bg-red-50 text-red-700 ring-1 ring-red-200";
  if (s === "MEDIUM") return "bg-amber-50 text-amber-700 ring-1 ring-amber-200";
  return "bg-slate-100 text-slate-600 ring-1 ring-slate-200";
}

function Escalations({ escalations }: { escalations: Escalation[] }) {
  if (escalations.length === 0) return null;
  return (
    <section className="card animate-fade-up border-l-4 border-l-red-500 p-5 lg:col-span-2">
      <h3 className="mb-3 flex items-center gap-2 text-sm font-semibold text-red-800">
        <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2">
          <path d="M12 2a7 7 0 0 0-7 7c0 5-3 6-3 6h20s-3-1-3-6a7 7 0 0 0-7-7Z" />
          <path d="M9 18a3 3 0 0 0 6 0" />
        </svg>
        Escalated to clinician ({escalations.length})
      </h3>
      <div className="space-y-2">
        {escalations.map((e, i) => (
          <div key={i} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-2.5">
            <span className={`chip ${severityChip(e.severity)}`}>{e.severity}</span>
            <span className="chip bg-slate-100 text-slate-600 ring-1 ring-slate-200">{e.category}</span>
            <span className="text-[13px] text-slate-800">{e.reason}</span>
            <span className="ml-auto truncate text-[12px] text-slate-400" title={e.evidence}>
              {e.evidence}
            </span>
          </div>
        ))}
      </div>
    </section>
  );
}

/* ---------------- empty / loading states ---------------- */

function EmptyState() {
  return (
    <div className="card grid place-items-center p-14 text-center">
      <div className="mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
        <svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="1.7">
          <path d="M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
          <path d="M14 3v5h5M9 13h6M9 17h4" />
        </svg>
      </div>
      <h3 className="text-base font-semibold text-slate-900">No discharge summary yet</h3>
      <p className="mt-1 max-w-sm text-[13px] text-slate-500">
        Upload the patient&apos;s source PDFs (admission notes, labs, medication records) or load the bundled sample,
        then press <span className="font-medium text-slate-700">Generate Discharge Summary</span>.
      </p>
    </div>
  );
}

function ReadingState({ steps }: { steps: TraceRecord[] }) {
  const last = steps[steps.length - 1];
  return (
    <div className="card p-6">
      <div className="mb-4 flex items-center gap-3">
        <span className="h-5 w-5 rounded-full border-2 border-brand/30 border-t-brand spin" />
        <div>
          <div className="text-[14px] font-semibold text-slate-900">Agent is reading the chart…</div>
          <div className="text-[12px] text-slate-500">
            {last ? `Step ${last.step}: ${last.action}` : "Planning"} · open Agent Trace to watch it reason
          </div>
        </div>
      </div>
      <div className="space-y-2">
        {[0, 1, 2, 3, 4].map((i) => (
          <div key={i} className="h-3.5 rounded bg-slate-100" style={{ width: `${90 - i * 11}%` }} />
        ))}
      </div>
    </div>
  );
}

/* ---------------- main ---------------- */

interface Props {
  result: RunResult | null;
  status: RunStatus;
  steps: TraceRecord[];
}

export function SummaryView({ result, status, steps }: Props) {
  if (!result) {
    if (status === "streaming") return <ReadingState steps={steps} />;
    return <EmptyState />;
  }

  const s: DischargeSummary = result.summary;
  const meds: MedicationEntry[] = s.discharge_medications;
  const recon: MedReconItem[] = s.medication_reconciliation.items;

  return (
    <div className="space-y-4">
      <SafetyBanner result={result} />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Patient Demographics">
          <div className="space-y-2">
            <Field field={s.demographics} />
            <div className="grid grid-cols-2 gap-3 pt-1">
              <div>
                <div className="text-[11px] text-slate-400">Admission</div>
                <Field field={s.admission_date} />
              </div>
              <div>
                <div className="text-[11px] text-slate-400">Discharge</div>
                <Field field={s.discharge_date} />
              </div>
            </div>
          </div>
        </Card>

        <Card title="Diagnoses">
          <div className="space-y-3">
            <div>
              <div className="text-[11px] text-slate-400">Principal</div>
              <Field field={s.principal_diagnosis} />
            </div>
            <div>
              <div className="mb-1 text-[11px] text-slate-400">Secondary</div>
              <FieldList items={s.secondary_diagnoses} />
            </div>
          </div>
        </Card>

        <Card title="Hospital Course" span2>
          <Field field={s.hospital_course} />
        </Card>

        <Card title="Procedures">
          <FieldList items={s.procedures} />
        </Card>

        <Card title="Discharge Condition">
          <Field field={s.discharge_condition} />
        </Card>

        <Card title="Discharge Medications" span2>
          {meds.length === 0 ? (
            <MissingBadge />
          ) : (
            <div className="overflow-hidden rounded-lg border border-slate-200">
              <table className="w-full text-left text-[13px]">
                <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-400">
                  <tr>
                    <th className="px-3 py-2 font-semibold">Drug</th>
                    <th className="px-3 py-2 font-semibold">Dose</th>
                    <th className="px-3 py-2 font-semibold">Frequency</th>
                    <th className="px-3 py-2 font-semibold">Duration</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {meds.map((m, i) => (
                    <tr key={i} className="text-slate-800">
                      <td className="px-3 py-2 font-medium">{m.name}</td>
                      <td className="px-3 py-2 text-slate-500">{m.dose ?? "—"}</td>
                      <td className="px-3 py-2 text-slate-500">{m.frequency ?? "—"}</td>
                      <td className="px-3 py-2 text-slate-500">{m.duration ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Medication Reconciliation (admission → discharge)" span2>
          {recon.length === 0 ? (
            <MissingBadge />
          ) : (
            <ul className="flex flex-wrap gap-2">
              {recon.map((it, i) => (
                <li
                  key={i}
                  className={`flex items-center gap-2 rounded-lg border px-2.5 py-1.5 ${
                    it.flagged ? "border-amber-200 bg-amber-50/60" : "border-slate-200 bg-white"
                  }`}
                >
                  <span className="text-[13px] font-medium text-slate-800">{it.name}</span>
                  <span className={`chip ${changeChip[it.change]}`}>{it.change}</span>
                  {it.flagged && (
                    <span className="chip bg-amber-100 text-amber-800 ring-1 ring-amber-300">⚠ RECONCILE</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card title="Allergies">
          <Field field={s.allergies} />
        </Card>

        <Card title="Pending Results">
          <FieldList items={s.pending_results} />
        </Card>

        <Card title="Follow-up Instructions" span2>
          <Field field={s.follow_up} />
        </Card>

        <Conflicts conflicts={result.conflicts} />
        <Escalations escalations={result.escalations} />
      </div>
    </div>
  );
}

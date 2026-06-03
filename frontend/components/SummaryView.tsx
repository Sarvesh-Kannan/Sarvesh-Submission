"use client";

import {
  Conflict,
  DischargeSummary,
  Escalation,
  MedReconItem,
  MedicationEntry,
  MISSING_FLAG,
  RunResult,
  RunStatus,
  SourcedField,
  TraceRecord,
} from "@/lib/types";

/* ---------------- primitives ---------------- */

function MissingBadge() {
  return (
    <span className="chip bg-red-50 text-red-700 ring-1 ring-red-200">
      <svg viewBox="0 0 24 24" className="h-3 w-3" fill="none" stroke="currentColor" strokeWidth="2.2">
        <path d="M12 9v4m0 4h.01M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
      </svg>
      {MISSING_FLAG}
    </span>
  );
}

function isSourced(f?: SourcedField): f is SourcedField {
  return !!f && f.status === "SOURCED" && !!f.value;
}

function Field({ field, className = "" }: { field?: SourcedField; className?: string }) {
  if (!isSourced(field)) return <MissingBadge />;
  return (
    <span
      className={`text-slate-900 ${className}`}
      title={field.source_quote ? `“${field.source_quote}” @ ${field.location ?? ""}` : undefined}
    >
      {field.value}
    </span>
  );
}

function FieldList({ items }: { items?: SourcedField[] }) {
  const sourced = (items ?? []).filter(isSourced);
  if (sourced.length === 0) return <MissingBadge />;
  return (
    <ul className="space-y-1.5">
      {sourced.map((f, i) => (
        <li key={i} className="flex gap-2 text-[14px] text-slate-800">
          <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full bg-slate-300" />
          <span title={f.source_quote ? `“${f.source_quote}” @ ${f.location ?? ""}` : undefined}>{f.value}</span>
        </li>
      ))}
    </ul>
  );
}

function Kicker({ children }: { children: React.ReactNode }) {
  return <div className="kicker mb-1">{children}</div>;
}

function GridCard({ title, children, span2 = false }: { title: string; children: React.ReactNode; span2?: boolean }) {
  return (
    <section className={`card p-5 ${span2 ? "lg:col-span-2" : ""}`}>
      <h3 className="mb-3 text-[13px] font-semibold uppercase tracking-wide text-slate-500">{title}</h3>
      {children}
    </section>
  );
}

function humanize(s: string) {
  return s.replace(/_/g, " ").replace(/\bvs\b/gi, "vs").replace(/\b\w/g, (c) => c.toUpperCase());
}

const changeChip: Record<MedReconItem["change"], string> = {
  ADDED: "bg-blue-50 text-blue-700 ring-1 ring-blue-200",
  STOPPED: "bg-slate-100 text-slate-600 ring-1 ring-slate-200",
  CHANGED: "bg-amber-50 text-amber-700 ring-1 ring-amber-200",
  CONTINUED: "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200",
};

/* ---------------- TOP: patient banner ---------------- */

function PatientBanner({ result, s }: { result: RunResult; s: DischargeSummary }) {
  const completed = result.status === "COMPLETED";
  return (
    <section className="card overflow-hidden">
      <div className={`h-1.5 w-full ${completed ? "bg-blue-600" : "bg-amber-500"}`} />
      <div className="flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <div className="kicker">Patient Record</div>
          <h2 className="text-xl font-bold tracking-tight text-slate-900">{result.patient_id}</h2>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-5 gap-y-1 text-[13px] text-slate-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="text-slate-400">Admitted</span>
              <Field field={s.admission_date} className="font-medium" />
            </span>
            <span className="text-slate-300">→</span>
            <span className="inline-flex items-center gap-1.5">
              <span className="text-slate-400">Discharged</span>
              <Field field={s.discharge_date} className="font-medium" />
            </span>
          </div>
        </div>
        <div className="flex flex-col items-end gap-2">
          <span
            className={`chip ${completed ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-amber-50 text-amber-700 ring-1 ring-amber-200"}`}
          >
            {result.status.replace(/_/g, " ")}
          </span>
          <div className="flex items-center gap-2 text-[12px] text-slate-400">
            <span className="rounded-md bg-slate-100 px-2 py-0.5 font-medium text-slate-600">DRAFT — clinician review</span>
            <span className="tabular-nums">{result.steps}/{result.max_steps} steps</span>
          </div>
        </div>
      </div>
    </section>
  );
}

/* ---------------- SECTION 1: clinical summary (hero) ---------------- */

function ClinicalSummary({ s }: { s: DischargeSummary }) {
  return (
    <section className="card p-7">
      <Kicker>Section 1 · Clinical Summary</Kicker>
      <div className="mb-5">
        <div className="text-[12px] font-medium uppercase tracking-wide text-slate-400">Principal Diagnosis</div>
        <div className="mt-0.5 text-[19px] font-semibold leading-snug text-slate-900">
          <Field field={s.principal_diagnosis} />
        </div>
        {(s.secondary_diagnoses ?? []).filter(isSourced).length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {s.secondary_diagnoses.filter(isSourced).map((d, i) => (
              <span key={i} className="chip bg-slate-100 text-slate-600 ring-1 ring-slate-200">
                {d.value}
              </span>
            ))}
          </div>
        )}
      </div>
      <div>
        <div className="mb-1.5 text-[12px] font-medium uppercase tracking-wide text-slate-400">Hospital Course</div>
        {isSourced(s.hospital_course) ? (
          <p className="max-w-3xl text-[15.5px] leading-7 text-slate-700">{s.hospital_course.value}</p>
        ) : (
          <MissingBadge />
        )}
      </div>
    </section>
  );
}

/* ---------------- SECTION 2: critical findings & escalations ---------------- */

function severityChip(sev: string) {
  const u = sev.toUpperCase();
  if (u === "HIGH") return "bg-red-50 text-red-700 ring-1 ring-red-200";
  if (u === "MEDIUM") return "bg-amber-50 text-amber-700 ring-1 ring-amber-200";
  return "bg-slate-100 text-slate-600 ring-1 ring-slate-200";
}

function CriticalFindings({ conflicts, escalations }: { conflicts: Conflict[]; escalations: Escalation[] }) {
  const none = conflicts.length === 0 && escalations.length === 0;
  return (
    <section>
      <div className="mb-3 flex items-center gap-2">
        <h2 className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
          Section 2 · Critical Findings &amp; Escalations
        </h2>
        {!none && (
          <span className="chip bg-red-50 text-red-700 ring-1 ring-red-200">{conflicts.length + escalations.length}</span>
        )}
      </div>

      {none ? (
        <div className="card flex items-center gap-3 border-l-4 border-l-emerald-500 p-4">
          <svg viewBox="0 0 24 24" className="h-5 w-5 text-emerald-600" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M20 6 9 17l-5-5" />
          </svg>
          <span className="text-[14px] text-slate-700">No conflicts or escalations flagged for clinician review.</span>
        </div>
      ) : (
        <div className="space-y-3">
          {conflicts.map((c, i) => (
            <div key={`c-${i}`} className="card border-l-4 border-l-amber-500 p-4">
              <div className="mb-1.5 flex items-center gap-2">
                <svg viewBox="0 0 24 24" className="h-4 w-4 text-amber-600" fill="none" stroke="currentColor" strokeWidth="2">
                  <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
                  <path d="M12 9v4m0 4h.01" />
                </svg>
                <span className="text-[14px] font-semibold text-amber-900">Conflict · {humanize(c.field)}</span>
              </div>
              <ul className="space-y-1 pl-6">
                {c.sources.map((src, j) => (
                  <li key={j} className="text-[13px] text-slate-700">
                    <span className="font-medium text-slate-900">{src.value}</span>
                    <span className="text-slate-400"> — “{src.source_quote}” @ {src.location}</span>
                  </li>
                ))}
              </ul>
              {c.note && <p className="mt-1.5 pl-6 text-[12px] italic text-amber-700">{c.note}</p>}
            </div>
          ))}
          {escalations.map((e, i) => (
            <div key={`e-${i}`} className="card flex flex-wrap items-center gap-2 border-l-4 border-l-red-500 p-4">
              <svg viewBox="0 0 24 24" className="h-4 w-4 text-red-600" fill="none" stroke="currentColor" strokeWidth="2">
                <path d="M12 2a7 7 0 0 0-7 7c0 5-3 6-3 6h20s-3-1-3-6a7 7 0 0 0-7-7Z" />
                <path d="M9 18a3 3 0 0 0 6 0" />
              </svg>
              <span className={`chip ${severityChip(e.severity)}`}>{e.severity}</span>
              <span className="chip bg-slate-100 text-slate-600 ring-1 ring-slate-200">{e.category}</span>
              <span className="text-[13px] text-slate-800">{e.reason}</span>
              <span className="ml-auto max-w-[40%] truncate text-[12px] text-slate-400" title={e.evidence}>
                {e.evidence}
              </span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/* ---------------- SECTION 3: structured data grid ---------------- */

function StructuredData({ s }: { s: DischargeSummary }) {
  const meds: MedicationEntry[] = s.discharge_medications ?? [];
  const recon: MedReconItem[] = s.medication_reconciliation?.items ?? [];
  return (
    <section>
      <h2 className="mb-3 text-[13px] font-semibold uppercase tracking-wide text-slate-500">Section 3 · Structured Data</h2>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <GridCard title="Patient Demographics">
          <Field field={s.demographics} />
        </GridCard>

        <GridCard title="Discharge Condition">
          <Field field={s.discharge_condition} />
        </GridCard>

        <GridCard title="Discharge Medications" span2>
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
        </GridCard>

        <GridCard title="Medication Reconciliation (admission → discharge)" span2>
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
                  {it.flagged && <span className="chip bg-amber-100 text-amber-800 ring-1 ring-amber-300">⚠ RECONCILE</span>}
                </li>
              ))}
            </ul>
          )}
        </GridCard>

        <GridCard title="Procedures">
          <FieldList items={s.procedures} />
        </GridCard>

        <GridCard title="Allergies">
          <Field field={s.allergies} />
        </GridCard>

        <GridCard title="Pending Results">
          <FieldList items={s.pending_results} />
        </GridCard>

        <GridCard title="Follow-up Instructions">
          <Field field={s.follow_up} />
        </GridCard>
      </div>
    </section>
  );
}

/* ---------------- empty / loading states ---------------- */

function EmptyState() {
  return (
    <div className="card grid place-items-center p-16 text-center">
      <div className="mb-4 grid h-14 w-14 place-items-center rounded-2xl bg-brand-soft text-brand">
        <svg viewBox="0 0 24 24" className="h-7 w-7" fill="none" stroke="currentColor" strokeWidth="1.7">
          <path d="M7 3h7l5 5v13H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z" />
          <path d="M14 3v5h5M9 13h6M9 17h4" />
        </svg>
      </div>
      <h3 className="text-base font-semibold text-slate-900">No discharge summary yet</h3>
      <p className="mt-1 max-w-sm text-[13px] text-slate-500">
        Upload the patient&apos;s source PDFs or load the bundled sample, then press{" "}
        <span className="font-medium text-slate-700">Generate Discharge Summary</span>.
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
  if (!result || !result.summary) {
    if (status === "streaming") return <ReadingState steps={steps} />;
    return <EmptyState />;
  }
  const s = result.summary;

  return (
    <div className="animate-fade-up space-y-5">
      <PatientBanner result={result} s={s} />
      <ClinicalSummary s={s} />
      <CriticalFindings conflicts={result.conflicts ?? []} escalations={result.escalations ?? []} />
      <StructuredData s={s} />
    </div>
  );
}

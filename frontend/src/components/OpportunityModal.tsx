"use client";

import { Opportunity } from "@/types/opportunity";
import { X, ExternalLink, ShieldCheck, Calendar, MapPin, Award, Users, CheckCircle2 } from "lucide-react";

interface Props {
  opportunity: Opportunity | null;
  onClose: () => void;
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-slate-800/80 bg-slate-900/50 p-3">
      <div className="text-[11px] font-medium uppercase tracking-wider text-slate-400">{label}</div>
      <div className="mt-1 text-sm text-slate-100">{value || "Not Specified"}</div>
    </div>
  );
}

export function OpportunityModal({ opportunity, onClose }: Props) {
  if (!opportunity) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-slate-800 bg-[#0d1320] shadow-2xl">
        <div className="sticky top-0 z-10 flex items-start justify-between border-b border-slate-800 bg-[#0d1320]/95 px-6 py-4 backdrop-blur">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-md bg-indigo-500/20 px-2 py-0.5 text-xs font-semibold text-indigo-300">
                {opportunity.opportunity_id}
              </span>
              <span className="rounded-md bg-slate-800 px-2 py-0.5 text-xs font-medium text-slate-300">
                {opportunity.company_tier}
              </span>
              <span className="rounded-md bg-emerald-500/15 px-2 py-0.5 text-xs font-medium text-emerald-300">
                {opportunity.category}
              </span>
              <span
                className={`rounded-md px-2 py-0.5 text-xs font-semibold ${
                  opportunity.status === "Closing Soon"
                    ? "bg-amber-500/20 text-amber-300"
                    : opportunity.status === "Closed"
                    ? "bg-rose-500/20 text-rose-300"
                    : "bg-emerald-500/20 text-emerald-300"
                }`}
              >
                {opportunity.status}
              </span>
            </div>
            <h2 className="mt-2 text-xl font-bold text-white">{opportunity.title}</h2>
            <p className="text-sm text-slate-400">
              {opportunity.organization} • {opportunity.subcategory}
            </p>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white"
            aria-label="Close modal"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-6 p-6">
          {/* Action Banner */}
          <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
            <div className="flex items-center gap-2.5 text-sm text-emerald-200">
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
              <span>
                {opportunity.verification_status} • Verified on {opportunity.verification_date}
              </span>
            </div>
            <div className="flex flex-wrap gap-2">
              <a
                href={opportunity.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-medium text-slate-200 hover:border-slate-500"
              >
                Official Source <ExternalLink className="h-3.5 w-3.5" />
              </a>
              <a
                href={opportunity.official_registration_url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
              >
                Apply on Official Portal <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>

          {/* Description */}
          <div>
            <h3 className="text-sm font-semibold text-white">Program Overview</h3>
            <p className="mt-1.5 text-sm leading-relaxed text-slate-300">
              {opportunity.detailed_description}
            </p>
            <p className="mt-2 text-xs text-slate-400">
              <strong className="text-slate-300">Benefits:</strong> {opportunity.benefits}
            </p>
          </div>

          {/* Quick Tags */}
          <div className="flex flex-wrap gap-2">
            {opportunity.domain.map((d) => (
              <span key={d} className="rounded-full bg-slate-800 px-2.5 py-1 text-xs text-slate-300">
                {d}
              </span>
            ))}
            {opportunity.technologies_covered.map((t) => (
              <span
                key={t}
                className="rounded-full border border-indigo-500/30 bg-indigo-500/10 px-2.5 py-1 text-xs text-indigo-300"
              >
                {t}
              </span>
            ))}
          </div>

          {/* Eligibility */}
          <div>
            <h3 className="mb-2.5 flex items-center gap-2 text-sm font-semibold text-white">
              <Users className="h-4 w-4 text-indigo-400" /> Eligibility Criteria
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Qualifications" value={opportunity.eligible_qualifications} />
              <Field label="Branches" value={opportunity.eligible_branches.join(", ") || "Not Specified"} />
              <Field label="Academic Years" value={opportunity.eligible_academic_years} />
              <Field label="Min CGPA" value={opportunity.min_cgpa} />
              <Field label="Experience" value={opportunity.experience_requirements} />
              <Field label="Countries / States" value={`${opportunity.eligible_countries} (${opportunity.eligible_states})`} />
            </div>
          </div>

          {/* Application & Logistics */}
          <div>
            <h3 className="mb-2.5 flex items-center gap-2 text-sm font-semibold text-white">
              <Calendar className="h-4 w-4 text-emerald-400" /> Application & Logistics
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <Field label="Application Start" value={opportunity.application_start_date} />
              <Field label="Deadline" value={opportunity.application_deadline} />
              <Field label="Duration" value={opportunity.duration} />
              <Field label="Mode & Location" value={`${opportunity.mode} • ${opportunity.location}`} />
              <Field label="Cost / Fee" value={`${opportunity.cost_type} (${opportunity.registration_fee})`} />
              <Field label="Stipend / Prize" value={opportunity.stipend_or_prize} />
              <Field label="Certificate" value={opportunity.certificate_available} />
              <Field label="Participation" value={`${opportunity.participation_type} (Team: ${opportunity.team_size})`} />
              <Field label="Available Seats" value={opportunity.available_seats} />
            </div>
          </div>

          {/* Selection & Process */}
          <div>
            <h3 className="mb-2.5 flex items-center gap-2 text-sm font-semibold text-white">
              <CheckCircle2 className="h-4 w-4 text-amber-400" /> Selection & Application Process
            </h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Application Process" value={opportunity.application_process} />
              <Field label="Selection Process" value={opportunity.selection_process} />
              <Field label="Assessment Details" value={opportunity.assessment_details} />
              <Field label="Contact Info" value={`${opportunity.contact_info} (${opportunity.contact_email})`} />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

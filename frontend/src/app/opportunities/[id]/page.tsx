"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  ArrowLeft,
  Calendar,
  CheckCircle2,
  ExternalLink,
  MapPin,
  MessageCircle,
  ShieldCheck,
  Users,
} from "lucide-react";
import { Opportunity } from "@/types/opportunity";
import { CompanyLogo } from "@/components/CompanyLogo";

function DetailItem({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-3.5">
      <div className="text-[11px] font-bold uppercase tracking-wider text-[var(--text-secondary)]">
        {label}
      </div>
      <div className="mt-1 text-sm font-medium">{value || "Not Specified"}</div>
    </div>
  );
}

export default function OpportunityDetailsPage() {
  const params = useParams<{ id: string }>();
  const [opp, setOpp] = useState<Opportunity | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!params?.id) return;
    fetch(`/api/opportunities/${params.id}`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setOpp)
      .finally(() => setLoading(false));
  }, [params?.id]);

  if (loading) {
    return <div className="h-72 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />;
  }

  if (!opp) {
    return (
      <div className="so-card p-10 text-center">
        <p className="text-sm text-[var(--text-secondary)]">Opportunity not found.</p>
        <Link href="/" className="mt-4 inline-block text-xs font-semibold text-[var(--accent-lavender)]">
          ← Back to Home
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <Link
        href="/"
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
      >
        <ArrowLeft className="h-4 w-4" /> Back to Opportunities
      </Link>

      <div className="so-card p-6 sm:p-8">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-4">
            <CompanyLogo name={opp.organization} logoUrl={opp.company_logo_url} size="lg" />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <span className="rounded-full bg-[var(--bg-lavender)] px-2.5 py-0.5 text-xs font-semibold text-[var(--accent-lavender)]">
                  {opp.category}
                </span>
                <span className="rounded-full bg-[var(--bg-subtle)] px-2.5 py-0.5 text-xs font-medium">
                  {opp.company_tier}
                </span>
                <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:text-emerald-300">
                  {opp.status}
                </span>
              </div>
              <h1 className="mt-2 text-2xl font-extrabold tracking-tight">{opp.title}</h1>
              <p className="text-sm text-[var(--text-secondary)]">
                {opp.organization} • {opp.subcategory}
              </p>
            </div>
          </div>

          <a
            href={opp.official_registration_url}
            target="_blank"
            rel="noopener noreferrer"
            className="so-btn-soft inline-flex items-center gap-1.5 rounded-xl px-4 py-2 text-xs font-semibold"
          >
            Official Website <ExternalLink className="h-3.5 w-3.5" />
          </a>
        </div>

        <div className="mt-5 flex items-center gap-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-2.5 text-xs font-medium text-emerald-800 dark:text-emerald-200">
          <ShieldCheck className="h-4 w-4 text-emerald-600" />
          {opp.verification_status} • Verified on {opp.verification_date}
        </div>

        <div className="mt-6 space-y-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-[var(--text-secondary)]">
            Description
          </h2>
          <p className="text-sm leading-relaxed">{opp.detailed_description}</p>
          <p className="text-xs text-[var(--text-secondary)]">
            <strong>Benefits:</strong> {opp.benefits}
          </p>
        </div>

        {/* Skills */}
        <div className="mt-5 flex flex-wrap gap-2">
          {[...opp.skills_required, ...opp.technologies_covered].map((skill) => (
            <span
              key={skill}
              className="rounded-full bg-[var(--bg-lavender)] px-3 py-1 text-xs font-semibold text-[var(--accent-lavender)]"
            >
              {skill}
            </span>
          ))}
        </div>

        {/* Details Grid */}
        <div className="mt-6 space-y-4">
          <h2 className="flex items-center gap-2 text-sm font-bold">
            <Users className="h-4 w-4 text-[var(--accent-lavender)]" /> Eligibility &amp; Logistics
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <DetailItem label="Qualifications" value={opp.eligible_qualifications} />
            <DetailItem label="Academic Years" value={opp.eligible_academic_years} />
            <DetailItem label="Branches" value={opp.eligible_branches.join(", ") || "Not Specified"} />
            <DetailItem label="Duration" value={opp.duration} />
            <DetailItem label="Mode & Location" value={`${opp.mode} • ${opp.location}`} />
            <DetailItem label="Deadline" value={opp.application_deadline} />
            <DetailItem label="Cost / Fee" value={`${opp.cost_type} (${opp.registration_fee})`} />
            <DetailItem label="Stipend / Prize" value={opp.stipend_or_prize} />
            <DetailItem label="Certificate" value={opp.certificate_available} />
          </div>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <DetailItem label="Application Process" value={opp.application_process} />
          <DetailItem label="Selection Process" value={opp.selection_process} />
        </div>

        {/* Bottom Action Buttons */}
        <div className="mt-8 flex flex-wrap items-center gap-3 border-t border-[var(--border-color)] pt-6">
          <a
            href={opp.official_registration_url || opp.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-[var(--accent-coral)] px-6 py-3 text-sm font-semibold text-white shadow-md hover:opacity-95 sm:flex-none"
          >
            <CheckCircle2 className="h-4 w-4" /> Register Now <ExternalLink className="h-3.5 w-3.5" />
          </a>

          {opp.whatsapp_group_url ? (
            <a
              href={opp.whatsapp_group_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-6 py-3 text-sm font-semibold text-white shadow-md hover:bg-emerald-500 sm:flex-none"
            >
              <MessageCircle className="h-4 w-4" /> Join WhatsApp Group
            </a>
          ) : (
            <span className="inline-flex items-center gap-1.5 text-xs text-[var(--text-secondary)]">
              <MapPin className="h-3.5 w-3.5" /> No official WhatsApp group listed for this opportunity.
            </span>
          )}
        </div>
      </div>
    </div>
  );
}

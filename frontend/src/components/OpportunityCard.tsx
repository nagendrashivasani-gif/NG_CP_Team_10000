"use client";

import Link from "next/link";
import { Bookmark, Clock, MapPin } from "lucide-react";
import { Opportunity } from "@/types/opportunity";
import { CompanyLogo } from "./CompanyLogo";

interface Props {
  opportunity: Opportunity;
  onToggleSave?: (id: string) => void;
  isSaved?: boolean;
  compact?: boolean;
}

export function OpportunityCard({ opportunity, onToggleSave, isSaved, compact }: Props) {
  return (
    <div
      className={`so-card flex flex-col justify-between p-5 ${
        compact ? "w-72 shrink-0 sm:w-80" : "w-full"
      }`}
    >
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <CompanyLogo
              name={opportunity.organization}
              logoUrl={opportunity.company_logo_url}
              size="sm"
            />
            <div>
              <div className="text-xs font-bold">{opportunity.organization}</div>
              <div className="text-[11px] text-[var(--text-secondary)]">
                {opportunity.company_tier} • {opportunity.mode}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            <span
              className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                opportunity.status === "Closing Soon"
                  ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                  : "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
              }`}
            >
              {opportunity.status}
            </span>
            {onToggleSave && (
              <button
                onClick={() => onToggleSave(opportunity.opportunity_id)}
                aria-label="Save opportunity"
                className={`rounded-lg p-1 transition ${
                  isSaved
                    ? "text-[var(--accent-coral)]"
                    : "text-[var(--text-secondary)] hover:text-[var(--accent-lavender)]"
                }`}
              >
                <Bookmark className={`h-4 w-4 ${isSaved ? "fill-current" : ""}`} />
              </button>
            )}
          </div>
        </div>

        <h3 className="mt-3 line-clamp-2 text-sm font-bold leading-snug sm:text-base">
          {opportunity.title}
        </h3>
        <p className="mt-1.5 line-clamp-2 text-xs text-[var(--text-secondary)]">
          {opportunity.short_description}
        </p>

        <div className="mt-3 flex flex-wrap gap-1.5">
          <span className="rounded-md bg-[var(--bg-lavender)] px-2 py-0.5 text-[10px] font-semibold text-[var(--accent-lavender)]">
            {opportunity.category}
          </span>
          <span className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[10px] font-medium text-[var(--text-secondary)]">
            {opportunity.cost_type}
          </span>
          {opportunity.domain.slice(0, 2).map((d) => (
            <span
              key={d}
              className="rounded-md bg-[var(--bg-subtle)] px-2 py-0.5 text-[10px] text-[var(--text-secondary)]"
            >
              {d}
            </span>
          ))}
        </div>
      </div>

      <div className="mt-4 border-t border-[var(--border-color)] pt-3">
        <div className="flex items-center justify-between text-[11px] text-[var(--text-secondary)]">
          <span className="flex items-center gap-1 truncate">
            <MapPin className="h-3 w-3 shrink-0" /> {opportunity.location}
          </span>
          <span className="flex items-center gap-1 shrink-0">
            <Clock className="h-3 w-3" /> {opportunity.application_deadline}
          </span>
        </div>

        <Link
          href={`/opportunities/${opportunity.opportunity_id}`}
          className="so-btn-soft mt-3 block w-full rounded-xl py-2 text-center text-xs font-semibold"
        >
          Explore
        </Link>
      </div>
    </div>
  );
}

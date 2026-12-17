"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { ChevronLeft, ChevronRight, ExternalLink, Sparkles } from "lucide-react";
import { Opportunity } from "@/types/opportunity";
import { CompanyLogo } from "./CompanyLogo";

interface Props {
  items: Opportunity[];
}

export function FeaturedCarousel({ items }: Props) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const dragStartX = useRef<number | null>(null);

  const count = items.length;

  useEffect(() => {
    if (count <= 1 || paused) return;
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    const timer = setInterval(() => {
      setIndex((prev) => (prev + 1) % count);
    }, 4200);
    return () => clearInterval(timer);
  }, [count, paused]);

  if (count === 0) return null;

  const goPrev = () => setIndex((prev) => (prev - 1 + count) % count);
  const goNext = () => setIndex((prev) => (prev + 1) % count);

  const handlePointerDown = (e: React.PointerEvent) => {
    setPaused(true);
    dragStartX.current = e.clientX;
  };

  const handlePointerUp = (e: React.PointerEvent) => {
    if (dragStartX.current !== null) {
      const diff = e.clientX - dragStartX.current;
      if (diff > 45) goPrev();
      else if (diff < -45) goNext();
    }
    dragStartX.current = null;
    setPaused(false);
  };

  const current = items[index];
  const nextItem = items[(index + 1) % count];

  return (
    <section
      aria-label="Featured Opportunities"
      tabIndex={0}
      onKeyDown={(e) => {
        if (e.key === "ArrowLeft") goPrev();
        if (e.key === "ArrowRight") goNext();
      }}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onPointerDown={handlePointerDown}
      onPointerUp={handlePointerUp}
      className="relative select-none focus:outline-none"
    >
      <div className="mb-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-[var(--accent-coral)]" />
          <h2 className="text-base font-bold tracking-tight sm:text-lg">Featured Opportunities</h2>
        </div>
        <div className="flex items-center gap-1.5">
          <button
            onClick={goPrev}
            aria-label="Previous featured opportunity"
            className="rounded-full border border-[var(--border-color)] bg-[var(--bg-card)] p-1.5 hover:border-[var(--accent-lavender)]"
          >
            <ChevronLeft className="h-4 w-4" />
          </button>
          <button
            onClick={goNext}
            aria-label="Next featured opportunity"
            className="rounded-full border border-[var(--border-color)] bg-[var(--bg-card)] p-1.5 hover:border-[var(--accent-lavender)]"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Stacked / Sliding Visual Layout */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <div className="so-card relative overflow-hidden p-6 lg:col-span-8">
          <div className="absolute right-0 top-0 h-40 w-40 rounded-bl-full bg-[var(--bg-lavender)] opacity-60" />
          <div className="relative flex flex-col justify-between gap-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3">
                <CompanyLogo name={current.organization} logoUrl={current.company_logo_url} size="md" />
                <div>
                  <span className="text-xs font-bold uppercase tracking-wider text-[var(--accent-lavender)]">
                    {current.organization} • {current.company_tier}
                  </span>
                  <div className="mt-0.5 flex items-center gap-2">
                    <span className="rounded-full bg-[var(--bg-subtle)] px-2.5 py-0.5 text-[11px] font-medium">
                      {current.category}
                    </span>
                    <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300">
                      {current.mode}
                    </span>
                  </div>
                </div>
              </div>

              <span className="rounded-full bg-[var(--accent-coral)]/15 px-3 py-1 text-xs font-semibold text-[var(--accent-coral)]">
                {current.status}
              </span>
            </div>

            <div>
              <h3 className="text-xl font-bold leading-snug sm:text-2xl">{current.title}</h3>
              <p className="mt-2 line-clamp-2 text-sm text-[var(--text-secondary)]">
                {current.short_description}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-3 pt-1">
              <Link
                href={`/opportunities/${current.opportunity_id}`}
                className="rounded-xl bg-[var(--accent-lavender)] px-4 py-2.5 text-xs font-semibold text-white shadow-sm hover:opacity-95"
              >
                Explore Event
              </Link>
              <a
                href={current.official_registration_url}
                target="_blank"
                rel="noopener noreferrer"
                className="so-btn-soft inline-flex items-center gap-1.5 rounded-xl px-4 py-2.5 text-xs font-semibold"
              >
                Official Website <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>
        </div>

        {/* Next Up Preview Card on Desktop (Stacked feel) */}
        {nextItem && (
          <div
            onClick={goNext}
            className="so-card hidden cursor-pointer flex-col justify-between p-5 opacity-85 hover:opacity-100 lg:col-span-4 lg:flex"
          >
            <div>
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[var(--text-secondary)]">
                  Up Next
                </span>
                <span className="rounded-full bg-[var(--bg-lavender)] px-2 py-0.5 text-[10px] font-semibold text-[var(--accent-lavender)]">
                  {nextItem.category}
                </span>
              </div>
              <div className="mt-3 flex items-center gap-2.5">
                <CompanyLogo name={nextItem.organization} logoUrl={nextItem.company_logo_url} size="sm" />
                <span className="text-xs font-semibold">{nextItem.organization}</span>
              </div>
              <h4 className="mt-3 line-clamp-2 text-base font-bold">{nextItem.title}</h4>
              <p className="mt-1.5 line-clamp-2 text-xs text-[var(--text-secondary)]">
                {nextItem.short_description}
              </p>
            </div>
            <div className="mt-4 text-xs font-semibold text-[var(--accent-lavender)]">
              Click to preview →
            </div>
          </div>
        )}
      </div>

      {/* Pagination Dots */}
      <div className="mt-3 flex justify-center gap-1.5">
        {items.map((item, i) => (
          <button
            key={item.opportunity_id}
            onClick={() => setIndex(i)}
            aria-label={`Go to slide ${i + 1}`}
            className={`h-2 rounded-full transition-all ${
              i === index
                ? "w-6 bg-[var(--accent-lavender)]"
                : "w-2 bg-[var(--border-color)] hover:bg-[var(--text-secondary)]"
            }`}
          />
        ))}
      </div>
    </section>
  );
}

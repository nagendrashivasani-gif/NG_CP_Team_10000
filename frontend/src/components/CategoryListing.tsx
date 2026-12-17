"use client";

import { useCallback, useEffect, useState } from "react";
import { Opportunity } from "@/types/opportunity";
import { OpportunityCard } from "./OpportunityCard";
import { useApp } from "@/context/AppContext";
import { useLivePolling } from "@/hooks/useLivePolling";

interface Props {
  title: string;
  subtitle: string;
  categories: string[];
  domainOptions: string[];
  showInternshipFilters?: boolean;
}

export function CategoryListing({
  title,
  subtitle,
  categories,
  domainOptions,
  showInternshipFilters,
}: Props) {
  const { token, showToast } = useApp();
  const [items, setItems] = useState<Opportunity[]>([]);
  const [domain, setDomain] = useState("All");
  const [mode, setMode] = useState("All");
  const [location, setLocation] = useState("");
  const [stipendOnly, setStipendOnly] = useState(false);
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());

  const normalizeCategory = (cat: string) => {
    const c = (cat || "").trim().toLowerCase();
    if (["company courses", "skill development", "training", "course", "courses"].includes(c)) {
      return "Company Courses";
    }
    if (["internships", "internship"].includes(c)) return "Internships";
    if (["events", "event"].includes(c)) return "Events";
    if (["hackathons", "hackathon"].includes(c)) return "Hackathons";
    return cat;
  };

  const fetchItems = useCallback(
    async (signal: AbortSignal) => {
      const res = await fetch("/api/opportunities?approval_status=Approved", { signal });
      if (!res.ok) throw new Error("Could not load opportunities from the server. Please try again.");
      const all: Opportunity[] = await res.json();
      setItems(all.filter((o) => categories.includes(normalizeCategory(o.category))));
    },
    [categories]
  );

  const {
    loading,
    error,
    isStale,
    lastUpdatedAt,
    refresh: loadItems,
  } = useLivePolling(fetchItems, { intervalMs: 45_000 });

  useEffect(() => {
    if (!token) return;
    fetch("/api/saved", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : []))
      .then((saved: Opportunity[]) => setSavedIds(new Set(saved.map((s) => s.opportunity_id))))
      .catch(() => {});
  }, [token]);

  const toggleSave = async (oppId: string) => {
    if (!token) {
      showToast("Please log in to save opportunities.", "info");
      return;
    }
    const res = await fetch(`/api/saved/${oppId}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      const data = await res.json();
      setSavedIds((prev) => {
        const next = new Set(prev);
        if (data.saved) next.add(oppId);
        else next.delete(oppId);
        return next;
      });
    }
  };

  const filtered = items.filter((item) => {
    if (domain !== "All") {
      const hay = [...item.domain, ...item.technologies_covered, item.title, item.short_description]
        .join(" ")
        .toLowerCase();
      if (!hay.includes(domain.toLowerCase())) return false;
    }
    if (mode !== "All" && item.mode.toLowerCase() !== mode.toLowerCase()) return false;
    if (location && !item.location.toLowerCase().includes(location.toLowerCase())) return false;
    if (
      stipendOnly &&
      ["not specified", "not applicable", "none", ""].includes(item.stipend_or_prize.toLowerCase())
    ) {
      return false;
    }
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="so-card p-5">
        <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">{subtitle}</p>
      </div>

      {/* Filter Bar */}
      <div className="so-card flex flex-wrap items-center gap-2.5 p-4">
        <div className="flex flex-wrap gap-1.5">
          {["All", ...domainOptions].map((opt) => (
            <button
              key={opt}
              onClick={() => setDomain(opt)}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                domain === opt
                  ? "bg-[var(--accent-lavender)] text-white"
                  : "bg-[var(--bg-subtle)] text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
              }`}
            >
              {opt}
            </button>
          ))}
        </div>

        <div className="ml-auto flex flex-wrap items-center gap-2">
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs"
          >
            <option value="All">All Modes</option>
            <option value="Online">Online / Remote</option>
            <option value="Offline">On-site / Offline</option>
            <option value="Hybrid">Hybrid</option>
          </select>

          {showInternshipFilters && (
            <>
              <input
                value={location}
                onChange={(e) => setLocation(e.target.value)}
                placeholder="Filter city (e.g., Bengaluru)"
                className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs"
              />
              <label className="flex items-center gap-1.5 rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-1.5 text-xs">
                <input
                  type="checkbox"
                  checked={stipendOnly}
                  onChange={(e) => setStipendOnly(e.target.checked)}
                />
                Stipend / Prize
              </label>
            </>
          )}
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {[1, 2, 3].map((n) => (
            <div key={n} className="h-56 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />
          ))}
        </div>
      ) : error && items.length === 0 ? (
        <div className="so-card flex flex-col items-center gap-3 p-10 text-center text-sm text-rose-700">
          <p>{error}</p>
          <button
            onClick={loadItems}
            className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Retry
          </button>
        </div>
      ) : (
        <>
          {error && isStale && (
            <div className="so-card flex flex-wrap items-center justify-between gap-2 border border-amber-300 bg-amber-50 px-4 py-2.5 text-xs text-amber-800">
              <span>
                Refresh failed — showing last verified results from{" "}
                {lastUpdatedAt ? lastUpdatedAt.toLocaleTimeString() : "earlier"}.
              </span>
              <button
                onClick={loadItems}
                className="rounded-lg bg-amber-600 px-3 py-1 font-semibold text-white"
              >
                Retry
              </button>
            </div>
          )}
          {filtered.length === 0 ? (
            <div className="so-card p-10 text-center text-sm text-[var(--text-secondary)]">
              No verified opportunities match your selected filters.
            </div>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
              {filtered.map((opp) => (
                <OpportunityCard
                  key={opp.opportunity_id}
                  opportunity={opp}
                  isSaved={savedIds.has(opp.opportunity_id)}
                  onToggleSave={toggleSave}
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

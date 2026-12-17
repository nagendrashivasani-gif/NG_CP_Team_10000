"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Search, History, X } from "lucide-react";
import { Opportunity } from "@/types/opportunity";
import { OpportunityCard } from "@/components/OpportunityCard";

function SearchContent() {
  const searchParams = useSearchParams();
  const initialQ = searchParams.get("q") || "";

  const [query, setQuery] = useState(initialQ);
  const [category, setCategory] = useState("All");
  const [results, setResults] = useState<Opportunity[]>([]);
  const [allTitles, setAllTitles] = useState<string[]>([]);
  const [recent, setRecent] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const saved = localStorage.getItem("so_recent_searches");
    if (saved) setRecent(JSON.parse(saved));

    fetch("/api/opportunities?approval_status=Approved")
      .then((r) => (r.ok ? r.json() : []))
      .then((opps: Opportunity[]) => {
        setAllTitles(
          Array.from(new Set([...opps.map((o) => o.organization), ...opps.map((o) => o.title)]))
        );
      })
      .catch(() => {});
  }, []);

  const runSearch = async (qVal: string, catVal: string) => {
    setLoading(true);
    setError(null);
    try {
      const params = new URLSearchParams({ approval_status: "Approved" });
      if (qVal.trim()) params.set("search", qVal.trim());
      if (catVal !== "All") params.set("category", catVal);
      const res = await fetch(`/api/opportunities?${params.toString()}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setResults(await res.json());

      if (qVal.trim()) {
        const nextRecent = [qVal.trim(), ...recent.filter((r) => r !== qVal.trim())].slice(0, 6);
        setRecent(nextRecent);
        localStorage.setItem("so_recent_searches", JSON.stringify(nextRecent));
      }
    } catch {
      setError("Search request failed. Please try again.");
      setResults([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    runSearch(query, category);
  }, [category]);

  const suggestions =
    query.trim().length > 1
      ? allTitles.filter((t) => t.toLowerCase().includes(query.toLowerCase())).slice(0, 5)
      : [];

  return (
    <div className="space-y-6">
      <div className="so-card p-5">
        <h1 className="text-2xl font-extrabold tracking-tight">Search SkillOrbit</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Find courses, internships, hackathons, companies, and skills in one place.
        </p>
      </div>

      <div className="so-card p-4">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runSearch(query, category);
          }}
          className="flex flex-col gap-2.5 sm:flex-row"
        >
          <div className="relative flex-1">
            <Search className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search Google, Python, Internship, Hackathon, TCS..."
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] py-2.5 pl-10 pr-8 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
            />
            {query && (
              <button
                type="button"
                onClick={() => {
                  setQuery("");
                  runSearch("", category);
                }}
                className="absolute right-3 top-3 text-[var(--text-secondary)]"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-2.5 text-sm"
          >
            <option value="All">All Categories</option>
            <option value="Company Courses">Company Courses</option>
            <option value="Internships">Internships</option>
            <option value="Events">Events</option>
            <option value="Hackathons">Hackathons</option>
          </select>
          <button
            type="submit"
            className="rounded-xl bg-[var(--accent-lavender)] px-5 py-2.5 text-xs font-semibold text-white"
          >
            Search
          </button>
        </form>

        {/* Live Suggestions */}
        {suggestions.length > 0 && (
          <div className="mt-3 flex flex-wrap gap-1.5">
            {suggestions.map((s) => (
              <button
                key={s}
                onClick={() => {
                  setQuery(s);
                  runSearch(s, category);
                }}
                className="rounded-full bg-[var(--bg-lavender)] px-3 py-1 text-xs font-medium text-[var(--accent-lavender)]"
              >
                {s}
              </button>
            ))}
          </div>
        )}

        {/* Recent Searches */}
        {recent.length > 0 && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--border-color)] pt-3">
            <span className="flex items-center gap-1 text-[11px] font-semibold text-[var(--text-secondary)]">
              <History className="h-3.5 w-3.5" /> Recent:
            </span>
            {recent.map((r) => (
              <button
                key={r}
                onClick={() => {
                  setQuery(r);
                  runSearch(r, category);
                }}
                className="rounded-full border border-[var(--border-color)] px-2.5 py-0.5 text-xs hover:border-[var(--accent-lavender)]"
              >
                {r}
              </button>
            ))}
          </div>
        )}
      </div>

      {loading ? (
        <div className="h-48 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />
      ) : error ? (
        <div className="so-card flex flex-col items-center gap-3 p-10 text-center text-sm text-rose-700">
          <p>{error}</p>
          <button
            onClick={() => runSearch(query, category)}
            className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Retry
          </button>
        </div>
      ) : results.length === 0 ? (
        <div className="so-card p-10 text-center text-sm text-[var(--text-secondary)]">
          No results found for &ldquo;{query}&rdquo;. Try another keyword or clear filters.
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          {results.map((opp) => (
            <OpportunityCard key={opp.opportunity_id} opportunity={opp} />
          ))}
        </div>
      )}
    </div>
  );
}

export default function SearchPage() {
  return (
    <Suspense fallback={<div className="h-48 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />}>
      <SearchContent />
    </Suspense>
  );
}

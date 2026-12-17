"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Award, Briefcase, Calendar, GraduationCap, Hand, ChevronRight } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { useLivePolling } from "@/hooks/useLivePolling";
import { Achievement, CompanySpotlight, Opportunity } from "@/types/opportunity";
import { FeaturedCarousel } from "@/components/FeaturedCarousel";
import { CompanyLogo } from "@/components/CompanyLogo";
import { OpportunityCard } from "@/components/OpportunityCard";
import { SkillOrbitChatbot } from "@/components/SkillOrbitChatbot";

export default function HomePage() {
  const router = useRouter();
  const { user, token, loadingUser, showToast } = useApp();
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [companies, setCompanies] = useState<CompanySpotlight[]>([]);
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!loadingUser && !user) {
      router.replace("/login");
    }
  }, [loadingUser, user, router]);

  const fetchHomeData = useCallback(async (signal: AbortSignal) => {
    const [oppsRes, compsRes] = await Promise.all([
      fetch("/api/opportunities?approval_status=Approved", { signal }),
      fetch("/api/companies", { signal }),
    ]);
    if (!oppsRes.ok || !compsRes.ok) {
      throw new Error("Unable to load verified opportunities from the server. Please retry.");
    }
    const [opps, comps] = await Promise.all([oppsRes.json(), compsRes.json()]);
    setOpportunities(opps);
    setCompanies(comps);
  }, []);

  const {
    loading,
    error,
    isStale,
    lastUpdatedAt,
    refresh: loadHomeData,
  } = useLivePolling(fetchHomeData, { intervalMs: 45_000, enabled: Boolean(user) });

  useEffect(() => {
    if (!token) return;
    fetch("/api/achievements", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : []))
      .then(setAchievements)
      .catch(() => {});

    fetch("/api/saved", { headers: { Authorization: `Bearer ${token}` } })
      .then((r) => (r.ok ? r.json() : []))
      .then((items: Opportunity[]) => setSavedIds(new Set(items.map((i) => i.opportunity_id))))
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
      showToast(data.saved ? "Saved to your profile." : "Removed from saved.", "success");
    }
  };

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

  const featured = opportunities.filter((o) => o.is_featured);
  const courses = opportunities.filter((o) => normalizeCategory(o.category) === "Company Courses");
  const internships = opportunities.filter((o) => normalizeCategory(o.category) === "Internships");
  const events = opportunities.filter((o) =>
    ["Hackathons", "Events"].includes(normalizeCategory(o.category))
  );

  const studentName = user?.full_name?.split(" ")[0] || "Explorer";

  if (loadingUser || !user) {
    return <div className="h-64 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />;
  }

  return (
    <div className="space-y-10">
      {/* A. Top Welcome Section */}
      <section className="so-welcome-glow flex flex-col justify-between gap-4 px-5 py-4 text-[#0f172a] sm:flex-row sm:items-center">
        <div>
          <div className="inline-flex items-center gap-2 text-sm font-bold text-[#1d4ed8]">
            <Hand className="h-4 w-4 text-[#e86858]" />
            <span>Hi, {studentName}!</span>
          </div>
          <h1 className="mt-1 text-2xl font-extrabold tracking-tight text-[#0f172a] sm:text-3xl">
            Welcome to SkillOrbit
          </h1>
          <p className="mt-1 text-sm font-medium text-[#1e293b]">
            Discover opportunities. Develop skills. Build your future.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Link
            href="/courses"
            className="so-btn-soft rounded-xl px-3.5 py-2 text-xs font-semibold"
          >
            Browse Courses
          </Link>
          <Link
            href="/internships"
            className="rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700"
          >
            Find Internships
          </Link>
        </div>
      </section>

      {/* B. Featured Opportunity Carousel */}
      {error && (
        <div className="so-card flex flex-wrap items-center justify-between gap-3 border border-rose-300 bg-rose-50 px-5 py-3 text-sm text-rose-800">
          <span>
            {error}
            {isStale && lastUpdatedAt ? ` (Showing cached data from ${lastUpdatedAt.toLocaleTimeString()})` : ""}
          </span>
          <button
            onClick={loadHomeData}
            className="rounded-xl bg-rose-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Retry
          </button>
        </div>
      )}
      {loading ? (
        <div className="h-56 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />
      ) : (
        <FeaturedCarousel items={featured.length > 0 ? featured : opportunities.slice(0, 4)} />
      )}

      {/* C. Company Spotlight */}
      <section className="so-bg-spotlight px-4 py-2.5 sm:px-5 sm:py-3">
        <div className="mb-2 flex items-center justify-between">
          <h2 className="text-base font-bold tracking-tight text-white drop-shadow sm:text-lg">
            Company Spotlight
          </h2>
          <Link
            href="/search"
            className="flex items-center gap-1 text-xs font-semibold text-white drop-shadow hover:underline"
          >
            Explore All <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        <div className="no-scrollbar flex gap-4 overflow-x-auto pb-0">
          {companies.map((comp) => (
            <Link
              key={comp.organization}
              href={`/search?q=${encodeURIComponent(comp.organization)}`}
              className="so-card flex w-64 shrink-0 flex-col justify-between p-4 hover:border-[var(--accent-lavender)]"
            >
              <div className="flex items-center gap-3">
                <CompanyLogo name={comp.organization} logoUrl={comp.logo_url} size="md" />
                <div className="min-w-0">
                  <h3 className="truncate text-sm font-bold">{comp.organization}</h3>
                  <span className="text-[11px] text-[var(--text-secondary)]">
                    {comp.tier} • {comp.source_status || "Official Portal"}
                  </span>
                </div>
              </div>
              {comp.latest_update_title && (
                <div className="mt-2.5 rounded-lg bg-[var(--bg-subtle)] px-2.5 py-2">
                  <div className="flex items-center justify-between gap-1 text-[10px] font-semibold text-emerald-700">
                    <span>Latest Regular Update</span>
                    {comp.last_updated_date && <span>{comp.last_updated_date}</span>}
                  </div>
                  <p className="mt-0.5 line-clamp-2 text-xs font-medium text-[var(--text-primary)]">
                    {comp.latest_update_title}
                  </p>
                </div>
              )}
              <div className="mt-3 flex items-center justify-between text-xs">
                <span className="font-semibold text-[var(--accent-lavender)]">
                  {comp.opportunity_count} Verified{" "}
                  {comp.opportunity_count === 1 ? "Program" : "Programs"}
                </span>
                <ChevronRight className="h-3.5 w-3.5 text-[var(--text-secondary)]" />
              </div>
            </Link>
          ))}
        </div>
      </section>

      {/* D.1 Skill Courses */}
      <CategoryRow
        title="Skill Courses"
        icon={<GraduationCap className="h-4 w-4 text-[#1e293b]" />}
        viewAllHref="/courses"
        items={courses}
        savedIds={savedIds}
        onToggleSave={toggleSave}
        containerClass="so-bg-courses"
      />

      {/* D.2 Events & Hackathons */}
      <CategoryRow
        title="Events & Hackathons"
        icon={<Calendar className="h-4 w-4 text-white" />}
        viewAllHref="/events"
        items={events}
        savedIds={savedIds}
        onToggleSave={toggleSave}
        containerClass="so-bg-events"
        lightHeader
      />

      {/* D.3 Internships */}
      <CategoryRow
        title="Internships"
        icon={<Briefcase className="h-4 w-4 text-amber-300" />}
        viewAllHref="/internships"
        items={internships}
        savedIds={savedIds}
        onToggleSave={toggleSave}
        containerClass="so-bg-internships"
        lightHeader
      />

      {/* D.4 Achievements */}
      <section className="so-bg-achievements px-4 py-2.5 sm:px-5 sm:py-3">
        <div className="mb-2 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Award className="h-4 w-4 text-amber-200" />
            <h2 className="text-base font-bold tracking-tight text-white drop-shadow sm:text-lg">
              Achievements
            </h2>
          </div>
          <Link
            href="/achievements"
            className="flex items-center gap-1 rounded-full bg-white/90 px-3 py-1 text-xs font-semibold text-[#b45309] shadow-sm hover:underline"
          >
            View All <ChevronRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {user && achievements.length > 0 ? (
          <div className="no-scrollbar flex gap-4 overflow-x-auto pb-0">
            {achievements.map((ach) => (
              <div key={ach.id} className="so-card w-72 shrink-0 p-4">
                <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-[10px] font-semibold text-amber-700 dark:text-amber-300">
                  {ach.achievement_date || "Verified"}
                </span>
                <h3 className="mt-2 font-bold">{ach.title}</h3>
                <p className="text-xs text-[var(--text-secondary)]">{ach.organization}</p>
                <p className="mt-2 line-clamp-2 text-xs text-[var(--text-secondary)]">
                  {ach.description}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <div className="so-card flex flex-col items-start justify-between gap-4 p-5 sm:flex-row sm:items-center">
            <div>
              <h3 className="text-sm font-bold">Build Your Student Achievement Portfolio</h3>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Upload hackathon certificates, internship completions, and verified badges in one timeline.
              </p>
            </div>
            <Link
              href="/achievements"
              className="rounded-xl bg-[var(--accent-lavender)] px-4 py-2 text-xs font-semibold text-white"
            >
              Open Achievements
            </Link>
          </div>
        )}
      </section>

      <SkillOrbitChatbot />
    </div>
  );
}

function CategoryRow({
  title,
  icon,
  viewAllHref,
  items,
  savedIds,
  onToggleSave,
  containerClass = "so-section-shine",
  lightHeader = false,
}: {
  title: string;
  icon: React.ReactNode;
  viewAllHref: string;
  items: Opportunity[];
  savedIds: Set<string>;
  onToggleSave: (id: string) => void;
  containerClass?: string;
  lightHeader?: boolean;
}) {
  return (
    <section className={`${containerClass} px-4 py-2.5 sm:px-5 sm:py-3`}>
      <div className="mb-2 flex items-center justify-between">
        <div className="flex items-center gap-2">
          {icon}
          <h2
            className={`text-base font-bold tracking-tight sm:text-lg ${
              lightHeader ? "text-white drop-shadow" : ""
            }`}
          >
            {title}
          </h2>
        </div>
        <Link
          href={viewAllHref}
          className={`flex items-center gap-1 rounded-full px-3 py-1 text-xs font-semibold hover:underline ${
            lightHeader
              ? "text-white drop-shadow"
              : "bg-white/85 text-[var(--accent-lavender)] shadow-sm"
          }`}
        >
          View All <ChevronRight className="h-3.5 w-3.5" />
        </Link>
      </div>
      <div className="no-scrollbar flex gap-4 overflow-x-auto pb-0">
        {items.map((opp) => (
          <OpportunityCard
            key={opp.opportunity_id}
            opportunity={opp}
            compact
            isSaved={savedIds.has(opp.opportunity_id)}
            onToggleSave={onToggleSave}
          />
        ))}
      </div>
    </section>
  );
}

"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { DiscoveryRunLog, Opportunity, SourcePortal, DashboardStats } from "@/types/opportunity";
import { OpportunityModal } from "@/components/OpportunityModal";
import { useApp } from "@/context/AppContext";
import { useLivePolling } from "@/hooks/useLivePolling";
import {
  CheckCircle2,
  XCircle,
  Play,
  Globe,
  ShieldAlert,
  RefreshCw,
  ExternalLink,
  PlusCircle,
  LogOut,
} from "lucide-react";

export default function AdminDashboardPage() {
  const router = useRouter();
  const { user, token, loadingUser, logout } = useApp();
  const [pending, setPending] = useState<Opportunity[]>([]);
  const [sources, setSources] = useState<SourcePortal[]>([]);
  const [logs, setLogs] = useState<DiscoveryRunLog[]>([]);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [sourceHealth, setSourceHealth] = useState<{
    active_registry_sources: number;
    authorized_rss_feeds: number;
    unsupported_sources: { name: string; reason: string }[];
  } | null>(null);
  const [emailStatus, setEmailStatus] = useState<{
    smtp: { configured: boolean; missing: string[]; host: string; port: number };
  } | null>(null);
  const [dryRunResult, setDryRunResult] = useState<{
    total_fetched: number;
    would_queue_pending: number;
    auto_approval_eligible: number;
    verified_high_confidence: number;
    needs_admin_review: number;
    rejected_untrusted: number;
    duplicates_skipped: number;
    auto_approval_enabled: boolean;
  } | null>(null);
  const [selected, setSelected] = useState<Opportunity | null>(null);
  const [runningEngine, setRunningEngine] = useState(false);
  const [searchQuery, setSearchQuery] = useState("student internship course hackathon");
  const [searchScope, setSearchScope] = useState<"all" | "government" | "company">("all");
  const [searchStatusMsg, setSearchStatusMsg] = useState<string | null>(null);

  // URL Verifier & Add form
  const [verifyUrl, setVerifyUrl] = useState("");
  const [verifyResult, setVerifyResult] = useState<string | null>(null);
  const [newTitle, setNewTitle] = useState("");
  const [newOrg, setNewOrg] = useState("");
  const [newTier, setNewTier] = useState("Tier 1");
  const [newCategory, setNewCategory] = useState("Internships");
  const [newUrl, setNewUrl] = useState("");
  const [submitMsg, setSubmitMsg] = useState<string | null>(null);

  const getAuthHeaders = useCallback(
    (includeJson = false): Record<string, string> => {
      const headers: Record<string, string> = {};
      if (includeJson) headers["Content-Type"] = "application/json";
      if (token) headers["Authorization"] = `Bearer ${token}`;
      return headers;
    },
    [token]
  );

  const fetchAdminData = useCallback(
    async (signal: AbortSignal) => {
      const [pRes, sRes, lRes, stRes, shRes, emRes] = await Promise.all([
        fetch("/api/opportunities?approval_status=Pending", { headers: getAuthHeaders(), signal }),
        fetch("/api/sources", { signal }),
        fetch("/api/engine/logs", { headers: getAuthHeaders(), signal }),
        fetch("/api/stats", { signal }),
        fetch("/api/admin/sources/health", { headers: getAuthHeaders(), signal }),
        fetch("/api/admin/email/status", { headers: getAuthHeaders(), signal }),
      ]);
      if (lRes.status === 401 || pRes.status === 401) {
        router.replace("/login");
        return;
      }
      if (!pRes.ok || !sRes.ok || !lRes.ok || !stRes.ok) {
        throw new Error("Unable to load live admin dashboard data from the backend. Please retry.");
      }
      setPending(await pRes.json());
      setSources(await sRes.json());
      setLogs(await lRes.json());
      setStats(await stRes.json());
      if (shRes.ok) setSourceHealth(await shRes.json());
      if (emRes.ok) setEmailStatus(await emRes.json());
    },
    [getAuthHeaders, router]
  );

  const adminEnabled = !loadingUser && Boolean(user) && Boolean(token) && user?.role === "admin";
  const {
    error: loadError,
    isStale,
    lastUpdatedAt,
    refresh: loadAdminData,
  } = useLivePolling(fetchAdminData, { intervalMs: 30_000, enabled: adminEnabled });

  useEffect(() => {
    if (!loadingUser) {
      if (!user || !token) {
        router.replace("/login");
        return;
      }
      if (user.role !== "admin") {
        router.replace("/");
      }
    }
  }, [loadingUser, user, token, router]);

  if (loadingUser || !user || user.role !== "admin") {
    return <div className="h-64 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />;
  }

  const handleDecision = async (id: string, action: "approve" | "reject") => {
    const res = await fetch(`/api/opportunities/${id}/${action}`, {
      method: "POST",
      headers: getAuthHeaders(true),
      body: JSON.stringify({
        admin_notes: action === "approve" ? "Verified by Admin" : "Rejected by Admin",
      }),
    });
    if (res.status === 401) {
      router.replace("/login");
      return;
    }
    loadAdminData();
  };

  const triggerEngine = async (crawlLive: boolean) => {
    setRunningEngine(true);
    try {
      const res = await fetch(
        `/api/engine/run?crawl_live=${crawlLive}&max_sources=5&use_search_engine=${crawlLive}`,
        {
          method: "POST",
          headers: getAuthHeaders(),
        }
      );
      if (res.status === 401) {
        router.replace("/login");
        return;
      }
      await loadAdminData();
    } finally {
      setRunningEngine(false);
    }
  };

  const handleSearchDiscover = async () => {
    if (!searchQuery.trim()) return;
    setRunningEngine(true);
    setSearchStatusMsg(null);
    try {
      const params = new URLSearchParams({
        query: searchQuery.trim(),
        scope: searchScope,
        max_results: "10",
      });
      const res = await fetch(`/api/engine/search-discover?${params.toString()}`, {
        method: "POST",
        headers: getAuthHeaders(),
      });
      if (res.status === 401) {
        router.replace("/login");
        return;
      }
      if (res.ok) {
        const data = await res.json();
        setSearchStatusMsg(
          `Verified ${data.total_verified} official results • ${data.newly_queued} new queued for review • ${data.duplicates_skipped} duplicates skipped.`
        );
        await loadAdminData();
      } else {
        setSearchStatusMsg("Search discovery failed. Please try again.");
      }
    } finally {
      setRunningEngine(false);
    }
  };

  const handleVerifyUrl = async () => {
    if (!verifyUrl) return;
    setVerifyResult("Checking official domain & live reachability...");
    const res = await fetch("/api/opportunities/verify-url", {
      method: "POST",
      headers: getAuthHeaders(true),
      body: JSON.stringify({ url: verifyUrl }),
    });
    if (res.status === 401) {
      router.replace("/login");
      return;
    }
    const data = await res.json();
    setVerifyResult(
      `${data.is_official ? "✅ OFFICIAL" : "⚠️ FLAGGED"} — ${data.reason} (HTTP ${
        data.http_status ?? "N/A"
      })`
    );
  };

  const handleCreateOpportunity = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitMsg(null);
    const res = await fetch("/api/opportunities", {
      method: "POST",
      headers: getAuthHeaders(true),
      body: JSON.stringify({
        title: newTitle,
        organization: newOrg,
        company_tier: newTier,
        category: newCategory,
        official_registration_url: newUrl,
        source_url: newUrl,
        approval_status: "Pending",
      }),
    });
    if (res.status === 401) {
      router.replace("/login");
      return;
    }
    if (res.ok) {
      setSubmitMsg("Added to Pending Admin Verification Queue.");
      setNewTitle("");
      setNewOrg("");
      setNewUrl("");
      loadAdminData();
    } else {
      const err = await res.json();
      setSubmitMsg(`Blocked: ${err.detail}`);
    }
  };

  return (
    <div className="space-y-8">
      {/* Header & Daily Engine Controls */}
      <section className="flex flex-col justify-between gap-4 rounded-2xl border border-sky-300 bg-sky-50/90 p-6 shadow-sm sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-[#0f172a]">Admin Verification & Discovery Engine</h1>
          <p className="mt-1 text-sm text-[#1e293b]">
            Human-in-the-loop verification stage: review newly discovered opportunities before
            publishing to the Student Dashboard.
          </p>
        </div>
        <div className="flex flex-wrap gap-2.5">
          <button
            disabled={runningEngine}
            onClick={() => triggerEngine(false)}
            className="inline-flex items-center gap-2 rounded-lg border border-sky-300 bg-[#e0f2fe] px-4 py-2 text-xs font-semibold text-[#0369a1] hover:bg-orange-500 hover:text-white disabled:opacity-50"
          >
            <RefreshCw className={`h-4 w-4 ${runningEngine ? "animate-spin" : ""}`} />
            Run Expiry & 7-Day Check
          </button>
          <button
            disabled={runningEngine}
            onClick={() => triggerEngine(true)}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            Run Live Official Crawl
          </button>
          <button
            onClick={async () => {
              await logout();
              router.push("/login");
            }}
            className="inline-flex items-center gap-2 rounded-lg border border-rose-300 bg-white px-4 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50"
          >
            <LogOut className="h-4 w-4" />
            Logout
          </button>
        </div>
      </section>

      {loadError && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-rose-300 bg-rose-50 px-5 py-4 text-sm text-rose-800">
          <span>
            {loadError}
            {isStale && lastUpdatedAt ? ` (Last synced ${lastUpdatedAt.toLocaleTimeString()})` : ""}
          </span>
          <button
            onClick={loadAdminData}
            className="rounded-lg bg-rose-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
          >
            Retry
          </button>
        </div>
      )}

      {stats && (
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Total</div>
            <div className="mt-1 text-2xl font-bold text-[#1e2028]">{stats.total_opportunities}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Approved</div>
            <div className="mt-1 text-2xl font-bold text-emerald-600">{stats.approved_open}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Pending</div>
            <div className="mt-1 text-2xl font-bold text-amber-600">{stats.pending_approval}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Closing ≤7d</div>
            <div className="mt-1 text-2xl font-bold text-rose-600">{stats.closing_soon}</div>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-[11px] uppercase tracking-wider text-slate-500">Sources</div>
            <div className="mt-1 text-2xl font-bold text-[#6c5ce7]">{stats.total_sources}</div>
          </div>
        </section>
      )}

      {/* System Health: Verification Dry-Run, Source Health & SMTP Status */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-[#1e2028]">Verification Engine (23C-1.0)</h2>
            <button
              disabled={runningEngine}
              onClick={async () => {
                setRunningEngine(true);
                try {
                  const res = await fetch("/api/admin/verification/dry-run", { headers: getAuthHeaders() });
                  if (res.ok) setDryRunResult(await res.json());
                } finally {
                  setRunningEngine(false);
                }
              }}
              className="rounded-lg bg-[#6c5ce7] px-3 py-1.5 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
            >
              Run Dry-Run
            </button>
          </div>
          {dryRunResult ? (
            <div className="mt-3 space-y-1 text-xs text-slate-600">
              <p>Fetched: {dryRunResult.total_fetched} • Queue Pending: {dryRunResult.would_queue_pending}</p>
              <p>High-Confidence Eligible: {dryRunResult.verified_high_confidence} • Needs Review: {dryRunResult.needs_admin_review}</p>
              <p>Rejected: {dryRunResult.rejected_untrusted} • Duplicates: {dryRunResult.duplicates_skipped}</p>
              <p className="font-semibold text-amber-600">Auto-Approval: {dryRunResult.auto_approval_enabled ? "Enabled" : "Disabled (Safe)"}</p>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">Click Run Dry-Run to evaluate official sources without writing to DB.</p>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-[#1e2028]">Source Health Summary</h2>
          {sourceHealth ? (
            <div className="mt-3 space-y-1 text-xs text-slate-600">
              <p>Active Registry Portals: {sourceHealth.active_registry_sources}</p>
              <p>Authorized RSS/Atom Feeds: {sourceHealth.authorized_rss_feeds}</p>
              <p>Unsupported / Blocked Recorded: {sourceHealth.unsupported_sources.length}</p>
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">Loading source health...</p>
          )}
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-sm font-semibold text-[#1e2028]">SMTP Email Status</h2>
          {emailStatus ? (
            <div className="mt-3 space-y-1 text-xs text-slate-600">
              <p className={emailStatus.smtp.configured ? "text-emerald-600 font-semibold" : "text-amber-600 font-semibold"}>
                {emailStatus.smtp.configured ? "Configured" : "Not Configured"}
              </p>
              {!emailStatus.smtp.configured && (
                <p className="text-slate-500">Missing: {emailStatus.smtp.missing.join(", ")}</p>
              )}
              {emailStatus.smtp.configured && (
                <p className="text-slate-500">Host: {emailStatus.smtp.host}:{emailStatus.smtp.port}</p>
              )}
            </div>
          ) : (
            <p className="mt-3 text-xs text-slate-500">Loading SMTP status...</p>
          )}
        </div>
      </section>

      {/* Official Search Engine Discovery */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-[#1e2028]">
          Official Search Engine Discovery (Large Organizations &amp; Government Portals)
        </h2>
        <p className="mt-1 text-xs text-slate-500">
          Searches verified company career portals and .gov.in websites, filters out third-party blogs,
          and queues new courses, internships, events, and hackathons for approval.
        </p>
        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="e.g. AI internship, Smart India Hackathon, free cloud course..."
            className="flex-1 rounded-lg border border-slate-200 bg-[#f8fafc] px-3.5 py-2 text-xs text-[#1e2028] placeholder-slate-400 focus:border-[#6c5ce7] focus:outline-none"
          />
          <select
            value={searchScope}
            onChange={(e) => setSearchScope(e.target.value as "all" | "government" | "company")}
            className="rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028] focus:border-[#6c5ce7] focus:outline-none"
          >
            <option value="all">All Official Sources</option>
            <option value="government">Government Portals (.gov.in)</option>
            <option value="company">Large Organizations (Tier 1 &amp; 2)</option>
          </select>
          <button
            disabled={runningEngine}
            onClick={handleSearchDiscover}
            className="inline-flex items-center justify-center gap-2 rounded-lg bg-[#6c5ce7] px-4 py-2 text-xs font-semibold text-white hover:opacity-90 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            Search &amp; Queue
          </button>
        </div>
        {searchStatusMsg && (
          <p className="mt-3 text-xs font-medium text-emerald-600">{searchStatusMsg}</p>
        )}
      </section>

      {/* Pending Admin Approval Queue */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-[#1e2028]">
            <ShieldAlert className="h-5 w-5 text-amber-500" />
            Pending Verification Queue ({pending.length})
          </h2>
        </div>

        {pending.length === 0 ? (
          <p className="mt-4 text-sm text-slate-500">
            All discovered opportunities have been reviewed.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            {pending.map((opp) => (
              <div
                key={opp.opportunity_id}
                className="flex flex-col justify-between gap-4 rounded-xl border border-slate-200 bg-[#f8fafc] p-4 md:flex-row md:items-center"
              >
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded bg-[#ede9fe] px-2 py-0.5 text-xs font-semibold text-[#6c5ce7]">
                      {opp.opportunity_id}
                    </span>
                    <span className="text-xs font-medium text-slate-500">
                      {opp.organization} ({opp.company_tier}) • {opp.category}
                    </span>
                  </div>
                  <h3 className="mt-1 font-semibold text-[#1e2028]">{opp.title}</h3>
                  <p className="mt-1 text-xs text-slate-600">{opp.short_description}</p>
                  <a
                    href={opp.source_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-1.5 inline-flex items-center gap-1 text-xs text-emerald-700 hover:underline"
                  >
                    {opp.source_url} <ExternalLink className="h-3 w-3" />
                  </a>
                </div>
                <div className="flex shrink-0 flex-wrap gap-2">
                  <button
                    onClick={() => setSelected(opp)}
                    className="rounded-lg border border-sky-300 bg-[#e0f2fe] px-3 py-1.5 text-xs font-semibold text-[#0369a1] hover:bg-orange-500 hover:text-white"
                  >
                    Inspect
                  </button>
                  <button
                    onClick={() => handleDecision(opp.opportunity_id, "approve")}
                    className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                  </button>
                  <button
                    onClick={() => handleDecision(opp.opportunity_id, "reject")}
                    className="inline-flex items-center gap-1 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500"
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Live URL Verifier & Add Opportunity */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-[#1e2028]">
            <Globe className="h-4 w-4 text-[#6c5ce7]" /> Official Source URL Verifier
          </h2>
          <p className="mt-1 text-xs text-slate-500">
            Blocks Telegram, blogs, and third-party job boards. Verifies official company/gov domains.
          </p>
          <div className="mt-4 flex gap-2">
            <input
              type="url"
              value={verifyUrl}
              onChange={(e) => setVerifyUrl(e.target.value)}
              placeholder="https://careers.google.com/students/"
              className="flex-1 rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-sm text-[#1e2028]"
            />
            <button
              onClick={handleVerifyUrl}
              className="rounded-lg bg-[#6c5ce7] px-4 py-2 text-xs font-semibold text-white hover:opacity-90"
            >
              Verify
            </button>
          </div>
          {verifyResult && (
            <div className="mt-3 rounded-lg border border-slate-200 bg-[#f8fafc] p-3 text-xs text-[#1e2028]">
              {verifyResult}
            </div>
          )}
        </section>

        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-base font-semibold text-[#1e2028]">
            <PlusCircle className="h-4 w-4 text-emerald-600" /> Submit Opportunity to Queue
          </h2>
          <form onSubmit={handleCreateOpportunity} className="mt-3 space-y-2.5">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <input
                required
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
                placeholder="Opportunity Title"
                className="rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028]"
              />
              <input
                required
                value={newOrg}
                onChange={(e) => setNewOrg(e.target.value)}
                placeholder="Organization (e.g., NVIDIA)"
                className="rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028]"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={newTier}
                onChange={(e) => setNewTier(e.target.value)}
                className="rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028]"
              >
                <option value="Tier 1">Tier 1</option>
                <option value="Tier 2">Tier 2</option>
                <option value="Government">Government</option>
                <option value="Startup">Startup</option>
              </select>
              <select
                value={newCategory}
                onChange={(e) => setNewCategory(e.target.value)}
                className="rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028]"
              >
                <option value="Company Courses">Company Courses</option>
                <option value="Internships">Internships</option>
                <option value="Events">Events</option>
                <option value="Hackathons">Hackathons</option>
              </select>
            </div>
            <div className="flex gap-2">
              <input
                required
                type="url"
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                placeholder="Official Registration & Source URL"
                className="flex-1 rounded-lg border border-slate-200 bg-[#f8fafc] px-3 py-2 text-xs text-[#1e2028]"
              />
              <button
                type="submit"
                className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                Queue
              </button>
            </div>
            {submitMsg && <p className="text-xs font-medium text-amber-700">{submitMsg}</p>}
          </form>
        </section>
      </div>

      {/* Discovery Engine Run Logs */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-[#1e2028]">Daily Discovery Engine Logs</h2>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-left text-xs text-[#1e2028]">
            <thead className="border-b border-slate-200 text-slate-500">
              <tr>
                <th className="py-2 pr-4">Run #</th>
                <th className="py-2 pr-4">Started</th>
                <th className="py-2 pr-4">Portals</th>
                <th className="py-2 pr-4">New</th>
                <th className="py-2 pr-4">Closing ≤7d</th>
                <th className="py-2 pr-4">Summary</th>
              </tr>
            </thead>
            <tbody>
              {logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-4 text-slate-500">
                    No engine runs yet. Click &quot;Run Expiry &amp; 7-Day Check&quot; above.
                  </td>
                </tr>
              ) : (
                logs.map((log) => (
                  <tr key={log.id} className="border-b border-slate-100">
                    <td className="py-2 pr-4 font-mono">#{log.id}</td>
                    <td className="py-2 pr-4">{new Date(log.started_at).toLocaleString()}</td>
                    <td className="py-2 pr-4">{log.sources_checked}</td>
                    <td className="py-2 pr-4">{log.new_discovered}</td>
                    <td className="py-2 pr-4">{log.closing_soon_count}</td>
                    <td className="py-2 pr-4">{log.summary}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Official Source Registry */}
      <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-base font-semibold text-[#1e2028]">
          Monitored Official Source Registry ({sources.length} Portals)
        </h2>
        <div className="mt-3 max-h-80 overflow-y-auto">
          <table className="w-full text-left text-xs text-[#1e2028]">
            <thead className="sticky top-0 border-b border-slate-200 bg-white text-slate-500">
              <tr>
                <th className="py-2 pr-4">Portal</th>
                <th className="py-2 pr-4">Organization</th>
                <th className="py-2 pr-4">Tier</th>
                <th className="py-2 pr-4">Frequency</th>
                <th className="py-2 pr-4">Last Status</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((src) => (
                <tr key={src.id} className="border-b border-slate-100">
                  <td className="py-2 pr-4">
                    <a
                      href={src.portal_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-medium text-[#6c5ce7] hover:underline"
                    >
                      {src.name}
                    </a>
                  </td>
                  <td className="py-2 pr-4">{src.organization}</td>
                  <td className="py-2 pr-4">{src.tier}</td>
                  <td className="py-2 pr-4">{src.monitoring_frequency}</td>
                  <td className="py-2 pr-4">{src.last_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <OpportunityModal opportunity={selected} onClose={() => setSelected(null)} />
    </div>
  );
}

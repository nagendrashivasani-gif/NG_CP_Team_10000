"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Award, Edit3, Eye, Plus, Share2, Trash2, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Achievement } from "@/types/opportunity";

export default function AchievementsPage() {
  const { user, token, showToast } = useApp();
  const [items, setItems] = useState<Achievement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [previewCert, setPreviewCert] = useState<Achievement | null>(null);

  const [title, setTitle] = useState("");
  const [organization, setOrganization] = useState("");
  const [achievementDate, setAchievementDate] = useState("");
  const [description, setDescription] = useState("");
  const [skillsText, setSkillsText] = useState("");
  const [certUrl, setCertUrl] = useState("");
  const [certName, setCertName] = useState("");

  const loadAchievements = async () => {
    if (!token) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/achievements", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setItems(await res.json());
    } catch {
      setError("Failed to load achievements. Please retry.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAchievements();
  }, [token]);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      showToast("Please upload a certificate under 2 MB.", "error");
      return;
    }
    setCertName(file.name);
    const reader = new FileReader();
    reader.onload = () => setCertUrl(String(reader.result || ""));
    reader.readAsDataURL(file);
  };

  const resetForm = () => {
    setEditingId(null);
    setTitle("");
    setOrganization("");
    setAchievementDate("");
    setDescription("");
    setSkillsText("");
    setCertUrl("");
    setCertName("");
    setFormOpen(false);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;

    const payload = {
      title,
      organization,
      achievement_date: achievementDate,
      description,
      skills: skillsText
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      certificate_url: certUrl,
      certificate_name: certName,
    };

    const url = editingId ? `/api/achievements/${editingId}` : "/api/achievements";
    const method = editingId ? "PUT" : "POST";
    const res = await fetch(url, {
      method,
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify(payload),
    });

    if (res.ok) {
      showToast(editingId ? "Achievement updated." : "Achievement added to your portfolio!", "success");
      resetForm();
      loadAchievements();
    } else {
      showToast("Could not save achievement.", "error");
    }
  };

  const startEdit = (ach: Achievement) => {
    setEditingId(ach.id);
    setTitle(ach.title);
    setOrganization(ach.organization);
    setAchievementDate(ach.achievement_date);
    setDescription(ach.description);
    setSkillsText(ach.skills.join(", "));
    setCertUrl(ach.certificate_url);
    setCertName(ach.certificate_name);
    setFormOpen(true);
  };

  const handleDelete = async (id: number) => {
    if (!token) return;
    const res = await fetch(`/api/achievements/${id}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    if (res.ok) {
      showToast("Achievement deleted.", "info");
      loadAchievements();
    }
  };

  const handleShare = async (ach: Achievement) => {
    const text = `Check out my achievement on SkillOrbit: ${ach.title} by ${ach.organization}`;
    if (navigator.share) {
      await navigator.share({ title: ach.title, text }).catch(() => {});
    } else {
      await navigator.clipboard.writeText(text);
      showToast("Achievement summary copied to clipboard!", "success");
    }
  };

  if (!user) {
    return (
      <div className="so-card mx-auto max-w-lg p-8 text-center">
        <Award className="mx-auto h-10 w-10 text-[var(--accent-lavender)]" />
        <h1 className="mt-3 text-xl font-bold">Student Achievement Portfolio</h1>
        <p className="mt-1.5 text-sm text-[var(--text-secondary)]">
          Sign in to upload certificates, track your hackathon wins, and build your personal timeline.
        </p>
        <Link
          href="/login"
          className="mt-5 inline-block rounded-xl bg-[var(--accent-lavender)] px-5 py-2.5 text-xs font-semibold text-white"
        >
          Login to Continue
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="so-card flex flex-wrap items-center justify-between gap-4 p-5">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">My Achievements</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Your personal LinkedIn-style timeline of certificates, hackathons, and milestones.
          </p>
        </div>
        <button
          onClick={() => {
            resetForm();
            setFormOpen(true);
          }}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent-lavender)] px-4 py-2.5 text-xs font-semibold text-white shadow-sm"
        >
          <Plus className="h-4 w-4" /> Add Achievement
        </button>
      </div>

      {formOpen && (
        <form onSubmit={handleSave} className="so-card space-y-4 p-6">
          <h2 className="text-base font-bold">
            {editingId ? "Edit Achievement" : "Add New Achievement"}
          </h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Achievement Title (e.g., Smart India Hackathon Winner)"
              className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <input
              required
              value={organization}
              onChange={(e) => setOrganization(e.target.value)}
              placeholder="Organization (e.g., Ministry of Education / Google)"
              className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <input
              type="date"
              value={achievementDate}
              onChange={(e) => setAchievementDate(e.target.value)}
              className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <input
              value={skillsText}
              onChange={(e) => setSkillsText(e.target.value)}
              placeholder="Skills (comma-separated: Python, React, Cloud)"
              className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
          </div>

          <textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Brief description of what you built or accomplished..."
            className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
          />

          <div className="flex flex-wrap items-center gap-3">
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-dashed border-[var(--accent-lavender)] bg-[var(--bg-lavender)]/40 px-4 py-2 text-xs font-semibold text-[var(--accent-lavender)]">
              <Upload className="h-4 w-4" />
              {certName || "Upload Certificate (Image or PDF)"}
              <input type="file" accept="image/*,application/pdf" onChange={handleFileChange} className="hidden" />
            </label>

            <div className="ml-auto flex gap-2">
              <button
                type="button"
                onClick={resetForm}
                className="rounded-xl border border-[var(--border-color)] px-4 py-2 text-xs font-semibold"
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-[var(--accent-coral)] px-5 py-2 text-xs font-semibold text-white"
              >
                {editingId ? "Save Changes" : "Save Achievement"}
              </button>
            </div>
          </div>
        </form>
      )}

      {loading ? (
        <div className="h-40 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />
      ) : error ? (
        <div className="so-card flex flex-col items-center gap-3 p-10 text-center text-sm text-rose-700">
          <p>{error}</p>
          <button
            onClick={loadAchievements}
            className="rounded-xl bg-rose-600 px-4 py-2 text-xs font-semibold text-white hover:bg-rose-700"
          >
            Retry
          </button>
        </div>
      ) : items.length === 0 ? (
        <div className="so-card p-10 text-center text-sm text-[var(--text-secondary)]">
          No achievements added yet. Click &ldquo;Add Achievement&rdquo; to upload your first certificate.
        </div>
      ) : (
        <div className="relative space-y-4 border-l-2 border-[var(--accent-lavender)]/40 pl-6">
          {items.map((ach) => (
            <div key={ach.id} className="so-card relative p-5">
              <span className="absolute -left-[31px] top-6 h-3.5 w-3.5 rounded-full border-2 border-white bg-[var(--accent-lavender)]" />
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <span className="text-xs font-semibold text-[var(--accent-lavender)]">
                    {ach.achievement_date || "Date not specified"} • {ach.organization}
                  </span>
                  <h3 className="mt-1 text-lg font-bold">{ach.title}</h3>
                  <p className="mt-1.5 text-sm text-[var(--text-secondary)]">{ach.description}</p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {ach.skills.map((s) => (
                      <span
                        key={s}
                        className="rounded-full bg-[var(--bg-subtle)] px-2.5 py-0.5 text-[11px] font-medium"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {ach.certificate_url && (
                    <button
                      onClick={() => setPreviewCert(ach)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-color)] px-2.5 py-1.5 text-xs font-medium hover:border-[var(--accent-lavender)]"
                    >
                      <Eye className="h-3.5 w-3.5" /> View
                    </button>
                  )}
                  <button
                    onClick={() => startEdit(ach)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-color)] px-2.5 py-1.5 text-xs font-medium"
                  >
                    <Edit3 className="h-3.5 w-3.5" /> Edit
                  </button>
                  <button
                    onClick={() => handleShare(ach)}
                    className="inline-flex items-center gap-1 rounded-lg border border-[var(--border-color)] px-2.5 py-1.5 text-xs font-medium"
                  >
                    <Share2 className="h-3.5 w-3.5" /> Share
                  </button>
                  <button
                    onClick={() => handleDelete(ach.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-300 px-2.5 py-1.5 text-xs font-medium text-rose-600"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Delete
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {previewCert && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4">
          <div className="so-card w-full max-w-2xl p-6">
            <div className="flex items-center justify-between">
              <h3 className="font-bold">{previewCert.title} — Certificate</h3>
              <button onClick={() => setPreviewCert(null)} className="text-xs font-semibold">
                Close
              </button>
            </div>
            <div className="mt-4 max-h-[70vh] overflow-auto">
              {previewCert.certificate_url.startsWith("data:application/pdf") ? (
                <iframe src={previewCert.certificate_url} className="h-96 w-full rounded-xl" />
              ) : (
                <img
                  src={previewCert.certificate_url}
                  alt={previewCert.title}
                  className="mx-auto max-h-[65vh] rounded-xl object-contain"
                />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

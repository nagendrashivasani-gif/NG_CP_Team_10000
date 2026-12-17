"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { CheckCircle2, ExternalLink } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Opportunity } from "@/types/opportunity";

export default function OpportunityRegisterPage() {
  const params = useParams<{ id: string }>();
  const { user, token, showToast } = useApp();
  const [opp, setOpp] = useState<Opportunity | null>(null);
  const [fullName, setFullName] = useState("");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [collegeName, setCollegeName] = useState("");
  const [profileImage, setProfileImage] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [confirmed, setConfirmed] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!params?.id) return;
    fetch(`/api/opportunities/${params.id}`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setOpp);
  }, [params?.id]);

  useEffect(() => {
    if (user) {
      setFullName(user.full_name);
      setMobile(user.mobile);
      setEmail(user.email);
      setCollegeName(user.college_name || "");
      setProfileImage(user.avatar_url || "");
    }
  }, [user]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !opp) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await fetch("/api/registrations", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          opportunity_id: opp.opportunity_id,
          full_name: fullName,
          mobile,
          email,
          college_name: collegeName,
          profile_image: profileImage,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Could not complete registration.");
        return;
      }
      setConfirmed(true);
      showToast("Registration confirmed on SkillOrbit!", "success");
    } finally {
      setSubmitting(false);
    }
  };

  if (!user) {
    return (
      <div className="so-card mx-auto max-w-md p-8 text-center">
        <h1 className="text-xl font-bold">Login Required</h1>
        <p className="mt-2 text-sm text-[var(--text-secondary)]">
          Please sign in so we can auto-fill your student details and save this registration to your profile.
        </p>
        <Link
          href="/login"
          className="mt-5 inline-block rounded-xl bg-[var(--accent-lavender)] px-5 py-2.5 text-xs font-semibold text-white"
        >
          Go to Login
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-xl">
      <div className="so-card p-6 sm:p-8">
        <span className="rounded-full bg-[var(--bg-lavender)] px-3 py-1 text-xs font-semibold text-[var(--accent-lavender)]">
          SkillOrbit Registration
        </span>
        <h1 className="mt-3 text-xl font-extrabold">{opp?.title || "Loading opportunity..."}</h1>
        <p className="mt-1 text-xs text-[var(--text-secondary)]">
          {opp?.organization} • {opp?.category}
        </p>

        {confirmed ? (
          <div className="mt-6 space-y-4 rounded-2xl border border-emerald-500/30 bg-emerald-500/10 p-5">
            <div className="flex items-center gap-2 text-emerald-700 dark:text-emerald-300">
              <CheckCircle2 className="h-5 w-5" />
              <span className="font-bold">Registration Saved!</span>
            </div>
            <p className="text-xs text-[var(--text-secondary)]">
              Your registration is recorded in your SkillOrbit profile. Note: Registering on SkillOrbit
              tracks your interest; please also submit your application on the company&apos;s official portal.
            </p>
            <div className="flex flex-wrap gap-2">
              {opp && (
                <a
                  href={opp.official_registration_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 rounded-xl bg-[var(--accent-lavender)] px-4 py-2 text-xs font-semibold text-white"
                >
                  Open Official Portal <ExternalLink className="h-3.5 w-3.5" />
                </a>
              )}
              <Link
                href="/profile"
                className="so-btn-soft rounded-xl px-4 py-2 text-xs font-semibold"
              >
                View My Registrations
              </Link>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-6 space-y-4">
            {error && (
              <div className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
                {error}
              </div>
            )}
            <div>
              <label className="mb-1 block text-xs font-semibold">Full Name</label>
              <input
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
              />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold">Mobile Number</label>
                <input
                  required
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold">Email Address</label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">College / Platform Info</label>
              <input
                value={collegeName}
                onChange={(e) => setCollegeName(e.target.value)}
                placeholder="Your college or university"
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-xl bg-[var(--accent-coral)] py-3 text-sm font-semibold text-white shadow-md hover:opacity-95 disabled:opacity-60"
            >
              {submitting ? "Confirming..." : "Confirm Registration"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}

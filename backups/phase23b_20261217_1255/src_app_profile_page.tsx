"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Award,
  Bookmark,
  Download,
  Heart,
  HelpCircle,
  LogOut,
  Mail,
  Phone,
  Settings,
  ShieldCheck,
  Upload,
} from "lucide-react";
import { useApp } from "@/context/AppContext";
import { Achievement, Opportunity, Registration } from "@/types/opportunity";

type ProfileTab = "profile" | "favorites" | "saved" | "certificates" | "downloads" | "settings";

function ProfileContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { user, token, refreshUser, logout, showToast } = useApp();

  const initialTab = (searchParams.get("tab") as ProfileTab) || "profile";
  const [tab, setTab] = useState<ProfileTab>(initialTab);

  const [fullName, setFullName] = useState("");
  const [collegeName, setCollegeName] = useState("");
  const [bio, setBio] = useState("");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [notifEnabled, setNotifEnabled] = useState(true);

  const [registrations, setRegistrations] = useState<Registration[]>([]);
  const [achievements, setAchievements] = useState<Achievement[]>([]);
  const [saved, setSaved] = useState<Opportunity[]>([]);

  // Password change
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [supportMsg, setSupportMsg] = useState("");

  useEffect(() => {
    const qTab = searchParams.get("tab") as ProfileTab | null;
    if (qTab) setTab(qTab);
  }, [searchParams]);

  useEffect(() => {
    if (!user) return;
    setFullName(user.full_name);
    setCollegeName(user.college_name || "");
    setBio(user.bio || "");
    setAvatarUrl(user.avatar_url || "");
    setNotifEnabled(user.notifications_enabled);
  }, [user]);

  useEffect(() => {
    if (!token) return;
    const headers = { Authorization: `Bearer ${token}` };
    Promise.all([
      fetch("/api/registrations", { headers }).then((r) => (r.ok ? r.json() : [])),
      fetch("/api/achievements", { headers }).then((r) => (r.ok ? r.json() : [])),
      fetch("/api/saved", { headers }).then((r) => (r.ok ? r.json() : [])),
    ]).then(([regs, achs, svd]) => {
      setRegistrations(regs);
      setAchievements(achs);
      setSaved(svd);
    });
  }, [token]);

  if (!user) {
    return (
      <div className="so-card mx-auto max-w-md p-8 text-center">
        <h1 className="text-xl font-bold">Account Profile</h1>
        <p className="mt-2 text-sm text-[var(--text-secondary)]">
          Sign in to edit your profile, view certificates, favorites, downloads, and settings.
        </p>
        <Link
          href="/login"
          className="mt-5 inline-block rounded-xl bg-[var(--accent-lavender)] px-5 py-2.5 text-xs font-semibold text-white"
        >
          Login
        </Link>
      </div>
    );
  }

  const handleAvatarUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => setAvatarUrl(String(reader.result || ""));
    reader.readAsDataURL(file);
  };

  const saveProfile = async (overrideNotif?: boolean) => {
    if (!token) return;
    const res = await fetch("/api/profile", {
      method: "PUT",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({
        full_name: fullName,
        college_name: collegeName,
        bio,
        avatar_url: avatarUrl,
        notifications_enabled: overrideNotif ?? notifEnabled,
      }),
    });
    if (res.ok) {
      await refreshUser();
      showToast("Profile updated successfully.", "success");
    }
  };

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    const res = await fetch("/api/profile/change-password", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Password changed successfully.", "success");
      setCurrentPassword("");
      setNewPassword("");
    } else {
      showToast(data.detail || "Could not change password.", "error");
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Card */}
      <div className="so-card flex flex-wrap items-center justify-between gap-4 p-6">
        <div className="flex items-center gap-4">
          {avatarUrl ? (
            <img src={avatarUrl} alt={user.full_name} className="h-16 w-16 rounded-2xl object-cover" />
          ) : (
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-[#e11d48] text-2xl font-bold text-white">
              {user.full_name[0]?.toUpperCase()}
            </div>
          )}
          <div>
            <h1 className="text-xl font-extrabold">{user.full_name}</h1>
            <p className="text-xs text-[var(--text-secondary)]">
              {user.email} • {user.mobile}
            </p>
            {user.bio && <p className="mt-1 text-xs text-[var(--text-secondary)]">{user.bio}</p>}
            {user.college_name && (
              <p className="mt-0.5 text-xs font-semibold text-indigo-600">{user.college_name}</p>
            )}
          </div>
        </div>
      </div>

      {/* Edit Name, Photo, Bio & Password */}
      {tab === "profile" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="so-card space-y-4 p-6">
            <h2 className="text-base font-bold">Edit Name, Photo &amp; Bio</h2>
            <div>
              <label className="mb-1 block text-xs font-semibold">Full Name</label>
              <input
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">Bio</label>
              <textarea
                rows={3}
                value={bio}
                onChange={(e) => setBio(e.target.value)}
                placeholder="Tell companies and mentors about your interests, branch, and goals..."
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold">College Name</label>
              <input
                value={collegeName}
                onChange={(e) => setCollegeName(e.target.value)}
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
              />
            </div>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-dashed border-[var(--accent-lavender)] px-4 py-2 text-xs font-semibold text-[var(--accent-lavender)]">
              <Upload className="h-4 w-4" /> Change Profile Photo
              <input type="file" accept="image/*" onChange={handleAvatarUpload} className="hidden" />
            </label>
            <button
              onClick={() => saveProfile()}
              className="block w-full rounded-xl bg-[var(--accent-lavender)] py-2.5 text-xs font-semibold text-white"
            >
              Save Profile Changes
            </button>
          </div>

          <form onSubmit={handlePasswordChange} className="so-card space-y-4 p-6">
            <h2 className="text-base font-bold">Change Password</h2>
            <input
              required
              type="password"
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              placeholder="Current Password"
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <input
              required
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="New Password (min 6 chars)"
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <button
              type="submit"
              className="w-full rounded-xl bg-[var(--accent-coral)] py-2.5 text-xs font-semibold text-white"
            >
              Update Password
            </button>
          </form>
        </div>
      )}

      {/* Favorites */}
      {tab === "favorites" && (
        <div className="so-card space-y-4 p-6">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <Heart className="h-4 w-4 text-rose-400" /> Favorites ({saved.length})
          </h2>
          {saved.length === 0 ? (
            <p className="text-xs text-[var(--text-secondary)]">
              No favorites yet. Tap the bookmark icon on any course, internship, or event!
            </p>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {saved.map((opp) => (
                <Link
                  key={opp.opportunity_id}
                  href={`/opportunities/${opp.opportunity_id}`}
                  className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4 hover:border-[var(--accent-lavender)]"
                >
                  <div className="text-xs font-bold text-indigo-300">{opp.organization}</div>
                  <div className="font-semibold">{opp.title}</div>
                </Link>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Saved / Registrations */}
      {tab === "saved" && (
        <div className="so-card space-y-4 p-6">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <Bookmark className="h-4 w-4 text-sky-400" /> Saved Registrations ({registrations.length})
          </h2>
          {registrations.length === 0 ? (
            <p className="text-xs text-[var(--text-secondary)]">No registrations saved yet.</p>
          ) : (
            <div className="space-y-3">
              {registrations.map((reg) => (
                <div
                  key={reg.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4"
                >
                  <div>
                    <div className="text-xs font-semibold text-emerald-400">{reg.status}</div>
                    <div className="font-bold">{reg.opportunity_title || reg.opportunity_id}</div>
                    <div className="text-xs text-[var(--text-secondary)]">{reg.organization}</div>
                  </div>
                  <Link
                    href={`/opportunities/${reg.opportunity_id}`}
                    className="so-btn-soft rounded-xl px-3.5 py-2 text-xs font-semibold"
                  >
                    View Details
                  </Link>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Certificates */}
      {tab === "certificates" && (
        <div className="so-card space-y-4 p-6">
          <div className="flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <Award className="h-4 w-4 text-cyan-400" /> Certificates &amp; Achievements
            </h2>
            <Link
              href="/achievements"
              className="rounded-xl bg-[var(--accent-lavender)] px-4 py-2 text-xs font-semibold text-white"
            >
              Upload / Manage Certificates
            </Link>
          </div>
          {achievements.length === 0 ? (
            <p className="text-xs text-[var(--text-secondary)]">No certificates uploaded yet.</p>
          ) : (
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {achievements.map((ach) => (
                <div
                  key={ach.id}
                  className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4"
                >
                  <div className="text-xs font-semibold text-indigo-300">
                    {ach.organization} • {ach.achievement_date}
                  </div>
                  <div className="mt-1 font-bold">{ach.title}</div>
                  <p className="mt-1 text-xs text-[var(--text-secondary)]">{ach.description}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Downloads */}
      {tab === "downloads" && (
        <div className="so-card space-y-4 p-6">
          <h2 className="flex items-center gap-2 text-base font-bold">
            <Download className="h-4 w-4 text-emerald-400" /> Downloads
          </h2>
          <p className="text-xs text-[var(--text-secondary)]">
            Export verified SkillOrbit opportunities and deadlines for offline study.
          </p>
          <div className="flex flex-wrap gap-3">
            <a
              href="/api/export/csv"
              className="so-btn-soft inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold"
            >
              <Download className="h-4 w-4" /> Download Opportunities (CSV)
            </a>
            <a
              href="/api/export/json"
              className="so-btn-soft inline-flex items-center gap-2 rounded-xl px-4 py-2.5 text-xs font-semibold"
            >
              <Download className="h-4 w-4" /> Download Opportunities (JSON)
            </a>
          </div>
        </div>
      )}

      {/* Settings: Helpline, Contact Us, Support Us */}
      {tab === "settings" && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          <div className="so-card space-y-4 p-6">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <Settings className="h-4 w-4 text-teal-400" /> Settings &amp; Helpline
            </h2>

            <div className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Phone className="h-4 w-4 text-emerald-400" /> Helpline
              </div>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Student Assistance Desk: <strong className="text-[var(--text-primary)]">1800-120-7545</strong> (Mon–Sat, 9 AM – 6 PM IST)
              </p>
            </div>

            <div className="rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4">
              <div className="flex items-center gap-2 text-sm font-semibold">
                <Mail className="h-4 w-4 text-indigo-500" /> Contact Us
              </div>
              <p className="mt-1 text-xs text-[var(--text-secondary)]">
                Email us at <strong className="text-[var(--text-primary)]">contact@skillorbit.in</strong> for opportunity verification or technical help.
              </p>
            </div>

            <div className="flex items-center justify-between rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-4">
              <div>
                <div className="text-sm font-semibold">Opportunity Alerts</div>
                <div className="text-xs text-[var(--text-secondary)]">
                  Notify about closing deadlines &amp; new programs
                </div>
              </div>
              <button
                onClick={() => {
                  const next = !notifEnabled;
                  setNotifEnabled(next);
                  saveProfile(next);
                }}
                className={`rounded-xl px-4 py-2 text-xs font-semibold text-white ${
                  notifEnabled ? "bg-emerald-600" : "bg-slate-600"
                }`}
              >
                {notifEnabled ? "On" : "Off"}
              </button>
            </div>
          </div>

          <div className="so-card space-y-4 p-6">
            <h2 className="flex items-center gap-2 text-base font-bold">
              <HelpCircle className="h-4 w-4 text-[var(--accent-coral)]" /> Support Us
            </h2>
            <p className="text-xs text-[var(--text-secondary)]">
              Love SkillOrbit? Share it with your campus or send us a message on what opportunities we should add next.
            </p>
            <textarea
              rows={3}
              value={supportMsg}
              onChange={(e) => setSupportMsg(e.target.value)}
              placeholder="Suggest a company, course, or feature..."
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm"
            />
            <button
              onClick={() => {
                if (!supportMsg.trim()) return;
                setSupportMsg("");
                showToast("Thank you for supporting SkillOrbit!", "success");
              }}
              className="w-full rounded-xl bg-[var(--accent-lavender)] py-2.5 text-xs font-semibold text-white"
            >
              Send Feedback &amp; Support
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function ProfilePage() {
  return (
    <Suspense fallback={<div className="h-48 animate-pulse rounded-2xl bg-[var(--bg-subtle)]" />}>
      <ProfileContent />
    </Suspense>
  );
}

"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Award,
  Bell,
  Bookmark,
  Check,
  Compass,
  Download,
  Heart,
  Home,
  LogOut,
  Mic,
  Search,
  Settings,
  User as UserIcon,
} from "lucide-react";
import { useApp } from "@/context/AppContext";
import { useLivePolling } from "@/hooks/useLivePolling";
import { NotificationItem } from "@/types/opportunity";
import { VoiceCommandModal } from "./VoiceCommandModal";

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, token, logout, setVoiceOpen } = useApp();
  const [notifOpen, setNotifOpen] = useState(false);
  const [accountMenuOpen, setAccountMenuOpen] = useState(false);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const localReadIdsRef = useRef<Set<number>>(new Set());

  const isAuthPage = pathname === "/login" || pathname === "/signup";
  const isAdminRoute = pathname.startsWith("/admin");

  const fetchNotifications = useCallback(
    async (signal: AbortSignal) => {
      const isAdminView = isAdminRoute || user?.role === "admin";
      if (isAdminView) {
        if (!token || user?.role !== "admin") {
          setNotifications([]);
          return;
        }
        const res = await fetch("/api/notifications?audience=admin", {
          headers: { Authorization: `Bearer ${token}` },
          signal,
        });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: NotificationItem[] = await res.json();
        const deduped = Array.from(new Map(data.map((n) => [n.id, n])).values());
        setNotifications(deduped);
      } else {
        const res = await fetch("/api/notifications?audience=student", { signal });
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data: NotificationItem[] = await res.json();
        const deduped = Array.from(new Map(data.map((n) => [n.id, n])).values()).map((n) =>
          localReadIdsRef.current.has(n.id) ? { ...n, is_read: true } : n
        );
        setNotifications(deduped);
      }
    },
    [isAdminRoute, user?.role, token]
  );

  useLivePolling(fetchNotifications, { intervalMs: 30_000, enabled: !isAuthPage });

  useEffect(() => {
    setAccountMenuOpen(false);
    setNotifOpen(false);
  }, [pathname]);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const markRead = async (id: number) => {
    if (user?.role === "admin" && token) {
      const res = await fetch(`/api/notifications/${id}/read`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => null);
      if (!res || !res.ok) return;
    } else {
      localReadIdsRef.current.add(id);
    }
    // For students, update local UI state only (no global DB mutation)
    setNotifications((prev) => prev.map((n) => (n.id === id ? { ...n, is_read: true } : n)));
  };

  if (isAuthPage) {
    return <main className="min-h-screen">{children}</main>;
  }

  const firstLetter = (user?.full_name?.[0] || user?.email?.[0] || "S").toUpperCase();
  const displayName = user?.full_name?.split(" ")[0] || "Account";

  return (
    <div className="min-h-screen pb-24">
      {/* Top Bar (No Admin button, No Profile button at top-right) */}
      <header className="sticky top-0 z-40 border-b border-[var(--border-color)] bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex w-full items-center justify-between px-3 py-3 sm:px-4 lg:px-5">
          <Link href={user?.role === "admin" ? "/admin" : "/"} className="flex items-center gap-2.5">
            <img
              src="/images/skillorbit-logo.png"
              alt="SkillOrbit Logo"
              className="h-10 w-auto rounded-xl object-contain shadow-sm"
            />
            <div>
              <span className="text-lg font-bold tracking-tight text-[var(--text-primary)]">SkillOrbit</span>
              <p className="hidden text-[11px] text-[var(--text-secondary)] sm:block">
                {user?.role === "admin" ? "Admin Verification Portal" : "Verified Student Opportunities"}
              </p>
            </div>
          </Link>

          {/* Desktop Quick Links (Student only) */}
          {!isAdminRoute && user?.role !== "admin" && (
            <nav className="hidden items-center gap-1 md:flex">
              {[
                { href: "/", label: "Home" },
                { href: "/courses", label: "Courses" },
                { href: "/internships", label: "Internships" },
                { href: "/events", label: "Events" },
                { href: "/achievements", label: "Achievements" },
              ].map((item) => (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    pathname === item.href
                      ? "bg-[var(--bg-lavender)] text-[var(--accent-lavender)]"
                      : "text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                  }`}
                >
                  {item.label}
                </Link>
              ))}
            </nav>
          )}

          {/* Top-right: Notification Bell Only */}
          <div className="flex items-center gap-2">
            <div className="relative">
              <button
                onClick={() => setNotifOpen((o) => !o)}
                className="relative rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] p-2 text-[var(--text-primary)] hover:border-[var(--accent-lavender)]"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 && (
                  <span className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full bg-[var(--accent-coral)] text-[10px] font-bold text-white">
                    {unreadCount}
                  </span>
                )}
              </button>

              {notifOpen && (
                <div className="so-card absolute right-0 mt-2 w-80 p-3 shadow-2xl">
                  <div className="flex items-center justify-between border-b border-[var(--border-color)] pb-2">
                    <span className="text-xs font-bold uppercase tracking-wider">Notifications</span>
                    <button
                      onClick={() => setNotifOpen(false)}
                      className="text-xs text-[var(--text-secondary)] hover:underline"
                    >
                      Close
                    </button>
                  </div>
                  <div className="mt-2 max-h-72 space-y-2 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-4 text-center text-xs text-[var(--text-secondary)]">
                        No notifications yet.
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className={`rounded-lg border p-2.5 text-xs ${
                            n.is_read
                              ? "border-[var(--border-color)] opacity-70"
                              : "border-[var(--accent-lavender)]/40 bg-[var(--bg-lavender)]/40"
                          }`}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <span className="font-semibold">{n.title}</span>
                            {!n.is_read && (
                              <button
                                onClick={() => markRead(n.id)}
                                title="Mark read"
                                className="text-indigo-300"
                              >
                                <Check className="h-3.5 w-3.5" />
                              </button>
                            )}
                          </div>
                          <p className="mt-1 text-[var(--text-secondary)]">{n.message}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full px-3 py-5 sm:px-4 lg:px-5">{children}</main>

      {/* Fixed Bottom Navigation (Student Routes) */}
      {!isAdminRoute && user?.role !== "admin" && (
        <div className="fixed bottom-3 left-1/2 z-40 w-[94%] max-w-md -translate-x-1/2">
          {/* Account Popup Menu (Inspired by Reference Screenshot) */}
          {accountMenuOpen && (
            <div className="mb-3 ml-auto w-64 rounded-2xl border border-slate-700/80 bg-[#12141c] p-2 shadow-2xl">
              <div className="space-y-0.5 text-sm">
                <Link
                  href="/profile?tab=profile"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <UserIcon className="h-4 w-4 text-teal-400" /> Profile
                </Link>
                <Link
                  href="/profile?tab=favorites"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <Heart className="h-4 w-4 text-rose-400" /> Favorites
                </Link>
                <Link
                  href="/profile?tab=saved"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <Bookmark className="h-4 w-4 text-sky-400" /> Saved
                </Link>
                <Link
                  href="/profile?tab=certificates"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <Award className="h-4 w-4 text-cyan-400" /> Certifications
                </Link>
                <Link
                  href="/profile?tab=downloads"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <Download className="h-4 w-4 text-emerald-400" /> Downloads
                </Link>
                <div className="my-1 border-t border-slate-800" />
                <Link
                  href="/profile?tab=settings"
                  className="flex items-center gap-3 rounded-xl px-3 py-2.5 text-slate-200 hover:bg-slate-800/80"
                >
                  <Settings className="h-4 w-4 text-teal-400" /> Settings
                </Link>
                <button
                  onClick={async () => {
                    setAccountMenuOpen(false);
                    await logout();
                    router.push("/login");
                  }}
                  className="flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-rose-400 hover:bg-rose-950/40"
                >
                  <LogOut className="h-4 w-4" /> Sign Out
                </button>
              </div>
            </div>
          )}

          <nav
            aria-label="Primary bottom navigation"
            className="flex items-center justify-around rounded-2xl border border-slate-800 bg-[#12141c]/95 px-2 py-2 shadow-2xl backdrop-blur-md"
          >
            <Link
              href="/"
              className={`flex flex-col items-center gap-0.5 rounded-xl px-3 py-1.5 text-[11px] font-semibold transition ${
                pathname === "/"
                  ? "bg-[var(--bg-lavender)] text-indigo-300"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Home className="h-5 w-5" />
              Home
            </Link>

            <Link
              href="/search"
              className={`flex flex-col items-center gap-0.5 rounded-xl px-3 py-1.5 text-[11px] font-semibold transition ${
                pathname === "/search"
                  ? "bg-[var(--bg-lavender)] text-indigo-300"
                  : "text-slate-400 hover:text-white"
              }`}
            >
              <Search className="h-5 w-5" />
              Search
            </Link>

            <button
              onClick={() => setVoiceOpen(true)}
              className="flex flex-col items-center gap-0.5 rounded-xl px-3 py-1.5 text-[11px] font-semibold text-[var(--accent-coral)] transition hover:bg-slate-800/60"
            >
              <Mic className="h-5 w-5" />
              Voice
            </button>

            {/* Account First-Letter Pill in place of Profile button */}
            {user ? (
              <button
                onClick={() => setAccountMenuOpen((o) => !o)}
                className={`flex items-center gap-2 rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                  accountMenuOpen || pathname === "/profile"
                    ? "border-teal-400 bg-slate-800 text-white"
                    : "border-slate-700 bg-slate-900 text-slate-200 hover:border-teal-400"
                }`}
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#e11d48] text-xs font-bold text-white">
                  {firstLetter}
                </span>
                <span className="max-w-[80px] truncate">{displayName}</span>
              </button>
            ) : (
              <Link
                href="/login"
                className="flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white"
              >
                <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#e11d48] text-xs font-bold">
                  S
                </span>
                Login
              </Link>
            )}
          </nav>
        </div>
      )}

      <VoiceCommandModal />
    </div>
  );
}

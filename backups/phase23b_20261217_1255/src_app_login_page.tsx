"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Compass, Eye, EyeOff, Lock, Mail, ArrowRight } from "lucide-react";
import { useApp } from "@/context/AppContext";
import { CharacterMood, LoginCharacters } from "@/components/LoginCharacters";

export default function LoginPage() {
  const router = useRouter();
  const { setSession, showToast } = useApp();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mood, setMood] = useState<CharacterMood>("idle");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Forgot Password flow
  const [forgotOpen, setForgotOpen] = useState(false);
  const [resetEmail, setResetEmail] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [demoOtpHint, setDemoOtpHint] = useState<string | null>(null);
  const [otpCode, setOtpCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [resetMsg, setResetMsg] = useState<string | null>(null);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!email.trim() || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Password is required.");
      return;
    }

    setLoading(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Login failed. Please check your credentials.");
        return;
      }
      setSession(data.token, data.user);
      showToast(`Welcome back, ${data.user.full_name}!`, "success");
      router.push(data.user.role === "admin" ? "/admin" : "/");
    } catch {
      setError("Unable to connect to SkillOrbit server.");
    } finally {
      setLoading(false);
    }
  };

  const handleRequestOtp = async () => {
    setResetMsg(null);
    const res = await fetch("/api/auth/otp/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target: resetEmail.trim(), purpose: "forgot_password" }),
    });
    const data = await res.json();
    if (!res.ok) {
      setResetMsg(data.detail || "Could not send OTP.");
      return;
    }
    setOtpSent(true);
    setDemoOtpHint(data.demo_otp);
    setResetMsg("OTP generated. Enter the code and your new password below.");
  };

  const handleResetPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setResetMsg(null);
    const res = await fetch("/api/auth/otp/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target: resetEmail.trim(),
        otp_code: otpCode.trim(),
        purpose: "forgot_password",
        new_password: newPassword,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setResetMsg(data.detail || "Password reset failed.");
      return;
    }
    showToast("Password reset successful! You can now log in.", "success");
    setForgotOpen(false);
    setEmail(resetEmail.trim());
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="so-card grid w-full max-w-4xl grid-cols-1 gap-6 p-6 sm:p-8 lg:grid-cols-2">
        {/* Left Side: Cute Students & Lecturer */}
        <LoginCharacters mood={mood} />

        {/* Right Side: Login Form */}
        <div className="flex flex-col justify-center">
          <div className="flex flex-col items-center text-center">
            <img
              src="/images/skillorbit-logo.png"
              alt="SkillOrbit Logo"
              className="h-14 w-auto rounded-2xl object-contain shadow-md"
            />
            <h1 className="mt-4 text-2xl font-bold tracking-tight">Welcome to SkillOrbit</h1>
            <p className="mt-1 text-sm text-[var(--text-secondary)]">
              Sign in to access courses, internships, events &amp; your portfolio
            </p>
          </div>

          {error && (
            <div className="mt-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
              {error}
            </div>
          )}

          <form onSubmit={handleLogin} className="mt-6 space-y-4">
            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Email Address
              </label>
              <div className="relative">
                <Mail className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
                <input
                  type="email"
                  required
                  value={email}
                  onFocus={() => setMood("email")}
                  onBlur={() => setMood("idle")}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setMood("email");
                  }}
                  placeholder="you@college.edu"
                  className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] py-2.5 pl-10 pr-3 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
                />
              </div>
            </div>

            <div>
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-[var(--text-secondary)]">
                Password
              </label>
              <div className="relative">
                <Lock className="absolute left-3.5 top-3 h-4 w-4 text-[var(--text-secondary)]" />
                <input
                  type={showPassword ? "text" : "password"}
                  required
                  value={password}
                  onFocus={() => setMood("password")}
                  onBlur={() => setMood("idle")}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    setMood("password");
                  }}
                  placeholder="Enter your password"
                  className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] py-2.5 pl-10 pr-10 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-2.5 text-[var(--text-secondary)] hover:text-[var(--text-primary)]"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs">
              <button
                type="button"
                onClick={() => {
                  setEmail("student@skillorbit.in");
                  setPassword("SkillOrbit@2026");
                }}
                className="font-medium text-[var(--accent-lavender)] hover:underline"
              >
                Use Demo Student
              </button>
              <button
                type="button"
                onClick={() => setForgotOpen(true)}
                className="font-medium text-[var(--accent-coral)] hover:underline"
              >
                Forgot Password?
              </button>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-[var(--accent-lavender)] py-3 text-sm font-semibold text-white shadow-md transition hover:opacity-95 disabled:opacity-60"
            >
              {loading ? "Signing in..." : "Login"} <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <p className="mt-6 text-center text-sm text-[var(--text-secondary)]">
            Don&apos;t have an account?{" "}
            <Link href="/signup" className="font-semibold text-[var(--accent-lavender)] hover:underline">
              Sign Up
            </Link>
          </p>
        </div>
      </div>

      {/* Forgot Password Modal */}
      {forgotOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-sm">
          <div className="so-card w-full max-w-md p-6">
            <h2 className="text-lg font-bold">Reset Your Password</h2>
            <p className="mt-1 text-xs text-[var(--text-secondary)]">
              Enter your registered email to receive a verification OTP.
            </p>
            <div className="mt-4 space-y-3">
              <div className="flex gap-2">
                <input
                  type="email"
                  value={resetEmail}
                  onChange={(e) => setResetEmail(e.target.value)}
                  placeholder="student@skillorbit.in"
                  className="flex-1 rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-2 text-sm"
                />
                <button
                  type="button"
                  onClick={handleRequestOtp}
                  className="rounded-xl bg-[var(--accent-lavender)] px-3 py-2 text-xs font-semibold text-white"
                >
                  Send OTP
                </button>
              </div>
              {demoOtpHint && (
                <p className="rounded-lg bg-[var(--bg-lavender)] px-3 py-2 text-xs font-semibold text-[var(--accent-lavender)]">
                  Verification OTP (Demo): {demoOtpHint}
                </p>
              )}
              {otpSent && (
                <form onSubmit={handleResetPassword} className="space-y-3">
                  <input
                    required
                    value={otpCode}
                    onChange={(e) => setOtpCode(e.target.value)}
                    placeholder="6-digit OTP"
                    className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-2 text-sm"
                  />
                  <input
                    required
                    type="password"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="New password (min 6 chars)"
                    className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="w-full rounded-xl bg-[var(--accent-coral)] py-2.5 text-xs font-semibold text-white"
                  >
                    Confirm Password Reset
                  </button>
                </form>
              )}
              {resetMsg && <p className="text-xs text-[var(--text-secondary)]">{resetMsg}</p>}
              <button
                type="button"
                onClick={() => setForgotOpen(false)}
                className="w-full rounded-xl border border-[var(--border-color)] py-2 text-xs font-medium"
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

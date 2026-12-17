"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Compass, Eye, EyeOff, Upload } from "lucide-react";
import { useApp } from "@/context/AppContext";

function getPasswordStrength(pw: string): { label: string; color: string; score: number } {
  let score = 0;
  if (pw.length >= 6) score++;
  if (pw.length >= 10) score++;
  if (/[A-Z]/.test(pw) && /[0-9]/.test(pw)) score++;
  if (/[^A-Za-z0-9]/.test(pw)) score++;
  if (score <= 1) return { label: "Weak", color: "bg-rose-500", score: 1 };
  if (score === 2) return { label: "Fair", color: "bg-amber-500", score: 2 };
  if (score === 3) return { label: "Good", color: "bg-indigo-500", score: 3 };
  return { label: "Strong", color: "bg-emerald-500", score: 4 };
}

export default function SignUpPage() {
  const router = useRouter();
  const { setSession, showToast } = useApp();

  const [fullName, setFullName] = useState("");
  const [mobile, setMobile] = useState("");
  const [email, setEmail] = useState("");
  const [collegeName, setCollegeName] = useState("");
  const [role, setRole] = useState<"student" | "admin">("student");
  const [avatarUrl, setAvatarUrl] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [otpStep, setOtpStep] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [otpStatusMsg, setOtpStatusMsg] = useState<string | null>(null);

  const strength = getPasswordStrength(password);

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      setError("Profile photo must be under 2 MB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => setAvatarUrl(String(reader.result || ""));
    reader.readAsDataURL(file);
  };

  const handleSignup = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (fullName.trim().length < 2) {
      setError("Full Name is mandatory.");
      return;
    }
    if (!/^[0-9+\-\s]{10,15}$/.test(mobile.trim())) {
      setError("Please enter a valid 10-15 digit Mobile Number.");
      return;
    }
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) {
      setError("Please enter a valid Email Address.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters long.");
      return;
    }
    if (password !== confirmPassword) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      if (!otpStep) {
        const otpRes = await fetch("/api/auth/otp/request", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ target: email.trim(), purpose: "signup_verify" }),
        });
        const otpData = await otpRes.json();
        if (!otpRes.ok) {
          setError(otpData.detail || "Could not send verification OTP.");
          return;
        }
        setOtpStep(true);
        setOtpStatusMsg(
          "Verification OTP requested for your email. Enter the 6-digit code below to complete account creation."
        );
        return;
      }

      if (!otpCode.trim()) {
        setError("Please enter the 6-digit verification OTP.");
        return;
      }

      const verifyRes = await fetch("/api/auth/otp/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          target: email.trim(),
          otp_code: otpCode.trim(),
          purpose: "signup_verify",
        }),
      });
      const verifyData = await verifyRes.json();
      if (!verifyRes.ok) {
        setError(verifyData.detail || "Invalid or expired OTP.");
        return;
      }

      const res = await fetch("/api/auth/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: fullName.trim(),
          mobile: mobile.trim(),
          email: email.trim(),
          college_name: collegeName.trim(),
          role,
          avatar_url: avatarUrl,
          password,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setError(data.detail || "Registration failed.");
        return;
      }
      setSession(data.token, data.user);
      showToast("Account created! Welcome to SkillOrbit.", "success");
      router.push(data.user.role === "admin" ? "/admin" : "/");
    } catch {
      setError("Unable to reach SkillOrbit server.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <div className="so-card w-full max-w-lg p-8">
        <div className="flex flex-col items-center text-center">
          <img
            src="/images/skillorbit-logo.png"
            alt="SkillOrbit Logo"
            className="h-14 w-auto rounded-2xl object-contain shadow-md"
          />
          <h1 className="mt-4 text-2xl font-bold tracking-tight">Create Your SkillOrbit Account</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Join students discovering verified courses, internships &amp; hackathons
          </p>
        </div>

        {error && (
          <div className="mt-5 rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-700 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-300">
            {error}
          </div>
        )}

        <form onSubmit={handleSignup} className="mt-6 space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Full Name <span className="text-[var(--accent-coral)]">*</span>
              </label>
              <input
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Enter your full name"
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold">
                Mobile Number <span className="text-[var(--accent-coral)]">*</span>
              </label>
              <input
                required
                type="tel"
                value={mobile}
                onChange={(e) => setMobile(e.target.value)}
                placeholder="9876543210"
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">
              Email Address <span className="text-[var(--accent-coral)]">*</span>
            </label>
            <input
              required
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@college.edu"
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold">
                Account Type <span className="text-[var(--accent-coral)]">*</span>
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as "student" | "admin")}
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              >
                <option value="student">Student</option>
                <option value="admin">Admin</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-semibold">
                College Name <span className="text-[var(--text-secondary)]">(Optional)</span>
              </label>
              <input
                value={collegeName}
                onChange={(e) => setCollegeName(e.target.value)}
                placeholder="e.g., NIT Trichy / Anna University"
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">
              Profile Photo <span className="text-[var(--text-secondary)]">(Optional)</span>
            </label>
            <div className="flex items-center gap-3">
              {avatarUrl && (
                <img
                  src={avatarUrl}
                  alt="Preview"
                  className="h-11 w-11 rounded-full border border-[var(--border-color)] object-cover"
                />
              )}
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-xl border border-dashed border-[var(--accent-lavender)] bg-[var(--bg-lavender)]/40 px-4 py-2 text-xs font-semibold text-[var(--accent-lavender)]">
                <Upload className="h-4 w-4" />
                {avatarUrl ? "Change Photo" : "Upload Photo"}
                <input type="file" accept="image/*" onChange={handlePhotoUpload} className="hidden" />
              </label>
              {avatarUrl && (
                <button
                  type="button"
                  onClick={() => setAvatarUrl("")}
                  className="text-xs text-[var(--text-secondary)] hover:underline"
                >
                  Remove
                </button>
              )}
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">
              Create Password <span className="text-[var(--accent-coral)]">*</span>
            </label>
            <div className="relative">
              <input
                required
                type={showPw ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 pr-10 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowPw((s) => !s)}
                className="absolute right-3 top-2.5 text-[var(--text-secondary)]"
              >
                {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
              </button>
            </div>
            {password && (
              <div className="mt-2 flex items-center gap-2">
                <div className="flex flex-1 gap-1">
                  {[1, 2, 3, 4].map((i) => (
                    <div
                      key={i}
                      className={`h-1.5 flex-1 rounded-full ${
                        i <= strength.score ? strength.color : "bg-[var(--border-color)]"
                      }`}
                    />
                  ))}
                </div>
                <span className="text-[11px] font-semibold text-[var(--text-secondary)]">
                  {strength.label}
                </span>
              </div>
            )}
          </div>

          <div>
            <label className="mb-1 block text-xs font-semibold">
              Re-enter Password <span className="text-[var(--accent-coral)]">*</span>
            </label>
            <input
              required
              type={showPw ? "text" : "password"}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder="Re-enter your password"
              className="w-full rounded-xl border border-[var(--border-color)] bg-[var(--bg-subtle)] px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
            />
          </div>

          {otpStep && (
            <div className="space-y-2 rounded-xl border border-indigo-200 bg-indigo-50/60 p-4">
              {otpStatusMsg && <p className="text-xs font-medium text-indigo-800">{otpStatusMsg}</p>}
              <label className="block text-xs font-semibold">
                Email Verification OTP <span className="text-[var(--accent-coral)]">*</span>
              </label>
              <input
                required
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder="Enter 6-digit OTP"
                className="w-full rounded-xl border border-[var(--border-color)] bg-white px-3.5 py-2.5 text-sm focus:border-[var(--accent-lavender)] focus:outline-none"
              />
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-[var(--accent-coral)] py-3 text-sm font-semibold text-white shadow-md transition hover:opacity-95 disabled:opacity-60"
          >
            {loading
              ? otpStep
                ? "Verifying & Creating Account..."
                : "Sending OTP..."
              : otpStep
              ? "Verify OTP & Sign Up"
              : "Sign Up"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--text-secondary)]">
          Already have an account?{" "}
          <Link href="/login" className="font-semibold text-[var(--accent-lavender)] hover:underline">
            Login
          </Link>
        </p>
      </div>
    </div>
  );
}

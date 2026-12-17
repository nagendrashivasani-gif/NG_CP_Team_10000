"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { User } from "@/types/opportunity";

interface ToastState {
  message: string;
  type: "success" | "error" | "info";
}

interface AppContextValue {
  user: User | null;
  token: string | null;
  loadingUser: boolean;
  theme: "light" | "dark";
  setTheme: (t: "light" | "dark") => void;
  setSession: (token: string, user: User) => void;
  refreshUser: () => Promise<void>;
  logout: () => Promise<void>;
  showToast: (message: string, type?: "success" | "error" | "info") => void;
  voiceOpen: boolean;
  setVoiceOpen: (open: boolean) => void;
}

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loadingUser, setLoadingUser] = useState(true);
  const [theme, setThemeState] = useState<"light" | "dark">("light");
  const [toast, setToast] = useState<ToastState | null>(null);
  const [voiceOpen, setVoiceOpen] = useState(false);

  const applyTheme = (mode: "light" | "dark") => {
    setThemeState(mode);
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("dark", mode === "dark");
    }
    if (typeof localStorage !== "undefined") {
      localStorage.setItem("so_theme", mode);
    }
  };

  const showToast = (message: string, type: "success" | "error" | "info" = "info") => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3500);
  };

  const refreshUser = async (overrideToken?: string) => {
    const activeToken =
      overrideToken || (typeof localStorage !== "undefined" ? localStorage.getItem("so_token") : null);
    if (!activeToken) {
      setUser(null);
      setToken(null);
      setLoadingUser(false);
      return;
    }
    try {
      const res = await fetch("/api/auth/me", {
        headers: { Authorization: `Bearer ${activeToken}` },
      });
      if (res.ok) {
        const u: User = await res.json();
        setUser(u);
        setToken(activeToken);
        if (u.theme_mode === "dark" || u.theme_mode === "light") {
          applyTheme(u.theme_mode);
        }
      } else {
        localStorage.removeItem("so_token");
        setUser(null);
        setToken(null);
      }
    } catch {
      // Keep graceful offline/error handling
    } finally {
      setLoadingUser(false);
    }
  };

  useEffect(() => {
    const savedTheme =
      (typeof localStorage !== "undefined" && (localStorage.getItem("so_theme") as "light" | "dark")) ||
      "light";
    applyTheme(savedTheme);
    refreshUser();
  }, []);

  const setSession = (newToken: string, newUser: User) => {
    localStorage.setItem("so_token", newToken);
    setToken(newToken);
    setUser(newUser);
    if (newUser.theme_mode === "dark" || newUser.theme_mode === "light") {
      applyTheme(newUser.theme_mode);
    }
  };

  const logout = async () => {
    if (token) {
      await fetch("/api/auth/logout", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      }).catch(() => {});
    }
    localStorage.removeItem("so_token");
    setToken(null);
    setUser(null);
    showToast("Logged out successfully.", "info");
  };

  return (
    <AppContext.Provider
      value={{
        user,
        token,
        loadingUser,
        theme,
        setTheme: applyTheme,
        setSession,
        refreshUser,
        logout,
        showToast,
        voiceOpen,
        setVoiceOpen,
      }}
    >
      {children}
      {toast && (
        <div
          role="status"
          className={`fixed right-4 top-20 z-[60] rounded-xl px-4 py-3 text-sm font-medium shadow-xl transition-all ${
            toast.type === "success"
              ? "bg-emerald-600 text-white"
              : toast.type === "error"
              ? "bg-rose-600 text-white"
              : "bg-[#1e2028] text-white"
          }`}
        >
          {toast.message}
        </div>
      )}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}

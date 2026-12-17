"use client";

import { useState } from "react";

interface Props {
  name: string;
  logoUrl?: string;
  size?: "sm" | "md" | "lg";
}

export function CompanyLogo({ name, logoUrl, size = "md" }: Props) {
  const [failed, setFailed] = useState(false);

  const dims =
    size === "sm" ? "h-8 w-8 text-xs" : size === "lg" ? "h-14 w-14 text-lg" : "h-11 w-11 text-sm";

  const initials = name
    .split(" ")
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  if (!logoUrl || failed) {
    return (
      <div
        className={`flex shrink-0 items-center justify-center rounded-xl bg-[var(--bg-lavender)] font-bold text-[var(--accent-lavender)] ${dims}`}
      >
        {initials || "SO"}
      </div>
    );
  }

  return (
    <img
      src={logoUrl}
      alt={`${name} logo`}
      loading="lazy"
      onError={() => setFailed(true)}
      className={`shrink-0 rounded-xl border border-[var(--border-color)] bg-white object-contain p-1.5 ${dims}`}
    />
  );
}

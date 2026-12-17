"use client";

import { useEffect, useRef, useState } from "react";

export type CharacterMood = "idle" | "email" | "password";

interface Props {
  mood: CharacterMood;
}

export function LoginCharacters({ mood }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [tilt, setTilt] = useState<{ rx: number; ry: number }>({ rx: 0, ry: 0 });

  useEffect(() => {
    const handleMove = (e: MouseEvent) => {
      if (!containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      const cx = rect.left + rect.width / 2;
      const cy = rect.top + rect.height / 2;
      const dx = (e.clientX - cx) / 260;
      const dy = (e.clientY - cy) / 260;
      setTilt({
        rx: Math.max(-8, Math.min(8, -dy * 8)),
        ry: Math.max(-10, Math.min(10, dx * 10)),
      });
    };

    window.addEventListener("mousemove", handleMove);
    return () => window.removeEventListener("mousemove", handleMove);
  }, []);

  const imgSrc =
    mood === "password" ? "/images/login-student-hide.jpg" : "/images/login-student.jpg";

  return (
    <div
      ref={containerRef}
      className="flex flex-col justify-between rounded-2xl border border-[#bbf7d0] bg-gradient-to-br from-[#fff7ed] via-[#ffffff] to-[#dcfce7] p-6"
    >
      <div>
        <span className="inline-block rounded-full bg-[#ffedd5] px-3 py-1 text-[11px] font-bold uppercase tracking-wider text-[#9a3412]">
          SkillOrbit Campus
        </span>
        <h2 className="mt-3 text-xl font-extrabold tracking-tight text-[#1e2028]">
          {mood === "password"
            ? "Privacy mode! Hiding his face behind his book."
            : mood === "email"
            ? "Happy studying! Enter your email to continue."
            : "Focused & learning with SkillOrbit!"}
        </h2>
        <p className="mt-1 text-xs text-[#5a5f72]">
          {mood === "password"
            ? "Your password stays private."
            : mood === "email"
            ? "Great things await inside SkillOrbit."
            : "Move your cursor or sign in to explore opportunities."}
        </p>
      </div>

      {/* Exact 3D Student & Armchair Image (No overlays) */}
      <div className="mt-5 flex items-center justify-center overflow-hidden rounded-2xl bg-white p-3 shadow-inner">
        <div
          className="animate-study-sway relative w-64 select-none transition-transform duration-150 ease-out"
          style={{
            transform:
              mood === "password"
                ? "perspective(700px) rotateY(-6deg) scale(1.02)"
                : mood === "email"
                ? "perspective(700px) rotateY(4deg) scale(1.03)"
                : `perspective(700px) rotateX(${tilt.rx}deg) rotateY(${tilt.ry}deg)`,
          }}
        >
          <img
            src={imgSrc}
            onError={(e) => {
              e.currentTarget.src = "/images/login-student.jpg";
            }}
            alt="Student sitting in blue armchair reading a book"
            className="h-auto w-full rounded-xl object-contain"
          />
        </div>
      </div>
    </div>
  );
}

"use client";

import { useEffect, useRef, useState } from "react";

interface CursorGlowProps {
  mode?: "tier1" | "tier2" | "tier3";
}

export default function CursorGlow({ mode = "tier3" }: CursorGlowProps) {
  const glowRef = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    // Check for reduced motion preference
    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    if (prefersReducedMotion) return;

    // Defer visibility to the next frame so the effect body stays side-effect-safe
    const mountFrame = requestAnimationFrame(() => setVisible(true));
    let animationFrameId: number;

    const handleMouseMove = (e: MouseEvent) => {
      if (animationFrameId) cancelAnimationFrame(animationFrameId);

      animationFrameId = requestAnimationFrame(() => {
        if (glowRef.current) {
          glowRef.current.style.left = `${e.clientX}px`;
          glowRef.current.style.top = `${e.clientY}px`;
        }
      });
    };

    window.addEventListener("mousemove", handleMouseMove);

    return () => {
      cancelAnimationFrame(mountFrame);
      window.removeEventListener("mousemove", handleMouseMove);
      if (animationFrameId) cancelAnimationFrame(animationFrameId);
    };
  }, []);

  if (!visible) return null;

  const sizeClass =
    mode === "tier1"
      ? "w-[500px] h-[500px]"
      : mode === "tier2"
      ? "w-[400px] h-[400px]"
      : "w-[300px] h-[300px]";

  const opacityLevel =
    mode === "tier1" ? "0.18" : mode === "tier2" ? "0.14" : "0.10";

  return (
    <div
      ref={glowRef}
      className={`cursor-glow fixed left-0 top-0 pointer-events-none z-[2] -translate-x-1/2 -translate-y-1/2 rounded-full blur-[90px] ${sizeClass}`}
      style={{
        background: `radial-gradient(circle, rgba(232, 168, 124, ${opacityLevel}) 0%, transparent 70%)`,
      }}
    />
  );
}

"use client";

import { useEffect, useState } from "react";
import { motion, useMotionValue, useSpring } from "framer-motion";

interface CustomCursorProps {
  mode?: "tier1" | "tier2" | "tier3";
}

export default function CustomCursor({ mode = "tier3" }: CustomCursorProps) {
  const [hovered, setHovered] = useState(false);
  const [clicked, setClicked] = useState(false);
  const [mounted, setMounted] = useState(false);

  const cursorX = useMotionValue(-100);
  const cursorY = useMotionValue(-100);

  const springConfig = { damping: 40, stiffness: 400, mass: 0.4 };
  const cursorXSpring = useSpring(cursorX, springConfig);
  const cursorYSpring = useSpring(cursorY, springConfig);

  useEffect(() => {
    // Respect prefers-reduced-motion — never activate the custom cursor
    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;
    if (prefersReducedMotion) return;

    // Defer mounting to the next frame so the effect body stays side-effect-safe
    const mountFrame = requestAnimationFrame(() => setMounted(true));
    // Add custom cursor class to document element
    document.documentElement.classList.add("custom-cursor-active");

    const moveCursor = (e: MouseEvent) => {
      cursorX.set(e.clientX);
      cursorY.set(e.clientY);
    };

    const handleMouseOver = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      const isHoverable = 
        target.tagName === "BUTTON" ||
        target.tagName === "A" ||
        target.closest("a") ||
        target.closest("button") ||
        target.closest("[role='button']") ||
        target.classList.contains("hoverable-card") ||
        target.closest(".hoverable-card");

      setHovered(!!isHoverable);
    };

    const handleMouseDown = () => setClicked(true);
    const handleMouseUp = () => setClicked(false);

    window.addEventListener("mousemove", moveCursor);
    window.addEventListener("mouseover", handleMouseOver);
    window.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("mouseup", handleMouseUp);

    return () => {
      cancelAnimationFrame(mountFrame);
      document.documentElement.classList.remove("custom-cursor-active");
      window.removeEventListener("mousemove", moveCursor);
      window.removeEventListener("mouseover", handleMouseOver);
      window.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, [cursorX, cursorY]);

  if (!mounted) return null;

  // Determine cursor styles based on tier and hover state
  const isShowcase = mode === "tier1" || mode === "tier2";

  let outerSize = hovered ? 48 : 24;

  if (isShowcase && hovered) {
    outerSize = 64; // Morphs into a larger blob
  } else if (mode === "tier3" && hovered) {
    outerSize = 36; // Restrained ring grow
  }

  const outerVariants = {
    default: {
      width: outerSize,
      height: outerSize,
      // rgba(0,0,0,0), not "transparent" — keywords aren't animatable
      backgroundColor: "rgba(0, 0, 0, 0)",
      border: "2px solid #7B4B2A", // Brand cocoa
      borderRadius: "50%",
    },
    hovered: {
      width: outerSize,
      height: outerSize,
      backgroundColor: isShowcase ? "rgba(232, 168, 124, 0.25)" : "rgba(0, 0, 0, 0)", // Brand caramel opacity
      border: "2px solid #E8A87C", // Brand caramel
      borderRadius: "50%",
    }
  };

  return (
    <>
      {/* Outer ring */}
      <motion.div
        className="fixed top-0 left-0 pointer-events-none z-[9999] -translate-x-1/2 -translate-y-1/2"
        style={{
          x: cursorXSpring,
          y: cursorYSpring,
        }}
        animate={hovered ? "hovered" : "default"}
        variants={outerVariants}
        transition={{ type: "spring", stiffness: 500, damping: 28 }}
      />
      {/* Inner dot */}
      <motion.div
        className="fixed top-0 left-0 w-1.5 h-1.5 bg-cocoa rounded-full pointer-events-none z-[10000] -translate-x-1/2 -translate-y-1/2"
        style={{
          x: cursorX,
          y: cursorY,
        }}
        animate={{
          scale: clicked ? 0.8 : hovered ? 1.2 : 1,
          backgroundColor: hovered ? "#E8A87C" : "#7B4B2A",
        }}
      />
    </>
  );
}

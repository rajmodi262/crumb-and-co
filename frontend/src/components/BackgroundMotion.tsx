"use client";

import { useEffect, useRef } from "react";

/* ── Floating Crumb Particle Canvas ─────────────────────
   Lightweight canvas draws 50 tiny crumbs / sparkles that
   drift upward, rotate, and fade — giving the whole page a
   living, bakery-like atmosphere.
──────────────────────────────────────────────────────── */
function ParticleCanvas() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = document.body.scrollHeight);

    const onResize = () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = document.body.scrollHeight;
    };
    window.addEventListener("resize", onResize);

    // Particle types: crumb (round), sparkle (star), streak (line)
    type Shape = "crumb" | "sparkle" | "streak";
    interface Particle {
      x: number; y: number;
      vx: number; vy: number;
      r: number; alpha: number;
      rot: number; rotSpeed: number;
      color: string;
      shape: Shape;
      life: number; maxLife: number;
    }

    const palette = [
      "rgba(232,168,124,", // caramel
      "rgba(208,138, 92,", // caramel-dark
      "rgba(123, 75, 42,", // cocoa
      "rgba(255,208,102,", // golden
      "rgba(240,196,164,", // caramel-light
    ];

    const mkParticle = (): Particle => {
      const maxLife = 280 + Math.random() * 220;
      return {
        x: Math.random() * w,
        y: Math.random() * h,
        vx: (Math.random() - 0.5) * 0.35,
        vy: -(0.15 + Math.random() * 0.55), // float upward
        r: 1.2 + Math.random() * 3.5,
        alpha: 0,
        rot: Math.random() * Math.PI * 2,
        rotSpeed: (Math.random() - 0.5) * 0.03,
        color: palette[Math.floor(Math.random() * palette.length)],
        shape: (["crumb", "sparkle", "streak"] as Shape[])[Math.floor(Math.random() * 3)],
        life: 0,
        maxLife,
      };
    };

    const particles: Particle[] = Array.from({ length: 55 }, mkParticle);

    const drawSparkle = (ctx: CanvasRenderingContext2D, x: number, y: number, r: number, rot: number) => {
      const spikes = 4;
      const inner = r * 0.4;
      ctx.beginPath();
      for (let i = 0; i < spikes * 2; i++) {
        const angle = rot + (i * Math.PI) / spikes;
        const radius = i % 2 === 0 ? r : inner;
        if (i === 0) ctx.moveTo(x + Math.cos(angle) * radius, y + Math.sin(angle) * radius);
        else ctx.lineTo(x + Math.cos(angle) * radius, y + Math.sin(angle) * radius);
      }
      ctx.closePath();
      ctx.fill();
    };

    let animId: number;
    const animate = () => {
      ctx.clearRect(0, 0, w, h);

      particles.forEach((p, i) => {
        p.life++;
        p.x += p.vx;
        p.y += p.vy;
        p.rot += p.rotSpeed;

        // Fade in / fade out over lifetime
        const halfLife = p.maxLife * 0.5;
        p.alpha = p.life < halfLife
          ? (p.life / halfLife) * 0.55
          : ((p.maxLife - p.life) / halfLife) * 0.55;

        // Slight horizontal sinusoidal drift
        p.x += Math.sin(p.life * 0.02 + i) * 0.12;

        ctx.fillStyle = p.color + p.alpha + ")";
        ctx.strokeStyle = p.color + (p.alpha * 0.4) + ")";
        ctx.lineWidth = 0.8;

        if (p.shape === "crumb") {
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
          ctx.fill();
        } else if (p.shape === "sparkle") {
          ctx.save();
          ctx.translate(p.x, p.y);
          drawSparkle(ctx, 0, 0, p.r * 1.5, p.rot);
          ctx.restore();
        } else {
          // streak
          ctx.save();
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.beginPath();
          ctx.moveTo(0, -p.r * 2.5);
          ctx.lineTo(0, p.r * 2.5);
          ctx.strokeStyle = p.color + p.alpha + ")";
          ctx.lineWidth = p.r * 0.6;
          ctx.lineCap = "round";
          ctx.stroke();
          ctx.restore();
        }

        // Respawn when dead or out of bounds
        if (p.life >= p.maxLife || p.y < -20 || p.x < -20 || p.x > w + 20) {
          particles[i] = { ...mkParticle(), y: h * 0.9 + Math.random() * h * 0.1 };
        }
      });

      animId = requestAnimationFrame(animate);
    };

    animate();

    return () => {
      window.removeEventListener("resize", onResize);
      cancelAnimationFrame(animId);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="fixed inset-0 pointer-events-none z-0 w-full h-full"
      style={{ opacity: 0.75 }}
    />
  );
}

/* ── CSS Animated Gradient Orbs ─────────────────────────
   Six large blurred orbs drift across the background via
   CSS @keyframes — no JS needed, GPU-composited.
──────────────────────────────────────────────────────── */
function GradientOrbs() {
  type OrbStyle = {
    top?: string; left?: string; right?: string; bottom?: string;
    animationDuration: string; animationDelay: string;
  };
  const orbs: { size: string; anim: string; style: OrbStyle }[] = [
    {
      size: "w-[700px] h-[700px]",
      style: { top: "5%", left: "60%", animationDuration: "22s", animationDelay: "0s" },
      anim: "drift-1",
    },
    {
      size: "w-[500px] h-[500px]",
      style: { top: "35%", left: "-10%", animationDuration: "28s", animationDelay: "5s" },
      anim: "drift-2",
    },
    {
      size: "w-[600px] h-[600px]",
      style: { top: "55%", right: "-5%", animationDuration: "20s", animationDelay: "3s" },
      anim: "drift-1",
    },
    {
      size: "w-[450px] h-[450px]",
      style: { top: "80%", left: "20%", animationDuration: "32s", animationDelay: "8s" },
      anim: "drift-2",
    },
    {
      size: "w-[350px] h-[350px]",
      style: { top: "15%", left: "30%", animationDuration: "18s", animationDelay: "12s" },
      anim: "drift-3",
    },
    {
      size: "w-[550px] h-[550px]",
      style: { top: "70%", left: "65%", animationDuration: "25s", animationDelay: "6s" },
      anim: "drift-3",
    },
  ];

  return (
    <div className="fixed inset-0 overflow-hidden pointer-events-none z-0">
      {orbs.map((orb, i) => (
        <div
          key={i}
          className={`absolute rounded-full blur-[120px] ${orb.size}`}
          style={{
            top: orb.style.top,
            left: orb.style.left,
            right: orb.style.right,
            bottom: orb.style.bottom,
            animation: `${orb.anim === "drift-1" ? "drift-1" : orb.anim === "drift-2" ? "drift-2" : "drift-3"} ${orb.style.animationDuration} ease-in-out ${orb.style.animationDelay} infinite`,
            background: `radial-gradient(circle, ${
              i === 0 ? "rgba(232,168,124,0.18)" :
              i === 1 ? "rgba(123,75,42,0.10)" :
              i === 2 ? "rgba(208,138,92,0.12)" :
              i === 3 ? "rgba(251,191,36,0.12)" :
              i === 4 ? "rgba(255,224,178,0.18)" :
                        "rgba(123,75,42,0.08)"
            } 0%, transparent 70%)`,
          }}
        />
      ))}
    </div>
  );
}

/* ── Noise / Grain overlay ───────────────────────────────
   Very subtle SVG-filter grain on top of everything for a
   premium printed-texture feel. Animates by shifting the
   turbulence seed.
──────────────────────────────────────────────────────── */
function GrainOverlay() {
  return (
    <>
      <svg className="fixed inset-0 w-full h-full pointer-events-none z-[1] opacity-[0.028]" style={{ position: "fixed" }}>
        <filter id="grain">
          <feTurbulence
            type="fractalNoise"
            baseFrequency="0.75"
            numOctaves="4"
            stitchTiles="stitch"
          />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter="url(#grain)" />
      </svg>
    </>
  );
}

/* ── Main Export ────────────────────────────────────────── */
export default function BackgroundMotion() {
  return (
    <>
      <GradientOrbs />
      <ParticleCanvas />
      <GrainOverlay />
    </>
  );
}

"use client";

/**
 * Pastries — cute low-poly pastry meshes shared by the landing scene and the
 * Bakehouse3D page backgrounds. Pure-render components; deterministic detail
 * placement via a seeded PRNG so scenes are stable across mounts.
 */

import { useMemo } from "react";

/* Kawaii pastel palette (brand-adjacent) */
export const PASTEL = {
  blush: "#F6B8C1",
  blushDark: "#EE9AAB",
  mint: "#BCE3C5",
  lavender: "#CBBCE8",
  butter: "#F7DFA4",
  cream: "#FFF6EA",
  cocoa: "#7B4B2A",
  cocoaDark: "#5A3518",
  caramel: "#E8A87C",
  cherry: "#E5484D",
  white: "#FFFFFF",
};

export function seededRandom(seed: number) {
  return function () {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const SPRINKLE_COLORS = [PASTEL.cherry, PASTEL.mint, PASTEL.lavender, PASTEL.butter, PASTEL.white];

/* ── Donut: torus + frosting cap + sprinkles ─────────────── */
export function Donut({ frosting = PASTEL.blush, seed = 1 }: { frosting?: string; seed?: number }) {
  const sprinkles = useMemo(() => {
    const rand = seededRandom(seed);
    return Array.from({ length: 10 }, () => ({
      angle: rand() * Math.PI * 2,
      r: 0.16 + rand() * 0.1,
      rot: rand() * Math.PI,
      color: SPRINKLE_COLORS[Math.floor(rand() * SPRINKLE_COLORS.length)],
    }));
  }, [seed]);

  return (
    <group>
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[0.26, 0.13, 14, 28]} />
        <meshStandardMaterial color={PASTEL.butter} roughness={0.6} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.045, 0]} scale={[1, 1, 0.72]}>
        <torusGeometry args={[0.26, 0.115, 14, 28]} />
        <meshStandardMaterial color={frosting} roughness={0.4} />
      </mesh>
      {sprinkles.map((s, i) => (
        <mesh
          key={i}
          position={[Math.cos(s.angle) * s.r, 0.12, Math.sin(s.angle) * s.r]}
          rotation={[Math.PI / 2, 0, s.rot]}
        >
          <capsuleGeometry args={[0.012, 0.045, 3, 6]} />
          <meshStandardMaterial color={s.color} roughness={0.35} />
        </mesh>
      ))}
    </group>
  );
}

/* ── Cookie: disc + chocolate chips ──────────────────────── */
export function Cookie({ seed = 2 }: { seed?: number }) {
  const chips = useMemo(() => {
    const rand = seededRandom(seed);
    return Array.from({ length: 7 }, () => ({
      x: (rand() - 0.5) * 0.42,
      z: (rand() - 0.5) * 0.42,
      s: 0.035 + rand() * 0.025,
    }));
  }, [seed]);

  return (
    <group>
      <mesh>
        <cylinderGeometry args={[0.3, 0.32, 0.09, 20]} />
        <meshStandardMaterial color={PASTEL.caramel} roughness={0.75} />
      </mesh>
      {chips.map((c, i) => (
        <mesh key={i} position={[c.x, 0.05, c.z]}>
          <sphereGeometry args={[c.s, 8, 8]} />
          <meshStandardMaterial color={PASTEL.cocoaDark} roughness={0.5} />
        </mesh>
      ))}
    </group>
  );
}

/* ── Cupcake: wrapper + swirl + cherry ───────────────────── */
export function Cupcake({ frosting = PASTEL.blush }: { frosting?: string }) {
  return (
    <group>
      <mesh position={[0, -0.08, 0]}>
        <cylinderGeometry args={[0.2, 0.14, 0.24, 18]} />
        <meshStandardMaterial color={PASTEL.lavender} roughness={0.55} />
      </mesh>
      <mesh position={[0, 0.1, 0]}>
        <sphereGeometry args={[0.2, 18, 14]} />
        <meshStandardMaterial color={frosting} roughness={0.4} />
      </mesh>
      <mesh position={[0, 0.24, 0]}>
        <sphereGeometry args={[0.12, 14, 12]} />
        <meshStandardMaterial color={frosting} roughness={0.4} />
      </mesh>
      <mesh position={[0, 0.36, 0]}>
        <sphereGeometry args={[0.055, 12, 12]} />
        <meshStandardMaterial color={PASTEL.cherry} roughness={0.25} />
      </mesh>
    </group>
  );
}

/* ── Macaron: two shells + filling ───────────────────────── */
export function Macaron({ shell = PASTEL.mint }: { shell?: string }) {
  return (
    <group>
      <mesh position={[0, 0.06, 0]}>
        <sphereGeometry args={[0.24, 18, 10, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color={shell} roughness={0.5} />
      </mesh>
      <mesh position={[0, 0.05, 0]}>
        <cylinderGeometry args={[0.245, 0.245, 0.05, 18]} />
        <meshStandardMaterial color={shell} roughness={0.5} />
      </mesh>
      <mesh>
        <cylinderGeometry args={[0.22, 0.22, 0.06, 18]} />
        <meshStandardMaterial color={PASTEL.cream} roughness={0.45} />
      </mesh>
      <mesh position={[0, -0.05, 0]} rotation={[Math.PI, 0, 0]}>
        <cylinderGeometry args={[0.245, 0.245, 0.05, 18]} />
        <meshStandardMaterial color={shell} roughness={0.5} />
      </mesh>
      <mesh position={[0, -0.06, 0]} rotation={[Math.PI, 0, 0]}>
        <sphereGeometry args={[0.24, 18, 10, 0, Math.PI * 2, 0, Math.PI / 2]} />
        <meshStandardMaterial color={shell} roughness={0.5} />
      </mesh>
    </group>
  );
}

/* ── Random pastry picker for fields ─────────────────────── */
export function Pastry({ kind, seed }: { kind: number; seed: number }) {
  const frostings = [PASTEL.blush, PASTEL.mint, PASTEL.lavender, PASTEL.butter];
  switch (kind % 4) {
    case 0:
      return <Donut frosting={frostings[seed % 4]} seed={seed} />;
    case 1:
      return <Cookie seed={seed} />;
    case 2:
      return <Cupcake frosting={frostings[seed % 4]} />;
    default:
      return <Macaron shell={frostings[(seed + 1) % 4]} />;
  }
}

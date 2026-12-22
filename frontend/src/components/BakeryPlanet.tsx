"use client";

/**
 * BakeryPlanet v3 — "The Midnight Patisserie".
 *
 * A dark chocolate-dusk world: the glossy kawaii cake glows under a spotlight
 * on a neon-caramel pedestal while a choreographed carousel of pastries
 * orbits it and golden sugar-dust rises like fireflies. Bloom + vignette
 * postprocessing make every emissive surface glow.
 *
 * Scroll journey: dreaming hero → the cake wakes & comes forward → it
 * EXPLODES into three glowing pieces that navigate (Kitchen/Review/Theater)
 * → dive down the neon production line → the museum-night gallery of real
 * generated assets → docking CTA.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import { Suspense } from "react";
import type { MutableRefObject } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import * as THREE from "three";
import { Canvas, useFrame } from "@react-three/fiber";
import { Environment, Float, Html, Lightformer, useTexture } from "@react-three/drei";
import { Bloom, EffectComposer, Vignette } from "@react-three/postprocessing";
import { motion, useScroll, useMotionValueEvent } from "framer-motion";
import { PASTEL, seededRandom } from "./Pastries";
import { listRuns, getRun, RunState } from "@/lib/api-client";

type ScrollRef = MutableRefObject<number>;

/* Midnight palette */
const NIGHT = "#1B0E07";
const NIGHT_FOG = "#241309";
const GOLD = "#FFB35C";
const CARAMEL = PASTEL.caramel;
const COCOA_DARK = PASTEL.cocoaDark;

/* ── Camera rail ─────────────────────────────────────────── */
const RAIL: { at: number; pos: [number, number, number]; look: [number, number, number] }[] = [
  { at: 0.0, pos: [0, 0.5, 8.2], look: [0, 0.8, -4] },
  { at: 0.16, pos: [0, 0.45, 7.2], look: [0, 0.4, -1] },
  { at: 0.28, pos: [0, 0.4, 6.6], look: [0, 0.3, 0] },
  { at: 0.44, pos: [0, 0.4, 6.6], look: [0, 0.3, 0] }, // hold — explosion
  { at: 0.6, pos: [0, 0.5, 7.4], look: [0, 0.3, 0] }, // gentle drift behind the recipe
  { at: 0.68, pos: [0, -7.6, 6.4], look: [0, -8, 0] },
  { at: 0.8, pos: [5.2, -7.2, 1.2], look: [0, -8, -0.6] },
  { at: 0.9, pos: [0, -14.6, 4.6], look: [0, -15, -3] },
  { at: 1.0, pos: [0, -15.1, 1.6], look: [0, -15.4, -7] },
];

function sampleRail(offset: number, pos: THREE.Vector3, look: THREE.Vector3) {
  let i = 0;
  while (i < RAIL.length - 2 && offset > RAIL[i + 1].at) i++;
  const a = RAIL[i];
  const b = RAIL[i + 1];
  const span = Math.max(b.at - a.at, 1e-5);
  const t = THREE.MathUtils.smoothstep((offset - a.at) / span, 0, 1);
  pos.set(
    THREE.MathUtils.lerp(a.pos[0], b.pos[0], t),
    THREE.MathUtils.lerp(a.pos[1], b.pos[1], t),
    THREE.MathUtils.lerp(a.pos[2], b.pos[2], t)
  );
  look.set(
    THREE.MathUtils.lerp(a.look[0], b.look[0], t),
    THREE.MathUtils.lerp(a.look[1], b.look[1], t),
    THREE.MathUtils.lerp(a.look[2], b.look[2], t)
  );
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const ease = (t: number) => t * t * (3 - 2 * t);

/* Camera rig with subtle mouse parallax */
function CameraRig({ scrollRef }: { scrollRef: ScrollRef }) {
  const scratch = useRef({ pos: new THREE.Vector3(), look: new THREE.Vector3() });
  const mouse = useRef({ x: 0, y: 0 });

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      mouse.current.x = (e.clientX / window.innerWidth - 0.5) * 2;
      mouse.current.y = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("mousemove", onMove);
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  useFrame(({ camera }) => {
    const { pos, look } = scratch.current;
    sampleRail(scrollRef.current, pos, look);
    pos.x += mouse.current.x * 0.35;
    pos.y += -mouse.current.y * 0.22;
    camera.position.lerp(pos, 0.08);
    camera.lookAt(look);
  });
  return null;
}

/* ── Glossy material helpers ─────────────────────────────── */
function Frosting({ color }: { color: string }) {
  return (
    <meshPhysicalMaterial
      color={color}
      roughness={0.22}
      clearcoat={1}
      clearcoatRoughness={0.12}
      sheen={0.6}
      sheenColor={"#ffffff"}
    />
  );
}

function Sponge({ color }: { color: string }) {
  return <meshStandardMaterial color={color} roughness={0.55} />;
}

/* ── Kawaii glossy pastries (midnight edition) ───────────── */
const SPRINKLE_COLORS = [PASTEL.cherry, PASTEL.mint, PASTEL.lavender, PASTEL.butter, "#fff"];

function GlossyDonut({ frosting, seed }: { frosting: string; seed: number }) {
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
        <torusGeometry args={[0.26, 0.13, 18, 36]} />
        <Sponge color={PASTEL.butter} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0.045, 0]} scale={[1, 1, 0.72]}>
        <torusGeometry args={[0.26, 0.115, 18, 36]} />
        <Frosting color={frosting} />
      </mesh>
      {sprinkles.map((s, i) => (
        <mesh key={i} position={[Math.cos(s.angle) * s.r, 0.12, Math.sin(s.angle) * s.r]} rotation={[Math.PI / 2, 0, s.rot]}>
          <capsuleGeometry args={[0.012, 0.045, 3, 6]} />
          <meshStandardMaterial color={s.color} emissive={s.color} emissiveIntensity={0.35} roughness={0.3} />
        </mesh>
      ))}
    </group>
  );
}

function GlossyCupcake({ frosting }: { frosting: string }) {
  return (
    <group>
      <mesh position={[0, -0.08, 0]}>
        <cylinderGeometry args={[0.2, 0.14, 0.24, 24]} />
        <Frosting color={PASTEL.lavender} />
      </mesh>
      <mesh position={[0, 0.1, 0]}>
        <sphereGeometry args={[0.2, 24, 18]} />
        <Frosting color={frosting} />
      </mesh>
      <mesh position={[0, 0.24, 0]}>
        <sphereGeometry args={[0.12, 18, 14]} />
        <Frosting color={frosting} />
      </mesh>
      <mesh position={[0, 0.36, 0]}>
        <sphereGeometry args={[0.055, 14, 14]} />
        <meshStandardMaterial color={PASTEL.cherry} emissive={PASTEL.cherry} emissiveIntensity={0.5} roughness={0.2} />
      </mesh>
    </group>
  );
}

function GlossyMacaron({ shell }: { shell: string }) {
  return (
    <group>
      <mesh position={[0, 0.055, 0]}>
        <cylinderGeometry args={[0.24, 0.245, 0.1, 24]} />
        <Frosting color={shell} />
      </mesh>
      <mesh>
        <cylinderGeometry args={[0.215, 0.215, 0.06, 24]} />
        <meshStandardMaterial color={"#FFF6EA"} roughness={0.4} />
      </mesh>
      <mesh position={[0, -0.055, 0]}>
        <cylinderGeometry args={[0.245, 0.24, 0.1, 24]} />
        <Frosting color={shell} />
      </mesh>
    </group>
  );
}

function GlossyCookie({ seed }: { seed: number }) {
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
        <cylinderGeometry args={[0.3, 0.32, 0.09, 24]} />
        <Sponge color={CARAMEL} />
      </mesh>
      {chips.map((c, i) => (
        <mesh key={i} position={[c.x, 0.05, c.z]}>
          <sphereGeometry args={[c.s, 10, 10]} />
          <meshStandardMaterial color={COCOA_DARK} roughness={0.4} />
        </mesh>
      ))}
    </group>
  );
}

function GlossyPastry({ kind, seed }: { kind: number; seed: number }) {
  const frostings = [PASTEL.blush, PASTEL.mint, PASTEL.lavender, PASTEL.butter];
  switch (kind % 4) {
    case 0:
      return <GlossyDonut frosting={frostings[seed % 4]} seed={seed} />;
    case 1:
      return <GlossyCookie seed={seed} />;
    case 2:
      return <GlossyCupcake frosting={frostings[seed % 4]} />;
    default:
      return <GlossyMacaron shell={frostings[(seed + 1) % 4]} />;
  }
}

/* ── The hero cake (glossy, faced, separable) ────────────── */
function Sprinkles({ radius, y, count, seed }: { radius: number; y: number; count: number; seed: number }) {
  const items = useMemo(() => {
    const rand = seededRandom(seed);
    return Array.from({ length: count }, () => ({
      a: rand() * Math.PI * 2,
      r: rand() * radius,
      rot: rand() * Math.PI,
      c: SPRINKLE_COLORS[Math.floor(rand() * SPRINKLE_COLORS.length)],
    }));
  }, [count, radius, seed]);
  return (
    <>
      {items.map((s, i) => (
        <mesh key={i} position={[Math.cos(s.a) * s.r, y, Math.sin(s.a) * s.r]} rotation={[Math.PI / 2, 0, s.rot]}>
          <capsuleGeometry args={[0.018, 0.07, 3, 6]} />
          <meshStandardMaterial color={s.c} emissive={s.c} emissiveIntensity={0.45} roughness={0.3} />
        </mesh>
      ))}
    </>
  );
}

function Drips({ radius, y, count, color }: { radius: number; y: number; count: number; color: string }) {
  const drips = useMemo(() => {
    const rand = seededRandom(31);
    return Array.from({ length: count }, (_, i) => ({
      a: (i / count) * Math.PI * 2,
      len: 0.14 + rand() * 0.2,
    }));
  }, [count]);
  return (
    <>
      {drips.map((d, i) => (
        <group key={i} position={[Math.cos(d.a) * radius, y, Math.sin(d.a) * radius]}>
          <mesh position={[0, -d.len / 2, 0]} scale={[1, d.len / 0.12, 1]}>
            <sphereGeometry args={[0.075, 12, 12]} />
            <Frosting color={color} />
          </mesh>
        </group>
      ))}
    </>
  );
}

function Face() {
  return (
    <group>
      <mesh position={[-0.28, 0.05, 0.99]}>
        <sphereGeometry args={[0.065, 14, 14]} />
        <meshStandardMaterial color={"#2A160B"} roughness={0.25} />
      </mesh>
      <mesh position={[0.28, 0.05, 0.99]}>
        <sphereGeometry args={[0.065, 14, 14]} />
        <meshStandardMaterial color={"#2A160B"} roughness={0.25} />
      </mesh>
      <mesh position={[0, -0.12, 1.0]} rotation={[0, 0, Math.PI + 0.5]}>
        <torusGeometry args={[0.13, 0.028, 8, 18, Math.PI * 0.65]} />
        <meshStandardMaterial color={"#2A160B"} roughness={0.25} />
      </mesh>
      <mesh position={[-0.52, -0.08, 0.88]} scale={[1, 0.6, 0.4]}>
        <sphereGeometry args={[0.09, 12, 12]} />
        <meshStandardMaterial color={PASTEL.blushDark} emissive={PASTEL.blushDark} emissiveIntensity={0.25} roughness={0.5} />
      </mesh>
      <mesh position={[0.52, -0.08, 0.88]} scale={[1, 0.6, 0.4]}>
        <sphereGeometry args={[0.09, 12, 12]} />
        <meshStandardMaterial color={PASTEL.blushDark} emissive={PASTEL.blushDark} emissiveIntensity={0.25} roughness={0.5} />
      </mesh>
    </group>
  );
}

const PIECES = [
  { key: "top", target: [-2.9, 0.75, 0.4], spin: 1.2, label: "Kitchen", icon: "🧑‍🍳", href: "/run", blurb: "Fire the ovens & watch the agents bake" },
  { key: "mid", target: [0, -0.3, 0.8], spin: -0.8, label: "Review", icon: "✅", href: "/review", blurb: "Stamp the dossiers at the approval desk" },
  { key: "base", target: [2.9, 0.6, 0.4], spin: 0.9, label: "Theater", icon: "🎭", href: "/assets", blurb: "Walk the gallery of finished assets" },
] as const;

function HeroCake({ scrollRef }: { scrollRef: ScrollRef }) {
  const router = useRouter();
  const rootRef = useRef<THREE.Group>(null);
  const pedestalRef = useRef<THREE.Mesh>(null);
  const pieceRefs = useRef<(THREE.Group | null)[]>([]);
  const [labelsOn, setLabelsOn] = useState(false);

  useFrame(({ clock }) => {
    const s = scrollRef.current;
    const t = clock.getElapsedTime();
    if (!rootRef.current) return;

    const emerge = ease(clamp01((s - 0.1) / 0.18));
    const boom = ease(clamp01((s - 0.3) / 0.12));
    const fade = 1 - ease(clamp01((s - 0.44) / 0.08));

    rootRef.current.position.z = THREE.MathUtils.lerp(-10, 0.6, emerge);
    rootRef.current.position.y = THREE.MathUtils.lerp(1.4, 0.15, emerge) + Math.sin(t * 0.8) * 0.07 * (1 - boom);
    rootRef.current.rotation.y = (1 - emerge) * t * 0.25;
    const grow = THREE.MathUtils.lerp(0.68, 0.95, emerge);
    rootRef.current.scale.setScalar(Math.max(grow * fade, 0.0001));
    rootRef.current.visible = fade > 0.01;

    if (pedestalRef.current) {
      const mat = pedestalRef.current.material as THREE.MeshStandardMaterial;
      mat.emissiveIntensity = (1.6 + Math.sin(t * 2.2) * 0.5) * (1 - boom);
    }

    PIECES.forEach((p, i) => {
      const g = pieceRefs.current[i];
      if (!g) return;
      g.position.set(p.target[0] * boom, p.target[1] * boom, p.target[2] * boom);
      g.rotation.y = boom * p.spin;
      g.rotation.z = boom * p.spin * 0.25;
    });

    const shouldLabel = boom > 0.85 && fade > 0.5;
    setLabelsOn((prev) => (prev === shouldLabel ? prev : shouldLabel));
  });

  return (
    <group ref={rootRef}>
      {/* glowing pedestal ring */}
      <mesh ref={pedestalRef} position={[0, -1.18, 0]} rotation={[Math.PI / 2, 0, 0]}>
        <torusGeometry args={[1.9, 0.045, 12, 64]} />
        <meshStandardMaterial color={GOLD} emissive={GOLD} emissiveIntensity={1.8} roughness={0.3} />
      </mesh>

      {/* base tier → Theater */}
      <group ref={(el) => void (pieceRefs.current[2] = el)}>
        <mesh position={[0, -0.62, 0]}>
          <cylinderGeometry args={[1.45, 1.5, 0.8, 48]} />
          <Sponge color={PASTEL.cocoa} />
        </mesh>
        <Drips radius={1.42} y={-0.24} count={14} color={PASTEL.blush} />
        <mesh position={[0, -0.2, 0]}>
          <torusGeometry args={[1.46, 0.09, 14, 48]} />
          <Frosting color={PASTEL.blush} />
        </mesh>
        <PieceLabel piece={PIECES[2]} visible={labelsOn} onGo={(h) => router.push(h)} yOffset={-0.6} />
      </group>

      {/* middle tier (face) → Review */}
      <group ref={(el) => void (pieceRefs.current[1] = el)}>
        <mesh>
          <cylinderGeometry args={[1.0, 1.05, 0.75, 44]} />
        <Frosting color={"#FFF3E4"} />
        </mesh>
        <Drips radius={0.99} y={0.36} count={11} color={PASTEL.mint} />
        <mesh position={[0, 0.38, 0]}>
          <torusGeometry args={[1.0, 0.07, 14, 44]} />
          <Frosting color={PASTEL.mint} />
        </mesh>
        <Face />
        <PieceLabel piece={PIECES[1]} visible={labelsOn} onGo={(h) => router.push(h)} yOffset={-0.05} />
      </group>

      {/* top tier + cherry → Kitchen */}
      <group ref={(el) => void (pieceRefs.current[0] = el)}>
        <mesh position={[0, 0.66, 0]}>
          <cylinderGeometry args={[0.58, 0.62, 0.5, 40]} />
          <Frosting color={PASTEL.blush} />
        </mesh>
        <Sprinkles radius={0.45} y={0.93} count={16} seed={12} />
        <mesh position={[0, 1.02, 0]}>
          <sphereGeometry args={[0.15, 20, 20]} />
          <meshPhysicalMaterial color={PASTEL.cherry} emissive={PASTEL.cherry} emissiveIntensity={0.6} roughness={0.1} clearcoat={1} />
        </mesh>
        <PieceLabel piece={PIECES[0]} visible={labelsOn} onGo={(h) => router.push(h)} yOffset={0.7} />
      </group>
    </group>
  );
}

function PieceLabel({
  piece, visible, onGo, yOffset,
}: {
  piece: (typeof PIECES)[number]; visible: boolean; onGo: (href: string) => void; yOffset: number;
}) {
  return (
    <Html center position={[0, yOffset - 1.15, 0]} distanceFactor={7}>
      <button
        onClick={() => onGo(piece.href)}
        style={{
          pointerEvents: visible ? "auto" : "none",
          opacity: visible ? 1 : 0,
          transform: visible ? "translateY(0)" : "translateY(10px)",
          transition: "opacity 0.5s, transform 0.5s",
          background: "rgba(34, 19, 9, 0.82)",
          backdropFilter: "blur(10px)",
          border: "1px solid rgba(255, 179, 92, 0.45)",
          boxShadow: "0 0 24px rgba(255,179,92,0.25), 0 12px 32px rgba(0,0,0,0.5)",
          borderRadius: 16,
          padding: "10px 16px",
          cursor: "pointer",
          textAlign: "center",
          width: 172,
        }}
      >
        <div style={{ fontSize: 22 }}>{piece.icon}</div>
        <div style={{ fontWeight: 900, fontSize: 13, letterSpacing: "0.14em", textTransform: "uppercase", color: "#FFD9A8" }}>
          {piece.label}
        </div>
        <div style={{ fontSize: 10, color: "rgba(255, 231, 200, 0.75)", marginTop: 2, lineHeight: 1.35 }}>{piece.blurb}</div>
      </button>
    </Html>
  );
}

/* ── The pastry carousel — choreographed, not scattered ──── */
function PastryCarousel({ scrollRef }: { scrollRef: ScrollRef }) {
  const ref = useRef<THREE.Group>(null);
  const items = useMemo(
    () =>
      Array.from({ length: 10 }, (_, i) => ({
        angle: (i / 10) * Math.PI * 2,
        kind: i % 4,
        seed: i * 7 + 3,
        scale: 0.85 + (i % 3) * 0.12,
      })),
    []
  );

  useFrame(({ clock }) => {
    if (!ref.current) return;
    const s = scrollRef.current;
    const t = clock.getElapsedTime();
    ref.current.rotation.y = t * 0.12;
    // carousel expands away during the explosion so it never clutters it
    const spread = 1 + ease(clamp01((s - 0.3) / 0.12)) * 2.2;
    ref.current.scale.setScalar(spread);
    const fade = 1 - ease(clamp01((s - 0.42) / 0.1));
    ref.current.visible = fade > 0.02;
  });

  return (
    <group ref={ref} position={[0, 0.2, 0]}>
      {items.map((it, i) => (
        <group key={i} rotation={[0, it.angle, 0]}>
          <Float speed={1.6} floatIntensity={0.5} rotationIntensity={0.4}>
            <group position={[3.1, Math.sin(it.angle * 3) * 0.5, 0]} scale={it.scale}>
              <GlossyPastry kind={it.kind} seed={it.seed} />
            </group>
          </Float>
        </group>
      ))}
    </group>
  );
}

/* ── Rising golden sugar-dust ────────────────────────────── */
function GoldDust() {
  const ref = useRef<THREE.Points>(null);
  const positions = useMemo(() => {
    const rand = seededRandom(77);
    const arr = new Float32Array(500 * 3);
    for (let i = 0; i < 500; i++) {
      arr[i * 3] = (rand() - 0.5) * 16;
      arr[i * 3 + 1] = 3 - rand() * 22;
      arr[i * 3 + 2] = (rand() - 0.5) * 12;
    }
    return arr;
  }, []);

  useFrame((_, delta) => {
    if (!ref.current) return;
    const pos = ref.current.geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < pos.count; i++) {
      let y = pos.getY(i) + delta * 0.25;
      if (y > 3.5) y = -19;
      pos.setY(i, y);
    }
    pos.needsUpdate = true;
  });

  return (
    <points ref={ref}>
      <bufferGeometry>
        <bufferAttribute attach="attributes-position" args={[positions, 3]} />
      </bufferGeometry>
      <pointsMaterial
        size={0.055}
        color={GOLD}
        transparent
        opacity={0.9}
        sizeAttenuation
        depthWrite={false}
        blending={THREE.AdditiveBlending}
      />
    </points>
  );
}

/* ── Neon production line ────────────────────────────────── */
const STATIONS = [
  { icon: "🔍", name: "Researcher" },
  { icon: "📊", name: "Analyst" },
  { icon: "🎯", name: "Strategist" },
  { icon: "📅", name: "Planner" },
  { icon: "✍️", name: "Copywriter" },
  { icon: "🎨", name: "Visual" },
  { icon: "🎬", name: "Video" },
  { icon: "🛡️", name: "QA" },
  { icon: "📦", name: "Packaging" },
];

function ProductionLine({ scrollRef }: { scrollRef: ScrollRef }) {
  const [active, setActive] = useState(-1);

  const stationPositions = useMemo(
    () =>
      STATIONS.map((_, i) => {
        const a = (i / (STATIONS.length - 1) - 0.5) * Math.PI * 0.85;
        return new THREE.Vector3(Math.sin(a) * 4.6, -8, -Math.cos(a) * 2.2);
      }),
    []
  );

  const curve = useMemo(
    () => new THREE.CatmullRomCurve3(stationPositions, false, "catmullrom", 0.6),
    [stationPositions]
  );

  const pulseRefs = useRef<(THREE.Mesh | null)[]>([]);

  useFrame(({ clock }) => {
    const seg = (scrollRef.current - 0.66) / (0.9 - 0.66);
    const idx = seg >= 0 && seg <= 1 ? Math.min(8, Math.floor(seg * 9)) : -1;
    setActive((prev) => (prev === idx ? prev : idx));

    const t = clock.getElapsedTime();
    pulseRefs.current.forEach((mesh, i) => {
      if (!mesh) return;
      const p = curve.getPointAt((t * 0.06 + i / 4) % 1);
      mesh.position.copy(p);
      mesh.position.y += 0.35;
    });
  });

  return (
    <group>
      <mesh>
        <tubeGeometry args={[curve, 140, 0.035, 12, false]} />
        <meshStandardMaterial color={GOLD} emissive={GOLD} emissiveIntensity={1.4} roughness={0.25} />
      </mesh>
      {[0, 1, 2, 3].map((i) => (
        <mesh key={i} ref={(el) => void (pulseRefs.current[i] = el)}>
          <sphereGeometry args={[0.09, 16, 16]} />
          <meshStandardMaterial color={"#ffdba8"} emissive={"#ffcf8a"} emissiveIntensity={3.4} />
        </mesh>
      ))}
      {STATIONS.map((s, i) => {
        const p = stationPositions[i];
        const isActive = i === active;
        return (
          <group key={s.name} position={[p.x, p.y, p.z]}>
            <mesh position={[0, 0.1, 0]}>
              <cylinderGeometry args={[0.5, 0.58, 0.22, 32]} />
              <meshStandardMaterial
                color={isActive ? PASTEL.blush : "#3A2213"}
                emissive={isActive ? PASTEL.blushDark : GOLD}
                emissiveIntensity={isActive ? 1.2 : 0.12}
                roughness={0.35}
              />
            </mesh>
            <Float speed={2} floatIntensity={0.25} rotationIntensity={0.15}>
              <Html center position={[0, 0.85, 0]} style={{ pointerEvents: "none", userSelect: "none" }} transform distanceFactor={6}>
                <div
                  style={{
                    textAlign: "center",
                    transition: "transform 0.4s, opacity 0.4s",
                    transform: isActive ? "scale(1.35)" : "scale(1)",
                    opacity: isActive ? 1 : 0.8,
                  }}
                >
                  <div style={{ fontSize: 30 }}>{s.icon}</div>
                  <div style={{ fontSize: 9, fontWeight: 800, letterSpacing: "0.18em", textTransform: "uppercase", color: isActive ? "#FFD9A8" : "#C9975F" }}>
                    {s.name}
                  </div>
                </div>
              </Html>
            </Float>
          </group>
        );
      })}
    </group>
  );
}

/* ── Museum-night gallery ─────────────────────────────────── */
function GalleryHall() {
  const textures = useTexture(["/gallery/g1.png", "/gallery/g2.png", "/gallery/g3.png"]);
  textures.forEach((t) => (t.colorSpace = THREE.SRGBColorSpace));

  const frames = useMemo(
    () =>
      Array.from({ length: 6 }, (_, i) => ({
        x: i % 2 === 0 ? -1.75 : 1.75,
        z: -1.2 - i * 1.55,
        ry: i % 2 === 0 ? 0.42 : -0.42,
        tex: i % 3,
      })),
    []
  );

  return (
    <group position={[0, -15, 0]}>
      {frames.map((f, i) => (
        <Float key={i} speed={1.4} floatIntensity={0.3} rotationIntensity={0.06}>
          <group position={[f.x, 0, f.z]} rotation={[0, f.ry, 0]}>
            <mesh position={[0, 0, -0.03]}>
              <boxGeometry args={[1.18, 1.46, 0.05]} />
              <meshStandardMaterial color={"#3A2213"} roughness={0.4} />
            </mesh>
            <mesh>
              <planeGeometry args={[1.04, 1.3]} />
              <meshBasicMaterial map={textures[f.tex]} toneMapped={false} />
            </mesh>
            {/* picture light */}
            <pointLight position={[0, 0.9, 0.5]} intensity={2.2} color={GOLD} distance={2.6} />
          </group>
        </Float>
      ))}
      <pointLight position={[0, 0.4, -9]} intensity={16} color={GOLD} distance={12} />
    </group>
  );
}

/* ── Scene ────────────────────────────────────────────────── */
function Scene({ scrollRef }: { scrollRef: ScrollRef }) {
  return (
    <>
      <color attach="background" args={[NIGHT]} />
      <fog attach="fog" args={[NIGHT_FOG, 10, 26]} />
      <ambientLight intensity={0.35} />
      <spotLight position={[0, 6, 4]} angle={0.55} penumbra={0.9} intensity={26} color={"#FFE0B8"} />
      <pointLight position={[-5, -8, 4]} intensity={8} color={CARAMEL} distance={16} />
      <pointLight position={[4, 1, -4]} intensity={5} color={PASTEL.blushDark} distance={14} />

      {/* Local light-studio for reflections — no network fetch */}
      <Environment resolution={64}>
        <Lightformer intensity={2.2} position={[0, 4, -4]} scale={[8, 3, 1]} color="#FFE2BC" />
        <Lightformer intensity={1.2} position={[-5, 1, 2]} rotation={[0, Math.PI / 2, 0]} scale={[6, 2, 1]} color="#F6B8C1" />
        <Lightformer intensity={1.0} position={[5, -1, 2]} rotation={[0, -Math.PI / 2, 0]} scale={[6, 2, 1]} color="#FFB35C" />
      </Environment>

      <CameraRig scrollRef={scrollRef} />
      <HeroCake scrollRef={scrollRef} />
      <PastryCarousel scrollRef={scrollRef} />
      <GoldDust />
      <ProductionLine scrollRef={scrollRef} />
      <Suspense fallback={null}>
        <GalleryHall />
      </Suspense>

      <EffectComposer>
        <Bloom luminanceThreshold={0.55} intensity={0.85} mipmapBlur radius={0.7} />
        <Vignette eskil={false} offset={0.18} darkness={0.78} />
      </EffectComposer>
    </>
  );
}

/* ── DOM overlay (midnight typography) ────────────────────── */
function RecipeCard({
  step,
  icon,
  title,
  children,
}: {
  step: number;
  icon: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 26, rotate: step % 2 ? 1 : -1 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ delay: step * 0.08, duration: 0.55 }}
      className="gold-border rounded-2xl p-5 text-left"
    >
      <div className="flex items-center gap-3 mb-3">
        <span className="medallion !w-[44px] !h-[44px] !text-lg shrink-0">{icon}</span>
        <div>
          <p className="text-[9px] font-bold uppercase tracking-[0.25em] text-caramel">
            Step {step} of the brief
          </p>
          <h3 className="font-heading font-bold text-lg text-cream-light leading-tight">{title}</h3>
        </div>
      </div>
      <div className="text-xs leading-relaxed" style={{ color: "rgba(255,236,210,0.75)" }}>
        {children}
      </div>
    </motion.div>
  );
}

function RecipeSection({ recipe }: { recipe: RunState | null }) {
  const biz = recipe?.business as Record<string, unknown> | null | undefined;
  const pack = recipe?.source_pack as Record<string, unknown> | null | undefined;
  const analysis = recipe?.analysis;
  const strategy = recipe?.strategy;
  const products = (biz?.products as { name: string }[] | undefined) || [];
  const offers = (pack?.offers as unknown[] | undefined) || [];
  const captions = (pack?.sample_captions as unknown[] | undefined) || [];

  return (
    <section className="min-h-screen flex items-center justify-center py-16 px-4">
      <div className="max-w-5xl w-full">
        <div className="text-center mb-8">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-caramel mb-2">
            The recipe — steps 1 to 4
          </p>
          <h2 className="font-heading font-bold text-4xl gradient-text">
            Before anything bakes, the thinking
          </h2>
          <p className="text-sm mt-2" style={{ color: "rgba(255,236,210,0.6)" }}>
            Live from the latest completed run — define → source → analyze → strategize.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          <RecipeCard step={1} icon="📇" title="The Shop, defined">
            <p className="font-bold text-cream-light">
              {(biz?.name as string) || "Crumb & Co."} ·{" "}
              <span className="font-normal">{(biz?.category as string) || "eggless artisan bakery"}</span>
            </p>
            <p className="mt-1">{(biz?.location as string) || "Pune, Maharashtra, India"}</p>
            <p className="mt-2">
              {products.length > 0
                ? products.map((p) => p.name).join(" · ")
                : "Celebration cakes · cookie jars · gifting boxes"}
            </p>
            <p className="mt-2 italic opacity-80">
              Goal: {((biz?.commercial_goal as string) || "drive WhatsApp/DM orders ahead of the festive season").slice(0, 110)}
            </p>
          </RecipeCard>

          <RecipeCard step={2} icon="🗂️" title="The synthetic source pack">
            <p className="italic">
              &ldquo;{((pack?.bio as string) || "🍰 Eggless bakery in Pune | cakes, cookies & gifting boxes").slice(0, 100)}&rdquo;
            </p>
            <p className="mt-2">
              {offers.length || 7} offers · {captions.length || 3} sample captions · full website copy
            </p>
            <span className="inline-block mt-2 px-2.5 py-1 rounded-full border border-emerald-400/40 text-emerald-300 text-[10px] font-bold uppercase tracking-wider">
              ✓ 100% synthetic — no private data
            </span>
          </RecipeCard>

          <RecipeCard step={3} icon="🔍" title="The analysis">
            <div className="flex flex-wrap gap-1.5">
              {(analysis?.observed_facts || ["Home-based, orders via DM/WhatsApp", "100% eggless as core differentiator"])
                .slice(0, 2)
                .map((f, i) => (
                  <span key={i} className="px-2 py-1 rounded-full bg-emerald-500/10 border border-emerald-400/30 text-emerald-200 text-[10px]">
                    ✓ {f.slice(0, 52)}{f.length > 52 ? "…" : ""}
                  </span>
                ))}
              {(analysis?.assumptions || ["Young professionals discover via Instagram"])
                .slice(0, 2)
                .map((f, i) => (
                  <span key={i} className="px-2 py-1 rounded-full bg-amber-500/10 border border-amber-400/30 text-amber-200 text-[10px] italic">
                    ？ {f.slice(0, 52)}{f.length > 52 ? "…" : ""}
                  </span>
                ))}
            </div>
            <p className="mt-2 opacity-70">
              Facts kept strictly apart from assumptions — the human confirms at Gate&nbsp;1.
            </p>
          </RecipeCard>

          <RecipeCard step={4} icon="🧭" title="The first-week strategy">
            <p className="italic">
              &ldquo;{((strategy?.week_objective as string) || "Establish Crumb & Co. as Pune's go-to eggless bakery and drive DM orders").slice(0, 110)}…&rdquo;
            </p>
            <p className="mt-2">
              {(strategy?.content_pillars?.length || 5)} content pillars ·{" "}
              {(strategy?.ctas?.length || 4)} CTAs · mix: 5 posts + 2 reels
            </p>
            <div className="flex flex-wrap gap-1.5 mt-2">
              {(strategy?.content_pillars || ["Behind-the-Bake", "Celebration Moments", "Festive Gifting"])
                .slice(0, 3)
                .map((p, i) => (
                  <span key={i} className="px-2 py-1 rounded-full bg-caramel/15 border border-caramel/35 text-caramel text-[10px] font-bold">
                    {p.split("—")[0].split("(")[0].trim().slice(0, 26)}
                  </span>
                ))}
            </div>
          </RecipeCard>
        </div>
      </div>
    </section>
  );
}

function OverlayContent({ recipe }: { recipe: RunState | null }) {
  return (
    <div style={{ width: "100vw" }} className="text-cream">
      <section className="relative h-screen flex flex-col items-center justify-center text-center px-6">
        {/* the shop awning */}
        <motion.div
          initial={{ y: -60, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          transition={{ delay: 0.1, type: "spring", stiffness: 120, damping: 16 }}
          className="awning !absolute top-16 inset-x-0 h-11 z-20"
        />
        {/* hanging wooden sign */}
        <motion.div
          initial={{ opacity: 0, y: -20 }}
          animate={{ opacity: 1, y: 0, rotate: [-2, 2, -2] }}
          transition={{ delay: 0.6, rotate: { repeat: Infinity, duration: 5, ease: "easeInOut" } }}
          className="absolute top-32 right-8 md:right-20 z-20 origin-top hidden sm:block"
        >
          <div className="w-px h-8 bg-[#8B6238] mx-auto" />
          <div className="wood-light rounded-lg px-4 py-2 text-center">
            <p className="text-[10px] font-black uppercase tracking-[0.2em] text-[#FFE7C8]">Est. ₹0</p>
            <p className="text-[8px] font-bold uppercase tracking-[0.15em] text-[#FFD9A8]/70">9 agents baking</p>
          </div>
        </motion.div>

        <motion.p
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.2 }}
          className="text-[11px] font-bold uppercase tracking-[0.4em] text-caramel mb-5"
        >
          An autonomous 9-agent content universe
        </motion.p>
        <motion.h1
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.35 }}
          className="goldleaf font-black leading-[0.95] text-6xl md:text-8xl select-none"
        >
          Crumb &amp; Co.
        </motion.h1>
        <motion.p
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5 }}
          className="mt-6 max-w-md text-sm md:text-base leading-relaxed"
          style={{ color: "rgba(255, 236, 210, 0.72)" }}
        >
          Midnight in the patisserie. Nine AI agents bake a week of content for
          exactly ₹0 — scroll, and wake the little cake.
        </motion.p>
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.65 }}
          className="mt-9 flex gap-4"
        >
          <Link
            href="/run"
            className="px-7 py-3 rounded-full font-bold transition-all hover:scale-105"
            style={{ background: "#FFB35C", color: "#2A160B", boxShadow: "0 0 32px rgba(255,179,92,0.45)" }}
          >
            Fire the Ovens
          </Link>
          <Link
            href="/assets"
            className="px-7 py-3 rounded-full font-bold border transition-all hover:scale-105"
            style={{ borderColor: "rgba(255,179,92,0.5)", color: "#FFD9A8" }}
          >
            Asset Theater
          </Link>
        </motion.div>
        <motion.p
          animate={{ y: [0, 8, 0] }}
          transition={{ repeat: Infinity, duration: 2 }}
          className="absolute bottom-8 left-1/2 -translate-x-1/2 text-[10px] font-bold uppercase tracking-[0.3em]"
          style={{ color: "rgba(255, 217, 168, 0.6)" }}
        >
          Scroll — it&apos;s waking up ↓
        </motion.p>
      </section>

      <section className="h-screen flex items-end justify-center pb-16">
        <div className="text-center max-w-sm px-6">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-caramel mb-2">Hello there</p>
          <h2 className="font-heading font-bold text-3xl" style={{ color: "#FFF3E0" }}>Here it comes…</h2>
        </div>
      </section>

      <section className="h-screen flex items-start justify-center pt-24">
        <div className="text-center max-w-md px-6">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-caramel mb-2">Pick a slice</p>
          <h2 className="font-heading font-bold text-4xl" style={{ color: "#FFF3E0" }}>The cake splits three ways</h2>
          <p className="text-sm mt-3" style={{ color: "rgba(255,236,210,0.65)" }}>
            Each glowing piece is a doorway — tap one to jump straight in.
          </p>
        </div>
      </section>

      {/* Steps 1-4 of the brief, live from the latest run */}
      <RecipeSection recipe={recipe} />

      <section className="h-screen flex items-end justify-center pb-20">
        <div className="text-center max-w-lg px-6">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-caramel mb-3">The production line</p>
          <h2 className="font-heading font-bold text-4xl" style={{ color: "#FFF3E0" }}>Nine agents, one glowing pipeline</h2>
          <p className="text-sm mt-3" style={{ color: "rgba(255,236,210,0.65)" }}>
            Golden pulses carry the work station to station through the dark.
          </p>
        </div>
      </section>
      <section className="h-screen" />

      <section className="h-screen flex items-end justify-center pb-24">
        <div className="text-center max-w-md px-6">
          <p className="text-[11px] font-bold uppercase tracking-[0.3em] text-caramel mb-3">The gallery hall</p>
          <h2 className="font-heading font-bold text-4xl" style={{ color: "#FFF3E0" }}>Real AI-crafted assets</h2>
          <p className="text-sm mt-3" style={{ color: "rgba(255,236,210,0.65)" }}>
            Lit like a museum at midnight — every frame generated by the pipeline.
          </p>
        </div>
      </section>

      <section className="h-screen flex items-center justify-center">
        <div className="text-center px-6">
          <div className="flex items-center justify-center gap-10 mb-8">
            {[
              ["9", "AI agents"],
              ["7", "assets / week"],
              ["₹0", "total cost"],
            ].map(([num, label]) => (
              <div key={label}>
                <div className="font-heading font-black text-5xl" style={{ color: "#FFF3E0" }}>{num}</div>
                <div className="text-[10px] font-bold uppercase tracking-[0.25em] mt-1" style={{ color: "rgba(255,217,168,0.7)" }}>
                  {label}
                </div>
              </div>
            ))}
          </div>
          <Link
            href="/run"
            className="inline-block px-10 py-4 rounded-full font-bold text-lg transition-all hover:scale-105"
            style={{ background: "#FFB35C", color: "#2A160B", boxShadow: "0 0 42px rgba(255,179,92,0.5)" }}
          >
            Enter the Kitchen →
          </Link>
        </div>
      </section>
    </div>
  );
}

/* ── Static fallback ──────────────────────────────────────── */
function StaticHero() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center text-center px-6" style={{ background: NIGHT }}>
      <p className="text-[11px] font-bold uppercase tracking-[0.35em] text-caramel mb-4">
        An autonomous 9-agent content universe
      </p>
      <h1 className="font-heading font-black leading-[0.9] text-6xl md:text-8xl" style={{ color: "#FFF3E0" }}>
        Crumb <span style={{ color: "#FFB35C" }}>&amp; Co.</span>
      </h1>
      <p className="mt-5 max-w-md text-sm leading-relaxed" style={{ color: "rgba(255,236,210,0.7)" }}>
        Midnight in the patisserie — nine AI agents bake a week of content for ₹0.
      </p>
      <div className="mt-8 flex gap-4">
        <Link href="/run" className="px-7 py-3 rounded-full font-bold" style={{ background: "#FFB35C", color: "#2A160B" }}>
          Fire the Ovens
        </Link>
        <Link href="/assets" className="px-7 py-3 rounded-full font-bold border" style={{ borderColor: "rgba(255,179,92,0.5)", color: "#FFD9A8" }}>
          Asset Theater
        </Link>
      </div>
    </div>
  );
}

/* ── Root ─────────────────────────────────────────────────── */
export default function BakeryPlanet() {
  const [mode, setMode] = useState<"loading" | "3d" | "static">("loading");

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let webgl = false;
    try {
      const canvas = document.createElement("canvas");
      webgl = !!(canvas.getContext("webgl2") || canvas.getContext("webgl"));
    } catch {
      webgl = false;
    }
    const timer = setTimeout(() => setMode(reduced || !webgl ? "static" : "3d"), 0);
    return () => clearTimeout(timer);
  }, []);

  if (mode === "static") return <StaticHero />;
  if (mode === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center" style={{ background: NIGHT }}>
        <div className="w-14 h-14 rounded-full border-4 border-caramel/20 border-t-caramel animate-spin" />
      </div>
    );
  }
  return <Experience />;
}

function Experience() {
  const scrollRef = useRef(0);
  const { scrollYProgress } = useScroll();
  useMotionValueEvent(scrollYProgress, "change", (v) => {
    scrollRef.current = v;
  });

  /* Steps 1-4 data, live from the latest completed run (graceful if the
     backend is down — the recipe cards fall back to the canonical copy). */
  const [recipe, setRecipe] = useState<RunState | null>(null);
  useEffect(() => {
    listRuns()
      .then((list) => {
        const done = list.find((r) => r.status === "completed");
        if (!done) return;
        getRun(done.run_id)
          .then((state) => setRecipe(state))
          .catch(() => undefined);
      })
      .catch(() => undefined);
  }, []);

  return (
    <>
      <div className="fixed inset-0 z-0 pointer-events-none" style={{ background: NIGHT }}>
        <Canvas
          dpr={[1, 1.4]}
          camera={{ position: [0, 0.5, 8.2], fov: 42 }}
          gl={{ antialias: true, powerPreference: "high-performance" }}
        >
          <Scene scrollRef={scrollRef} />
        </Canvas>
      </div>
      <div className="relative z-10 pointer-events-none [&_a]:pointer-events-auto [&_button]:pointer-events-auto">
        <OverlayContent recipe={recipe} />
      </div>
    </>
  );
}

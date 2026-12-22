"use client";

import { useRef, useMemo, useEffect, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Float } from "@react-three/drei";
import * as THREE from "three";

/* Deterministic PRNG (mulberry32) — keeps render pure and the cake's
   decorations identical on every mount, unlike Math.random(). */
function createSeededRandom(seed: number) {
  return function () {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* ── Cake Tier (WebGL) ─────────────────────────────────── */
function CakeTier({
  radius,
  height,
  y,
  color,
  frostingColor,
}: {
  radius: number;
  height: number;
  y: number;
  color: string;
  frostingColor: string;
}) {
  const dripCount = 18;
  const drips = useMemo(() => {
    const rand = createSeededRandom(Math.round(radius * 1000) + 7);
    const arr = [];
    for (let i = 0; i < dripCount; i++) {
      const angle = (i / dripCount) * Math.PI * 2;
      const dripLen = 0.08 + rand() * 0.15;
      arr.push({ angle, len: dripLen });
    }
    return arr;
  }, [radius]);

  return (
    <group position={[0, y, 0]}>
      <mesh castShadow receiveShadow>
        <cylinderGeometry args={[radius, radius * 1.02, height, 64]} />
        <meshPhongMaterial color={color} shininess={30} />
      </mesh>

      <mesh position={[0, height / 2 + 0.01, 0]} castShadow>
        <cylinderGeometry args={[radius * 1.01, radius * 1.01, 0.04, 64]} />
        <meshPhongMaterial color={frostingColor} shininess={50} />
      </mesh>

      {drips.map((drip, i) => (
        <mesh
          key={i}
          position={[
            Math.cos(drip.angle) * radius * 0.98,
            height / 2 - drip.len / 2,
            Math.sin(drip.angle) * radius * 0.98,
          ]}
          castShadow
        >
          <cylinderGeometry args={[0.03, 0.015, drip.len, 8]} />
          <meshPhongMaterial color={frostingColor} shininess={50} />
        </mesh>
      ))}

      <mesh position={[0, 0, 0]}>
        <torusGeometry args={[radius * 1.005, 0.018, 8, 64]} />
        <meshPhongMaterial color={frostingColor} shininess={40} />
      </mesh>
    </group>
  );
}

/* ── Cherry (WebGL) ────────────────────────────────────── */
function Cherry({ y }: { y: number }) {
  return (
    <group position={[0, y, 0]}>
      <mesh castShadow>
        <sphereGeometry args={[0.12, 32, 32]} />
        <meshPhongMaterial color="#C62828" shininess={90} specular="#ff6666" />
      </mesh>
      <mesh position={[0.03, 0.05, 0.06]}>
        <sphereGeometry args={[0.025, 16, 16]} />
        <meshPhongMaterial color="#ffffff" transparent opacity={0.6} />
      </mesh>
      <mesh position={[0, 0.14, 0]} rotation={[0, 0, 0.3]}>
        <cylinderGeometry args={[0.008, 0.005, 0.18, 6]} />
        <meshPhongMaterial color="#33691E" />
      </mesh>
      <mesh position={[0.04, 0.22, 0]} rotation={[0.2, 0, -0.5]}>
        <sphereGeometry args={[0.04, 8, 4]} />
        <meshPhongMaterial color="#4CAF50" flatShading />
      </mesh>
    </group>
  );
}

/* ── Plate (WebGL) ─────────────────────────────────────── */
function Plate() {
  return (
    <group position={[0, -0.85, 0]}>
      {/* Top plate disc — warm ivory */}
      <mesh receiveShadow>
        <cylinderGeometry args={[1.3, 1.35, 0.06, 64]} />
        <meshPhongMaterial color="#F5E6D3" shininess={80} specular="#FFE8C8" />
      </mesh>
      {/* Gold rim torus */}
      <mesh position={[0, 0.01, 0]}>
        <torusGeometry args={[1.32, 0.025, 8, 64]} />
        <meshPhongMaterial color="#D4A96A" shininess={90} specular="#FFE8A0" />
      </mesh>
      {/* Pedestal — warm cream */}
      <mesh position={[0, -0.2, 0]}>
        <cylinderGeometry args={[0.45, 0.7, 0.35, 32]} />
        <meshPhongMaterial color="#EED8BF" shininess={60} specular="#FFE8C8" />
      </mesh>
      {/* Base disc */}
      <mesh position={[0, -0.4, 0]} receiveShadow>
        <cylinderGeometry args={[0.85, 0.9, 0.06, 64]} />
        <meshPhongMaterial color="#F5E6D3" shininess={80} specular="#FFE8C8" />
      </mesh>
    </group>
  );
}

/* ── Floating Particles (WebGL) ────────────────────────── */
function FloatingParticles() {
  const count = 40;
  const meshRef = useRef<THREE.InstancedMesh>(null);
  const dummy = useMemo(() => new THREE.Object3D(), []);

  const particles = useMemo(() => {
    const rand = createSeededRandom(42);
    const arr = [];
    for (let i = 0; i < count; i++) {
      arr.push({
        x: (rand() - 0.5) * 5,
        y: (rand() - 0.5) * 4,
        z: (rand() - 0.5) * 5,
        speed: 0.25 + rand() * 0.45,
        offset: rand() * Math.PI * 2,
        scale: 0.015 + rand() * 0.025,
      });
    }
    return arr;
  }, []);

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    const t = clock.getElapsedTime();
    particles.forEach((p, i) => {
      dummy.position.set(
        p.x + Math.sin(t * p.speed + p.offset) * 0.25,
        p.y + Math.sin(t * p.speed * 0.7 + p.offset) * 0.4,
        p.z + Math.cos(t * p.speed + p.offset) * 0.25
      );
      dummy.scale.setScalar(p.scale * (0.85 + Math.sin(t * 2 + p.offset) * 0.35));
      dummy.updateMatrix();
      meshRef.current!.setMatrixAt(i, dummy.matrix);
    });
    meshRef.current.instanceMatrix.needsUpdate = true;
  });

  return (
    <instancedMesh ref={meshRef} args={[undefined, undefined, count]}>
      <sphereGeometry args={[1, 8, 8]} />
      <meshPhongMaterial
        color="#E8A87C"
        transparent
        opacity={0.4}
        emissive="#E8A87C"
        emissiveIntensity={0.2}
      />
    </instancedMesh>
  );
}

/* ── Scene Controller (WebGL) ──────────────────────────── */
function CakeScene({ mouseX = 0, mouseY = 0 }: { mouseX?: number; mouseY?: number }) {
  const groupRef = useRef<THREE.Group>(null);

  useFrame(({ clock }) => {
    if (!groupRef.current) return;
    const t = clock.getElapsedTime();
    groupRef.current.rotation.y = t * 0.12 + mouseX * 0.003;
    groupRef.current.rotation.x = Math.sin(t * 0.08) * 0.02 + mouseY * 0.002;
    groupRef.current.position.y = Math.sin(t * 0.4) * 0.04;
  });

  return (
    <group ref={groupRef}>
      <Plate />
      <CakeTier radius={1.0} height={0.55} y={-0.5} color="#7B4B2A" frostingColor="#E8A87C" />
      <CakeTier radius={0.72} height={0.45} y={0.05} color="#A0603C" frostingColor="#FAF5EF" />
      <CakeTier radius={0.48} height={0.35} y={0.5} color="#7B4B2A" frostingColor="#E8A87C" />
      <Cherry y={0.82} />
      <FloatingParticles />
    </group>
  );
}

/* ── Fallback 2D Cake (Canvas 2D) ──────────────────────── */
function Cake2D({ mouseX = 0, mouseY = 0 }: { mouseX?: number; mouseY?: number }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    let animationId: number;
    let width = (canvas.width = canvas.parentElement?.clientWidth || 400);
    let height = (canvas.height = canvas.parentElement?.clientHeight || 400);

    const handleResize = () => {
      if (!canvas.parentElement) return;
      width = canvas.width = canvas.parentElement.clientWidth;
      height = canvas.height = canvas.parentElement.clientHeight;
    };
    window.addEventListener("resize", handleResize);

    let rotationY = 0;

    const draw = () => {
      if (!ctx) return;
      ctx.clearRect(0, 0, width, height);

      rotationY += 0.008 + mouseX * 0.0003;

      const cx = width / 2;
      const cy = height * 0.52;
      const scale = (Math.min(width, height) / 400) * 0.95;

      // 1. Draw Plate shadow — warm brown tint
      ctx.fillStyle = "rgba(123, 75, 42, 0.07)";
      ctx.beginPath();
      ctx.ellipse(cx, cy + 90 * scale, 165 * scale, 40 * scale, 0, 0, Math.PI * 2);
      ctx.fill();

      // 2. Pedestal side (visible 3D depth)
      const pedestalGrad = ctx.createLinearGradient(cx - 50 * scale, cy + 75 * scale, cx + 50 * scale, cy + 75 * scale);
      pedestalGrad.addColorStop(0, "#C4905A");
      pedestalGrad.addColorStop(0.4, "#EED8BF");
      pedestalGrad.addColorStop(1, "#B8834E");
      ctx.fillStyle = pedestalGrad;
      ctx.beginPath();
      ctx.ellipse(cx, cy + 90 * scale, 125 * scale, 33 * scale, 0, 0, Math.PI * 2);
      ctx.fill();

      // 3. Plate top face — warm ivory
      const plateGrad = ctx.createLinearGradient(cx - 135 * scale, cy + 80 * scale, cx + 135 * scale, cy + 80 * scale);
      plateGrad.addColorStop(0, "#C4905A");
      plateGrad.addColorStop(0.25, "#F5E6D3");
      plateGrad.addColorStop(0.7, "#EDD5B8");
      plateGrad.addColorStop(1, "#B8834E");
      ctx.fillStyle = plateGrad;
      ctx.beginPath();
      ctx.ellipse(cx, cy + 80 * scale, 133 * scale, 34 * scale, 0, 0, Math.PI * 2);
      ctx.fill();

      // Rim gold detail
      ctx.strokeStyle = "#D4A96A";
      ctx.lineWidth = 3.5 * scale;
      ctx.beginPath();
      ctx.ellipse(cx, cy + 80 * scale, 131 * scale, 33 * scale, 0, 0, Math.PI * 2);
      ctx.stroke();

      // Inner rim subtle highlight
      ctx.strokeStyle = "rgba(255, 220, 140, 0.5)";
      ctx.lineWidth = 1.5 * scale;
      ctx.beginPath();
      ctx.ellipse(cx, cy + 80 * scale, 126 * scale, 31 * scale, 0, 0, Math.PI * 2);
      ctx.stroke();

      // 3. Cake Tiers [radius, height, yPos, bodyColor, frostingColor]
      const tiers = [
        { r: 100 * scale, h: 50 * scale, y: cy + 35 * scale, fill: "#7B4B2A", frosting: "#E8A87C" },
        { r: 75 * scale, h: 42 * scale, y: cy - 15 * scale, fill: "#A0603C", frosting: "#FAF5EF" },
        { r: 50 * scale, h: 32 * scale, y: cy - 58 * scale, fill: "#7B4B2A", frosting: "#E8A87C" }
      ];

      tiers.forEach((tier) => {
        const { r, h, y, fill, frosting } = tier;

        // Side walls (cylinder 3d body)
        ctx.fillStyle = fill;
        ctx.beginPath();
        ctx.ellipse(cx, y, r, r * 0.35, 0, 0, Math.PI);
        ctx.lineTo(cx + r, y - h);
        ctx.ellipse(cx, y - h, r, r * 0.35, 0, Math.PI, 0, true);
        ctx.lineTo(cx - r, y);
        ctx.fill();

        // Shading on side walls (3D volumetric gradient)
        const sideGrad = ctx.createLinearGradient(cx - r, y, cx + r, y);
        sideGrad.addColorStop(0, "rgba(0,0,0,0.35)");
        sideGrad.addColorStop(0.3, "rgba(0,0,0,0.0)");
        sideGrad.addColorStop(0.7, "rgba(255,255,255,0.1)");
        sideGrad.addColorStop(1, "rgba(0,0,0,0.45)");
        ctx.fillStyle = sideGrad;
        ctx.beginPath();
        ctx.ellipse(cx, y, r, r * 0.35, 0, 0, Math.PI);
        ctx.lineTo(cx + r, y - h);
        ctx.ellipse(cx, y - h, r, r * 0.35, 0, Math.PI, 0, true);
        ctx.lineTo(cx - r, y);
        ctx.fill();

        // Top frosting lid
        ctx.fillStyle = frosting;
        ctx.beginPath();
        ctx.ellipse(cx, y - h, r, r * 0.35, 0, 0, Math.PI * 2);
        ctx.fill();

        // Cream drops on rim
        ctx.fillStyle = fill;
        ctx.beginPath();
        const drops = 14;
        for (let i = 0; i <= drops; i++) {
          const angle = (i / drops) * Math.PI * 2 + rotationY;
          const ex = cx + Math.cos(angle) * r;
          const ey = y - h + Math.sin(angle) * r * 0.35;
          if (i === 0) ctx.moveTo(ex, ey);
          else {
            const prevAngle = ((i - 0.5) / drops) * Math.PI * 2 + rotationY;
            const px = cx + Math.cos(prevAngle) * (r + 3 * scale);
            const py = y - h + Math.sin(prevAngle) * (r + 3 * scale) * 0.35 + 3 * scale;
            ctx.quadraticCurveTo(px, py, ex, ey);
          }
        }
        ctx.fill();
      });

      // 4. Cherry on top
      const topY = cy - 58 * scale - 32 * scale;
      
      // Cherry shadow
      ctx.fillStyle = "rgba(0,0,0,0.15)";
      ctx.beginPath();
      ctx.ellipse(cx, topY, 8 * scale, 3 * scale, 0, 0, Math.PI * 2);
      ctx.fill();

      // Cherry body
      const cherryGrad = ctx.createRadialGradient(cx - 3 * scale, topY - 12 * scale, 1 * scale, cx, topY - 10 * scale, 12 * scale);
      cherryGrad.addColorStop(0, "#ff6666");
      cherryGrad.addColorStop(0.3, "#C62828");
      cherryGrad.addColorStop(1, "#5A0000");

      ctx.fillStyle = cherryGrad;
      ctx.beginPath();
      ctx.arc(cx, topY - 10 * scale, 11 * scale, 0, Math.PI * 2);
      ctx.fill();

      // Cherry stem
      ctx.strokeStyle = "#4E3629";
      ctx.lineWidth = 2 * scale;
      ctx.beginPath();
      ctx.moveTo(cx, topY - 20 * scale);
      ctx.quadraticCurveTo(cx + 6 * scale, topY - 30 * scale, cx + 15 * scale, topY - 35 * scale);
      ctx.stroke();

      // Cherry leaf
      ctx.fillStyle = "#4CAF50";
      ctx.beginPath();
      ctx.ellipse(cx + 8 * scale, topY - 30 * scale, 5 * scale, 2.5 * scale, 0.4, 0, Math.PI * 2);
      ctx.fill();

      // 5. Floating background particles
      ctx.fillStyle = "rgba(232, 168, 124, 0.35)";
      for (let i = 0; i < 15; i++) {
        const sx = (Math.sin(Date.now() * 0.0006 + i * 2) * 0.45 + 0.5) * width;
        const sy = ((Date.now() * 0.012 + i * 140) % height);
        ctx.beginPath();
        ctx.arc(sx, sy, Math.max(1, Math.sin(Date.now() * 0.003 + i) * 2.5 + 2.5) * scale, 0, Math.PI * 2);
        ctx.fill();
      }

      animationId = requestAnimationFrame(draw);
    };

    draw();

    return () => {
      window.removeEventListener("resize", handleResize);
      cancelAnimationFrame(animationId);
    };
  }, [mouseX, mouseY]);

  return <canvas ref={canvasRef} className="w-full h-full block" />;
}

/* ── Exported Component ───────────────────────────────── */
export default function Cake3D({
  mouseX = 0,
  mouseY = 0,
  className = "",
}: {
  mouseX?: number;
  mouseY?: number;
  className?: string;
}) {
  const [webglSupported, setWebglSupported] = useState<boolean | null>(null);

  useEffect(() => {
    // Check if WebGL context can be successfully initialized
    const checkWebGL = () => {
      try {
        const canvas = document.createElement("canvas");
        const supported = !!(
          window.WebGLRenderingContext &&
          (canvas.getContext("webgl") || canvas.getContext("experimental-webgl"))
        );
        
        // If webgl exists, verify we can get a webgl context
        if (supported) {
          const gl = canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
          if (!gl) {
            setWebglSupported(false);
            return;
          }
        }
        setWebglSupported(supported);
      } catch {
        setWebglSupported(false);
      }
    };
    checkWebGL();
  }, []);

  if (webglSupported === null) {
    return (
      <div className={`w-full h-full flex items-center justify-center ${className}`}>
        <div className="w-16 h-16 rounded-full border-4 border-caramel/20 border-t-caramel animate-spin" />
      </div>
    );
  }

  // Fallback to Canvas 2D if WebGL is unsupported or failed
  if (!webglSupported) {
    return <Cake2D mouseX={mouseX} mouseY={mouseY} />;
  }

  return (
    <div className={`w-full h-full ${className}`}>
      <Canvas
        camera={{ position: [0, 0.8, 3.8], fov: 35 }}
        dpr={[1, 2]}
        gl={{ antialias: true, alpha: true }}
        style={{ background: "transparent" }}
        onCreated={({ gl }) => {
          // Listen to WebGL Context Loss events and fallback dynamically
          gl.domElement.addEventListener("webglcontextlost", () => {
            setWebglSupported(false);
          }, false);
        }}
      >
        <ambientLight intensity={0.6} color="#FFF5E6" />
        <directionalLight position={[3, 5, 4]} intensity={1.4} color="#ffffff" />
        <directionalLight position={[-2, 3, -3]} intensity={0.5} color="#FFD4A8" />
        <pointLight position={[0, 3, 0]} intensity={0.6} color="#E8A87C" />
        <pointLight position={[-3, -1, 2]} intensity={0.2} color="#FFD066" />
        <hemisphereLight args={["#FAF5EF", "#7B4B2A", 0.4]} />

        <Float speed={1.2} rotationIntensity={0.1} floatIntensity={0.3}>
          <CakeScene mouseX={mouseX} mouseY={mouseY} />
        </Float>
      </Canvas>
    </div>
  );
}

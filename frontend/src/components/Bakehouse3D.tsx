"use client";

/**
 * Bakehouse3D — a light, dreamy 3D pastry background used on every inner
 * page (Kitchen, Review, Theater). Floating pastel donuts, cookies, cupcakes
 * and macarons drift gently and parallax with the pointer. Fixed behind the
 * content, pointer-events-none, capped DPR; renders nothing for reduced
 * motion or missing WebGL.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { Canvas, useFrame } from "@react-three/fiber";
import { Float } from "@react-three/drei";
import { Pastry, seededRandom } from "./Pastries";

function DriftField({ density }: { density: number }) {
  const groupRef = useRef<THREE.Group>(null);
  const pointer = useRef({ x: 0, y: 0 });

  useEffect(() => {
    const onMove = (e: MouseEvent) => {
      pointer.current.x = (e.clientX / window.innerWidth - 0.5) * 2;
      pointer.current.y = (e.clientY / window.innerHeight - 0.5) * 2;
    };
    window.addEventListener("mousemove", onMove);
    return () => window.removeEventListener("mousemove", onMove);
  }, []);

  const items = useMemo(() => {
    const rand = seededRandom(99);
    return Array.from({ length: density }, (_, i) => ({
      pos: [
        (rand() - 0.5) * 16,
        (rand() - 0.5) * 9,
        -2 - rand() * 6,
      ] as [number, number, number],
      rot: [rand() * Math.PI, rand() * Math.PI, 0] as [number, number, number],
      scale: 0.5 + rand() * 0.7,
      kind: Math.floor(rand() * 4),
      seed: i * 13 + 5,
      speed: 0.6 + rand() * 1.2,
    }));
  }, [density]);

  useFrame(() => {
    if (!groupRef.current) return;
    // Gentle pointer parallax
    groupRef.current.rotation.y = THREE.MathUtils.lerp(
      groupRef.current.rotation.y,
      pointer.current.x * 0.08,
      0.04
    );
    groupRef.current.rotation.x = THREE.MathUtils.lerp(
      groupRef.current.rotation.x,
      pointer.current.y * 0.05,
      0.04
    );
  });

  return (
    <group ref={groupRef}>
      {items.map((it, i) => (
        <Float key={i} speed={it.speed} floatIntensity={0.9} rotationIntensity={0.5}>
          <group position={it.pos} rotation={it.rot} scale={it.scale}>
            <Pastry kind={it.kind} seed={it.seed} />
          </group>
        </Float>
      ))}
    </group>
  );
}

export default function Bakehouse3D({ density = 14 }: { density?: number }) {
  const [enabled, setEnabled] = useState(false);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let webgl = false;
    try {
      const c = document.createElement("canvas");
      webgl = !!(c.getContext("webgl2") || c.getContext("webgl"));
    } catch {
      webgl = false;
    }
    const timer = setTimeout(() => setEnabled(!reduced && webgl), 0);
    return () => clearTimeout(timer);
  }, []);

  if (!enabled) return null;

  return (
    <div className="fixed inset-0 z-0 pointer-events-none" aria-hidden>
      <Canvas
        dpr={[1, 1.25]}
        camera={{ position: [0, 0, 7], fov: 45 }}
        gl={{ antialias: true, alpha: true }}
      >
        <ambientLight intensity={1.1} />
        <directionalLight position={[3, 5, 4]} intensity={1.1} color="#fff2e0" />
        <DriftField density={density} />
      </Canvas>
    </div>
  );
}

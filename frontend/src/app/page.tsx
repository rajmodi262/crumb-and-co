"use client";

import dynamic from "next/dynamic";
import Navbar from "@/components/Navbar";
import CustomCursor from "@/components/CustomCursor";

/* The 3D experience is client-only — no SSR for the WebGL canvas */
const BakeryPlanet = dynamic(() => import("@/components/BakeryPlanet"), {
  ssr: false,
  loading: () => (
    <div className="min-h-screen flex items-center justify-center" style={{ background: "#1B0E07" }}>
      <div className="w-14 h-14 rounded-full border-4 border-caramel/20 border-t-caramel animate-spin" />
    </div>
  ),
});

export default function Home() {
  return (
    <div className="min-h-screen" style={{ background: "#1B0E07" }}>
      <CustomCursor mode="tier1" />
      <header className="fixed top-0 inset-x-0 z-50">
        <Navbar />
      </header>
      <BakeryPlanet />
    </div>
  );
}

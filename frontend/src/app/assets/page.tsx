"use client";

import { useState, useEffect, useRef } from "react";
import Navbar from "@/components/Navbar";
import CustomCursor from "@/components/CustomCursor";
import CursorGlow from "@/components/CursorGlow";
import {
  listRuns,
  getRun,
  RunState,
  RunListItem,
  Asset,
  ContentPlanItem,
  backendAssetUrl,
} from "@/lib/api-client";
import { motion, AnimatePresence } from "framer-motion";
import Bakehouse3D from "@/components/Bakehouse3D";

const DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export default function AssetsPage() {
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [runState, setRunState] = useState<RunState | null>(null);
  const trackRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list);
        // Prefer the newest completed run — a still-running one has no assets yet
        const firstDone = list.find((r) => r.status === "completed");
        const pick = firstDone || list[0];
        if (pick) setSelectedRunId(pick.run_id);
      })
      .catch((e) => console.error(e));
  }, []);

  useEffect(() => {
    if (!selectedRunId) return;
    getRun(selectedRunId)
      .then((state) => setRunState(state))
      .catch((e) => console.error(e));
  }, [selectedRunId]);

  const scrollBy = (dir: number) => {
    trackRef.current?.scrollBy({ left: dir * trackRef.current.clientWidth * 0.75, behavior: "smooth" });
  };

  return (
    <div className="min-h-screen midnight pb-8 grain overflow-x-hidden">
      <Bakehouse3D density={8} />
      <CustomCursor mode="tier2" />
      <CursorGlow mode="tier2" />
      <div className="relative z-[2]">
        <Navbar />
      </div>

      <div className="max-w-7xl mx-auto px-4 pt-8 pb-2 flex flex-col md:flex-row justify-between items-start md:items-end gap-4 relative z-[2]">
        <div>
          <p className="text-xs font-bold uppercase tracking-[0.3em] text-caramel mb-2">
            The Week&apos;s Collection
          </p>
          <h1 className="text-5xl font-heading font-black gradient-text leading-none">
            The Display Case
          </h1>
          <p className="text-cream/60 mt-2 max-w-md text-sm">
            House lights down — scroll sideways through seven spotlit scenes.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <select
            value={selectedRunId || ""}
            onChange={(e) => setSelectedRunId(e.target.value)}
            className="px-4 py-2 mn-select rounded-lg text-sm focus:ring-caramel focus:border-caramel font-semibold"
          >
            <option value="" disabled>Select a run...</option>
            {runs.map((r) => (
              <option key={r.run_id} value={r.run_id}>
                {r.run_id.slice(0, 8)} ({r.status})
              </option>
            ))}
          </select>
          <div className="hidden md:flex gap-2">
            <button
              onClick={() => scrollBy(-1)}
              aria-label="Previous scene"
              className="w-10 h-10 rounded-full mn-btn font-bold"
            >
              ←
            </button>
            <button
              onClick={() => scrollBy(1)}
              aria-label="Next scene"
              className="w-10 h-10 rounded-full mn-btn font-bold"
            >
              →
            </button>
          </div>
        </div>
      </div>

      {!runState ? (
        <div className="max-w-7xl mx-auto px-4 mt-8 relative z-[2]">
          <div className="mn-card rounded-2xl p-12 text-center text-cream/60">
            Dimming the house lights...
          </div>
        </div>
      ) : runState.assets.length === 0 ? (
        <div className="max-w-7xl mx-auto px-4 mt-8 relative z-[2]">
          <div className="mn-card rounded-2xl p-12 text-center">
            <span className="text-4xl">📸</span>
            <h3 className="font-heading font-bold text-xl text-cream-light mt-4">
              The theater is empty
            </h3>
            <p className="text-cream/60 mt-1 text-sm">
              Trigger a run and complete it to fill the week with scenes.
            </p>
          </div>
        </div>
      ) : (
        <div
          ref={trackRef}
          className="theater-track flex gap-10 overflow-x-auto px-[8vw] py-10 relative z-[2]"
        >
          {runState.assets.map((asset, i) => {
            const planItem = runState.content_plan?.find((p) => p.day === asset.day);
            return (
              <TheaterScene
                key={asset.day}
                asset={asset}
                planItem={planItem}
                index={i}
                version={runState.run_id}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}

/* ── One day = one scene ─────────────────────────────────────────── */

function TheaterScene({
  asset,
  planItem,
  index,
  version,
}: {
  asset: Asset;
  planItem?: ContentPlanItem;
  index: number;
  version?: string;
}) {
  const [sealOpen, setSealOpen] = useState(false);
  const mediaUrl = asset.file ? backendAssetUrl(asset.file, version) : "";
  const isVideo = asset.format === "video";

  return (
    <motion.section
      initial={{ opacity: 0, y: 40 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-40px" }}
      transition={{ duration: 0.6, delay: Math.min(index * 0.05, 0.3) }}
      className="theater-scene relative shrink-0 w-[86vw] md:w-[62vw] lg:w-[46vw] xl:w-[38vw]"
    >
      {/* Giant ghost day numeral */}
      <span
        aria-hidden
        className="absolute -top-6 -left-2 text-[11rem] leading-none font-heading font-black text-caramel/10 select-none pointer-events-none"
      >
        {asset.day}
      </span>

      <div className="relative grid grid-cols-1 md:grid-cols-[minmax(0,1fr)_minmax(0,0.9fr)] gap-6 items-center">
        {/* The display case */}
        <div className="relative flex justify-center pendant pt-8">
          {/* pool of pendant light over the case */}
          <div className="light-pool absolute inset-x-4 -top-4 bottom-0 pointer-events-none" />

          <div className="relative">
            <div className="glass-case w-[280px] md:w-[300px] px-6 pt-7 pb-0">
              <div className="flex justify-center items-end min-h-[320px] pb-5">
                {isVideo ? (
                  mediaUrl ? (
                    <div className="relative">
                      {/* a full phone on display, playing the reel */}
                      <div className="phone-mock w-[232px] aspect-[9/16] bg-black">
                        <video
                          src={mediaUrl}
                          muted
                          loop
                          playsInline
                          autoPlay
                          controls
                          className="w-full h-full object-cover"
                        />
                      </div>
                      <div className="wood-light h-3 w-[160px] mx-auto mt-1.5 rounded-sm" />
                    </div>
                  ) : (
                    <div className="w-[232px] aspect-[9/16] flex items-center justify-center text-4xl">🎬</div>
                  )
                ) : mediaUrl ? (
                  <div className="relative">
                    {/* print standing on a little easel */}
                    {/* Media is served from the local FastAPI backend at a runtime-configured
                        host, which next/image cannot optimize without a static remotePatterns entry. */}
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={mediaUrl}
                      alt={`Day ${asset.day} — ${planItem?.topic || "post"}`}
                      className="w-[210px] aspect-[4/5] object-cover rounded-sm border-[6px] border-white shadow-[0_16px_34px_rgba(0,0,0,0.55)]"
                      style={{ transform: "rotate(1.2deg)" }}
                    />
                    <div className="wood-light h-2.5 w-[150px] mx-auto mt-1.5 rounded-sm" />
                  </div>
                ) : (
                  <div className="w-[210px] aspect-[4/5] flex items-center justify-center text-4xl">📸</div>
                )}
              </div>
              {/* case base shelf */}
              <div className="wood -mx-6 h-7 rounded-b-md" />
            </div>

            {/* kraft price tag hanging off the case */}
            <div className="kraft kraft-tag absolute -right-6 top-8 z-20 rounded-md px-3 pt-4 pb-2.5 w-[118px] text-center rotate-3">
              <p className="font-black text-[13px] leading-tight">Day {asset.day}</p>
              <p className="text-[9px] uppercase tracking-wider opacity-70 mt-0.5">
                {isVideo ? "fresh reel" : "house post"}
              </p>
              <p className="text-[10px] font-bold mt-1.5 border-t border-[#8B6A45]/40 pt-1">
                {planItem?.cta || "DM to order"}
              </p>
            </div>
          </div>

          {/* QA wax seal */}
          <button
            onClick={() => setSealOpen((v) => !v)}
            className={`wax-seal absolute top-4 left-3 z-30 ${asset.qa_status === "pass" ? "pass" : ""}`}
            aria-label={`QA status: ${asset.qa_status}. Click for notes.`}
          >
            QA·{asset.qa_status === "pass" ? "OK" : asset.qa_status}
          </button>

          <AnimatePresence>
            {sealOpen && (
              <motion.div
                initial={{ opacity: 0, scale: 0.9, y: -8 }}
                animate={{ opacity: 1, scale: 1, y: 0 }}
                exit={{ opacity: 0, scale: 0.9, y: -8 }}
                className="absolute top-14 right-0 z-20 w-64 dossier rounded-xl p-4 text-xs"
              >
                <p className="font-bold uppercase tracking-wider text-caramel-dark text-[10px] mb-1">
                  QA Notes
                </p>
                <p className="text-cocoa-dark leading-relaxed">
                  {asset.qa_notes || "All checks passed."}
                </p>
                {planItem?.business_insight && (
                  <>
                    <p className="font-bold uppercase tracking-wider text-caramel-dark text-[10px] mt-3 mb-1">
                      Business Insight
                    </p>
                    <p className="text-cocoa-light leading-relaxed italic">
                      {planItem.business_insight}
                    </p>
                  </>
                )}
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        {/* Editorial copy */}
        <div className="relative">
          <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-caramel mb-2">
            {DAY_NAMES[(asset.day - 1) % 7]} · {planItem?.date || ""} ·{" "}
            {isVideo ? "Reel" : "Post"}
          </p>
          <h2 className="text-2xl md:text-3xl font-heading font-bold text-cream-light leading-tight mb-3">
            {planItem?.topic || "Untitled scene"}
          </h2>
          {planItem?.hook && (
            <p className="font-heading italic text-lg text-caramel mb-4">
              &ldquo;{planItem.hook}&rdquo;
            </p>
          )}
          <p className="text-sm text-cream/75 leading-relaxed line-clamp-6 mb-4">
            {asset.caption_text}
          </p>
          <div className="flex items-center gap-3 text-xs">
            <span className="px-3 py-1.5 rounded-full bg-caramel text-[#2A160B] font-bold shadow-[0_0_18px_rgba(255,179,92,0.35)]">
              {planItem?.cta || "DM us to order"}
            </span>
            <span className="text-cream/50 font-semibold">
              {asset.caption_text ? `${asset.caption_text.split(" ").length} words` : ""}
            </span>
          </div>
        </div>
      </div>
    </motion.section>
  );
}

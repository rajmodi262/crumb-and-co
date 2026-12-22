"use client";

import { useState, useEffect, useMemo, useRef } from "react";
import Navbar from "@/components/Navbar";
import CustomCursor from "@/components/CustomCursor";
import CursorGlow from "@/components/CursorGlow";
import Bakehouse3D from "@/components/Bakehouse3D";
import Link from "next/link";
import {
  startRun,
  getRun,
  getRunEvents,
  listRuns,
  subscribeToTrace,
  TraceEvent,
  Asset,
  RunListItem,
  backendAssetUrl,
} from "@/lib/api-client";
import { motion, AnimatePresence } from "framer-motion";

/* The nine stations of the kitchen, in pipeline order */
const STATIONS = [
  { key: "researchagent", name: "Research", icon: "🔍" },
  { key: "analystagent", name: "Analyst", icon: "📊" },
  { key: "strategistagent", name: "Strategist", icon: "🎯" },
  { key: "planneragent", name: "Planner", icon: "📅" },
  { key: "copywriteragent", name: "Copy", icon: "✍️" },
  { key: "visualagent", name: "Visual", icon: "🎨" },
  { key: "videoagent", name: "Video", icon: "🎬" },
  { key: "qaagent", name: "QA", icon: "🛡️" },
  { key: "packagingagent", name: "Packing", icon: "📦" },
];

type StationState = "idle" | "hot" | "done";

interface ManifestTool {
  name: string;
  source: string;
  auth_type: string;
  justification: string;
}

function Steam({ n = 3 }: { n?: number }) {
  return (
    <>
      {Array.from({ length: n }).map((_, i) => (
        <span
          key={i}
          className="steam-wisp"
          style={{ left: `${28 + i * 22}%`, top: "-8px", animationDelay: `${i * 0.55}s` }}
        />
      ))}
    </>
  );
}

export default function KitchenPage() {
  const [running, setRunning] = useState(false);
  const [currentRunId, setCurrentRunId] = useState<string | null>(null);
  const [events, setEvents] = useState<TraceEvent[]>([]);
  const [autoApprove, setAutoApprove] = useState(true);
  const [offline, setOffline] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [freshAssets, setFreshAssets] = useState<Asset[]>([]);
  const receiptEndRef = useRef<HTMLDivElement>(null);

  /* Baking chamber: what's on the tray right now */
  const [justBaked, setJustBaked] = useState<Asset | null>(null);
  const prevCountRef = useRef(0);

  /* Ledger */
  const [ledgerOpen, setLedgerOpen] = useState(false);
  const [manifestTools, setManifestTools] = useState<ManifestTool[]>([]);

  /* Archive */
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [replayRunId, setReplayRunId] = useState<string | null>(null);
  const [replayEvents, setReplayEvents] = useState<TraceEvent[]>([]);
  const [cursor, setCursor] = useState(0);

  /* Real-business mode: a URL or @handle typed by the baker */
  const [realSource, setRealSource] = useState("");

  const triggerRun = async () => {
    setRunning(true);
    setEvents([]);
    setFreshAssets([]);
    prevCountRef.current = 0;
    try {
      const src = realSource.trim();
      const body: Parameters<typeof startRun>[0] = { auto_approve: autoApprove, offline };
      const igMatch = src.match(/instagram\.com\/([A-Za-z0-9_.]+)/);
      if (igMatch) {
        body.instagram_handle = igMatch[1];
      } else if (src.startsWith("@")) {
        body.instagram_handle = src.slice(1);
      } else if (src.includes(".")) {
        body.website_url = src;
      }
      const response = await startRun(body);
      setCurrentRunId(response.run_id);
    } catch (e) {
      console.error(e);
      setRunning(false);
    }
  };

  /* Live SSE trace */
  useEffect(() => {
    if (!currentRunId) return;
    const unsubscribe = subscribeToTrace(
      currentRunId,
      (event) => {
        setEvents((prev) => {
          if (prev.some((e) => e.ts === event.ts && e.action === event.action)) return prev;
          return [...prev, event];
        });
        if (event.action === "pipeline_complete" || event.action === "pipeline_error") {
          setRunning(false);
        }
      },
      (error) => {
        console.error(error);
        setRunning(false);
      }
    );
    return () => unsubscribe();
  }, [currentRunId]);

  /* Fresh Bakes polling — each new asset triggers the oven DING */
  useEffect(() => {
    if (!currentRunId) return;
    const refresh = () => {
      getRun(currentRunId)
        .then((state) => setFreshAssets(state.assets || []))
        .catch(() => undefined);
    };
    refresh();
    if (!running) return;
    const interval = setInterval(refresh, 2500);
    return () => clearInterval(interval);
  }, [currentRunId, running]);

  /* Oven ding: when a new asset lands, present it on the tray for a moment */
  useEffect(() => {
    if (freshAssets.length > prevCountRef.current) {
      prevCountRef.current = freshAssets.length;
      const newest = freshAssets[freshAssets.length - 1];
      setJustBaked(newest);
      const t = setTimeout(() => setJustBaked(null), 4200);
      return () => clearTimeout(t);
    }
  }, [freshAssets]);

  /* Archive list */
  useEffect(() => {
    listRuns()
      .then((list) => setRuns(list))
      .catch((e) => console.error(e));
  }, [running]);

  /* Ledger manifest */
  useEffect(() => {
    fetch("/zero_cost_manifest.json")
      .then(async (r) => {
        if (r.ok) {
          const data = await r.json();
          setManifestTools(data.tools || []);
        }
      })
      .catch(() => undefined);
  }, []);

  /* Replay */
  useEffect(() => {
    if (!replayRunId) return;
    getRunEvents(replayRunId)
      .then((evts) => {
        setReplayEvents(evts);
        setCursor(evts.length);
      })
      .catch((e) => console.error(e));
  }, [replayRunId]);

  useEffect(() => {
    receiptEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [events]);

  const { stationStates, activeKey } = useMemo(() => {
    const states: Record<string, StationState> = {};
    let active: string | null = null;
    for (const ev of events) {
      const k = ev.agent.toLowerCase();
      if (!STATIONS.some((s) => s.key === k)) continue;
      if (ev.action === "complete") {
        states[k] = "done";
        if (active === k) active = null;
      } else {
        if (states[k] !== "done") states[k] = "hot";
        active = k;
      }
    }
    if (!running) active = null;
    return { stationStates: states, activeKey: active };
  }, [events, running]);

  const replayStationStates = useMemo(() => {
    const states: Record<string, "hot" | "done"> = {};
    for (const ev of replayEvents.slice(0, cursor)) {
      const k = ev.agent.toLowerCase();
      if (!STATIONS.some((s) => s.key === k)) continue;
      if (ev.action === "complete") states[k] = "done";
      else if (states[k] !== "done") states[k] = "hot";
    }
    return states;
  }, [replayEvents, cursor]);

  const doneCount = Object.values(stationStates).filter((s) => s === "done").length;
  const visibleReplay = replayEvents.slice(Math.max(0, cursor - 6), cursor);
  const bakingDay = running && freshAssets.length < 7 ? freshAssets.length + 1 : null;
  const dialAngle = -80 + (doneCount / 9) * 160;

  return (
    <div className="min-h-screen midnight pb-12 grain">
      <Bakehouse3D density={8} />
      <CustomCursor mode="tier3" />
      <CursorGlow mode="tier3" />
      <div className="relative z-10">
        <Navbar />

        <div className="max-w-6xl mx-auto px-4 py-8">
          {/* ── Header ── */}
          <div className="mb-8">
            <p className="text-xs font-bold uppercase tracking-[0.3em] text-caramel mb-2">
              Ovens · Register · Order Book
            </p>
            <h1 className="text-5xl md:text-6xl font-heading font-black gradient-text leading-none">
              The Kitchen
            </h1>
            <p className="text-cream/60 mt-2 text-sm">
              Raw ideas go in. Real content comes out — watch it bake.
            </p>
          </div>

          {/* ══ THE GREAT OVEN ══ */}
          <div className="bake-chamber p-6 md:p-8 mb-10">
            {/* Porthole row — the nine agents */}
            <div className="relative mb-8">
              <div className="grid grid-cols-5 md:grid-cols-9 gap-3 place-items-center">
                {STATIONS.map((station) => {
                  const state = stationStates[station.key] || "idle";
                  const isActive = activeKey === station.key;
                  return (
                    <div key={station.key} className="flex flex-col items-center gap-1.5">
                      <div className={`porthole ${isActive ? "hot" : state === "done" ? "done" : ""}`}>
                        <span>{state === "done" ? "✨" : station.icon}</span>
                      </div>
                      <span
                        className={`text-[9px] font-bold uppercase tracking-wider ${
                          isActive ? "text-caramel" : "text-cream/45"
                        }`}
                      >
                        {station.name}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-[1fr_260px] gap-8 items-stretch">
              {/* ── The baking window ── */}
              <div className={`bake-window ${bakingDay && !justBaked ? "hot" : ""} min-h-[230px] flex items-center justify-center p-6`}>
                <AnimatePresence mode="wait">
                  {justBaked ? (
                    /* DING — fresh out of the oven */
                    <motion.div
                      key={`baked-${justBaked.day}`}
                      initial={{ y: 120, opacity: 0 }}
                      animate={{ y: 0, opacity: 1 }}
                      exit={{ x: 260, opacity: 0, transition: { duration: 0.6 } }}
                      transition={{ type: "spring", stiffness: 160, damping: 18 }}
                      className="relative flex flex-col items-center"
                    >
                      <div className="relative bake-tray px-4 pt-3 pb-2">
                        <Steam n={3} />
                        <div className="parchment p-1.5">
                          {justBaked.format === "video" && justBaked.file ? (
                            <video
                              src={backendAssetUrl(justBaked.file, currentRunId ?? undefined)}
                              muted
                              loop
                              playsInline
                              autoPlay
                              className="h-[150px] aspect-[9/16] object-cover rounded-sm"
                            />
                          ) : justBaked.file ? (
                            // Backend-served media at a runtime host — next/image can't
                            // optimize it without static remotePatterns config.
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={backendAssetUrl(justBaked.file, currentRunId ?? undefined)}
                              alt={`Fresh bake day ${justBaked.day}`}
                              className="h-[150px] aspect-[4/5] object-cover rounded-sm"
                            />
                          ) : (
                            <div className="h-[150px] aspect-[4/5] flex items-center justify-center text-3xl">🥧</div>
                          )}
                        </div>
                      </div>
                      <p className="mt-3 text-caramel text-xs font-bold uppercase tracking-[0.25em]">
                        <span className="bell-ding mr-1">🔔</span>
                        Day {justBaked.day} — fresh out of the oven!
                      </p>
                    </motion.div>
                  ) : bakingDay ? (
                    /* Dough in the oven */
                    <motion.div
                      key={`dough-${bakingDay}`}
                      initial={{ x: -200, opacity: 0 }}
                      animate={{ x: 0, opacity: 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ type: "spring", stiffness: 140, damping: 20 }}
                      className="flex flex-col items-center"
                    >
                      <div className="bake-tray px-5 pt-3 pb-2">
                        <div className="parchment px-8 py-4 flex items-center justify-center">
                          <div className="dough-blob w-[110px] h-[76px] flex items-center justify-center">
                            <span className="font-heading font-black text-2xl text-[#7A5530]/70">
                              {bakingDay}
                            </span>
                          </div>
                        </div>
                      </div>
                      <p className="mt-3 text-orange-300/90 text-xs font-bold uppercase tracking-[0.25em] animate-pulse">
                        Baking day {bakingDay} of 7…
                      </p>
                    </motion.div>
                  ) : running ? (
                    <motion.p
                      key="prep"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      className="text-orange-200/70 text-sm font-semibold uppercase tracking-[0.25em] animate-pulse"
                    >
                      Preheating — the agents are prepping…
                    </motion.p>
                  ) : (
                    <motion.div
                      key="idle"
                      initial={{ opacity: 0 }}
                      animate={{ opacity: 1 }}
                      exit={{ opacity: 0 }}
                      className="text-center"
                    >
                      <p className="text-4xl mb-2">🔥</p>
                      <p className="text-cream/45 text-sm font-semibold uppercase tracking-[0.25em]">
                        The oven is cold — pull the lever
                      </p>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>

              {/* ── Brass control panel ── */}
              <div className="wood rounded-2xl p-5 flex flex-col gap-5">
                <p className="text-[10px] font-bold uppercase tracking-[0.3em] text-caramel/90 text-center">
                  Control Panel
                </p>

                <div className="flex items-center justify-center">
                  <div className="dial">
                    <div className="dial-needle" style={{ transform: `rotate(${dialAngle}deg)` }} />
                  </div>
                </div>
                <p className="text-center text-[10px] font-bold uppercase tracking-wider text-cream/50 -mt-2">
                  {doneCount}/9 stations · {currentRunId ? `run ${currentRunId.slice(0, 8)}` : "idle"}
                </p>

                {/* Real-business ingestion */}
                <div>
                  <label className="text-[9px] font-bold uppercase tracking-[0.2em] text-caramel/90 block mb-1.5">
                    🏪 Real business (optional)
                  </label>
                  <input
                    type="text"
                    value={realSource}
                    onChange={(e) => setRealSource(e.target.value)}
                    disabled={running}
                    placeholder="website.com or @handle"
                    className="w-full mn-select rounded-lg px-3 py-2 text-xs placeholder-cream/30 disabled:opacity-50"
                  />
                  <p className="text-[8px] text-cream/40 mt-1 leading-snug">
                    Public pages only — scraped as inspiration. Empty = synthetic Crumb &amp; Co.
                  </p>
                </div>

                <div className="space-y-3">
                  <button
                    type="button"
                    role="switch"
                    aria-checked={autoApprove}
                    disabled={running}
                    onClick={() => setAutoApprove((v) => !v)}
                    className="flex items-center justify-between w-full text-left"
                  >
                    <span className="text-xs font-bold text-cream/80">Auto-Approve</span>
                    <span className={`toggle-brass ${autoApprove ? "on" : ""} ${running ? "disabled" : ""}`} />
                  </button>
                  <button
                    type="button"
                    role="switch"
                    aria-checked={offline}
                    disabled={running}
                    onClick={() => setOffline((v) => !v)}
                    className="flex items-center justify-between w-full text-left"
                  >
                    <span className="text-xs font-bold text-cream/80">Offline Mode</span>
                    <span className={`toggle-brass ${offline ? "on" : ""} ${running ? "disabled" : ""}`} />
                  </button>
                </div>

                <motion.button
                  whileHover={{ scale: running ? 1 : 1.04 }}
                  whileTap={{ scale: running ? 1 : 0.96 }}
                  onClick={triggerRun}
                  disabled={running}
                  className="brass rounded-xl py-3 px-4 font-heading font-black text-[#2A160B] text-lg tracking-wide disabled:opacity-60"
                >
                  {running ? "🔥 Baking…" : "🔥 Fire the Ovens"}
                </motion.button>
              </div>
            </div>
          </div>

          {/* ══ THE COOLING RACK ══ */}
          <AnimatePresence>
            {freshAssets.length > 0 && (
              <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} className="mb-10">
                <div className="flex items-end justify-between mb-3">
                  <div>
                    <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-caramel">
                      The cooling rack
                    </p>
                    <h2 className="font-heading font-bold text-2xl gradient-text">
                      Today&apos;s Bakes — {freshAssets.length}/7
                    </h2>
                  </div>
                  {!running && freshAssets.length >= 7 && (
                    <Link
                      href="/assets"
                      className="brass rounded-lg px-4 py-2 text-xs font-black uppercase tracking-wide text-[#2A160B]"
                    >
                      To the Display Case →
                    </Link>
                  )}
                </div>

                <div className="cooling-rack p-4 flex gap-5 overflow-x-auto">
                  <AnimatePresence initial={false}>
                    {freshAssets.map((asset) => (
                      <motion.div
                        key={asset.day}
                        initial={{ opacity: 0, y: -40, scale: 0.85 }}
                        animate={{ opacity: 1, y: 0, scale: 1 }}
                        transition={{ type: "spring", stiffness: 240, damping: 20 }}
                        className="relative shrink-0"
                      >
                        <div className="relative bake-tray px-2.5 pt-2 pb-1.5">
                          <Steam n={2} />
                          <div className="parchment p-1">
                            {asset.format === "video" ? (
                              asset.file ? (
                                <video
                                  src={backendAssetUrl(asset.file, currentRunId ?? undefined)}
                                  muted
                                  loop
                                  playsInline
                                  autoPlay
                                  className="w-[104px] aspect-[9/16] object-cover rounded-sm"
                                />
                              ) : (
                                <div className="w-[104px] aspect-[9/16] flex items-center justify-center text-2xl">🎬</div>
                              )
                            ) : asset.file ? (
                              // eslint-disable-next-line @next/next/no-img-element
                              <img
                                src={backendAssetUrl(asset.file, currentRunId ?? undefined)}
                                alt={`Day ${asset.day} asset`}
                                className="w-[124px] aspect-[4/5] object-cover rounded-sm"
                              />
                            ) : (
                              <div className="w-[124px] aspect-[4/5] flex items-center justify-center text-2xl">📸</div>
                            )}
                          </div>
                        </div>
                        <p className="text-center text-[10px] font-bold uppercase tracking-wider text-cream/60 mt-1.5">
                          Day {asset.day} · {asset.format === "video" ? "Reel" : "Post"}
                        </p>
                      </motion.div>
                    ))}
                  </AnimatePresence>

                  {running &&
                    Array.from({ length: Math.max(0, 7 - freshAssets.length) }).map((_, i) => (
                      <div key={`slot-${i}`} className="shrink-0 flex flex-col items-center gap-1.5">
                        <div className="bake-tray px-2.5 pt-2 pb-1.5 opacity-45">
                          <div className="parchment w-[124px] aspect-[4/5] flex items-center justify-center">
                            <span className="text-2xl opacity-40">🕐</span>
                          </div>
                        </div>
                        <p className="text-[10px] font-bold uppercase tracking-wider text-cream/30">
                          in queue…
                        </p>
                      </div>
                    ))}
                </div>
              </motion.div>
            )}
          </AnimatePresence>

          {/* ── Order-ticket receipt ── */}
          <button
            onClick={() => setDrawerOpen((v) => !v)}
            className="text-xs font-bold uppercase tracking-wider text-caramel hover:text-cream transition-colors mb-2"
          >
            {drawerOpen ? "▾ Hide" : "▸ Show"} kitchen order ticket ({events.length} lines)
          </button>

          <AnimatePresence initial={false}>
            {drawerOpen && (
              <motion.div
                initial={{ height: 0, opacity: 0 }}
                animate={{ height: "auto", opacity: 1 }}
                exit={{ height: 0, opacity: 0 }}
                transition={{ duration: 0.35 }}
                className="overflow-hidden"
              >
                <div className="receipt-paper rounded-t-md max-w-3xl mx-auto">
                  <div className="px-6 pt-5 pb-2 text-center border-b border-dashed border-cocoa/20">
                    <p className="font-bold tracking-[0.3em] text-sm">CRUMB &amp; CO.</p>
                    <p className="text-[10px] tracking-widest opacity-60">
                      KITCHEN ORDER TICKET · ₹0.00 GUARANTEED
                    </p>
                  </div>
                  <div className="h-[340px] overflow-y-auto px-6 py-3 text-[12px] leading-[26px]">
                    {events.length === 0 && (
                      <p className="text-center opacity-40 mt-8">— no orders yet · fire the ovens —</p>
                    )}
                    <AnimatePresence initial={false}>
                      {events.map((event, index) => (
                        <motion.div
                          key={`${event.ts}-${event.action}-${index}`}
                          initial={{ opacity: 0, y: 6 }}
                          animate={{ opacity: 1, y: 0 }}
                          transition={{ duration: 0.2 }}
                          className="whitespace-pre-wrap break-words"
                        >
                          <span className="opacity-50">{new Date(event.ts).toLocaleTimeString()} </span>
                          <span className="font-bold">{event.agent}</span>
                          <span className="opacity-70"> · {event.action}</span>
                          {event.status === "fallback" && <span> ⚠ fallback</span>}
                          {event.status === "fail" && <span> ✗ FAIL</span>}
                          {(event.output_summary || event.input_summary) && (
                            <div className="pl-4 opacity-80">
                              {(event.output_summary || event.input_summary).slice(0, 160)}
                            </div>
                          )}
                        </motion.div>
                      ))}
                    </AnimatePresence>
                    {running && <p className="animate-pulse opacity-60 mt-2">· · · printing · · ·</p>}
                    <div ref={receiptEndRef} />
                  </div>
                </div>
                <div className="receipt-edge max-w-3xl mx-auto" />
              </motion.div>
            )}
          </AnimatePresence>

          {/* ══ THE REGISTER (Ledger) ══ */}
          <div className="mt-10 gold-border rounded-2xl px-6 py-5">
            <div className="flex flex-wrap items-center justify-between gap-5">
              <div className="flex items-center gap-5">
                <div className="rupee-medal">₹0</div>
                <div>
                  <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-caramel">The Register</p>
                  <div className="text-3xl font-heading font-bold text-cream-light flex items-center gap-1 my-1">
                    <span>₹</span>
                    {"0.00".split("").map((ch, i) =>
                      ch === "." ? (
                        <span key={i}>.</span>
                      ) : (
                        <motion.span
                          key={i}
                          initial={{ rotateX: 90, opacity: 0 }}
                          whileInView={{ rotateX: 0, opacity: 1 }}
                          viewport={{ once: true }}
                          transition={{ delay: 0.1 + i * 0.1, type: "spring", stiffness: 200, damping: 18 }}
                          className="flip-digit text-2xl"
                        >
                          {ch}
                        </motion.span>
                      )
                    )}
                  </div>
                  <p className="text-xs text-cream/60">
                    Total pipeline cost — enforced in code, never just promised.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setLedgerOpen((v) => !v)}
                className="px-4 py-2 rounded-lg mn-btn-ghost text-xs font-bold uppercase tracking-wide"
              >
                {ledgerOpen ? "Close drawer" : "Open the drawer"}
              </button>
            </div>

            <AnimatePresence initial={false}>
              {ledgerOpen && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: "auto", opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  className="overflow-hidden"
                >
                  <div className="flex flex-wrap gap-3 pt-5">
                    {manifestTools.map((tool, i) => (
                      <div key={i} className="kraft kraft-tag rounded-lg px-4 pt-4 pb-3 w-[240px]">
                        <div className="flex justify-between items-center text-[13px] font-black">
                          <span>{tool.name}</span>
                          <span className="text-[8px] uppercase tracking-wider opacity-70">
                            {tool.auth_type === "none" ? "keyless" : "free key"}
                          </span>
                        </div>
                        <p className="text-[11px] mt-1 leading-snug opacity-85">{tool.justification}</p>
                      </div>
                    ))}
                    {manifestTools.length === 0 && (
                      <p className="text-sm text-cream/50 italic">The drawer fills after the first packaged run.</p>
                    )}
                  </div>
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          {/* ══ THE ORDER BOOK (Archive) ══ */}
          <div className="mt-10">
            <p className="text-[10px] font-bold uppercase tracking-[0.25em] text-caramel">The order book</p>
            <h2 className="font-heading font-bold text-2xl gradient-text mb-4">
              Every bake, written down — drag the ribbon to replay
            </h2>

            <AnimatePresence>
              {replayRunId && (
                <motion.div
                  initial={{ opacity: 0, height: 0 }}
                  animate={{ opacity: 1, height: "auto" }}
                  exit={{ opacity: 0, height: 0 }}
                  className="overflow-hidden mb-6"
                >
                  <div className="gold-border rounded-2xl p-6">
                    <div className="flex items-center justify-between mb-4">
                      <h3 className="font-heading font-bold text-lg text-cream-light">
                        Run Replay{" "}
                        <span className="font-mono text-sm text-cream/50">{replayRunId.slice(0, 8)}</span>
                      </h3>
                      <button
                        onClick={() => setReplayRunId(null)}
                        className="text-xs font-bold uppercase tracking-wider text-caramel hover:text-cream"
                      >
                        ✕ close
                      </button>
                    </div>

                    <div className="grid grid-cols-9 gap-2 mb-5 place-items-center">
                      {STATIONS.map((s) => {
                        const st = replayStationStates[s.key];
                        return (
                          <div key={s.key} className={`porthole !w-[46px] !h-[46px] !text-base ${st === "hot" ? "hot" : st === "done" ? "done" : ""}`}>
                            <span>{st === "done" ? "✨" : s.icon}</span>
                          </div>
                        );
                      })}
                    </div>

                    <input
                      type="range"
                      min={0}
                      max={replayEvents.length}
                      value={cursor}
                      onChange={(e) => setCursor(Number(e.target.value))}
                      className="w-full accent-caramel cursor-pointer"
                      aria-label="Replay position"
                    />
                    <div className="flex justify-between text-[10px] font-bold uppercase tracking-wider text-cream/50 mb-4">
                      <span>🔖 start</span>
                      <span>entry {cursor}/{replayEvents.length}</span>
                      <span>end 🔖</span>
                    </div>

                    <div className="receipt-paper rounded-md px-5 py-3 text-[12px] leading-[26px] min-h-[110px]">
                      {visibleReplay.length === 0 ? (
                        <p className="opacity-40 text-center mt-4">— drag the ribbon forward —</p>
                      ) : (
                        visibleReplay.map((ev, i) => (
                          <div key={`${ev.ts}-${i}`} className="whitespace-pre-wrap break-words">
                            <span className="opacity-50">{new Date(ev.ts).toLocaleTimeString()} </span>
                            <span className="font-bold">{ev.agent}</span>
                            <span className="opacity-70"> · {ev.action}</span>
                            {ev.output_summary && (
                              <span className="opacity-80"> — {ev.output_summary.slice(0, 90)}</span>
                            )}
                          </div>
                        ))
                      )}
                    </div>
                  </div>
                </motion.div>
              )}
            </AnimatePresence>

            <div className="ledger-book p-6 max-h-[420px] overflow-y-auto">
              <p className="font-heading font-black text-lg mb-1">Crumb &amp; Co. — Order Book</p>
              <p className="text-[11px] uppercase tracking-[0.2em] opacity-60 mb-4">
                run · started · status · cost
              </p>
              {runs.map((run) => (
                <div
                  key={run.run_id}
                  className={`run-card st-${run.status} ledger-line flex flex-wrap items-center gap-x-5 gap-y-1 py-2.5 pl-3`}
                >
                  <span className="font-mono font-bold text-[13px]">{run.run_id.slice(0, 8)}…</span>
                  <span className="text-[12px] opacity-70">{new Date(run.started_at).toLocaleString()}</span>
                  <span
                    className={`text-[10px] font-black uppercase tracking-wider ${
                      run.status === "completed"
                        ? "text-emerald-700"
                        : run.status === "awaiting_hitl"
                        ? "text-amber-700 animate-pulse"
                        : run.status === "failed"
                        ? "text-red-700"
                        : "text-sky-700"
                    }`}
                  >
                    {run.status}
                  </span>
                  <span className="text-[12px] font-black text-emerald-700">₹{run.spend_total.toFixed(2)}</span>
                  <span className="ml-auto flex gap-4 text-[11px] font-black uppercase tracking-wide">
                    <button onClick={() => setReplayRunId(run.run_id)} className="hover:underline">
                      ▶ Replay
                    </button>
                    <Link href={`/assets?run_id=${run.run_id}`} className="hover:underline">
                      Case
                    </Link>
                  </span>
                </div>
              ))}
              {runs.length === 0 && (
                <p className="text-sm italic opacity-60 py-6 text-center">
                  The book is empty — fire the ovens to write the first entry.
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

"use client";

import { useState, useEffect, useCallback } from "react";
import Navbar from "@/components/Navbar";
import CustomCursor from "@/components/CustomCursor";
import CursorGlow from "@/components/CursorGlow";
import Bakehouse3D from "@/components/Bakehouse3D";
import { listRuns, getRun, submitHITL, RunState, RunListItem } from "@/lib/api-client";
import { motion } from "framer-motion";

export default function ReviewPage() {
  const [runs, setRuns] = useState<RunListItem[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [runState, setRunState] = useState<RunState | null>(null);
  const [feedback, setFeedback] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [message, setMessage] = useState("");
  const [lastDecision, setLastDecision] = useState<"approve" | "reject" | null>(null);

  useEffect(() => {
    listRuns()
      .then((list) => {
        setRuns(list);
        // Auto-select the most recent run that needs review
        const awaiting = list.find((r) => r.status === "awaiting_hitl");
        if (awaiting) {
          setSelectedRunId(awaiting.run_id);
        } else if (list.length > 0) {
          setSelectedRunId(list[0].run_id);
        }
      })
      .catch((e) => console.error(e));
  }, []);

  const refreshRunState = useCallback(() => {
    if (!selectedRunId) return;
    getRun(selectedRunId)
      .then((state) => setRunState(state))
      .catch((e) => console.error(e));
  }, [selectedRunId]);

  useEffect(() => {
    if (!selectedRunId) return;
    refreshRunState();
    const interval = setInterval(refreshRunState, 3000); // Poll for run updates
    return () => clearInterval(interval);
  }, [selectedRunId, refreshRunState]);

  const handleDecision = async (gate: string, action: "approve" | "reject") => {
    if (!selectedRunId) return;
    setSubmitting(true);
    setMessage("");
    try {
      await submitHITL(selectedRunId, gate, { action, feedback });
      setMessage(`Decision '${action}' submitted successfully for gate '${gate}'.`);
      setLastDecision(action);
      setFeedback("");
      refreshRunState();
    } catch (e) {
      setMessage(`Error: ${e instanceof Error ? e.message : String(e)}`);
    } finally {
      setSubmitting(false);
    }
  };

  // Determine which gate is active
  const getActiveGate = () => {
    if (!runState) return null;
    if (runState.hitl.after_analysis.status === "pending") return "after_analysis";
    if (runState.hitl.after_strategy.status === "pending") return "after_strategy";
    if (runState.hitl.before_generation.status === "pending") return "before_generation";
    return null;
  };

  const activeGate = getActiveGate();

  return (
    <div className="min-h-screen midnight pb-12 grain">
      <Bakehouse3D density={10} />
      <CustomCursor mode="tier3" />
      <CursorGlow mode="tier3" />
      <div className="relative z-10">
      <Navbar />

      <div className="max-w-6xl mx-auto px-4 py-8">
        <div className="flex flex-col md:flex-row justify-between items-start md:items-center mb-8 gap-4">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.3em] text-caramel mb-2">
              The Approval Desk
            </p>
            <h1 className="text-5xl font-heading font-black gradient-text leading-none">
              Review Center
            </h1>
            <p className="text-cream/60 mt-2 text-sm">
              The tasting counter — the baker slides each dossier under the lamp for your stamp.
            </p>
          </div>

          <div>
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
          </div>
        </div>

        {message && (
          <div className="mb-6 p-4 mn-card rounded-xl text-cream font-medium text-sm flex items-center justify-between gap-4">
            <span>{message}</span>
            {lastDecision && (
              <span
                key={message}
                className={`stamp ${lastDecision === "approve" ? "approved" : "rejected"} text-sm`}
              >
                {lastDecision === "approve" ? "Approved" : "Rejected"}
              </span>
            )}
          </div>
        )}

        {!runState ? (
          <div className="mn-card rounded-2xl p-12 text-center text-cream/60">
            Loading run details...
          </div>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
            
            {/* Left Col: the marble tasting counter under the pendant lamp */}
            <div className="lg:col-span-2 relative pendant pt-7">
              <div className="light-pool absolute inset-x-4 -top-3 bottom-0 pointer-events-none" />
              <div className="marble rounded-2xl p-4 md:p-6 space-y-6">
              
              {/* Gate 1 Details */}
              {activeGate === "after_analysis" && runState.analysis && (
                <motion.div
                  initial={{ opacity: 0, y: 15 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="dossier glow-card rounded-2xl p-6 space-y-4"
                >
                  <h2 className="text-2xl font-heading font-bold text-cocoa-dark border-b border-cocoa-light/10 pb-2">
                    Gate 1: Business Analysis Review
                  </h2>
                  
                  <div className="space-y-5">
                    <div>
                      <h3 className="font-bold text-xs text-emerald-700 uppercase tracking-[0.2em] mb-2.5 flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-emerald-500" /> Observed Facts — verifiable
                      </h3>
                      <div className="flex flex-wrap gap-2">
                        {runState.analysis.observed_facts?.map((f, i) => (
                          <motion.span
                            key={i}
                            initial={{ opacity: 0, scale: 0.92 }}
                            animate={{ opacity: 1, scale: 1 }}
                            transition={{ delay: i * 0.04 }}
                            className="px-3 py-1.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs leading-snug"
                          >
                            ✓ {f}
                          </motion.span>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h3 className="font-bold text-xs text-amber-700 uppercase tracking-[0.2em] mb-2.5 flex items-center gap-2">
                        <span className="w-2 h-2 rounded-full bg-amber-400" /> Assumptions — need your judgement
                      </h3>
                      <div className="flex flex-wrap gap-2">
                        {runState.analysis.assumptions?.map((f, i) => (
                          <motion.span
                            key={i}
                            initial={{ opacity: 0, scale: 0.92 }}
                            animate={{ opacity: 1, scale: 1 }}
                            transition={{ delay: i * 0.04 }}
                            className="px-3 py-1.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-xs italic leading-snug"
                          >
                            ？ {f}
                          </motion.span>
                        ))}
                      </div>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* Gate 2 Details */}
              {activeGate === "after_strategy" && runState.strategy && (
                <motion.div
                  initial={{ opacity: 0, y: 15 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="dossier glow-card rounded-2xl p-6 space-y-4"
                >
                  <h2 className="text-2xl font-heading font-bold text-cocoa-dark border-b border-cocoa-light/10 pb-2">
                    Gate 2: Content Strategy Review
                  </h2>
                  
                  <div className="space-y-4">
                    <div>
                      <h3 className="font-bold text-sm text-caramel uppercase tracking-wider mb-1">Week Objective</h3>
                      <p className="text-sm">{runState.strategy.week_objective}</p>
                    </div>

                    <div>
                      <h3 className="font-bold text-sm text-caramel uppercase tracking-wider mb-2">Content Pillars</h3>
                      <ul className="list-decimal pl-5 text-sm space-y-1">
                        {runState.strategy.content_pillars?.map((p, i) => (
                          <li key={i} className="font-medium">{p}</li>
                        ))}
                      </ul>
                    </div>

                    <div>
                      <h3 className="font-bold text-sm text-caramel uppercase tracking-wider mb-1">Reasoning & Alignment</h3>
                      <p className="text-sm text-cocoa-light">{runState.strategy.reasoning}</p>
                    </div>
                  </div>
                </motion.div>
              )}

              {/* Gate 3 Details */}
              {activeGate === "before_generation" && runState.content_plan && (
                <motion.div
                  initial={{ opacity: 0, y: 15 }}
                  animate={{ opacity: 1, y: 0 }}
                  className="dossier glow-card rounded-2xl p-6 space-y-4"
                >
                  <h2 className="text-2xl font-heading font-bold text-cocoa-dark border-b border-cocoa-light/10 pb-2">
                    Gate 3: Final Content Plan Preview
                  </h2>
                  
                  <div className="overflow-x-auto">
                    <table className="min-w-full divide-y divide-cocoa-light/10 text-left text-xs font-semibold">
                      <thead>
                        <tr className="bg-cream/40">
                          <th className="p-3">Day</th>
                          <th className="p-3">Format</th>
                          <th className="p-3">Topic</th>
                          <th className="p-3">Hook</th>
                          <th className="p-3">CTA</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-cocoa-light/10">
                        {runState.content_plan.map((item) => (
                          <tr key={item.day} className="hover:bg-cream/20">
                            <td className="p-3 font-bold">{item.day}</td>
                            <td className="p-3">
                              <span className={`px-2 py-0.5 rounded text-[10px] uppercase font-bold ${
                                item.format === "video" ? "bg-amber-100 text-amber-700" : "bg-sky-100 text-sky-700"
                              }`}>
                                {item.format}
                              </span>
                            </td>
                            <td className="p-3">{item.topic}</td>
                            <td className="p-3 font-normal text-cocoa-light italic">&ldquo;{item.hook}&rdquo;</td>
                            <td className="p-3 text-cocoa-light">{item.cta}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </motion.div>
              )}

              {/* No active gate — show the signed-off dossiers read-only */}
              {!activeGate && (
                <>
                  <div className="mn-card rounded-2xl p-8 text-center">
                    <span className="text-4xl">🎉</span>
                    <h3 className="font-heading font-bold text-xl text-cream-light mt-3">
                      No Action Required
                    </h3>
                    <p className="text-cream/60 mt-1 text-sm max-w-md mx-auto">
                      Nothing awaits your stamp — below are this run&apos;s signed-off dossiers, kept on the counter for the record.
                    </p>
                  </div>

                  {runState.analysis && (runState.analysis.observed_facts?.length || 0) > 0 && (
                    <div className="dossier glow-card rounded-2xl p-6 space-y-4">
                      <div className="flex items-center justify-between border-b border-cocoa-light/10 pb-2">
                        <h2 className="text-xl font-heading font-bold text-cocoa-dark">
                          Dossier: Business Analysis
                        </h2>
                        <span className="stamp approved text-[11px] !animate-none">Approved</span>
                      </div>
                      <div>
                        <h3 className="font-bold text-xs text-emerald-700 uppercase tracking-[0.2em] mb-2.5">
                          Observed facts
                        </h3>
                        <div className="flex flex-wrap gap-2">
                          {runState.analysis.observed_facts?.map((f, i) => (
                            <span key={i} className="px-3 py-1.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs leading-snug">
                              ✓ {f}
                            </span>
                          ))}
                        </div>
                      </div>
                      <div>
                        <h3 className="font-bold text-xs text-amber-700 uppercase tracking-[0.2em] mb-2.5">
                          Assumptions
                        </h3>
                        <div className="flex flex-wrap gap-2">
                          {runState.analysis.assumptions?.map((f, i) => (
                            <span key={i} className="px-3 py-1.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-xs italic leading-snug">
                              ？ {f}
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}

                  {runState.strategy && runState.strategy.week_objective && (
                    <div className="dossier glow-card rounded-2xl p-6 space-y-4">
                      <div className="flex items-center justify-between border-b border-cocoa-light/10 pb-2">
                        <h2 className="text-xl font-heading font-bold text-cocoa-dark">
                          Dossier: First-Week Strategy
                        </h2>
                        <span className="stamp approved text-[11px] !animate-none">Approved</span>
                      </div>
                      <div>
                        <h3 className="font-bold text-sm text-caramel-dark uppercase tracking-wider mb-1">Week Objective</h3>
                        <p className="text-sm text-cocoa-dark">{runState.strategy.week_objective}</p>
                      </div>
                      <div>
                        <h3 className="font-bold text-sm text-caramel-dark uppercase tracking-wider mb-2">Content Pillars</h3>
                        <ul className="list-decimal pl-5 text-sm space-y-1 text-cocoa-dark">
                          {runState.strategy.content_pillars?.map((p, i) => (
                            <li key={i} className="font-medium">{p}</li>
                          ))}
                        </ul>
                      </div>
                      <div>
                        <h3 className="font-bold text-sm text-caramel-dark uppercase tracking-wider mb-2">Calls to Action</h3>
                        <div className="flex flex-wrap gap-2">
                          {runState.strategy.ctas?.map((c, i) => (
                            <span key={i} className="px-3 py-1 rounded-full bg-caramel/15 border border-caramel/40 text-cocoa-dark text-xs font-bold">
                              {c}
                            </span>
                          ))}
                        </div>
                      </div>
                    </div>
                  )}
                </>
              )}

              </div>
            </div>

            {/* Right Col: HITL Decisions & Feedback */}
            <div className="space-y-6 lg:sticky lg:top-24 self-start">
              <div className="mn-card rounded-2xl p-6 space-y-4">
                <h3 className="font-heading font-bold text-lg text-cream-light border-b border-caramel/15 pb-2">
                  Review Panel
                </h3>

                <div className="space-y-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-cream/60">Current Status</span>
                  <div className="flex items-center gap-2">
                    <span className={`w-3.5 h-3.5 rounded-full ${
                      runState.status === "awaiting_hitl" ? "bg-amber-500 animate-pulse" : "bg-emerald-500"
                    }`} />
                    <span className="font-bold text-sm uppercase">{runState.status}</span>
                  </div>
                </div>

                {activeGate ? (
                  <div className="space-y-4 pt-2">
                    <div className="space-y-2">
                      <label className="text-xs font-bold uppercase tracking-wider text-cream/60">
                        Feedback / Direction
                      </label>
                      <textarea
                        value={feedback}
                        onChange={(e) => setFeedback(e.target.value)}
                        placeholder="Provide details if rejecting, or optional comments if approving..."
                        className="w-full h-28 p-3 rounded-lg mn-select text-sm focus:ring-caramel focus:border-caramel placeholder-cream/30"
                      />
                    </div>

                    {/* the stamps on the desk */}
                    <div className="flex items-end justify-center gap-6 pt-1">
                      <div className="flex flex-col items-center" aria-hidden>
                        <div className="w-5 h-8 rounded-t-lg bg-gradient-to-b from-[#A34444] to-[#5E2424] shadow-md" />
                        <div className="w-12 h-4 rounded-sm bg-gradient-to-b from-[#3A2213] to-[#1E1109] border border-black/50" />
                        <span className="text-[8px] font-bold uppercase tracking-wider text-red-300/70 mt-1">reject</span>
                      </div>
                      <div className="flex flex-col items-center" aria-hidden>
                        <div className="w-16 h-5 rounded-sm bg-gradient-to-b from-[#23281F] to-[#0E110C] border border-black/60 shadow-[inset_0_2px_6px_rgba(0,0,0,0.9)]" />
                        <span className="text-[8px] font-bold uppercase tracking-wider text-cream/40 mt-1">ink pad</span>
                      </div>
                      <div className="flex flex-col items-center" aria-hidden>
                        <div className="w-5 h-8 rounded-t-lg bg-gradient-to-b from-[#4E8A5A] to-[#2A5434] shadow-md" />
                        <div className="w-12 h-4 rounded-sm bg-gradient-to-b from-[#3A2213] to-[#1E1109] border border-black/50" />
                        <span className="text-[8px] font-bold uppercase tracking-wider text-emerald-300/70 mt-1">approve</span>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <button
                        onClick={() => handleDecision(activeGate, "reject")}
                        disabled={submitting}
                        className="py-2.5 rounded-lg border border-red-400/60 text-red-300 hover:bg-red-500/10 hover:shadow-[0_0_18px_rgba(248,113,113,0.25)] font-bold transition-all duration-200"
                      >
                        Reject
                      </button>

                      <button
                        onClick={() => handleDecision(activeGate, "approve")}
                        disabled={submitting}
                        className="py-2.5 rounded-lg mn-btn font-bold"
                      >
                        Approve
                      </button>
                    </div>
                  </div>
                ) : (
                  <p className="text-xs text-cream/50 italic pt-2">
                    Approvals will activate automatically when a run enters the &lsquo;awaiting_hitl&rsquo; state.
                  </p>
                )}
              </div>
            </div>

          </div>
        )}
      </div>
      </div>
    </div>
  );
}

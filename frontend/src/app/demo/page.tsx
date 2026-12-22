"use client";

import Navbar from "@/components/Navbar";
import CustomCursor from "@/components/CustomCursor";
import CursorGlow from "@/components/CursorGlow";
import { motion } from "framer-motion";

export default function DemoPage() {
  return (
    <div className="min-h-screen bg-cream text-cocoa pb-12">
      <CustomCursor mode="tier3" />
      <CursorGlow mode="tier3" />
      <Navbar />

      <div className="max-w-4xl mx-auto px-4 py-8 space-y-6">
        <div>
          <h1 className="text-4xl font-heading font-bold text-cocoa-dark">
            Platform Walkthrough 🎬
          </h1>
          <p className="text-cocoa-light mt-1 font-medium">
            Watch the automated walkthrough of the Crumb & Co. content generation platform.
          </p>
        </div>

        {/* Video Player Box */}
        <motion.div
          initial={{ opacity: 0, y: 15 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-cocoa-dark rounded-2xl overflow-hidden border border-cocoa-light/20 shadow-2xl relative aspect-video"
        >
          {/* Try to play the walkthrough MP4 from outputs/demo/platform_walkthrough.mp4 */}
          {/* Note: since the file is in outputs/demo, Next.js can serve it if we copy or symlink it to public/ */}
          <video
            src="/demo/platform_walkthrough.mp4"
            controls
            className="w-full h-full object-cover"
          >
            Your browser does not support the video tag.
          </video>
        </motion.div>

        <div className="bg-white rounded-2xl border border-cocoa-light/10 p-6 shadow-sm space-y-4">
          <h3 className="font-heading font-bold text-lg text-cocoa-dark border-b border-cocoa-light/10 pb-2">
            Walkthrough Narrative Script
          </h3>
          
          <div className="space-y-3 font-sans text-sm text-cocoa-dark leading-relaxed">
            <p className="font-bold text-caramel">1. Introduction & Setup</p>
            <p>&ldquo;Welcome to Crumb & Co. content pipeline platform. We start at the Home landing screen featuring high-motion interactive canvas particles and a magnetic CTA that pulls us directly into the Runner. In the runner, we toggle between manual review mode and offline zero-cost generation.&rdquo;</p>
            
            <p className="font-bold text-caramel">2. Decentralized Agent Runs</p>
            <p>&ldquo;We click Trigger Run. The orchestrator triggers the ResearchAgent, then the AnalystAgent, separating facts from assumptions, before interruption by our first HITL gate. We approve it through the Review center, and watch as day-by-day copywriting, image synthesis, and vertically formatted video generation complete in real time.&rdquo;</p>

            <p className="font-bold text-caramel">3. Verification & Compliance</p>
            <p>&ldquo;We then inspect the spend panel, verifying compliance with the ₹0 policy and reviewing the complete manifest of free local dependencies. Finally, we browse the history logs persisted durably inside SQLite, confirming N-times scalability.&rdquo;</p>
          </div>
        </div>
      </div>
    </div>
  );
}

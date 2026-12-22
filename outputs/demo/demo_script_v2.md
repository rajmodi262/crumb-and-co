# Crumb & Co. — 2-Minute Demo Script (v2)

**Covers the two evaluator requests:** ① real businesses, not mock ② what's in
the backend and how it powers the frontend.

Speak naturally (~150 wpm). [SCREEN] = what you record. **VO** = what you say.

---

### 0:00 – 0:12 · The hook
[SCREEN] Landing page. Slow scroll: gold-leaf title → cake wakes → explodes into Kitchen/Review/Theater pieces.

**VO:** "This is an autonomous nine-agent AI system that takes any small
business and produces its entire first week of social media content — five
posts, two reels — for exactly zero rupees."

### 0:12 – 0:40 · REAL business in, strategy out
[SCREEN] Go to Kitchen. Click the "Real business" field, type `theobroma.in`, flip Auto-Approve ON, hit **Fire the Ovens**. Show the order ticket printing the scrape lines ("ResearchAgent · scrape_website… Theobroma…").

**VO:** "It works on real businesses. I paste any public website or Instagram
handle — here, Theobroma, a real Indian patisserie. The Research agent
snapshots their public pages — name, bio, offerings, prices — no login, no
paid API, exactly as the brief requires. That real data becomes the source
pack every other agent builds on."

### 0:40 – 1:05 · Watch it bake
[SCREEN] Stay on Kitchen: portholes lighting one by one, dial sweeping, then the money shot — dough tray in the chamber → DING → a real generated image slides out with steam → cooling rack filling 1/7, 2/7…

**VO:** "Nine agents run in sequence — research, analysis, strategy, planning,
copy, visuals, video, QA, packaging. The oven is literal: raw prompts go in,
and every finished asset slides out the moment it's generated. Every trigger
produces completely fresh creatives — new seeds, a new art direction each run."

### 1:05 – 1:30 · The backend, and how it powers this
[SCREEN] Split moment: show VS Code file tree (`agents/`, `tools/`, `backend/`) for ~4s, then the terminal running uvicorn, then back to the Kitchen with the order ticket open.

**VO:** "Under the hood: a Python FastAPI backend runs the agent pipeline.
Every agent action is logged to a JSONL trace, and the backend streams that
trace to the browser over Server-Sent Events — that's what animates these
portholes and prints this ticket, live, not mocked. The frontend is Next.js
and three-js, and it talks to the backend only through a typed REST-plus-SSE
API. Assets are served straight from the outputs folder with cache-busting
per run."

### 1:30 – 1:48 · Human-in-the-loop + results
[SCREEN] Review page: dossier with facts vs assumptions chips, slam the Approve stamp. Then Display Case: scroll two scenes, pause on the reel playing in the phone.

**VO:** "Humans stay in control — three approval gates, facts separated from
assumptions, one stamp to continue. The finished week lives in the display
case: five posts, two reels with voiceover, captions and hashtags QA-checked."

### 1:48 – 2:00 · The close
[SCREEN] Kitchen Register: ₹0.00 flip counter, open the manifest drawer briefly. End on the landing stats (9 · 7 · ₹0).

**VO:** "And the register never lies — every tool is free-tier or local,
enforced in code. Any business. A full week of content. Zero rupees. Crumb
and Co."

---

**Recording tips**
- Fire the real run ~3 min BEFORE recording the Kitchen segment so assets are
  actively landing while you film (or record the trigger first, film Review /
  Display Case, then come back to catch dings).
- 1280×720 or 1080p window, hide bookmarks bar, 100% zoom.
- The backend segment needs only ~8s of code/terminal — evaluators just need
  to see it exists and connect SSE → live UI.

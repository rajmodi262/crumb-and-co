# Crumb & Co. — Frontend (the Bakery)

A Next.js 16 + React 19 app styled as a **real patisserie**: three.js landing,
bakery-realism inner pages, live SSE run monitoring.

## Run it

```bash
npm install
npm run dev        # http://localhost:3000  (backend must run on :8000)
npm run build      # production build
```

The backend API base is `http://127.0.0.1:8000` (override with
`NEXT_PUBLIC_API_URL`). All server communication goes through
[src/lib/api-client.ts](src/lib/api-client.ts).

## The rooms (pages)

| Route | Room | What happens there |
|---|---|---|
| `/` | **The Storefront** | Scroll-cinematic three.js journey: awning + gold-leaf window → the kawaii cake wakes and explodes into 3D navigation → **"The Recipe"** (brief steps 1–4 with live run data) → the glowing production line of 9 agents → museum-night gallery of real assets → docking CTA. Static fallback for no-WebGL / reduced-motion. |
| `/run` | **The Kitchen** | The great oven: 9 agent portholes, the baking chamber where **dough goes in and the real AI image slides out (DING 🔔 + steam)**, brass control panel (lever, toggles, temperature dial), cooling rack, kitchen order ticket, the ₹0 Register with manifest drawer, and the Order Book archive with ribbon-scrub replay. |
| `/review` | **The Tasting Counter** | Marble counter under a pendant lamp; lit paper dossiers with facts-vs-assumptions chips; physical stamps + ink pad; glowing Approve / ember Reject. Shows signed-off dossiers read-only when no gate is pending. |
| `/assets` | **The Display Case** | Brass-and-glass cases under pendant lamps, prints on easels, reels on propped screens, kraft price tags swinging on twine, wax QA seals, sliding glass sheen. |
| `/spend`, `/history` | — | Redirect into the Kitchen (Register + Order Book). |

## Key components

- `components/BakeryPlanet.tsx` — the whole landing experience (camera rail,
  exploding cake, carousel, recipe section, production line, gallery, bloom)
- `components/Bakehouse3D.tsx` — floating-pastry 3D background for inner pages
- `components/Pastries.tsx` — shared low-poly pastry meshes (donut/cookie/cupcake/macaron)
- `src/app/globals.css` — the **bakery materials kit**: wood, marble, brass,
  curved glass, kraft tags, chalkboard, pendant lamps, oven portholes, dough,
  steam, ledger book, awning, gold-leaf

## Fresh images per run

Asset URLs are cache-busted with `?v=<run_id>` via `backendAssetUrl(path, version)` —
every run overwrites the same file paths, so without the version param the
browser would keep showing the previous run's cached images.

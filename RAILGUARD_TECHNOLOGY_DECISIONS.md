# RailGuard — Technology Evaluation & Decisions

> Evaluated against the **actual** live stack: React 19.3 + TypeScript 5.6 + Vite 8.4, a single injected stylesheet (`GlobalStyles.tsx`), a custom SVG chart set, hash routing, and a Flask/Waitress backend. No Tailwind, no CSS-in-JS runtime, no react-router.

Legend: **Integrated** = installed and actually rendering in the shipped UI. **Selective** = used narrowly where it earns its weight. **Excluded** = deliberately not installed, with a technical reason. **Inspiration** = design reference only, no package added.

---

## 1. The 20 technologies

| # | Technology | Decision | Role in RailGuard |
|---|---|---|---|
| 1 | **Three.js** | **Integrated** | Imperative WebGL scene for the Dashboard railway-network hero. The Hadoop and cluster pages use their existing DOM/SVG visualizations. |
| 2 | **React Three Fiber** | **Excluded** | Single, self-contained scene; imperative three gives exact disposal and avoids a second renderer lifecycle. |
| 3 | **WebGL** | **Integrated (via Three.js)** | The rendering backend for the hero; no direct WebGL calls. |
| 4 | **Shaders / GLSL** | **Selective / not needed** | No effect currently justifies custom GLSL; standard materials + additive pulses deliver the look. |
| 5 | **OGL** | **Excluded** | Lighter than three but duplicates the already-integrated renderer for no measurable gain. |
| 6 | **Babylon.js** | **Excluded** | Full game-engine weight; the product needs one restrained data scene, not an engine. |
| 7 | **PixiJS** | **Excluded** | Excellent for 2D sprites; there is no sprite/particle requirement that SVG/canvas doesn't already meet. |
| 8 | **p5.js** | **Excluded** | Creative-coding runtime unrelated to the enterprise data UI. |
| 9 | **GSAP** | **Integrated** | Page transitions, scroll reveals, hero sequence, timeline/tween utilities, ScrollTrigger. |
| 10 | **Motion for React** | **Excluded** | GSAP + CSS transitions already own the motion language; adding a second animation system risks competing lifecycles. |
| 11 | **Lenis** | **Integrated** | Window-level smooth scroll driven by the GSAP ticker, synced with ScrollTrigger. |
| 12 | **Anime.js** | **Excluded** | Overlaps GSAP entirely; GSAP is stronger for timelines and ScrollTrigger. |
| 13 | **Theatre.js** | **Excluded** | Justified only for complex art-directed 3D sequencings; the hero is a single restrained loop. |
| 14 | **Lottie** | **Excluded** | No authored `.json` animations exist and there is no design pipeline producing them; CSS/SVG animated states cover empty/loading needs. |
| 15 | **Spline** | **Excluded** | Hosted scenes add runtime + network dependency and cannot match the manual disposal/pause control already built. |
| 16 | **Rive** | **Excluded** | Requires `.riv` authoring assets and a runtime; no source assets or authoring capability here. |
| 17 | **React Bits** | **Inspiration** | Reviewed for interaction patterns; its components assume Tailwind/motion, so patterns were re-implemented natively. |
| 18 | **Aceternity UI** | **Inspiration** | Same Tailwind/Framer assumption; visual ideas only, no dependency added. |
| 19 | **Magic UI** | **Inspiration** | Same conclusion; avoided copy-paste components that would introduce a second styling system. |
| 20 | **shadcn/ui** | **Excluded** | Requires Tailwind + Radix; the existing hand-built `ui.tsx` already provides a coherent, theme-aware primitive set. Adding shadcn would create two competing component systems. |

---

## 2. Why the selected combination

**Rendering:** Three.js is the only 3D dependency. The scene (`src/components/three/RailNetwork.tsx`) is lazy-loaded, DPR-clamped, paused when off-screen or when the tab is hidden, fully disposed on unmount, and falls back to a static SVG when WebGL is unavailable. React Three Fiber was evaluated and rejected because a single imperative scene is cheaper and easier to reason about than a reconciler-owned scene graph.

**Motion:** one authority. GSAP owns JS timelines and scroll; Lenis owns smooth scroll and is driven by the GSAP ticker so ScrollTrigger stays in sync. CSS handles hover/press micro-interactions. Nothing else animates.

**Styling/components:** the existing token-driven stylesheet plus `ui.tsx` primitives. This preserves the shipped visual system and avoids a Tailwind migration that would touch every page for no functional gain.

**Assets:** original generated imagery + original inline SVG diagrams. No stock-photo scraping, no fake product screenshots.

---

## 3. Overlap resolution (one capability, one tool)

| Capability | Chosen | Rejected alternatives |
|---|---|---|
| 3D / WebGL rendering | Three.js | R3F, Babylon, OGL, PixiJS, Spline |
| Timeline & scroll animation | GSAP + ScrollTrigger | Motion, Anime.js, Theatre.js |
| Smooth scrolling | Lenis | native `scroll-behavior` (kept as reduced-motion fallback) |
| UI transitions | GSAP + CSS | Motion for React |
| Animated illustrations | CSS/SVG | Lottie, Rive |
| Component foundation | `ui.tsx` + GlobalStyles | shadcn/ui, React Bits, Aceternity, Magic UI |
| Charts | existing SVG `ui.tsx` | external chart libs |

---

## 4. Compatibility notes

- React 19: Three.js and GSAP are framework-agnostic; no peer-dependency conflicts.
- Vite 8: all chosen packages ship ESM and tree-shake cleanly.
- TypeScript: `@types/three` supplies scene typings; GSAP and Lenis ship their own.
- No package requires a CSS framework, PostCSS plugin, or global runtime injection.

## 5. Re-evaluation triggers

A rejected technology should be reconsidered only if a concrete requirement appears:
- **R3F/Theatre:** a multi-scene, art-directed 3D narrative with editor-authored keyframes.
- **Rive/Lottie:** a designer supplies `.riv`/`.json` assets with a real brand animation brief.
- **shadcn/ui:** the project migrates to Tailwind as a deliberate architectural decision.
- **GLSL:** a visual effect (e.g. volumetric route flow) cannot be achieved with standard materials at acceptable cost.

## 6. Preservation audit confirmation

The active `frontend/package.json` and lockfile contain the already-selected `three`, `gsap`, and `lenis` dependencies. The source also contains the Three.js railway scene, GSAP transition/reveal helpers, and Lenis scroll hook. No additional animation, 3D, chart, or component library is needed for the current implementation. The remaining technologies retain the decisions above; this audit did not install or remove packages.

The decisions describe the intended architecture, not a fresh performance benchmark. Current source places the Three.js scene behind a lazy import and includes visibility/reduced-motion handling and a fallback. Build size and runtime behavior still require the approved regression checks and browser review.

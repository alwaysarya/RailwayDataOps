# RailGuard — Visual Asset Manifest

> Every asset below is either an original project-authored vector (SVG) or explicitly marked as unavailable. No stock imagery, no fake screenshots, no decorative mock data.

Last updated: preservation audit continuation.

## 1. Generation / retrieval status

- **AI image generation:** attempted via the available image tool. The service returned `Invalid credential`, so no raster images were produced. This is recorded as an environment limitation, not a completed step.
- **External licensed assets:** no downloader/credentials were available in this run; no third-party image was embedded.
- **Fallback:** original, hand-authored **SVG** artwork was created and is shipped in `frontend/public/assets/`. These are real vector assets, theme-safe, resolution-independent and lightweight.

## 2. Shipped original SVG assets

| Asset | Path | Intended use | Alt text | Status |
|---|---|---|---|---|
| Railway network map | `frontend/public/assets/rail-network-map.svg` | Dashboard hero backdrop and Lineage visual band | "Abstract railway network map with connected stations" | Original, shipped |
| Tracks perspective | `frontend/public/assets/tracks-perspective.svg` | Upload page visual panel | "Railway tracks converging into mist at dawn" | Original, shipped |
| Station architecture | `frontend/public/assets/station-architecture.svg` | About page visual band | "Minimal modern railway station architecture with a sweeping roof" | Original, shipped |
| Distributed flow | `frontend/public/assets/distributed-flow.svg` | Distributed Processing page visual band | "Distributed processing flow from input splits through map, shuffle and reduce" | Original, shipped |
| Quality rings | `frontend/public/assets/quality-rings.svg` | Analytics page visual band | "Data quality profile with completeness, validity and uniqueness rings" | Original, shipped |
| Signal glyph set | inline in `frontend/src/components/Icons.tsx` | Navigation, status, actions | Decorative (`aria-hidden`) or labelled by parent | Original, existing |

### Design constraints applied

- Transparent or self-contained dark panels so they read correctly in light and dark themes.
- No text baked into raster/vector scenes (labels are live HTML for accessibility and localisation).
- SVG only, no filters requiring GPU-heavy blurs beyond a few small Gaussian glows.
- Served from `public/` at stable public paths; the React image components provide explicit `width`/`height` to prevent layout shift.
- Decorative instances use `alt=""` + `aria-hidden="true"`; illustrative instances carry descriptive alt text.

## 3. Provenance & licensing

All shipped SVG assets were authored for this project during this transformation. They contain no third-party trademarks, logos, photographs or font outlines. Licensing status: **original project work, no external attribution required.**

## 4. Raster pipeline (documented, not executed)

If raster photography is later approved:
1. Prefer a licensed source (Unsplash/Pexels/company library) with recorded attribution.
2. Export AVIF + WebP at 1600/800 widths.
3. Store under `frontend/public/assets/photography/` with a manifest entry.
4. Add `loading="lazy"`, `decoding="async"`, explicit dimensions and descriptive alt text.

This pipeline is intentionally **not** claimed as done.

## 5. Preservation audit reconciliation

The manifest table was checked against `frontend/public/assets/` and current page references. The canonical asset set is the five SVG files listed above; `pipeline-flow.svg` is not present and was a stale name in the previous manifest. The SVG files are original vectors and are not raster photographs. The current page usage is Dashboard (rail network), Upload (tracks), About (station), Analytics (quality rings), and Distributed Processing (distributed flow); Lineage also uses the railway network map. Settings and Cleaning do not currently reference these assets.

No existing asset was replaced or removed during this reconciliation.

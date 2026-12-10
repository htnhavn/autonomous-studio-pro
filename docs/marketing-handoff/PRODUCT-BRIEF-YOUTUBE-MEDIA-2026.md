# Product & Engineering Brief — YouTube Media Company 2026 Upgrade
> **Source:** Willway AutoMark Marketing HQ (`/Users/will/Documents/Codes/willway-automark`)
> **Date:** 2026-12-10
> **Evidence Base:** 3-Scout 2025–2026 Market/Policy Harvest + DuckDB `1,169` verified docs + Live `yt-dlp` benchmark of `96` videos across `8` top Media Companies (`yt_media_company_live_benchmarks.json`)
> **Full Visual Report:** `docs/marketing-handoff/YOUTUBE-MEDIA-COMPANY-DEEP-RESEARCH-2026.html`
> **Token-Saving Summary (read first in new threads):** `docs/marketing-handoff/MEDIA-COMPANY-TECH-MEMORY.md`

---

## 1. Two-Way System Architecture (Production ↔ Marketing HQ)

- **This Repo (`AI Video Editor` / Autonomous Studio Pro):** Builds and renders flagship YouTube documentary videos (`exports/<episode_id>/`).
- **Linked Marketing HQ (`willway-automark`):** Runs market/RPM research, A/B title & thumbnail packaging, YouTube OAuth publishing, multi-platform clipping/distribution, sponsor outreach, and retention/RPM post-mortems that feed back into `AI Video Editor`.
- **Machine-Readable Link:** `docs/marketing-handoff/REPO-LINK.json` (mirrored at `/Users/will/Documents/Codes/willway-automark/portfolio/youtube-media/REPO-LINK.json`).

---

## 2. Hard Empirical Constraints (Do Not Violate)

1. **DO NOT generate chaotic/random AI video clips:** YouTube's July 16, 2026 YPP Bucket 2 policy verbatim bans monetization for *"videos that stitch together unrelated or inconsistent AI clips to surprise or shock viewers"*. `Frontiers in Psychology` (Mar 2026, `n=408`) shows AI visual incongruity collapses viewer trust (`3.33 -> 1.92`, `p < 0.001`).
2. **Exploit the May 27, 2026 Non-Photorealistic Exemption (`answer/14328491`):** Photorealistic AI videos receive prominent player AI warning labels, whereas **2D/3D non-photorealistic animation, editorial diagrams, data charts, and programmatic motion graphics are EXEMPT**. `AI Video Editor`'s existing programmatic editorial + 2.5D/3D engine is structurally advantaged — stay 100% non-photorealistic.
3. **30/70 Visual Law:**
   - **Lock 30% Brand Design System:** Consistent typography, color palette, character rig style, chapter cards, and pacing (`+15–25%` Returning Viewer CTR; `OverseerOS n=3,096` confirms packaging consistency has low repetition penalty `r=0.217`).
   - **Vary 70% Episode-Specific Programmatic Visuals:** Bespoke data charts, architecture diagrams, supply-chain maps, annotations, and evidence cards driven by real episode data.
4. **Tier-1 English First (`31.3× – 42.7×` Geo Arbitrage):** US RPM `$4.23` (`31.3×` VN `$0.135`), AU `$5.76` (`42.7×`). Produce primary audio in native-grade English + design visuals with minimal burned-in prose so YouTube Multi-Language Audio (MLA, `+25–33%` watch time) works cleanly across ES/DE/JA/VI tracks on one URL.
5. **Target Niches (by Profit/Production-Hour × YPP Safety):**
   - **Track #1:** *Tech, AI Architecture & B2B Software Explainers* (Fireship × ColdFusion: RPM `$11–$28.5`, Sponsor `$40–$80 CPM`).
   - **Track #2:** *Systems Economics, Supply Chain & Business Mini-Docs* (How Money Works × Wendover × Modern MBA: RPM `$12–$18`, Sponsor `$25–$65 CPM`).
   - **BANNED:** AI personas in Personal Finance/Health/Legal (July 16, 2026 Bucket 3 ban); multi-channel upload farms (Google S-CTS killed `50K` clusters / `130K` channels).

---

## 3. Concrete Upgrade Backlog for `AI Video Editor` (Engine v4.5 -> v5.0 Media Company Edition)

### P0 — Must Build First (Directly Multiplies Revenue & YPP Survival)
1. **16–22 Minute Chaptered Documentary Pipeline (vs current `84s–92s` samples):**
   - Live `yt-dlp` median across 8 top Media Companies is **`20.6 min`** (`16.5–41.3m`). `18–30m` videos yield `1.9×–2.6×` RPM and `150 watch hrs / 1K views` (`3×` faster path to the **Feb 1, 2027 `8,000` watch-hour YPP gate**).
   - Add chapter-level streaming/segment rendering + caching in `studio_render_engine.py` so rendering `16–22 min` (`28,800–39,600` frames at 30fps) runs reliably without RAM blowup.
2. **Deliberate `1.0s` Mid-Roll Audio Pauses at Chapter Boundaries:**
   - Per YouTube's May 12, 2025 Mid-Roll update (`+7%` net yield for natural breaks), automatically insert clean `1.0s` breath/transition silence + export exact `midroll_pause_timestamps_sec` in the episode manifest.
3. **Locked 30% Brand Kit + Expanded 70% Programmatic Data-Viz Templates:**
   - Add declarative `BrandDesignSystem` config (palette, fonts, transition rules) in `director-brief.ts` / `editorial_doc_renderer.py`.
   - Expand non-photorealistic data-viz scenes for Track #1 & #2: architecture block diagrams, animated cash-flow/unit-economics breakdowns, comparison matrices, timeline waterfalls, and cited primary-source callouts.
4. **Episode Marketing Handoff Exporter (`marketing_handoff.json`):**
   - On every `render-brief` completion, emit `exports/<episode_id>/marketing_handoff.json` conforming to `REPO-LINK.json` (`master_mp4_path`, `chapters`, `midroll_pause_timestamps_sec`, `citations_bibliography`, `thumbnail_candidates`, `mla_audio_tracks`) so `willway-automark` can automatically package, upload, and market every video.

### P1 — Next Sprint (Retention, Citations & Multi-Language Scale)
5. **Auto-Citations & Source Trail Generator:**
   - Require `sourceUrl` / `sourceLabel` metadata on data scenes and automatically compile formatted timestamped bibliography entries for YouTube Descriptions (top survival predictor in `1,072`-channel audit).
6. **MLA-Clean Visual Mode + Multi-Track Audio Export:**
   - Separate spoken-language text overlays from universal numeric/icon charts; support exporting clean `M&E` (Music & Effects) stem + English master track + optional localized voice tracks (ES/DE/JA/VI) for YouTube MLA upload.
7. **Native English Voice Pipeline:**
   - Default flagship voiceovers to high-naturalness English voices (ElevenLabs / upgraded TTS with sentence-level prosody pacing, zero robotic cadence).

### P2 — Optimization
8. **Auto-Derived Packaging Assets:** Export 3 high-contrast 16:9 thumbnail frames (1280×720, zero clutter, <=3 words) + 2–3 native vertical teaser hooks (`35–50s`, re-edited rather than raw crop) directly into `exports/<episode_id>/` for `willway-automark` distribution.

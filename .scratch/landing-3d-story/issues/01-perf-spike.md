Status: done, with a changed acceptance: no real-phone numbers were recorded. The phone row is a CPU-throttled desktop viewport; the owner only looked at the page on a phone over LAN (2026-12-11, visual check). Real-phone measurement is a follow-up in `docs/status/known-issues.md`
Type: research
Acceptance: numbers table (fps, draw calls, long tasks, GPU memory) on integrated GPU, SwiftShader and a phone vs spec §8; budgets confirmed or cut

# P0: perf spike

Throwaway ?spike scene: Alex kit, 80 instanced text scraps, toon + outline + grade pass + wipe shader. Measure on real GPU flags, SwiftShader (must route to tier 0) and the owner's phone over LAN.

## Comments
- 2026-12-09 P0 results. Spike at `/spike` (throwaway, removed in P1). Built as the first real versions of the engine modules (`story/engine/`: uniforms + world shader, toon/outline/flat materials, backdrop + highlighter overlay, Alex + 12 poses, instanced thoughts with dissolve, office kit, device tier, governor; 15 unit tests pass). Prod build, Chromium with real GPU flags, this PC = Intel UHD (integrated).

| Run | Level | fps p50 | p95 ms | Draw calls | Tris | Drawing buffer | Est. GPU MB | Loop long tasks |
|---|---|---|---|---|---|---|---|---|
| 1440x900 @1 | full | 60 (vsync) | 16.7 | 38 | 7.9k | 1440x900 | 61 | 0 |
| 1440x900 @1 | ultra | 60 | 16.7 | 38 | 7.9k | 1440x900 | 61 | 0 |
| 1440x900 @1 | lite | 60 | 16.7 | 26 | 3.7k | 1440x900 | 15 | 0 |
| 1440x900 @2 | full (DPR 1.5) | 60 | 16.8 | 38 | 7.9k | 2160x1350 | 110 | 0 |
| 1440x900 @2 | ultra (DPR 2) | 60 | 16.8 | 38 | 7.9k | 2880x1800 | **179** | 0 |
| Uncapped (no vsync) | full / ultra / lite | CPU frame 1.9 / 2.2 / 1.4 ms p95 | | | | | | |
| SwiftShader | detected **tier 0** (stills) | (forced lite: 30 fps) | | | | | | |
| 390x844 touch, CPU 4x throttle | lite | 60 | 16.7 | 21 | 3.2k | | 8 | 0 |

JS (gzip transfer): three chunk 136 KB (549 raw) + engine 44 KB = ~180 KB for the 3D (budget 230 incl. GSAP: OK). Next 16 + React 19 baseline alone is ~130 KB gz.

Found and fixed while measuring:
- Outline shader used `objectNormal` (undeclared in MeshBasicMaterial): use `normal`.
- Thought scraps faced away from the camera (back faces culled): face the camera.
- Paper grain sampled xz only, streaking walls like rain: now a wall-aware 2D domain.
- First render blocked 110-130 ms. Causes, in order: (1) the IntersectionObserver started the loop before warm-up ended (now gated by `warmed`); (2) warm renders with the camera at the origin culled everything so no program was bound (camera now placed at its first shot); (3) all programs bound in one task (now one material per task, each <= 2.3 ms).
- Remaining one-off: the very first draw allocates the drawing buffer: 65 ms with MSAA, 22 ms without (at 1440x900). Constructor itself 37-45 ms (office 8, Alex 3-6, atlas 5).

Decisions for P2 (spec §7/§8 amended):
1. Grade pass folded into the world shader (vignette + grain per fragment): no render target, no extra full-screen pass, same look on every tier.
2. Pixel budget instead of DPR caps: drawing buffer <= ~3.1 MP with MSAA, so GPU memory stays <= 120 MB (ultra at 2x was 179 MB).
3. First-load JS budget corrected to <= 150 KB gz (framework baseline is ~130 KB).
4. Scene construction sliced into separate tasks (office / Alex / atlas / per-material warm) and the renderer is created only during idle with no scroll in the last 300 ms, so the one-off buffer allocation never lands on an interaction. On phones (4x CPU) unsliced construction measured 125 ms: slicing is required, not optional.
5. Thought cloud path must keep clear of the camera near plane (t=1 frame had scraps filling the view).

Pending: owner opens `http://<this PC LAN IP>:3200/spike` on their phone and reads the HUD (fps, p95, tier).

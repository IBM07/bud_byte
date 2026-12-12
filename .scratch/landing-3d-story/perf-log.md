# Baseline report (http://localhost:3200, prod build)

## Lighthouse 12
| | Perf | A11y | BP | SEO | FCP | LCP | TBT | CLS | SI |
|---|---|---|---|---|---|---|---|---|---|
| mobile | 57 | 100 | 100 | 100 | 0.9 s | 4.1 s | 2590 ms | 0.001 | 3.1 s |
| desktop | 69 | 100 | 100 | 100 | 0.2 s | 0.8 s | 960 ms | 0 | 1.5 s |

Top failing audits
- mobile perf: render-blocking-resources (100ms), unused-javascript (76 KiB), bootup-time 5.3 s, mainthread-work-breakdown 6.7 s, LCP element 4.1 s. BP: valid-source-maps.
- desktop perf: bootup-time 2.1 s, mainthread-work-breakdown 2.5 s, total-blocking-time 960 ms, unused-javascript 75 KiB, legacy-javascript 13 KiB. BP: valid-source-maps.
- a11y/seo: none failing.
Raw: lh-mobile.report.json/html, lh-desktop.report.json/html, lh-summary.txt

## Scroll trace (40 s full document, real GPU; rAF capped 60 Hz)
| | desktop 1440x900 @2x (wheel) | mobile 390x844 @3x (scrollTo) |
|---|---|---|
| frames | 2054 | 2386 |
| p50 / p95 / p99 ms | 16.7 / 16.8 / 50.0 | 16.7 / 16.8 / 16.8 |
| % frames >20ms | 3.75 | 0.17 |
| long tasks | 6 (max 475 ms, total 1064 ms) | 0 |
| CLS | 0.0006 | 0.0098 |
| console errors | none | none |
| world level progression | full -> no-grain -> dpr-1 -> no-outlines -> lite (dpr 1.25 at end) | lite throughout (dpr 1.25) |
| calls / triangles | 14-63 / 6995-22307 | 12-54 / 6024-15475 |
Desktop: fps dips 25 (t=2s, 167px), 45-50 around t=8 and t=25; adaptive quality degrades to "lite" by ~y=5600 and stays. Long tasks likely early (load/shader compile), see perf-desktop.json.
Per-2s stats in perf-desktop.json, perf-mobile.json.

## Contact sheets
- <scratchpad>/baseline/sheet-full-desk.png (24 shots, right 60% crop)
- <scratchpad>/baseline/sheet-full-phone.png
- <scratchpad>/baseline/sheet-ws-light.png
- <scratchpad>/baseline/sheet-ws-dark.png
Individual: full-desk-NN.png, full-phone-NN.png, ws-light/, ws-dark/

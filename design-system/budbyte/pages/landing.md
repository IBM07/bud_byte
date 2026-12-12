# Landing page (`/`): surface brief

Overrides MASTER.md for the landing route only. App screens keep MASTER.md as is. Implementation: `docs/frontend/landing.md`; engine decision: `docs/adr/0006-landing-3d-story-engine.md`.
Mode: **Persuade**. Visitor: a forgetful, busy person (often ADHD) who drops promises made in passing. Action: **Try the preview** (`/sign-in`, app on preview data); secondary: Star on GitHub. Proof: a scripted day labelled "Demo"; no testimonials, stats or logos (none exist).

Overrides of MASTER.md for this surface:
- Colour strategy **Committed**: the page mood (sage paper to pine-dark night to golden hour) is the colour; the lime highlighter is the only loud thing. MASTER's no-gradient / no-glow rule still holds (no bloom; window lights are flat quads).
- Decorative motion is allowed here (GSAP ScrollTrigger, Lenis, a full-bleed three.js scene), lazy-loaded, with a static SVG fallback under reduced motion, Save-Data, no or software WebGL.
- Display sizes may go up to 6rem.

## Direction contract
THESIS: Your day is a pile of half-promises, and BudByte is the highlighter that pulls out the one that matters. The page tells one real day, "The Day Alex Forgot", instead of the centred-headline-over-three-cards default.

OWN-WORLD: A small low-poly office diorama (toon shading with outlines, baked AO, real sun shadows on capable devices) behind the whole page. Sage paper ground, pine ink, lime highlighter. Cards are paper notes with a mood-tinted paper tone, grain, a slight tilt and a hand-drawn highlighter; no tape patch (owner removed it 2026-12-11). Props are built in code (no model files) and never lime: lime is BudByte's. The desk lamp lights the desk in front of the monitor; the wall clock sits inside the memory board. Bricolage display, Atkinson body.

STORY: Monday 08:12 Alex says "I'll call Sam" (ch1). It slips (ch2), small misses add up (ch3), the low point (ch4). Alex tells BudByte once in Telegram and the highlighter turns the room bright (ch5). Everything comes back on a wall board (ch6), a kind nudge and an approval from the bus (ch7), done by 16:30 (ch8), pull-back and CTA (ch9). The same day then runs on through the page: evening trust ladder on Alex's monitor, three how-it-works stops (phone, board, plane), a night FAQ with the city lit, and the next sunrise with the closer.

FIRST VIEWPORT: Full-bleed 3D, a low long-lens poster frame of Alex at his desk, subject framed by the lens shift in the free region above the docked card. One wide paper card along the bottom, like a subtitle: "You said you'd *call Sam*." with the mark swipe, a one-line body and **Try the preview** (primary) plus Star on GitHub. Nav: three plain chips, no outer pill (logo chip; GitHub chip from `sm`; solid primary "Try it"), owner 2026-12-11 "don't overdo it"; chapter control (previous, dots, next, pause) on the card's top edge.

FORM: One scroll journey in two parts, `p` (the nine chapters) and `q` (the six stations). One card at a time, fading at its edges. Motion grammar: things arrive by being marked (highlighter) and the camera cuts like film; no decorative flying.

LEGIBILITY RULES (owner, 2026-12-09): every screen stands alone (title, one line, a "when", one clear picture); the words carry the story and the 3D illustrates it, so with no 3D it still reads; each chapter shows its day and time.

ACCESSIBILITY: a pause control for idle motion; Approve in ch7 is a real button with a polite status; cards keep reading order and stay focusable when faded; reduced motion stacks the chapters with the SVG picture.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance. Done 2026-12-12: code review fixed, DESIGN.md synced, stills listed in `apps/web/public/story/PROVENANCE.md`, live (PR #13). Leftovers: `docs/status/known-issues.md`.

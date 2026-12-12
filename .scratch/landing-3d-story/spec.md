# "The Day Alex Forgot": BudByte scroll-driven 3D story (SPEC, approved 2026-12-09)

Status: approved by the owner 2026-12-09 with all five recommendations in §1 accepted (no glow; tiered 3D on phones; honest payoff; clickable Approve; How it works + FAQ). Binding for the build; build plan in issues/01-08. **Shipped 2026-12-12 (PR #13).** Later changes the spec does not show: the whole page became one 3D journey (ticket 07) and cards moved to a bottom caption bar (ticket 08, ADR 0006); the current build is described in `docs/frontend/landing.md`.

**The thesis in one line:** the page itself goes through what BudByte does. It opens foggy, cluttered and grey, the same as an overloaded head. The moment BudByte arrives, a lime highlighter stroke sweeps across the screen, and everything it passes turns clear, ordered and warm.

---

## 1. Assumptions & open questions

### Assumptions (taken from the repo; correct me if any is wrong)
| Topic | Assumption | Source |
|---|---|---|
| Product | **BudByte**: "the buddy that remembers for you". Remembers what you say in passing, nudges kindly, does the chore with your OK, works from Telegram on your phone. | `PRODUCT.md` |
| Audience | Forgetful, busy, ADHD-leaning people. Not "teams", not "professionals". | `PRODUCT.md` |
| Primary CTA | **Try the preview** → `/sign-in`. Secondary: Star on GitHub. | `hero.tsx` |
| Brand | Keep "the highlighter" tokens: sage paper, pine ink, **lime highlighter as the only loud thing**, Bricolage Grotesque + Atkinson Hyperlegible Next. | `MASTER.md` |
| Proof | **No** users, stats, testimonials or logos exist, so none are made up. The story is labelled "Demo. A scripted day." | `PRODUCT.md` Evidence on Hand |
| Stack | Next.js 16 (App Router, Cache Components), React 19 + React Compiler, Tailwind 4, Motion, **GSAP + ScrollTrigger, Lenis and three 0.187 already installed**. | `apps/web/package.json` |
| 3D engine | **Plain imperative three.js, not React Three Fiber.** R3F was tried on this page and removed on 2026-11-28: 905 KB vs 526 KB raw, a 388 ms long task, and React Compiler lint rejects mutating R3F's camera and textures. | `docs/frontend/landing.md` |
| Analytics | None exist today, so there is nothing to break. CTA links keep their hrefs and stable `data-cta` attributes are added, ready for later. | grep: no analytics |
| Character | Original protagonist **Alex** (they/them), stylised and low-poly, built from code primitives. **Sam** (the call) and **Priya** (the invoice) carry over from the current story. | `story-data.ts` |
| Process | This is a Feature. It runs on its own branch `feat/landing-3d-story` from `main`, after Phase 2 is pushed. impeccable, frontend-design and award-tier are used per screen, and it ends with a retro. | `CLAUDE.md` |

### Decisions only you can make (my recommendation first)
1. **Glow.** MASTER bans gradients and glow, and the landing brief keeps that ban. **Recommend: keep it.** In this story, light means the lime highlighter marking the world, plus warmer light colour and fog lifting. No bloom. *Alternative:* a scoped bloom override for chapters 5–8 only.
2. **3D on phones.** On 2026-11-28 we made 3D desktop-only. **Recommend: reverse that,** gated by device tier (§7): capable phones get a lighter portrait scene, and weak ones get the illustrated still frames.
3. **Payoff.** The brief suggests "boss appraisal + handshake + stat". **Recommend: an honest, personal payoff.** Sam's call happens, the viewing is booked, Priya gets the right invoice, and Alex leaves at 16:30 with a free evening. The proof point is facts we actually have (free, MIT, every action asks first), not a made-up statistic.
4. **Interactive beat.** In chapter 7 the visitor can actually **tap "Approve"** on the phone, or keep scrolling and it approves itself. **Recommend: yes.** It is the moment the visitor stops watching and starts using.
5. **New FAQ section** below the story (data, cost, Windows, phone, safety), written only from PRODUCT.md facts. **Recommend: yes.**

---

## 2. Audit of the current homepage

| Piece | Verdict | Why / how it's reused |
|---|---|---|
| `page.tsx` (static, metadata) | **Stays** | Same route, still prerendered static (`○`), same title and description. |
| `hero.tsx`: H1 "You said you'd *call Sam*." | **Reused as chapter 1's text** | It stays the H1 and the LCP element, and the CTAs stay in the first viewport. |
| `hero-field.tsx` + `hero-scene.tsx` (3D paper scraps) | **Evolves** | The scrap system (canvas text textures, theme redraw, off-screen pause, `forceContextLoss` disposal, WebGL probe) becomes the "thoughts" system inside the new world. The probe moves into tier detection. |
| `scraps.ts` | **Reused, grown** | It becomes the world's thought list (40 half-promises). "call Sam" stays the hero scrap. |
| `day-story.tsx` (GSAP pinned clock story) | **Replaced** | Its idea lives on: the wall clock 08:12 → 18:30 is now the scene's clock, driven by scroll. |
| `story-data.ts` + `phone.tsx` (Telegram phone mock) | **Reused** | The phone becomes a DOM overlay pinned to Alex's 3D phone (the "phone portal", ch5 and ch7). It uses the same chat lines, so the thread matches the app. |
| `mark-on-view.tsx`, `ui/highlight.tsx` | **Reused** | Every chapter headline gets its highlighter swipe when that chapter becomes active. |
| `smooth-scroll.tsx` (Lenis) | **Reused** | Lenis drives ScrollTrigger through one shared rAF clock (`gsap.ticker`). |
| `use-media.ts` (`SET_PIECE_QUERY`) | **Replaced** by `device-tier.ts` | The decision moves from screen width to device capability. |
| `trust.tsx` (pine drench, tier ladder) | **Stays below the story** | It is the first normal section after the story. |
| `closer.tsx` (close line + facts + Footer) | **Split** | "Put it down. BudByte's got it." becomes chapter 9's headline. The facts row and Footer stay. |
| `/status`, app routes, `e2e/smoke.spec.ts` | **Untouched** | The landing smoke test gains new assertions; existing ones keep passing. |

**Where the story ends:** after chapter 9's CTA. Below it is ordinary HTML: **Trust (tiers) → How it works (4 short cards, new) → FAQ (new) → facts → Footer.**

---

## 3. Narrative blueprint

The story is one office, one day (08:12 → 18:30) and one camera on one rail. Scroll position is the time of day. The whole story is ~1100vh on desktop and ~900svh on phones. There are two deliberate **quiet beats** (★).

**Thread rule:** one object survives the whole story, the **"call Sam" scrap**. It is the H1 in chapter 1, floats away in chapter 2, ends up crumpled on the floor in chapter 4, smooths out in chapter 5 as the first thing BudByte highlights, and is the last card ticked "done" in chapter 8.

**Colour rule:** **no lime exists in the world until BudByte arrives.** Lime is BudByte. Before chapter 5 the palette is grey, sage and alarm-red. From chapter 5, every lime thing in the scene is something BudByte touched.

| # | Chapter | Scroll | Camera move | Alex (animation) | Props in play | World state (see §5 for numbers) | On-screen copy (H2 + one line) | Accessible equivalent |
|---|---|---|---|---|---|---|---|---|
| 1 | **The ordinary morning** | 0–8% | Opens wide and low at the office door, then a slow dolly behind Alex to a ¾ over-the-shoulder at the desk. FOV 40→34. | Walks in holding a coffee (procedural walk cycle), sits, sets the cup down, and says "call Sam" aloud: a speech bubble pops, then folds into a paper scrap that settles by the monitor. | Desk, monitor, chair, wall clock 08:12, window with low morning sun, coffee, 6 scraps already on the desk. | clarity 0.45, fog 0.035, saturation 0.75, clock 08:12. | **H1:** You said you'd *call Sam*. / Alex did too, at 08:12 on the way in. This is how that day goes. **+ Try the preview / Star on GitHub** | Same H1, paragraph and CTAs as real HTML. An illustration alt: "An office worker sits down at a tidy desk at 8:12 in the morning." |
| 2 | **The forgetting** | 8–19% | Orbits 40° around Alex's head and tilts up to the thought cloud above them, with a slight push-in. | Types, gets interrupted (looks left, then right), and reaches up as a thought drifts away. Brows rise. | **Thought scraps** (instanced, 80 desktop / 24 phone) rise from Alex's head: "11:00 stand-up", "Priya: invoice", "Q3 deck is in… ?", "dentist moved to 3", "call Sam". Each one wobbles, tears (noise-dissolve shader) and **pops into fog**. | clarity 0.45→0.25, fog 0.035→0.07, saturation 0.75→0.5, clock 08:40→10:55. | **Then it slips.** / A meeting, a name, where that file went. Each one floats off before Alex can write it down. | "Thoughts appear above Alex's head and fade away one by one: a meeting, a deadline, a name, a file." |
| 3 | **The consequences** | 19–32% | Moves in three handheld "cuts" on one continuous rail: (a) the empty meeting chair, (b) the overflowing inbox on the monitor, (c) the door with the manager's frown. 0.6° camera shake, turned off under reduced motion. | Rushes, sends an email (a paper plane with the wrong attachment icon), turns, sees the manager, shoulders drop. | Empty chair and clock showing 11:12 in the meeting pod; sticky notes **piling up as a physics-less instanced stack (0→120)**; inbox counter tween 12→87; manager silhouette at the door (same character kit, different palette); the "call Sam" scrap slides off the desk. | clarity 0.25→0.08, fog 0.07→0.11, light shifts to cool fluorescent #CFE0E8 with alarm-red #B3261E rim accents, saturation 0.5→0.35, clock 11:00→15:40. | **Small misses add up.** / The 11:00 started without Alex. Priya got the wrong invoice. Sam never got a call. | "Alex misses a meeting, sends the wrong attachment, and their inbox overflows. Their manager looks disappointed." |
| 4 ★ | **The low point** (quiet beat 1) | 32–40% | **Almost still.** A 4% slow push-in to a high top-down three-quarter view of the desk. The only motion is dust motes in the lamp cone. | Head in hands; a breathing loop (1 px of shoulder rise). | Desk lamp is the only light. The crumpled "call Sam" scrap lies on the floor. The clock reads 18:05 and the office is dark. | clarity 0.0, fog 0.13 (near black), saturation 0.2, ambient 0.05, warm lamp #F2C77A in a small cone. | **It's not you. It's the upkeep.** / Lists, apps and reminders all need keeping. Forgetful brains are bad at keeping. That's not a flaw. | "At the end of the day Alex sits alone at a dark desk, head in hands." |
| 5 | **Discovery** | 40–50% | Pushes into Alex's phone on the desk, **through the screen** (phone portal): the 3D phone face hands over to the real HTML `<Phone>` overlay. | Picks the phone up and types: *"need to call sam about the flat at some point today"*. | Phone mock with the Telegram chat, BudByte's reply *"Got it: call Sam about the flat…"* with its lime mark. **THE MOMENT:** coming back out of the phone, a **lime highlighter stroke sweeps across the whole screen**, and everything behind its edge flips from chaos to clarity in shaders (the `wipe` uniform, §5). The crumpled scrap uncrumples (vertex morph) and turns lime. | clarity 0.0→0.55 **during the wipe** (not a fade: a moving edge), fog 0.13→0.06, first warm daylight returns. | **Say it once. BudByte keeps it.** / Tell BudByte in Telegram, like you'd text a friend. No app to open, no list to keep. | "Alex messages BudByte on their phone. BudByte confirms it will remember to call Sam. A highlighter stroke sweeps across the scene and the room becomes bright." |
| 6 | **Recall** | 50–62% | Pulls back and rises to face the wall above the desk, which becomes a **memory board**. | Looks up; the brows soften into a smile. | Every thought that popped in chapter 2 **flies back out of the fog** (reverse dissolve) and snaps into a clean 4×3 grid of memory cards (spring layout). Four cards grow into **feature beats inside the scene**: ① *Remembers what you said in passing* ② *Nudges at the right moment* ③ *Asks before it acts* ④ *Works from your phone*. Each gets the highlighter swipe when it lands. | clarity 0.55→0.8, fog 0.06→0.025, saturation 0.6→0.95, the sage paper colour returns. | **Everything comes back.** / What you said once turns up again, organised, right when you need it. | A list (`<ul>`) of the four features, each with one sentence. Alt: "The lost thoughts come back as tidy cards on the wall." |
| 7 | **The turnaround** | 62–76% | Two linked moves: (a) 14:05, a close-up on the phone buzzing with a nudge; (b) **Alex walks out**, and the camera follows them through the door. The screen splits: **left**, Alex on the bus with the phone; **right**, the PC back at the desk, which fills in the viewing form **by itself**, its ghost cursor waiting behind an approval card. | Walks out (walk cycle), checks the phone, taps Approve, small fist pump (spring-bouncy, celebration only). | Nudge: *"You said you'd call Sam about the flat today. Want me to set a 10-minute timer?"* Approval: *"Fill in the viewing form… Thursday 6pm?"* · **Review carefully** (T2, wording from `tiers.ts`). **The visitor can tap Approve** (a real button). If they don't, scrolling approves at 72%. Back at the desk: a tidy desk, Priya's invoice sent correctly, a colleague's thumbs-up. | clarity 0.8→0.95, fog 0.025→0.015, bright, ordered, warm, clock 14:05→15:30. | **A nudge, not a nag.** / One kind message with the smallest next step. **Away from your desk? Still fine.** / BudByte asks first, and you answer from your phone. | Two sub-sections with real headings; the nudge and approval read as text; the Approve button is a real `<button>` with its result announced politely. |
| 8 | **The payoff** (★ quiet beat 2 at 84–86%) | 76–86% | Slow 25° arc around the desk in golden-hour window light; then **holds** on the memory board as the last card ticks. | Phone call (hand to ear), laughs, hangs up. The last card, **"Call Sam about the flat"**, ticks **done** (lime tick, bouncy spring). Then the quiet beat: Alex leans back, stretches, and the clock reads 16:30. | Golden window light with long shadows; all cards ticked; manager walks past with a nod (small, not corporate). A paper plane, the right invoice this time, lands on Priya's desk. | clarity 1.0, fog 0.012, golden-hour key #F6C97F, saturation 1.05, clock 16:20→16:30. | **Done. And it's only 4:30.** / Sam's call happened. The viewing's booked. Priya has the right invoice. Nobody kept a list. *Proof row:* Free · Open source (MIT) · Every action waits for your OK. · *Demo: a scripted day.* | Same text; the proof row is a `<ul>`. Alt: "Late afternoon light. Every card is ticked. Alex leans back, relaxed." |
| 9 | **The invitation** | 86–100% | **The reveal pull-back:** out through the window, then up and away. The office shrinks into a diorama… that sits **inside the BudByte speech bubble**. The bubble turns to face the camera and flattens to 2D, and its lime stroke draws across. The 3D mark crossfades pixel-exact into the **real SVG logo** above the CTA. | Alex waves, tiny, from inside the diorama. | Diorama, 3D logo mesh (extruded from the logo SVG path), then the DOM logo. | Calm and confident: clarity 1.0, the fog clears to the page's `bg` colour so the canvas **dissolves into the page** with no seam. | **Put it down. BudByte's got it.** / Free. No card. Works from your phone. **[Try the preview]** · Star on GitHub | Same heading and CTAs as HTML. Alt: "The office shrinks into the BudByte logo." |

**The "no dead scroll" check:** every 10% of scroll changes something visible:
0–10 walk-in and the first scrap · 10–20 thoughts pop · 20–30 consequences pile up · 30–40 ★ the darkness settles (dust, lamp, clock) · 40–50 portal and wipe · 50–60 cards return · 60–70 nudge and walk-out · 70–80 approve and desk return · 80–90 golden hour, ★ the done tick, then pull-back starts · 90–100 logo morph and CTA.

**Copy rules:** second person to the visitor, third person for Alex. Present tense, kind and never guilt-tripping. No eyebrow labels and no all caps. Headings are sentence case. Every headline marks its key phrase with the highlighter.

---

## 4. Scene & art direction

### Look: "paper diorama, toon-lit"
Think of a handmade paper model of an office lit like a stage, not a glossy 3D render. Flat **toon shading** (3-band gradient ramp), **ink outlines** (inverted-hull, one extra draw per hero mesh, no post pass), soft pine-tinted contact shadows (baked blob decals, no shadow maps), paper grain in the material (a tiny tiling noise texture, 64×64). Everything is primitive geometry: **zero downloaded models, zero licences.**

### Palette per state (all derived from tokens; no new brand colours)
| State | Fog / sky | Key light | Fill / ambient | Accents | Grade |
|---|---|---|---|---|---|
| **Neutral** (clarity ≈ 0.45) | `#C9D0CB` sage haze | `#FFF4E0` morning sun, 0.9 | `#E8ECE6`, 0.5 | pine `#1D5E52` | sat 0.75, temp 0 |
| **Chaos** (≈ 0.15) | `#8E9690` grey fog | `#CFE0E8` cool fluorescent, 1.0 | `#59655F`, 0.35 | alarm red `#B3261E` rims, paper `#D9DFD7` | sat 0.4, temp −0.15, vignette 0.35 |
| **Low point** (0) | `#0E1412` night pine | lamp `#F2C77A` 1.4, cone 35° | `#151D1A`, 0.05 | none | sat 0.2, vignette 0.55 |
| **Clarity** (≈ 0.8) | `#F2F4F0` paper | `#FFF1D6` daylight, 1.0 | `#FBFCFA`, 0.6 | **lime `#DDF07E`** (BudByte only), pine | sat 0.95, temp +0.05 |
| **Golden hour** (1.0) | `#F4EBDD` | `#F6C97F` low sun, 1.2 (long shadows) | `#FBFCFA`, 0.55 | lime, pine | sat 1.05, temp +0.15 |
| **Dark theme** | Same ramps shifted to the night tokens (`bg #0E1412`, dark highlight `#3E4A12`). The story works in both themes, and the theme toggle re-grades the scene live. | | | | |

### Alex (the character)
- **Build:** a segmented "action figure" made from rigid parts (rounded-box torso, sphere head, capsule limbs, mitten hands). It has **no skinning**, so it is cheap on any GPU. About 1.8k tris, 12 joints.
- **Look:** pine hoodie, sage trousers, warm-grey skin tone, short tousled hair cap. No lime on Alex until chapter 8, when they wear a lime lanyard badge: BudByte's mark on them.
- **The face is the acting:** two dot eyes, **two brow strips** (angle and height carry worry, surprise and relief), a mouth line that can curve. Plus head tilt and shoulder height. Blinks roughly every 4 s.
- **Animation:** a **pose library** (`idle-sit`, `type`, `reach-up`, `slump`, `head-in-hands`, `phone-look`, `phone-call`, `stand`, `walk` (procedural), `fist-pump`, `wave`, `stretch`), stored as joint quaternions, with **poses blended as pure functions of scroll** plus small idle noise. It scrubs backwards perfectly.
- **Supporting cast** reuses the kit with palette swaps: the manager (slate), Priya (warm ochre), a colleague. They are simplified silhouettes.

### Props (all procedural; instanced where repeated)
Desk ×4, chair ×4, monitor ×4 (an emissive-free screen plane with a canvas texture for the inbox and form), wall clock (hands driven by `clock`), window and blinds (light angle follows `clock`), desk lamp, coffee cup, phone, sticky notes (**InstancedMesh, ≤120**), thought scraps (**InstancedMesh with a text atlas**, ≤80), memory cards ×12, paper plane ×2, door, meeting pod, plant (morphs droopy→perky with clarity), dust motes (Points, ≤300), 3D BudByte logo (extruded from the existing SVG path).

### Camera path
One `CatmullRomCurve3` for position and a second one for the look-at target, each with ~22 control points authored in `rail.ts`, sampled by arc length, so speed is even. FOV, roll and shake come from their own keyframe tracks. **Portrait rail:** phones use a second set of control points that frames vertically (Alex lower in frame, the copy card above), not a squeezed desktop shot.

---

## 5. Scroll & animation architecture

### Core principle: the scene is a pure function of scroll
```
scroll (Lenis) → ScrollTrigger progress p ∈ [0,1]
                    → sampleStory(p) → StoryState   (pure, deterministic, no side effects)
                        → renderer.apply(StoryState) each frame (damped toward target)
```
- **One master timeline.** One ScrollTrigger over the story section (`scrub: true`), with chapters as **labels** at their % (`ch1`…`ch9`, plus sub-labels like `ch5.wipe` and `ch7.approve`). GSAP owns only `p` and the labels; it never touches three objects.
- **Why pure:** it scrubs backwards for free. Any chapter can be jumped to (keyboard nav, deep links `/#ch6`, tests). The **reduced-motion still frames are rendered from the same function** (§7), so every chapter looks the same in every mode. Bugs reproduce from one number.
- **Damping:** the renderer eases toward the target state (critical-damped, ~120 ms) so wheel ticks never stutter. Lenis `lerp 0.11` is kept.
- **Snap:** soft snap only to chapter "rest points" (the middle of quiet beats and text holds), never at the story's ends. This was a lesson from the current pinned story.

### The scene-state object (the key mechanism)
```ts
type StoryState = {
  p: number;              // 0..1 master progress
  chapter: ChapterId;     // active chapter for the HTML overlay + chapter rail
  local: number;          // 0..1 within chapter
  clock: number;          // minutes since midnight, 492 (08:12) → 1110 (18:30); drives sun angle, clock hands
  clarity: number;        // 0 chaos → 1 clarity. The mood axis; NOT monotonic (0.45 → 0 → 1)
  wipe: number;           // 0..1 highlighter sweep (ch5); per-fragment: clarityEff = mix(clarityBefore, clarityAfter, edge(wipe, screenX))
  shake: number;          // 0..1 camera handheld amount (0 under reduced motion)
  thoughts: number;       // 0..1 thought-cloud phase: rise → pop (ch2) → return → grid (ch6)
  clutter: number;        // 0..1 sticky-note stack / inbox count
  portal: number;         // 0..1 phone portal (camera through the screen, DOM phone handoff)
  reveal: number;         // 0..1 final pull-back → logo morph
  pose: [PoseId, PoseId, number]; // blend between two poses
  camera: { pos: Vec3; target: Vec3; fov: number; roll: number };
};
```
**Two axes, not one.** Time of day (`clock`) and mood (`clarity`) are separate. The sun moves honestly through the day, and the mood decides what that light *feels like*. 15:40 in chapter 3 is grey and harsh; 16:30 in chapter 8 is golden. Same sun, different head.

**What clarity drives** (one uniform block shared by every material, updated once per frame):
| Derived value | Formula (clarity c) |
|---|---|
| Fog density | `mix(0.13, 0.012, smooth(c))` |
| Fog colour | 3-stop ramp: night `#0E1412` (0) → grey `#8E9690` (0.2) → paper `#F2F4F0` (1) |
| Saturation | `mix(0.2, 1.05, c)` |
| Key light colour | `mix(fluorescent, sunAt(clock), c)` |
| Ambient | `mix(0.05, 0.6, c²)` |
| Thought behaviour | c<0.3 jitter + drift apart (noise amplitude ↑); c>0.6 spring to grid |
| Prop states | plant droop, desk clutter visibility, sticky-note count, monitor (inbox 87 → "All caught up") |
| Lime availability | `lime = step(BudByteArrived)`: any lime element renders grey until `wipe` passes it |
| Vignette | `mix(0.55, 0.15, c)` |

**The highlighter wipe (chapter 5, the money shot):** the wipe is a screen-space edge. A slanted band, 12° like a real marker stroke, with a hand-drawn edge from a noise texture, travels left→right as `wipe` goes 0→1. Every shader computes `clarityEff` per fragment, so **the world changes exactly under the marker's edge**. The lime band itself is a screen-space overlay quad with the highlighter's texture. It's a mark, not a glow. In reduced motion it becomes a 120 ms crossfade.

### Chapter ↔ scroll map (desktop ~1100vh; phones ~900svh, same %)
`ch1 0–8 · ch2 8–19 · ch3 19–32 · ch4★ 32–40 · ch5 40–50 (wipe 45–48) · ch6 50–62 · ch7 62–76 (approve 72) · ch8 76–86 (★84–86) · ch9 86–100`
The ranges live in one `chapters.ts`, so the overlay, timeline, rail, tests and stills all read the same numbers.

### HTML overlay
Each chapter is a real `<section id="chN">` with its `<h2>` and copy, laid out **in normal flow** (scroll column), so screen readers and crawlers read linearly. On capable devices, sections are visually positioned by the sticky overlay layer; the DOM order never changes. Copy sits on a **paper card** (`surface` with a pine shadow, the scrap motif), so contrast is ≥4.5:1 whatever the 3D behind it is doing.

---

## 6. Component / file structure

```
apps/web/src/
  app/page.tsx                          # composition: <Story/> then <Trust/> <HowItWorks/> <Faq/> <Closer/> <Footer/>
  components/landing/story/
    story.tsx                 (server)  # all 9 chapter <section>s, SSR copy, chapter rail, skip link; mounts <StoryStage/>
    chapters.ts                         # chapter ids, %, labels, copy, alt text: ONE source for everything
    story-stage.tsx           (client)  # decides tier → stills | lite | full; owns canvas lifecycle; crossfades poster→3D
    use-story-progress.ts     (client)  # ScrollTrigger + Lenis → p; seek(label); exposes window.__story in test builds
    chapter-rail.tsx          (client)  # keyboard chapter nav (buttons, aria-current), pause button
    story-stills.tsx          (server)  # reduced-motion / no-WebGL chaptered illustrations (<picture>, AVIF/WebP)
    approve-beat.tsx          (client)  # the clickable Approve in ch7 (reuses Phone + story-data)
    engine/                             # plain three.js, NO React inside (React Compiler-safe, same pattern as hero-scene)
      create-world.ts                   # createWorld(canvas, tier) → { apply(state), resize, setTheme, dispose }
      sample-story.ts                   # sampleStory(p): StoryState  (pure; unit-tested)
      tracks.ts                         # keyframe tracks + easing per property
      rail.ts                           # camera curves (landscape + portrait)
      uniforms.ts                       # shared clarity/wipe/fog/grade uniform block
      materials/world-material.ts (toon, flat, outline; grade + vignette + grain per fragment: no post pass), screen.ts (backdrop, highlighter)
      character/alex.ts, poses.ts, cast.ts
      props/office.ts, thoughts.ts (instanced + text atlas), notes.ts, cards.ts, phone.ts, logo3d.ts, dust.ts
      perf/device-tier.ts, governor.ts  # tier detection + live FPS governor
  components/landing/how-it-works.tsx, faq.tsx   (server, new)
  public/story/ch1..ch9.{avif,webp} + PROVENANCE.md   # generated stills (§7), raster provenance per landing brief
scripts/ (or apps/web/scripts/) render-stills.mjs     # Playwright: seek each chapter rest point → screenshot → encode
```
- **Removed:** `day-story.tsx`, `hero-field.tsx`, `use-media.ts` (folded in). `hero-scene.tsx` logic migrates into `engine/props/thoughts.ts`.
- **Dependencies:** **none new.** three, gsap and lenis are already present. No R3F, drei, postprocessing or detect-gpu (each would need owner approval, and we don't need them).
- **Docs:** `docs/frontend/landing.md` rewritten, `design-system/budbyte/pages/landing.md` direction contract updated (FORM changes from "One forgetful day" to "The Day Alex Forgot"), DESIGN.md synced, ADR `0006-landing-3d-story-engine.md` (plain three + pure scroll function).

---

## 7. Accessibility, reduced motion, mobile, no-WebGL

### Four device tiers, one story
| Tier | Who | What they get |
|---|---|---|
| **0: Stills** | `prefers-reduced-motion`, no WebGL, Save-Data, low-end score, or `?story=static` | The **chaptered illustrated story**: 9 real sections, each with its still frame (rendered from the actual scene, so it's the same art) and its copy. Fades only. Zero three.js downloaded. |
| **1: Lite** | Phones and weak integrated GPUs | Portrait rail, 24 thoughts, 40 notes, no outlines, no grade pass, no dust, DPR 1, simplified cast (manager as a flat cut-out), 30–60 fps target. |
| **2: Full** | Typical laptops and desktops | Everything in §3/§4, DPR ≤ 1.5, grade pass, outlines on hero meshes. |
| **3: Ultra** | Strong GPUs | DPR ≤ 2, 300 dust motes, paper grain on the grade, 120 Hz-friendly. |

**Detection (`device-tier.ts`, no dependency):** a WebGL2 capability probe (then WebGL1), plus `UNMASKED_RENDERER` heuristics (software renderers like SwiftShader or llvmpipe → tier 0), `deviceMemory`, `hardwareConcurrency`, `pointer: coarse`, `saveData`, and screen size. A **2-second warm-up frame-time probe** follows while the poster is still showing.
**Live governor (`governor.ts`):** a rolling 90-frame average. If p95 frame time is >22 ms, it steps down (DPR → outlines → grade → dust → tier 1). If it is <10 ms for 5 s, it steps up one notch (max once). It also handles `webglcontextlost` → instant stills fallback, without a reload. This is what makes "runs on any system" true. The page never stays janky.

### Accessibility checklist
- The **story copy is the content.** The canvas is `aria-hidden="true"` decoration, so everything works with WebGL off, CSS off or JS off.
- **Skip link:** "Skip the story" → `#after-story`, the first focusable element after the global skip link.
- **Chapter rail:** a `<nav aria-label="Story chapters">` of 9 buttons (name + time, e.g. "5. Discovery, 6:10 pm"), with `aria-current="step"`. Arrows and PageUp/PageDown move between chapters (Lenis `scrollTo` label). Focus moves to the chapter heading.
- **Pause control** (WCAG 2.2.2): pauses idle loops (breathing, dust, bob). The scroll-driven parts are user-controlled by definition.
- **Headings:** one `h1` (ch1); chapters use `h2`, and ch7's two beats use `h3`; Trust, How it works and FAQ use `h2`.
- **Contrast:** copy on paper cards hits ≥ 4.5:1 in both themes, checked with axe and a manual pass on the darkest frame (ch4).
- **Vestibular safety:** shake ≤ 0.6° and off under reduced motion; no flashes > 3/s; the wipe is a sweep, not a flash. The portal zoom is capped at 1.6× apparent velocity.
- **The ch7 Approve button** is real, 44 px, keyboard-reachable, with a polite `aria-live` result ("Approved. The form is filled in on your PC."). It is optional: the story never blocks on it.
- **Touch:** native scroll, with Lenis off on `pointer: coarse` (as today). ScrollTrigger `normalizeScroll` is off. iOS address-bar resize uses `svh` units plus `ignoreMobileResize`.

### SEO
All copy is server-rendered and the page stays prerendered static. Each chapter section is crawlable with its heading. Alt text describes each still. Metadata is unchanged, plus an OG image (the ch9 still).

---

## 8. Performance budget & loading strategy

| Metric | Budget | How |
|---|---|---|
| **LCP** (ch1 H1) | ≤ 1.5 s desktop / ≤ 2.0 s on a mid-range Android over 4G | The H1 is static HTML in the first paint; fonts are preloaded already; nothing 3D on the critical path. |
| **CLS** | 0 | The canvas is a fixed layer; the poster and canvas share an identical box. |
| **INP** | < 150 ms | No work on scroll except setting `p`; rendering happens in rAF. |
| **JS, first load** (`/`) | **≤ 150 KB gz** (no three, no GSAP; Next 16 + React 19 baseline is ~130 KB, measured P0) | Copy, rail and stills are server-side or tiny client chunks. |
| **JS, story chunk** (lazy, tier ≥ 1) | **≤ 230 KB gz total** (three ~150 gz with named imports, engine ≤ 45, GSAP + ST ~35) | `next/dynamic(ssr:false)` inside the client stage, started at `requestIdleCallback` after LCP (or when the first scroll starts). |
| **Downloaded 3D assets** | **≤ 40 KB** (paper-noise PNG, edge-noise PNG) | Geometry is procedural and text textures are drawn at runtime: no glTF, no Draco/KTX2 needed. |
| **Stills (tier 0)** | ≤ 45 KB each AVIF (≤ 70 KB WebP), lazy except ch1 | `<picture>` with `loading="lazy"` and `fetchpriority` on ch1 only. |
| **Frame rate** | 60 fps tier 2 (120 Hz-capable), ≥ 45 fps tier 1 | Governor (§7). |
| **Draw calls** | ≤ 90 tier 2 / ≤ 45 tier 1 | Instancing for scraps, notes, cards and dust; merged static office geometry (`mergeGeometries`). |
| **Triangles** | ≤ 120k / ≤ 40k | Low-poly kit. |
| **GPU memory** | ≤ 120 MB | One 2048² text atlas (1024² on tier 1), no shadow maps, and a **pixel budget** of ~3.1 MP for the MSAA drawing buffer in place of fixed DPR caps (P0: 2x DPR ultra measured 179 MB). |
| **Long tasks** | none > 50 ms during scroll; init split across frames | `renderer.compileAsync`, then one material warmed per task (camera at its first shot, loop gated until done); world built in idle slices; renderer created only when there was no scroll for 300 ms (the first draw allocates the drawing buffer: 65 ms with MSAA on Intel UHD, P0). |

**Loading sequence:** (1) HTML: H1, copy and the ch1 still as poster → LCP. (2) Idle: tier probe. (3) Tier ≥ 1: fetch the story chunk, build the world in slices, warm up shaders. (4) The first frame matches the poster pixel-for-pixel (same camera and state at p=0), then a 320 ms crossfade. The visitor never sees a "loading 3D" moment; the poster *is* the loader. (5) If anything fails, stay on stills silently. The rAF loop stops off-screen and in hidden tabs, and everything is disposed on unmount (existing patterns kept).

---

## 9. Phased implementation (each phase demoable)

| Phase | Builds | Demo at the end |
|---|---|---|
| **P0: Perf spike** (½ day) | A throwaway scene with Alex's kit, 80 instanced text scraps, toon + outline + grade, and the wipe shader. Measured on this PC's integrated GPU, real GPU flags, and a phone over LAN. | A numbers table that confirms or cuts the budget **before** art investment. |
| **P1: Skeleton + copy** | `chapters.ts`, `story.tsx` (all 9 SSR sections with final copy), chapter rail, skip link, pause, `use-story-progress`, `sampleStory` (unit-tested), a debug HUD (`?debug`: p, chapter, clock, clarity, fps, tier, scrub slider), and grey placeholder boxes on the camera rail. Trust, How it works, FAQ and Closer below. | Scroll through the whole story with boxes, readable text and keyboard nav; the page is already shippable as text. |
| **P2: World, camera, mood** | Office kit, Alex and the pose library, camera rail (landscape + portrait), the uniform block (fog, grade, light, clarity), the wipe, tiers and governor, poster → 3D handoff, theme re-grade. | Scrubbing changes the day and the mood across the whole office; tier switching works live. |
| **P3: Chapters 1–4** | Walk-in, thought scraps rise and dissolve, consequences (empty chair, notes stack, inbox, paper plane, manager), the low point (lamp, dust, crumpled scrap). | The "before" half of the story, fully art-directed. |
| **P4: Chapters 5–9** | Phone portal and DOM phone handoff, **the highlighter wipe**, recall board and feature cards, nudge, walk-out split screen with the **clickable Approve**, golden-hour payoff and done tick, diorama pull-back → 3D logo → SVG logo crossfade. | The full story, start to CTA. |
| **P5: Polish + fallbacks + QA** | `render-stills.mjs` → tier 0 stills + PROVENANCE; reduced-motion mode; mobile tuning on real devices; budgets enforced (bundle script, perf script with GPU flags); axe, Lighthouse, keyboard and screen-reader pass (NVDA); e2e (each chapter label → screenshot; no console errors; Approve works; skip link; reduced-motion shows stills); impeccable finish review (both themes, 360/768/1024/1440/ultrawide); docs, ADR, retro. | A production-ready landing on a Vercel preview for your sign-off before it reaches `main`. |

---

## 10. Risks & how to cut scope

| Risk | Mitigation |
|---|---|
| Character animation looks stiff | Rigid "action figure" style makes stiffness part of the charm; the brows do the acting; the P0 spike proves the look early. |
| Mobile GPUs vary wildly | Tiers + live governor + stills fallback; tested on a real phone in P0 and P5. |
| The story feels too long | Ranges live in one file, and the HUD shows pacing. Each chapter ≈ 1.2 viewports, tunable in minutes. |
| Visitors miss the CTA | The CTA is in ch1 (first viewport) and ch9, and the top nav keeps "Try it" visible throughout. |
| Pure-function scene gets complex | Tracks are data, not code. `sampleStory` has unit tests per chapter rest point. |
| Bundle creep | The bundle-budget script fails the build over the limits in §8. |
| Scope blow-up | Cut in this order: ultra tier → supporting cast → split screen in ch7 (use a single phone shot) → logo morph (use a plain pull-back) → character (use a stylised silhouette). |

**Minimum version that still tells the story (MVP):** P1 + P2 + a reduced P3/P4: one office, Alex with 5 poses, thoughts that pop into fog (ch2), the low point (ch4), **the highlighter wipe (ch5)**, and thoughts returning as cards (ch6), then the CTA. That keeps the whole thesis (chaos → BudByte's mark → clarity) and drops the set pieces in ch3, ch7 and ch9.

---
## Amendments
- 2026-12-09 (P0): the "grade pass" is folded into the world shader (no render target, no extra pass; every tier gets the full mood). Pixel budget replaces DPR caps. First-load JS budget is 150 KB gz. Details and measurements: `issues/01-perf-spike.md`.
- 2026-12-09 (P1, owner feedback on the spike): legibility rules. (1) Every screen stands alone: a title, one line, its day and time, one clear picture; nobody needs earlier chapters to follow. (2) The words carry the story; the 3D illustrates it, and with no 3D the story still reads. (3) Each chapter states its day and time; the story runs Monday 08:12 to Tuesday 18:30 (chapter 5 is Monday evening, chapters 6-9 the next day). (4) Phone framing is designed, never a cropped desktop shot: picture in the top half, words below. One card is visible at a time. A quality gate (one finished frame, phone and desktop, owner sign-off) sits between P2 and P3.

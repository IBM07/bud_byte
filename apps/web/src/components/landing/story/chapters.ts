/*
 * "The Day Alex Forgot": the ONE source for the landing story (spec §3, §5). Scroll
 * ranges, rest points, copy and text equivalents live here; the server-rendered page,
 * the scroll timeline, the chapter rail, the tests and the still frames all read it.
 *
 * Legibility rules (owner feedback after the P0 spike, 2026-12-09):
 *  1. Every screen stands alone: a title, one line, a "when", and one clear picture.
 *  2. The words carry the story; the 3D illustrates them. With no 3D, it still reads.
 *  3. Each chapter says its day and time, so the arc reads at a glance.
 * Pure data, no imports: unit-tested with `node --test`.
 */

export type ChapterId =
  | "morning"
  | "forgetting"
  | "consequences"
  | "low"
  | "discovery"
  | "recall"
  | "turnaround"
  | "payoff"
  | "invitation";

/** A slice of a chapter's scroll that shows one card. "chat" names a scripted chat. */
export type Panel =
  | { kind: "main"; share: number }
  | { kind: "chat"; share: number; chat: "say-it-once" | "nudge" | "away" }
  | { kind: "feature"; share: number; index: number }
  | { kind: "beat"; share: number };

export type Chapter = {
  id: ChapterId;
  n: number;
  /** Short name for the chapter rail. */
  name: string;
  /** Scroll range as a fraction of the whole story. */
  start: number;
  end: number;
  /** Where the chapter "rests" (rail jumps, snap, still frames). */
  rest: number;
  when: { day: "Monday" | "Tuesday"; time: string; label: string };
  /** H1 for chapter 1, H2 for the rest. */
  title: string;
  /** Words of the title that get the highlighter. */
  mark: string;
  body: string;
  /** What the picture shows, for screen readers and the still frames' alt text. */
  alt: string;
  cta?: true;
  /** Chapter 6: the features, as part of the scene (a list in HTML). */
  features?: { title: string; body: string }[];
  /** Chapter 7: the second beat, its own H3. */
  beat?: { title: string; mark: string; body: string };
  /** Chapter 8: honest proof, facts we actually have. */
  proof?: string[];
  demoNote?: string;
  /** A quiet beat: almost nothing moves (spec: at least two). */
  quiet?: true;
  /** Cards in order; default one "main" card for the whole chapter. */
  panels?: Panel[];
};

const when = (day: "Monday" | "Tuesday", time: string) => ({ day, time, label: `${day} ${time}` });

export const CHAPTERS: readonly Chapter[] = [
  {
    id: "morning",
    n: 1,
    name: "The morning",
    start: 0,
    end: 0.08,
    rest: 0.02,
    when: when("Monday", "08:12"),
    title: "You said you’d call Sam.",
    mark: "call Sam",
    body: "Alex did too, at 08:12 on the way in. Watch what happens to that promise.",
    alt: "Alex, an office worker, sits down at a tidy desk at 8:12 on a Monday morning and says out loud they need to call Sam.",
    cta: true,
  },
  {
    id: "forgetting",
    n: 2,
    name: "It slips",
    start: 0.08,
    end: 0.19,
    rest: 0.15,
    when: when("Monday", "10:40"),
    title: "Then it slips.",
    mark: "slips",
    body: "A meeting, a name, where that file went. Each thought floats off before Alex can write it down.",
    alt: "Notes float up above Alex's head (a stand-up, an invoice, a file, call Sam) and fade away one by one.",
  },
  {
    id: "consequences",
    n: 3,
    name: "Small misses",
    start: 0.19,
    end: 0.32,
    rest: 0.25,
    when: when("Monday", "15:40"),
    title: "Small misses add up.",
    mark: "add up",
    body: "The 11:00 started without Alex. Priya got the wrong invoice. Sam never got a call.",
    alt: "An empty chair at the meeting table, sticky notes piling up, an overflowing inbox, and a manager frowning at the door.",
  },
  {
    id: "low",
    n: 4,
    name: "The low point",
    start: 0.32,
    end: 0.4,
    rest: 0.37,
    when: when("Monday", "18:05"),
    title: "It’s not you. It’s the upkeep.",
    mark: "the upkeep",
    body: "Lists, apps and reminders all need keeping. Forgetful brains are bad at keeping. That’s not a flaw.",
    alt: "The office is dark. Alex sits alone at the desk with their head in their hands, lit only by the desk lamp.",
    quiet: true,
  },
  {
    id: "discovery",
    n: 5,
    name: "Say it once",
    start: 0.4,
    end: 0.5,
    rest: 0.42,
    when: when("Monday", "18:10"),
    title: "Say it once. BudByte keeps it.",
    mark: "BudByte keeps it",
    body: "Alex tells BudByte in Telegram, like texting a friend. No app to open, no list to keep.",
    alt: "Alex messages BudByte on their phone. BudByte replies that it will remember the call with Sam. A highlighter stroke sweeps across the room and it turns bright.",
    panels: [
      { kind: "main", share: 0.45 },
      { kind: "chat", share: 0.55, chat: "say-it-once" },
    ],
  },
  {
    id: "recall",
    n: 6,
    name: "It comes back",
    start: 0.5,
    end: 0.62,
    rest: 0.52,
    when: when("Tuesday", "08:30"),
    title: "Everything comes back.",
    mark: "comes back",
    body: "What you said once turns up again, organised, right when you need it.",
    alt: "The next morning, the thoughts that floated away come back and settle as tidy cards on the wall above Alex's desk.",
    features: [
      { title: "Remembers what you say in passing", body: "Mention it once, in your own words. BudByte keeps the promise and the details." },
      { title: "Nudges at the right moment", body: "One kind message when it’s time, with the smallest next step." },
      { title: "Asks before it acts", body: "Anything that touches your computer waits for your OK, and lands in your activity log." },
      { title: "Works from your phone", body: "Everything works from Telegram, so you can handle it away from your desk." },
    ],
    // One feature per card (one idea per screen).
    panels: [
      { kind: "main", share: 0.4 },
      { kind: "feature", share: 0.15, index: 0 },
      { kind: "feature", share: 0.15, index: 1 },
      { kind: "feature", share: 0.15, index: 2 },
      { kind: "feature", share: 0.15, index: 3 },
    ],
  },
  {
    id: "turnaround",
    n: 7,
    name: "The nudge",
    start: 0.62,
    end: 0.76,
    rest: 0.64,
    when: when("Tuesday", "14:05"),
    title: "A nudge, not a nag.",
    mark: "not a nag",
    body: "Right after lunch, one kind message: you said you’d call Sam today. Want a 10-minute timer?",
    alt: "Alex's phone buzzes with a friendly reminder. Later, on the bus, Alex approves a form that BudByte fills in on the computer back at the desk.",
    beat: {
      title: "Away from your desk? Still fine.",
      mark: "Still fine",
      body: "Sam wants a viewing booked on the agency’s site. BudByte asks first, and Alex answers from the bus.",
    },
    panels: [
      { kind: "main", share: 0.3 },
      { kind: "chat", share: 0.2, chat: "nudge" },
      { kind: "beat", share: 0.25 },
      { kind: "chat", share: 0.25, chat: "away" },
    ],
  },
  {
    id: "payoff",
    n: 8,
    name: "Done",
    start: 0.76,
    end: 0.86,
    rest: 0.82,
    when: when("Tuesday", "16:30"),
    title: "Done. And it’s only 4:30.",
    mark: "only 4:30",
    body: "Sam’s call happened. The viewing’s booked. Priya has the right invoice. Nobody kept a list.",
    alt: "Late afternoon sun. Every card on the wall is ticked off. Alex leans back in their chair, relaxed.",
    proof: ["Free, no card", "Open source (MIT)", "Every action waits for your OK"],
    demoNote: "Demo: a scripted day.",
    quiet: true,
  },
  {
    id: "invitation",
    n: 9,
    name: "Your turn",
    start: 0.86,
    end: 1,
    rest: 0.97,
    when: when("Tuesday", "18:30"),
    title: "Put it down. BudByte’s got it.",
    mark: "BudByte’s got it",
    body: "Free. No card. Works from your phone.",
    alt: "The camera pulls back and the office shrinks into the BudByte logo, a speech bubble with a highlighter stroke.",
    cta: true,
  },
];

/** Timeline labels: one per chapter (its rest point) plus the beats inside chapters. */
export const LABELS: Readonly<Record<string, number>> = {
  ...Object.fromEntries(CHAPTERS.map((c) => [`ch${c.n}`, c.rest])),
  "ch5.portal": 0.42,
  "ch5.wipe": 0.465,
  "ch7.nudge": 0.675,
  "ch7.beat": 0.71,
  "ch7.approve": 0.744, // mid approval panel: time to tap, then the result before the card fades
  "ch8.done": 0.84,
};

export function labelAt(label: string): number {
  const v = LABELS[label];
  if (v === undefined) throw new Error(`Unknown story label: ${label}`);
  return v;
}

export const panelsOf = (c: Chapter): Panel[] => c.panels ?? [{ kind: "main", share: 1 }];

/** Each panel's slice of the timeline (p0..p1), from its share of the chapter. */
export function panelRanges(c: Chapter) {
  const span = c.end - c.start;
  const panels = panelsOf(c);
  return panels.map((panel, i) => {
    const before = panels.slice(0, i).reduce((sum, x) => sum + x.share, 0);
    return { panel, p0: c.start + before * span, p1: c.start + (before + panel.share) * span };
  });
}

/** Stacked layout: index of the last chapter section whose top has passed `line`. */
export function chapterInView(tops: number[], line: number) {
  let found = 0;
  tops.forEach((top, i) => {
    if (top <= line) found = i;
  });
  return found;
}

export function chapterAt(p: number): Chapter {
  const x = Math.min(1, Math.max(0, p));
  return CHAPTERS.find((c) => x >= c.start && x < c.end) ?? CHAPTERS[CHAPTERS.length - 1];
}

/** Story length in small-viewport heights (each chapter gets its share). */
export const STORY_LENGTH_SVH = 1250;

/*
 * The epilogue: after chapter 9 the same day runs on through the page's stations, into the
 * next morning. One entry per `data-station` element, in page order. Each station owns an
 * equal share of the page progress q (0..1): station i covers [i/N, (i+1)/N].
 */
export type StationId = "trust" | "how-1" | "how-2" | "how-3" | "faq" | "closer";

export type Station = {
  id: StationId;
  /** Short name (debug HUD, tests). */
  name: string;
  when: { day: "Tuesday" | "Wednesday"; time: string; label: string };
  /** What the picture shows, for screen readers. */
  alt: string;
};

const whenEpi = (day: "Tuesday" | "Wednesday", time: string) => ({ day, time, label: `${day} ${time}` });

export const EPILOGUE: readonly Station[] = [
  {
    id: "trust",
    name: "Trust",
    when: whenEpi("Tuesday", "19:00"),
    alt: "Evening in the office. Close on Alex's monitor, which lists four risk levels for actions on the computer, from automatic to blocked. The review-carefully level is highlighted.",
  },
  {
    id: "how-1",
    name: "Tell it once",
    when: whenEpi("Tuesday", "19:20"),
    alt: "Close on Alex's phone lying on the desk, showing a chat where Alex tells BudByte something once.",
  },
  {
    id: "how-2",
    name: "It remembers and follows up",
    when: whenEpi("Tuesday", "19:40"),
    alt: "The memory board on the wall, every card ticked off one after another, while the phone on the desk buzzes gently.",
  },
  {
    id: "how-3",
    name: "It helps get it done",
    when: whenEpi("Tuesday", "20:00"),
    alt: "A paper plane carrying the right invoice flies from Alex's desk to Priya's desk across the office.",
  },
  {
    id: "faq",
    name: "Questions",
    when: whenEpi("Tuesday", "23:00"),
    alt: "Night. The office is empty and Alex has gone home. The desk lamp makes a pool of light while the camera slowly circles the desk and the city lights glow through the window.",
  },
  {
    id: "closer",
    name: "Next morning",
    when: whenEpi("Wednesday", "08:10"),
    alt: "Sunrise the next morning. Alex walks in through the door, sits at the desk and waves.",
  },
];

/** Station i's slice of q. */
export function stationRange(id: StationId): { start: number; end: number } {
  const i = EPILOGUE.findIndex((s) => s.id === id);
  if (i < 0) throw new Error(`Unknown station: ${id}`);
  return { start: i / EPILOGUE.length, end: (i + 1) / EPILOGUE.length };
}

/** The station for page progress q, or null before the first one (q = 0). */
export function stationAt(q: number): StationId | null {
  if (!(q > 0)) return null;
  return EPILOGUE[Math.min(EPILOGUE.length - 1, Math.floor(Math.min(1, q) * EPILOGUE.length))].id;
}

/** A station element as measured on the page (document px). */
export type MeasuredStation = { index: number; top: number; height: number };

/** Where a station "starts" in the viewport: when its top crosses this fraction of the height. */
export const ENTRY_LINE = 0.85;

/**
 * q for a scroll position. Station i of N maps to [i/N, (i+1)/N] by how far the scroll is
 * through it, measured from the ENTRY line (station top at 85% of the viewport, i.e. its
 * card is just arriving) so each shot is in place while its card is on screen, not one
 * station late. A station ends where the next begins (no gaps, no overlap, monotone); the
 * last one ends at `maxScroll`, because the page bottoms out before its top could ever reach
 * the entry line plus its height. 0 until the first station enters. `list` must be sorted
 * by top; `entry` is ENTRY_LINE x the viewport height, in px.
 */
export function pageProgress(scrollY: number, list: readonly MeasuredStation[], view: { entry: number; maxScroll: number }): number {
  let q = 0;
  for (let k = 0; k < list.length; k++) {
    const m = list[k];
    const start = m.top - view.entry;
    if (scrollY < start) break;
    const next = list[k + 1];
    const end = next ? Math.min(m.top + m.height - view.entry, next.top - view.entry) : view.maxScroll;
    const f = Math.min(1, Math.max(0, (scrollY - start) / Math.max(1, end - start)));
    q = (m.index + f) / EPILOGUE.length;
  }
  return q;
}

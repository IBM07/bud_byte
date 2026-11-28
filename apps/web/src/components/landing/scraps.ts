/**
 * The hero's paper scraps: the half-promises of an ordinary day. One of them ("call Sam
 * about the flat") is the promise the whole page follows. Positions are for the 3D scene
 * (world units, camera at z=10, fov 35) and, as percentages, for the static HTML poster.
 */
export type Scrap = {
  text: string;
  /** 3D position and tilt. */
  p: [number, number, number];
  rz: number;
  /** HTML poster position on desktop, lg and up (% of the hero box). */
  left: number;
  top: number;
  /** Phone/tablet layout (< lg): position (% of the scrap band above the headline). Only these show there. */
  m?: [number, number];
  hero?: true;
};

export const SCRAPS: Scrap[] = [
  { text: "call Sam about the flat", p: [2.7, -0.9, 1.3], rz: -0.06, left: 62, top: 50, m: [8, 70], hero: true },
  { text: "dentist moved to Tue 4pm", p: [2.0, 1.75, 0.2], rz: 0.07, left: 58, top: 18, m: [4, 25] },
  { text: "reply to Priya re: invoice", p: [4.4, 0.55, -0.6], rz: -0.1, left: 80, top: 36 },
  { text: "Mum's birthday Sat!!", p: [4.7, -2.3, -1.4], rz: 0.12, left: 82, top: 74, m: [46, 46] },
  { text: "renew passport (June)", p: [1.4, 3.1, -2.6], rz: -0.05, left: 50, top: 6 },
  { text: "where did I save the tax pdf", p: [5.2, 2.6, -1.8], rz: 0.05, left: 84, top: 10 },
  { text: "book car service", p: [1.0, -3.0, -1.2], rz: 0.09, left: 46, top: 86 },
  { text: "text Leo back", p: [-4.6, 2.7, -3.2], rz: -0.12, left: 4, top: 8 },
  { text: "return library books", p: [-5.6, -2.9, -2.6], rz: 0.08, left: 2, top: 88 },
  { text: "water the plants", p: [3.5, -3.6, -4.0], rz: -0.04, left: 70, top: 92 },
  { text: "buy oat milk", p: [-1.4, 3.6, -5.5], rz: 0.06, left: 30, top: 4 },
];

import {
  CapsuleGeometry,
  CircleGeometry,
  Euler,
  Group,
  MathUtils,
  Mesh,
  Quaternion,
  SphereGeometry,
  TorusGeometry,
  type BufferGeometry,
  type Material,
} from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import { flat, outline, toon } from "../materials/world-material";
import { JOINTS, lerpFace, type Face, type Joint, type Pose } from "./poses";

/*
 * Alex: a segmented "action figure" (rigid parts, no skinning: cheap on every GPU).
 * About 1.8k triangles, 11 joints + a face (two brows, two dot eyes, a mouth arc).
 * The supporting cast reuses this kit with another palette (cast.ts).
 */

export type CharacterPalette = { skin: string; top: string; bottom: string; hair: string; ink: string; shoe: string; blush: string };

export const ALEX_PALETTE: CharacterPalette = {
  skin: "#C99A7E",
  top: "#1D5E52",
  bottom: "#9FB0A6",
  hair: "#2B2620",
  ink: "#17201C",
  shoe: "#2F3A35",
  blush: "#E39A88",
};

export type Character = ReturnType<typeof createCharacter>;

export function createCharacter(palette: CharacterPalette, opts: { outlines: boolean; detail: number }) {
  const seg = opts.detail >= 2 ? 1 : 0; // segment multiplier for lite tier
  const geos: BufferGeometry[] = [];
  const mats: Material[] = [];
  const g = <T extends BufferGeometry>(x: T) => (geos.push(x), x);
  const m = <T extends Material>(x: T) => (mats.push(x), x);

  const mSkin = m(toon(palette.skin));
  const mTop = m(toon(palette.top));
  const mBottom = m(toon(palette.bottom));
  const mHair = m(toon(palette.hair));
  const mShoe = m(toon(palette.shoe));
  const mInk = m(flat(palette.ink));
  const mGlint = m(flat("#FFFFFF", { key: "flat" }));
  const mBlush = m(flat(palette.blush, { transparent: true, key: "flat-t" }));
  (mBlush as unknown as { opacity: number }).opacity = 0.45;
  const blushGeo = g(new CircleGeometry(0.03, 14));
  const mLine = opts.outlines ? m(outline(palette.ink, 0.014)) : null;

  const part = (geo: BufferGeometry, mat: Material, line = true) => {
    const mesh = new Mesh(geo, mat);
    if (line && mLine) {
      const hull = new Mesh(geo, mLine);
      hull.renderOrder = -1;
      mesh.add(hull);
    }
    return mesh;
  };
  const joint = (parent: Group, x: number, y: number, z: number) => {
    const j = new Group();
    j.position.set(x, y, z);
    parent.add(j);
    return j;
  };

  const root = new Group();
  root.name = "character";
  const j = {} as Record<Joint, Group>;

  j.hips = joint(root, 0, 0.95, 0);
  const pelvis = part(g(new RoundedBoxGeometry(0.34, 0.16, 0.22, 2, 0.05)), mBottom);
  j.hips.add(pelvis);

  j.chest = joint(j.hips, 0, 0.07, 0);
  const torso = part(g(new RoundedBoxGeometry(0.42, 0.52, 0.25, 2 + seg, 0.09)), mTop);
  torso.position.y = 0.25;
  j.chest.add(torso);

  j.head = joint(j.chest, 0, 0.52, 0.01);
  // Hoodie collar ring, so the head sits IN the hoodie instead of on a stick.
  const collar = part(g(new TorusGeometry(0.11, 0.042, 8, 18 + seg * 6)), mTop);
  collar.rotation.x = Math.PI / 2;
  collar.position.set(0, -0.005, -0.01);
  j.head.add(collar);
  const R = 0.175; // big, friendly head
  const headGeo = g(new SphereGeometry(R, 18 + seg * 8, 14 + seg * 6));
  const head = part(headGeo, mSkin);
  head.position.y = 0.19;
  head.scale.set(1, 1.04, 0.98);
  j.head.add(head);
  // Hair: a soft cap that leaves the forehead clear, a few tousled tufts along the
  // hairline and some volume at the back, merged into one mesh (reads as hair, not a helmet).
  const cap = new SphereGeometry(R * 1.07, 20 + seg * 6, 12, 0, Math.PI * 2, 0, Math.PI * 0.5);
  cap.rotateX(-0.42);
  cap.translate(0, 0.205, -0.02);
  const tufts = [-0.085, -0.03, 0.03, 0.085].map((x, i) => {
    const t = new SphereGeometry(0.058 - (i % 2) * 0.008, 12, 9);
    t.scale(1, 0.62, 0.9);
    t.translate(x, 0.318 - Math.abs(x) * 0.35, 0.088 - Math.abs(x) * 0.25);
    return t;
  });
  const back = new SphereGeometry(R * 0.99, 16, 12);
  back.scale(1.02, 0.92, 0.82);
  back.translate(0, 0.19, -0.065);
  const pieces = [cap, ...tufts, back];
  const hairGeo = g(mergeGeometries(pieces.map((x) => x.toNonIndexed()))!);
  pieces.forEach((x) => x.dispose());
  const hair = part(hairGeo, mHair);
  j.head.add(hair);
  // Ears and a small nose
  const earGeo = g(new SphereGeometry(0.035, 10, 8));
  for (const sx of [-1, 1]) {
    const ear = new Mesh(earGeo, mSkin);
    ear.position.set(sx * (R - 0.004), 0.18, -0.01);
    ear.scale.set(0.55, 1, 0.8);
    j.head.add(ear);
  }
  const nose = new Mesh(g(new SphereGeometry(0.022, 10, 8)), mSkin);
  nose.position.set(0, 0.165, R - 0.004);
  j.head.add(nose);

  // Big readable face (it must carry emotion at mid distance): large dot eyes with a white
  // catchlight, thick brow capsules, a chunky mouth arc. Face params drive them (setFace).
  const eyeGeo = g(new SphereGeometry(0.033, 12, 10));
  const glintGeo = g(new SphereGeometry(0.0115, 8, 6));
  const eyes: { eye: Mesh; glint: Mesh }[] = [];
  for (const sx of [-1, 1]) {
    const eye = new Mesh(eyeGeo, mInk);
    eye.position.set(sx * 0.062, 0.2, R - 0.024);
    eye.scale.set(0.9, 1.15, 0.55);
    j.head.add(eye);
    const glint = new Mesh(glintGeo, mGlint);
    glint.position.set(sx * 0.062 + 0.011, 0.2 + 0.015, R + 0.0);
    glint.scale.z = 0.5;
    j.head.add(glint);
    eyes.push({ eye, glint });
    const blush = new Mesh(blushGeo, mBlush);
    blush.position.set(sx * 0.105, 0.14, R - 0.034);
    blush.rotation.y = sx * 0.6;
    j.head.add(blush);
  }
  const browGeo = g(new CapsuleGeometry(0.011, 0.07, 3, 6));
  browGeo.rotateZ(Math.PI / 2);
  const BROW_Y = 0.268;
  const brows = [-1, 1].map((sx) => {
    const b = new Mesh(browGeo, mInk);
    b.position.set(sx * 0.064, BROW_Y, R - 0.022);
    j.head.add(b);
    return { mesh: b, side: sx };
  });
  const MOUTH_Y = 0.118;
  const mouth = new Mesh(g(new TorusGeometry(0.04, 0.009, 6, 16, Math.PI)), mInk);
  mouth.position.set(0, MOUTH_Y, R - 0.018);
  j.head.add(mouth);

  const armGeo = g(new CapsuleGeometry(0.056, 0.2, 3, 8 + seg * 4));
  const foreGeo = g(new CapsuleGeometry(0.05, 0.19, 3, 8 + seg * 4));
  const handGeo = g(new SphereGeometry(0.058, 10, 8));
  for (const [side, sx] of [["L", 1], ["R", -1]] as const) {
    const u = joint(j.chest, sx * 0.25, 0.46, 0);
    const upper = part(armGeo, mTop);
    upper.position.y = -0.15;
    u.add(upper);
    const f = joint(u, 0, -0.31, 0);
    const fore = part(foreGeo, mTop);
    fore.position.y = -0.14;
    f.add(fore);
    const hand = part(handGeo, mSkin, false);
    hand.position.y = -0.31;
    f.add(hand);
    j[`uArm${side}`] = u;
    j[`fArm${side}`] = f;
  }

  const thighGeo = g(new CapsuleGeometry(0.075, 0.28, 3, 8 + seg * 4));
  const shinGeo = g(new CapsuleGeometry(0.064, 0.28, 3, 8 + seg * 4));
  const footGeo = g(new RoundedBoxGeometry(0.12, 0.08, 0.24, 1, 0.03));
  for (const [side, sx] of [["L", 1], ["R", -1]] as const) {
    const t = joint(j.hips, sx * 0.1, -0.04, 0);
    const thigh = part(thighGeo, mBottom);
    thigh.position.y = -0.2;
    t.add(thigh);
    const s = joint(t, 0, -0.43, 0);
    const shin = part(shinGeo, mBottom);
    shin.position.y = -0.19;
    s.add(shin);
    const foot = part(footGeo, mShoe, false);
    foot.position.set(0, -0.42, 0.05);
    s.add(foot);
    j[`thigh${side}`] = t;
    j[`shin${side}`] = s;
  }

  const qa = new Quaternion();
  const qb = new Quaternion();
  const eu = new Euler();
  const toQ = (q: Quaternion, e: readonly [number, number, number] | undefined) =>
    q.setFromEuler(eu.set(MathUtils.degToRad(e?.[0] ?? 0), MathUtils.degToRad(e?.[1] ?? 0), MathUtils.degToRad(e?.[2] ?? 0)));

  let eyesOpen = 1;
  let blinkAmt = 0;
  const updateEyes = () => {
    // Closed eyes become a thin line (reads as a happy or tired arc); the catchlight hides.
    const open = Math.max(0.1, eyesOpen * (1 - blinkAmt * 0.9));
    for (const { eye, glint } of eyes) {
      eye.scale.y = 1.15 * open;
      glint.visible = open > 0.45;
    }
  };

  const setFace = (face: Face) => {
    // Worry (negative brow, positive tilt) lifts the inner ends: the +x brow turns clockwise.
    const angle = Math.max(0, -face.brow) * 0.4 + (face.tilt ?? 0) * 0.42;
    for (const b of brows) {
      b.mesh.rotation.z = -b.side * angle;
      b.mesh.position.y = BROW_Y + face.brow * 0.022 - Math.max(0, face.tilt ?? 0) * 0.004;
    }
    // The arc opens down at rest (a frown); a negative y scale flips it into a smile.
    const amp = face.mouth >= 0 ? Math.max(0.1, face.mouth) : Math.min(-0.1, face.mouth);
    mouth.scale.set(1, -amp * 0.7, 1);
    mouth.position.y = MOUTH_Y + face.mouth * 0.012;
    eyesOpen = face.eyes ?? 1;
    updateEyes();
  };

  /** Applies the blend of two poses (t: 0 = a, 1 = b); the face blends with the joints. */
  const applyPose = (a: Pose, b: Pose, t: number) => {
    for (const name of JOINTS) {
      toQ(qa, a.joints[name]);
      toQ(qb, b.joints[name]);
      j[name].quaternion.slerpQuaternions(qa, qb, t);
    }
    j.hips.position.y = MathUtils.lerp(a.hipsY, b.hipsY, t);
    setFace(lerpFace(a.face, b.face, t));
  };

  /** Eyes close for a blink (0 open .. 1 closed). */
  const blink = (amount: number) => {
    blinkAmt = amount;
    updateEyes();
  };

  return {
    root,
    joints: j,
    applyPose,
    setFace,
    blink,
    dispose() {
      geos.forEach((x) => x.dispose());
      mats.forEach((x) => x.dispose());
    },
  };
}

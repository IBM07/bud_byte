/*
 * Keyframe tracks: value as a pure function of story progress p. Between keys the value
 * eases with smoothstep, so every track has zero velocity at its keys (no visible kinks
 * when the scroll stops on a chapter). Data, not code: tune the story by editing keys.
 */

export type Key = readonly [p: number, value: number];

export const smoothstep = (a: number, b: number, x: number) => {
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)));
  return t * t * (3 - 2 * t);
};

export const lerp = (a: number, b: number, t: number) => a + (b - a) * t;

export function track(keys: readonly Key[]) {
  for (let i = 1; i < keys.length; i++) {
    if (keys[i][0] < keys[i - 1][0]) throw new Error("track keys must be sorted by p");
  }
  return (p: number) => {
    if (p <= keys[0][0]) return keys[0][1];
    const last = keys[keys.length - 1];
    if (p >= last[0]) return last[1];
    let i = 1;
    while (keys[i][0] < p) i++;
    const [p0, v0] = keys[i - 1];
    const [p1, v1] = keys[i];
    return p1 === p0 ? v1 : lerp(v0, v1, smoothstep(p0, p1, p));
  };
}

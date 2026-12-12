import { Color, Float32BufferAttribute, type BufferGeometry, type ColorRepresentation } from "three";

/**
 * Bake a flat vertex colour into a geometry and move it into place (rotate about Y, then
 * translate). Everything static in the office is built this way and merged into one mesh.
 * Kept in its own module so plain geometry builders (and their node tests) can use it
 * without pulling in the materials.
 */
export function colored(geo: BufferGeometry, color: ColorRepresentation, x: number, y: number, z: number, ry = 0) {
  const g = geo.index ? geo.toNonIndexed() : geo;
  if (ry) g.rotateY(ry);
  g.translate(x, y, z);
  const col = new Color(color);
  const n = g.getAttribute("position").count;
  const arr = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) arr.set([col.r, col.g, col.b], i * 3);
  g.setAttribute("color", new Float32BufferAttribute(arr, 3));
  g.deleteAttribute("uv");
  return g;
}

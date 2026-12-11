import { BufferGeometry, Float32BufferAttribute, Mesh, ShaderMaterial } from "three";

import { U, WORLD_GLSL } from "../uniforms";

/*
 * The backdrop: the sky / fog colour behind everything, drawn as one full-screen triangle
 * and wiped like the world. (The lime highlighter band itself is a CSS layer in
 * story-stage.tsx, so it can sweep across the words too.)
 */

let tri: BufferGeometry | null = null;
function fullScreenTriangle() {
  if (tri) return tri;
  tri = new BufferGeometry();
  tri.setAttribute("position", new Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  return tri;
}

const VERT = /* glsl */ `
void main() { gl_Position = vec4(position.xy, 1.0, 1.0); }
`;

export function createBackdrop() {
  const mat = new ShaderMaterial({
    uniforms: U,
    vertexShader: VERT,
    fragmentShader: /* glsl */ `
      ${WORLD_GLSL}
      void main() {
        vec2 mood = bbMood(gl_FragCoord.xy);
        gl_FragColor = vec4(bbFinish(bbFogColor(mood.x), gl_FragCoord.xy), 1.0);
      }`,
    depthWrite: false,
    depthTest: false,
  });
  const mesh = new Mesh(fullScreenTriangle(), mat);
  mesh.frustumCulled = false;
  mesh.renderOrder = -100;
  return mesh;
}

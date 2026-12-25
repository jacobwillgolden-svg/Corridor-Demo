import * as T from 'three';
import { addKiln, type Kiln } from '../hero/kiln';
import { ACROSS, DOWN, PAGES, drawPages } from './pages';
import { paperBlock } from './shape';

export function pagesTexture() {
  const map = new T.CanvasTexture(drawPages());
  map.colorSpace = T.SRGBColorSpace;
  map.anisotropy = 8;
  map.flipY = false; // As glTF has it.
  return map;
}

/** Lets a material find its pages on the sheet they share. `turn` moves every face on by so many pages. */
export function addPages(material: T.MeshLambertMaterial | T.MeshStandardMaterial, turn = 0) {
  const before = material.onBeforeCompile, key = material.customProgramCacheKey();
  material.onBeforeCompile = (shader, renderer) => {
    before.call(material, shader, renderer);
    shader.uniforms.uTurn = { value: turn };
    shader.vertexShader = shader.vertexShader
      .replace('#include <common>', '#include <common>\nuniform float uTurn;')
      .replace('#include <uv_vertex>', `#include <uv_vertex>
        float page = mod(floor(uv.x) + uTurn, ${PAGES}.);
        vMapUv = vec2(fract(uv.x) + mod(page, ${ACROSS}.), uv.y + floor(page / ${ACROSS}.)) / vec2(${ACROSS}., ${DOWN}.);`);
  };
  material.customProgramCacheKey = () => 'pages-' + key;
}

/** Single blocks, for the chain at the top of the page and the clerk's head. */
export function createPaper() {
  const map = pagesTexture(), shape = paperBlock().clone();
  const meshes = new Set<T.Mesh>();
  function remove(mesh: T.Mesh) {
    meshes.delete(mesh);
    (mesh.material as T.Material).dispose();
  }
  return {
    mesh(turn: number, glow?: Kiln) {
      const material = new T.MeshLambertMaterial({ map, color: '#d6dae2' });
      if (glow) addKiln(material, glow);
      addPages(material, turn % PAGES);
      const mesh = new T.Mesh(shape, material);
      meshes.add(mesh);
      return mesh;
    },
    remove,
    dispose() {
      for (const mesh of [...meshes]) remove(mesh);
      shape.dispose();
      map.dispose();
    },
  };
}

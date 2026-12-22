import * as T from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { addKiln, type Kiln } from '../hero/kiln';
import blockUrl from './block.glb?url';
import { ACROSS, DOWN, PAGES, drawPages } from './pages';

/** Which page each face shows: +x, -x, +y, -y, +z, -z. As in design/cube/block.py. */
const FACES = [1, 3, 2, 4, 0, 5];

let loading: Promise<T.BufferGeometry> | undefined;
/** The paper block made in Blender by design/cube/block.py. */
export function loadBlock() {
  loading ??= new GLTFLoader().loadAsync(blockUrl).then(
    ({ scene }) => (scene.getObjectByProperty('isMesh', true) as T.Mesh).geometry,
    (cause) => { loading = undefined; throw cause; },
  );
  return loading;
}

/** A plain box with the same pages on it, for until the block is here, or if it never comes. */
function plainBlock() {
  const box = new T.BoxGeometry(1, 1, 1), uv = box.attributes.uv;
  for (let i = 0; i < uv.count; i++) {
    uv.setXY(i, FACES[Math.floor(i / 4)] + .003 + uv.getX(i) * .994, .003 + (1 - uv.getY(i)) * .994);
  }
  box.clearGroups();
  return box;
}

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

/** Single blocks, for the chain at the top of the page and the clerk's head. `changed` is called when they need drawing again. */
export function createPaper(changed?: () => void) {
  const map = pagesTexture(), plain = plainBlock();
  const meshes = new Set<T.Mesh>();
  let shape: T.BufferGeometry = plain, disposed = false;
  loadBlock().then((loaded) => {
    if (disposed) return;
    shape = loaded.clone();
    for (const mesh of meshes) mesh.geometry = shape;
    changed?.();
  }, (cause) => console.warn("The paper block didn't load, so the blocks stay plain.", cause));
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
      disposed = true;
      for (const mesh of [...meshes]) remove(mesh);
      plain.dispose();
      shape.dispose();
      map.dispose();
    },
  };
}

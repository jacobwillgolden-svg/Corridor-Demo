import * as T from 'three';
import { addKiln, kiln } from '../hero/kiln';
import { gust, swell } from '../hero/wind';
import { addPages, loadBlock, pagesTexture } from './block';

// Awaited here, so if it can't be had the import of the scene fails, and the page shows its still picture instead.
const shape = await loadBlock();

const axes = [new T.Vector3(1, 0, 0), new T.Vector3(0, 1, 0), new T.Vector3(0, 0, 1)];
const moves = [
  { axis: 0, layer: 1, sign: 1 },
  { axis: 2, layer: -1, sign: -1 },
  { axis: 0, layer: -1, sign: -1 },
  { axis: 1, layer: 0, sign: 1 },
  { axis: 1, layer: 1, sign: -1 },
];
const clamp = (v: number) => Math.max(0, Math.min(1, v));
const smooth = (v: number) => { v = clamp(v); return v * v * (3 - 2 * v); };
function turn(v: number) {
  v = clamp(v);
  return smooth(v) + 0.025 * Math.sin(Math.PI * v) ** 2 * Math.sin(2 * Math.PI * v - Math.PI);
}

export function createBlocks(scene: T.Scene) {
  const map = pagesTexture();
  const geometry = shape.clone();
  const p = new T.Vector3();
  const plus = new Float32Array(26 * 3), minus = new Float32Array(26 * 3), core3 = new Float32Array(26 * 3);
  const material = new T.MeshStandardMaterial({ map, color: 0xe4e8ee, roughness: .96 });
  const glow = kiln();
  addKiln(material, glow, true);
  // Every block has the same page on the same face, so once solved each side of the cube is one page nine times over.
  addPages(material);
  const mesh = new T.InstancedMesh(geometry, material, 26);
  mesh.instanceMatrix.setUsage(T.DynamicDrawUsage);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  mesh.frustumCulled = false;
  const group = new T.Group();
  group.position.y = 1.2;
  group.rotation.set(-.055, -.15, -.055);
  group.add(mesh);
  scene.add(group);
  // `away` is how far a block starts from its place, as a share of its way to the middle, and `home` when it is back.
  const blocks: { states: { position: T.Vector3; rotation: T.Quaternion }[]; away: number; home: number; phase: number }[] = [];
  for (let y = -1; y <= 1; y++) for (let z = -1; z <= 1; z++) for (let x = -1; x <= 1; x++) {
    if (!x && !y && !z) continue;
    const position = new T.Vector3(x, y, z);
    const rotation = new T.Quaternion();
    const states = [{ position: position.clone(), rotation: rotation.clone() }];
    for (const move of moves) {
      if (Math.round(position.getComponent(move.axis)) === move.layer) {
        const q = new T.Quaternion().setFromAxisAngle(axes[move.axis], move.sign * Math.PI / 2);
        position.applyQuaternion(q).round();
        rotation.premultiply(q);
      }
      states.push({ position: position.clone(), rotation: rotation.clone() });
    }
    const i = blocks.length;
    for (let a = 0; a < 3; a++) {
      plus[3 * i + a] = Number(states[0].position.getComponent(a) < 1);
      minus[3 * i + a] = Number(states[0].position.getComponent(a) > -1);
      core3[3 * i + a] = -states[0].position.getComponent(a);
    }
    const top = position.y === 1;
    blocks.push({
      states,
      away: top ? .42 + .75 * Math.abs(Math.sin(i * 8.7)) : .05 * Math.abs(Math.sin(i * 5.1)),
      home: top ? .2 + (i % 5) * .15 : .5,
      phase: i * 1.79,
    });
    mesh.setColorAt(i, new T.Color().setScalar(.83 + .17 * Math.abs(Math.sin(i * 7.3))));
  }
  geometry.setAttribute('aKilnPlus', new T.InstancedBufferAttribute(plus, 3));
  geometry.setAttribute('aKilnMinus', new T.InstancedBufferAttribute(minus, 3));
  geometry.setAttribute('aKilnCore', new T.InstancedBufferAttribute(core3, 3));


  const matrix = new T.Matrix4(), q = new T.Quaternion(), partial = new T.Quaternion();
  const scale = new T.Vector3();
  return {
    update(progress: number, time: number) {
      const stage = clamp((progress - .08) / .8) * 5;
      const step = Math.min(4, Math.floor(stage));
      const state = 5 - step;
      const move = moves[state - 1];
      const angle = -move.sign * Math.PI / 2 * turn(stage - step);
      const closing = smooth((progress - .88) / .12);
      const spacing = T.MathUtils.lerp(1.045, .997, closing) + .085 * (1 - smooth(progress / .88));
      glow.power.value = 1 + .9 * Math.sin(Math.PI * closing);
      partial.setFromAxisAngle(axes[move.axis], angle);
      scale.setScalar(.982);
      for (let i = 0; i < blocks.length; i++) {
        const block = blocks[i], start = block.states[state];
        p.copy(start.position);
        q.copy(start.rotation);
        if (Math.round(p.getComponent(move.axis)) === move.layer) {
          p.applyQuaternion(partial);
          q.premultiply(partial);
        }
        if (progress < .08 && (start.position.y === 0 || start.position.y === 1)) {
          const initial = moves[start.position.y === 1 ? 4 : 3];
          const offset = -initial.sign * .58 * (1 - smooth(progress / .08));
          partial.setFromAxisAngle(axes[1], offset);
          p.applyQuaternion(partial);
          q.premultiply(partial);
          partial.setFromAxisAngle(axes[move.axis], angle);
        }
        // Straight out from the middle, and the whole upper half stretched alike: so no block ever passes through another.
        const out = block.away * (1 - smooth((progress - block.home + .2) / .2)) * (.2 + .8 * smooth((p.y + 1) / 2));
        const wind = out * (gust(p.x, p.z, time) + swell(p.x, time) * .3);
        p.multiplyScalar(spacing + out * (1 + .05 * Math.sin(time * 1.3 + block.phase)) + .05 * Math.max(0, wind));
        if (p.y > .55) p.y += (p.y - .55) * .5 * (1 - smooth(progress / .7));
        if (out > .01) {
          const tumble = Math.min(.5, out * .35);
          partial.setFromAxisAngle(axes[i % 3], tumble * Math.sin(block.phase + time * .3));
          q.premultiply(partial);
          partial.setFromAxisAngle(axes[move.axis], angle);
        }
        matrix.compose(p, q, scale);
        mesh.setMatrixAt(i, matrix);
      }
      mesh.instanceMatrix.needsUpdate = true;
    },
    dispose() { mesh.dispose(); geometry.dispose(); material.dispose(); map.dispose(); },
  };
}


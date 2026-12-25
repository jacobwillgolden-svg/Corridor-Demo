import * as T from 'three';
import { rest } from '../ui/room';
import { canvasTexture, rng } from './paper';

function hill(x: number, z: number, cx: number, cz: number, sx: number, sz: number) {
  return Math.exp(-(((x - cx) / sx) ** 2 + ((z - cz) / sz) ** 2));
}

function ridge(x: number, z: number, cx: number, cz: number, sx: number, sz: number) {
  const u = x - cx + .34 * (z - cz);
  return Math.exp(-(Math.abs(u / sx) ** 1.4) - ((z - cz) / sz) ** 2);
}

export function groundHeight(x: number, z: number) {
  return -1.27 + 1.8 * hill(x, z, -3.2, -.1, 3, 2.65) + 1.9 * ridge(x, z, -9, -5, 2.9, 4.4)
    + 1.12 * hill(x, z, 5.9, -1, 2.9, 3) + 1.3 * ridge(x, z, 10, -9, 3.8, 4.4)
    + .9 * ridge(x, z, -1, 4.1, 2.4, 1.7) + .44 * hill(x, z, 4, 4, 2, 2)
    + .8 * ridge(x, z, -3, -10, 3.4, 3.2) + .95 * ridge(x, z, 3, -16, 4, 5)
    + .11 * Math.sin(x * 1.56 + z * 1.17) + .07 * Math.cos(z * 2.28 - x * .87);
}

// Overlap strips with a dark lip and wrap each strip crossing a tile edge.
function litter() {
  const random = rng(51);
  const tile = canvasTexture(1024, 1024, ctx => {
    ctx.fillStyle = '#354354';
    ctx.fillRect(0, 0, 1024, 1024);
    for (let i = 0; i < 8400; i++) {
      const x = random() * 1024, y = random() * 1024, a = -.65 + (random() - .5) * 1.3;
      const w = 28 + random() * 76, h = 2 + random() * 7;
      const shade = Math.floor(86 + random() * 98);
      for (const u of [x, ...(x < 110 ? [x + 1024] : x > 914 ? [x - 1024] : [])]) {
        for (const v of [y, ...(y < 110 ? [y + 1024] : y > 914 ? [y - 1024] : [])]) {
          ctx.save();
          ctx.translate(u, v);
          ctx.rotate(a);
          ctx.fillStyle = '#182333b0';
          ctx.fillRect(-w * .4, -h * .25, w, h * 1.25);
          ctx.fillStyle = `rgb(${shade},${shade + 10},${shade + 24})`;
          ctx.fillRect(-w * .5, -h * .5, w, h);
          ctx.fillStyle = '#c6d7ea77';
          ctx.fillRect(-w * .5, -h * .5, w, 1);
          ctx.fillStyle = '#222d4070';
          ctx.fillRect(-w * .01, -h * .5, w * .37, h);
          ctx.restore();
        }
      }
    }
  });
  tile.wrapS = tile.wrapT = T.RepeatWrapping;
  tile.repeat.set(15, 11);
  return tile;
}

function ribbon(shape: number) {
  const geometry = new T.PlaneGeometry(1, 1, 2, 1);
  const pos = geometry.attributes.position;
  for (let i = 0; i < pos.count; i++) {
    const u = pos.getX(i), v = pos.getY(i);
    pos.setXYZ(i, u, .11 * (1 - Math.abs(u) * 2) + shape * .08 * v, -v);
  }
  geometry.computeVertexNormals();
  return geometry;
}

export async function createDunes(scene: T.Scene) {
  const texture = litter();
  await rest();
  const bed = new T.PlaneGeometry(72, 52, 256, 192);
  bed.rotateX(-Math.PI / 2);
  bed.translate(0, 0, -14);
  const vertices = bed.attributes.position;
  const random = rng(97);
  for (let i = 0; i < vertices.count; i++) {
    vertices.setY(i, groundHeight(vertices.getX(i), vertices.getZ(i)) + random() * .022);
  }
  bed.computeVertexNormals();
  const material = new T.MeshLambertMaterial({ map: texture, transparent: true });
  material.onBeforeCompile = shader => {
    shader.fragmentShader = shader.fragmentShader.replace('#include <fog_fragment>', `#include <fog_fragment>
      gl_FragColor.a *= 1.0 - smoothstep(25.0, 38.0, vFogDepth);`);
  };
  const dunes = new T.Mesh(bed, material);
  dunes.receiveShadow = true;
  scene.add(dunes);
  await rest();

  const white = new T.MeshLambertMaterial({ side: T.DoubleSide, color: '#a0b3ca' });
  const piece = new T.Object3D();
  const normal = new T.Vector3(), slope = new T.Vector3(), across = new T.Vector3();
  const basis = new T.Matrix4();
  const strips = [0, 1].map(shape => {
    const mesh = new T.InstancedMesh(ribbon(shape), white, 12500);
    for (let i = 0; i < mesh.count; i++) {
      const z = 5.8 - random() ** 1.36 * 15;
      const x = (random() - .5) * (9 - z) * 1.81;
      const length = .15 + .29 * random(), width = .018 + .027 * random();
      const rise = random();
      const height = groundHeight(x, z);
      const dx = (groundHeight(x + .06, z) - groundHeight(x - .06, z)) / .12;
      const dz = (groundHeight(x, z + .06) - groundHeight(x, z - .06)) / .12;
      normal.set(-dx, 1, -dz).normalize();
      const angle = Math.atan2(dz, dx) + (random() - .5) * 1.6 + .2;
      slope.set(Math.cos(angle), 0, Math.sin(angle));
      slope.y = dx * slope.x + dz * slope.z;
      slope.normalize();
      across.crossVectors(slope, normal).normalize();
      basis.makeBasis(slope, normal, across);
      piece.quaternion.setFromRotationMatrix(basis);
      piece.position.set(x, height + .022 + rise * .065, z);
      piece.scale.set(length, .045 + rise * .06, width);
      piece.updateMatrix();
      mesh.setMatrixAt(i, piece.matrix);
      mesh.setColorAt(i, new T.Color().setScalar(.53 + .46 * rise));
    }
    mesh.receiveShadow = true;
    scene.add(mesh);
    return mesh;
  });
  return {
    quality(phone: boolean) { strips.forEach(mesh => { mesh.count = phone ? 5400 : 12500; }); },
    dispose() {
      strips.forEach(mesh => { mesh.dispose(); mesh.geometry.dispose(); });
      [texture, bed, material, white].forEach(item => item.dispose());
    },
  };
}

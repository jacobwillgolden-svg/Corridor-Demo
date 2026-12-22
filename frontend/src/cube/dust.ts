import * as T from 'three';
import { canvasTexture, rng } from '../hero/paper';
import { gust, swell } from '../hero/wind';
import { duneHeight } from './dunes';

const LIFE = 7; // Seconds from the crest until a plume is gone.

/** What the wind takes off the crests: long veils of dust, fine grains and a few shreds. */
export function createDust(scene: T.Scene, camera: T.Camera, phone: boolean) {
  const random = rng(484);
  const veil = canvasTexture(512, 256, (ctx) => {
    for (let i = 0; i < 260; i++) {
      const x = 40 + random() * 330, y = 225 - (x - 40) * .42 + (random() - .5) * (20 + x * .24);
      const long = 50 + random() * 130;
      ctx.setTransform(1, 0, 0, 1, x, y);
      ctx.rotate(-.38 + (random() - .5) * .3);
      const line = ctx.createLinearGradient(-long / 2, 0, long / 2, 0);
      line.addColorStop(0, 'rgba(205,222,246,0)');
      line.addColorStop(.4, `rgba(205,222,246,${.03 + random() * .05})`);
      line.addColorStop(1, 'rgba(205,222,246,0)');
      ctx.fillStyle = line;
      ctx.beginPath();
      ctx.ellipse(0, 0, long / 2, 3 + random() * 11, 0, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.setTransform(1, 0, 0, 1, 0, 0);
  });
  const spots = [[-5.2, -1.4], [-3.4, 1.9], [-7.6, -4.6], [2.9, -3.1], [4.6, -.6], [-1.6, -5.6], [5.4, -6.2], [-9, .8]];
  const plumes = spots.flatMap(([x, z], i) => [0, 1].map((half) => {
    // From near the spot, the highest place: dust leaves a crest, not a valley.
    let at = { x, z };
    for (let step = -12; step <= 12; step++) if (duneHeight(x, z + step * .15) > duneHeight(at.x, at.z)) at = { x, z: z + step * .15 };
    const material = new T.MeshBasicMaterial({ map: veil, transparent: true, opacity: 0, depthWrite: false, fog: true });
    const mesh = new T.Mesh(new T.PlaneGeometry(4.6, 2.1), material);
    mesh.renderOrder = 10;
    scene.add(mesh);
    return { mesh, material, at, shift: (half * .5 + i * .37) % 1 };
  }));

  const count = phone ? 500 : 1400;
  const seeds = Float32Array.from({ length: count * 4 }, random);
  const positions = new Float32Array(count * 3);
  const geometry = new T.BufferGeometry();
  geometry.setAttribute('position', new T.BufferAttribute(positions, 3).setUsage(T.DynamicDrawUsage));
  const grain = canvasTexture(32, 32, (ctx) => {
    const round = ctx.createRadialGradient(16, 16, 0, 16, 16, 16);
    round.addColorStop(0, '#fff');
    round.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = round;
    ctx.fillRect(0, 0, 32, 32);
  });
  const material = new T.PointsMaterial({ map: grain, color: 0xc4d4ea, size: .035, transparent: true, opacity: .6, depthWrite: false });
  const dust = new T.Points(geometry, material);
  dust.frustumCulled = false;
  scene.add(dust);
  const scrapGeometry = new T.PlaneGeometry(.03, .13);
  const scrapMaterial = new T.MeshStandardMaterial({ color: 0xdfe6f0, side: T.DoubleSide, roughness: 1 });
  const scraps = new T.InstancedMesh(scrapGeometry, scrapMaterial, phone ? 24 : 60);
  scraps.frustumCulled = false;
  scene.add(scraps);
  const dummy = new T.Object3D();

  return {
    update(t: number) {
      for (const { mesh, material: look, at, shift } of plumes) {
        const age = (t / LIFE + shift) % 1;
        const wind = .75 + .25 * gust(at.x, at.z, t);
        mesh.position.set(at.x + 1.5 + age * 1.7, duneHeight(at.x, at.z) + .62 + age * .5, at.z);
        mesh.quaternion.copy(camera.quaternion);
        mesh.scale.setScalar(.65 + age * .7);
        look.opacity = Math.sin(Math.PI * age) ** 1.4 * .8 * wind;
      }
      for (let i = 0; i < count; i++) {
        const a = seeds[i * 4], b = seeds[i * 4 + 1], c = seeds[i * 4 + 2], d = seeds[i * 4 + 3];
        const x = ((a * 24 + t * (.65 + c * .72)) % 24) - 12;
        const z = (b - .5) * 16 + .3 * Math.sin(t + d * 6);
        const y = duneHeight(x, z) + .05 + c ** 3 * (.7 + .65 * gust(x, z, t) + swell(x, t));
        positions[i * 3] = x;
        positions[i * 3 + 1] = y;
        positions[i * 3 + 2] = z;
        if (i < scraps.count) {
          dummy.position.set(x, y + .12, z);
          dummy.rotation.set(t * (1 + d) + a * 7, b * 6 + t * .4, c * 6 + t);
          dummy.updateMatrix();
          scraps.setMatrixAt(i, dummy.matrix);
        }
      }
      geometry.attributes.position.needsUpdate = true;
      scraps.instanceMatrix.needsUpdate = true;
    },
    dispose() {
      plumes.forEach(({ mesh, material: look }) => { mesh.geometry.dispose(); look.dispose(); });
      veil.dispose();
      grain.dispose();
      geometry.dispose();
      material.dispose();
      scraps.dispose();
      scrapGeometry.dispose();
      scrapMaterial.dispose();
    },
  };
}

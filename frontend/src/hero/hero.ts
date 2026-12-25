import * as T from 'three';
import { rest } from '../ui/room';
import { Stage, initialCount, side } from './stage';
import { createPaper } from '../cube/block';
import { rng } from './paper';
import { createDunes, groundHeight } from './dunes';
import { kiln, type Kiln } from './kiln';
import { gust, swell } from './wind';
import { createClerk, type Mood } from '../clerk/clerk';

export type Quality = 'high' | 'phone';
export type { Mood };
export interface Hero {
  say(text: string): void;
  lock(): void;
  shred(): void;
  dispose(): void;
  quality: Quality;
  mood(value: Mood): void;
  voice(level: number): void;
  refuse(): void;
  call(on: boolean): void;
}

const night = '#0a1a30';
const clamp = T.MathUtils.clamp;

/** `shown` hears when there is something to see, and when a phone has taken the graphics away. `standing` is asked at the end: whether the
 *  chain is up already, as on a still picture that is there by then. It rests between its steps, so that a tap on the button is answered
 *  meanwhile, and draws nothing before the last one. */
export async function createHero(canvas: HTMLCanvasElement, shown: (on: boolean) => void = () => {}, standing = () => false): Promise<Hero> {
  await rest();
  const mobile = matchMedia('(pointer: coarse)').matches;
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  let quality: Quality = mobile ? 'phone' : 'high';
  const renderer = new T.WebGLRenderer({ canvas, antialias: !mobile, alpha: true, powerPreference: 'high-performance' });
  // A phone takes the graphics away from a page in the background. three.js sets itself up again when they're back.
  let built = false, lost = false;
  const onLost = () => { lost = true; if (built) { pause(); shown(false); } };
  const onRestored = () => { lost = false; if (built) { resize(); wake(); shown(true); } };
  canvas.addEventListener('webglcontextlost', onLost);
  canvas.addEventListener('webglcontextrestored', onRestored);
  await rest();
  renderer.setClearColor(night, 0);
  renderer.outputColorSpace = T.SRGBColorSpace;
  const scene = new T.Scene();
  scene.fog = new T.Fog(night, 16, 39);
  const stage = new Stage();
  const { camera } = stage;
  const rotation = new T.Quaternion();
  const angles = new T.Euler(0, 0, 0, 'YXZ');
  const ambient = new T.HemisphereLight('#e0eaff', '#607698', .64);
  scene.add(ambient);
  const key = new T.DirectionalLight('#edf4ff', 3.05);
  key.position.set(-12, 7, 4);
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFShadowMap;
  key.castShadow = true;
  key.target.position.set(2, 0, -4);
  key.position.add(key.target.position);
  Object.assign(key.shadow.camera, { left: -12, right: 12, top: 12, bottom: -12, near: .5, far: 40 });
  key.shadow.camera.updateProjectionMatrix();
  key.shadow.mapSize.setScalar(mobile ? 1024 : 1536);
  key.shadow.normalBias = .024;
  key.shadow.radius = 3;
  scene.add(key, key.target);
  const paper = createPaper();
  await rest();
  let serial = 0;
  const random = rng(86);
  type Block = { mesh: T.Mesh; phase: number; base: T.Vector3; tilt: T.Euler; lift: number; velocity: number; size: number; glow: Kiln; reveal: number };
  const blocks: Block[] = [];
  let retiring: Block | undefined;
  function removeBlock(block: Block) {
    scene.remove(block.mesh);
    paper.remove(block.mesh);
  }
  function addBlock() {
    if (retiring) removeBlock(retiring);
    retiring = blocks.length === 12 ? blocks.shift() : undefined;
    const index = blocks.length;
    const glow = kiln();
    const mesh = paper.mesh(serial++, glow);
    mesh.castShadow = true;
    mesh.scale.setScalar(side * (.97 + random() * .065));
    const tilt = new T.Euler(
      index === 0 ? .37 : -.48 - random() * .21,
      index === 0 ? -.74 : -.36 - random() * .22,
      index === 0 ? -.51 : -.22 - random() * .17, 'YXZ');
    const base = stage.slot(index);
    mesh.position.copy(base);
    scene.add(mesh);
    blocks.push({ mesh, phase: random() * Math.PI * 2, base, tilt, lift: 0, velocity: 0, size: mesh.scale.x, glow, reveal: 1 });
  }
  for (let i = 0; i < initialCount; i++) addBlock();

  await rest();
  const dunes = await createDunes(scene);
  await rest();
  const clerk = createClerk();
  scene.add(clerk.root);
  const chainLight = new T.PointLight('#00c4ff', 1.35, 8, 1.55);
  scene.add(chainLight);
  const cursor = new T.Vector3();
  const groundNdc = new T.Vector2();
  const raycaster = new T.Raycaster();
  const groundHit = new T.Vector3();
  const projectedHead = new T.Vector3();
  const projectedFeet = new T.Vector3();
  let phoneFallbackX = 4.2;

  function groundAlong(ndcX: number, ndcY: number) {
    raycaster.setFromCamera(groundNdc.set(ndcX, ndcY), camera);
    const { origin, direction } = raycaster.ray;
    for (let t = .4; t < 60; t += .12) {
      groundHit.copy(origin).addScaledVector(direction, t);
      if (groundHit.y <= groundHeight(groundHit.x, groundHit.z)) {
        groundHit.y = groundHeight(groundHit.x, groundHit.z);
        return groundHit;
      }
    }
    groundHit.set(phoneFallbackX, groundHeight(phoneFallbackX, .8), .8);
    return groundHit;
  }
  function placeClerk() {
    const phone = quality === 'phone' || stage.portrait > .45;
    phoneFallbackX = phone ? 2.8 : 5.2;
    // In a call on a phone the scene is a low strip, so he stands right at the front of it.
    const strip = stage.height < 420;
    const feet = strip ? groundAlong(.6, -.84) : groundAlong(phone ? .46 : .58, phone ? -.5 : -.72);
    clerk.root.position.set(feet.x, feet.y + .02, feet.z);
    clerk.root.scale.setScalar(.07);
    clerk.root.updateMatrixWorld(true);
    projectedHead.set(0, clerk.height, 0).applyMatrix4(clerk.root.matrixWorld).project(camera);
    projectedFeet.set(0, 0, 0).applyMatrix4(clerk.root.matrixWorld).project(camera);
    const px = Math.abs(projectedHead.y - projectedFeet.y) * .5 * stage.height;
    const want = stage.height * (strip ? .68 : phone ? .34 : .36);
    if (px > 1) clerk.root.scale.setScalar(.07 * want / px);
    chainLight.position.set(clerk.root.position.x - 1.8, clerk.root.position.y + 2.1, clerk.root.position.z + .6);
  }

  // Fold the middle of each strip so its two sides catch different light.
  const scrapGeometry = new T.PlaneGeometry(1, 1, 2, 1);
  const scrapVertices = scrapGeometry.attributes.position;
  for (let i = 0; i < scrapVertices.count; i++) {
    if (Math.abs(scrapVertices.getX(i)) < .01) scrapVertices.setZ(i, .28);
  }
  scrapGeometry.computeVertexNormals();
  const scrapMaterial = new T.MeshStandardMaterial({ side: T.DoubleSide, roughness: .92 });
  const airCount = 2200, speechCapacity = 600;
  const scraps = new T.InstancedMesh(scrapGeometry, scrapMaterial, airCount + 2 * speechCapacity);
  scraps.instanceMatrix.setUsage(T.DynamicDrawUsage);
  scraps.frustumCulled = false;
  scene.add(scraps);
  const dummy = new T.Object3D();
  const air = Array.from({ length: airCount }, () => [random(), random(), random(), random(), random(), random()]);

  const seamLights = Array.from({ length: 3 }, () => {
    const light = new T.PointLight('#00c4ff', 0, 4, 2);
    scene.add(light);
    return light;
  });
  const callLight = new T.PointLight('#00c4ff', 0, 24, 1.5);
  scene.add(callLight);
  const toward = new T.Vector3(), inverse = new T.Quaternion();
  let speech = 0, speechStart = 0, releaseStart = -100, releaseCount = 0, pulseStart = -100;
  let calling = false, reveal = 0, opening = true, callLevel = 0;
  const pendingLocks: number[] = [];
  let growth = 0, lockStart = -100, forming = 0, gatherAge = 1;
  const piece = new T.Vector3(), next = new T.Vector3();
  let time = 0, frame = 0, last = 0, visible = true, disposed = false, scroll = 0, scrollTarget = 0, lastScroll = window.scrollY;
  let slow = 0, eased = 0; // How many times the scene was made lighter, because frames came too slowly.
  const pointer = new T.Vector2(10, 10), projected = new T.Vector3(), end = new T.Vector3();

  function beginLock(count: number, age: number) {
    forming = count;
    gatherAge = age;
    addBlock();
    lockStart = motion.matches ? time - 10 : time;
    pulseStart = lockStart + .7;
  }
  function resize() {
    const width = Math.max(1, canvas.clientWidth), height = Math.max(1, canvas.clientHeight);
    dunes.quality(quality === 'phone');
    stage.resize(width, height);
    renderer.setPixelRatio(Math.min(devicePixelRatio, eased > 1 ? 1 : quality === 'phone' ? 1.5 : 1.75));
    renderer.setSize(width, height, false);
    placeClerk();
  }
  function setScrap(index: number, x: number, y: number, z: number, a: number, b: number, w: number, h: number) {
    dummy.position.set(x, y, z); dummy.rotation.set(a, b, a * .7); dummy.scale.set(w, h, w);
    dummy.updateMatrix(); scraps.setMatrixAt(index, dummy.matrix);
  }
  function draw(dt: number, transitionDt = dt) {
    const still = motion.matches;
    const t = still ? 0 : time;
    reveal = still ? (calling ? 0 : 1) : clamp(reveal + (calling ? -1 : 1) * transitionDt / (opening ? 1.6 : 1.4), 0, 1);
    if (reveal === 1 || calling) opening = false;
    callLevel = still ? Number(calling) : T.MathUtils.lerp(callLevel, Number(calling), 1 - Math.exp(-transitionDt * 3.5));
    if (!calling && reveal === 1 && pendingLocks.length && (still || time - lockStart >= .9)) {
      beginLock(pendingLocks.shift()!, 1);
    }
    ambient.intensity = .64 - .16 * callLevel;
    key.intensity = 3.05 - .8 * callLevel;
    chainLight.intensity = 1.35 * (1 - .5 * callLevel);
    const elapsed = still ? 10 : time - lockStart;
    const lockAge = clamp(elapsed / .7, 0, 1);
    const settle = T.MathUtils.smoothstep(lockAge, 0, 1);
    const target = Math.min(12, blocks.length + pendingLocks.length) + Number(speech > 0 || !!retiring) - initialCount;
    growth += (target - growth) * (still ? 1 : 1 - Math.exp(-dt * 5));
    stage.frame(growth);
    callLight.position.set(camera.position.x + .08 * 15 * stage.width / stage.focal, 3.8, camera.position.z - 15);
    callLight.intensity = 15 * callLevel;
    placeClerk();
    const cursorHit = pointer.x < 9 ? cursor.set(pointer.x, pointer.y, .5).unproject(camera) : null;
    clerk.update(dt, still, camera, pointer, blocks[Math.min(3, blocks.length - 1)].mesh.position, cursorHit);
    if (retiring) {
      retiring.mesh.position.copy(stage.slot(0, next));
      retiring.mesh.position.y -= 4 * settle;
      retiring.glow.power.value = 1.45 * (1 - settle);
      if (lockAge >= 1) { removeBlock(retiring); retiring = undefined; }
    }
    const newest = blocks[blocks.length - 1];
    const bounce = Math.max(0, elapsed - .7);
    scroll += (scrollTarget - scroll) * (1 - Math.exp(-dt / (scrollTarget > scroll ? .15 : .6)));
    scrollTarget *= Math.exp(-dt / .15);
    for (let i = 0; i < blocks.length; i++) {
      const block = blocks[i];
      const { base, mesh, tilt } = block;
      stage.slot(i, base);
      if (retiring) base.lerp(stage.slot(i + 1, next), 1 - settle);
      projected.copy(base).project(camera);
      const distance = (pointer.x - projected.x) ** 2 + (pointer.y - projected.y) ** 2;
      const proximity = mobile || still ? 0 : Math.exp(-distance * 25);
      const frequency = 2 * Math.PI * (1.2 + i / 12 * .7);
      block.velocity += (frequency ** 2 * (proximity * .65 - block.lift) - 1.1 * frequency * block.velocity) * dt;
      block.lift += block.velocity * dt;
      const amplitude = .35 + i / 11 * 1.45;
      const wind = gust(base.x, base.z, t);
      const breath = amplitude * (.35 * Math.sin(t * Math.PI * 2 / 5.5 + block.phase) + .65 * (wind - .5));
      const wave = amplitude * (swell(base.x, t) + scroll * .5);
      const height = still ? 0 : breath * .19 + wave * .23 + block.lift;
      const dx = still ? 0 : wave * .12 + breath * .07;
      mesh.position.set(base.x + dx, base.y + height, base.z);
      mesh.lookAt(camera.position);
      angles.set(tilt.x + height * .1, tilt.y + block.lift * .25, tilt.z - height * .13);
      mesh.quaternion.multiply(rotation.setFromEuler(angles));
      const spring = block === newest ? Math.sin(bounce * 19) * Math.exp(-bounce * 7) : 0;
      mesh.visible = block !== newest || lockAge > .56;
      mesh.scale.setScalar(block.size * (block === newest ? T.MathUtils.smoothstep(lockAge, .56, 1) + .11 * spring : 1));
      mesh.position.y += .28 * spring;
      const delay = i / Math.max(1, blocks.length - 1) * .53;
      const rise = clamp((reveal - delay) / .47, 0, 1);
      block.reveal = rise;
      const up = T.MathUtils.smoothstep(rise, 0, 1) + .12 * Math.sin(Math.PI * rise) * rise ** 3;
      const buried = groundHeight(mesh.position.x, mesh.position.z) - block.size * 1.05;
      mesh.position.y = T.MathUtils.lerp(buried, mesh.position.y, up);
      mesh.visible = mesh.visible && rise > 0;
      mesh.castShadow = mesh.visible;
    }
    for (let i = 0; i < blocks.length; i++) {
      const block = blocks[i];
      const { glow, mesh } = block;
      glow.plus.value.setScalar(0);
      glow.minus.value.setScalar(0);
      inverse.copy(mesh.quaternion).invert();
      for (let j = Math.max(0, i - 1); j <= Math.min(blocks.length - 1, i + 1); j++) {
        if (j === i) continue;
        const neighbor = blocks[j];
        toward.subVectors(neighbor.mesh.position, mesh.position).normalize().applyQuaternion(inverse);
        const strength = Math.min(block.reveal, neighbor.reveal) * (neighbor === newest ? settle : 1);
        for (let axis = 0; axis < 3; axis++) {
          const dot = toward.getComponent(axis);
          const face = dot > 0 ? glow.plus.value : glow.minus.value;
          face.setComponent(axis, Math.max(face.getComponent(axis), strength * T.MathUtils.smoothstep(Math.abs(dot), .42, .92)));
        }
      }
      const pulse = still || calling ? 0 : Math.exp(-((time - pulseStart - (blocks.length - 1 - i) * .075) ** 2) / .012);
      glow.power.value = (1.45 + pulse * .95) * (block === newest ? settle : 1);
    }
    for (let i = 0; i < seamLights.length; i++) {
      const light = seamLights[i];
      const index = Math.round(i * (blocks.length - 2) / (seamLights.length - 1));
      const a = blocks[index], b = blocks[index + 1];
      light.position.copy(a.mesh.position).lerp(b.mesh.position, .5);
      light.intensity = .9 * Math.min(a.reveal, b.reveal) * (b === newest ? settle : 1);
    }

    const airLimit = Math.floor((quality === 'phone' ? 700 : airCount) * (.24 + .76 * reveal));
    let n = 0;
    for (let i = 0; i < airLimit; i++) {
      const [a, b, c, d, e, f] = air[i];
      const source = blocks[Math.floor(a * blocks.length)];
      const block = source.mesh.position;
      const fromBlock = i % 4 !== 0 && source.reveal > .8;
      const puff = calling && source.reveal > .12 && source.reveal < .65 && i % 3 === 0;
      const age = (b + t * (.18 + c * .12)) % 1;
      const x = puff ? block.x + (c - .5) * 2.8 : fromBlock ? block.x + (c - .5) * 1.2 : (i % 2 ? -3.2 : 5.9) + (a - .5) * 3;
      const z = puff ? block.z + (d - .5) * 2 : fromBlock ? block.z + (d - .5) * 1.3 : (i % 2 ? -.1 : -1) + (d - .5) * 1.5;
      const wind = gust(x, z, t);
      const floor = groundHeight(x, z);
      const y = puff ? floor + .15 + age * .85 : fromBlock ? block.y - .5 - age * (1.5 + e * 2.8) : floor + age * .65 * wind;
      if (y < floor) continue;
      setScrap(n++, x + age * wind * 1.6, y, z + age * .8, t * (1 + e) + d * 9, c * 8 + t, fromBlock || puff ? .025 + f * .06 : .008 + f * .025, fromBlock || puff ? .018 + e * .035 : .005 + e * .012);
    }
    stage.slot(blocks.length, end);
    const speechLimit = quality === 'phone' ? 250 : speechCapacity;
    if (lockAge >= 1 || calling) forming = 0;
    // Fly each existing scrap onto one face of the oriented cube.
    for (let i = 0; i < Math.min(speechLimit, forming); i++) {
      const [a, b, c, d, e, f] = air[i];
      const u = T.MathUtils.smoothstep(lockAge, d * .22, .92 + e * .08);
      const spread = (1 - gatherAge) ** 2 * 3 + 2.35;
      piece.set(a - .5, b - .5, c - .5).setComponent(i % 3, i % 2 ? .5 : -.5);
      piece.multiplyScalar(newest.size).applyQuaternion(newest.mesh.quaternion);
      const centre = newest.mesh.position;
      const arc = Math.sin(u * Math.PI);
      const scale = (1 + arc * .7) * (1 - T.MathUtils.smoothstep(lockAge, .91, 1));
      setScrap(n++, centre.x + (1 - u) * ((a - .5) * spread - (1 - gatherAge)) + piece.x * u + arc * (e - .5),
        centre.y + (1 - u) * ((b - .5) * spread - (1 - gatherAge) * 2) + piece.y * u + arc * .55,
        centre.z + (1 - u) * (c - .5) * spread + piece.z * u, d * 8 + t + u * 4, e * 8 + t,
        (.11 + f * .17) * scale, (.08 + e * .12) * scale);
    }
    for (let i = 0; i < Math.min(speechLimit, (calling || reveal < 1 ? 0 : Math.max(speech, releaseCount))); i++) {
      const [a, b, c, d, e, f] = air[i];
      const gathering = i < speech;
      const age = gathering ? clamp((time - speechStart) / 1.5, 0, 1) : clamp((time - releaseStart) / 1.7, 0, 1);
      if (!gathering && age >= 1) continue;
      const spread = gathering ? (1 - age) ** 2 * 3 + 2.35 : 2.35 + age * 5;
      const wind = gust(end.x, end.z, t);
      setScrap(n++, end.x + (a - .5) * spread + (gathering ? -(1 - age) : age * wind * 4), end.y + (b - .5) * spread - (gathering ? (1 - age) * 2 : age * 3), end.z + (c - .5) * spread, d * 8 + t, e * 8 + t, .11 + f * .17, .08 + e * .12);
    }
    if (time - releaseStart > 1.7) releaseCount = 0;
    scraps.count = n;
    scraps.instanceMatrix.clearUpdateRanges();
    scraps.instanceMatrix.addUpdateRange(0, n * 16);
    scraps.instanceMatrix.needsUpdate = true;
    renderer.render(scene, camera);
  }
  function loop(now: number) {
    frame = 0;
    if (disposed || !visible || document.hidden) return;
    const transitionDt = last ? Math.min(.15, (now - last) / 1000) : 0;
    const dt = Math.min(.033, transitionDt);
    slow = last && now - last > 30 ? slow + 1 : Math.max(0, slow - 1);
    if (slow > 45 && eased < 2) { slow = 0; eased += quality === 'phone' ? 2 : 1; quality = 'phone'; resize(); }
    last = now; time += dt;
    draw(dt, transitionDt);
    if (!motion.matches || clerk.busy() || (!calling && pendingLocks.length > 0)) frame = requestAnimationFrame(loop);
  }
  function wake() {
    if (built && !frame && !disposed && !lost && visible && !document.hidden) { last = 0; frame = requestAnimationFrame(loop); }
  }
  function pause() { cancelAnimationFrame(frame); frame = 0; last = 0; }
  const resizeObserver = new ResizeObserver(() => {
    if (disposed || lost || (canvas.clientWidth === stage.width && canvas.clientHeight === stage.height)) return;
    resize();
    if (!built) return;
    draw(0); // A new size empties the canvas, and waiting for the next frame would show that.
    wake();
  });
  resizeObserver.observe(canvas);
  const intersection = new IntersectionObserver(entries => { visible = entries[0].isIntersecting; if (visible) wake(); else pause(); });
  intersection.observe(canvas);
  const visibility = () => { if (document.hidden) pause(); else wake(); };
  const onMotion = () => { pause(); wake(); };
  const onPointer = (event: PointerEvent) => {
    const rect = canvas.getBoundingClientRect();
    pointer.set((event.clientX - rect.left) / rect.width * 2 - 1, 1 - (event.clientY - rect.top) / rect.height * 2);
  };
  const leave = () => pointer.set(10, 10);
  const onScroll = () => { if (mobile) scrollTarget = clamp(Math.abs(window.scrollY - lastScroll) / 85, 0, 1); lastScroll = window.scrollY; };
  document.addEventListener('visibilitychange', visibility);
  motion.addEventListener('change', onMotion);
  canvas.addEventListener('pointermove', onPointer);
  canvas.addEventListener('pointerleave', leave);
  window.addEventListener('scroll', onScroll, { passive: true });
  resize();
  // Its pictures and its programs one after the other, and not all with the first frame.
  const pictures = new Set<T.Texture>();
  scene.traverse(({ material }: T.Object3D & { material?: T.Material | T.Material[] }) => {
    for (const one of [material ?? []].flat()) for (const value of Object.values(one)) if (value instanceof T.Texture) pictures.add(value);
  });
  for (const picture of pictures) {
    await rest();
    renderer.initTexture(picture);
  }
  await rest();
  // Without the graphics there's no end to it.
  if (!lost) await Promise.race([renderer.compileAsync(scene, camera), new Promise((done) => canvas.addEventListener('webglcontextlost', done, { once: true }))]);
  if (standing()) { reveal = 1; opening = false; }
  built = true;
  wake();
  shown(!lost);
  return {
    get quality() { return quality; },
    set quality(value) { quality = value; resize(); wake(); },
    say(text) {
      const words = text.trim().split(/\s+/).filter(Boolean).length;
      if (!words) return;
      speech = Math.min(speechCapacity, speech + words * 24); speechStart = motion.matches ? time - 2 : time; releaseCount = 0; wake();
    },
    lock() {
      if (!speech) return;
      if (calling || reveal < 1 || pendingLocks.length) pendingLocks.push(speech);
      else beginLock(speech, clamp((time - speechStart) / 1.5, 0, 1));
      speech = releaseCount = 0;
      clerk.confirm();
      wake();
    },
    shred() { releaseCount = motion.matches || calling || reveal < 1 ? 0 : speech; speech = 0; releaseStart = time; clerk.shred(); wake(); },
    call(on) {
      if (calling === on) return;
      calling = on;
      if (on) { releaseCount = forming = 0; pulseStart = -100; }
      wake();
    },
    mood(value) { clerk.mood(value); wake(); },
    voice(level) { clerk.voice(level); wake(); },
    refuse() { clerk.refuse(); wake(); },
    dispose() {
      if (disposed) return;
      disposed = true; pause(); resizeObserver.disconnect(); intersection.disconnect();
      canvas.removeEventListener('webglcontextlost', onLost); canvas.removeEventListener('webglcontextrestored', onRestored);
      document.removeEventListener('visibilitychange', visibility); motion.removeEventListener('change', onMotion);
      canvas.removeEventListener('pointermove', onPointer); canvas.removeEventListener('pointerleave', leave); window.removeEventListener('scroll', onScroll);
      for (const block of blocks) removeBlock(block);
      if (retiring) removeBlock(retiring);
      key.shadow.dispose();
      paper.dispose();
      clerk.dispose();
      dunes.dispose();
      scrapGeometry.dispose();
      scrapMaterial.dispose();
      scraps.dispose(); renderer.dispose();
    },
  };
}

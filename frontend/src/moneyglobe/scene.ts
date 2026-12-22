import * as T from "three";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import destinations from "./destinations.json";
import cellsUrl from "../regulation/models/holo_hexglobe.json?url";
import coastUrl from "../regulation/models/holo_sharp_globe.glb?url";
import { hexPlate } from "../regulation/lib/holoCells";
import { approach } from "../regulation/lib/pointerDent";
import outlinesUrl from "./countries.json?url";
import { NO_TRIP, type Trip } from "./drive";
import { BLUE, glow, HIGH, light, LOW } from "./light";
import { Country, direction, type Outline } from "./place";
import { Route, type RouteState } from "./route";

export type MoneyGlobe = { show: (trip: Trip) => void; stopped: () => void; dispose: () => void };

const FOV = 30;
const ROOM = 1.2; // The planet's radius is 1; the rest is for the arc and the light round it.
const CLIMB_MS = 1900;
const DRIFT = 0.00012; // Radians a millisecond.
const AMBER = new T.Color("#e0a15a");

type Cells = { radius: number; stride: number; count: number; data: number[] };

/** Where the money goes, during a call. Built on the models of the regulators' globe, which stays as it is in `regulation/`. */
export function createMoneyGlobe(host: HTMLElement): MoneyGlobe {
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  let sharpness = Math.min(window.devicePixelRatio, 2);
  renderer.setPixelRatio(sharpness);
  const canvas = renderer.domElement;
  canvas.setAttribute("aria-hidden", "true");
  host.appendChild(canvas);

  const scene = new T.Scene();
  const camera = new T.PerspectiveCamera(FOV, 1, 0.1, 40);
  const planet = new T.Group();
  scene.add(planet);
  const shared = light();
  const tint = shared.uColor.value;

  const halo = new T.Sprite(new T.SpriteMaterial({ map: haloPicture(), blending: T.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 }));
  halo.scale.setScalar(2 * ROOM * 1.24);
  halo.renderOrder = -3;
  scene.add(halo);
  const body = new T.Mesh(
    new T.SphereGeometry(1.01, 64, 48),
    new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      uniforms: { uSweep: shared.uSweep },
      vertexShader: "varying vec3 vW; varying float vF; void main() { vW = (modelMatrix * vec4(position, 1.0)).xyz; vF = dot(normalize(vW), normalize(cameraPosition - vW)); gl_Position = projectionMatrix * viewMatrix * vec4(vW, 1.0); }",
      fragmentShader: "uniform float uSweep; varying vec3 vW; varying float vF; void main() { if (vW.y > uSweep) discard; gl_FragColor = vec4(mix(vec3(0.016, 0.06, 0.13), vec3(0.008, 0.022, 0.05), clamp(vF, 0.0, 1.0)), 0.93); }",
    }),
  );
  body.renderOrder = -2;
  planet.add(body);
  planet.add(new T.Mesh(new T.SphereGeometry(1.012, 96, 64), glow("edge", shared, 1.25, 0, T.FrontSide)));
  const scan = new T.Mesh(
    new T.RingGeometry(0.975, 1, 128),
    new T.MeshBasicMaterial({ color: BLUE, transparent: true, opacity: 0.85, side: T.DoubleSide, blending: T.AdditiveBlending, depthWrite: false }),
  );
  scan.rotation.x = -Math.PI / 2;
  scan.visible = false;
  scene.add(scan);

  let disposed = false;
  let loaded = 0;
  const countries = new Map<string, Country>();

  const gltf = new GLTFLoader();
  gltf.setMeshoptDecoder(MeshoptDecoder);
  gltf.loadAsync(coastUrl).then(({ scene: model }) => {
    if (disposed) return;
    for (const part of model.children.flatMap((one) => (one instanceof T.Mesh ? [one] : one.children)).slice()) {
      if (!(part instanceof T.Mesh)) continue;
      const { name } = part;
      if (name.startsWith("sharp_isr")) part.removeFromParent();
      else if (name.startsWith("sharp_coast_")) part.material = glow("line", shared, 1.15);
      else if (name.startsWith("sharp_fill_")) part.material = glow("land", shared, 0.62);
      else if (name === "sharp_border") part.material = glow("faint", shared, 0.5);
      else if (name === "sharp_states") part.visible = false;
      else part.material = glow("line", shared, 0.24, 0.7);
    }
    planet.add(model);
    loaded += 1;
  }).catch(() => { loaded += 1; });

  fetch(cellsUrl).then((answer) => answer.json()).then((cells: Cells) => {
    if (!disposed) planet.add(dust(cells));
  }).catch(() => undefined);

  fetch(outlinesUrl).then((answer) => answer.json()).then((file: { countries: Record<string, Outline> }) => {
    if (disposed) return;
    for (const [iso, outline] of Object.entries(file.countries)) {
      const country = new Country(outline, shared, BLUE, iso === "USA" ? 0.62 : 1);
      countries.set(iso, country);
      planet.add(country.mesh);
    }
    show(trip);
  }).catch(() => undefined);

  /** The land as points of light: the small plates of the globe's own cells. */
  function dust({ data, stride, count, radius }: Cells) {
    const land: number[] = [];
    for (let i = 0; i < count; i++) if (data[i * stride + 7] >= 0) land.push(i * stride);
    const plate = hexPlate();
    const mesh = new T.InstancedMesh(plate, new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: T.AdditiveBlending,
      uniforms: shared,
      vertexShader: `
        attribute float aSeed; uniform float uSweep; uniform float uTime;
        varying float vGlow;
        void main() {
          vec3 c = (modelMatrix * instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
          float facing = dot(normalize(c), normalize(cameraPosition - c));
          float fresh = 1.0 - smoothstep(0.0, 0.16, uSweep - c.y);
          float up = step(c.y, uSweep) * step(0.02, facing);
          vGlow = smoothstep(0.0, 0.3, facing) * (0.5 + 0.5 * sin(uTime * (0.6 + 1.9 * aSeed) + aSeed * 61.0)) + 1.8 * fresh;
          float size = mix(0.26, 0.4, aSeed) + 0.6 * fresh;
          gl_Position = projectionMatrix * viewMatrix * modelMatrix * instanceMatrix * vec4(position * size * up, 1.0);
        }`,
      fragmentShader: `
        uniform vec3 uColor; uniform float uDim; varying float vGlow;
        void main() { float a = 0.85 * vGlow * uDim; gl_FragColor = vec4(mix(uColor, vec3(0.5, 0.85, 1.0), 0.25) * a, a); }`,
    }), land.length);
    const at = new T.Matrix4();
    const n = new T.Vector3(), up = new T.Vector3(), side = new T.Vector3(), size = new T.Vector3();
    const seeds = new Float32Array(land.length);
    land.forEach((o, i) => {
      n.set(data[o], data[o + 1], data[o + 2]).normalize();
      up.set(data[o + 3], data[o + 4], data[o + 5]).normalize();
      side.crossVectors(up, n);
      at.makeBasis(side, up, n).scale(size.setScalar(data[o + 6])).setPosition(n.multiplyScalar(radius));
      mesh.setMatrixAt(i, at);
      const h = Math.sin(i * 127.1 + 311.7) * 43758.5453;
      seeds[i] = h - Math.floor(h);
    });
    plate.setAttribute("aSeed", new T.InstancedBufferAttribute(seeds, 1));
    mesh.frustumCulled = false;
    mesh.renderOrder = 2;
    return mesh;
  }

  let trip = NO_TRIP;
  let route: Route | null = null;
  const leaving: Route[] = [];
  const home = direction(-99.1, 39.5);
  let turn = -0.35; // The Americas, with the Atlantic beside them.
  let lean = 0.3;
  let aim: { turn: number; lean: number } | null = null;

  /** Turns to the arc, seen a little from its side so that it stands off the ground, and up and left of the clerk.
   *  Where the way is too long to see both its ends, the far one counts. */
  function face({ middle, angle }: Route, there: T.Vector3) {
    const short = Math.max(0, 1 - angle / 1.9);
    const at = middle.clone().lerp(there, 0.9 * T.MathUtils.smoothstep(angle, 1.2, 1.9)).normalize();
    const want = Math.atan2(-at.x, at.z) - 0.42 - 0.2 * short;
    const turns = Math.round((turn - want) / (Math.PI * 2));
    const tall = Math.atan2(at.y, Math.hypot(at.x, at.z));
    aim = { turn: want + turns * Math.PI * 2, lean: T.MathUtils.clamp(tall - 0.24 - 0.08 * short, -1, 1) };
  }

  function show(next: Trip) {
    const before = trip;
    trip = next;
    const target = next.to ? destinations[next.to] : null;
    const code = target?.iso;
    countries.forEach((country, iso) => { country.want = code && (iso === code || iso === "USA") ? 1 : 0; });
    if (next.to !== before.to || next.count !== before.count || (next.to && !route && countries.size)) {
      if (route) { route.leave(); leaving.push(route); route = null; }
      if (target) {
        // Routes can still land before outlines load or when no polygon is bundled.
        const at = countries.get(target.iso)?.at ?? direction(target.lon, target.lat);
        route = new Route(home, at, shared, "quoted", still.matches);
        planet.add(route.group);
        face(route, at);
      } else if (!next.to) aim = null;
    }
    const state: RouteState = next.state === "sent" || next.state === "held" ? next.state : "quoted";
    route?.set(state, performance.now());
    wake();
  }

  let jolt = 0; // Set when the guard stops a sentence; the light turns amber for a moment.
  let climb = still.matches ? 1 : 0;
  let last = 0;
  let frame = 0;
  let seen = true;
  let slow = 0;

  function draw(now: number) {
    const ms = Math.min(60, Math.max(0, now - last));
    last = now;
    const steps = ms / (1000 / 60);
    shared.uTime.value = now / 1000;
    if (loaded && climb < 1) climb = Math.min(1, climb + ms / CLIMB_MS);
    const line = LOW + (HIGH - LOW) * T.MathUtils.smoothstep(climb, 0, 1);
    shared.uSweep.value = climb >= 1 ? HIGH + 1 : line;
    scan.visible = climb > 0 && climb < 1;
    if (scan.visible) {
      scan.position.y = line;
      scan.scale.setScalar(Math.max(0.001, Math.sqrt(Math.max(0, 1.04 - line * line))));
    }
    if (aim) {
      const k = approach(0.045, steps);
      turn += (aim.turn - turn) * k;
      lean += (aim.lean - lean) * k;
    } else if (!still.matches) turn += DRIFT * ms;
    planet.rotation.set(lean, turn, 0);
    planet.updateMatrixWorld();

    const k = approach(0.07, steps);
    const dim = trip.to && trip.state === "ready" ? 0.5 : 1; // Waiting for a yes: the panel is what matters.
    shared.uDim.value += ((jolt > 0.3 ? 0.55 : dim) - shared.uDim.value) * k;
    jolt = Math.max(0, jolt - ms / 2600);
    tint.copy(BLUE).lerp(AMBER, Math.min(1, jolt * 1.6));
    halo.material.opacity = 0.55 * T.MathUtils.smoothstep(climb, 0.2, 1) * shared.uDim.value;
    halo.material.color.copy(tint).lerp(WHITE, 0.15);
    countries.forEach((country) => country.step(k));
    if (route && !route.step(now, ms, k, camera.position)) route = null;
    for (let i = leaving.length - 1; i >= 0; i--) {
      if (leaving[i].step(now, ms, k * 2, camera.position)) continue;
      planet.remove(leaving[i].group);
      leaving[i].dispose();
      leaving.splice(i, 1);
    }
    renderer.render(scene, camera);
  }

  function loop(now: number) {
    frame = requestAnimationFrame(loop);
    slow = last && now - last > 34 ? slow + 1 : Math.max(0, slow - 1);
    if (slow > 50 && sharpness > 1) { slow = 0; sharpness = 1; size(); }
    draw(now);
  }
  function wake() {
    if (frame || disposed || !seen || document.hidden) return;
    last = performance.now();
    frame = requestAnimationFrame(loop);
  }
  function pause() { cancelAnimationFrame(frame); frame = 0; }

  function size() {
    const { clientWidth: w, clientHeight: h } = host;
    if (!w || !h) return;
    renderer.setPixelRatio(sharpness);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const half = (FOV / 2) * T.MathUtils.DEG2RAD;
    const tight = Math.min(half, Math.atan(Math.tan(half) * camera.aspect));
    camera.position.z = ROOM / Math.sin(tight);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld();
    draw(performance.now());
  }

  const sizes = new ResizeObserver(size);
  sizes.observe(host);
  const views = new IntersectionObserver(([entry]) => { seen = entry.isIntersecting; if (seen) wake(); else pause(); });
  views.observe(host);
  const tab = () => { if (document.hidden) pause(); else wake(); };
  document.addEventListener("visibilitychange", tab);
  const lost = (event: Event) => { event.preventDefault(); pause(); canvas.style.visibility = "hidden"; };
  const back = () => { canvas.style.visibility = ""; size(); wake(); };
  canvas.addEventListener("webglcontextlost", lost);
  canvas.addEventListener("webglcontextrestored", back);
  size();
  wake();

  return {
    show,
    stopped() { jolt = 1; wake(); },
    dispose() {
      disposed = true;
      pause();
      sizes.disconnect();
      views.disconnect();
      document.removeEventListener("visibilitychange", tab);
      canvas.removeEventListener("webglcontextlost", lost);
      canvas.removeEventListener("webglcontextrestored", back);
      [route, ...leaving].forEach((one) => one?.dispose());
      countries.forEach((country) => country.dispose());
      scene.traverse((one) => {
        if (one instanceof T.Mesh) { one.geometry.dispose(); (one.material as T.Material).dispose(); }
      });
      halo.material.map?.dispose();
      halo.material.dispose();
      renderer.dispose();
      canvas.remove();
    },
  };
}

const WHITE = new T.Color("#ffffff");

/** The soft light round the planet. */
function haloPicture() {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 256;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    const round = ctx.createRadialGradient(128, 128, 0, 128, 128, 128);
    round.addColorStop(0.6, "rgba(255,255,255,0)");
    round.addColorStop(0.672, "rgba(255,255,255,.42)");
    round.addColorStop(0.74, "rgba(255,255,255,.13)");
    round.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = round;
    ctx.fillRect(0, 0, 256, 256);
  }
  return new T.CanvasTexture(canvas);
}

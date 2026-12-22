import * as THREE from "three";

/**
 * A hand through a projection, as interference - the landing hologram's
 * pointer effect (JourneyHologram, which keeps its own copy), for any canvas
 * that draws a hologram: around the pointer the picture tears along its scan
 * rows, bands of it jumping sideways with the colour splitting at their
 * edges, strokes breaking into scan lines and fizzing; moving through it
 * leaves a trail that settles behind the pointer, and at rest it dies down to
 * a shiver. Every shadow tried before it was turned down; this one stayed.
 *
 * It works on the finished frame: `apply()` copies the patch round the
 * pointer and its trail back out of the canvas and draws it over itself torn,
 * so it costs nothing while no pointer is there. Whatever must not tear (a
 * projector) is drawn after `apply()`.
 *
 * All pixel figures are in the drawing buffer's pixels, origin bottom left.
 */

const TRAIL = 8;
/** Seconds for the path behind the pointer to settle. */
const TRAIL_LIFE = 0.7;
/** CSS px of travel between the trail's points. */
const TRAIL_STEP = 14;
/** The light's disturbance round a pointer resting in it. */
const SHIVER = 0.2;

const TEAR_VERT = `
  uniform vec2 uOrigin; uniform vec2 uSize; uniform vec2 uBuf;
  varying vec2 vUv;
  void main() {
    vUv = position.xy + 0.5;
    gl_Position = vec4((uOrigin + vUv * uSize) / uBuf * 2.0 - 1.0, 0.0, 1.0);
  }`;
/* As JourneyHologram's TEAR_FRAG, line for line: see the comments there. */
const TEAR_FRAG = `
  #define TRAIL ${TRAIL}
  uniform sampler2D tGrab; uniform vec2 uOrigin; uniform vec2 uSize;
  uniform vec3 uLive; uniform vec3 uTrail[TRAIL];
  uniform float uR; uniform float uTime; uniform float uDpr; uniform vec3 uColor;
  varying vec2 vUv;
  float h(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
  vec4 at(vec2 px) { return texture2D(tGrab, clamp((px - uOrigin) / uSize, 0.0, 1.0)); }
  float stir(vec2 px, vec3 p) {
    return p.z * (1.0 - smoothstep(0.2, 1.0, length((px - p.xy) / (uR * vec2(1.5, 1.0)))));
  }
  void main() {
    vec2 px = uOrigin + vUv * uSize;
    float k = stir(px, uLive);
    for (int i = 0; i < TRAIL; i++) k = max(k, stir(px, uTrail[i]));
    k = min(k, 1.0);
    if (k < 0.004) {
      gl_FragColor = at(px);
      return;
    }
    float tick = mod(floor(uTime * 20.0), 997.0);
    float band = floor(px.y / (11.0 * uDpr));
    float wide = floor(px.y / (29.0 * uDpr));
    float row = floor(px.y / (3.0 * uDpr));
    float torn = step(0.5, h(band * 1.93 + tick * 0.71));
    float off = (h(band + tick * 13.1) - 0.5) * 1.7 * torn
      + (h(wide * 5.1 + floor(tick / 3.0)) - 0.5) * 0.8
      + (h(row * 3.7 + tick) - 0.5) * 0.25;
    off *= k * uR * 0.3;
    float split = k * 2.0 * uDpr;
    vec4 g = at(px - vec2(off, 0.0));
    vec4 r = at(px - vec2(off + split, 0.0));
    vec4 b = at(px - vec2(off - split, 0.0));
    vec4 c = vec4(r.r, g.g, b.b, max(g.a, max(r.a, b.a)));
    c *= 1.0 + 0.35 * torn * k;
    c *= mix(1.0, 0.72 + 0.5 * h(row * 7.3 + tick * 3.1), k);
    vec2 dev = floor(px / uDpr);
    c *= mod(dev.y, 3.0) < 1.0 ? 1.0 - 0.8 * k : 1.0;
    float s = step(1.0 - 0.3 * k, h(dev.x * 17.31 + dev.y * 131.7 + tick * 7.73)) * 0.6 * k * smoothstep(0.02, 0.2, c.a);
    gl_FragColor = vec4(uColor * s + c.rgb * (1.0 - s), s + c.a * (1.0 - s));
  }`;

export type HoloTear = ReturnType<typeof holoTear>;

/** The interference pass for `renderer`'s canvas, in `color` (its static). */
export function holoTear(renderer: THREE.WebGLRenderer, color: THREE.Color) {
  const u = {
    tGrab: { value: null as THREE.Texture | null },
    uOrigin: { value: new THREE.Vector2() },
    uSize: { value: new THREE.Vector2(1, 1) },
    uBuf: { value: new THREE.Vector2(1, 1) },
    uLive: { value: new THREE.Vector3() },
    uTrail: { value: Array.from({ length: TRAIL }, () => new THREE.Vector3()) },
    uR: { value: 60 },
    uTime: { value: 0 },
    uDpr: { value: 1 },
    uColor: { value: color },
  };
  const scene = new THREE.Scene();
  const cam = new THREE.Camera(); // unused: TEAR_VERT places the patch itself
  const mat = new THREE.ShaderMaterial({
    uniforms: u,
    vertexShader: TEAR_VERT,
    fragmentShader: TEAR_FRAG,
    blending: THREE.NoBlending,
    depthTest: false,
    depthWrite: false,
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), mat);
  quad.frustumCulled = false;
  scene.add(quad);
  let grab: THREE.FramebufferTexture | null = null;
  let grabW = 0;
  let grabH = 0;
  const grabAt = new THREE.Vector2();
  const buf = new THREE.Vector2();
  const trail = Array.from({ length: TRAIL }, () => ({ x: 0, y: 0, at: -1e9, s: 0 }));
  let head = 0;
  const hand = { lastX: 0, lastY: 0, dropX: -1e5, dropY: -1e5, energy: 0, live: 0 };
  let on = false;

  return {
    /** One frame. `x, y`: the pointer in CSS px from the canvas's top left;
     *  `over`: whether it is in the light; `cssH`: the canvas's CSS height;
     *  `reach`: how far the disturbance reaches, CSS px. Returns whether
     *  there is anything to tear this frame. */
    update(x: number, y: number, over: boolean, now: number, dt: number, cssH: number, reach: number) {
      const dpr = renderer.getPixelRatio();
      const speed = Math.hypot(x - hand.lastX, y - hand.lastY) / Math.max(dt, 1e-3); // CSS px a second
      hand.lastX = x;
      hand.lastY = y;
      hand.energy = Math.max(hand.energy * Math.pow(0.05, dt), over ? Math.min(1, speed / 1500) : 0);
      if (over && Math.hypot(x - hand.dropX, y - hand.dropY) >= TRAIL_STEP) {
        trail[head] = { x, y, at: now, s: 0.35 + 0.65 * hand.energy };
        head = (head + 1) % TRAIL;
        hand.dropX = x;
        hand.dropY = y;
      }
      const liveTo = over ? SHIVER + 0.6 * hand.energy : 0;
      hand.live += (liveTo - hand.live) * (liveTo > hand.live ? 0.4 : 0.15);
      u.uLive.value.set(x * dpr, (cssH - y) * dpr, hand.live);
      on = hand.live > 0.004;
      trail.forEach((p, i) => {
        const age = (now - p.at) / 1000 / TRAIL_LIFE;
        const s = age < 1 ? p.s * (1 - age) * (1 - age) : 0;
        u.uTrail.value[i].set(p.x * dpr, (cssH - p.y) * dpr, s);
        if (s > 0.004) on = true;
      });
      u.uR.value = reach * dpr;
      u.uDpr.value = dpr;
      u.uTime.value = now / 1000;
      return on;
    },
    /** Tear what has been drawn so far, round the pointer and its trail. */
    apply() {
      if (!on) return;
      const R = u.uR.value;
      const mx = 1.8 * R + 4 * u.uDpr.value;
      const my = R + 2;
      let x0 = Infinity;
      let y0 = Infinity;
      let x1 = -Infinity;
      let y1 = -Infinity;
      const add = (p: THREE.Vector3) => {
        if (p.z <= 0.004) return;
        x0 = Math.min(x0, p.x - mx);
        x1 = Math.max(x1, p.x + mx);
        y0 = Math.min(y0, p.y - my);
        y1 = Math.max(y1, p.y + my);
      };
      add(u.uLive.value);
      u.uTrail.value.forEach(add);
      if (x0 > x1) return;
      renderer.getDrawingBufferSize(buf);
      const needW = Math.min(buf.x, Math.ceil((x1 - x0) / 64) * 64);
      const needH = Math.min(buf.y, Math.ceil((y1 - y0) / 64) * 64);
      if (!grab || grabW < needW || grabH < needH || grabW > buf.x || grabH > buf.y) {
        grab?.dispose();
        grabW = Math.min(buf.x, Math.max(needW, grabW));
        grabH = Math.min(buf.y, Math.max(needH, grabH));
        grab = new THREE.FramebufferTexture(grabW, grabH);
        u.tGrab.value = grab;
      }
      const ox = THREE.MathUtils.clamp(Math.round((x0 + x1 - grabW) / 2), 0, buf.x - grabW);
      const oy = THREE.MathUtils.clamp(Math.round((y0 + y1 - grabH) / 2), 0, buf.y - grabH);
      grabAt.set(ox, oy);
      renderer.copyFramebufferToTexture(grab, grabAt);
      u.uOrigin.value.copy(grabAt);
      u.uSize.value.set(grabW, grabH);
      u.uBuf.value.copy(buf);
      const auto = renderer.autoClear;
      renderer.autoClear = false;
      renderer.render(scene, cam);
      renderer.autoClear = auto;
    },
    dispose() {
      quad.geometry.dispose();
      mat.dispose();
      grab?.dispose();
    },
  };
}

import * as T from "three";
import { HIDDEN, type Light } from "./light";

const TUBE = 120;
const SIDES = 6;
const SEND_MS = 1900;

export type RouteState = "quoted" | "sent" | "held";
const COLORS: Record<RouteState, T.Color> = {
  quoted: new T.Color("#4fd8ff"),
  sent: new T.Color("#8ff0ff"),
  held: new T.Color("#e0a15a"),
};
const DONE = new T.Color("#4ade80");

/** Whether the planet leaves this point in sight. */
function inView(p: T.Vector3, eye: T.Vector3) {
  const d = p.clone().sub(eye);
  const far = d.length();
  const b = eye.dot(d.divideScalar(far));
  const disc = b * b - eye.lengthSq() + 1;
  return disc <= 0 || -b - Math.sqrt(disc) >= far;
}

/** The way the money goes: a thin arc. Once it is sent, one bead of light runs along it, and it turns green. */
export class Route {
  readonly group = new T.Group();
  readonly middle = new T.Vector3();
  readonly angle: number;
  private tube: T.Mesh<T.TubeGeometry, T.ShaderMaterial>;
  private bead: T.Sprite;
  private halo: T.Texture;
  private marks: { mesh: T.Mesh<T.PlaneGeometry, T.ShaderMaterial>; born: number }[] = [];
  private curve: T.CatmullRomCurve3;
  private drawn = 0;
  private sentAt = -1;
  private arrived = false;
  private hit = 0;
  private gone = false;
  private shown = 1;
  private color = new T.Color();

  constructor(from: T.Vector3, to: T.Vector3, shared: Light, private state: RouteState, private still: boolean) {
    const angle = from.angleTo(to);
    this.angle = angle;
    const lift = 0.15 + 0.1 * Math.min(1, angle / 2.2) - 0.16 * T.MathUtils.smoothstep(angle, 1.7, 2); // The longest go over the pole, and would leave the picture.
    const points: T.Vector3[] = [];
    for (let i = 0; i <= 48; i++) {
      const t = i / 48;
      const s = Math.sin(angle);
      const p = from.clone().multiplyScalar(Math.sin((1 - t) * angle) / s).addScaledVector(to, Math.sin(t * angle) / s);
      points.push(p.normalize().multiplyScalar(1.03 + lift * Math.sin(Math.PI * t)));
    }
    this.middle.copy(points[24]).normalize();
    this.curve = new T.CatmullRomCurve3(points);
    this.color.copy(COLORS[state]);
    this.tube = new T.Mesh(
      new T.TubeGeometry(this.curve, TUBE, 0.0052, SIDES, false),
      new T.ShaderMaterial({
        transparent: true,
        depthWrite: false,
        blending: T.AdditiveBlending,
        uniforms: { ...shared, uColor: { value: this.color }, uDrawn: { value: 0 }, uBead: { value: -1 }, uShown: { value: 1 } },
        vertexShader: `
          varying float vAlong; varying vec3 vWorld;
          void main() {
            vAlong = uv.x;
            vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
            gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
          }`,
        fragmentShader: `
          uniform vec3 uColor; uniform float uDrawn; uniform float uBead; uniform float uShown; uniform float uDim;
          varying float vAlong; varying vec3 vWorld;
          ${HIDDEN}
          void main() {
            if (vAlong > uDrawn) discard;
            float tip = exp(-(uDrawn - vAlong) / 0.04) * (1.0 - step(0.999, uDrawn));
            float behind = uBead - vAlong;
            float trail = uBead < 0.0 || behind < 0.0 ? 0.0 : exp(-behind / 0.075);
            float a = (0.62 * mix(0.75, 1.0, uDim) + 1.4 * tip + 1.5 * trail) * uShown * seen(vWorld);
            if (a < 0.002) discard;
            gl_FragColor = vec4(mix(uColor, vec3(1.0), clamp(0.2 + trail, 0.0, 0.85)) * a, a);
          }`,
      }),
    );
    this.tube.renderOrder = 5;
    this.tube.frustumCulled = false;

    const dot = document.createElement("canvas");
    dot.width = dot.height = 64;
    const ctx = dot.getContext("2d");
    if (ctx) {
      const round = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
      round.addColorStop(0, "#ffffff");
      round.addColorStop(0.16, "#e6fbff");
      round.addColorStop(0.34, "rgba(79,216,255,.55)");
      round.addColorStop(1, "rgba(0,140,255,0)");
      ctx.fillStyle = round;
      ctx.fillRect(0, 0, 64, 64);
    }
    this.halo = new T.CanvasTexture(dot);
    this.bead = new T.Sprite(new T.SpriteMaterial({ map: this.halo, blending: T.AdditiveBlending, depthWrite: false, depthTest: false, transparent: true }));
    this.bead.scale.setScalar(0.12);
    this.bead.renderOrder = 6;
    this.bead.visible = false;
    this.group.add(this.tube, this.bead);
    for (const at of [from, to]) {
      const mesh = new T.Mesh(
        new T.PlaneGeometry(0.2, 0.2),
        new T.ShaderMaterial({
          transparent: true,
          depthWrite: false,
          side: T.DoubleSide,
          blending: T.AdditiveBlending,
          uniforms: { ...shared, uColor: { value: this.color.clone() }, uIn: { value: 0 }, uHit: { value: 0 }, uShown: { value: 1 } },
          vertexShader: `
            varying vec2 vP; varying vec3 vWorld;
            void main() {
              vP = position.xy * 10.0;
              vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
              gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
            }`,
          fragmentShader: `
            uniform vec3 uColor; uniform float uTime; uniform float uIn; uniform float uHit; uniform float uShown;
            varying vec2 vP; varying vec3 vWorld;
            ${HIDDEN}
            float ring(float r, float at, float w) { float d = (r - at) / w; return exp(-d * d); }
            void main() {
              float r = length(vP);
              float out1 = fract(uTime * 0.42);
              float a = 1.5 * (1.0 - smoothstep(0.08, 0.17, r)) + 0.85 * ring(r, 0.34, 0.045);
              a += 0.7 * ring(r, 0.34 + 0.6 * out1, 0.05) * (1.0 - out1);
              a += 1.6 * ring(r, 0.2 + 0.75 * (1.0 - uHit), 0.09) * uHit;
              a *= uIn * uShown * (1.0 - smoothstep(0.85, 1.0, r)) * seen(vWorld * 1.01);
              if (a < 0.002) discard;
              gl_FragColor = vec4(uColor * a, a);
            }`,
        }),
      );
      mesh.position.copy(at).multiplyScalar(1.032);
      mesh.quaternion.setFromUnitVectors(new T.Vector3(0, 0, 1), at);
      mesh.renderOrder = 5;
      this.marks.push({ mesh, born: at === from ? 0 : 0.92 });
      this.group.add(mesh);
    }
  }

  set(state: RouteState, now: number) {
    if (state === this.state && (state !== "sent" || this.sentAt >= 0)) return;
    this.state = state;
    if (state === "sent") this.sentAt = now;
  }

  leave() {
    this.gone = true;
  }

  /** Returns false once it has faded away. */
  step(now: number, ms: number, k: number, eye: T.Vector3) {
    this.drawn = this.still ? 1 : Math.min(1, this.drawn + ms / 1100);
    const drawn = 1 - (1 - this.drawn) ** 3;
    this.shown += ((this.gone ? 0 : 1) - this.shown) * k;
    if (this.gone && this.shown < 0.02) return false;
    const done = this.state === "sent" && (this.arrived || this.still);
    this.color.lerp(done ? DONE : COLORS[this.state], k);
    const u = this.tube.material.uniforms;
    u.uDrawn.value = drawn;
    u.uShown.value = this.shown;

    let run = -1;
    if (this.state === "sent" && this.sentAt >= 0 && !this.still) {
      const t = (now - this.sentAt) / SEND_MS; // Once only: the money is sent once.
      if (t < 1.4) run = T.MathUtils.smootherstep(Math.min(1, t), 0, 1) + Math.max(0, t - 1);
      if (t >= 1 && !this.arrived) {
        this.arrived = true;
        this.hit = 1;
      }
    }
    u.uBead.value = run;
    this.bead.visible = run >= 0 && run <= 1 && !this.gone;
    if (this.bead.visible) {
      this.curve.getPointAt(run, this.bead.position);
      this.bead.visible = inView(this.group.localToWorld(this.bead.position.clone()), eye);
    }
    this.hit *= 1 - k * 0.5;
    this.marks.forEach(({ mesh, born }, i) => {
      const m = mesh.material.uniforms;
      m.uIn.value = T.MathUtils.smoothstep(drawn, born, Math.min(1, born + 0.08));
      m.uShown.value = this.shown;
      m.uHit.value = i ? this.hit : 0;
      (m.uColor.value as T.Color).lerp(done ? DONE : COLORS[this.state], k);
    });
    return true;
  }

  dispose() {
    this.halo.dispose();
    this.bead.material.dispose();
    this.tube.geometry.dispose();
    this.tube.material.dispose();
    this.marks.forEach(({ mesh }) => { mesh.geometry.dispose(); mesh.material.dispose(); });
  }
}

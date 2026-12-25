import * as T from "three";
import { numbers } from "../numbers";
import type { Light } from "./light";

/** As tools/countries.py writes it. */
export type Outline = { at: [number, number]; unit: number; from: [number, number]; polys: string[][] };

const RAD = Math.PI / 180;

/** A place on the globe, as the globe's models have it: north is up, and the view from +z is longitude -90. */
export function direction(lon: number, lat: number, out = new T.Vector3()) {
  const around = Math.cos(lat * RAD);
  return out.set(around * Math.cos(lon * RAD), Math.sin(lat * RAD), -around * Math.sin(lon * RAD));
}

/** The outline's rings, each a flat list of longitudes and latitudes. */
function ringsOf({ unit, from: [x, y], polys }: Outline) {
  return polys.map((rings) => rings.map((ring) => {
    const steps = numbers(ring);
    for (let i = 0; i < steps.length; i += 2) {
      steps[i] = ((x += steps[i]) * unit) / 1000;
      steps[i + 1] = ((y += steps[i + 1]) * unit) / 1000;
    }
    return steps;
  }));
}

/** One country, lit. Its shape is drawn once into a picture that the sphere's shader reads. */
export class Country {
  readonly mesh: T.Mesh<T.SphereGeometry, T.ShaderMaterial>;
  readonly at: T.Vector3;
  private texture: T.CanvasTexture;
  shown = 0;
  want = 0;

  constructor(outline: Outline, shared: Light, color: T.Color, strength: number) {
    const [lon, lat] = outline.at;
    this.at = direction(lon, lat);
    const polys = ringsOf(outline);
    let west = Infinity, east = -Infinity, south = Infinity, north = -Infinity;
    for (const [outer] of polys) {
      for (let i = 0; i < outer.length; i += 2) {
        west = Math.min(west, outer[i]); east = Math.max(east, outer[i]);
        south = Math.min(south, outer[i + 1]); north = Math.max(north, outer[i + 1]);
      }
    }
    const room = Math.max(east - west, north - south) * 0.06;
    west -= room; east += room; south -= room; north += room;
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = 1024;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      ctx.fillStyle = "#f00";
      ctx.strokeStyle = "#0f0";
      ctx.lineJoin = "round";
      ctx.lineWidth = 5;
      ctx.globalCompositeOperation = "lighter";
      for (const rings of polys) {
        ctx.beginPath();
        for (const ring of rings) {
          for (let i = 0; i < ring.length; i += 2) {
            const x = ((ring[i] - west) / (east - west)) * 1024;
            const y = ((north - ring[i + 1]) / (north - south)) * 1024;
            if (i) ctx.lineTo(x, y); else ctx.moveTo(x, y);
          }
          ctx.closePath();
        }
        ctx.fill("evenodd");
        ctx.stroke();
      }
    }
    this.texture = new T.CanvasTexture(canvas);
    this.texture.anisotropy = 4;
    const material = new T.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      blending: T.AdditiveBlending,
      uniforms: {
        ...shared,
        uColor: { value: color.clone() },
        uMap: { value: this.texture },
        uMiddle: { value: new T.Vector2((west + east) / 2, (south + north) / 2) },
        uSpan: { value: new T.Vector2(east - west, north - south) },
        uShown: { value: 0 },
        uStrength: { value: strength },
      },
      vertexShader: `
        varying vec3 vWorld; varying vec3 vLocal;
        void main() {
          vLocal = position;
          vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
          gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
        }`,
      fragmentShader: `
        uniform vec3 uColor; uniform sampler2D uMap; uniform vec2 uMiddle; uniform vec2 uSpan;
        uniform float uShown; uniform float uStrength; uniform float uTime; uniform float uDim; uniform float uSweep;
        varying vec3 vWorld; varying vec3 vLocal;
        void main() {
          if (vWorld.y > uSweep) discard;
          vec3 n = normalize(vLocal);
          float lon = degrees(atan(-n.z, n.x));
          float lat = degrees(asin(clamp(n.y, -1.0, 1.0)));
          vec2 uv = vec2(mod(lon - uMiddle.x + 540.0, 360.0) - 180.0, lat - uMiddle.y) / uSpan + 0.5;
          if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) discard;
          vec2 shape = textureGrad(uMap, uv, dFdx(uv), dFdy(uv)).rg;
          float wave = smoothstep(0.0, 0.25, uShown * 1.25 - length(uv - 0.5) * 1.2);
          float a = shape.r * 0.34 * (0.84 + 0.16 * sin(vWorld.y * 240.0 - uTime * 4.0)) + shape.g * 1.1;
          a *= uStrength * wave * mix(0.6, 1.0, uDim);
          if (a < 0.002) discard;
          gl_FragColor = vec4(uColor * a, a);
        }`,
    });
    this.mesh = new T.Mesh(new T.SphereGeometry(1.028, 96, 64), material);
    this.mesh.visible = false;
    this.mesh.renderOrder = 3;
  }

  step(k: number) {
    this.shown += (this.want - this.shown) * k;
    if (Math.abs(this.want - this.shown) < 0.002) this.shown = this.want;
    this.mesh.material.uniforms.uShown.value = this.shown;
    this.mesh.visible = this.shown > 0;
  }

  dispose() {
    this.texture.dispose();
    this.mesh.geometry.dispose();
    this.mesh.material.dispose();
  }
}

import * as T from "three";

export const BLUE = new T.Color("#00c4ff");
export const LOW = -1.14;
export const HIGH = 1.14;

/** What every part of the globe is lit by. The scan line climbs as `uSweep`. */
export const light = () => ({
  uColor: { value: BLUE.clone() },
  uTime: { value: 0 },
  uSweep: { value: LOW },
  uDim: { value: 1 },
});
export type Light = ReturnType<typeof light>;

const VERTEX = `
  varying vec3 vWorld; varying vec3 vLocal; varying float vFacing;
  void main() {
    vLocal = position;
    vWorld = (modelMatrix * vec4(position, 1.0)).xyz;
    vFacing = dot(normalize(vWorld), normalize(cameraPosition - vWorld));
    gl_Position = projectionMatrix * viewMatrix * vec4(vWorld, 1.0);
  }`;

const BODY = {
  line: "a *= 0.9 + 0.22 * sin(uTime * 1.6 + 1.1);",
  faint: "a *= mix(0.2, 1.0, 0.5 + 0.5 * sin(uTime * 1.6 + 1.1));",
  land: "a *= (0.4 + 1.1 * pow(1.0 - clamp(vFacing, 0.0, 1.0), 1.7)) * (0.86 + 0.14 * sin(vWorld.y * 240.0 - uTime * 4.0));",
  edge: "a = uStrength * (0.02 + pow(1.0 - clamp(vFacing, 0.0, 1.0), 2.6));",
};

/** Light only: it adds to what is behind it and hides nothing. `back` is how much shows on the far side. */
export function glow(kind: keyof typeof BODY, shared: Light, strength: number, back = 0, side: T.Side = T.DoubleSide) {
  return new T.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    side,
    blending: T.AdditiveBlending,
    uniforms: { ...shared, uStrength: { value: strength }, uBack: { value: back } },
    vertexShader: VERTEX,
    fragmentShader: `
      uniform vec3 uColor; uniform float uTime; uniform float uSweep; uniform float uDim;
      uniform float uStrength; uniform float uBack;
      varying vec3 vWorld; varying vec3 vLocal; varying float vFacing;
      void main() {
        if (vWorld.y > uSweep) discard;
        float front = smoothstep(-0.02, 0.22, vFacing);
        if (front <= 0.0 && uBack <= 0.0) discard;
        float a = uStrength * mix(uBack, 1.0, front);
        ${BODY[kind]}
        a *= 1.0 + 2.2 * (1.0 - smoothstep(0.0, 0.07, uSweep - vWorld.y));
        a *= uDim;
        gl_FragColor = vec4(uColor * a, a);
      }`,
  });
}

/** Whether the planet stands between the eye and this point, in GLSL. */
export const HIDDEN = `
  float seen(vec3 p) {
    vec3 d = p - cameraPosition;
    float far = length(d);
    d /= far;
    float b = dot(cameraPosition, d);
    float disc = b * b - dot(cameraPosition, cameraPosition) + 1.0;
    return disc > 0.0 && -b - sqrt(disc) < far - 0.004 ? 0.0 : 1.0;
  }`;

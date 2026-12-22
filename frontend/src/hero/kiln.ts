import * as T from "three";

/**
 * The glow on the faces where blocks touch. It is the kiln from an earlier 3D project: a block is lit by itself, hottest on
 * one plane and fading a little way up its sides, so no light has to be placed in the gap. There it is each block's
 * bottom. Here it is every face that looks at another block, and never an outer one.
 *
 * The block is a cube from -0.5 to 0.5 in its own frame. `plus` holds how strongly its +x, +y and +z faces glow (0 to 1),
 * `minus` the opposite three.
 */
export type Kiln = {
  plus: { value: T.Vector3 };
  minus: { value: T.Vector3 };
  power: { value: number };
};

export const kiln = (power = 1.5): Kiln => ({
  plus: { value: new T.Vector3() },
  minus: { value: new T.Vector3() },
  power: { value: power },
});

const NEON = "vec3(0.10, 0.62, 1.0)";
const DEEP = "vec3(0.0, 0.10, 0.85)";
const RISE = 0.075; // Of the block's side: how far the light climbs from the glowing face.

/**
 * Teach a lit material to glow. For an InstancedMesh pass `instanced`, and give its geometry the instanced attributes
 * `aKilnPlus` and `aKilnMinus` (vec3) in place of the two uniforms, and `aKilnCore` (vec3): where the fire is, seen from
 * the block. The faces are brightest near it.
 */
export function addKiln(material: T.MeshLambertMaterial | T.MeshStandardMaterial, glow: Kiln, instanced = false) {
  material.onBeforeCompile = (shader) => {
    shader.uniforms.uKilnPower = glow.power;
    if (!instanced) {
      shader.uniforms.uKilnPlus = glow.plus;
      shader.uniforms.uKilnMinus = glow.minus;
    }
    const faces = instanced
      ? "attribute vec3 aKilnPlus; attribute vec3 aKilnMinus; attribute vec3 aKilnCore; varying float vKilnFar;"
      : "uniform vec3 uKilnPlus; uniform vec3 uKilnMinus;";
    shader.vertexShader = shader.vertexShader
      .replace("#include <common>", `#include <common>\n${faces}\nvarying vec3 vKilnAt; varying vec3 vKilnPlus; varying vec3 vKilnMinus;`)
      .replace(
        "#include <begin_vertex>",
        `#include <begin_vertex>\nvKilnAt = position; vKilnPlus = ${instanced ? "aKilnPlus" : "uKilnPlus"}; vKilnMinus = ${instanced ? "aKilnMinus; vKilnFar = distance(position, aKilnCore)" : "uKilnMinus"};`,
      );
    shader.fragmentShader = shader.fragmentShader
      .replace("#include <common>", "#include <common>\nuniform float uKilnPower;\nvarying vec3 vKilnAt; varying vec3 vKilnPlus; varying vec3 vKilnMinus;" + (instanced ? " varying float vKilnFar;" : ""))
      .replace(
        "#include <opaque_fragment>",
        `{
          vec3 up = exp(-abs(0.5 - vKilnAt) / ${RISE.toFixed(3)}) * vKilnPlus;
          vec3 down = exp(-abs(0.5 + vKilnAt) / ${RISE.toFixed(3)}) * vKilnMinus;
          float heat = min(1.0, max(max(max(up.x, up.y), up.z), max(max(down.x, down.y), down.z)));
          ${instanced ? "heat *= mix(0.3, 1.0, smoothstep(2.5, 0.7, vKilnFar));" : ""}
          float ink = dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722));
          outgoingLight *= mix(vec3(1.0), vec3(0.08, 0.24, 0.8), heat); // The blue light drowns the white one.
          outgoingLight += mix(${DEEP}, ${NEON}, heat) * (uKilnPower * heat * mix(0.35, 1.0, ink));
        }
        #include <opaque_fragment>`,
      );
  };
  material.customProgramCacheKey = () => `kiln-${instanced}`;
}

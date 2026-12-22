import * as THREE from "three";

/**
 * The hologram's hex cell: one small plate of light, instanced by the hundred
 * or the thousand to plate a surface in glowing hexagons - the landing's "How
 * it works" objects load in them (JourneyHologram keeps its own copy), and so
 * does the Agencies globe's sharpening hologram (RegulatoryGlobe, lib/sharpen).
 *
 * Point up along its local +y, facing +z, a cell wide from flat to flat and a
 * little under (the dark line between plates), with a shallow wall so it has
 * depth at a glancing angle. `aRim` is 0 at the plate's centre and 1 at its
 * edge and on its wall: a cell is lit there, which is what makes a honeycomb
 * of them read as cells rather than as a surface.
 *
 * Instanced with a basis (the cell's side, its point direction, its normal)
 * scaled by its size - see makeBasis in the callers.
 */
export function hexPlate() {
  const R = 0.9 / Math.sqrt(3);
  const T = 0.14;
  const corner = (k: number) => {
    const a = Math.PI / 2 + (k * Math.PI) / 3;
    return [R * Math.cos(a), R * Math.sin(a)];
  };
  const pos: number[] = [0, 0, 0];
  const nrm: number[] = [0, 0, 1];
  const rim: number[] = [0];
  const idx: number[] = [];
  for (let k = 0; k < 6; k++) {
    const [x, y] = corner(k);
    pos.push(x, y, 0);
    nrm.push(0, 0, 1);
    rim.push(1);
  }
  for (let k = 0; k < 6; k++) idx.push(0, 1 + k, 1 + ((k + 1) % 6));
  for (let k = 0; k < 6; k++) {
    const [x0, y0] = corner(k);
    const [x1, y1] = corner((k + 1) % 6);
    const mx = (x0 + x1) / 2;
    const my = (y0 + y1) / 2;
    const ml = Math.hypot(mx, my);
    const b = pos.length / 3;
    pos.push(x0, y0, 0, x1, y1, 0, x1, y1, -T, x0, y0, -T);
    for (let q = 0; q < 4; q++) {
      nrm.push(mx / ml, my / ml, 0);
      rim.push(1);
    }
    idx.push(b, b + 2, b + 1, b, b + 3, b + 2);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute("normal", new THREE.Float32BufferAttribute(nrm, 3));
  g.setAttribute("aRim", new THREE.Float32BufferAttribute(rim, 1));
  g.setIndex(idx);
  return g;
}

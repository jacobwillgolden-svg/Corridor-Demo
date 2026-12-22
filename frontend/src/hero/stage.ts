import * as T from 'three';

export const initialCount = 8;
export const side = 1.56;
const distance = 9;
const eye = 2.1;
// Projected centres on the 16:9 layout. Depth sets the foreshortening.
const path = [
  [.321, .689], [.418, .557], [.503, .461], [.582, .425],
  [.651, .39], [.716, .344], [.775, .277], [.833, .183],
];

const climb = [
  [.23, .712], [.315, .61], [.41, .525], [.505, .452],
  [.596, .386], [.685, .327], [.762, .271], [.838, .215],
];

export class Stage {
  camera = new T.PerspectiveCamera(48, 1, .1, 80);
  portrait = 0;
  focal = 1;
  width = 1;
  height = 1;

  resize(width: number, height: number) {
    this.width = width;
    this.height = height;
    const aspect = width / height;
    this.portrait = 1 - T.MathUtils.smoothstep(aspect, .5, 1.55);
    this.focal = Math.min(height * 1.12, width * (.63 + .54 * this.portrait));
    const camera = this.camera;
    camera.aspect = aspect;
    camera.fov = T.MathUtils.radToDeg(2 * Math.atan(.5 * height / this.focal));
    camera.position.set(0, eye, distance);
    // Lower the optical centre on narrow screens to keep the first block in the dune.
    camera.setViewOffset(width, height, 0, -.104 * height * this.portrait, width, height);
    camera.updateMatrixWorld();
  }

  frame(growth: number) {
    this.camera.position.set(.63 * growth, eye + .5 * growth, distance + 1.65 * growth);
    this.camera.updateMatrixWorld();
  }

  slot(i: number, target = new T.Vector3()) {
    const last = path.length - 1;
    const [u, v] = path[Math.min(i, last)];
    const extra = Math.max(0, i - last);
    const depth = distance + 1.35 * i;
    const [px, py] = climb[Math.min(i, last)];
    const blend = (a: number, b: number) => T.MathUtils.lerp(a, b, this.portrait);
    const x = blend(u, px) + blend(.047, .041) * extra - .5;
    const y = .5 + .104 * this.portrait - blend(v, py) + blend(.056, .046) * extra;
    return target.set(x * depth * this.width / this.focal,
      eye + y * depth * this.height / this.focal, distance - depth);
  }
}

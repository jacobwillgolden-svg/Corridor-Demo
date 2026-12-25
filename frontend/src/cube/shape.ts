import * as T from 'three';
import wear from './block.json' with { type: 'json' };

/** Which page each face shows: +x, -x, +y, -y, +z, -z. As in design/cube/block.py. */
const FACES = [1, 3, 2, 4, 0, 5];

const ROUND = .022, FLAT = .5 - ROUND; // How wide the rounding of an edge is, and where it starts.
/** Where the lines of points run on a face, 16 to a side: evenly, but for the two in each edge's rounding. */
const line = (x: number) => Math.sign(x) * (Math.abs(x) > .45 ? .5 : Math.abs(x) > .4 ? FLAT + ROUND * Math.tan(Math.PI / 8) : Math.abs(x) * FLAT / .375);

/**
 * The paper block that design/cube/block.py made in Blender: a box with rounded edges, each point of them worn by its own
 * amount. Only those amounts are stored (block.json, from tools/models.ts). The rest is a rule.
 */
export function shapeBlock(step: number, worn: number[]) {
  const box = new T.BoxGeometry(1, 1, 1, 16, 16, 16), { position, normal, uv } = box.attributes, index = box.index!;
  const points = new Map<number, number>(); // In the order they are met. A point of an edge is on two or three faces.
  const at = new T.Vector3(), sharp = new T.Vector3(), out = new T.Vector3(), inward = new T.Vector3();
  const point = Array.from({ length: position.count }, (_, i) => {
    uv.setXY(i, FACES[Math.floor(i / 289)] + .003 + (line(uv.getX(i) - .5) + .5) * .994, .003 + (line(.5 - uv.getY(i)) + .5) * .994);
    sharp.fromBufferAttribute(position, i);
    const place = sharp.x * 289 + sharp.y * 17 + sharp.z, n = points.get(place) ?? points.size;
    points.set(place, n);
    sharp.set(line(sharp.x), line(sharp.y), line(sharp.z));
    at.copy(sharp).clampScalar(-FLAT, FLAT);
    out.subVectors(sharp, at).normalize();
    at.addScaledVector(out, ROUND);
    inward.copy(at).normalize().multiplyScalar(1.05).add(out).normalize(); // Half to the block's middle, and half straight in.
    at.addScaledVector(inward, -step * worn[n]);
    position.setXYZ(i, at.x, at.y, at.z);
    return n;
  });
  // A point faces the way the tiles round it do, the larger ones more, as Blender has it.
  const facing = Array.from(points, () => new T.Vector3());
  const corner = (i: number) => new T.Vector3().fromBufferAttribute(position, index.getX(i));
  for (let i = 0; i < index.count; i += 6) { // Two triangles to a tile: a b d and b c d.
    const tile = corner(i + 4).sub(corner(i)).cross(corner(i + 2).sub(corner(i + 1)));
    for (const one of [0, 1, 2, 4]) facing[point[index.getX(i + one)]].add(tile);
  }
  facing.forEach((one) => one.normalize());
  point.forEach((n, i) => normal.setXYZ(i, facing[n].x, facing[n].y, facing[n].z));
  box.clearGroups();
  return box;
}

let made: T.BufferGeometry | undefined;
export const paperBlock = () => (made ??= shapeBlock(wear.step, wear.worn));

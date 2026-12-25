import * as THREE from "three";
import linesUrl from "../models/lines.json?url";
import statesUrl from "../models/states.json?url";
import { graticule, landTiles } from "./cells.ts";
import { breath, meshesOf, type Lines } from "./ribbons.ts";

async function load(url: string) {
  const lines = (await (await fetch(url)).json()) as Lines;
  await breath();
  return meshesOf(lines);
}

/** The globe as lines of light, a mesh for each kind of line and for each region. `whole` adds the lines between states, and Israel for the lens. */
export async function sharpGlobe(whole = false) {
  const lines = await Promise.all(whole ? [load(linesUrl), load(statesUrl)] : [load(linesUrl)]);
  await breath();
  const land = landTiles();
  await breath();
  return new THREE.Group().add(...lines.flat(), ...land, graticule());
}
